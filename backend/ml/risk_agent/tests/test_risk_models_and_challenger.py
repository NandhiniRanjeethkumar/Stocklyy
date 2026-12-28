"""
test_risk_models_and_challenger.py
==================================
Task 15.3 automated verification tests for:
  - Metrics, Kupiec/Christoffersen tests, ECE & QLIKE invariants
  - Causal HistSim/CF lookahead safety under future crash perturbation
  - Saved promoted model artifacts (.joblib) SHA256 integrity & inference sanity
  - Promotion gate JSON/CSV deliverables completeness
  - Devil's Advocate contradiction rules across conflicting and aligned snapshots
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

TESTS_DIR = Path(__file__).resolve().parent
RISK_DIR = TESTS_DIR.parent
BACKEND_DIR = RISK_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.risk_agent.config import MAX_ALLOWED_DEV_DATE, PROCESSED_DATA_DIR, REPORTS_DIR  # noqa: E402
from ml.risk_agent.devils_advocate_design import (  # noqa: E402
    CrossAgentRiskSnapshot,
    evaluate_devils_advocate_rules,
)
from ml.risk_agent.garch_and_tail_estimators import compute_rolling_histsim_and_cf  # noqa: E402
from ml.risk_agent.risk_models_metrics import (  # noqa: E402
    evaluate_tail_var_cvar,
    expected_calibration_error,
    qlike_loss,
)

ARTIFACTS_DIR = RISK_DIR / "artifacts"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


class TestRiskModelsAndDevilsAdvocate(unittest.TestCase):
    def test_qlike_ece_and_cvar_metrics_invariants(self):
        # QLIKE is strictly 0 when prediction == truth and > 0 otherwise
        yt = np.array([0.20, 0.35, 0.50])
        self.assertAlmostEqual(qlike_loss(yt, yt), 0.0, places=8)
        self.assertGreater(qlike_loss(yt, np.array([0.40, 0.20, 0.25])), 0.0)

        # Perfect calibration -> ECE == 0.0
        y_bin = np.array([0, 0, 1, 1, 0, 1, 0, 1])
        p_perf = np.array([0.0, 0.0, 1.0, 1.0, 0.0, 1.0, 0.0, 1.0])
        self.assertAlmostEqual(expected_calibration_error(y_bin, p_perf), 0.0, places=8)

        # Tail evaluator handles exact negative ordering CVaR <= VaR
        rets = np.linspace(-0.20, 0.10, 100)
        var_p = np.full(100, -0.10)
        cvar_p = np.full(100, -0.15)
        res = evaluate_tail_var_cvar(rets, var_p, cvar_p, alpha=0.05)
        self.assertGreater(res["VaR_BreachRate_Pct"], 0.0)
        self.assertGreater(res["ES_Severity_Ratio"], 0.0)
        self.assertIn("Kupiec_LR", res)
        self.assertIn("Christoffersen_CC_LR", res)

    def test_histsim_and_cf_baselines_have_zero_future_leakage(self):
        rng = np.random.default_rng(42)
        daily_a = rng.normal(0.0, 0.015, size=360)
        daily_b = daily_a.copy()
        daily_b[320:] = -0.12  # future crash after index 319

        cum_a = pd.Series(daily_a).rolling(5).sum().shift(-5).to_numpy()
        cum_b = pd.Series(daily_b).rolling(5).sum().shift(-5).to_numpy()
        ewma = np.full(360, 0.24)

        res_a = compute_rolling_histsim_and_cf(cum_a, ewma, daily_a, horizon=5, alpha=0.05)
        res_b = compute_rolling_histsim_and_cf(cum_b, ewma, daily_b, horizon=5, alpha=0.05)

        # Up to index 314, returns [t+1..t+5] do not touch index 320+; HistSim & CF at t=300..314 must match identically
        np.testing.assert_allclose(res_a["hs_var"][:315], res_b["hs_var"][:315], equal_nan=True)
        np.testing.assert_allclose(res_a["cf_var"][:315], res_b["cf_var"][:315], equal_nan=True)

    def test_deliverable_reports_artifacts_and_sha256_integrity(self):
        expected_reports = [
            "volatility_model_comparison.csv",
            "volatility_by_fold.csv",
            "volatility_crisis_and_regime.csv",
            "downside_prob_model_comparison.csv",
            "downside_prob_by_fold.csv",
            "downside_prob_crisis_and_regime.csv",
            "tail_risk_backtesting.csv",
            "tail_risk_by_fold.csv",
            "tail_risk_crisis_and_regime.csv",
            "drawdown_model_comparison.csv",
            "drawdown_by_fold.csv",
            "drawdown_crisis_and_regime.csv",
            "promotion_gate_results.json",
        ]
        for fname in expected_reports:
            self.assertTrue((REPORTS_DIR / fname).exists(), f"Missing report: {fname}")

        gates = json.loads((REPORTS_DIR / "promotion_gate_results.json").read_text(encoding="utf-8"))
        self.assertFalse(gates["test_and_purge2_accessed"])
        self.assertEqual(gates["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)
        self.assertEqual(gates["random_seed"], 42)

        manifest_df = pd.read_csv(ARTIFACTS_DIR / "artifact_sha256_manifest.csv")
        self.assertGreaterEqual(len(manifest_df), 1)
        for row in manifest_df.itertuples(index=False):
            p = Path(row.path)
            self.assertTrue(p.exists())
            self.assertEqual(_sha256(p), row.sha256)

        # Test promoted 21d Volatility ensemble artifact inference on real dev sample rows
        vol_art_path = ARTIFACTS_DIR / "risk_vol_m3_gjr_lgbm_ensemble_h21.joblib"
        if vol_art_path.exists():
            bundle = joblib.load(vol_art_path)
            self.assertEqual(bundle["horizon"], 21)
            self.assertEqual(bundle["max_allowed_dev_date"], MAX_ALLOWED_DEV_DATE)
            sample = pd.read_csv(PROCESSED_DATA_DIR / "nse_risk_features_dev.csv", nrows=50).tail(5).copy()
            sample["_dev_log_gjr_vol_h21"] = np.log(np.maximum(sample["ewma_30_ann"].fillna(0.25), 0.05))
            X_s = bundle["imputer"].transform(sample[bundle["features"]])
            pred_var = bundle["lgbm_gamma_model"].predict(X_s)
            pred_vol = np.sqrt(np.clip(pred_var, 1e-6, 6.25))
            self.assertTrue(np.all(np.isfinite(pred_vol)))
            self.assertTrue(np.all(pred_vol > 0.0))

        # Test promoted 5d 5% Tail EVT artifact invariants
        tail_art_path = ARTIFACTS_DIR / "risk_tail_h5_alpha5_m1_gjr_garch_t_evt.joblib"
        if tail_art_path.exists():
            tbundle = joblib.load(tail_art_path)
            self.assertEqual(tbundle["horizon"], 5)
            self.assertGreater(tbundle["z_es_evt"], tbundle["z_var_evt"])
            self.assertGreater(tbundle["z_var_evt"], 0.0)

    def test_devils_advocate_challenges_contradictions_and_handles_missing_safely(self):
        # Conflicting optimistic signals across all 5 rules
        conflicting = CrossAgentRiskSnapshot(
            symbol="YESBANK.NS",
            horizon_sessions=21,
            forecast_expected_return_pct=4.5,
            technical_trend="UPWARD",
            fundamental_profitability_class="Profitable",
            debt_to_equity=2.4,
            current_ratio=0.75,
            revenue_growth_yoy_pct=-8.2,
            fundamental_data_quality="WARNING",
            news_sentiment_label="POSITIVE",
            news_confidence=0.88,
            forecast_vol_ann_pct=52.0,
            vol_ratio_20_60=1.45,
            prob_loss_ge_5pct=0.34,
            prob_dd_ge_10pct=0.41,
            var_5pct_pct=-14.2,
            cvar_5pct_pct=-22.5,
            drawdown_52w_pct=-31.0,
            downside_beta_60d=1.65,
            vix_level=28.4,
        )
        res = evaluate_devils_advocate_rules(conflicting)
        self.assertEqual(res["overall_challenge_level"], "SEVERE_CONTRADICTION")
        self.assertEqual(res["challenge_count"], 5)
        rule_ids = {c["rule_id"] for c in res["challenges"]}
        self.assertEqual(
            rule_ids,
            {
                "DA_01_BULLISH_TECH_VS_HIGH_DOWNSIDE_PROB",
                "DA_02_PROFITABLE_VS_BALANCE_SHEET_STRAIN",
                "DA_03_POSITIVE_NEWS_VS_ELEVATED_MARKET_STRESS",
                "DA_04_UPSIDE_VS_ASYMMETRIC_TAIL_LOSS",
                "DA_05_OUTLOOK_VS_SYSTEMIC_DOWNSIDE_EXPOSURE",
            },
        )

        # Low-risk aligned snapshot -> zero false challenges
        calm = CrossAgentRiskSnapshot(
            symbol="TCS.NS",
            horizon_sessions=21,
            forecast_expected_return_pct=2.2,
            technical_trend="UPWARD",
            fundamental_profitability_class="Highly Profitable",
            debt_to_equity=0.05,
            current_ratio=2.8,
            revenue_growth_yoy_pct=12.4,
            news_sentiment_label="POSITIVE",
            forecast_vol_ann_pct=19.0,
            vol_ratio_20_60=0.92,
            prob_loss_ge_5pct=0.11,
            prob_dd_ge_10pct=0.14,
            var_5pct_pct=-4.8,
            cvar_5pct_pct=-6.9,
            drawdown_52w_pct=-4.0,
            downside_beta_60d=0.72,
            vix_level=14.5,
        )
        calm_res = evaluate_devils_advocate_rules(calm)
        self.assertEqual(calm_res["overall_challenge_level"], "ALIGNED_NO_MAJOR_CONFLICT")
        self.assertEqual(calm_res["challenge_count"], 0)

        # Missing/None metrics must NOT trigger fabricated challenges or false ALIGNED status
        sparse = CrossAgentRiskSnapshot(symbol="UNKNOWN.NS")
        sparse_res = evaluate_devils_advocate_rules(sparse)
        self.assertEqual(sparse_res["challenge_count"], 0)
        self.assertEqual(sparse_res["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(sparse_res["overall_challenge_level"], "INSUFFICIENT_DATA")

    def test_devils_advocate_critical_and_high_bug_regressions(self):
        from backend.app.services.risk_agent_service import evaluate_devils_advocate_from_outputs

        # 1. Live production COMPLETE state: all 4 upstream agents + deterministic risk evidence,
        #    ML downside probabilities remain None (unpromoted in Task 15.3) -> MUST be COMPLETE & ALIGNED
        live_complete = CrossAgentRiskSnapshot(
            symbol="INFY.NS",
            horizon_sessions=21,
            forecast_expected_return_pct=0.8,
            technical_trend="NEUTRAL",
            fundamental_profitability_class="Strong",
            debt_to_equity=0.1,
            current_ratio=2.4,
            revenue_growth_yoy_pct=9.0,
            fundamental_data_quality="GOOD",
            news_sentiment_label="NEUTRAL",
            news_confidence=0.72,
            forecast_vol_ann_pct=18.0,
            vol_ratio_20_60=0.95,
            prob_loss_ge_5pct=None,
            prob_dd_ge_10pct=None,
            var_5pct_pct=-3.5,
            cvar_5pct_pct=-4.8,
            drawdown_52w_pct=-5.0,
            downside_beta_60d=0.8,
            vix_level=13.0,
            downside_semivol_20d_ann_pct=12.0,
            hist_dd21_p10_pct=-4.0,
            historical_loss_ge5pct_freq_pct=5.0,
        )
        r_live = evaluate_devils_advocate_rules(live_complete)
        self.assertEqual(r_live["data_completeness_status"], "COMPLETE")
        self.assertEqual(r_live["overall_challenge_level"], "ALIGNED_NO_MAJOR_CONFLICT")
        self.assertEqual(r_live["challenge_count"], 0)
        # Informational ML disclosure remains transparently visible
        self.assertTrue(any("ML downside probabilities unavailable" in n for n in r_live["incomplete_data_notices"]))

        # 2. Optimistic upstream agents with NO risk metrics -> MUST NOT be COMPLETE or ALIGNED
        no_risk = CrossAgentRiskSnapshot(
            symbol="AAPL",
            horizon_sessions=21,
            forecast_expected_return_pct=5.0,
            technical_trend="UPWARD",
            fundamental_profitability_class="Highly Profitable",
            news_sentiment_label="POSITIVE",
            news_confidence=0.9,
        )
        r_no_risk = evaluate_devils_advocate_rules(no_risk)
        self.assertEqual(r_no_risk["data_completeness_status"], "PARTIAL_UPSTREAM_DATA")
        self.assertEqual(r_no_risk["overall_challenge_level"], "INSUFFICIENT_DATA")
        self.assertEqual(r_no_risk["challenge_count"], 0)
        self.assertTrue(any("Quantitative Risk Agent metrics unavailable" in n for n in r_no_risk["incomplete_data_notices"]))

        # 3. DA_02 must NOT fire on "Unprofitable" / "Non-Profitable" / "Weak"
        for bad_label in ("Unprofitable", "Non-Profitable", "Not Profitable", "Weak"):
            r_unprof = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
                symbol="LOSS.NS",
                fundamental_profitability_class=bad_label,
                debt_to_equity=2.5,
                current_ratio=0.6,
                revenue_growth_yoy_pct=-15.0,
                technical_trend="NEUTRAL",
                forecast_expected_return_pct=0.2,
                news_sentiment_label="NEUTRAL",
                forecast_vol_ann_pct=30.0,
            ))
            self.assertFalse(
                any(c["rule_id"] == "DA_02_PROFITABLE_VS_BALANCE_SHEET_STRAIN" for c in r_unprof["challenges"]),
                msg=f"Unexpected DA_02 challenge for '{bad_label}'",
            )

        # 4. Partial upstream data with revenue_growth_yoy_pct, current_ratio, or debt_to_equity=0.0
        for snap in (
            CrossAgentRiskSnapshot(symbol="R1.NS", revenue_growth_yoy_pct=12.0),
            CrossAgentRiskSnapshot(symbol="R2.NS", current_ratio=0.5),
            CrossAgentRiskSnapshot(symbol="R3.NS", debt_to_equity=0.0),
        ):
            r_part = evaluate_devils_advocate_rules(snap)
            self.assertEqual(r_part["data_completeness_status"], "PARTIAL_UPSTREAM_DATA")
            self.assertEqual(r_part["overall_challenge_level"], "INSUFFICIENT_DATA")

        # 5. Sentinel labels ("INSUFFICIENT_DATA", "UNAVAILABLE") normalized to missing
        r_sent = evaluate_devils_advocate_from_outputs(
            symbol="SENT.NS",
            horizon_sessions=21,
            risk_result={"historical_risk_metrics": {"rv_20d_ann_pct": 20.0}},
            upstream_outputs={
                "technical": {"success": True, "trend_analysis": {"classification": "INSUFFICIENT_DATA"}},
                "news_sentiment": {
                    "success": True,
                    "sentiment_status": "AVAILABLE",
                    "summary": {"overall": {"dominant_label": "UNAVAILABLE"}},
                },
            },
        )
        self.assertEqual(r_sent["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(r_sent["overall_challenge_level"], "INSUFFICIENT_DATA")

        # 6. Empty agent output dicts -> NO_UPSTREAM_AGENTS + INSUFFICIENT_DATA
        r_empty = evaluate_devils_advocate_from_outputs(
            symbol="EMPTY.NS",
            horizon_sessions=21,
            risk_result={},
            upstream_outputs={"fundamental": {}, "technical": {}, "forecast": {}, "news_sentiment": {}},
        )
        self.assertEqual(r_empty["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(r_empty["overall_challenge_level"], "INSUFFICIENT_DATA")
        self.assertEqual(r_empty["challenge_count"], 0)

        # 7. news_confidence=0.0 must render 0.00, NOT 'N/A'
        r_conf0 = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="NEWS0.NS",
            news_sentiment_label="POSITIVE",
            news_confidence=0.0,
            drawdown_52w_pct=-25.0,
        ))
        self.assertEqual(r_conf0["challenge_count"], 1)
        self.assertIn("conf=0.00", r_conf0["challenges"][0]["optimistic_claim"])
        self.assertNotIn("N/A", r_conf0["challenges"][0]["optimistic_claim"])

    def test_devils_advocate_inter_agent_rules_da06_to_da09(self):
        # 1. DA_06: Bearish Technical vs Positive News (with real confidence & zero confidence)
        r_da06 = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="TCS.NS",
            horizon_sessions=21,
            technical_trend="DOWNWARD",
            news_sentiment_label="POSITIVE",
            news_confidence=0.82,
            forecast_expected_return_pct=0.4,
            fundamental_profitability_class="Moderate",
            forecast_vol_ann_pct=20.0,
        ))
        self.assertEqual(r_da06["data_completeness_status"], "COMPLETE")
        da06 = [c for c in r_da06["challenges"] if c["rule_id"] == "DA_06_BEARISH_TECH_VS_POSITIVE_NEWS"]
        self.assertEqual(len(da06), 1)
        self.assertEqual(da06[0]["severity"], "MEDIUM")
        self.assertIn("conf=0.82", da06[0]["optimistic_claim"])
        self.assertIn("DOWNWARD", da06[0]["risk_counter_evidence"])

        r_da06_zero = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="TCS.NS",
            technical_trend="BEARISH",
            news_sentiment_label="POSITIVE",
            news_confidence=0.0,
        ))
        da06_z = [c for c in r_da06_zero["challenges"] if c["rule_id"] == "DA_06_BEARISH_TECH_VS_POSITIVE_NEWS"]
        self.assertEqual(len(da06_z), 1)
        self.assertIn("conf=0.00", da06_z[0]["optimistic_claim"])

        # 2. DA_07: Bidirectional Forecast vs Technical (>= 1.5% threshold; ignores minor noise)
        r_da07_bull = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="INFY.NS",
            horizon_sessions=21,
            technical_trend="DOWNWARD",
            forecast_expected_return_pct=2.8,
            fundamental_profitability_class="Moderate",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=22.0,
        ))
        da07_b = [c for c in r_da07_bull["challenges"] if c["rule_id"] == "DA_07_FORECAST_VS_TECHNICAL_DIRECTION"]
        self.assertEqual(len(da07_b), 1)
        self.assertEqual(da07_b[0]["severity"], "MEDIUM")
        self.assertIn("+2.80%", da07_b[0]["optimistic_claim"])
        self.assertIn("DOWNWARD", da07_b[0]["risk_counter_evidence"])

        r_da07_rev = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="INFY.NS",
            horizon_sessions=21,
            technical_trend="UPWARD",
            forecast_expected_return_pct=-2.4,
            fundamental_profitability_class="Moderate",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=22.0,
        ))
        da07_r = [c for c in r_da07_rev["challenges"] if c["rule_id"] == "DA_07_FORECAST_VS_TECHNICAL_DIRECTION"]
        self.assertEqual(len(da07_r), 1)
        self.assertEqual(da07_r[0]["severity"], "MEDIUM")
        self.assertIn("UPWARD", da07_r[0]["optimistic_claim"])
        self.assertIn("-2.40%", da07_r[0]["risk_counter_evidence"])

        # Minor fluctuations (< 1.5%) must NOT trigger DA_07
        r_da07_minor = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="INFY.NS",
            horizon_sessions=21,
            technical_trend="DOWNWARD",
            forecast_expected_return_pct=1.1,
            fundamental_profitability_class="Moderate",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=22.0,
        ))
        self.assertFalse(any(c["rule_id"] == "DA_07_FORECAST_VS_TECHNICAL_DIRECTION" for c in r_da07_minor["challenges"]))

        # 3. DA_08: Positive Fundamental vs Negative News — LOW divergence by default, escalates to MEDIUM with evidence
        r_da08_low = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="HDFCBANK.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Highly Profitable",
            news_sentiment_label="NEGATIVE",
            news_confidence=0.52,
            technical_trend="MIXED",
            forecast_expected_return_pct=0.5,
            forecast_vol_ann_pct=18.0,
            drawdown_52w_pct=-6.0,
            vol_ratio_20_60=1.0,
        ))
        self.assertEqual(r_da08_low["data_completeness_status"], "COMPLETE")
        da08_l = [c for c in r_da08_low["challenges"] if c["rule_id"] == "DA_08_POSITIVE_FUNDAMENTAL_VS_NEGATIVE_NEWS"]
        self.assertEqual(len(da08_l), 1)
        self.assertEqual(da08_l[0]["severity"], "LOW")
        self.assertEqual(r_da08_low["overall_challenge_level"], "MODERATE_CAUTION")
        self.assertIn("can coexist", da08_l[0]["explanation"])

        r_da08_med = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="HDFCBANK.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Highly Profitable",
            news_sentiment_label="NEGATIVE",
            news_confidence=0.81,
            technical_trend="MIXED",
            forecast_expected_return_pct=0.5,
            forecast_vol_ann_pct=18.0,
            drawdown_52w_pct=-18.5,
            vol_ratio_20_60=1.30,
        ))
        da08_m = [c for c in r_da08_med["challenges"] if c["rule_id"] == "DA_08_POSITIVE_FUNDAMENTAL_VS_NEGATIVE_NEWS"]
        self.assertEqual(len(da08_m), 1)
        self.assertEqual(da08_m[0]["severity"], "MEDIUM")
        self.assertIn("0.81", da08_m[0]["risk_counter_evidence"])
        self.assertIn("-18.5%", da08_m[0]["risk_counter_evidence"])

        # 4. DA_09: Bidirectional Fundamental vs Forecast (>= 2.0% threshold)
        r_da09_pos_fund = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="AAPL",
            horizon_sessions=21,
            fundamental_profitability_class="Strong",
            forecast_expected_return_pct=-3.5,
            technical_trend="MIXED",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=20.0,
        ))
        da09_p = [c for c in r_da09_pos_fund["challenges"] if c["rule_id"] == "DA_09_FUNDAMENTAL_VS_FORECAST_DIVERGENCE"]
        self.assertEqual(len(da09_p), 1)
        self.assertEqual(da09_p[0]["severity"], "MEDIUM")
        self.assertIn("Strong", da09_p[0]["optimistic_claim"])
        self.assertIn("-3.50%", da09_p[0]["risk_counter_evidence"])

        r_da09_weak_fund = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="WEAK.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Unprofitable",
            forecast_expected_return_pct=4.2,
            technical_trend="MIXED",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=20.0,
        ))
        da09_w = [c for c in r_da09_weak_fund["challenges"] if c["rule_id"] == "DA_09_FUNDAMENTAL_VS_FORECAST_DIVERGENCE"]
        self.assertEqual(len(da09_w), 1)
        self.assertEqual(da09_w[0]["severity"], "MEDIUM")
        self.assertIn("+4.20%", da09_w[0]["optimistic_claim"])
        self.assertIn("Unprofitable", da09_w[0]["risk_counter_evidence"])

        # Insignificant forecast (< 2.0%) must NOT trigger DA_09
        r_da09_minor = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="WEAK.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Unprofitable",
            forecast_expected_return_pct=1.4,
            technical_trend="MIXED",
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=20.0,
        ))
        self.assertFalse(any(c["rule_id"] == "DA_09_FUNDAMENTAL_VS_FORECAST_DIVERGENCE" for c in r_da09_minor["challenges"]))

        # 5. Missing/sentinel/neutral values must NOT trigger any of DA_06..DA_09
        r_neutral = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="CALM.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Moderate",
            technical_trend="MIXED",
            forecast_expected_return_pct=0.0,
            news_sentiment_label="NEUTRAL",
            forecast_vol_ann_pct=18.0,
        ))
        self.assertEqual(r_neutral["data_completeness_status"], "COMPLETE")
        self.assertEqual(r_neutral["overall_challenge_level"], "ALIGNED_NO_MAJOR_CONFLICT")
        self.assertEqual(r_neutral["challenge_count"], 0)

        r_sentinel = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="MISS.NS",
            fundamental_profitability_class="UNAVAILABLE",
            technical_trend="INSUFFICIENT_DATA",
            news_sentiment_label="UNAVAILABLE",
            forecast_expected_return_pct=None,
        ))
        self.assertEqual(r_sentinel["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(r_sentinel["overall_challenge_level"], "INSUFFICIENT_DATA")
        self.assertEqual(r_sentinel["challenge_count"], 0)

        # 6. Combined fire produces unique rule IDs (zero duplicates)
        r_combo = evaluate_devils_advocate_rules(CrossAgentRiskSnapshot(
            symbol="COMBO.NS",
            horizon_sessions=21,
            fundamental_profitability_class="Highly Profitable",
            technical_trend="DOWNWARD",
            forecast_expected_return_pct=3.0,
            news_sentiment_label="POSITIVE",
            news_confidence=0.75,
            forecast_vol_ann_pct=18.0,
            drawdown_52w_pct=-5.0,
            var_5pct_pct=-3.0,
            cvar_5pct_pct=-4.5,
            downside_beta_60d=0.9,
            vix_level=14.0,
        ))
        ids = [c["rule_id"] for c in r_combo["challenges"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("DA_06_BEARISH_TECH_VS_POSITIVE_NEWS", ids)
        self.assertIn("DA_07_FORECAST_VS_TECHNICAL_DIRECTION", ids)


if __name__ == "__main__":
    unittest.main()
