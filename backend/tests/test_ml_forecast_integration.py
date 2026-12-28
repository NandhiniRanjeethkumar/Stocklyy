"""
test_ml_forecast_integration.py
==============================
Unit, ASGI integration, and regression tests for Task 12.44:
Validates integration of Task 12.43 ML models (1w HistGB L1 All75, 1m LightGBM Huber Stat49)
into `POST /api/technical/forecast` with atomic M1 fallback, dependency/checksum safety,
NSE market context alignment, non-NSE fallback, missing/stale context fallback, and provider failures.
"""

import asyncio
import json
import math
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid

import numpy as np
import pandas as pd

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from app.schemas.forecast import TechnicalForecastResponse
from ml.technical_agent.core import validate_and_prepare_ohlcv
from ml.technical_agent.forecasting import (
    MANDATORY_FORECAST_DISCLAIMER,
    generate_probabilistic_forecast,
)
from ml.technical_agent.ml_forecasting import (
    ML_MODEL_REGISTRY,
    clear_ml_bundle_cache,
)
from ml.technical_agent.price_features import (
    PRICE_FEATURES,
    STATIONARY_FEATURES,
    compute_single_stock_price_features,
    resolve_nse_sector_index,
)
from tests.test_technical_agent_service import _build_mock_ohlcv
from tests.test_technical_api import call_asgi


def _build_index_ohlcv(n_bars: int, base_price: float, vol_scale: float, end_date_str: str = "2026-12-01"):
    rows = _build_mock_ohlcv(n_bars, end_date_str=end_date_str)
    # Rescale deterministically to realistic index / VIX ranges while keeping valid OHLC envelope
    out = []
    first_c = rows[0]["close"]
    for i, r in enumerate(rows):
        ratio = r["close"] / first_c
        c_new = max(5.0, base_price * (1.0 + vol_scale * (ratio - 1.0) + 0.02 * math.sin(i * 0.15)))
        out.append({
            "date": r["date"],
            "open": round(c_new * 0.996, 4),
            "high": round(c_new * 1.012, 4),
            "low": round(c_new * 0.988, 4),
            "close": round(c_new, 4),
            "volume": 0.0 if base_price < 50 else 500000.0,
        })
    return out


