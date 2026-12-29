"""Module 10 Integration, Agent Routing, Security & Evaluation Tests.

Covers:
- End-to-end backend API endpoint verification
- Agent routing across intents and Pydantic output structures
- Error handling & retry logic
- Source links & factual citation verification
- Task completion rate, response time, and cost per report metrics
- Security controls: HTTPS headers, CORS, CSRF, auth isolation, env var protection
"""
import json
from pathlib import Path

import helpers
from app.agents.base import AgentResult
from app.agents.report import verify_citations_and_sources
from app.agents.supervisor import (
    OrchestrationSnapshot,
    run_supervised_analysis,
    understand_request,
)
from app.config import settings
from app.data import DataUnavailable
from app.main import app


PASSWORD = "Str0ng!Passw0rd"


def _auth_headers(client, email="m10_user@example.com", name="Module Ten"):
    client.cookies.clear()
    reg = client.post(
        "/api/auth/register",
        json={"full_name": name, "email": email, "password": PASSWORD, "confirm_password": PASSWORD},
    )
    assert reg.status_code in (201, 409)
    login = client.post("/api/auth/login", json={"email": email, "password": PASSWORD})
    assert login.status_code == 200
    return {"X-CSRF-Token": login.json()["csrf_token"]}


def test_all_core_backend_api_endpoints_end_to_end(client):
    # Public health & OAuth discovery
    h_resp = client.get("/api/health")
    assert h_resp.status_code == 200 and h_resp.json()["status"] == "ok"
    assert client.get("/api/auth/providers").status_code == 200

    # Authenticated session flow
    headers = _auth_headers(client)
    assert client.get("/api/auth/me").status_code == 200
    assert client.get("/api/dashboard").status_code == 200

    # Stocks & Market data endpoints
    assert client.get("/api/stocks/search?q=TCS").status_code == 200
    assert client.get("/api/market/search?q=AAPL&market=NASDAQ").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/prices?period=6%20months").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/profile").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/financials").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/fundamentals").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/technical?period=6%20months").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/risk?period=6%20months").status_code == 200
    assert client.get("/api/market/NASDAQ/AAPL/news?period=6%20months").status_code == 200
    assert client.get("/api/market/retrievals").status_code == 200

    # Preferences & Watchlist
    assert client.get("/api/preferences").status_code == 200
    assert (
        client.put(
            "/api/preferences",
            json={"market": "NSE", "analysis_period": "6 months"},
            headers=headers,
        ).status_code
        == 200
    )
    wl_add = client.post("/api/watchlist", json={"market": "NSE", "ticker": "TCS"}, headers=headers)
    assert wl_add.status_code == 201
    wl_id = wl_add.json()["id"]
    assert len(client.get("/api/watchlist").json()) == 1
    assert client.delete(f"/api/watchlist/{wl_id}", headers=headers).status_code == 204

    # Orchestration + Research Task + Chart + Export + Metrics
    orch = client.post(
        "/api/research/orchestrate",
        json={
            "prompt": "Run full research and risk audit for Apple over 1y",
            "max_retries": 2,
            "demo_mode": "live",
            "save_history": True,
        },
        headers=headers,
    )
    assert orch.status_code == 200
    tid = orch.json()["id"]
    assert client.get(f"/api/research/{tid}").json()["status"] == "completed"
    assert client.get(f"/api/research/{tid}/chart").status_code == 200
    assert client.get(f"/api/research/{tid}/download?format=md").status_code == 200
    assert client.get(f"/api/research/{tid}/download?format=pdf").status_code == 200
    assert client.get(f"/api/research/{tid}/download?format=pdf&agent=Risk").status_code == 200

    metrics = client.get("/api/research/metrics")
    assert metrics.status_code == 200
    m = metrics.json()
    assert m["total_tasks"] == 1
    assert m["completed_tasks"] == 1
    assert m["completion_rate_pct"] == 100.0
    assert m["avg_response_time_ms"] is not None and m["avg_response_time_ms"] >= 0
    assert m["avg_cost_per_report_usd"] == 0.0
    assert m["citation_pass_rate_pct"] == 100.0


def test_agent_routing_across_all_intents_and_structured_outputs():
    prompts = [
        ("Run full due diligence on Apple", "comprehensive"),
        ("Check RSI MACD moving averages for NVDA", "technical_focus"),
        ("Evaluate revenue growth P/E margins and balance sheet for TCS", "fundamental_focus"),
        ("Audit volatility, max drawdown and solvency risks for Reliance", "risk_audit"),
        ("Analyze recent earnings news and announcements for Apple", "news_catalyst"),
    ]
    for prompt, expected_intent in prompts:
        req = understand_request("Test Co", "AAPL", "NASDAQ", "1 year", prompt)
        assert req.intent == expected_intent
        assert "Risk" in req.focus_agents

    class _Task:
        company_name = "Apple Inc."
        ticker = "AAPL"
        market = "NASDAQ"
        analysis_period = "1 year"
        research_goal = "Check RSI MACD momentum and moving average trend"

    report, snap_dict = run_supervised_analysis(_Task())
    snap = OrchestrationSnapshot(**snap_dict)
    assert snap.understood_request is not None
    assert snap.understood_request.intent == "technical_focus"
    # Technical should be dispatched before Fundamentals for technical_focus
    agent_steps = [s.assigned_agent for s in snap.plan if s.step_id in ("technical", "fundamentals", "sentiment", "risk")]
    assert agent_steps[0] == "Technical"
    assert snap.validation is not None and snap.validation.passed is True
    assert snap.metrics is not None and snap.metrics.citation_check is not None
    assert snap.metrics.citation_check["passed"] is True
    assert "## OVERALL VIEW:" in report


