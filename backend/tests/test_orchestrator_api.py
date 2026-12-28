"""
test_orchestrator_api.py
========================
Task 13.5 — Unit & ASGI Integration Tests for the Central Multi-Agent Orchestrator
and `/research/orchestrate` authenticated endpoint.

Covers:
  1. Parallel execution & unified synthesis across Fundamental, Technical, Forecast, and News & Sentiment.
  2. Partial agent failures, UNAVAILABLE states, and per-agent timeout isolation (zero thread blocking, zero fabricated data).
  3. All-agents-failed graceful degradation (`ALL_AGENTS_FAILED`, HTTP 502 on API).
  4. Invalid stock symbols & malformed payloads (`400`, `422`).
  5. JWT authentication (`401`) and unhandled router crash JSON `500` boundary.
  6. ResearchTask + ResearchReport persistence & strict per-user ownership isolation (`/research/history` & `/research/{task_id}/report`).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import MagicMock, patch
import uuid

import jwt

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.research_report import ResearchReport
from app.models.research_task import ResearchTask
from app.models.user import User
from app.services.orchestrator_service import run_central_research_orchestrator


def _make_jwt(user_id: uuid.UUID, email: str) -> str:
    payload = {
        "sub": str(user_id),
        "email": email,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


async def _call_asgi(app_instance, method: str, path: str, headers: dict | None = None, json_data: dict | None = None):
    body = json.dumps(json_data).encode("utf-8") if json_data is not None else b""
    h = [(b"host", b"testserver")]
    if headers:
        h.extend([(k.lower().encode("utf-8"), v.encode("utf-8")) for k, v in headers.items()])
    if json_data is not None:
        h.append((b"content-type", b"application/json"))

    status_code = None
    body_chunks = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            body_chunks.append(message.get("body", b""))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": h,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app_instance(scope, receive, send)
    raw = b"".join(body_chunks).decode("utf-8")
    return status_code, json.loads(raw) if raw else None


class _InMemoryResearchSession:
    """In-memory SQLAlchemy session substitute enforcing genuine UUID user/task predicates."""

    def __init__(self, users: dict[uuid.UUID, User]):
        self.users = users
        self.tasks: list[ResearchTask] = []
        self.reports: list[ResearchReport] = []
        self._active_user_id: uuid.UUID | None = None

    def add(self, obj):
        now = datetime.now(timezone.utc)
        if isinstance(obj, ResearchTask):
            if obj.task_id is None:
                obj.task_id = uuid.uuid4()
            if obj.started_at is None:
                obj.started_at = now
            self.tasks.append(obj)
        elif isinstance(obj, ResearchReport):
            if obj.report_id is None:
                obj.report_id = uuid.uuid4()
            if obj.created_at is None:
                obj.created_at = now
            self.reports.append(obj)

    def commit(self):
        return None

    def rollback(self):
        return None

    def refresh(self, obj):
        return obj

    def query(self, model):
        return _InMemoryQuery(self, model)


class _InMemoryQuery:
    def __init__(self, session: _InMemoryResearchSession, model):
        self.session = session
        self.model = model
        self._filters: dict[str, object] = {}

    def filter(self, *criteria):
        for expr in criteria:
            try:
                col_name = expr.left.key
                val = expr.right.value
                self._filters[col_name] = val
            except Exception:
                pass
        return self

    def order_by(self, *args):
        return self

    def _matches(self, obj) -> bool:
        for k, v in self._filters.items():
            cur = getattr(obj, k, None)
            if isinstance(cur, uuid.UUID) and isinstance(v, str):
                if str(cur) != v:
                    return False
            elif cur != v:
                return False
        return True

    def _dataset(self):
        if self.model is User:
            return list(self.session.users.values())
        if self.model is ResearchTask:
            return self.session.tasks
        if self.model is ResearchReport:
            return self.session.reports
        return []

    def all(self):
        rows = [row for row in self._dataset() if self._matches(row)]
        if self.model is ResearchTask:
            rows.sort(key=lambda t: t.started_at, reverse=True)
        return rows

    def first(self):
        rows = self.all()
        return rows[0] if rows else None


def _mock_fundamental_ok(ticker="RELIANCE.NS", market="NSE"):
    return {
        "success": True,
        "agent_name": "Fundamental Agent",
        "ticker": ticker,
        "market": market,
        "company_name": "Reliance Industries Limited",
        "currency": "INR",
        "sector": "Energy",
        "industry": "Oil & Gas Refining & Marketing",
        "market_price": 1412.5,
        "retrieved_at": "2026-12-09T10:00:00+00:00",
        "data_source": "Yahoo Finance (via company_data service)",
        "reporting_periods": ["2025-03-31", "2026-03-31"],
        "analysis": {
            "revenue_earnings": [{"Financial_Year": "2026-03-31", "Revenue_Growth_%": 8.4}],
            "profitability": [{"Financial_Year": "2026-03-31", "Net_Profit_Margin_%": 11.2}],
            "debt_stability": [{"Financial_Year": "2026-03-31", "Debt_to_Equity_Ratio": 0.42}],
            "financial_ratios": [{"Financial_Year": "2026-03-31", "ROE_%": 13.5}],
            "profitability_classification": {
                "detail": [{"Financial_Year": "2026-03-31", "Classification": "Moderately Profitable"}],
                "summary": [
                    {"Item": "Overall Profitability Class", "Value": "Moderately Profitable"},
                    {"Item": "Data Quality Status", "Value": "Reliable: No critical data quality issues affect the latest evaluated period"},
                ],
            },
            "data_quality": {"status": "Reliable"},
        },
    }


def _mock_technical_ok(symbol="RELIANCE.NS", market="NSE"):
    return {
        "success": True,
        "agent_name": "Technical Agent",
        "metadata": {
            "symbol": symbol,
            "company_name": "Reliance Industries Limited",
            "market": market,
            "data_source": "Yahoo Finance",
            "analysis_timestamp": "2026-12-09T10:00:02Z",
            "latest_data_timestamp": "2026-12-09T10:00:01Z",
            "latest_bar_date": "2026-12-09",
            "freshness_status": "fresh",
            "data_quality_status": "valid",
            "validation_warnings": [],
        },
        "latest_market_values": {"date": "2026-12-09", "close": 1412.5},
        "indicators": {"rsi_14": 58.4},
        "trend_analysis": {"classification": "UPWARD"},
        "volatility_summary": {"volatility_regime": "NORMAL_VS_60D"},
    }


def _mock_forecast_ok(symbol="RELIANCE.NS", market="NSE", horizon="1w"):
    return {
        "success": True,
        "agent_name": "Technical Agent Forecasting Module",
        "forecast_status": "AVAILABLE",
        "metadata": {
            "symbol": symbol,
            "market": market,
            "data_source": "Yahoo Finance",
            "forecast_generated_at": "2026-12-09T10:00:03Z",
            "freshness_status": "fresh",
            "horizon_code": horizon,
        },
        "method": {
            "model_kind": "trained_ml",
            "method_name": "HistGradientBoostingRegressor (ml10_histgb_l1_all75_h5)",
            "model_version": "task-12.43-v1",
            "fallback_reason": None,
        },
        "forecast_points": [{"date": "2026-12-16", "point_estimate": 1435.0}],
        "summary_projection": {"cutoff_close": 1412.5, "horizon_end_estimate": 1435.0, "expected_pct_change": 1.59},
        "limitations": ["Market shocks outside historical patterns are unpredictable."],
    }


def _mock_news_ok(symbol="RELIANCE.NS", market="NSE"):
    return {
        "success": True,
        "agent_name": "News & Sentiment Agent",
        "sentiment_status": "AVAILABLE",
        "metadata": {
            "symbol": symbol,
            "company_name": "Reliance Industries Limited",
            "market": market,
            "website": "https://www.ril.com",
            "window_days": 30,
            "retrieved_at_utc": "2026-12-09T10:00:04Z",
            "freshness_status": "fresh",
            "duplicates_removed": 2,
            "classified_items_count": 18,
            "has_commercial_license_restrictions": True,
        },
        "summary": {
            "overall": {"count": 18, "dominant_label": "POSITIVE", "mean_confidence": 0.83, "mean_sentiment_score": 0.14},
            "news": {"count": 6, "dominant_label": "POSITIVE"},
            "official_announcements": {"count": 12, "dominant_label": "NEUTRAL"},
        },
        "provider_statuses": [
            {"provider_id": "yahoo_finance_news", "provider_name": "Yahoo Finance News", "status": "AVAILABLE", "permission_tier": "research_non_commercial", "item_count": 6},
            {"provider_id": "nse_announcements", "provider_name": "NSE Announcements", "status": "AVAILABLE", "permission_tier": "exchange_commercial_license_required", "item_count": 7},
        ],
        "items": [],
    }


def _mock_risk_ok(symbol="RELIANCE.NS", market="NSE"):
    return {
        "success": True,
        "agent_name": "Risk Analysis Agent",
        "analysis_mode": "hybrid_promoted_ml_and_deterministic_risk",
        "risk_status": "AVAILABLE",
        "overall_risk_level": "MODERATE",
        "metadata": {
            "symbol": symbol,
            "company_name": "Reliance Industries Limited",
            "market": market,
            "data_source": "Yahoo Finance",
            "analysis_timestamp": "2026-12-09T10:00:05Z",
            "latest_bar_date": "2026-12-09",
            "freshness_status": "fresh",
        },
        "historical_risk_metrics": {
            "drawdown_52w_pct": -6.2,
            "vol_ratio_20_60": 0.98,
            "downside_beta_60d": 0.82,
            "vix_level": 14.8,
            "downside_semivol_20d_ann_pct": 14.5,
        },
        "ml_volatility_21d": {
            "available": True,
            "forecast_vol_ann_pct": 21.4,
            "estimation_type": "trained_ml" if market == "NSE" else "deterministic_fallback",
        },
        "tail_risk_5d_5pct": {
            "available": True,
            "var_5pct_pct": -4.6,
            "cvar_5pct_pct": -6.8,
            "estimation_type": "trained_ml" if market == "NSE" else "deterministic_fallback",
        },
        "deterministic_fallbacks": {
            "volatility_5d": {"forecast_vol_ann_pct": 20.1, "estimation_type": "deterministic_calculation"},
            "tail_risk_estimates": {"h21_5pct": {"var_pct": -7.2, "cvar_pct": -10.5}},
            "drawdown_21d": {"historical_p10_drawdown_pct": -7.5},
            "downside_probabilities": {"status": "unavailable", "descriptive_historical_frequencies": {}},
        },
        "risk_factors": [],
        "limitations": ["Downside probability ML models remain unpromoted (NO USEFUL ML CHAMPION)."],
    }


class TestCentralOrchestrator(unittest.TestCase):
    def setUp(self):
        self.user_a_id = uuid.uuid4()
        self.user_b_id = uuid.uuid4()
        self.user_a = User(user_id=self.user_a_id, full_name="User A", email="user_a@example.com")
        self.user_b = User(user_id=self.user_b_id, full_name="User B", email="user_b@example.com")
        self.token_a = _make_jwt(self.user_a_id, "user_a@example.com")
        self.token_b = _make_jwt(self.user_b_id, "user_b@example.com")
        self.fake_session = _InMemoryResearchSession({self.user_a_id: self.user_a, self.user_b_id: self.user_b})

    def tearDown(self):
        app.dependency_overrides.clear()

    def _override_db(self):
        def _gen():
            yield self.fake_session

        app.dependency_overrides[get_db] = _gen

    def test_01_parallel_execution_and_unified_summary_synthesis(self):
        def _slow_fund(**kwargs):
            time.sleep(0.15)
            return _mock_fundamental_ok(kwargs["ticker"], kwargs["market"])

        def _slow_tech(**kwargs):
            time.sleep(0.15)
            return _mock_technical_ok(kwargs["symbol"], kwargs["market"])

        def _slow_fc(**kwargs):
            time.sleep(0.15)
            return _mock_forecast_ok(kwargs["symbol"], kwargs["market"], kwargs["horizon"])

        def _slow_news(**kwargs):
            time.sleep(0.15)
            return _mock_news_ok(kwargs["symbol"], kwargs["market"])

        def _slow_risk(**kwargs):
            time.sleep(0.15)
            return _mock_risk_ok(kwargs["symbol"], kwargs["market"])

        with patch("app.services.orchestrator_service.analyze_company_fundamentals", side_effect=_slow_fund), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", side_effect=_slow_tech), \
             patch("app.services.orchestrator_service.generate_stock_forecast", side_effect=_slow_fc), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", side_effect=_slow_news), \
             patch("app.services.orchestrator_service.analyze_stock_risk", side_effect=_slow_risk):
            t0 = time.monotonic()
            out = run_central_research_orchestrator(ticker="RELIANCE", market="NSE", include_forecast=True, include_risk=True)
            elapsed = time.monotonic() - t0

        # Concurrent execution: 5 agents * 0.15s should complete well under 0.45s
        self.assertLess(elapsed, 0.45)
        self.assertTrue(out["success"])
        self.assertEqual(out["orchestration_status"], "COMPLETED")
        self.assertEqual(out["company"]["normalized_symbol"], "RELIANCE.NS")
        self.assertEqual(out["company"]["company_name"], "Reliance Industries Limited")
        for k in ("fundamental", "technical", "forecast", "news_sentiment", "risk_analysis"):
            self.assertEqual(out["agent_statuses"][k]["status"], "SUCCESS")

        cs = out["combined_summary"]
        self.assertEqual(cs["core_agents_succeeded"], 3)
        self.assertEqual(cs["fundamental"]["profitability_classification"], "Moderately Profitable")
        self.assertEqual(cs["fundamental"]["net_margin_pct"], 11.2)
        self.assertEqual(cs["technical"]["trend"], "UPWARD")
        self.assertEqual(cs["technical"]["rsi_14"], 58.4)
        self.assertEqual(cs["forecast"]["model_kind"], "trained_ml")
        self.assertEqual(cs["forecast"]["forecast_end_price"], 1435.0)
        self.assertEqual(cs["news_sentiment"]["overall_dominant_label"], "POSITIVE")
        self.assertGreaterEqual(len(out["data_sources"]), 4)
        json.dumps(out, allow_nan=False)

    def test_02_partial_failure_unavailable_and_nonblocking_timeout_isolation(self):
        def _hanging_forecast(**kwargs):
            time.sleep(0.8)
            return _mock_forecast_ok()

        news_unavail = {
            "success": True,
            "agent_name": "News & Sentiment Agent",
            "sentiment_status": "UNAVAILABLE",
            "metadata": {"retrieved_at_utc": "2026-12-09T10:00:00Z", "freshness_status": "unavailable"},
            "provider_statuses": [],
            "items": [],
        }

        with patch("app.services.orchestrator_service.analyze_company_fundamentals", side_effect=RuntimeError("yfinance crash")), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok("AAPL", "NASDAQ")), \
             patch("app.services.orchestrator_service.generate_stock_forecast", side_effect=_hanging_forecast), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=news_unavail), \
             patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok("AAPL", "NASDAQ")):
            t0 = time.monotonic()
            out = run_central_research_orchestrator(
                ticker="AAPL", market="NASDAQ", agent_timeout_sec=0.25, include_forecast=True, include_risk=True
            )
            elapsed = time.monotonic() - t0

        # Non-blocking shutdown must exit near 0.25s, not 0.8s
        self.assertLess(elapsed, 0.55)
        self.assertTrue(out["success"])
        self.assertEqual(out["orchestration_status"], "PARTIAL_SUCCESS")
        self.assertEqual(out["agent_statuses"]["fundamental"]["status"], "FAILED")
        self.assertEqual(out["agent_statuses"]["technical"]["status"], "SUCCESS")
        self.assertEqual(out["agent_statuses"]["news_sentiment"]["status"], "UNAVAILABLE")
        self.assertEqual(out["agent_statuses"]["forecast"]["status"], "TIMED_OUT")
        self.assertFalse(out["combined_summary"]["fundamental"]["available"])
        self.assertFalse(out["combined_summary"]["news_sentiment"]["available"])
        self.assertFalse(out["combined_summary"]["forecast"]["available"])
        self.assertTrue(out["combined_summary"]["technical"]["available"])
        self.assertEqual(out["combined_summary"]["core_agents_succeeded"], 1)
        self.assertGreaterEqual(len(out["errors"]), 2)

    def test_03_all_core_agents_failed_never_fabricates_summary(self):
        fail_fund = {"success": False, "error": "Company profile not found"}
        fail_tech = {"success": False, "error_code": "PROVIDER_ERROR", "error": "Upstream down"}
        fail_news = {"success": False, "sentiment_status": "UNAVAILABLE", "error": "Offline"}
        fail_risk = {"success": False, "risk_status": "UNAVAILABLE", "error_code": "PROVIDER_ERROR", "error": "Offline"}

        with patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=fail_fund), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=fail_tech), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=fail_news), \
             patch("app.services.orchestrator_service.analyze_stock_risk", return_value=fail_risk):
            out = run_central_research_orchestrator(ticker="AAPL", market="NASDAQ", include_forecast=False, include_risk=True)

        self.assertFalse(out["success"])
        self.assertEqual(out["orchestration_status"], "FAILED")
        self.assertEqual(out["error_code"], "ALL_AGENTS_FAILED")
        self.assertEqual(out["agent_statuses"]["forecast"]["status"], "SKIPPED")
        self.assertIn("No specialist agent produced usable data", out["combined_summary"]["executive_overview"])

    def test_04_invalid_symbol_auth_and_error_boundaries(self):
        # Unauthenticated request rejected 401
        st_unauth, _ = asyncio.run(_call_asgi(app, "POST", "/research/orchestrate", json_data={"ticker": "AAPL"}))
        self.assertEqual(st_unauth, 401)

        self._override_db()

        # Blank ticker rejected 422
        st_422, _ = asyncio.run(_call_asgi(
            app, "POST", "/research/orchestrate",
            headers={"Authorization": f"Bearer {self.token_a}"},
            json_data={"ticker": ""},
        ))
        self.assertEqual(st_422, 422)

        # Invalid characters rejected 400 INVALID_SYMBOL
        st_400, body_400 = asyncio.run(_call_asgi(
            app, "POST", "/research/orchestrate",
            headers={"Authorization": f"Bearer {self.token_a}"},
            json_data={"ticker": "!!!", "market": "NASDAQ"},
        ))
        self.assertEqual(st_400, 400)
        self.assertEqual(body_400["error_code"], "INVALID_SYMBOL")

        # Unexpected exception boundary returns clean JSON 500
        with patch("app.routers.research.run_central_research_orchestrator", side_effect=RuntimeError("secret trace")):
            st_500, body_500 = asyncio.run(_call_asgi(
                app, "POST", "/research/orchestrate",
                headers={"Authorization": f"Bearer {self.token_a}"},
                json_data={"ticker": "AAPL", "market": "NASDAQ"},
            ))
        self.assertEqual(st_500, 500)
        self.assertEqual(body_500["error_code"], "INTERNAL_ERROR")
        self.assertNotIn("secret trace", body_500["error"])

    def test_05_authenticated_persistence_and_user_ownership_isolation(self):
        self._override_db()

        with patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()), \
             patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()), \
             patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()), \
             patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=_mock_news_ok()), \
             patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()):
            st, body = asyncio.run(_call_asgi(
                app,
                "POST",
                "/research/orchestrate",
                headers={"Authorization": f"Bearer {self.token_a}"},
                json_data={"ticker": "RELIANCE", "market": "NSE", "persist_history": True},
            ))

        self.assertEqual(st, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["orchestration_status"], "COMPLETED")
        self.assertTrue(body["persistence"]["persisted"])
        task_id = body["persistence"]["research_task_id"]
        self.assertIsNotNone(task_id)
        self.assertIsNotNone(body["persistence"]["research_report_id"])

        # User A sees task & report in /research/history and /research/{task_id}/report
        st_hist_a, hist_a = asyncio.run(_call_asgi(
            app, "GET", "/research/history", headers={"Authorization": f"Bearer {self.token_a}"}
        ))
        self.assertEqual(st_hist_a, 200)
        self.assertEqual(len(hist_a), 1)
        self.assertEqual(hist_a[0]["status"], "COMPLETED")
        self.assertEqual(hist_a[0]["ticker"], "RELIANCE.NS")

        st_rep_a, rep_a = asyncio.run(_call_asgi(
            app, "GET", f"/research/{task_id}/report", headers={"Authorization": f"Bearer {self.token_a}"}
        ))
        self.assertEqual(st_rep_a, 200)
        self.assertIn("Unified Stock Research Report", rep_a["report_content"])
        self.assertIn("Moderately Profitable", rep_a["report_content"])

        # User B MUST NOT see User A's history or retrieve User A's report (404)
        st_hist_b, hist_b = asyncio.run(_call_asgi(
            app, "GET", "/research/history", headers={"Authorization": f"Bearer {self.token_b}"}
        ))
        self.assertEqual(st_hist_b, 200)
        self.assertEqual(hist_b, [])

        st_rep_b, _ = asyncio.run(_call_asgi(
            app, "GET", f"/research/{task_id}/report", headers={"Authorization": f"Bearer {self.token_b}"}
        ))
        self.assertEqual(st_rep_b, 404)

    def test_orchestrator_preserves_risk_period_1y_2y_5y_and_fallbacks_subyear(self):
        captured_periods = []

        def _fake_risk(symbol, market=None, horizon="1m", period="2y"):
            captured_periods.append(period)
            return _mock_risk_ok(symbol=symbol, market=market or "NSE")

        expected_map = [
            ("1y", "1y"),
            ("2y", "2y"),
            ("5y", "5y"),
            ("3mo", "2y"),
            ("6mo", "2y"),
            ("1mo", "2y"),
        ]
        for requested, expected in expected_map:
            captured_periods.clear()
            with (
                patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()),
                patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()),
                patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=_mock_news_ok()),
                patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
                patch("app.services.orchestrator_service.analyze_stock_risk", side_effect=_fake_risk),
            ):
                res = run_central_research_orchestrator(
                    ticker="RELIANCE.NS",
                    market="NSE",
                    analysis_period=requested,
                    include_forecast=True,
                    include_risk=True,
                    persist=False,
                )
            self.assertTrue(res["success"])
            self.assertEqual(
                captured_periods,
                [expected],
                msg=f"Expected risk_period={expected} for analysis_period={requested}, got {captured_periods}",
            )

    def test_langgraph_graph_structure_and_stage_ordering(self):
        from app.services.orchestrator_service import build_research_supervisor_graph

        graph = build_research_supervisor_graph()
        graph_nodes = set(graph.get_graph().nodes.keys())
        for expected_node in (
            "validate_and_plan",
            "dispatch_agents",
            "validate_outputs",
            "prepare_retry",
            "evaluate_conflicts",
            "synthesize_report",
            "persist_results",
        ):
            self.assertIn(expected_node, graph_nodes)

        with (
            patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()),
            patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()),
            patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=_mock_news_ok()),
            patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
            patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()),
        ):
            out = run_central_research_orchestrator(ticker="RELIANCE.NS", market="NSE", persist=False)

        self.assertEqual(out["combined_summary"]["workflow_engine"], "langgraph")
        history = out["combined_summary"]["stage_history"]
        self.assertEqual(
            history,
            [
                "validate_and_plan",
                "dispatch_agents",
                "validate_outputs",
                "evaluate_conflicts",
                "synthesize_report",
            ],
        )

    def test_langgraph_transient_retry_succeeds_without_rerunning_healthy_agents(self):
        calls = {"fundamental": 0, "technical": 0, "news_sentiment": 0}

        def _fund(**kwargs):
            calls["fundamental"] += 1
            return _mock_fundamental_ok()

        def _tech(**kwargs):
            calls["technical"] += 1
            return _mock_technical_ok()

        def _flaky_news(**kwargs):
            calls["news_sentiment"] += 1
            if calls["news_sentiment"] == 1:
                raise RuntimeError("Upstream 503 temporarily unavailable")
            return _mock_news_ok()

        with (
            patch("app.services.orchestrator_service.analyze_company_fundamentals", side_effect=_fund),
            patch("app.services.orchestrator_service.analyze_stock_technicals", side_effect=_tech),
            patch("app.services.orchestrator_service.run_news_sentiment_agent", side_effect=_flaky_news),
            patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
            patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()),
        ):
            out = run_central_research_orchestrator(ticker="RELIANCE.NS", market="NSE", persist=False)

        self.assertTrue(out["success"])
        self.assertEqual(out["orchestration_status"], "COMPLETED")
        self.assertEqual(calls["news_sentiment"], 2)
        # Healthy agents must NOT be re-executed during retry loop
        self.assertEqual(calls["fundamental"], 1)
        self.assertEqual(calls["technical"], 1)
        self.assertEqual(out["agent_statuses"]["news_sentiment"]["status"], "SUCCESS")
        self.assertEqual(out["agent_statuses"]["news_sentiment"]["retry_count"], 1)
        self.assertIn("prepare_retry", out["combined_summary"]["stage_history"])

    def test_langgraph_retry_limit_strictly_capped_at_two_and_permanent_errors_not_retried(self):
        news_calls = {"count": 0}
        fund_calls = {"count": 0}

        def _always_transient_news(**kwargs):
            news_calls["count"] += 1
            return {"success": False, "error_code": "PROVIDER_ERROR", "error": "rate limit 429"}

        def _permanent_fund(**kwargs):
            fund_calls["count"] += 1
            return {"success": False, "error_code": "NOT_FOUND", "error": "Ticker not found"}

        with (
            patch("app.services.orchestrator_service.analyze_company_fundamentals", side_effect=_permanent_fund),
            patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=_mock_technical_ok()),
            patch("app.services.orchestrator_service.run_news_sentiment_agent", side_effect=_always_transient_news),
            patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
            patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()),
        ):
            out = run_central_research_orchestrator(ticker="RELIANCE.NS", market="NSE", persist=False)

        # 1 initial + 2 retries = 3 total attempts max
        self.assertEqual(news_calls["count"], 3)
        self.assertEqual(out["agent_statuses"]["news_sentiment"]["retry_count"], 2)
        self.assertEqual(out["agent_statuses"]["news_sentiment"]["status"], "FAILED")
        # Permanent NOT_FOUND must NOT be retried
        self.assertEqual(fund_calls["count"], 1)
        self.assertEqual(out["agent_statuses"]["fundamental"]["status"], "UNAVAILABLE")
        self.assertEqual(out["agent_statuses"]["fundamental"]["retry_count"], 0)
        # Healthy agents preserved
        self.assertEqual(out["agent_statuses"]["technical"]["status"], "SUCCESS")
        self.assertEqual(out["orchestration_status"], "PARTIAL_SUCCESS")

    def test_langgraph_malformed_output_rejected_by_validation_without_retry(self):
        tech_calls = {"count": 0}

        def _malformed_tech(**kwargs):
            tech_calls["count"] += 1
            return {"success": True}  # Missing trend_analysis & metadata dicts

        with (
            patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()),
            patch("app.services.orchestrator_service.analyze_stock_technicals", side_effect=_malformed_tech),
            patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=_mock_news_ok()),
            patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
            patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()),
        ):
            out = run_central_research_orchestrator(ticker="RELIANCE.NS", market="NSE", persist=False)

        self.assertEqual(tech_calls["count"], 1)
        self.assertEqual(out["agent_statuses"]["technical"]["status"], "FAILED")
        self.assertEqual(out["agent_statuses"]["technical"]["error_code"], "SCHEMA_VALIDATION_ERROR")
        self.assertIsNone(out["technical_analysis"])
        self.assertEqual(len(out["combined_summary"]["validation_errors"]), 1)
        self.assertEqual(out["orchestration_status"], "PARTIAL_SUCCESS")

    def test_langgraph_detects_cross_agent_conflicts_after_validation(self):
        bearish_tech = _mock_technical_ok()
        bearish_tech["trend_analysis"]["classification"] = "DOWNWARD"
        pos_news = _mock_news_ok()
        pos_news["summary"]["overall"]["dominant_label"] = "POSITIVE"
        pos_news["summary"]["overall"]["mean_confidence"] = 0.85

        with (
            patch("app.services.orchestrator_service.analyze_company_fundamentals", return_value=_mock_fundamental_ok()),
            patch("app.services.orchestrator_service.analyze_stock_technicals", return_value=bearish_tech),
            patch("app.services.orchestrator_service.run_news_sentiment_agent", return_value=pos_news),
            patch("app.services.orchestrator_service.generate_stock_forecast", return_value=_mock_forecast_ok()),
            patch("app.services.orchestrator_service.analyze_stock_risk", return_value=_mock_risk_ok()),
        ):
            out = run_central_research_orchestrator(ticker="RELIANCE.NS", market="NSE", persist=False)

        da = out["devils_advocate"]
        rule_ids = {c["rule_id"] for c in da["challenges"]}
        self.assertIn("DA_06_BEARISH_TECH_VS_POSITIVE_NEWS", rule_ids)
        self.assertIn("DA_07_FORECAST_VS_TECHNICAL_DIRECTION", rule_ids)
        self.assertEqual(out["combined_summary"]["devils_advocate"]["challenge_count"], da["challenge_count"])


if __name__ == "__main__":
    unittest.main()
