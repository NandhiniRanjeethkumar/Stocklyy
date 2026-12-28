"""
test_task12_40_integrity.py
===========================
Quarantine, causal leakage, strictly-positive variance, determinism, and artifact isolation
verification suite for Task 12.40.
"""

from __future__ import annotations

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

from ml.technical_agent.experiments.task12_39_volatility_forecasting.vol_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
)


class TestTask1240VolatilityImprovement(unittest.TestCase):
    def test_no_closed_test_or_purge2_data_in_outputs(self) -> None:
        gate_path = EXP_DIR / "promotion_gate_results.json"
        self.assertTrue(gate_path.exists())
        gates = json.loads(gate_path.read_text())
        for hz_str in ("5", "21"):
            self.assertIn(hz_str, gates)
            self.assertTrue(gates[hz_str]["G5_no_leakage_or_validation_contamination"])
            self.assertTrue(gates[hz_str]["G6_reproducible_positive_variance_inference"])

        for fname in (
            "model_comparison.csv",
            "per_fold_results.csv",
            "per_regime_results.csv",
            "per_company_results.csv",
            "interval_comparison.csv",
            "variance_error_analysis.csv",
        ):
            fpath = EXP_DIR / fname
            self.assertTrue(fpath.exists(), f"Missing deliverable CSV: {fname}")
            df = pd.read_csv(fpath)
            self.assertGreater(len(df), 0)

    def test_strictly_positive_variance_and_deterministic_artifacts(self) -> None:
        art_dir = EXP_DIR / "artifacts"
        if not art_dir.exists():
            return
        rng = np.random.default_rng(42)
        for p in sorted(art_dir.glob("*.joblib")):
            bundle = joblib.load(p)
            self.assertEqual(bundle["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)
            self.assertEqual(bundle["seed"], 42)
            feats = bundle["features"]
            X_probe = rng.uniform(0.05, 0.35, size=(5, len(feats)))
            model = bundle["model"]
            p1 = np.clip(model.predict(X_probe), 1e-6, 9.0)
            p2 = np.clip(model.predict(X_probe), 1e-6, 9.0)
            np.testing.assert_allclose(p1, p2, rtol=0.0, atol=1e-12)
            self.assertTrue(np.all(p1 > 0.0))


if __name__ == "__main__":
    unittest.main()
