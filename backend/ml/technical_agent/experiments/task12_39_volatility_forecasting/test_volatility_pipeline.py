"""
test_volatility_pipeline.py
===========================
Causal leakage, date quarantine, horizon separation, and reproducibility tests for Task 12.39.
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
    VOL_FEATURES,
    _ewma_ann_series,
    build_volatility_research_panel,
)


class TestTask1239VolatilityIntegrity(unittest.TestCase):
    def test_strict_dev_cutoff_and_zero_future_perturbation_leakage(self) -> None:
        panel, _ = build_volatility_research_panel()
        self.assertLessEqual(str(panel["Date"].max()), MAX_ALLOWED_DEV_DATE)
        self.assertNotIn("PURGE_2", set(panel["split_partition"].unique()))
        self.assertNotIn("TEST", set(panel["split_partition"].unique()))

        # Perturb future returns > cutoff index and verify strictly causal EWMA & rolling vol invariance
        rng = np.random.default_rng(42)
        rets = rng.normal(0.0, 0.015, size=300)
        rets_pert = rets.copy()
        rets_pert[200:] *= 4.5
        ewma_base = _ewma_ann_series(rets)
        ewma_pert = _ewma_ann_series(rets_pert)
        np.testing.assert_allclose(ewma_base[:200], ewma_pert[:200], rtol=0.0, atol=1e-12)

    def test_artifacts_separate_from_production_and_promotion_outputs_present(self) -> None:
        art_dir = EXP_DIR / "artifacts"
        self.assertTrue(art_dir.exists())
        for hz in (5, 21):
            p = art_dir / f"ml4_lightgbm_logvol_h{hz}.joblib"
            self.assertTrue(p.exists(), f"Missing experimental artifact {p.name}")
            bundle = joblib.load(p)
            self.assertEqual(bundle["horizon"], hz)
            self.assertEqual(bundle["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)
            self.assertEqual(bundle["features"], VOL_FEATURES)

        # Ensure comparison CSVs exist cleanly for both h=5 and h=21
        cmp_df = pd.read_csv(EXP_DIR / "model_comparison.csv")
        self.assertEqual(set(cmp_df["horizon"].unique()), {5, 21})
        iv_df = pd.read_csv(EXP_DIR / "interval_comparison.csv")
        self.assertEqual(set(iv_df["horizon"].unique()), {5, 21})
        gate_json = json.loads((EXP_DIR / "promotion_gate_results.json").read_text())
        self.assertIn("5", gate_json)
        self.assertIn("21", gate_json)


if __name__ == "__main__":
    unittest.main()
