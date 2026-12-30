"""
Static Financial Sentiment Dataset Collector for Agent 5
Downloads and parses the official Financial PhraseBank corpus (Malo et al., Aalto University)
into a clean CSV dataset (`backend/ml/data/financial_sentiment_dataset.csv`) with columns:
['text', 'label', 'source'].

Also supports ingesting a custom local CSV via `--csv <path>` (e.g., Kaggle `all-data.csv`).
"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import httpx
import pandas as pd

DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_SENTIMENT_CSV = DATA_DIR / "financial_sentiment_dataset.csv"
DEFAULT_SENTIMENT_META = DATA_DIR / "sentiment_dataset_metadata.json"

PHRASEBANK_URLS = {
    "75agree": "https://raw.githubusercontent.com/maxwellsarpong/NLP-financial-text-processing-dataset/master/Sentences_75Agree.txt",
    "allagree": "https://raw.githubusercontent.com/maxwellsarpong/NLP-financial-text-processing-dataset/master/Sentences_AllAgree.txt",
    "50agree": "https://raw.githubusercontent.com/maxwellsarpong/NLP-financial-text-processing-dataset/master/Sentences_50Agree.txt",
}

VALID_LABELS = {"positive", "negative", "neutral"}


def collect_financial_phrasebank(
    subset: str = "75agree",
    output_csv: Path = DEFAULT_SENTIMENT_CSV,
    metadata_json: Path = DEFAULT_SENTIMENT_META,
) -> pd.DataFrame:
    """Fetches Financial PhraseBank text file, parses `@label`, deduplicates, and exports CSV."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    url = PHRASEBANK_URLS.get(subset, PHRASEBANK_URLS["75agree"])

    resp = httpx.get(url, timeout=30.0, follow_redirects=True)
    resp.raise_for_status()

    rows = []
    for raw_line in resp.text.splitlines():
        line = raw_line.strip()
        if not line or "@" not in line:
            continue
        text_part, label_part = line.rsplit("@", 1)
        clean_text = " ".join(text_part.split())
        clean_label = label_part.strip().lower()
        if clean_text and clean_label in VALID_LABELS:
            rows.append(
                {
                    "text": clean_text,
                    "label": clean_label,
                    "source": f"Financial PhraseBank ({subset})",
                }
            )

    if not rows:
        raise RuntimeError("Failed to parse any labeled rows from Financial PhraseBank.")

    df = pd.DataFrame(rows).drop_duplicates(subset=["text"]).reset_index(drop=True)
    df.to_csv(output_csv, index=False, encoding="utf-8")

    label_counts = df["label"].value_counts().to_dict()
    meta = {
        "dataset_name": f"Financial PhraseBank ({subset})",
        "citation": "Malo et al., Aalto University (takala/financial_phrasebank)",
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_rows": int(len(df)),
        "label_distribution": {k: int(v) for k, v in label_counts.items()},
        "csv_path": str(output_csv),
    }
    with open(metadata_json, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    print(
        f"[OK] Collected {len(df):,} Financial PhraseBank ({subset}) sentences: {label_counts}"
    )
    return df


def load_external_sentiment_csv(csv_path: str) -> pd.DataFrame:
    """Loads a Kaggle-style financial sentiment CSV (e.g., `all-data.csv`)."""
    try:
        df = pd.read_csv(csv_path, encoding="utf-8")
    except UnicodeDecodeError:
        df = pd.read_csv(csv_path, encoding="latin-1")

    # Handle headerless Kaggle all-data.csv (col0=sentiment, col1=sentence)
    if df.shape[1] == 2 and set(df.iloc[:, 0].astype(str).str.lower().unique()).issubset(VALID_LABELS):
        df.columns = ["label", "text"]
    else:
        col_map = {c.lower().strip(): c for c in df.columns}
        text_col = col_map.get("text") or col_map.get("sentence") or col_map.get("headline") or df.columns[1]
        label_col = col_map.get("label") or col_map.get("sentiment") or df.columns[0]
        df = df[[text_col, label_col]].rename(columns={text_col: "text", label_col: "label"})

    df["text"] = df["text"].astype(str).str.strip()
    df["label"] = df["label"].astype(str).str.strip().str.lower()
    df = df[df["label"].isin(VALID_LABELS) & (df["text"].str.len() > 3)]
    df = df.drop_duplicates(subset=["text"]).reset_index(drop=True)
    df["source"] = Path(csv_path).name
    return df


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect Financial PhraseBank sentiment dataset.")
    parser.add_argument("--subset", default="75agree", choices=list(PHRASEBANK_URLS.keys()))
    parser.add_argument("--csv", default=None, help="Optional local Kaggle all-data.csv path")
    args = parser.parse_args()

    if args.csv:
        loaded = load_external_sentiment_csv(args.csv)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        loaded.to_csv(DEFAULT_SENTIMENT_CSV, index=False, encoding="utf-8")
        print(f"[OK] Loaded {len(loaded):,} rows from {args.csv}")
    else:
        collect_financial_phrasebank(subset=args.subset)