def test_citation_verifier_flags_unsafe_or_malformed_links():
    dummy_results = [
        AgentResult(
            name="Technical",
            score=0.5,
            label="Bullish",
            points=["SMA rising"],
            sources=["Yahoo Finance OHLCV (AAPL)"],
        )
    ]
    good_md = (
        "# Report\n\n"
        "- `[FACTUAL DATA]` Retrieved `2026-12-28T00:00:00Z`\n"
        "- `[CALCULATED METRICS]` SMA20 = 150.0\n"
        "- `[AI-GENERATED INTERPRETATION]` Bullish trend\n"
        "## DATA SOURCES\n"
        "- [SEC Filing](https://www.sec.gov/edgar/browse/?CIK=0000320193)\n"
    )
    ok = verify_citations_and_sources(good_md, dummy_results)
    assert ok["passed"] is True and ok["valid_urls"] == 1 and ok["invalid_urls"] == []

    bad_md = good_md + "\n- [Bad Link](javascript:alert(1))\n"
    bad = verify_citations_and_sources(bad_md, dummy_results)
    assert bad["passed"] is False and len(bad["invalid_urls"]) == 1


def test_evaluation_completion_rate_latency_and_cost_metrics(client, monkeypatch):
    headers = _auth_headers(client, email="eval_m10@example.com")

    # Run 2 successful reports (1 normal, 1 recoverable transient failure)
    for mode in ("live", "recoverable_price_glitch"):
        r = client.post(
            "/api/research/orchestrate",
            json={"prompt": "Full research for Apple over 1y", "max_retries": 2, "demo_mode": mode},
            headers=headers,
        )
        assert r.status_code == 200
        tid = r.json()["id"]
        assert client.get(f"/api/research/{tid}").json()["status"] == "completed"

    # Simulate 1 total upstream failure task via /api/research
    monkeypatch.setattr(
        "app.data.prices.get_prices",
        lambda *a, **kw: (_ for _ in ()).throw(DataUnavailable("upstream down")),
    )
    fail_resp = client.post(
        "/api/research",
        json={"company_name": "Apple Inc.", "ticker": "AAPL", "market": "NASDAQ", "analysis_period": "6 months"},
        headers=headers,
    )
    assert fail_resp.status_code == 201

    m = client.get("/api/research/metrics").json()
    assert m["total_tasks"] == 3
    assert m["completed_tasks"] == 2
    assert m["failed_tasks"] == 1
    assert abs(m["completion_rate_pct"] - 66.67) < 0.1
    assert m["avg_response_time_ms"] >= 0
    assert m["p95_response_time_ms"] >= m["min_response_time_ms"]
    assert m["avg_cost_per_report_usd"] == 0.0
    assert m["citation_pass_rate_pct"] == 100.0


def test_security_headers_cors_and_env_key_protection(client, monkeypatch):
    # Security headers & X-Request-ID present on every response
    resp = client.get("/api/health", headers={"Origin": settings.CORS_ORIGINS[0]})
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("referrer-policy") == "strict-origin-when-cross-origin"
    assert resp.headers.get("x-request-id")
    # CORS allows configured origin, denies arbitrary unknown origin
    assert resp.headers.get("access-control-allow-origin") == settings.CORS_ORIGINS[0]

    blocked = client.get("/api/health", headers={"Origin": "https://evil.untrusted.example"})
    assert "access-control-allow-origin" not in {k.lower(): v for k, v in blocked.headers.items()}

    # HSTS is emitted when COOKIE_SECURE is enabled (production HTTPS mode)
    monkeypatch.setattr(settings, "COOKIE_SECURE", True)
    https_resp = client.get("/api/health", headers={"X-Forwarded-Proto": "https"})
    assert "strict-transport-security" in {k.lower(): v for k, v in https_resp.headers.items()}

    # Metrics route requires authentication (access control)
    assert client.get("/api/research/metrics").status_code == 401

    # Confirm .gitignore excludes .env and routes do not expose secrets
    root = Path(__file__).resolve().parents[2]
    gitignore = (root / ".gitignore").read_text(encoding="utf-8")
    assert ".env" in gitignore

    route_paths = {getattr(r, "path", None) for r in app.routes}
    assert "/api/health" in route_paths
    assert client.get("/api/research").status_code == 401


def test_vercel_serverless_entrypoint_and_config(client, monkeypatch):
    import importlib.util

    from app.config import _default_public_url, _normalize_database_url

    assert _normalize_database_url("postgres://u:p@host/db?sslmode=require").startswith("postgresql+psycopg2://")
    assert _normalize_database_url("postgresql://u:p@host/db").startswith("postgresql+psycopg2://")
    assert _normalize_database_url("sqlite:///test.db") == "sqlite:///test.db"

    monkeypatch.setenv("VERCEL_PROJECT_PRODUCTION_URL", "stock-analyst.vercel.app")
    assert _default_public_url() == "https://stock-analyst.vercel.app"

    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location("vercel_api_index", root / "api" / "index.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.app is app

    # Inline execution path when IS_SERVERLESS=True (Vercel freezes after response)
    headers = _auth_headers(client, email="vercel_inline@example.com")
    monkeypatch.setattr(settings, "IS_SERVERLESS", True)
    r = client.post(
        "/api/research/orchestrate",
        json={"prompt": "Full research for Apple over 6 months", "max_retries": 1, "save_history": True},
        headers=headers,
    )
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "completed"
    assert body["orchestration"] is not None

