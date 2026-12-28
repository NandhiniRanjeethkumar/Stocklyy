"""
test_forecast_api.py
====================
Deterministic unit + FastAPI ASGI tests for Task 12.31 Probabilistic Forecasting Engine
and POST /api/technical/forecast. Zero network calls, zero DB dependencies, zero TEST access.
"""

import asyncio
import json
import math
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from ml.technical_agent.core import validate_and_prepare_ohlcv
from ml.technical_agent.forecasting import (
    MANDATORY_FORECAST_DISCLAIMER,
    generate_probabilistic_forecast,
)
from tests.test_technical_agent_service import _build_mock_ohlcv
from tests.test_technical_api import call_asgi


class TestProbabilisticForecasting(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_forecast_1w_and_1m_intervals_widen_and_preserve_ordering(self):
        rows = _build_mock_ohlcv(360, end_date_str="2026-12-01")
        df, _ = validate_and_prepare_ohlcv(rows)

        for horizon_code, expected_steps in (("1w", 5), ("1m", 21)):
            fc = generate_probabilistic_forecast(df, horizon_code=horizon_code, history_window_bars=126)
            self.assertEqual(fc["forecast_status"], "AVAILABLE")
            self.assertEqual(fc["mandatory_disclaimer"], MANDATORY_FORECAST_DISCLAIMER)
            self.assertEqual(fc["horizon_trading_sessions"], expected_steps)
            self.assertEqual(fc["historical_data_cutoff"], "2026-12-01")
            self.assertEqual(len(fc["forecast_points"]), expected_steps)
            self.assertEqual(len(fc["historical_actuals"]), 126)
            self.assertAlmostEqual(
                fc["historical_actuals"][-1]["close"],
                fc["summary_projection"]["cutoff_close"],
                places=4,
            )

            prev_w80 = -1.0
            prev_w95 = -1.0
            for idx, pt in enumerate(fc["forecast_points"]):
                self.assertEqual(pt["step"], idx + 1)
                self.assertGreater(pt["date"], "2026-12-01")
                # Strict interval ordering: 0 < L95 <= L80 <= pt <= U80 <= U95
                self.assertGreater(pt["lower_95"], 0.0)
                self.assertLessEqual(pt["lower_95"], pt["lower_80"])
                self.assertLessEqual(pt["lower_80"], pt["point_estimate"])
                self.assertLessEqual(pt["point_estimate"], pt["upper_80"])
                self.assertLessEqual(pt["upper_80"], pt["upper_95"])

                w80 = pt["upper_80"] - pt["lower_80"]
                w95 = pt["upper_95"] - pt["lower_95"]
                self.assertGreater(w95, w80)
                # Expanding uncertainty bands across horizon steps
                self.assertGreater(w80, prev_w80 * 0.999)
                self.assertGreater(w95, prev_w95 * 0.999)
                prev_w80 = w80
                prev_w95 = w95

            ev = fc["evaluation"]
            self.assertGreater(ev["validation_sample_count"], 0)
            self.assertIsNotNone(ev["mae"])
            self.assertIsNotNone(ev["rmse"])
            self.assertIsNotNone(ev["mase"])
            self.assertIsNotNone(ev["coverage_80_pct"])
            self.assertIsNotNone(ev["coverage_95_pct"])

    def test_endpoint_200_horizon_switch_unauthenticated_401_and_insufficient_history_400(self):
        # 1. Unauthenticated rejected 401
        st_unauth, _, _ = asyncio.run(
            call_asgi(app, "POST", "/api/technical/forecast", json_data={"symbol": "RELIANCE.NS"})
        )
        self.assertEqual(st_unauth, 401)

        fake_user = MagicMock(spec=User)
        fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: fake_user

        # 2. Invalid horizon rejected 422
        st_bad_h, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/forecast",
                json_data={"symbol": "RELIANCE.NS", "horizon": "10y"},
            )
        )
        self.assertEqual(st_bad_h, 422)

        # 3. 150 bars: sufficient for 1w (126), insufficient for 1m (252)
        rows_150 = _build_mock_ohlcv(150, end_date_str="2026-12-01")
        with (
            patch(
                "app.services.forecast_service.get_technical_ohlcv_history",
                return_value={
                    "success": True,
                    "ticker": "RELIANCE.NS",
                    "company_name": "Reliance Industries Ltd",
                    "data": rows_150,
                    "data_source": "Yahoo Finance (mock)",
                },
            ),
            patch(
                "app.services.forecast_service.validate_data_freshness",
                return_value={"freshness_status": "fresh", "is_stale": False},
            ),
        ):
            st_1w, _, body_1w = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "RELIANCE.NS", "market": "NSE", "horizon": "1w", "period": "2y"},
                )
            )
            self.assertEqual(st_1w, 200)
            self.assertEqual(body_1w["forecast_status"], "AVAILABLE")
            self.assertEqual(len(body_1w["forecast_points"]), 5)
            self.assertEqual(body_1w["mandatory_disclaimer"], MANDATORY_FORECAST_DISCLAIMER)
            json.dumps(body_1w, allow_nan=False)

            st_1m, _, body_1m = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "RELIANCE.NS", "market": "NSE", "horizon": "1m", "period": "2y"},
                )
            )
            self.assertEqual(st_1m, 400)
            self.assertEqual(body_1m["forecast_status"], "UNAVAILABLE")
            self.assertEqual(body_1m["error_code"], "INSUFFICIENT_HISTORY")
            self.assertEqual(body_1m["forecast_points"], [])

        # 4. Full 495 bars -> 1m succeeds cleanly with 21 points and identical historical cutoff
        rows_495 = _build_mock_ohlcv(495, end_date_str="2026-12-01")
        with (
            patch(
                "app.services.forecast_service.get_technical_ohlcv_history",
                return_value={
                    "success": True,
                    "ticker": "RELIANCE.NS",
                    "company_name": "Reliance Industries Ltd",
                    "data": rows_495,
                    "data_source": "Yahoo Finance (mock)",
                },
            ),
            patch(
                "app.services.forecast_service.validate_data_freshness",
                return_value={"freshness_status": "fresh", "is_stale": False},
            ),
        ):
            st_495, _, body_495 = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "RELIANCE.NS", "market": "NSE", "horizon": "1m", "period": "2y"},
                )
            )
            self.assertEqual(st_495, 200)
            self.assertEqual(len(body_495["forecast_points"]), 21)
            for p in body_495["forecast_points"]:
                for k in ("point_estimate", "lower_80", "upper_80", "lower_95", "upper_95"):
                    self.assertTrue(math.isfinite(p[k]))

        # 5. Provider error mapped 502 cleanly
        with patch(
            "app.services.forecast_service.get_technical_ohlcv_history",
            return_value={
                "success": False,
                "error_type": "PROVIDER_ERROR",
                "message": "TLS connection reset",
                "data": [],
            },
        ):
            st_502, _, body_502 = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "RELIANCE.NS", "horizon": "1w"},
                )
            )
            self.assertEqual(st_502, 502)
            self.assertEqual(body_502["forecast_status"], "UNAVAILABLE")
            self.assertEqual(body_502["error_code"], "PROVIDER_ERROR")

    def test_model_transparency_reproducibility_and_causal_leakage_safety(self):
        import pandas as pd
        from ml.technical_agent.experiments.task12_35_trained_ml_forecasting.run_ml_forecasting_experiment import (
            FEATURE_NAMES,
            compute_causal_feature_frame,
        )

        # 1. Forecasting determinism & Phase 8 transparency metadata
        rows = _build_mock_ohlcv(320, end_date_str="2026-12-01")
        df, _ = validate_and_prepare_ohlcv(rows)
        fc1 = generate_probabilistic_forecast(df, horizon_code="1m", history_window_bars=126)
        fc2 = generate_probabilistic_forecast(df, horizon_code="1m", history_window_bars=126)
        self.assertEqual(fc1["forecast_points"], fc2["forecast_points"])
        m = fc1["method"]
        self.assertEqual(m["method_id"], "M1_Shrunk_LogDrift_Conformal")
        self.assertEqual(m["model_version"], "m1-phase-e-v1.0")
        self.assertEqual(m["model_kind"], "statistical_fallback")
        self.assertEqual(m["training_data_cutoff"], "2022-06-24")
        self.assertEqual(m["ml_gate_outcome"], "NO VALIDATED ML CHAMPION")
        self.assertEqual(m["prediction_intervals"], ["80%", "95%"])

        # 2. Causal zero-leakage invariance: corrupting future bars (> t) must NEVER alter features <= t
        base_df = pd.DataFrame([
            {
                "Date": r["date"],
                "Symbol": "TESTSYM",
                "Adj_Open": r["open"],
                "Adj_High": r["high"],
                "Adj_Low": r["low"],
                "Adj_Close": r["close"],
                "Adj_Volume": r["volume"],
            }
            for r in rows
        ])
        perturbed_df = base_df.copy()
        cutoff_idx = 260
        perturbed_df.loc[cutoff_idx + 1 :, ["Adj_Open", "Adj_High", "Adj_Low", "Adj_Close"]] *= 3.5
        perturbed_df.loc[cutoff_idx + 1 :, "Adj_Volume"] *= 10.0

        f_base = compute_causal_feature_frame(base_df).iloc[: cutoff_idx + 1][FEATURE_NAMES]
        f_pert = compute_causal_feature_frame(perturbed_df).iloc[: cutoff_idx + 1][FEATURE_NAMES]
        pd.testing.assert_frame_equal(f_base, f_pert)

        # 3. Verify Task 12.36 research governance date cutoff & causal market context loader
        from ml.technical_agent.experiments.task12_36_advanced_ml_research.feature_pipeline import (
            MAX_ALLOWED_DEV_DATE,
            _load_causal_market_context,
        )

        self.assertEqual(MAX_ALLOWED_DEV_DATE, "2022-06-24")
        ctx_df = _load_causal_market_context(["2022-06-20", "2022-06-21", "2022-06-24"])
        self.assertLessEqual(ctx_df["Date"].max(), "2022-06-24")
        self.assertEqual(len(ctx_df), 3)


if __name__ == "__main__":
    unittest.main()
