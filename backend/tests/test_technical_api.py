"""
test_technical_api.py
=====================
Dedicated FastAPI endpoint tests for POST /api/technical/analyze.
100% mocked dependencies (no network calls, no database connection required).
"""

import asyncio
import json
import os
import unittest
from unittest.mock import MagicMock, patch
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.main import app
from app.core.security import get_current_user
from app.models.user import User


async def call_asgi(app_instance, method: str, path: str, headers: dict = None, json_data: dict = None):
    body = json.dumps(json_data).encode("utf-8") if json_data is not None else b""
    h = [(b"host", b"testserver")]
    if headers:
        for k, v in headers.items():
            h.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    if json_data is not None:
        h.append((b"content-type", b"application/json"))
        h.append((b"content-length", str(len(body)).encode("latin-1")))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": b"",
        "headers": h,
    }

    response_messages = []
    body_sent = False

    async def receive():
        nonlocal body_sent
        if not body_sent:
            body_sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        response_messages.append(message)

    await app_instance(scope, receive, send)

    status_code = None
    response_headers = {}
    response_body = bytearray()
    for msg in response_messages:
        if msg["type"] == "http.response.start":
            status_code = msg["status"]
            response_headers = {k.decode("latin-1"): v.decode("latin-1") for k, v in msg.get("headers", [])}
        elif msg["type"] == "http.response.body":
            response_body.extend(msg.get("body", b""))

    try:
        data = json.loads(response_body.decode("utf-8")) if response_body else None
    except json.JSONDecodeError:
        data = response_body.decode("utf-8")

    return status_code, response_headers, data


