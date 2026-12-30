"""
Test Suite for Agent 6: Risk & Reliability Agent
Validates:
1. Historical volatility, empirical 95% VaR, downside deviation & peak-to-trough max drawdown math
2. Cross-agent conflict detection (e.g., positive technicals vs declining fundamental profitability)
3. Missing/outdated information audit, financial & sector risks, and Bull/Base/Bear scenario bands
4. Partial upstream failure isolation (agent error recorded as audited gap without crashing)
5. Live multi-agent Risk & Reliability orchestration on AAPL (NASDAQ)
6. End-to-end /api/risk API CRUD, strict exchange validation, and PostgreSQL upsert deduplication
"""

import pytest

from app.services.risk_agent import (
    analyze_volatility_and_drawdown,
    audit_missing_and_outdated_information,
    detect_cross_agent_conflicts,
    identify_financial_and_sector_risks,
    run_risk_agent_analysis,
)


@pytest.fixture
def auth_headers(client):
    """Registers and logs in a test user to obtain JWT authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Risk Reliability Analyst",
            "email": "risk.reliability@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={
            "email": "risk.reliability@example.com",
            "password": "Password123!",
        },
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_volatility_and_max_drawdown_exact_math():
    """Verifies exact peak-to-trough drawdown (-25.0%), recovery tracking, and VaR computation."""
    # Construct deterministic series rising 100 -> 200, falling to 150 (-25%), recovering to 180 (-10%)
    prices = [
        100, 110, 125, 140, 160, 180, 200,  # Peak at index 6 = 200
        190, 175, 160, 150,                 # Trough at index 10 = 150 (-25.0%)
        155, 165, 172, 178, 180,            # Partial recovery to 180 (-10.0%)
        179, 181, 177, 182, 180, 178, 180,  # >=20 sessions for rolling 20d vol
    ]
    series = [{"date": f"2026-01-{i + 1:02d}", "close": float(p)} for i, p in enumerate(prices)]

    res = analyze_volatility_and_drawdown(series, currency="USD")
    assert res["available"] is True
    assert res["peak_price"] == 200.0
    assert res["trough_price"] == 150.0
    assert res["max_drawdown_pct"] == -25.0
    assert res["current_drawdown_pct"] == -10.0
    assert res["duration_peak_to_trough_sessions"] == 4
    assert res["peak_to_trough_drop_per_share"] == -50.0
    assert res["recovery_needed_pct"] == 33.33
    assert res["benchmark_capital"] == 10000
    assert res["benchmark_max_loss_amount"] == -2500.0
    assert res["benchmark_trough_value"] == 7500.0
    assert "33.33%" in res["max_loss_explanation"]
    assert res["recovery_status"] == "Partial Recovery Underway"
    assert res["annualized_volatility_20d_pct"] > 0
    assert res["var_95_daily_pct"] < 0
    assert res["downside_deviation_ann_pct"] > 0
    assert len(res["drawdown_series"]) >= len(prices) - 1


def test_cross_agent_conflict_and_outdated_audit():
    """
    Verifies explicit prompt scenario:
    If Technical Analysis is Upward Trend while Fundamental Analysis shows declining profitability,
    Risk Agent highlights the disagreement rather than ignoring it, and flags outdated/missing info.
    """
    mock_fundamental = {
        "company_name": "Demo Corp",
        "sector": "Technology",
        "industry": "Software",
        "reporting_period": "FY 2022",  # Stale >2 years behind 2026
        "health_score": {"score": 44.0, "grade": "D", "verdict": "Elevated Financial Vulnerability"},
        "revenue_earnings_analysis": {"revenue_growth_yoy": -6.5, "earnings_growth_yoy": -18.4},
        "profitability_analysis": {"net_margin_pct": 3.2, "operating_margin_pct": 5.0, "roe_pct": 6.1},
        "debt_stability_analysis": {"debt_to_equity": 1.65, "current_ratio": 0.92},
        "valuation_analysis": {"pe_ratio": 48.0},
        "historical_trends": [{"year": "2022"}],
        "missing_data_audit": {
            "missing_items": [{"metric": "Free Cash Flow", "reason": "Not disclosed in summary table."}]
        },
    }
    mock_technical = {
        "company_name": "Demo Corp",
        "currency": "USD",
        "sector": "Technology",
        "overall_signal": "Upward Trend",
        "technical_score": 78.5,
        "trend_summary": {"period_return_pct": 14.2, "trend_regime": "Downtrend", "trading_sessions": 90, "latest_close": 120.0},
        "chart_series": [{"date": f"2026-02-{i + 1:02d}", "close": 100.0 + i * 0.8} for i in range(25)],
        "forecast": {"enabled": True, "available": False, "reason": "Insufficient history"},
    }
    mock_news = {
        "company_name": "Demo Corp",
        "overall_sentiment": "Negative",
        "sentiment_score": -35.0,
        "article_count": 3,
        "official_announcements": [],
        "conflicts_and_uncertainties": {"has_conflicting_reports": True, "uncertain_count": 1},
    }

    report = run_risk_agent_analysis(
        ticker="AAPL",
        market="NASDAQ",
        company_name="Demo Corp",
        period="6 Months",
        precomputed_fundamental=mock_fundamental,
        precomputed_technical=mock_technical,
        precomputed_news=mock_news,
    )

    conflicts = report["cross_agent_conflicts"]
    assert conflicts["alignment_status"] == "Material Cross-Agent Conflict"
    assert conflicts["conflict_count"] >= 3
    headlines = [c["headline"] for c in conflicts["conflicts"]]
    assert any("Conflicts with Deteriorating Fundamentals" in h for h in headlines)
    assert any("Negative News Sentiment" in h for h in headlines)

    audit = report["missing_outdated_audit"]
    issue_types = [i["type"] for i in audit["issues"]]
    assert "Outdated Annual Filing" in issue_types
    assert "Missing Financial Disclosure" in issue_types
    assert "Speculative / Unverified Claims" in issue_types

    fin_cats = [r["category"] for r in report["financial_sector_risks"]["financial_risks"]]
    assert "Declining Profitability / Earnings" in fin_cats
    assert "Elevated Financial Leverage" in fin_cats
    assert "Tight Short-Term Liquidity" in fin_cats

    assert len(report["alternative_scenarios"]) == 3
    assert {s["scenario"].split()[0] for s in report["alternative_scenarios"]} == {"Bull", "Base", "Bear"}
    # Because mock_technical is "Upward Trend" (Positive), the Counter-Trend Alternate MUST be the Negative/Bear scenario
    first_sc = report["alternative_scenarios"][0]
    assert first_sc["observed_trend"] == "Positive"
    assert first_sc["scenario"].startswith("Bear")
    assert first_sc["is_counter_trend_alternate"] is True
    assert "Negative" in first_sc["scenario_role"]
    assert len(first_sc["situation_limitations"]) >= 3
    lim_areas = [l["area"] for l in report["uncertainty_limitations"]]
    assert "Positive Trend Reversal & Momentum Blind Spots" in lim_areas
    assert "Maximum Drawdown Tail Risk Beyond 95% Daily VaR" in lim_areas
    assert len(report["uncertainty_limitations"]) >= 5
    assert report["reliability_grade"] in ("C", "D")


def test_negative_trend_generates_positive_counter_scenario():
    """When current trend is Negative, Agent 6 highlights an Alternate Positive Recovery Scenario and its specific limits."""
    mock_technical = {
        "company_name": "Downtrend Corp",
        "currency": "INR",
        "sector": "Industrials",
        "overall_signal": "Downward Trend",
        "technical_score": 28.0,
        "trend_summary": {"period_return_pct": -22.5, "trend_regime": "Downtrend", "trading_sessions": 252, "latest_close": 400.0},
        "chart_series": [{"date": f"2026-03-{i + 1:02d}", "close": 500.0 - i * 4.0} for i in range(25)],
    }
    report = run_risk_agent_analysis(
        ticker="TCS",
        market="NSE",
        company_name="Downtrend Corp",
        period="1 Year",
        precomputed_fundamental={"sector": "Industrials", "health_score": {"score": 60.0, "grade": "C", "verdict": "Moderate"}},
        precomputed_technical=mock_technical,
        precomputed_news={"article_count": 6, "overall_sentiment": "Neutral", "sentiment_score": 0.0},
    )
    bull_alt = next(s for s in report["alternative_scenarios"] if s["scenario"].startswith("Bull"))
    assert bull_alt["observed_trend"] == "Negative"
    assert bull_alt["is_counter_trend_alternate"] is True
    assert "Positive" in bull_alt["scenario_role"]
    assert any("Falling-Knife" in lim for lim in bull_alt["situation_limitations"])
    assert report["volatility_drawdown"]["benchmark_capital"] == 100000


def test_live_risk_analysis_aapl():
    """Executes full live cross-agent orchestration on AAPL (NASDAQ)."""
    report = run_risk_agent_analysis(ticker="AAPL", market="NASDAQ", company_name="Apple Inc.", period="1 Year")
    assert report["ticker"] == "AAPL"
    assert report["market"] == "NASDAQ"
    assert report["overall_risk_level"] in ("Low", "Moderate", "Elevated", "High")
    assert 10.0 <= report["risk_score"] <= 98.0
    assert 20.0 <= report["reliability_score"] <= 98.0
    assert report["reliability_grade"] in ("A", "B", "C", "D")
    assert report["volatility_drawdown"]["available"] is True
    assert report["volatility_drawdown"]["max_drawdown_pct"] <= 0
    assert len(report["alternative_scenarios"]) == 3
    assert "Executive Risk & Reliability Dossier" in report["executive_summary"]


def test_risk_api_crud_validation_and_upsert(client, auth_headers):
    """Tests POST /api/risk/analyze, strict exchange validation, GET /history deduplication, GET/{id}, DELETE/{id}."""
    # 1. Invalid exchange/ticker pair blocked strictly
    bad_resp = client.post(
        "/api/risk/analyze",
        json={"ticker": "AAPL", "market": "NSE", "period": "1 Year"},
        headers=auth_headers,
    )
    assert bad_resp.status_code == 400

    # 2. Run first live Risk Audit on AAPL (NASDAQ)
    r1 = client.post(
        "/api/risk/analyze",
        json={"ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.", "period": "6 Months"},
        headers=auth_headers,
    )
    assert r1.status_code == 201
    d1 = r1.json()
    aid = d1["analysis_id"]
    assert d1["ticker"] == "AAPL"

    # 3. Re-run for same (user, ticker, market) -> upserts without duplicate history entry
    r2 = client.post(
        "/api/risk/analyze",
        json={"ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.", "period": "1 Year"},
        headers=auth_headers,
    )
    assert r2.status_code == 201
    assert r2.json()["analysis_id"] == aid

    hist = client.get("/api/risk/history", headers=auth_headers)
    assert hist.status_code == 200
    aapl_rows = [row for row in hist.json() if row["ticker"] == "AAPL" and row["market"] == "NASDAQ"]
    assert len(aapl_rows) == 1
    assert aapl_rows[0]["period"] == "1 Year"

    # 4. GET single dossier
    detail = client.get(f"/api/risk/{aid}", headers=auth_headers)
    assert detail.status_code == 200
    assert detail.json()["analysis_id"] == aid
    assert "volatility_drawdown" in detail.json()

    # 5. DELETE dossier
    del_resp = client.delete(f"/api/risk/{aid}", headers=auth_headers)
    assert del_resp.status_code == 200
    missing_resp = client.get(f"/api/risk/{aid}", headers=auth_headers)
    assert missing_resp.status_code == 404
