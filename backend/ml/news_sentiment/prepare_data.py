"""
prepare_data.py
===============
Task 13.2 — Phase 2: Dataset Inspection, Label Standardisation, Exact & Near-Duplicate
Removal, and Leakage-Free Stratified Train / Validation / Test Splitting (Seed = 42).
"""

from __future__ import annotations

from collections import Counter
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import normalize

try:
    from backend.ml.news_sentiment.preprocessing import (
        CANONICAL_LABELS,
        LABEL_TO_ID,
        canonical_dedup_key,
        clean_financial_text,
        is_valid_financial_text,
    )
except ImportError:
    from preprocessing import (
        CANONICAL_LABELS,
        LABEL_TO_ID,
        canonical_dedup_key,
        clean_financial_text,
        is_valid_financial_text,
    )


SEED = 42
BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MANIFEST_DIR = BASE_DIR / "manifests"

# Source priority for deterministic conflict/duplicate resolution (highest provenance quality first)
SOURCE_PRIORITY = {
    "zeroshot_tfns": 1,
    "jb_financial_news": 2,
    "timkoornstra_tweets": 3,
}

# Cosine threshold for near-duplicate removal using character+word TF-IDF
NEAR_DUP_COSINE_THRESHOLD = 0.88


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_standardized_sources() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    raw_stats: Dict[str, Any] = {}

    # 1. zeroshot/twitter-financial-news-sentiment (0=Bearish->NEGATIVE, 1=Bullish->POSITIVE, 2=Neutral->NEUTRAL)
    tf_map = {0: "NEGATIVE", 1: "POSITIVE", 2: "NEUTRAL"}
    tf_tr = pd.read_csv(RAW_DIR / "zeroshot_tfns" / "sent_train.csv")
    tf_va = pd.read_csv(RAW_DIR / "zeroshot_tfns" / "sent_valid.csv")
    tf_df = pd.concat([tf_tr, tf_va], ignore_index=True)
    tf_df["source_dataset"] = "zeroshot_tfns"
    tf_df["source_origin"] = "zeroshot/twitter-financial-news-sentiment"
    tf_df["license"] = "MIT"
    tf_df["raw_text"] = tf_df["text"].astype(str)
    tf_df["label"] = tf_df["label"].map(tf_map)
    raw_stats["zeroshot_tfns"] = {
        "raw_rows": int(len(tf_df)),
        "missing_text_or_label": int(tf_df["text"].isna().sum() + tf_df["label"].isna().sum()),
        "within_source_exact_dups": int(tf_df["raw_text"].duplicated().sum()),
        "label_counts": tf_df["label"].value_counts().to_dict(),
    }

    # 2. Jean-Baptiste/financial_news_sentiment (0=NEGATIVE, 1=NEUTRAL, 2=POSITIVE)
    jb_map = {0: "NEGATIVE", 1: "NEUTRAL", 2: "POSITIVE"}
    jb_tr = pd.read_parquet(RAW_DIR / "jb_financial_news" / "data" / "train-00000-of-00001-f6c9e78174b9882e.parquet")
    jb_te = pd.read_parquet(RAW_DIR / "jb_financial_news" / "data" / "test-00000-of-00001-f8c02546a74f96bb.parquet")
    jb_df = pd.concat([jb_tr, jb_te], ignore_index=True)
    jb_df["source_dataset"] = "jb_financial_news"
    jb_df["source_origin"] = "Jean-Baptiste/financial_news_sentiment"
    jb_df["license"] = "MIT"
    jb_df["raw_text"] = jb_df["summary_detail_with_title"].astype(str)
    jb_df["label"] = jb_df["labels"].map(jb_map)
    raw_stats["jb_financial_news"] = {
        "raw_rows": int(len(jb_df)),
        "missing_text_or_label": int(jb_df["summary_detail_with_title"].isna().sum() + jb_df["labels"].isna().sum()),
        "within_source_exact_dups": int(jb_df["raw_text"].duplicated().sum()),
        "label_counts": jb_df["label"].value_counts().to_dict(),
    }

    # 3. TimKoornstra/financial-tweets-sentiment (0=NEUTRAL, 1=POSITIVE, 2=NEGATIVE)
    tk_map = {0: "NEUTRAL", 1: "POSITIVE", 2: "NEGATIVE"}
    tk_raw = pd.read_parquet(RAW_DIR / "timkoornstra_tweets" / "data" / "train-00000-of-00001.parquet")
    tk_raw["label"] = tk_raw["sentiment"].map(tk_map)
    raw_stats["timkoornstra_tweets_raw"] = {
        "raw_rows": int(len(tk_raw)),
        "missing_text_or_label": int(tk_raw["tweet"].isna().sum() + tk_raw["sentiment"].isna().sum()),
        "within_source_exact_dups": int(tk_raw["tweet"].duplicated().sum()),
        "label_counts": tk_raw["label"].value_counts().to_dict(),
    }

    # Drop off-domain pure crypto-currency spam subset (`surge-ai/crypto-sentiment`)
    crypto_mask = tk_raw["url"].astype(str).str.contains("crypto-sentiment", case=False, na=False)
    tk_df = tk_raw.loc[~crypto_mask].copy()
    tk_df["source_dataset"] = "timkoornstra_tweets"
    tk_df["source_origin"] = tk_df["url"].astype(str)
    tk_df["license"] = "MIT"
    tk_df["raw_text"] = tk_df["tweet"].astype(str)
    raw_stats["timkoornstra_tweets_equity_filtered"] = {
        "crypto_rows_excluded": int(crypto_mask.sum()),
        "retained_rows_before_dedup": int(len(tk_df)),
    }

    keep_cols = ["raw_text", "label", "source_dataset", "source_origin", "license"]
    combined = pd.concat([tf_df[keep_cols], jb_df[keep_cols], tk_df[keep_cols]], ignore_index=True)
    return combined, raw_stats


