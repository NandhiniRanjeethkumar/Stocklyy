"""
test_risk_api_and_service.py
============================
Task 15.4 — Unit, ASGI Integration, and Regression Tests for:
  - Promoted Task 15.3 Risk artifact SHA256 verification & singleton caching
  - Rejection of unpromoted artifacts and corrupted checksums
  - macOS-safe single-threaded LightGBM/OpenMP configuration
  - NSE live-shaped ML inference (`volatility_h21`, `tail_h5_alpha5`) vs deterministic fallbacks
  - Non-NSE stock (`AAPL`), insufficient history, missing context/features, stale data, provider error
  - Zero fabricated ML downside probabilities
  - All 5 Devil's Advocate rules mapped from real Stockly Fundamental/Technical/Forecast/News schemas
  - Authenticated `POST /api/risk/analyze` endpoint (`401`, `400`, `404`, `422`, `502`, `200`)
  - Central Orchestrator `/research/orchestrate` integration with Risk & Devil's Advocate
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time as dt_time, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid
from zoneinfo import ZoneInfo

import jwt
import numpy as np

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from app.services.orchestrator_service import run_central_research_orchestrator
from app.services.risk_agent_service import analyze_stock_risk
from ml.risk_agent.live_risk_inference import (
    PROMOTED_RISK_ARTIFACTS,
    RiskArtifactError,
    clear_risk_bundle_cache,
    compute_90d_scenario_stress_paths,
    load_promoted_risk_artifact,
)
from tests.test_ml_forecast_integration import _build_index_ohlcv
from tests.test_orchestrator_api import (
    _InMemoryResearchSession,
    _call_asgi,
    _make_jwt,
    _mock_forecast_ok,
    _mock_fundamental_ok,
    _mock_news_ok,
    _mock_technical_ok,
)
from tests.test_technical_agent_service import _build_mock_ohlcv

REF_UTC = datetime(2026, 12, 10, 12, 0, tzinfo=timezone.utc)


def _latest_completed_nse_date_str(now_utc: datetime | None = None) -> str:
    """Compute the latest completed NSE session date relative to the current wall clock."""
    cur_utc = now_utc or datetime.now(timezone.utc)
    if cur_utc.tzinfo is None:
        cur_utc = cur_utc.replace(tzinfo=timezone.utc)
    ist_now = cur_utc.astimezone(ZoneInfo("Asia/Kolkata"))
    cur = ist_now.date()
    if ist_now.weekday() == 5:
        cur -= timedelta(days=1)
    elif ist_now.weekday() == 6:
        cur -= timedelta(days=2)
    elif ist_now.time() < dt_time(15, 30):
        cur -= timedelta(days=3 if ist_now.weekday() == 0 else 1)
    return cur.isoformat()


def _mock_nse_provider(
    *,
    stock_symbol: str = "RELIANCE.NS",
    n_bars: int = 320,
    end_date: str = "2026-12-09",
    missing_vix: bool = False,
    missing_nifty: bool = False,
    high_vol_stress: bool = False,
):
    stock_rows = _build_mock_ohlcv(n_bars, end_date_str=end_date)
    if high_vol_stress and len(stock_rows) >= 35:
        # Inject sharp recent volatility + drawdown without NaNs/invalid prices
        for idx, row in enumerate(stock_rows[-25:], start=1):
            mult = 0.93 if idx % 2 == 1 else 1.04
            row["close"] = round(max(10.0, stock_rows[-26]["close"] * (0.68 if idx > 15 else 0.85) * mult), 4)
            row["open"] = round(row["close"] * 0.985, 4)
            row["high"] = round(max(row["open"], row["close"]) * 1.03, 4)
            row["low"] = round(min(row["open"], row["close"]) * 0.96, 4)

    nifty_rows = _build_index_ohlcv(n_bars, base_price=24500.0, vol_scale=0.65, end_date_str=end_date)
    vix_rows = _build_index_ohlcv(n_bars, base_price=28.5 if high_vol_stress else 15.2, vol_scale=0.30, end_date_str=end_date)
    sec_rows = _build_index_ohlcv(n_bars, base_price=38000.0, vol_scale=0.70, end_date_str=end_date)
    fx_rows = _build_index_ohlcv(n_bars, base_price=84.5, vol_scale=0.08, end_date_str=end_date)

    def _fake_fetch(ticker: str, period: str = "2y"):
        if ticker == stock_symbol:
            return {
                "success": True,
                "ticker": ticker,
                "company_name": "Reliance Industries Limited",
                "sector": "Energy",
                "data": stock_rows,
                "data_source": "Yahoo Finance (mocked)",
                "retrieved_at": f"{end_date}T10:00:00Z",
            }
        if ticker == "^NSEI":
            if missing_nifty:
                return {"success": False, "error_type": "PROVIDER_ERROR", "message": "NIFTY down", "data": []}
            return {"success": True, "ticker": ticker, "data": nifty_rows, "data_source": "Yahoo Finance (mocked)"}
        if ticker == "^INDIAVIX":
            if missing_vix:
                return {"success": False, "error_type": "PROVIDER_ERROR", "message": "VIX down", "data": []}
            return {"success": True, "ticker": ticker, "data": vix_rows, "data_source": "Yahoo Finance (mocked)"}
        if ticker == "^CNXENERGY":
            return {"success": True, "ticker": ticker, "data": sec_rows, "data_source": "Yahoo Finance (mocked)"}
        if ticker == "INR=X":
            return {"success": True, "ticker": ticker, "data": fx_rows, "data_source": "Yahoo Finance (mocked)"}
        return {"success": False, "error_type": "NOT_FOUND", "message": f"Unknown ticker {ticker}", "data": []}

    return _fake_fetch


class TestRiskArtifactGovernance(unittest.TestCase):
    def setUp(self):
        clear_risk_bundle_cache()

    def tearDown(self):
        clear_risk_bundle_cache()

    def test_promoted_artifacts_sha256_singleton_and_reject_unpromoted(self):
        self.assertEqual(os.environ.get("OMP_NUM_THREADS"), "1")
        self.assertEqual(os.environ.get("OPENBLAS_NUM_THREADS"), "1")
        self.assertEqual(os.environ.get("MKL_NUM_THREADS"), "1")

        # Singleton load + n_jobs=1 safety
        vol_a = load_promoted_risk_artifact("volatility_h21")
        vol_b = load_promoted_risk_artifact("volatility_h21")
        self.assertIs(vol_a, vol_b)
        self.assertEqual(vol_a["lgbm_gamma_model"].n_jobs, 1)

        tail_a = load_promoted_risk_artifact("tail_h5_alpha5")
        tail_b = load_promoted_risk_artifact("tail_h5_alpha5")
        self.assertIs(tail_a, tail_b)

        # Reject unpromoted workstreams (`NO USEFUL ML CHAMPION`)
        for bad_key in ("volatility_h5", "downside_prob_h21", "tail_h21_alpha10", "drawdown_21d"):
            with self.assertRaises(RiskArtifactError) as ctx:
                load_promoted_risk_artifact(bad_key)
            self.assertEqual(ctx.exception.code, "UNPROMOTED_MODEL_REJECTED")

        # Tampered checksum triggers ARTIFACT_CHECKSUM_MISMATCH
        clear_risk_bundle_cache()
        orig_sha = PROMOTED_RISK_ARTIFACTS["volatility_h21"]["expected_sha256"]
        try:
            PROMOTED_RISK_ARTIFACTS["volatility_h21"]["expected_sha256"] = "0" * 64
            with self.assertRaises(RiskArtifactError) as ctx:
                load_promoted_risk_artifact("volatility_h21")
            self.assertEqual(ctx.exception.code, "ARTIFACT_CHECKSUM_MISMATCH")
        finally:
            PROMOTED_RISK_ARTIFACTS["volatility_h21"]["expected_sha256"] = orig_sha


class TestRiskAgentServiceAndAPI(unittest.TestCase):
    def setUp(self):
        clear_risk_bundle_cache()
        self.fake_user = MagicMock(spec=User)
        self.fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: self.fake_user

    def tearDown(self):
        app.dependency_overrides.clear()
        clear_risk_bundle_cache()

    def test_nse_promoted_ml_success_and_no_fabricated_probabilities(self):
        mock_fn = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_fn):
            res = analyze_stock_risk(
                symbol="RELIANCE.NS",
                market="NSE",
                horizon="1m",
                period="2y",
                reference_utc=REF_UTC,
            )

        self.assertTrue(res["success"])
        self.assertEqual(res["risk_status"], "AVAILABLE")
        self.assertIn(res["overall_risk_level"], {"LOW", "MODERATE", "ELEVATED", "HIGH", "CRITICAL"})

        # Promoted models ran with verified SHA256
        vol21 = res["ml_volatility_21d"]
        self.assertTrue(vol21["available"])
        self.assertTrue(vol21["ml_eligible"])
        self.assertTrue(vol21["artifact_sha256_verified"])
        self.assertEqual(vol21["estimation_type"], "trained_ml")
        self.assertGreater(vol21["forecast_vol_ann_pct"], 0.0)

        t5 = res["tail_risk_5d_5pct"]
        self.assertTrue(t5["available"])
        self.assertTrue(t5["ml_eligible"])
        self.assertTrue(t5["artifact_sha256_verified"])
        self.assertEqual(t5["estimation_type"], "trained_ml")
        self.assertLess(t5["cvar_5pct_pct"], t5["var_5pct_pct"])

        # Deterministic fallbacks & NO fabricated ML probabilities
        det = res["deterministic_fallbacks"]
        self.assertEqual(det["volatility_5d"]["estimation_type"], "deterministic_calculation")
        self.assertEqual(det["drawdown_21d"]["estimation_type"], "deterministic_calculation")
        dp = det["downside_probabilities"]
        self.assertEqual(dp["status"], "unavailable")
        self.assertEqual(dp["estimation_type"], "unavailable")
        self.assertIsNone(dp["ml_prob_loss_ge_5pct_5d"])
        self.assertIsNone(dp["ml_prob_loss_ge_5pct_21d"])
        self.assertIsNone(dp["ml_prob_loss_ge_10pct_21d"])
        self.assertIsNone(dp["ml_prob_dd_ge_10pct_21d"])
        self.assertGreaterEqual(len(res["downside_scenarios"]), 2)

        # Incomplete upstream notices cleanly documented (zero fabricated contradictions)
        da = res["devils_advocate"]
        self.assertEqual(da["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(da["challenge_count"], 0)
        self.assertGreaterEqual(len(da["incomplete_data_notices"]), 3)

        # 90-Day Illustrative Parametric Stress trajectories (Non-ML)
        s90 = res["scenario_stress_90d"]
        self.assertTrue(s90["available"])
        self.assertEqual(s90["estimation_type"], "illustrative_parametric_stress")
        self.assertFalse(s90["ml_model_backed"])
        self.assertEqual(s90["label"], "Illustrative Parametric Stress – Non-ML")
        self.assertEqual(s90["horizon_calendar_days"], 90)
        self.assertEqual(s90["currency"], "INR")
        self.assertEqual(s90["volatility_basis"], "GJR-GARCH(1,1)-t")
        self.assertGreater(len(s90["series"]), 55)
        self.assertEqual(s90["series"][0]["session_index"], 0)
        self.assertEqual(s90["series"][0]["date"], res["metadata"]["latest_bar_date"])
        self.assertLessEqual(s90["scenarios"]["bear"]["ending_price"], s90["scenarios"]["base"]["ending_price"])
        self.assertLessEqual(s90["scenarios"]["base"]["ending_price"], s90["scenarios"]["bull"]["ending_price"])

        # Strictly valid JSON (no NaN/Inf)
        json.dumps(res, allow_nan=False)

    def test_missing_vix_context_and_insufficient_history_trigger_deterministic_fallback(self):
        # 1. Missing ^INDIAVIX -> ML volatility rejected cleanly, fallback runs
        mock_no_vix = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, missing_vix=True)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_no_vix):
            res_nv = analyze_stock_risk("RELIANCE.NS", market="NSE", horizon="1m", reference_utc=REF_UTC)

        self.assertTrue(res_nv["success"])
        self.assertFalse(res_nv["ml_volatility_21d"]["ml_eligible"])
        self.assertEqual(res_nv["ml_volatility_21d"]["estimation_type"], "deterministic_fallback")
        self.assertIn("MISSING_REQUIRED_FEATURES", res_nv["ml_volatility_21d"]["fallback_reason"])
        self.assertIsNotNone(res_nv["ml_volatility_21d"]["forecast_vol_ann_pct"])

        # 2. Only 100 bars (< 260) -> both promoted NSE ML models bypassed atomically
        mock_short = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=100)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_short):
            res_short = analyze_stock_risk("RELIANCE.NS", market="NSE", horizon="1w", reference_utc=REF_UTC)

        self.assertTrue(res_short["success"])
        self.assertFalse(res_short["ml_volatility_21d"]["ml_eligible"])
        self.assertIn("INSUFFICIENT_HISTORY", res_short["ml_volatility_21d"]["fallback_reason"])
        self.assertFalse(res_short["tail_risk_5d_5pct"]["ml_eligible"])
        self.assertIn("INSUFFICIENT_HISTORY", res_short["tail_risk_5d_5pct"]["fallback_reason"])
        self.assertTrue(res_short["scenario_stress_90d"]["available"])
        self.assertEqual(res_short["scenario_stress_90d"]["volatility_basis"], "EWMA(30)")

    def test_non_nse_market_uses_deterministic_only(self):
        us_rows = _build_mock_ohlcv(320, end_date_str="2026-12-09")
        gspc_rows = _build_index_ohlcv(320, base_price=5800.0, vol_scale=0.5, end_date_str="2026-12-09")
        uvix_rows = _build_index_ohlcv(320, base_price=16.0, vol_scale=0.2, end_date_str="2026-12-09")

        def _fake_us(ticker: str, period: str = "2y"):
            if ticker == "AAPL":
                return {"success": True, "ticker": "AAPL", "company_name": "Apple Inc.", "data": us_rows}
            if ticker == "^GSPC":
                return {"success": True, "ticker": "^GSPC", "data": gspc_rows}
            if ticker == "^VIX":
                return {"success": True, "ticker": "^VIX", "data": uvix_rows}
            return {"success": False, "error_type": "NOT_FOUND", "data": []}

        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=_fake_us):
            res = analyze_stock_risk("AAPL", market="NASDAQ", horizon="1m", reference_utc=REF_UTC)

        self.assertTrue(res["success"])
        self.assertEqual(res["metadata"]["market"], "NASDAQ")
        self.assertEqual(res["metadata"]["currency"], "USD")
        self.assertFalse(res["ml_volatility_21d"]["ml_eligible"])
        self.assertEqual(res["ml_volatility_21d"]["estimation_type"], "deterministic_fallback")
        self.assertIn("NON_NSE_MARKET", res["ml_volatility_21d"]["fallback_reason"])
        self.assertFalse(res["tail_risk_5d_5pct"]["ml_eligible"])
        self.assertEqual(res["historical_risk_metrics"]["benchmark_symbol"], "^GSPC")
        us_s90 = res["scenario_stress_90d"]
        self.assertTrue(us_s90["available"])
        self.assertEqual(us_s90["currency"], "USD")
        self.assertFalse(us_s90["ml_model_backed"])
        self.assertEqual(us_s90["estimation_type"], "illustrative_parametric_stress")
        self.assertLessEqual(us_s90["scenarios"]["bear"]["ending_price"], us_s90["scenarios"]["bull"]["ending_price"])

    def test_stale_provider_error_and_devils_advocate_all_five_rules_via_upstream_schemas(self):
        # Stale data check
        mock_stale = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, end_date="2025-01-10")
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_stale):
            res_stale = analyze_stock_risk("RELIANCE.NS", market="NSE", reference_utc=REF_UTC)
        self.assertFalse(res_stale["success"])
        self.assertEqual(res_stale["error_code"], "STALE_DATA")

        # All 5 Devil's Advocate rules triggered via real Stockly Fundamental/Technical/Forecast/News schemas
        mock_stress = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, high_vol_stress=True)
        fund_optimistic_but_strained = _mock_fundamental_ok("RELIANCE.NS", "NSE")
        fund_optimistic_but_strained["analysis"]["profitability_classification"]["detail"][0]["Classification"] = "Highly Profitable"
        fund_optimistic_but_strained["analysis"]["debt_stability"][0]["Debt_to_Equity_Ratio"] = 2.4
        fund_optimistic_but_strained["analysis"]["financial_ratios"][0]["Current_Ratio"] = 0.72
        fund_optimistic_but_strained["analysis"]["revenue_earnings"][0]["Revenue_Growth_%"] = -9.5

        fc_optimistic = _mock_forecast_ok("RELIANCE.NS", "NSE", "1m")
        fc_optimistic["summary_projection"]["expected_pct_change"] = 4.2

        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_stress):
            res_stress = analyze_stock_risk(
                symbol="RELIANCE.NS",
                market="NSE",
                horizon="1m",
                upstream_outputs={
                    "fundamental": fund_optimistic_but_strained,
                    "technical": _mock_technical_ok("RELIANCE.NS", "NSE"),
                    "forecast": fc_optimistic,
                    "news_sentiment": _mock_news_ok("RELIANCE.NS", "NSE"),
                },
                reference_utc=REF_UTC,
            )

        da = res_stress["devils_advocate"]
        rule_ids = {c["rule_id"] for c in da["challenges"]}
        self.assertEqual(da["overall_challenge_level"], "SEVERE_CONTRADICTION")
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
        for c in da["challenges"]:
            self.assertIn("timestamp_utc", c)
            self.assertIn("affected_agent", c)
            self.assertTrue(c["risk_counter_evidence"])

    def test_api_auth_validation_status_codes_and_orchestrator_end_to_end(self):
        # 401 when unauthenticated
        app.dependency_overrides.clear()
        st_401, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_401, 401)

        # Restore auth override
        app.dependency_overrides[get_current_user] = lambda: self.fake_user

        # 422 on invalid horizon
        st_422, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", json_data={"symbol": "RELIANCE.NS", "horizon": "10y"}))
        self.assertEqual(st_422, 422)

        # 502 on provider error
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=RuntimeError("Yahoo timeout")):
            st_502, body_502 = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", json_data={"ticker": "RELIANCE.NS"}))
        self.assertEqual(st_502, 502)
        self.assertEqual(body_502["error_code"], "PROVIDER_ERROR")

        # 200 using `ticker` alias + real mock provider aligned dynamically to live session date
        live_end = _latest_completed_nse_date_str()
        mock_fn = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, end_date=live_end)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_fn):
            st_200, body_200 = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", json_data={"ticker": "RELIANCE", "market": "NSE", "horizon": "1m"}))
        self.assertEqual(st_200, 200)
        self.assertTrue(body_200["success"])
        self.assertTrue(body_200["ml_volatility_21d"]["ml_eligible"])
        self.assertTrue(body_200["scenario_stress_90d"]["available"])
        self.assertFalse(body_200["scenario_stress_90d"]["ml_model_backed"])

        # Central Orchestrator end-to-end with real Risk service + mocked upstream agents
        with patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()), \
             patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok("RELIANCE.NS", "NSE", "1m")), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=_mock_news_ok()), \
             patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=_mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, end_date=live_end, high_vol_stress=True)):
            orch = run_central_research_orchestrator(
                ticker="RELIANCE",
                market="NSE",
                forecast_horizon="1m",
                include_forecast=True,
                include_risk=True,
            )

        self.assertTrue(orch["success"])
        self.assertEqual(orch["orchestration_status"], "COMPLETED")
        self.assertEqual(orch["agent_statuses"]["risk_analysis"]["status"], "SUCCESS")
        self.assertIsNotNone(orch["risk_analysis"])
        self.assertIsNotNone(orch["devils_advocate"])
        self.assertGreaterEqual(orch["devils_advocate"]["challenge_count"], 1)
        json.dumps(orch, allow_nan=False)

    def test_real_jwt_validation_edge_cases_and_orchestrator_partial_failures(self):
        # Clear auth override to exercise REAL JWT token verification via `get_current_user` + `get_db`
        app.dependency_overrides.clear()
        uid = uuid.uuid4()
        real_user = User(user_id=uid, full_name="Risk Tester", email="risk@example.com")
        mem_db = _InMemoryResearchSession({uid: real_user})
        app.dependency_overrides[get_db] = lambda: (yield mem_db)

        valid_token = _make_jwt(uid, "risk@example.com")
        expired_token = jwt.encode(
            {"sub": str(uid), "email": "risk@example.com", "exp": datetime.now(timezone.utc) - timedelta(minutes=5)},
            settings.JWT_SECRET_KEY,
            algorithm=settings.JWT_ALGORITHM,
        )

        # Invalid & expired JWT tokens -> 401
        st_bad_jwt, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers={"Authorization": "Bearer not.a.jwt"}, json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_bad_jwt, 401)
        st_exp_jwt, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers={"Authorization": f"Bearer {expired_token}"}, json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_exp_jwt, 401)

        # Invalid ticker & unsupported market -> 422
        auth_hdr = {"Authorization": f"Bearer {valid_token}"}
        st_sym, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers=auth_hdr, json_data={"symbol": "DROP;TABLE"}))
        self.assertEqual(st_sym, 422)
        st_mkt, _ = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers=auth_hdr, json_data={"symbol": "VOD.L", "market": "LSE"}))
        self.assertEqual(st_mkt, 422)

        # Insufficient history (< 60 bars) -> 400 INSUFFICIENT_HISTORY
        mock_tiny = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=30)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_tiny):
            st_400, body_400 = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers=auth_hdr, json_data={"symbol": "RELIANCE.NS", "market": "NSE"}))
        self.assertEqual(st_400, 400)
        self.assertEqual(body_400["error_code"], "INSUFFICIENT_HISTORY")

        # Internal 500 error boundary must never leak tracebacks or internal secrets
        with patch("app.routers.risk.analyze_stock_risk", side_effect=RuntimeError("SECRET_DB_PASSWORD_LEAK")):
            st_500, body_500 = asyncio.run(_call_asgi(app, "POST", "/api/risk/analyze", headers=auth_hdr, json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_500, 500)
        self.assertEqual(body_500["error_code"], "INTERNAL_ERROR")
        self.assertNotIn("SECRET_DB_PASSWORD_LEAK", json.dumps(body_500))

        # Valid JWT token -> 200 with missing/failed upstream outputs cleanly flagged as incomplete (zero fabricated flags)
        live_end = _latest_completed_nse_date_str()
        mock_ok = _mock_nse_provider(stock_symbol="RELIANCE.NS", n_bars=320, end_date=live_end)
        with patch("app.services.risk_agent_service.get_technical_ohlcv_history", side_effect=mock_ok):
            st_200, body_200 = asyncio.run(_call_asgi(
                app, "POST", "/api/risk/analyze", headers=auth_hdr,
                json_data={"symbol": "RELIANCE.NS", "market": "NSE", "upstream_outputs": {"fundamental": {"success": False}}},
            ))
        self.assertEqual(st_200, 200)
        self.assertEqual(body_200["devils_advocate"]["data_completeness_status"], "NO_UPSTREAM_AGENTS")
        self.assertEqual(body_200["devils_advocate"]["challenge_count"], 0)

        # Orchestrator edge cases: Risk Agent UNAVAILABLE + News UNAVAILABLE + Fundamental incomplete ratios
        fund_sparse = _mock_fundamental_ok("RELIANCE.NS", "NSE")
        fund_sparse["analysis"]["debt_stability"] = []
        fund_sparse["analysis"]["revenue_earnings"] = []
        fund_sparse["analysis"]["financial_ratios"] = []
        news_unavail = {"success": True, "agent_name": "News & Sentiment Agent", "sentiment_status": "UNAVAILABLE", "metadata": {"retrieved_at_utc": "2026-12-09T10:00:00Z"}, "provider_statuses": [], "items": []}
        risk_unavail = {"success": False, "risk_status": "UNAVAILABLE", "error_code": "STALE_DATA", "error": "Feed stale"}

        with patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=fund_sparse), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()), \
             patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok("RELIANCE.NS", "NSE", "1m")), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=news_unavail), \
             patch("app.services.orchestrator_service.analyze_stock_risk", return_value=risk_unavail):
            orch_edge = run_central_research_orchestrator(
                ticker="RELIANCE", market="NSE", include_forecast=True, include_risk=True
            )

        self.assertTrue(orch_edge["success"])
        self.assertEqual(orch_edge["orchestration_status"], "PARTIAL_SUCCESS")
        self.assertEqual(orch_edge["agent_statuses"]["risk_analysis"]["status"], "UNAVAILABLE")
        self.assertEqual(orch_edge["agent_statuses"]["news_sentiment"]["status"], "UNAVAILABLE")
        da_edge = orch_edge["devils_advocate"]
        self.assertEqual(da_edge["data_completeness_status"], "PARTIAL_UPSTREAM_DATA")
        self.assertEqual(da_edge["challenge_count"], 0)
        self.assertTrue(any("News & Sentiment label unavailable" in n for n in da_edge["incomplete_data_notices"]))

    def test_90d_scenario_stress_unavailable_and_missing_beta_safety(self):
        import pandas as pd

        # 1. Insufficient history (< 60 bars) -> unavailable, no fabricated curve
        short_df = pd.DataFrame({
            "Close": [100.0] * 30,
            "Adj Close": [100.0] * 30,
            "log_ret_1d": [0.001] * 30,
            "ewma_30_ann": [0.22] * 30,
        })
        unavail_short = compute_90d_scenario_stress_paths(
            feat_df=short_df, gjr_info={"converged": False}, data_timestamp="2026-12-10", currency="INR"
        )
        self.assertFalse(unavail_short["available"])
        self.assertEqual(unavail_short["estimation_type"], "unavailable")
        self.assertFalse(unavail_short["ml_model_backed"])

        # 2. Missing EWMA volatility -> unavailable (never invents volatility)
        no_ewma_df = pd.DataFrame({
            "Close": [100.0 + i * 0.1 for i in range(90)],
            "Adj Close": [100.0 + i * 0.1 for i in range(90)],
            "log_ret_1d": [0.001] * 90,
            "ewma_30_ann": [np.nan] * 90,
        })
        unavail_vol = compute_90d_scenario_stress_paths(
            feat_df=no_ewma_df, gjr_info={"converged": False}, data_timestamp="2026-12-10", currency="USD"
        )
        self.assertFalse(unavail_vol["available"])
        self.assertIn("EWMA", unavail_vol["reason"])

        # 3. Valid EWMA without benchmark beta -> Bear uses 2.0x stressed vol & reports beta_value_used=None
        no_beta_df = pd.DataFrame({
            "Close": [100.0 * (1.001 ** i) for i in range(90)],
            "Adj Close": [100.0 * (1.001 ** i) for i in range(90)],
            "log_ret_1d": [0.001] * 90,
            "ewma_30_ann": [0.25] * 90,
            "downside_beta_60d": [np.nan] * 90,
            "beta_mkt_60d": [np.nan] * 90,
        })
        fallback_stress = compute_90d_scenario_stress_paths(
            feat_df=no_beta_df, gjr_info={"converged": False}, data_timestamp="2026-12-10", currency="USD"
        )
        self.assertTrue(fallback_stress["available"])
        self.assertEqual(fallback_stress["volatility_basis"], "EWMA(30)")
        self.assertIsNone(fallback_stress["assumptions"]["beta_value_used"])
        self.assertEqual(fallback_stress["assumptions"]["bear_vol_multiplier"], 2.0)
        self.assertLess(
            fallback_stress["scenarios"]["bear"]["ending_price"],
            fallback_stress["scenarios"]["base"]["ending_price"],
        )
        self.assertLess(
            fallback_stress["scenarios"]["base"]["ending_price"],
            fallback_stress["scenarios"]["bull"]["ending_price"],
        )


if __name__ == "__main__":
    unittest.main()
