"""
test_news_sentiment_pipeline.py
===============================
Task 13.2 — Integrity & Regression Tests for News Sentiment Preprocessing,
Zero-Leakage Stratified Splits, License Compliance, and Exported Artifacts.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import unittest

import pandas as pd

try:
    from backend.ml.news_sentiment.preprocessing import (
        CANONICAL_LABELS,
        canonical_dedup_key,
        clean_financial_text,
        is_valid_financial_text,
    )
except ImportError:
    from preprocessing import (
        CANONICAL_LABELS,
        canonical_dedup_key,
        clean_financial_text,
        is_valid_financial_text,
    )


BASE_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MANIFEST_DIR = BASE_DIR / "manifests"


class TestNewsSentimentPipeline(unittest.TestCase):
    def test_clean_financial_text_preserves_financial_terms_and_negations(self):
        raw = "RT @trader99: $AAPL Q3 EPS beat by +4.5% &amp; did NOT miss revenue targets! #Tech https://t.co/abc"
        cleaned = clean_financial_text(raw)
        self.assertIn("$AAPL", cleaned)
        self.assertIn("+4.5%", cleaned)
        self.assertIn("NOT", cleaned)
        self.assertIn("Tech", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertNotIn("@trader99", cleaned)
        self.assertFalse(cleaned.startswith("RT"))

        self.assertFalse(is_valid_financial_text("adding"))
        self.assertTrue(is_valid_financial_text(cleaned))

    def test_splits_are_disjoint_canonical_and_label_standardized(self):
        train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
        val_df = pd.read_csv(PROCESSED_DIR / "val.csv")
        test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

        for df in (train_df, val_df, test_df):
            self.assertTrue(set(df["label"].unique()).issubset(set(CANONICAL_LABELS)))
            self.assertEqual(int(df["clean_text"].isna().sum()), 0)
            self.assertEqual(int(df["label_id"].isna().sum()), 0)

        tr_keys = set(train_df["clean_text"].map(canonical_dedup_key))
        va_keys = set(val_df["clean_text"].map(canonical_dedup_key))
        te_keys = set(test_df["clean_text"].map(canonical_dedup_key))

        self.assertEqual(len(tr_keys & va_keys), 0)
        self.assertEqual(len(tr_keys & te_keys), 0)
        self.assertEqual(len(va_keys & te_keys), 0)

    def test_license_manifest_excludes_non_commercial_sources(self):
        manifest = json.loads((MANIFEST_DIR / "source_manifest.json").read_text(encoding="utf-8"))
        for src in manifest["approved_sources"]:
            self.assertEqual(src["declared_license"], "MIT")
            self.assertTrue(src["commercial_permitted"])
        excluded_ids = {x["dataset_id"] for x in manifest["excluded_incompatible_sources"]}
        self.assertIn("FinGPT/fingpt-sentiment-train", excluded_ids)
        self.assertIn("takala/financial_phrasebank", excluded_ids)
        self.assertIn("ProsusAI/finbert", excluded_ids)

    def test_exported_artifacts_and_sha256_manifest_integrity(self):
        sha_path = ARTIFACTS_DIR / "artifacts_sha256_manifest.csv"
        if not sha_path.exists():
            self.skipTest("Benchmark artifacts not yet generated.")

        sha_df = pd.read_csv(sha_path)
        self.assertGreater(len(sha_df), 0)
        for row in sha_df.itertuples(index=False):
            target = BASE_DIR / row.artifact_path
            self.assertTrue(target.exists(), f"Missing artifact {target}")
            actual = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(actual, row.sha256, f"SHA256 mismatch for {row.artifact_path}")

        self.assertTrue((ARTIFACTS_DIR / "label_mapping.json").exists())
        self.assertTrue((ARTIFACTS_DIR / "model_config.json").exists())
        self.assertTrue((ARTIFACTS_DIR / "preprocessing_config.json").exists())
        self.assertTrue((ARTIFACTS_DIR / "model_comparison_val.csv").exists())
        self.assertTrue((ARTIFACTS_DIR / "best_model_test_metrics.csv").exists())


if __name__ == "__main__":
    unittest.main()