def _remove_near_duplicates_tfidf(df: pd.DataFrame, threshold: float = NEAR_DUP_COSINE_THRESHOLD) -> Tuple[pd.DataFrame, int]:
    """
    Greedy deterministic near-duplicate filter using normalized TF-IDF word(1,2)-gram vectors.
    Items are already ordered by source priority and canonical key so higher-priority items win.
    Processes rows in vectorized matrix chunks (never O(N^2) Python loops).
    """
    texts = df["clean_text"].tolist()
    n = len(texts)
    if n <= 1:
        return df, 0

    vec = TfidfVectorizer(
        lowercase=True,
        ngram_range=(1, 2),
        min_df=2,
        max_features=80000,
        sublinear_tf=True,
    )
    mat = normalize(vec.fit_transform(texts), norm="l2", axis=1)

    keep_mask = np.ones(n, dtype=bool)
    block_size = 1024
    mat_t = mat.T.tocsr()

    for start in range(0, n, block_size):
        end = min(n, start + block_size)
        sims = (mat[start:end] @ mat_t).tocoo()
        for r_off, col, val in zip(sims.row, sims.col, sims.data):
            row_idx = start + int(r_off)
            col_idx = int(col)
            if col_idx <= row_idx:
                continue
            if not keep_mask[row_idx]:
                continue
            if val >= threshold:
                keep_mask[col_idx] = False

    removed = int((~keep_mask).sum())
    return df.loc[keep_mask].reset_index(drop=True), removed


