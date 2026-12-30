"""
Test Suite for Module 7: LangGraph Supervisor Agent & Multi-Agent Orchestration
Validates:
1. Natural-language prompt understanding & dynamic step planning
2. Retry logic on transient failure (fails once, retries within limit, succeeds)
3. Exact prompt example: News Agent fails repeatedly -> retries up to max_retries,
   marks news_sentiment Unavailable without fabricating articles, detects cross-agent conflicts,
   and generates Partial (Degraded) final consolidated report
4. Live LangGraph multi-agent orchestration on AAPL (NASDAQ)
5. End-to-end /api/supervisor API CRUD, strict exchange validation, and PostgreSQL upsert deduplication
"""

import pytest

from app.services import supervisor_agent
from app.services.supervisor_agent import run_supervisor_orchestration


@pytest.fixture
def auth_headers(client):
    """Registers and logs in a test user to obtain JWT authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Supervisor Orchestrator Analyst",
            "email": "supervisor.orchestrator@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={
            "email": "supervisor.orchestrator@example.com",
            "password": "Password123!",
        },
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _mock_market_data(_state):
    return {
        "formatted_symbol": "TCS.NS",
        "total_trading_days": 120,
        "recent_ohlcv": [{"date": "2026-12-01", "open": 4000, "high": 4050, "low": 3980, "close": 4020, "volume": 1000000}],
    }


def _mock_fundamental_declining(_state):
    return {
        "ticker": "TCS",
        "company_name": "Tata Consultancy Services Ltd",
        "market": "NSE",
        "currency": "INR",
        "sector": "Technology",
        "industry": "IT Services",
        "reporting_period": "FY 2026",
        "health_score": {"score": 44.0, "grade": "D", "verdict": "Elevated Financial Vulnerability"},
        "revenue_earnings_analysis": {"revenue_growth_yoy": -3.2, "earnings_growth_yoy": -14.5},
        "profitability_analysis": {"net_margin_pct": 12.1, "operating_margin_pct": 16.5, "roe_pct": 18.0},
        "debt_stability_analysis": {"debt_to_equity": 0.12, "current_ratio": 2.4},
        "valuation_analysis": {"pe_ratio": 28.0},
        "historical_trends": [{"year": "2026"}],
        "missing_data_audit": {"missing_items": []},
    }


def _mock_technical_bullish(_state):
    return {
        "ticker": "TCS",
        "company_name": "Tata Consultancy Services Ltd",
        "market": "NSE",
        "currency": "INR",
        "sector": "Technology",
        "overall_signal": "Upward Trend",
        "technical_score": 78.0,
        "trend_summary": {"period_return_pct": 11.4, "trend_regime": "Uptrend", "trading_sessions": 120, "latest_close": 4100.0},
        "chart_series": [{"date": f"2026-06-{i + 1:02d}", "close": 3800.0 + i * 12.0} for i in range(25)],
        "forecast": {"enabled": True, "available": True, "projections": []},
    }


def test_prompt_understanding_and_transient_retry_recovery(monkeypatch):
    """Tests natural-language request parsing + automatic retry when News Agent fails on attempt #1."""
    news_calls = {"count": 0}

    def flaky_news(_state):
        news_calls["count"] += 1
        if news_calls["count"] == 1:
            raise RuntimeError("Temporary RSS feed timeout")
        return {
            "ticker": "TCS",
            "company_name": "Tata Consultancy Services Ltd",
            "market": "NSE",
            "overall_sentiment": "Positive",
            "sentiment_score": 45.0,
            "article_count": 4,
            "official_announcements": [],
            "conflicts_and_uncertainties": {"has_conflicting_reports": False, "uncertain_count": 0},
        }

    def safe_risk(state):
        outputs = state["agent_outputs"]
        return supervisor_agent.run_risk_agent_analysis(
            ticker=state["ticker"],
            market=state["market"],
            company_name=state.get("company_name"),
            period=state["period"],
            precomputed_fundamental=outputs.get("fundamental"),
            precomputed_technical=outputs.get("technical"),
            precomputed_news=outputs.get("news_sentiment"),
        )

    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "market_data", _mock_market_data)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "fundamental", _mock_fundamental_declining)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "technical", _mock_technical_bullish)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "news_sentiment", flaky_news)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "risk_reliability", safe_risk)

    res = run_supervisor_orchestration(
        prompt="Analyze TCS on NSE over 6 Months covering technicals, fundamentals, news and risk",
        max_retries=2,
    )

    assert res["ticker"] == "TCS"
    assert res["market"] == "NSE"
    assert res["period"] == "6 Months"
    assert res["status"] == "Completed"
    assert news_calls["count"] == 2
    assert res["retry_counts"]["news_sentiment"] == 1
    assert res["step_statuses"]["news_sentiment"] == "Completed"
    assert res["validation_report"]["news_sentiment"]["attempts"] == 2
    assert any(ev["status"] == "Retrying" and ev["agent"] == "news_sentiment" for ev in res["execution_trace"])
    assert res["conflicting_findings"]["conflict_count"] >= 1