class TestTechnicalAPI(unittest.TestCase):

    def setUp(self):
        self.mock_user = MagicMock(spec=User)
        self.mock_user.user_id = uuid.uuid4()
        self.mock_user.email = "analyst@stockly.local"

        self.mock_success = {
            "success": True,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": "Descriptive historical indicator measurements only (non-ML).",
            "metadata": {
                "symbol": "RELIANCE.NS",
                "company_name": "Reliance Industries Limited",
                "market": "NSE",
                "data_source": "Yahoo Finance (via yfinance)",
                "analysis_timestamp": "2026-12-01T07:00:00+00:00",
                "latest_data_timestamp": "2026-12-01T07:00:00+00:00",
                "latest_bar_date": "2026-11-30",
                "freshness_status": "fresh",
                "historical_date_range": {"start_date": "2024-12-02", "end_date": "2026-11-30"},
                "observation_count": 495,
                "data_quality_status": "valid",
                "validation_warnings": [],
            },
            "latest_market_values": {
                "date": "2026-11-30",
                "open": 1290.0,
                "high": 1305.0,
                "low": 1285.0,
                "close": 1300.0,
                "volume": 6500000,
            },
            "indicators": {
                "sma_20": 1280.5, "sma_50": 1270.0, "sma_200": 1250.2,
                "ema_12": 1292.1, "ema_26": 1282.4, "ema_50": 1274.8,
                "rsi_14": 58.3, "macd": 9.7, "macd_signal": 7.1, "macd_histogram": 2.6,
                "bollinger_middle": 1280.5, "bollinger_upper": 1310.5, "bollinger_lower": 1250.5,
                "atr_14": 21.4, "volatility_20": 0.0132,
                "daily_return": 0.0077, "return_5d": 0.0156, "return_20d": 0.0241,
            },
            "indicator_availability": {
                "sma_200": {"available": True, "required_bars": 200, "observed_bars": 495, "reason": None},
            },
            "error_code": None,
            "error": None,
        }

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_unauthenticated_and_invalid_token_rejected_401(self):
        status_no_auth, _, _ = asyncio.run(
            call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"})
        )
        self.assertEqual(status_no_auth, 401)

        status_bad_auth, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/analyze",
                headers={"Authorization": "Bearer invalid.jwt.token"},
                json_data={"symbol": "RELIANCE.NS"},
            )
        )
        self.assertEqual(status_bad_auth, 401)

    @patch("app.routers.technical.analyze_stock_technicals")
    def test_successful_analysis_returns_200_and_strict_json(self, mock_svc):
        app.dependency_overrides[get_current_user] = lambda: self.mock_user
        mock_svc.return_value = self.mock_success

        status_code, _, data = asyncio.run(
            call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"})
        )
        self.assertEqual(status_code, 200)
        self.assertTrue(data["success"])
        self.assertEqual(data["agent_name"], "Technical Agent")
        self.assertEqual(data["analysis_mode"], "deterministic_measurement_non_ml")
        self.assertEqual(data["metadata"]["symbol"], "RELIANCE.NS")
        self.assertIn("sma_200", data["indicators"])
        self.assertNotIn("chart_series", data)
        json.dumps(data, allow_nan=False)

    @patch("app.routers.technical.analyze_stock_technicals")
    def test_phase_a_schema_validation_on_enriched_response(self, mock_svc):
        from app.schemas.technical import TechnicalAnalysisResponse

        app.dependency_overrides[get_current_user] = lambda: self.mock_user
        enriched = json.loads(json.dumps(self.mock_success))
        enriched["indicators"].update({
            "atr_pct_14": 0.01646,
            "volatility_20_annualized": 0.20954,
            "volatility_60": 0.0145,
            "volatility_60_annualized": 0.23018,
        })
        enriched["trend_analysis"] = {
            "classification": "UPWARD",
            "explanation": "Historical indicators show an UPWARD trend.",
            "contributing_indicators": ["sma_20", "sma_50", "sma_200", "rsi_14"],
            "supporting_signals": ["Close above SMAs"],
            "conflicting_signals": [],
            "unavailable_indicators": [],
            "rules_evaluated": {"price_vs_sma": "UPWARD"},
        }
        enriched["volatility_summary"] = {
            "return_definition": "daily_simple_return",
            "annualization_convention": "daily_volatility * sqrt(252)",
            "volatility_20": 0.0132,
            "volatility_20_annualized": 0.20954,
            "volatility_60": 0.0145,
            "volatility_60_annualized": 0.23018,
            "volatility_ratio_20_to_60": 0.9103,
            "atr_14": 21.4,
            "atr_pct_14": 0.01646,
            "volatility_regime": "NORMAL_VS_60D",
            "regime_rule": "Ratio thresholds >=1.35 / <=0.70.",
            "explanation": "20-session realized volatility is in line with 60-session baseline.",
            "unavailable_metrics": [],
        }
        enriched["technical_conditions"] = [
            {
                "condition_id": "RSI_MOMENTUM_ZONE",
                "condition_name": "RSI Overbought / Oversold / Neutral Zone",
                "detected": False,
                "state": "NEUTRAL",
                "relationship_type": "THRESHOLD_ZONE",
                "relevant_values": {"rsi_14": 58.3},
                "explanation": "RSI-14 is neutral.",
                "data_available": True,
                "required_bars": 15,
                "observed_bars": 495,
                "availability_reason": None,
            }
        ]
        mock_svc.return_value = enriched

        status_code, _, data = asyncio.run(
            call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"})
        )
        self.assertEqual(status_code, 200)
        parsed = TechnicalAnalysisResponse(**data)
        self.assertEqual(parsed.trend_analysis.classification, "UPWARD")
        self.assertEqual(parsed.volatility_summary.volatility_regime, "NORMAL_VS_60D")
        self.assertEqual(len(parsed.technical_conditions), 1)
        self.assertNotIn("chart_series", data)
        json.dumps(data, allow_nan=False)

    def test_invalid_payloads_rejected_422(self):
        app.dependency_overrides[get_current_user] = lambda: self.mock_user

        for payload in [
            {},
            {"symbol": "   "},
            {"symbol": "RELIANCE;DROP"},
            {"symbol": "RELIANCE.NS", "market": "LSE"},
            {"symbol": "RELIANCE.NS", "period": "1mo"},
            {"symbol": "RELIANCE.NS", "series_limit": 0},
            {"symbol": "RELIANCE.NS", "series_limit": 5000},
        ]:
            status_code, _, _ = asyncio.run(
                call_asgi(app, "POST", "/api/technical/analyze", json_data=payload)
            )
            self.assertEqual(status_code, 422, f"Expected 422 for payload {payload}")

    @patch("app.routers.technical.analyze_stock_technicals")
    def test_include_series_true_and_explicit_false_endpoint_contracts(self, mock_svc):
        from app.schemas.technical import TechnicalAnalysisResponse

        app.dependency_overrides[get_current_user] = lambda: self.mock_user

        # 1. Explicit include_series=False
        mock_svc.return_value = json.loads(json.dumps(self.mock_success))
        st_false, _, body_false = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/analyze",
                json_data={"symbol": "RELIANCE.NS", "include_series": False},
            )
        )
        self.assertEqual(st_false, 200)
        self.assertNotIn("chart_series", body_false)
        mock_svc.assert_called_with(
            symbol="RELIANCE.NS",
            market=None,
            period="2y",
            include_series=False,
            series_limit=None,
        )

        # 2. Explicit include_series=True with series_limit=2
        with_series = json.loads(json.dumps(self.mock_success))
        with_series["indicators"].update({
            "atr_pct_14": 21.4 / 1300.0,
            "volatility_20_annualized": 0.0132 * (252 ** 0.5),
            "volatility_60": 0.014,
            "volatility_60_annualized": 0.014 * (252 ** 0.5),
        })
        with_series["chart_series"] = [
            {
                "date": "2026-11-27", "open": 1280.0, "high": 1295.0, "low": 1275.0, "close": 1290.0, "volume": 5400000,
                "sma_20": 1278.0, "sma_50": 1268.0, "sma_200": 1249.0,
                "ema_12": 1289.0, "ema_26": 1280.0, "ema_50": 1272.0,
                "rsi_14": 56.1, "macd": 9.0, "macd_signal": 6.8, "macd_histogram": 2.2,
                "bollinger_upper": 1308.0, "bollinger_middle": 1278.0, "bollinger_lower": 1248.0,
                "atr_14": 21.0, "volatility_20": 0.0130, "volatility_20_annualized": 0.0130 * (252 ** 0.5),
                "volatility_60": 0.0139, "volatility_60_annualized": 0.0139 * (252 ** 0.5),
                "daily_return": 0.005, "return_5d": 0.012, "return_20d": 0.020,
            },
            {
                "date": "2026-11-30", "open": 1290.0, "high": 1305.0, "low": 1285.0, "close": 1300.0, "volume": 6500000,
                "sma_20": 1280.5, "sma_50": 1270.0, "sma_200": 1250.2,
                "ema_12": 1292.1, "ema_26": 1282.4, "ema_50": 1274.8,
                "rsi_14": 58.3, "macd": 9.7, "macd_signal": 7.1, "macd_histogram": 2.6,
                "bollinger_upper": 1310.5, "bollinger_middle": 1280.5, "bollinger_lower": 1250.5,
                "atr_14": 21.4, "volatility_20": 0.0132, "volatility_20_annualized": 0.0132 * (252 ** 0.5),
                "volatility_60": 0.014, "volatility_60_annualized": 0.014 * (252 ** 0.5),
                "daily_return": 0.0077, "return_5d": 0.0156, "return_20d": 0.0241,
            },
        ]
        with_series["chart_series_metadata"] = {
            "returned_points": 2,
            "total_computed_points": 495,
            "truncated_to_limit": True,
            "date_format": "YYYY-MM-DD",
            "ordering": "chronological_ascending",
            "units": {"rsi_14": "0_to_100_index"},
        }
        mock_svc.return_value = with_series
        st_true, _, body_true = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/analyze",
                json_data={"symbol": "RELIANCE.NS", "include_series": True, "series_limit": 2},
            )
        )
        self.assertEqual(st_true, 200)
        parsed = TechnicalAnalysisResponse(**body_true)
        self.assertEqual(len(parsed.chart_series), 2)
        self.assertEqual(parsed.chart_series[-1].close, parsed.latest_market_values.close)
        self.assertTrue(parsed.chart_series_metadata.truncated_to_limit)
        mock_svc.assert_called_with(
            symbol="RELIANCE.NS",
            market=None,
            period="2y",
            include_series=True,
            series_limit=2,
        )
        json.dumps(body_true, allow_nan=False)

    @patch("app.routers.technical.analyze_stock_technicals")
    def test_error_status_mappings(self, mock_svc):
        app.dependency_overrides[get_current_user] = lambda: self.mock_user

        # 404 NOT_FOUND
        mock_svc.return_value = {"success": False, "error_code": "NOT_FOUND", "error": "Ticker not found", "disclaimer": "x"}
        st_404, _, _ = asyncio.run(call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "BADTICKER.NS"}))
        self.assertEqual(st_404, 404)

        # 502 PROVIDER_ERROR / TIMEOUT
        mock_svc.return_value = {"success": False, "error_code": "TIMEOUT", "error": "Timeout", "disclaimer": "x"}
        st_502, _, _ = asyncio.run(call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_502, 502)

        # 400 Data validation / insufficient data / stale data
        for code in ["INSUFFICIENT_HISTORY", "INVALID_OHLC_ENVELOPE", "STALE_DATA"]:
            mock_svc.return_value = {"success": False, "error_code": code, "error": "Invalid data", "disclaimer": "x"}
            st_400, _, _ = asyncio.run(call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"}))
            self.assertEqual(st_400, 400)

        # 500 Unexpected exception without leaking internals
        mock_svc.side_effect = RuntimeError("internal crash trace")
        st_500, _, body_500 = asyncio.run(call_asgi(app, "POST", "/api/technical/analyze", json_data={"symbol": "RELIANCE.NS"}))
        self.assertEqual(st_500, 500)
        self.assertNotIn("internal crash trace", body_500["error"])


if __name__ == "__main__":
    unittest.main()
