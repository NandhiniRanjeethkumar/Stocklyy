"""
Test Suite for Agent 4: Technical Analysis Agent
Validates:
1. Technical indicators math (SMA 20/50/200, EMA 12/26/50, RSI 14, MACD, Volatility)
2. Predefined technical condition detection (Upward / Downward / Mixed signals)
3. Trained ML pipeline & artifacts (bestmodel.keras, scaler.joblib, model_comparison.json > 80% accuracy)
4. Live Technical Agent analysis service
5. End-to-end API endpoints: /model-info, /analyze, strict exchange validation, /history, /{id}, DELETE /{id}
"""

from pathlib import Path
import json
import numpy as np
import pandas as pd
import pytest

from ml.features import compute_technical_indicators, FEATURE_COLUMNS
from app.services.technical_agent import (
    _evaluate_predefined_conditions,
    run_technical_agent_analysis,
    BEST_KERAS_PATH,
    SCALER_PATH,
    COMPARISON_PATH,
)


@pytest.fixture
def auth_headers(client):
    """Registers and logs in a test user to obtain JWT authorization headers."""
    client.post(
        "/api/auth/register",
        json={
            "full_name": "Technical Analyst User",
            "email": "technical.analyst@example.com",
            "password": "Password123!",
            "confirm_password": "Password123!",
        },
    )
    login_resp = client.post(
        "/api/auth/login",
        json={
            "email": "technical.analyst@example.com",
            "password": "Password123!",
        },
    )
    token = login_resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_synthetic_ohlcv(n_days: int = 260, drift: float = 0.0015, wave_amp: float = 0.004) -> pd.DataFrame:
    dates = pd.bdate_range("2025-01-01", periods=n_days).strftime("%Y-%m-%d")
    prices = [100.0]
    for i in range(1, n_days):
        wave = wave_amp * np.sin(i / 6.0)
        prices.append(prices[-1] * (1.0 + drift + wave))
    arr = np.asarray(prices)
    return pd.DataFrame(
        {
            "Date": dates,
            "Open": arr * 0.995,
            "High": arr * 1.01,
            "Low": arr * 0.99,
            "Close": arr,
            "Volume": np.full(n_days, 1_500_000.0),
        }
    )


def test_technical_indicators_math_and_bounds():
    """Verifies SMA, EMA, RSI (0..100), MACD, Volatility, and ML feature columns."""
    df = _make_synthetic_ohlcv(260, drift=0.001)
    ind = compute_technical_indicators(df)

    assert len(ind) == 260
    assert pd.isna(ind.iloc[10]["SMA_20"])
    assert pd.notna(ind.iloc[19]["SMA_20"])
    assert pd.notna(ind.iloc[-1]["SMA_200"])
    assert pd.notna(ind.iloc[-1]["EMA_12"])
    assert pd.notna(ind.iloc[-1]["EMA_26"])
    assert pd.notna(ind.iloc[-1]["MACD"])
    assert pd.notna(ind.iloc[-1]["MACD_Signal"])
    assert pd.notna(ind.iloc[-1]["Annualized_Volatility_20d"])

    rsi_valid = ind["RSI_14"].dropna()
    assert (rsi_valid >= 0.0).all() and (rsi_valid <= 100.0).all()

    for col in FEATURE_COLUMNS:
        assert col in ind.columns
        assert pd.notna(ind.iloc[-1][col])


def test_predefined_conditions_uptrend_and_downtrend():
    """Verifies deterministic condition detection differentiates upward, downward, and mixed markets."""
    up_df = compute_technical_indicators(_make_synthetic_ohlcv(260, drift=0.003, wave_amp=0.0005))
    up_eval = _evaluate_predefined_conditions(up_df)
    assert up_eval["overall_signal"] == "Upward Trend"
    assert up_eval["technical_score"] >= 60
    assert len(up_eval["conditions"]) >= 4

    down_df = compute_technical_indicators(_make_synthetic_ohlcv(260, drift=-0.003, wave_amp=0.0005))
    down_eval = _evaluate_predefined_conditions(down_df)
    assert down_eval["overall_signal"] == "Downward Trend"
    assert down_eval["technical_score"] <= 40

    mixed_df = compute_technical_indicators(_make_synthetic_ohlcv(260, drift=0.0002, wave_amp=0.008))
    mixed_eval = _evaluate_predefined_conditions(mixed_df)
    assert mixed_eval["overall_signal"] in ["Mixed Signals", "Upward Trend", "Downward Trend"]


def test_trained_model_artifacts_and_accuracy_threshold():
    """Verifies bestmodel.keras, scaler.joblib, and >80% accuracy benchmark exist."""
    assert BEST_KERAS_PATH.exists(), "bestmodel.keras artifact missing"
    assert SCALER_PATH.exists(), "scaler.joblib artifact missing"
    assert COMPARISON_PATH.exists(), "model_comparison.json missing"

    with open(COMPARISON_PATH, "r", encoding="utf-8") as f:
        comp = json.load(f)

    assert len(comp["models_compared"]) >= 4
    assert comp["selected_keras_model"]["price_accuracy_pct"] >= 80.0
    assert comp["overall_best_model"]["price_accuracy_pct"] >= 80.0


