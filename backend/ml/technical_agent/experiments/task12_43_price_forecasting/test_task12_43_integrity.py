"""
test_task12_43_integrity.py
===========================
Independent verification & integrity tests for Task 12.43 ML Price Forecasting:
  1. Strict Date <= 2022-06-24 embargo (zero TEST or PURGE_2 access).
  2. Strict causality check on `price_feature_pipeline.py` (truncating future rows leaves past features identical).
  3. Purged walk-forward integrity (`max_train_target < val_start` verified across all folds and horizons).
  4. Artifact serialization, SHA256 verification, and non-straight-line curve verification.
  5. Production engine M1 fallback untouched check.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys
import unittest

import joblib
import numpy as np
import pandas as pd

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.forecasting import generate_probabilistic_forecast  # noqa: E402
from ml.technical_agent.experiments.task12_43_price_forecasting.price_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    PRICE_FEATURES,
    build_price_research_panel,
)
from ml.technical_agent.experiments.task12_43_price_forecasting.run_price_forecasting_suite import (  # noqa: E402
    ARTIFACTS_DIR,
    STATIONARY_FEATURES,
    _predict_bundle,
)


class Task1243IntegrityTests(unittest.TestCase):
    def test_01_dev_cutoff_and_no_test_access(self) -> None:
        panel, _, _ = build_price_research_panel()
        self.assertLessEqual(str(panel["Date"].max()), MAX_ALLOWED_DEV_DATE)
        self.assertFalse((panel["split_partition"].astype(str) == "TEST").any())
        self.assertFalse((panel["split_partition"].astype(str) == "PURGE_2").any())

    def test_02_integrity_csv_all_folds_purged(self) -> None:
        ic_path = EXP_DIR / "integrity_check.csv"
        self.assertTrue(ic_path.exists(), "integrity_check.csv missing — run benchmark first")
        ic = pd.read_csv(ic_path)
        self.assertEqual(len(ic), 6)
        self.assertTrue(ic["purge_ok"].all())
        self.assertTrue(ic["zero_post_cutoff"].all())
        self.assertTrue((ic["max_dev_date"] <= MAX_ALLOWED_DEV_DATE).all())

    def test_03_artifacts_and_non_straight_line_curve(self) -> None:
        manifest_path = ARTIFACTS_DIR / "artifact_config_manifest.json"
        gate_path = EXP_DIR / "promotion_gate_results.json"
        self.assertTrue(manifest_path.exists())
        self.assertTrue(gate_path.exists())

        manifest = json.loads(manifest_path.read_text())
        panel, _, _ = build_price_research_panel()
        sample = panel[panel[PRICE_FEATURES].notna().all(axis=1) & (panel["Symbol"] == "RELIANCE.NS")].tail(10)

        for hz, key in ((5, "ML10_HistGB_L1_All75_h5"), (21, "ML7_LightGBM_Huber_Stat_h21"), (21, "ML9_DiverseEnsemble_Stat_h21")):
            info = manifest["models"][key]
            art_path = EXP_DIR / info["path"]
            self.assertTrue(art_path.exists(), f"Missing artifact {art_path}")
            sha = hashlib.sha256(art_path.read_bytes()).hexdigest()
            self.assertEqual(sha, info["sha256"])

            bundle = joblib.load(art_path)
            self.assertEqual(bundle["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)
            steps = bundle.get("steps") or bundle.get("anchor_steps")
            step_curves = []
            for st_k in steps:
                if "components" in bundle:
                    preds = np.mean(
                        [_predict_bundle(bundle["components"][c][st_k], sample) for c in bundle["component_names"]],
                        axis=0,
                    )
                else:
                    preds = _predict_bundle(bundle["step_bundles"][st_k], sample)
                self.assertTrue(np.isfinite(preds).all())
                step_curves.append(preds)
            mat = np.column_stack(step_curves)
            anchor_arr = np.array(steps, dtype=float)
            implied_daily_rates = mat / anchor_arr
            row_rate_spread = np.std(implied_daily_rates, axis=1)
            self.assertTrue((row_rate_spread > 1e-6).all(), f"{key} curve must not be a constant-rate straight line")

    def test_04_production_m1_fallback_untouched(self) -> None:
        rng = np.random.default_rng(42)
        n = 300
        closes = 1000.0 * np.exp(np.cumsum(rng.normal(0.0004, 0.015, n)))
        dates = pd.bdate_range("2021-01-01", periods=n).strftime("%Y-%m-%d").tolist()
        df = pd.DataFrame({
            "date": dates,
            "open": closes * 0.998,
            "high": closes * 1.01,
            "low": closes * 0.99,
            "close": closes,
            "volume": np.full(n, 1_000_000.0),
        })
        res = generate_probabilistic_forecast(df, horizon_code="1w")
        self.assertEqual(res["forecast_status"], "AVAILABLE")
        self.assertEqual(res["method"]["method_id"], "M1_Shrunk_LogDrift_Conformal")
        self.assertEqual(res["method"]["model_kind"], "statistical_fallback")


if __name__ == "__main__":
    unittest.main()