def test_news_failure_exhausts_retries_marks_unavailable_no_fabrication(monkeypatch):
    """
    Verifies exact module example:
    When News Agent fails repeatedly beyond max_retries, Supervisor retries up to limit,
    marks news_sentiment 'Unavailable' without fabricating articles, surfaces conflicts
    among completed agents, and triggers final report generation cleanly.
    """
    news_calls = {"count": 0}

    def always_failing_news(_state):
        news_calls["count"] += 1
        raise ConnectionError("Permitted news feed unreachable")

    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "market_data", _mock_market_data)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "fundamental", _mock_fundamental_declining)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "technical", _mock_technical_bullish)
    monkeypatch.setitem(supervisor_agent.AGENT_RUNNERS, "news_sentiment", always_failing_news)
    # Note: risk_reliability uses real runner with skip_agents so it respects unavailable news without re-fetching!

    res = run_supervisor_orchestration(
        ticker="TCS",
        market="NSE",
        period="6 Months",
        max_retries=2,
    )

    # 1 initial + 2 retries = 3 total attempts
    assert news_calls["count"] == 3
    assert res["retry_counts"]["news_sentiment"] == 2
    assert res["step_statuses"]["news_sentiment"] == "Unavailable"
    assert "news_sentiment" in res["unavailable_agents"]
    assert "news_sentiment" not in res["agent_outputs"]
    assert res["final_report"]["scorecard"]["news_articles"] is None
    assert "Zero news articles fabricated" in res["final_report"]["executive_dossier"]
    assert res["status"] == "Partial (Degraded)"
    assert res["step_statuses"]["risk_reliability"] == "Completed"
    assert res["conflicting_findings"]["conflict_count"] >= 1


def test_live_supervisor_orchestration_aapl():
    """Executes real end-to-end LangGraph Supervisor orchestration on AAPL (NASDAQ)."""
    res = run_supervisor_orchestration(
        prompt="Run complete research on AAPL on NASDAQ for 1 Year",
        ticker="AAPL",
        market="NASDAQ",
        period="1 Year",
        max_retries=1,
    )
    assert res["ticker"] == "AAPL"
    assert res["market"] == "NASDAQ"
    assert res["status"] in ("Completed", "Partial (Degraded)")
    assert len(res["research_plan"]) >= 5
    assert res["step_statuses"]["fundamental"] == "Completed"
    assert res["step_statuses"]["technical"] == "Completed"
    assert res["step_statuses"]["risk_reliability"] == "Completed"
    assert "Supervisor Multi-Agent Research Dossier" in res["final_report"]["executive_dossier"]


def test_supervisor_api_crud_validation_and_upsert(client, auth_headers):
    """Tests POST /api/supervisor/orchestrate, exchange check, /history upsert, GET/{run_id}, DELETE/{run_id}."""
    bad = client.post(
        "/api/supervisor/orchestrate",
        json={"ticker": "AAPL", "market": "NSE", "period": "1 Year"},
        headers=auth_headers,
    )
    assert bad.status_code == 400

    r1 = client.post(
        "/api/supervisor/orchestrate",
        json={
            "prompt": "Analyze AAPL over 6 Months",
            "ticker": "AAPL",
            "market": "NASDAQ",
            "period": "6 Months",
            "max_retries": 1,
        },
        headers=auth_headers,
    )
    assert r1.status_code == 201
    d1 = r1.json()
    rid = d1["run_id"]
    assert d1["ticker"] == "AAPL"

    # Re-run same (user, ticker, market) -> upserts cleanly in PostgreSQL
    r2 = client.post(
        "/api/supervisor/orchestrate",
        json={
            "ticker": "AAPL",
            "market": "NASDAQ",
            "period": "1 Year",
            "max_retries": 2,
        },
        headers=auth_headers,
    )
    assert r2.status_code == 201
    assert r2.json()["run_id"] == rid

    hist = client.get("/api/supervisor/history", headers=auth_headers)
    assert hist.status_code == 200
    aapl_rows = [row for row in hist.json() if row["ticker"] == "AAPL" and row["market"] == "NASDAQ"]
    assert len(aapl_rows) == 1
    assert aapl_rows[0]["period"] == "1 Year"

    detail = client.get(f"/api/supervisor/{rid}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["run_id"] == rid
    assert "final_report" in detail.json()

    del_resp = client.delete(f"/api/supervisor/{rid}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/supervisor/{rid}", headers=auth_headers).status_code == 404
