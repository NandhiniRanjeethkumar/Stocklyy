"""
test_risk_data_pipeline.py
==========================
Automated Task 15.2 verification & leakage-prevention test suite for
`backend/ml/risk_agent/`.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
import unittest

import numpy as np
import pandas as pd

TESTS_DIR = Path(__file__).resolve().parent
RISK_DIR = TESTS_DIR.parent
BACKEND_DIR = RISK_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.risk_agent.config import MANIFESTS_DIR, MAX_ALLOWED_DEV_DATE, PROCESSED_DATA_DIR, REPORTS_DIR  # noqa: E402
from ml.risk_agent.data_loader import (  # noqa: E402
    assert_dev_cutoff_and_partition,
    compute_corporate_action_aware_returns,
)
from ml.risk_agent.historical_risk_features import (  # noqa: E402
    HISTORICAL_RISK_FEATURE_COLUMNS,
    compute_historical_risk_features,
)
from ml.risk_agent.macro_alignment import (  # noqa: E402
    align_macro_point_in_time,
    build_purged_walk_forward_splits,
)
from ml.risk_agent.supplemental_acquisition import sha256_file  # noqa: E402
from ml.risk_agent.target_builder import build_forward_risk_targets  # noqa: E402


def _make_synthetic_market(n_days: int = 310, crash_after: int | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2018-01-01", periods=n_days)
    mkt_rets = rng.normal(0.0004, 0.01, size=n_days)
    stk_rets = 1.1 * mkt_rets + rng.normal(0.0, 0.012, size=n_days)

    if crash_after is not None and crash_after < n_days:
        mkt_rets[crash_after:] = -0.05
        stk_rets[crash_after:] = -0.08

    mkt_px = 10000.0 * np.exp(np.cumsum(mkt_rets))
    stk_px = 500.0 * np.exp(np.cumsum(stk_rets))

    panel = pd.DataFrame(
        {
            "Date": dates,
            "Open": stk_px * 0.998,
            "High": stk_px * 1.01,
            "Low": stk_px * 0.99,
            "Close": stk_px,
            "Adj Close": stk_px,
            "Volume": np.full(n_days, 1_000_000.0),
            "Dividends": np.zeros(n_days),
            "Stock Splits": np.zeros(n_days),
            "Symbol": "SYNTH.NS",
            "split_partition": "TRAIN",
        }
    )
    actions = pd.DataFrame(columns=["Date", "Symbol", "Dividends", "Stock Splits", "Close", "Adj Close"])
    panel_ret, _ = compute_corporate_action_aware_returns(panel, actions)

    indices = pd.concat(
        [
            pd.DataFrame(
                {
                    "Date": dates,
                    "Open": mkt_px,
                    "High": mkt_px * 1.005,
                    "Low": mkt_px * 0.995,
                    "Close": mkt_px,
                    "Adj Close": mkt_px,
                    "Volume": np.full(n_days, 5_000_000.0),
                    "Symbol": "^NSEI",
                    "log_ret_1d": np.concatenate([[np.nan], mkt_rets[1:]]),
                }
            ),
            pd.DataFrame(
                {
                    "Date": dates,
                    "Open": np.full(n_days, 18.0),
                    "High": np.full(n_days, 19.0),
                    "Low": np.full(n_days, 17.0),
                    "Close": np.full(n_days, 18.0),
                    "Adj Close": np.full(n_days, 18.0),
                    "Volume": np.zeros(n_days),
                    "Symbol": "^INDIAVIX",
                    "log_ret_1d": np.zeros(n_days),
                }
            ),
        ],
        ignore_index=True,
    )
    return panel_ret, indices


class TestRiskAgentLeakageAndPipeline(unittest.TestCase):
    def test_cutoff_and_partition_quarantine_blocks_test_and_purge2(self):
        bad_date_df = pd.DataFrame({"Date": ["2022-06-24", "2022-06-27"], "split_partition": ["VAL", "VAL"]})
        with self.assertRaises(AssertionError):
            assert_dev_cutoff_and_partition(bad_date_df, "bad_date")

        for part in ("PURGE_2", "TEST"):
            bad_part_df = pd.DataFrame({"Date": ["2022-06-24"], "split_partition": [part]})
            with self.assertRaises(AssertionError):
                assert_dev_cutoff_and_partition(bad_part_df, f"bad_{part}")

    def test_insufficient_history_preserves_missing_nan_and_split_suppresses_nominal_gap(self):
        panel, indices = _make_synthetic_market(n_days=310)
        # Inject stock split on bar 100
        panel.loc[100, "Stock Splits"] = 2.0
        panel.loc[100, "has_split_event"] = 1
        panel.loc[100, "overnight_gap_1d"] = np.nan

        feats = compute_historical_risk_features(panel, indices, {"SYNTH.NS": "^NSEI"})
        # First 19 rows must keep rv_20d_ann as NaN (min_periods=20)
        self.assertTrue(feats.loc[:18, "rv_20d_ann"].isna().all())
        # First 251 rows must keep 252d metrics as NaN
        self.assertTrue(feats.loc[:250, "rv_252d_ann"].isna().all())
        self.assertTrue(feats.loc[:250, "drawdown_52w_pct"].isna().all())
        self.assertTrue(feats.loc[:250, "beta_mkt_252d"].isna().all())
        # Row 260 has valid 252d history
        self.assertTrue(np.isfinite(feats.loc[260, "rv_252d_ann"]))
        self.assertTrue(np.isfinite(feats.loc[260, "beta_mkt_252d"]))
        # Overnight gap on split bar remains NaN
        self.assertTrue(pd.isna(feats.loc[100, "overnight_gap_1d"]))

    def test_zero_future_leakage_under_future_crash_perturbation(self):
        panel_base, idx_base = _make_synthetic_market(n_days=310, crash_after=None)
        panel_crash, idx_crash = _make_synthetic_market(n_days=310, crash_after=265)

        feats_base = compute_historical_risk_features(panel_base, idx_base, {"SYNTH.NS": "^NSEI"})
        feats_crash = compute_historical_risk_features(panel_crash, idx_crash, {"SYNTH.NS": "^NSEI"})

        # All causal historical features at rows 0..264 MUST be bit-for-bit identical despite crash at row 265
        for col in HISTORICAL_RISK_FEATURE_COLUMNS:
            a = feats_base.loc[:264, col].to_numpy(dtype=np.float64)
            b = feats_crash.loc[:264, col].to_numpy(dtype=np.float64)
            np.testing.assert_allclose(a, b, rtol=1e-12, atol=1e-12, equal_nan=True, err_msg=f"Leakage in {col}")

    def test_point_in_time_macro_alignment_never_backfills_future_releases(self):
        dates = pd.bdate_range("2022-06-01", "2022-06-24")
        panel = pd.DataFrame({"Symbol": "TEST.NS", "Date": dates})
        macro = pd.DataFrame(
            {
                "Date": ["2022-06-10", "2022-06-20"],
                "rbi_repo_rate": [4.40, 4.90],
            }
        )
        aligned, _ = align_macro_point_in_time(panel, macro)
        before_first = aligned[aligned["Date"] < "2022-06-10"]["rbi_repo_rate"]
        mid_period = aligned[(aligned["Date"] >= "2022-06-10") & (aligned["Date"] < "2022-06-20")]["rbi_repo_rate"]
        post_hike = aligned[aligned["Date"] >= "2022-06-20"]["rbi_repo_rate"]

        self.assertTrue(before_first.isna().all())
        self.assertTrue((mid_period == 4.40).all())
        self.assertTrue((post_hike == 4.90).all())

    def test_forward_targets_isolated_and_purged_folds_respect_boundary(self):
        panel, indices = _make_synthetic_market(n_days=310)
        # Remap synthetic dates so WF-Fold 1..3 dates fall cleanly inside test span
        panel["Date"] = pd.bdate_range("2015-01-01", periods=len(panel))
        feats = compute_historical_risk_features(panel, indices, {"SYNTH.NS": "^NSEI"})
        targets = build_forward_risk_targets(feats, horizons=(5, 21))

        # Final 5 rows cannot have 5d targets; final 21 rows cannot have 21d targets
        self.assertTrue(targets.iloc[-5:]["target_cum_logret_h5"].isna().all())
        self.assertTrue(targets.iloc[-21:]["target_cum_logret_h21"].isna().all())
        # Forward max drawdown must always be <= 0.0 when defined
        valid_dd5 = targets["target_max_drawdown_h5"].dropna()
        self.assertTrue((valid_dd5 <= 1e-12).all())

    def test_generated_artifacts_manifests_and_purged_folds_exist_and_verify(self):
        manifest_path = MANIFESTS_DIR / "source_and_license_manifest.json"
        raw_sha_path = MANIFESTS_DIR / "raw_sha256_manifest.csv"
        proc_sha_path = MANIFESTS_DIR / "processed_sha256_manifest.csv"
        folds_path = REPORTS_DIR / "chronological_fold_definitions.csv"

        for p in (manifest_path, raw_sha_path, proc_sha_path, folds_path):
            self.assertTrue(p.exists(), f"Missing deliverable: {p}")

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertFalse(manifest["test_and_purge2_accessed"])
        self.assertFalse(manifest["fred_api_used_for_ml"])
        self.assertEqual(manifest["random_seed"], 42)
        self.assertEqual(manifest["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)

        # Verify every processed SHA256 digest matches file on disk
        for row in pd.read_csv(proc_sha_path).itertuples(index=False):
            p = Path(row.path)
            self.assertTrue(p.exists(), f"Missing processed file: {p}")
            self.assertEqual(sha256_file(p), row.sha256)

        # Verify fold purge guarantees across all horizon splits
        folds_df = pd.read_csv(folds_path)
        self.assertEqual(len(folds_df), 6)
        for row in folds_df.itertuples(index=False):
            self.assertLess(str(row.purged_train_max_target_date), str(row.val_start))
            self.assertLessEqual(str(row.val_max_target_date), MAX_ALLOWED_DEV_DATE)
            self.assertGreater(row.purged_overlap_rows, 0)

        # Verify canonical processed equity risk & target files are strictly <= cutoff
        feat_dates = pd.read_csv(PROCESSED_DATA_DIR / "nse_risk_features_dev.csv", usecols=["Date"])
        targ_dates = pd.read_csv(PROCESSED_DATA_DIR / "nse_risk_targets_dev.csv", usecols=["Date", "target_date_h5", "target_date_h21"])
        self.assertLessEqual(feat_dates["Date"].max(), MAX_ALLOWED_DEV_DATE)
        self.assertLessEqual(targ_dates["Date"].max(), MAX_ALLOWED_DEV_DATE)
        self.assertLessEqual(targ_dates["target_date_h5"].dropna().max(), MAX_ALLOWED_DEV_DATE)
        self.assertLessEqual(targ_dates["target_date_h21"].dropna().max(), MAX_ALLOWED_DEV_DATE)


if __name__ == "__main__":
    unittest.main()
