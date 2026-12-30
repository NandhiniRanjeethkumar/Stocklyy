"""
Test Suite for Module 8: AI-Powered Unified Research Report Generation
Validates:
1. Combination of all agent findings into all required structured sections
2. Explicit three-tier distinction: Factual Data vs Calculated Metrics vs AI Interpretations
3. Supporting source links, timestamps, conflicting findings, and unavailable disclosures
4. Downloadable Markdown (.md) and valid ReportLab PDF (.pdf) generation (including special chars like M&A)
5. Live end-to-end /api/reports API CRUD, exchange validation, supervisor_run_id reuse, and upsert deduplication
"""

import pytest

from app.services.report_generator import (
    generate_report_pdf_bytes,
    generate_unified_research_report,
)


@pytest.fixture
def auth_headers(client):
    """Registers and logs in a test user to obtain JWT authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Unified Report Analyst",
            "email": "unified.report@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={
            "email": "unified.report@example.com",
            "password": "Password123!",
        },
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_unified_report_sections_evidence_tiers_and_pdf_rendering():
    """Verifies all required report sections, 3-tier provenance, citations, unavailable handling, Markdown & PDF."""
    mock_orch = {
        "run_id": "sup-test-123",
        "ticker": "TCS",
        "company_name": "Tata Consultancy Services Ltd",
        "market": "NSE",
        "period": "1 Year",
        "status": "Partial (Degraded)",
        "retrieved_at_utc": "2026-12-24T04:00:00+00:00",
        "step_statuses": {
            "market_data": "Completed",
            "fundamental": "Completed",
            "technical": "Completed",
            "news_sentiment": "Unavailable",
            "risk_reliability": "Completed",
        },
        "validation_report": {
            "market_data": {"attempts": 1, "notes": "Verified 252 sessions"},
            "fundamental": {"attempts": 1, "notes": "Validated"},
            "technical": {"attempts": 1, "notes": "Validated"},
            "news_sentiment": {"attempts": 3, "notes": "Marked Unavailable without inventing news."},
            "risk_reliability": {"attempts": 1, "notes": "Validated"},
        },
        "unavailable_agents": {
            "news_sentiment": "News Agent failed after 2 retries; marked Unavailable without fabricating news."
        },
        "conflicting_findings": {
            "alignment_status": "Material Cross-Agent Conflict",
            "conflict_count": 1,
            "conflicts": [
                {
                    "pair": "Technical vs. Fundamental",
                    "severity": "High",
                    "headline": "Upward Chart Trend vs Declining Quarterly Earnings & M&A Integration Cost",
                    "explanation": "Technical indicators score 74/100 while Net Income declined -8.5% YoY.",
                }
            ],
        },
        "agent_outputs": {
            "market_data": {"total_trading_days": 252, "latest_close": 4120.5, "start_date": "2025-12-24", "end_date": "2026-12-24", "period_return_pct": 12.4, "market_cap": 15000000000000},
            "fundamental": {
                "currency": "INR",
                "sector": "Technology",
                "industry": "IT Services & Consulting",
                "reporting_period": "FY 2026",
                "data_source": "Yahoo Finance (yfinance API)",
                "retrieved_at_utc": "2026-12-24T04:00:01+00:00",
                "health_score": {"score": 68.0, "grade": "B", "verdict": "Balanced Fundamentals"},
                "revenue_earnings_analysis": {"revenue_growth_yoy": 6.4, "earnings_growth_yoy": -8.5},
                "profitability_analysis": {"gross_margin_pct": 40.2, "operating_margin_pct": 24.1, "net_margin_pct": 19.3, "roe_pct": 44.5, "roa_pct": 21.0},
                "debt_stability_analysis": {"debt_to_equity": 0.08, "current_ratio": 2.45},
                "valuation_analysis": {"pe_ratio": 29.4, "pb_ratio": 14.2},
                "historical_trends": [{"year": "2026", "revenue": 2500000000000, "net_income": 480000000000}],
                "missing_data_audit": {"missing_items": [{"metric": "Free Cash Flow", "reason": "Not explicitly disclosed"}]},
            },
            "technical": {
                "currency": "INR",
                "overall_signal": "Upward Trend",
                "technical_score": 74.0,
                "rsi_zone": "Bullish Momentum (55-70)",
                "data_source": "Yahoo Finance (yfinance API)",
                "retrieved_at_utc": "2026-12-24T04:00:02+00:00",
                "trend_summary": {"start_date": "2025-12-24", "end_date": "2026-12-24", "trading_sessions": 252, "latest_close": 4120.5, "period_return_pct": 12.4, "trend_regime": "Uptrend"},
                "indicators_snapshot": {"sma_20": 4050.0, "sma_50": 3980.0, "sma_200": 3890.0, "ema_12": 4080.0, "ema_26": 4010.0, "rsi_14": 61.2, "macd": 18.4, "macd_signal": 14.1},
                "volatility_metrics": {"annualized_volatility_20d_pct": 19.8, "max_drawdown_pct": -14.6},
                "forecast": {"available": True, "validation_accuracy_pct": 81.5, "projections": [{"predicted_close": 4185.0}]},
            },
            "risk_reliability": {
                "overall_risk_level": "Moderate",
                "risk_score": 46.5,
                "reliability_score": 76.0,
                "reliability_grade": "B",
                "retrieved_at_utc": "2026-12-24T04:00:03+00:00",
                "financial_sector_risks": {"sector": "Technology", "financial_risks": [], "sector_risks": []},
                "volatility_drawdown": {
                    "peak_date": "2026-03-10",
                    "peak_price": 4300.0,
                    "trough_date": "2026-06-15",
                    "trough_price": 3672.2,
                    "sessions_analyzed": 252,
                    "annualized_volatility_20d_pct": 19.8,
                    "downside_deviation_ann_pct": 14.2,
                    "var_95_daily_pct": -2.1,
                    "max_drawdown_pct": -14.6,
                    "recovery_needed_pct": 17.1,
                    "max_loss_explanation": "Max peak-to-trough drop was -14.60%.",
                },
                "alternative_scenarios": [
                    {
                        "scenario": "Bear Case (Alternate Negative Reversal Scenario)",
                        "scenario_role": "Counter-Trend Alternate (Negative)",
                        "is_counter_trend_alternate": True,
                        "estimated_return_range": "-11.0% to -5.5%",
                        "implied_price_range": "INR 3,667 - INR 3,893",
                        "situation_limitations": ["Lagging SMA reversal confirmation."],
                    }
                ],
                "uncertainty_limitations": [{"area": "M&A & Currency Sensitivity", "detail": "INR/USD shifts impact IT margins."}],
            },
        },
    }

    report = generate_unified_research_report(
        ticker="TCS",
        market="NSE",
        period="1 Year",
        precomputed_orchestration=mock_orch,
    )

    assert report["ticker"] == "TCS"
    assert report["company_overview"]["factual_data"]["exchange"] == "NSE"
    assert report["fundamental_section"]["available"] is True
    assert report["technical_section"]["available"] is True
    assert report["news_sentiment_section"]["available"] is False
    assert "Unavailable" in report["news_sentiment_section"]["unavailable_reason"]
    assert report["risk_assessment_section"]["calculated_metrics"]["max_drawdown_pct"] == -14.6
    assert report["conflicting_findings"]["conflict_count"] == 1
    assert len(report["sources_and_timestamps"]["agent_timestamps"]) == 5
    assert len(report["limitations_uncertainty"]["unavailable_agents"]) == 1

    ev = report["evidence_classification"]
    assert len(ev["factual_data"]) >= 4
    assert len(ev["calculated_metrics"]) >= 4
    assert len(ev["ai_interpretations"]) >= 5

    md = report["markdown_content"]
    assert "[Factual Data]" in md
    assert "[Calculated Metric]" in md
    assert "[AI Interpretation]" in md
    assert "not guaranteed data" in md.lower()
    assert "ai-generated" in md.lower()
    assert "## 6. Conflicting Findings" in md
    assert "## 7. Supporting Source Links & Timestamps" in md
    assert "## 8. Data Limitations & Uncertainty" in md

    pdf_bytes = generate_report_pdf_bytes(report)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2500


def test_unified_report_api_live_aapl_downloads_and_upsert(client, auth_headers):
    """Tests POST /api/reports/generate, exchange validation, .md & .pdf downloads, /history upsert, and DELETE."""
    bad = client.post(
        "/api/reports/generate",
        json={"ticker": "AAPL", "market": "NSE", "period": "1 Year"},
        headers=auth_headers,
    )
    assert bad.status_code == 400

    # Generate live report for AAPL (NASDAQ)
    r1 = client.post(
        "/api/reports/generate",
        json={"ticker": "AAPL", "market": "NASDAQ", "period": "6 Months", "max_retries": 1},
        headers=auth_headers,
    )
    assert r1.status_code == 201
    d1 = r1.json()
    rid = d1["report_id"]
    assert d1["ticker"] == "AAPL"
    assert d1["sources_and_timestamps"]["citation_count"] >= 1

    # Re-generate for same (user, ticker, market) reusing supervisor_run_id or fresh -> upserts cleanly
    r2 = client.post(
        "/api/reports/generate",
        json={"ticker": "AAPL", "market": "NASDAQ", "period": "1 Year", "max_retries": 1},
        headers=auth_headers,
    )
    assert r2.status_code == 201
    assert r2.json()["report_id"] == rid

    hist = client.get("/api/reports/history", headers=auth_headers)
    assert hist.status_code == 200
    aapl_rows = [row for row in hist.json() if row["ticker"] == "AAPL" and row["market"] == "NASDAQ"]
    assert len(aapl_rows) == 1
    assert aapl_rows[0]["period"] == "1 Year"

    # Download Markdown (.md)
    md_resp = client.get(f"/api/reports/{rid}/download/markdown", headers=auth_headers)
    assert md_resp.status_code == 200
    assert "text/markdown" in md_resp.headers["content-type"]
    assert "attachment;" in md_resp.headers["content-disposition"]
    assert "# Equity Research Report: Apple Inc." in md_resp.text

    # Download PDF (.pdf)
    pdf_resp = client.get(f"/api/reports/{rid}/download/pdf", headers=auth_headers)
    assert pdf_resp.status_code == 200
    assert pdf_resp.headers["content-type"] == "application/pdf"
    assert "attachment;" in pdf_resp.headers["content-disposition"]
    assert pdf_resp.content.startswith(b"%PDF-")

    # Cleanup / Delete
    del_resp = client.delete(f"/api/reports/{rid}", headers=auth_headers)
    assert del_resp.status_code == 200
    assert client.get(f"/api/reports/{rid}", headers=auth_headers).status_code == 404
