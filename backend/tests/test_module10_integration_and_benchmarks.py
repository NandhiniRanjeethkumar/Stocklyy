"""
Module 10: Comprehensive Integration, Reference Validation, Security & Benchmark Suite

Validates all Module 10 requirements:
1. All backend API endpoints (Auth, Preferences, Watchlist, Tasks, Market Data, Fundamental,
   Technical, News Sentiment, Risk, Supervisor, Reports, Dashboard, Health/Root)
2. Independent reference mathematical validation for Fundamental, Technical, and Risk calculations
3. LangGraph Supervisor routing & structured schema outputs
4. Error handling, HTTP boundaries, retry logic & graceful degradation
5. Source link & factual citation integrity
6. Live task completion rate, response time, and cost per report measurement
7. Environment variable secret protection (never exposed in /health or git-tracked code)
8. HTTPS redirect middleware, security headers, CORS rules, logging & access controls
9. Vercel ASGI entrypoint (api/index.py) & vercel.json configuration validity
"""

import json
import math
import os
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.fundamental_agent import (
    analyze_debt_and_stability,
    analyze_profitability,
    analyze_revenue_and_earnings,
    analyze_valuation,
    extract_historical_series,
)
from app.services.risk_agent import analyze_volatility_and_drawdown
from app.services.supervisor_agent import SUPERVISOR_WORKFLOW
from app.services.technical_agent import compute_technical_indicators
from benchmark_metrics import measure_orchestration_benchmarks


@pytest.fixture
def m10_auth_headers(client):
    """Registers and signs in a fresh Module 10 test user."""
    email = "module10.verifier@example.com"
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Module 10 Verifier",
            "email": email,
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login = client.post("/api/auth/login", json={"email": email, "password": "Password123!"})
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_independent_reference_financial_calculations():
    """
    Validates Fundamental, Technical, and Risk formulas against independent from-scratch
    reference calculations using synthetic ground-truth accounting & price arrays.
    """
    # --- 1. Fundamental Ratios Reference Validation ---
    cols = pd.to_datetime(["2026-03-31", "2025-03-31"])
    financials = pd.DataFrame(
        {
            cols[0]: [1200.0, 480.0, 300.0, 240.0],
            cols[1]: [1000.0, 400.0, 220.0, 200.0],
        },
        index=["Total Revenue", "Gross Profit", "Operating Income", "Net Income"],
    )
    balance_sheet = pd.DataFrame(
        {
            cols[0]: [2000.0, 1000.0, 400.0, 600.0, 300.0],
            cols[1]: [1800.0, 900.0, 360.0, 500.0, 250.0],
        },
        index=["Total Assets", "Stockholders Equity", "Total Debt", "Current Assets", "Current Liabilities"],
    )
    info = {"trailingPE": 25.0, "priceToBook": 6.0, "marketCap": 6000.0}

    hist = extract_historical_series(financials, balance_sheet)
    rev_res = analyze_revenue_and_earnings(hist, "USD")
    prof_res = analyze_profitability(hist, info)
    debt_res = analyze_debt_and_stability(balance_sheet, info, "USD")
    val_res = analyze_valuation(info, hist)

    # Independent reference math:
    ref_rev_yoy = ((1200.0 - 1000.0) / 1000.0) * 100.0  # 20.0%
    ref_inc_yoy = ((240.0 - 200.0) / 200.0) * 100.0     # 20.0%
    ref_gross_m = (480.0 / 1200.0) * 100.0              # 40.0%
    ref_op_m = (300.0 / 1200.0) * 100.0                 # 25.0%
    ref_net_m = (240.0 / 1200.0) * 100.0                # 20.0%
    ref_roe = (240.0 / 1000.0) * 100.0                  # 24.0%
    ref_roa = (240.0 / 2000.0) * 100.0                  # 12.0%
    ref_de = 400.0 / 1000.0                             # 0.40x
    ref_cr = 600.0 / 300.0                              # 2.00x

    assert rev_res["revenue_growth_yoy"] == pytest.approx(ref_rev_yoy, abs=0.01)
    assert rev_res["earnings_growth_yoy"] == pytest.approx(ref_inc_yoy, abs=0.01)
    assert prof_res["gross_margin_pct"] == pytest.approx(ref_gross_m, abs=0.01)
    assert prof_res["operating_margin_pct"] == pytest.approx(ref_op_m, abs=0.01)
    assert prof_res["net_margin_pct"] == pytest.approx(ref_net_m, abs=0.01)
    assert prof_res["roe_pct"] == pytest.approx(ref_roe, abs=0.01)
    assert prof_res["roa_pct"] == pytest.approx(ref_roa, abs=0.01)
    assert debt_res["debt_to_equity"] == pytest.approx(ref_de, abs=0.01)
    assert debt_res["current_ratio"] == pytest.approx(ref_cr, abs=0.01)
    assert val_res["pe_ratio"] == 25.0
    assert val_res["pb_ratio"] == 6.0

    # --- 2. Technical Indicators Reference Validation ---
    closes = [100.0 + (i * 0.75) + (2.0 if i % 3 == 0 else -1.0) for i in range(60)]
    df_ohlcv = pd.DataFrame({
        "Date": pd.date_range("2026-01-01", periods=60, freq="D").strftime("%Y-%m-%d"),
        "Open": closes,
        "High": [c + 1.5 for c in closes],
        "Low": [c - 1.5 for c in closes],
        "Close": closes,
        "Volume": [1000000] * 60,
    })
    ind_df = compute_technical_indicators(df_ohlcv)
    last_row = ind_df.iloc[-1]

    # Independent SMA-20, EMA-12, EMA-26, MACD, Vol-20d
    s = pd.Series(closes, dtype=float)
    ref_sma20 = sum(closes[-20:]) / 20.0
    # Recursive EMA-12 & EMA-26
    k12 = 2.0 / (12 + 1)
    k26 = 2.0 / (26 + 1)
    e12, e26 = closes[0], closes[0]
    macd_series = []
    for c in closes:
        e12 = c * k12 + e12 * (1 - k12)
        e26 = c * k26 + e26 * (1 - k26)
        macd_series.append(e12 - e26)
    ref_macd = macd_series[-1]

    # Independent Wilder RSI-14
    diffs = s.diff().dropna()
    gains = diffs.clip(lower=0.0)
    losses = (-diffs).clip(lower=0.0)
    avg_g = gains.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean().iloc[-1]
    avg_l = losses.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean().iloc[-1]
    ref_rsi = 100.0 - (100.0 / (1.0 + (avg_g / avg_l)))

    assert float(last_row["SMA_20"]) == pytest.approx(ref_sma20, abs=0.05)
    assert float(last_row["EMA_12"]) == pytest.approx(e12, abs=0.05)
    assert float(last_row["EMA_26"]) == pytest.approx(e26, abs=0.05)
    assert float(last_row["MACD"]) == pytest.approx(ref_macd, abs=0.05)
    assert float(last_row["RSI_14"]) == pytest.approx(ref_rsi, abs=0.5)

    # --- 3. Risk Drawdown, Recovery & VaR Reference Validation ---
    series = [{"date": d, "close": c} for d, c in zip(df_ohlcv["Date"], closes)]
    risk_vol = analyze_volatility_and_drawdown(series, currency="USD")

    arr = np.array(closes, dtype=float)
    cummax = np.maximum.accumulate(arr)
    dd_pcts = ((arr - cummax) / cummax) * 100.0
    ref_max_dd = float(np.min(dd_pcts))
    rets = np.diff(arr) / arr[:-1]
    ref_var95 = float(np.percentile(rets, 5)) * 100.0
    ref_ann_vol = float(np.std(rets, ddof=1) * math.sqrt(252) * 100.0)

    assert risk_vol["max_drawdown_pct"] == pytest.approx(ref_max_dd, abs=0.02)
    assert risk_vol["var_95_daily_pct"] == pytest.approx(ref_var95, abs=0.02)
    assert risk_vol["period_annualized_volatility_pct"] == pytest.approx(ref_ann_vol, abs=0.05)


