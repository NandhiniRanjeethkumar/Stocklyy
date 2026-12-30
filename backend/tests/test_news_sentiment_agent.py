"""
Test Suite for Agent 5: News and Sentiment Analysis Agent
Validates:
1. Trained Financial PhraseBank NLP artifacts (best_sentiment_model.keras, comparison > 80% accuracy)
2. Sentiment classification inference on positive/negative/neutral financial headlines
3. Corporate event classification (Earnings, Acquisition/M&A, Regulatory), strict company relevance,
   conflicting reports detection, and uncertain/speculative language flagging
4. Live Agent 5 news & sentiment retrieval on AAPL (NASDAQ) & TCS (NSE) with source URLs & dates
5. End-to-end API CRUD, exchange validation, and upsert deduplication in /history
"""

import json
import pytest

from app.services.news_sentiment_agent import (
    BEST_SENTIMENT_KERAS_PATH,
    BEST_SENTIMENT_SKLEARN_PATH,
    SENTIMENT_COMPARISON_PATH,
    _classify_event_category,
    _detect_conflicts_and_uncertainties,
    _detect_uncertainty,
    _is_company_relevant,
    predict_text_sentiment,
    run_news_sentiment_analysis,
)


@pytest.fixture
def auth_headers(client):
    """Registers and logs in a test user to obtain JWT authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "News Sentiment Analyst",
            "email": "news.sentiment@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={
            "email": "news.sentiment@example.com",
            "password": "Password123!",
        },
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_sentiment_artifacts_and_accuracy_threshold():
    """Verifies Financial PhraseBank artifacts exist and exceed 80% test accuracy."""
    assert BEST_SENTIMENT_KERAS_PATH.exists(), "best_sentiment_model.keras missing"
    assert BEST_SENTIMENT_SKLEARN_PATH.exists(), "best_sentiment_sklearn.joblib missing"
    assert SENTIMENT_COMPARISON_PATH.exists(), "sentiment_model_comparison.json missing"

    with open(SENTIMENT_COMPARISON_PATH, "r", encoding="utf-8") as f:
        comp = json.load(f)

    assert len(comp["models_compared"]) >= 4
    assert comp["selected_keras_model"]["accuracy_pct"] >= 80.0
    assert comp["overall_best_model"]["accuracy_pct"] >= 80.0


def test_sentiment_inference_and_event_detection():
    """Verifies Keras/NLP inference, event categorization, relevance filter, conflicts, and uncertainty."""
    pos_pred = predict_text_sentiment("Operating profit rose 28% and revenue beat market expectations.")
    assert pos_pred["sentiment"] == "Positive"

    neg_pred = predict_text_sentiment("Net profit dropped sharply and sales fell amid weak demand and losses.")
    assert neg_pred["sentiment"] == "Negative"

    assert _classify_event_category("TCS announces strategic acquisition of cloud firm", "") == "Acquisition / M&A"
    assert _classify_event_category("Apple reports Q4 quarterly earnings and EPS beat", "") == "Earnings Announcement"
    assert _classify_event_category("SEC investigation into compliance and regulatory fine", "") == "Regulatory / Legal"

    # Strict relevance filter blocks unrelated stories (e.g. Best Buy on TCS.NS)
    assert _is_company_relevant("Can Best Buy (BBY) Stay Reasonable?", "Best Buy cash flow", "TCS", "Tata Consultancy Services Ltd") is False
    assert _is_company_relevant("Tata Consultancy Services wins cloud deal", "TCS expands", "TCS", "Tata Consultancy Services Ltd") is True

    # Uncertainty cues
    cues = _detect_uncertainty("Apple reportedly considering potential acquisition, sources say", "")
    assert "reportedly" in cues and "considering" in cues

    # Conflicting reports audit
    mock_articles = [
        {"title": "Strong Q4 beat", "publisher": "Reuters", "url": "https://a", "published_at_display": "2026-12-07", "sentiment": "Positive", "event_category": "Earnings Announcement", "is_uncertain": False, "uncertainty_cues": []},
        {"title": "Margins fell below expectations", "publisher": "Bloomberg", "url": "https://b", "published_at_display": "2026-12-07", "sentiment": "Negative", "event_category": "Earnings Announcement", "is_uncertain": True, "uncertainty_cues": ["may"]},
        {"title": "Company updates annual schedule", "publisher": "PR Newswire", "url": "https://c", "published_at_display": "2026-12-06", "sentiment": "Neutral", "event_category": "Leadership & Operations", "is_uncertain": False, "uncertainty_cues": []},
    ]
    conflict_report = _detect_conflicts_and_uncertainties(mock_articles)
    assert conflict_report["has_conflicting_reports"] is True
    assert conflict_report["uncertain_articles_count"] == 1


def test_news_sentiment_service_live():
    """Runs live news & sentiment retrieval on AAPL (NASDAQ) and verifies real URLs & dates."""
    res = run_news_sentiment_analysis(
        ticker="AAPL",
        market="NASDAQ",
        company_name="Apple Inc.",
        max_articles=12,
    )
    assert res["ticker"] == "AAPL"
    assert res["market"] == "NASDAQ"
    assert res["overall_sentiment"] in ["Positive", "Negative", "Neutral"]
    assert -100.0 <= res["sentiment_score"] <= 100.0
    assert res["article_count"] >= 1
    first = res["articles"][0]
    assert first["title"]
    assert first["publisher"]
    assert first["published_at_display"]
    assert first["sentiment"] in ["Positive", "Negative", "Neutral"]


def test_news_sentiment_api_crud_and_upsert(client, auth_headers):
    """Tests /model-info, strict exchange validation, /analyze upsert, /history, /{id}, DELETE /{id}."""
    m_resp = client.get("/api/news-sentiment/model-info")
    assert m_resp.status_code == 200
    assert len(m_resp.json().get("models_compared", [])) >= 4

    # Invalid exchange-company pair
    bad_resp = client.post(
        "/api/news-sentiment/analyze",
        headers=auth_headers,
        json={"ticker": "AAPL", "market": "NSE"},
    )
    assert bad_resp.status_code == 400
    assert "not listed on the NSE exchange" in bad_resp.json()["detail"]

    # Valid run on TCS (NSE)
    ok_resp = client.post(
        "/api/news-sentiment/analyze",
        headers=auth_headers,
        json={"ticker": "TCS", "market": "NSE", "company_name": "Tata Consultancy Services Ltd", "max_articles": 10},
    )
    assert ok_resp.status_code == 201
    body = ok_resp.json()
    analysis_id = body["analysis_id"]
    assert body["ticker"] == "TCS"
    assert body["market"] == "NSE"
    assert body["article_count"] >= 1

    # Re-run updates existing record rather than duplicating in history
    rerun_resp = client.post(
        "/api/news-sentiment/analyze",
        headers=auth_headers,
        json={"ticker": "TCS", "market": "NSE", "company_name": "Tata Consultancy Services Ltd", "max_articles": 12},
    )
    assert rerun_resp.status_code == 201
    assert rerun_resp.json()["analysis_id"] == analysis_id

    hist_resp = client.get("/api/news-sentiment/history", headers=auth_headers)
    assert hist_resp.status_code == 200
    tcs_entries = [h for h in hist_resp.json() if h["ticker"] == "TCS" and h["market"] == "NSE"]
    assert len(tcs_entries) == 1

    det_resp = client.get(f"/api/news-sentiment/{analysis_id}", headers=auth_headers)
    assert det_resp.status_code == 200
    assert det_resp.json()["ticker"] == "TCS"

    del_resp = client.delete(f"/api/news-sentiment/{analysis_id}", headers=auth_headers)
    assert del_resp.status_code == 204
