"""
Test Suite for Module 9: Consolidated Dashboard & Research History
Validates:
1. Authentication guard on /api/dashboard/summary and /api/dashboard/stock-hub
2. Aggregated counts, deduplicated archives across all agents, and latest_stock_snapshot
3. Consolidated stock-hub payload combining Fundamental, Technical chart_series,
   News articles/URLs, Risk/Drawdown, and Unified Report metadata
4. Exchange validation on /api/dashboard/stock-hub
"""

import json
import pytest
from tests.conftest import TestingSessionLocal

from app.models import (
    FundamentalAnalysis,
    NewsSentimentAnalysis,
    RiskAnalysis,
    SavedStock,
    TechnicalAnalysis,
    UnifiedResearchReport,
    User,
)


@pytest.fixture
def seeded_user_headers(client):
    """Registers a user, seeds multi-module PostgreSQL/SQLite test records, and returns JWT headers."""
    email = "dashboard.hub@example.com"
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Dashboard Hub Analyst",
            "email": email,
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={"email": email, "password": "Password123!"},
    )
    token = login_resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    db_session = TestingSessionLocal()
    try:
        user = db_session.query(User).filter(User.email == email).first()

        db_session.add(SavedStock(user_id=user.user_id, ticker="TCS", company_name="Tata Consultancy Services Ltd", market="NSE"))
        db_session.add(
            FundamentalAnalysis(
                user_id=user.user_id,
                ticker="TCS",
                company_name="Tata Consultancy Services Ltd",
                market="NSE",
                currency="INR",
                reporting_period="FY 2026",
                overall_score=78.5,
                overall_verdict="Sound Financial Health",
                metrics=json.dumps({"profitability": {"net_margin_pct": 19.2, "roe_pct": 42.1}, "revenue_earnings": {"revenue_growth_yoy": 7.4}, "valuation": {"pe_ratio": 28.5}}),
            )
        )
        db_session.add(
            TechnicalAnalysis(
                user_id=user.user_id,
                ticker="TCS",
                company_name="Tata Consultancy Services Ltd",
                market="NSE",
                currency="INR",
                period="1 Year",
                overall_signal="Upward Trend",
                technical_score=81.0,
                trend_summary=json.dumps({"period_return_pct": 14.2}),
                indicators_snapshot=json.dumps({"rsi_14": 62.5, "macd": 12.1}),
                chart_series=json.dumps([
                    {"date": "2026-12-01", "close": 4000.0, "sma_20": 3950.0},
                    {"date": "2026-12-02", "close": 4020.0, "sma_20": 3960.0},
                    {"date": "2026-12-03", "close": 4050.0, "sma_20": 3972.0},
                ]),
            )
        )
        db_session.add(
            NewsSentimentAnalysis(
                user_id=user.user_id,
                ticker="TCS",
                company_name="Tata Consultancy Services Ltd",
                market="NSE",
                overall_sentiment="Positive",
                sentiment_score=48.0,
                article_count=2,
                articles=json.dumps([
                    {"title": "TCS signs multi-year cloud contract", "publisher": "Reuters", "published_at_display": "2026-12-20", "url": "https://example.com/tcs-cloud", "sentiment": "Positive", "event_category": "Leadership & Operations"},
                ]),
            )
        )
        db_session.add(
            RiskAnalysis(
                user_id=user.user_id,
                ticker="TCS",
                company_name="Tata Consultancy Services Ltd",
                market="NSE",
                overall_risk_level="Moderate",
                risk_score=42.0,
                reliability_score=84.0,
                reliability_grade="A",
                volatility_drawdown=json.dumps({"max_drawdown_pct": -12.4}),
                cross_agent_conflicts=json.dumps({"conflict_count": 0}),
            )
        )
        db_session.add(
            UnifiedResearchReport(
                user_id=user.user_id,
                ticker="TCS",
                company_name="Tata Consultancy Services Ltd",
                market="NSE",
                period="1 Year",
                status="Completed",
                executive_takeaway="TCS shows balanced fundamentals and upward momentum.",
                markdown_content="# TCS Report",
            )
        )
        db_session.commit()
    finally:
        db_session.close()
    return headers


def test_dashboard_unauthorized_blocked(client):
    assert client.get("/api/dashboard/summary").status_code == 401
    assert client.get("/api/dashboard/stock-hub?ticker=TCS&market=NSE").status_code == 401


def test_dashboard_summary_and_stock_hub_consolidation(client, seeded_user_headers):
    summary_resp = client.get("/api/dashboard/summary", headers=seeded_user_headers)
    assert summary_resp.status_code == 200
    data = summary_resp.json()

    assert data["counts"]["watchlist"] == 1
    assert data["counts"]["fundamental"] == 1
    assert data["counts"]["technical"] == 1
    assert data["counts"]["news_sentiment"] == 1
    assert data["counts"]["risk_reliability"] == 1
    assert data["counts"]["unified_reports"] == 1

    assert len(data["unified_reports"]) == 1
    assert data["unified_reports"][0]["ticker"] == "TCS"

    snap = data["latest_stock_snapshot"]
    assert snap is not None
    assert snap["ticker"] == "TCS"
    assert snap["fundamental"]["available"] is True
    assert snap["technical"]["available"] is True
    assert len(snap["technical"]["chart_series"]) == 3
    assert snap["news_sentiment"]["available"] is True
    assert snap["news_sentiment"]["articles"][0]["url"] == "https://example.com/tcs-cloud"
    assert snap["risk_reliability"]["volatility_drawdown"]["max_drawdown_pct"] == -12.4
    assert snap["unified_report"]["available"] is True

    # Direct /stock-hub query and exchange validation
    hub_resp = client.get("/api/dashboard/stock-hub?ticker=TCS&market=NSE", headers=seeded_user_headers)
    assert hub_resp.status_code == 200
    assert hub_resp.json()["company_name"] == "Tata Consultancy Services Ltd"

    bad_resp = client.get("/api/dashboard/stock-hub?ticker=TCS&market=INVALID", headers=seeded_user_headers)
    assert bad_resp.status_code == 400