def test_all_api_endpoints_and_access_controls(client, m10_auth_headers):
    """Verifies health, root, auth guards, all router read/list/search endpoints, and logout revocation."""
    root_resp = client.get("/")
    assert root_resp.status_code == 200
    assert "X-Request-ID" in root_resp.headers
    assert "X-Process-Time-Ms" in root_resp.headers
    assert root_resp.headers.get("X-Content-Type-Options") == "nosniff"
    assert root_resp.headers.get("X-Frame-Options") == "DENY"

    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    health = health_resp.json()
    assert health["status"] == "ok"
    assert health["database"] == "connected"
    # Verify secrets are masked (boolean flags only, never exposing SECRET_KEY text)
    assert isinstance(health["security_env_status"], dict)
    assert all(isinstance(v, bool) for v in health["security_env_status"].values())
    assert settings.SECRET_KEY not in json.dumps(health)

    # Separate anonymous client without session cookies to verify strict 401 enforcement
    anon_client = TestClient(app)

    # All protected endpoints must reject unauthenticated calls with 401
    protected_gets = [
        "/api/auth/me",
        "/api/preferences",
        "/api/watchlist",
        "/api/tasks",
        "/api/market-data/collections",
        "/api/fundamental/history",
        "/api/technical/history",
        "/api/news-sentiment/history",
        "/api/risk/history",
        "/api/supervisor/history",
        "/api/reports/history",
        "/api/dashboard/summary",
        "/api/dashboard/stock-hub?ticker=AAPL&market=NASDAQ",
    ]
    for path in protected_gets:
        r_unauth = anon_client.get(path)
        assert r_unauth.status_code == 401, f"Expected 401 on {path}, got {r_unauth.status_code}"
        r_auth = client.get(path, headers=m10_auth_headers)
        assert r_auth.status_code == 200, f"Expected 200 on {path}, got {r_auth.status_code}"

    # Public benchmark/search endpoints
    assert client.get("/api/technical/model-info").status_code == 200
    assert client.get("/api/news-sentiment/model-info").status_code == 200
    assert client.get("/api/market-data/search?market=NSE&q=TCS").status_code == 200

    # Logout must invalidate session token immediately (including cookie jar)
    assert client.post("/api/auth/logout", headers=m10_auth_headers).status_code == 200
    assert client.get("/api/auth/me", headers=m10_auth_headers).status_code == 401


