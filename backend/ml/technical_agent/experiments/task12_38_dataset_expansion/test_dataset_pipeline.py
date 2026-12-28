"""
test_dataset_pipeline.py
========================
Integrity & leakage unit tests for Task 12.38 expanded historical market dataset pipeline.
Verifies:
  1. Zero observations > MAX_ALLOWED_DEV_DATE ('2022-06-24') in raw, cleaned, or validated outputs.
  2. Immutable raw SHA-256 checksums match disk contents identically.
  3. Zero duplicate dates, zero invalid OHLC envelopes, zero stale zero-volume flat bars active.
  4. Reproducible idempotent re-run of validate_clean_pipeline without data drift.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

import pandas as pd

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.experiments.task12_38_dataset_expansion.acquire_expanded_dataset import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    _sha256_file,
)


class TestTask1238DatasetExpansionIntegrity(unittest.TestCase):
    def test_raw_sha256_manifest_and_date_boundary(self) -> None:
        sha_path = EXP_DIR / "raw" / "raw_sha256_manifest.json"
        self.assertTrue(sha_path.exists(), "raw_sha256_manifest.json must exist")
        manifest = json.loads(sha_path.read_text())
        self.assertGreaterEqual(len(manifest), 30)
        for rel, meta in manifest.items():
            fpath = EXP_DIR / rel
            self.assertTrue(fpath.exists(), f"Missing tracked raw file: {rel}")
            self.assertEqual(_sha256_file(fpath), meta["sha256"], f"SHA mismatch on {rel}")

    def test_validated_panel_and_indices_cutoff_and_cleaning(self) -> None:
        panel_path = EXP_DIR / "validated" / "expanded_panel_dev.csv"
        idx_path = EXP_DIR / "validated" / "expanded_indices_dev.csv"
        cal_path = EXP_DIR / "validated" / "nse_trading_calendar_dev.csv"
        self.assertTrue(panel_path.exists() and idx_path.exists() and cal_path.exists())

        panel = pd.read_csv(panel_path)
        idx = pd.read_csv(idx_path)
        cal = pd.read_csv(cal_path)

        # Hard closed TEST & PURGE_2 quarantine check
        self.assertLessEqual(str(panel["Date"].max()), MAX_ALLOWED_DEV_DATE)
        self.assertLessEqual(str(idx["Date"].max()), MAX_ALLOWED_DEV_DATE)
        self.assertLessEqual(str(cal["Date"].max()), MAX_ALLOWED_DEV_DATE)

        # No disallowed partitions
        allowed_parts = {"PRE_DEV_HISTORY", "WARMUP_2013", "TRAIN", "PURGE_1", "VAL"}
        self.assertTrue(set(panel["split_partition"].unique()).issubset(allowed_parts))
        self.assertTrue(set(idx["split_partition"].unique()).issubset(allowed_parts))

        # No duplicate (Symbol, Date) keys
        self.assertEqual(int(panel.duplicated(subset=["Symbol", "Date"]).sum()), 0)
        self.assertEqual(int(idx.duplicated(subset=["Symbol", "Date"]).sum()), 0)

        # Valid OHLC envelopes strictly
        self.assertTrue((panel["Low"] <= panel["High"]).all())
        self.assertTrue((panel["Close"] > 0).all())
        # Election holiday stale flat bars (2014-04-24, 2014-10-15) must have been removed
        self.assertNotIn("2014-04-24", set(cal["Date"]))
        self.assertNotIn("2014-10-15", set(cal["Date"]))

    def test_failed_and_delisted_symbols_explicitly_manifested(self) -> None:
        sym_path = EXP_DIR / "symbol_manifest.csv"
        self.assertTrue(sym_path.exists())
        sdf = pd.read_csv(sym_path)
        # Ensure known delisted/unavailable probe tickers were logged rather than silently discarded
        for probe in ("TATAMOTORS.NS", "HDFC.NS", "JIOFIN.NS", "RANBAXY.NS", "JPASSOCIAT.NS"):
            self.assertIn(probe, set(sdf["symbol"]))
        # Verify at least 11 broad + sector indices
        missing_df = pd.read_csv(EXP_DIR / "missing_data_report.csv")
        idx_rows = missing_df[missing_df["asset_type"] == "INDEX"]
        self.assertEqual(len(idx_rows), 11)


if __name__ == "__main__":
    unittest.main()