class TestMLForecastIntegration(unittest.TestCase):
    def setUp(self):
        clear_ml_bundle_cache()
        fake_user = MagicMock(spec=User)
        fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: fake_user

    def tearDown(self):
        app.dependency_overrides.clear()
        clear_ml_bundle_cache()

    def _mock_provider_with_context(
        self,
        *,
        stock_symbol: str,
        stock_rows,
        nifty_rows=None,
        vix_rows=None,
        sector_rows=None,
        vix_error: bool = False,
        nifty_stale_date: str = None,
    ):
        def _fake_fetch(ticker, period="2y"):
            if ticker == stock_symbol:
                return {
                    "success": True,
                    "ticker": ticker,
                    "company_name": f"{ticker} Ltd",
                    "sector": "Energy",
                    "data": stock_rows,
                    "data_source": "Yahoo Finance (mock)",
                }
            if ticker == "^NSEI":
                rows_use = nifty_rows if nifty_rows is not None else _build_index_ohlcv(320, 22500.0, 0.8)
                if nifty_stale_date:
                    rows_use = _build_index_ohlcv(len(rows_use), 22500.0, 0.8, end_date_str=nifty_stale_date)
                return {"success": True, "ticker": ticker, "data": rows_use, "data_source": "Yahoo Finance (mock)"}
            if ticker == "^INDIAVIX":
                if vix_error:
                    return {"success": False, "error_type": "PROVIDER_ERROR", "message": "VIX feed unavailable", "data": []}
                rows_use = vix_rows if vix_rows is not None else _build_index_ohlcv(320, 15.5, 0.5)
                return {"success": True, "ticker": ticker, "data": rows_use, "data_source": "Yahoo Finance (mock)"}
            # Sector index
            rows_use = sector_rows if sector_rows is not None else _build_index_ohlcv(320, 38000.0, 0.9)
            return {"success": True, "ticker": ticker, "data": rows_use, "data_source": "Yahoo Finance (mock)"}

        return _fake_fetch

    def test_01_feature_pipeline_parity_with_task12_43(self):
        """Verify live `compute_single_stock_price_features` matches offline Task 12.43 definitions bit-for-bit."""
        from ml.technical_agent.experiments.task12_43_price_forecasting.price_feature_pipeline import (
            PRICE_FEATURES as OFFLINE_PRICE_FEATURES,
        )
        from ml.technical_agent.experiments.task12_43_price_forecasting.run_price_forecasting_suite import (
            STATIONARY_FEATURES as OFFLINE_STAT_FEATURES,
        )

        self.assertEqual(PRICE_FEATURES, OFFLINE_PRICE_FEATURES)
        self.assertEqual(STATIONARY_FEATURES, OFFLINE_STAT_FEATURES)
        self.assertEqual(len(PRICE_FEATURES), 76)
        self.assertEqual(len(STATIONARY_FEATURES), 49)
        self.assertEqual(resolve_nse_sector_index("RELIANCE.NS"), "^CNXENERGY")
        self.assertEqual(resolve_nse_sector_index("TCS.NS"), "^CNXIT")
        self.assertEqual(resolve_nse_sector_index("UNKNOWN_CUSTOM.NS", yahoo_sector="Healthcare"), "^CNXPHARMA")

        # Compare live feature dataframe at causal index against truncated dataframe (zero future leakage)
        stock_rows = _build_mock_ohlcv(300, end_date_str="2022-06-24")
        nifty_rows = _build_index_ohlcv(300, 16500.0, 0.8, end_date_str="2022-06-24")
        vix_rows = _build_index_ohlcv(300, 18.0, 0.6, end_date_str="2022-06-24")
        sec_rows = _build_index_ohlcv(300, 26000.0, 0.9, end_date_str="2022-06-24")

        s_df, _ = validate_and_prepare_ohlcv(stock_rows)
        n_df, _ = validate_and_prepare_ohlcv(nifty_rows)
        v_df, _ = validate_and_prepare_ohlcv(vix_rows)
        sec_df, _ = validate_and_prepare_ohlcv(sec_rows)

        full_feats = compute_single_stock_price_features(s_df, n_df, v_df, sec_df, already_adjusted=True)
        trunc_feats = compute_single_stock_price_features(
            s_df.iloc[:250].copy(), n_df.iloc[:250].copy(), v_df.iloc[:250].copy(), sec_df.iloc[:250].copy(), already_adjusted=True
        )
        pd.testing.assert_frame_equal(full_feats.iloc[:250][PRICE_FEATURES], trunc_feats[PRICE_FEATURES])
        self.assertTrue((full_feats.iloc[-1][[c for c in PRICE_FEATURES if c.startswith("cs_rank_")]] == 0.0).all())
        self.assertTrue(np.isfinite(full_feats.iloc[-1][PRICE_FEATURES].to_numpy(dtype=np.float64)).all())

    def test_02_nse_1w_and_1m_serve_validated_ml_models(self):
        """POST /api/technical/forecast serves ML10 (1w) & ML7 (1m) cleanly for NSE tickers with valid context."""
        stock_rows = _build_mock_ohlcv(320, end_date_str="2026-12-01")
        fake_fetch = self._mock_provider_with_context(stock_symbol="RELIANCE.NS", stock_rows=stock_rows)

        with (
            patch("app.services.forecast_service.get_technical_ohlcv_history", side_effect=fake_fetch),
            patch(
                "app.services.forecast_service.validate_data_freshness",
                return_value={"freshness_status": "fresh", "is_stale": False, "missed_weekdays": 0},
            ),
        ):
            for horizon, exp_steps, exp_id, exp_ver, exp_pm in [
                ("1w", 5, "ML10_HistGB_L1_All75", "task12_43-hgb-l1-1w-v1.0", "direct_multistep_log_return_ml"),
                ("1m", 21, "ML7_LightGBM_Huber_Stat", "task12_43-lgbm-huber-1m-v1.0", "anchor_pchip_interpolated_log_return_ml"),
            ]:
                st, _, body = asyncio.run(
                    call_asgi(
                        app,
                        "POST",
                        "/api/technical/forecast",
                        json_data={"symbol": "RELIANCE.NS", "market": "NSE", "horizon": horizon, "period": "2y"},
                    )
                )
                self.assertEqual(st, 200)
                parsed = TechnicalForecastResponse(**body)
                self.assertEqual(parsed.forecast_status, "AVAILABLE")
                self.assertEqual(parsed.mandatory_disclaimer, MANDATORY_FORECAST_DISCLAIMER)
                self.assertEqual(len(parsed.forecast_points), exp_steps)
                self.assertEqual(parsed.method.model_kind, "trained_ml")
                self.assertEqual(parsed.method.method_id, exp_id)
                self.assertEqual(parsed.method.model_version, exp_ver)
                self.assertEqual(parsed.method.horizon, horizon)
                self.assertEqual(parsed.method.prediction_method, exp_pm)
                self.assertIsNone(parsed.method.fallback_reason)
                self.assertEqual(parsed.method.prediction_intervals, ["80%", "95%"])

                # Verify genuine non-straight-line curve & strict expanding intervals
                cutoff = parsed.summary_projection.cutoff_close
                daily_log_rates = [math.log(p.point_estimate / cutoff) / p.step for p in parsed.forecast_points]
                self.assertGreater(float(np.std(daily_log_rates)), 1e-7)

                prev_w80, prev_w95 = -1.0, -1.0
                for pt in parsed.forecast_points:
                    self.assertGreater(pt.lower_95, 0.0)
                    self.assertLessEqual(pt.lower_95, pt.lower_80)
                    self.assertLessEqual(pt.lower_80, pt.point_estimate)
                    self.assertLessEqual(pt.point_estimate, pt.upper_80)
                    self.assertLessEqual(pt.upper_80, pt.upper_95)
                    w80 = pt.upper_80 - pt.lower_80
                    w95 = pt.upper_95 - pt.lower_95
                    self.assertGreater(w80, prev_w80 * 0.999)
                    self.assertGreater(w95, prev_w95 * 0.999)
                    prev_w80, prev_w95 = w80, w95

                json.dumps(body, allow_nan=False)

    def test_03_non_nse_symbols_fallback_atomically_to_m1(self):
        """NASDAQ/NYSE and BSE symbols skip NSE-trained ML models and cleanly serve M1 fallback."""
        stock_rows = _build_mock_ohlcv(320, end_date_str="2026-12-01")
        for sym, mkt in [("AAPL", "NASDAQ"), ("RELIANCE.BO", "BSE")]:
            with (
                patch(
                    "app.services.forecast_service.get_technical_ohlcv_history",
                    return_value={
                        "success": True,
                        "ticker": sym,
                        "company_name": f"{sym} Corp",
                        "data": stock_rows,
                        "data_source": "Yahoo Finance (mock)",
                    },
                ) as mock_fetch,
                patch(
                    "app.services.forecast_service.validate_data_freshness",
                    return_value={"freshness_status": "fresh", "is_stale": False, "missed_weekdays": 0},
                ),
            ):
                st, _, body = asyncio.run(
                    call_asgi(
                        app,
                        "POST",
                        "/api/technical/forecast",
                        json_data={"symbol": sym, "market": mkt, "horizon": "1m", "period": "2y"},
                    )
                )
                self.assertEqual(st, 200)
                # Ensure NSE context fetches were NOT called for non-NSE ticker
                self.assertEqual(mock_fetch.call_count, 1)
                self.assertEqual(body["method"]["method_id"], "M1_Shrunk_LogDrift_Conformal")
                self.assertEqual(body["method"]["model_kind"], "statistical_fallback")
                self.assertEqual(body["method"]["horizon"], "1m")
                self.assertEqual(body["method"]["prediction_method"], "shrunk_log_drift_conformal")
                self.assertIn("NON_NSE_MARKET", body["method"]["fallback_reason"])

    def test_04_missing_or_stale_context_fallback_to_m1(self):
        """Missing ^INDIAVIX or stale ^NSEI context triggers atomic fallback to M1 with explicit reason."""
        stock_rows = _build_mock_ohlcv(320, end_date_str="2026-12-01")

        # A. Missing ^INDIAVIX
        fake_vix_err = self._mock_provider_with_context(stock_symbol="TCS.NS", stock_rows=stock_rows, vix_error=True)
        with (
            patch("app.services.forecast_service.get_technical_ohlcv_history", side_effect=fake_vix_err),
            patch(
                "app.services.forecast_service.validate_data_freshness",
                return_value={"freshness_status": "fresh", "is_stale": False, "missed_weekdays": 0},
            ),
        ):
            st, _, body = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "TCS.NS", "market": "NSE", "horizon": "1w", "period": "2y"},
                )
            )
            self.assertEqual(st, 200)
            self.assertEqual(body["method"]["model_kind"], "statistical_fallback")
            self.assertEqual(body["method"]["method_id"], "M1_Shrunk_LogDrift_Conformal")
            self.assertIn("MISSING_MARKET_CONTEXT", body["method"]["fallback_reason"])

        # B. Stale ^NSEI context (stock itself is fresh, ^NSEI fails freshness check)
        fake_nifty_stale = self._mock_provider_with_context(
            stock_symbol="TCS.NS", stock_rows=stock_rows, nifty_stale_date="2026-11-01"
        )

        def _fresh_check(latest_bar_date, market, reference_utc=None):
            if latest_bar_date <= "2026-11-15":
                return {"freshness_status": "stale", "is_stale": True, "missed_weekdays": 15, "message": "NIFTY lagging"}
            return {"freshness_status": "fresh", "is_stale": False, "missed_weekdays": 0, "message": "fresh"}

        with (
            patch("app.services.forecast_service.get_technical_ohlcv_history", side_effect=fake_nifty_stale),
            patch("app.services.forecast_service.validate_data_freshness", side_effect=_fresh_check),
        ):
            st, _, body = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/forecast",
                    json_data={"symbol": "TCS.NS", "market": "NSE", "horizon": "1m", "period": "2y"},
                )
            )
            self.assertEqual(st, 200)
            self.assertEqual(body["method"]["model_kind"], "statistical_fallback")
            self.assertIn("STALE_MARKET_CONTEXT", body["method"]["fallback_reason"])

    def test_05_checksum_tamper_and_stale_or_failed_primary_stock(self):
        """Artifact checksum mismatch reverts safely to M1; stale stock -> 400; provider failure -> 502."""
        stock_rows = _build_mock_ohlcv(320, end_date_str="2026-12-01")
        s_df, _ = validate_and_prepare_ohlcv(stock_rows)
        n_df, _ = validate_and_prepare_ohlcv(_build_index_ohlcv(320, 22500.0, 0.8))
        v_df, _ = validate_and_prepare_ohlcv(_build_index_ohlcv(320, 15.5, 0.5))
        ctx = {
            "eligible_for_ml": True,
            "nifty_df": n_df,
            "vix_df": v_df,
            "sector_df": None,
            "sector_index_symbol": "^NSEI",
            "fallback_reason": None,
        }

        # Checksum mismatch triggers fallback cleanly to M1
        orig_sha = ML_MODEL_REGISTRY["1w"]["expected_sha256"]
        try:
            ML_MODEL_REGISTRY["1w"]["expected_sha256"] = "0" * 64
            clear_ml_bundle_cache()
            res = generate_probabilistic_forecast(s_df, horizon_code="1w", history_window_bars=126, market_context=ctx)
            self.assertEqual(res["method"]["model_kind"], "statistical_fallback")
            self.assertIn("ARTIFACT_CHECKSUM_MISMATCH", res["method"]["fallback_reason"])
        finally:
            ML_MODEL_REGISTRY["1w"]["expected_sha256"] = orig_sha
            clear_ml_bundle_cache()

        # Stale primary stock -> 400 STALE_DATA
        with (
            patch(
                "app.services.forecast_service.get_technical_ohlcv_history",
                return_value={"success": True, "ticker": "RELIANCE.NS", "data": stock_rows, "data_source": "mock"},
            ),
            patch(
                "app.services.forecast_service.validate_data_freshness",
                return_value={"freshness_status": "stale", "is_stale": True, "message": "Market data stale."},
            ),
        ):
            st_stale, _, body_stale = asyncio.run(
                call_asgi(app, "POST", "/api/technical/forecast", json_data={"symbol": "RELIANCE.NS", "horizon": "1w"})
            )
            self.assertEqual(st_stale, 400)
            self.assertEqual(body_stale["error_code"], "STALE_DATA")

        # Provider failure -> 502 PROVIDER_ERROR
        with patch(
            "app.services.forecast_service.get_technical_ohlcv_history",
            return_value={"success": False, "error_type": "TIMEOUT", "message": "Yahoo timeout", "data": []},
        ):
            st_err, _, body_err = asyncio.run(
                call_asgi(app, "POST", "/api/technical/forecast", json_data={"symbol": "RELIANCE.NS", "horizon": "1w"})
            )
            self.assertEqual(st_err, 502)
            self.assertEqual(body_err["error_code"], "TIMEOUT")


if __name__ == "__main__":
    unittest.main()