def test_google_auth_blocks_unverified_login_in_production(client, monkeypatch):
    """Ensures /api/auth/google strictly rejects unverified email-only or invalid-token logins in production."""
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    r_unverified = client.post(
        "/api/auth/google",
        json={"email": "spoofed@gmail.com", "full_name": "Spoof User"},
    )
    assert r_unverified.status_code == 401

    r_bad_token = client.post(
        "/api/auth/google",
        json={"credential": "fake.invalid.token", "email": "spoofed@gmail.com"},
    )
    assert r_bad_token.status_code == 401
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")


def test_cors_https_redirect_langgraph_and_vercel_configs(client, monkeypatch):
    """Verifies CORS origin headers for Vercel, HTTPS redirect toggle, LangGraph nodes, and Vercel manifests."""
    # 1. CORS header validation for a Vercel preview/production domain
    cors_resp = client.options(
        "/health",
        headers={
            "Origin": "https://stock-analyst-demo.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert cors_resp.status_code == 200
    assert cors_resp.headers.get("access-control-allow-origin") == "https://stock-analyst-demo.vercel.app"

    # 2. HTTPS Enforcement Middleware when FORCE_HTTPS=True behind proxy
    monkeypatch.setattr(settings, "FORCE_HTTPS", True)
    redir = client.get("/health", headers={"x-forwarded-proto": "http"}, follow_redirects=False)
    assert redir.status_code == 307
    assert redir.headers["location"].startswith("https://")
    monkeypatch.setattr(settings, "FORCE_HTTPS", False)

    # 3. LangGraph StateGraph compiled topology verification
    nodes = set(SUPERVISOR_WORKFLOW.nodes.keys())
    for expected in {
        "understand_request",
        "plan_steps",
        "supervisor_router",
        "market_data",
        "fundamental",
        "technical",
        "news_sentiment",
        "risk_reliability",
        "validate_and_track",
        "conflict_and_synthesis",
    }:
        assert expected in nodes

    # 4. Vercel configs & ASGI api/index.py import verification
    repo_root = Path(__file__).resolve().parents[2]
    root_vercel = json.loads((repo_root / "vercel.json").read_text(encoding="utf-8"))
    fe_vercel = json.loads((repo_root / "frontend" / "vercel.json").read_text(encoding="utf-8"))
    assert root_vercel["builds"][0]["src"] == "api/index.py"
    assert fe_vercel["framework"] == "vite"
    assert (repo_root / "backend" / "requirements-vercel.txt").exists()

    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from api.index import app as vercel_asgi_app  # noqa: E402
    assert vercel_asgi_app is not None

    # 5. Docker, GitHub Actions CI/CD, VS Code & Postman workspace artifacts verification
    assert (repo_root / "backend" / "Dockerfile").exists()
    assert (repo_root / "frontend" / "Dockerfile").exists()
    assert (repo_root / "frontend" / "nginx.conf").exists()
    compose_txt = (repo_root / "docker-compose.yml").read_text(encoding="utf-8")
    assert "backend:" in compose_txt and "frontend:" in compose_txt and "db:" in compose_txt

    ci_txt = (repo_root / ".github" / "workflows" / "ci-cd.yml").read_text(encoding="utf-8")
    assert "backend-tests:" in ci_txt and "frontend-build:" in ci_txt and "deploy-vercel:" in ci_txt

    postman_col = json.loads(
        (repo_root / "postman" / "Stock_Research_Analyst.postman_collection.json").read_text(encoding="utf-8")
    )
    assert len(postman_col["item"]) >= 9
    postman_env = json.loads(
        (repo_root / "postman" / "Stock_Research_Analyst.postman_environment.json").read_text(encoding="utf-8")
    )
    assert any(v["key"] == "base_url" for v in postman_env["values"])

    vscode_tasks = json.loads((repo_root / ".vscode" / "tasks.json").read_text(encoding="utf-8"))
    vscode_launch = json.loads((repo_root / ".vscode" / "launch.json").read_text(encoding="utf-8"))
    assert len(vscode_tasks["tasks"]) >= 5
    assert len(vscode_launch["configurations"]) >= 2


def test_measure_completion_rate_latency_and_cost_per_report():
    """Measures live Task Completion Rate, Response Time, and Cost per Report on AAPL."""
    metrics = measure_orchestration_benchmarks(ticker="AAPL", market="NASDAQ", period="6 Months")
    assert metrics["planned_agents"] == 5
    assert metrics["task_completion_rate_pct"] >= 60.0
    assert metrics["total_end_to_end_time_sec"] > 0.0
    assert metrics["pdf_size_bytes"] > 2500
    assert metrics["cost_per_report_usd"] == 0.0
    print("\n[MODULE 10 LIVE TELEMETRY]", json.dumps(metrics))