def test_technical_agent_service_live():
    """Runs live Technical Analysis Agent service on AAPL (NASDAQ)."""
    res = run_technical_agent_analysis(
        ticker="AAPL",
        market="NASDAQ",
        company_name="Apple Inc.",
        period="1 Year",
        forecast_days=14,
    )
    assert res["ticker"] == "AAPL"
    assert res["market"] == "NASDAQ"
    assert res["overall_signal"] in ["Upward Trend", "Downward Trend", "Mixed Signals"]
    assert 0 <= res["technical_score"] <= 100
    assert len(res["chart_series"]) > 50
    assert res["forecast"]["available"] is True
    assert len(res["forecast"]["projections"]) == 14
    assert "future prediction is not guaranteed" in res["disclaimer"].lower()


def test_technical_agent_optional_forecast_and_tagged_series(client, auth_headers):
    """Verifies optional forecast disabling and multi-company /tag-series endpoint."""
    no_fc = run_technical_agent_analysis(
        ticker="AAPL",
        market="NASDAQ",
        period="3 Months",
        include_forecast=False,
        forecast_days=0,
    )
    assert no_fc["forecast"]["available"] is False
    assert no_fc["forecast"]["projections"] == []

    # Tag another company (INFY on NSE) with 30-day forecast enabled
    tag_resp = client.post(
        "/api/technical/tag-series",
        headers=auth_headers,
        json={
            "ticker": "INFY",
            "market": "NSE",
            "period": "6 Months",
            "include_forecast": True,
            "forecast_days": 30,
        },
    )
    assert tag_resp.status_code == 200
    tag_data = tag_resp.json()
    assert tag_data["ticker"] == "INFY"
    assert tag_data["market"] == "NSE"
    assert len(tag_data["chart_series"]) > 50
    assert tag_data["forecast"]["available"] is True
    assert len(tag_data["forecast"]["projections"]) == 30

    # Strict exchange validation on /tag-series
    bad_tag = client.post(
        "/api/technical/tag-series",
        headers=auth_headers,
        json={"ticker": "AAPL", "market": "NSE", "period": "1 Year"},
    )
    assert bad_tag.status_code == 400


def test_technical_analysis_api_crud_and_exchange_validation(client, auth_headers):
    """End-to-end API tests: model-info, strict exchange validation, analyze, history, detail, delete."""
    # 1. Model benchmark endpoint
    m_resp = client.get("/api/technical/model-info")
    assert m_resp.status_code == 200
    assert len(m_resp.json().get("models_compared", [])) >= 4

    # 2. Reject invalid exchange-company pair (AAPL is NASDAQ, not NSE)
    bad_resp = client.post(
        "/api/technical/analyze",
        headers=auth_headers,
        json={"ticker": "AAPL", "market": "NSE", "period": "1 Year", "forecast_days": 14},
    )
    assert bad_resp.status_code == 400
    assert "not listed on the NSE exchange" in bad_resp.json()["detail"]

    # 3. Valid run on TCS (NSE)
    ok_resp = client.post(
        "/api/technical/analyze",
        headers=auth_headers,
        json={
            "ticker": "TCS",
            "market": "NSE",
            "company_name": "Tata Consultancy Services Ltd",
            "period": "6 Months",
            "forecast_days": 7,
        },
    )
    assert ok_resp.status_code == 201
    body = ok_resp.json()
    analysis_id = body["analysis_id"]
    assert body["ticker"] == "TCS"
    assert body["market"] == "NSE"
    assert body["currency"] == "INR"
    assert len(body["forecast"]["projections"]) == 7

    # 4. Re-running same company (TCS on NSE) updates instead of creating duplicates
    rerun_resp = client.post(
        "/api/technical/analyze",
        headers=auth_headers,
        json={
            "ticker": "TCS",
            "market": "NSE",
            "company_name": "Tata Consultancy Services Ltd",
            "period": "1 Year",
            "forecast_days": 14,
        },
    )
    assert rerun_resp.status_code == 201
    assert rerun_resp.json()["analysis_id"] == analysis_id

    # 5. History list contains only 1 entry for TCS (NSE)
    hist_resp = client.get("/api/technical/history", headers=auth_headers)
    assert hist_resp.status_code == 200
    tcs_items = [item for item in hist_resp.json() if item["ticker"] == "TCS" and item["market"] == "NSE"]
    assert len(tcs_items) == 1
    assert tcs_items[0]["analysis_id"] == analysis_id

    # 6. Detail fetch
    det_resp = client.get(f"/api/technical/{analysis_id}", headers=auth_headers)
    assert det_resp.status_code == 200
    assert det_resp.json()["ticker"] == "TCS"
    assert det_resp.json()["period"] == "1 Year"

    # 7. Delete report
    del_resp = client.delete(f"/api/technical/{analysis_id}", headers=auth_headers)
    assert del_resp.status_code == 204