def run_preprocessing() -> Dict[str, Any]:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    df, raw_stats = _load_standardized_sources()
    total_raw = int(len(df))

    # Drop missing/invalid labels if any
    df = df.dropna(subset=["raw_text", "label"]).copy()
    df = df[df["label"].isin(CANONICAL_LABELS)].copy()

    # Clean text while preserving financial signals
    df["clean_text"] = df["raw_text"].map(clean_financial_text)
    df["valid_text"] = df["clean_text"].map(is_valid_financial_text)
    dropped_short_or_noise = int((~df["valid_text"]).sum())
    df = df.loc[df["valid_text"]].drop(columns=["valid_text"]).reset_index(drop=True)

    df["canonical_key"] = df["clean_text"].map(canonical_dedup_key)
    df = df[df["canonical_key"].str.len() > 0].copy()

    # Deterministic priority order before deduplication
    df["source_priority"] = df["source_dataset"].map(SOURCE_PRIORITY).fillna(99).astype(int)
    df = df.sort_values(["source_priority", "source_dataset", "canonical_key"]).reset_index(drop=True)

    # Identify exact canonical-key duplicates AND drop label-conflicting keys altogether
    key_label_nunique = df.groupby("canonical_key")["label"].transform("nunique")
    conflicting_rows = int((key_label_nunique > 1).sum())
    df = df.loc[key_label_nunique == 1].copy()

    exact_canon_dups_removed = int(df.duplicated(subset=["canonical_key"], keep="first").sum())
    df = df.drop_duplicates(subset=["canonical_key"], keep="first").reset_index(drop=True)

    # Near-duplicate cosine sweep across remaining pool
    df, near_dups_removed = _remove_near_duplicates_tfidf(df, threshold=NEAR_DUP_COSINE_THRESHOLD)

    df["label_id"] = df["label"].map(LABEL_TO_ID).astype(int)
    df["sample_id"] = [f"ns_{i:06d}" for i in range(len(df))]

    # Stratified split: 70% train / 15% val / 15% test across (label + source_dataset)
    strat_key = df["label"] + "__" + df["source_dataset"]
    # Fallback to label-only stratification for any stratum < 3 rows
    stratum_counts = Counter(strat_key)
    strat_safe = [k if stratum_counts[k] >= 3 else lbl for k, lbl in zip(strat_key, df["label"])]

    train_idx, temp_idx = train_test_split(
        df.index.to_numpy(),
        test_size=0.30,
        random_state=SEED,
        stratify=strat_safe,
    )
    temp_strat = [strat_safe[i] for i in temp_idx]
    val_idx, test_idx = train_test_split(
        temp_idx,
        test_size=0.50,
        random_state=SEED,
        stratify=temp_strat,
    )

    df["split"] = ""
    df.loc[train_idx, "split"] = "train"
    df.loc[val_idx, "split"] = "val"
    df.loc[test_idx, "split"] = "test"

    train_df = df.loc[df["split"] == "train"].reset_index(drop=True)
    val_df = df.loc[df["split"] == "val"].reset_index(drop=True)
    test_df = df.loc[df["split"] == "test"].reset_index(drop=True)

    # Leakage assertions
    tr_keys = set(train_df["canonical_key"])
    va_keys = set(val_df["canonical_key"])
    te_keys = set(test_df["canonical_key"])
    assert len(tr_keys & va_keys) == 0, "Leakage between train and val!"
    assert len(tr_keys & te_keys) == 0, "Leakage between train and test!"
    assert len(va_keys & te_keys) == 0, "Leakage between val and test!"

    export_cols = ["sample_id", "clean_text", "label", "label_id", "source_dataset", "source_origin", "license"]
    train_df[export_cols].to_csv(PROCESSED_DIR / "train.csv", index=False)
    val_df[export_cols].to_csv(PROCESSED_DIR / "val.csv", index=False)
    test_df[export_cols].to_csv(PROCESSED_DIR / "test.csv", index=False)

    split_hashes = {
        name: {
            "path": str((PROCESSED_DIR / f"{name}.csv").relative_to(BASE_DIR)),
            "rows": int(len(sub)),
            "sha256": _sha256_file(PROCESSED_DIR / f"{name}.csv"),
            "label_distribution": sub["label"].value_counts().to_dict(),
            "source_distribution": sub["source_dataset"].value_counts().to_dict(),
        }
        for name, sub in [("train", train_df), ("val", val_df), ("test", test_df)]
    }

    report = {
        "seed": SEED,
        "near_dup_cosine_threshold": NEAR_DUP_COSINE_THRESHOLD,
        "raw_sources": raw_stats,
        "combined_raw_after_crypto_filter": total_raw,
        "dropped_short_or_noise": dropped_short_or_noise,
        "conflicting_label_rows_removed": conflicting_rows,
        "exact_and_canonical_dups_removed": exact_canon_dups_removed,
        "tfidf_near_dups_removed": near_dups_removed,
        "final_clean_unique_rows": int(len(df)),
        "zero_cross_split_leakage_verified": True,
        "splits": split_hashes,
    }

    (PROCESSED_DIR / "preprocessing_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    summary_rows = []
    for name, s_info in split_hashes.items():
        summary_rows.append({
            "split": name,
            "rows": s_info["rows"],
            "POSITIVE": s_info["label_distribution"].get("POSITIVE", 0),
            "NEUTRAL": s_info["label_distribution"].get("NEUTRAL", 0),
            "NEGATIVE": s_info["label_distribution"].get("NEGATIVE", 0),
            "sha256": s_info["sha256"],
        })
    pd.DataFrame(summary_rows).to_csv(PROCESSED_DIR / "preprocessing_summary.csv", index=False)

    print("Preprocessing completed cleanly:")
    print(f"  Combined raw (equity-filtered): {total_raw}")
    print(f"  Dropped short/noise:            {dropped_short_or_noise}")
    print(f"  Label-conflicting rows dropped: {conflicting_rows}")
    print(f"  Exact/canonical dups removed:   {exact_canon_dups_removed}")
    print(f"  Near-dups (cos>={NEAR_DUP_COSINE_THRESHOLD}) removed: {near_dups_removed}")
    print(f"  Final unique clean dataset:     {len(df)} (train={len(train_df)}, val={len(val_df)}, test={len(test_df)})")
    return report


if __name__ == "__main__":
    run_preprocessing()
