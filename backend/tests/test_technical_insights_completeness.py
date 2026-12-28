"""
test_technical_insights_completeness.py
=======================================
Regression tests for Task 12.34 verifying historical warmup thresholds,
SMA200/MACD/volatility availability metadata, scalar vs chart_series parity,
and preservation of indicators when chart display series_limit is applied.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time as dt_time, timedelta, timezone
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid
from zoneinfo import ZoneInfo

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from app.services.technical_agent_service import analyze_stock_technicals
from tests.test_technical_api import call_asgi


def _latest_completed_nse_date():
    ist_now = datetime.now(timezone.utc).astimezone(ZoneInfo("Asia/Kolkata"))
    cur = ist_now.date()
    if ist_now.weekday() == 5:
        cur -= timedelta(days=1)
    elif ist_now.weekday() == 6:
        cur -= timedelta(days=2)
    elif ist_now.time() < dt_time(15, 30):
        cur -= timedelta(days=3 if ist_now.weekday() == 0 else 1)
    return cur


def _make_ohlcv(n_bars: int, flat: bool = False):
    cur = _latest_completed_nse_date()
    dates = []
    d = cur
    while len(dates) < n_bars:
        if d.weekday() < 5:
            dates.append(d)
        d -= timedelta(days=1)
    dates.reverse()

    rows = []
    px = 1200.0
    for idx, day in enumerate(dates):
        if not flat:
            px = max(50.0, px + (4.2 if idx % 3 != 0 else -2.1))
        o = px - (0.0 if flat else 1.5)
        h = px + (0.0 if flat else 6.0)
        l = px - (0.0 if flat else 5.0)
        rows.append({
            "date": day.isoformat(),
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(px, 2),
            "volume": 1000000 + idx * 500,
        })
    return rows


class TestTechnicalInsightsCompleteness(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_250_observations_produce_sma200_macd_volatility_and_series_parity(self, mock_fetch):
        rows = _make_ohlcv(250)
        mock_fetch.return_value = {
            "success": True,
            "ticker": "RELIANCE.NS",
            "company_name": "Reliance Industries",
            "period": "2y",
            "total_records": len(rows),
            "data": rows,
            "retrieved_at": datetime.now(timezone.utc).isoformat(),
            "data_source": "Yahoo mock",
        }

        res = analyze_stock_technicals(
            "RELIANCE.NS", market="NSE", period="2y", include_series=True
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["metadata"]["observation_count"], 250)
        self.assertEqual(len(res["chart_series"]), 250)

        avail = res["indicator_availability"]
        for key in (
            "sma_20", "sma_50", "sma_200",
            "ema_12", "ema_26", "ema_50",
            "rsi_14", "macd", "macd_signal", "macd_histogram",
            "volatility_20", "volatility_60",
        ):
            self.assertTrue(avail[key]["available"], f"{key} should be available for 250 bars")
            self.assertIsNotNone(res["indicators"][key])

        vol = res["volatility_summary"]
        self.assertIn(
            vol["volatility_regime"],
            {"LOW_VS_60D", "NORMAL_VS_60D", "ELEVATED_VS_60D", "FLAT_ZERO_VOLATILITY"},
        )

        # Scalar values must exactly match the final chart_series bar
        last_pt = res["chart_series"][-1]
        for key in (
            "sma_20", "sma_50", "sma_200",
            "ema_12", "ema_26", "ema_50",
            "rsi_14", "macd", "macd_signal", "macd_histogram",
            "volatility_20", "volatility_60",
        ):
            self.assertAlmostEqual(res["indicators"][key], last_pt[key], places=9)

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_insufficient_history_marks_sma200_and_macd_unavailable_strictly(self, mock_fetch):
        # Case 1: 120 bars -> SMA50/MACD/Vol60 available, SMA200 strictly unavailable
        rows_120 = _make_ohlcv(120)
        mock_fetch.return_value = {
            "success": True, "ticker": "TCS.NS", "company_name": "TCS", "period": "1y",
            "total_records": 120, "data": rows_120,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
        }
        res_120 = analyze_stock_technicals("TCS.NS", market="NSE", period="1y", include_series=True)
        self.assertTrue(res_120["success"])
        self.assertFalse(res_120["indicator_availability"]["sma_200"]["available"])
        self.assertIsNone(res_120["indicators"]["sma_200"])
        self.assertTrue(res_120["indicator_availability"]["sma_50"]["available"])
        self.assertTrue(res_120["indicator_availability"]["volatility_60"]["available"])
        self.assertIn("PRICE_VS_SMA_200", {c["condition_id"] for c in res_120["technical_conditions"]})
        cond_200 = next(c for c in res_120["technical_conditions"] if c["condition_id"] == "PRICE_VS_SMA_200")
        self.assertFalse(cond_200["data_available"])
        self.assertIn("200", cond_200["availability_reason"])

        # Case 2: 28 bars -> MACD line exists (>= 26), MACD signal & Vol60 unavailable (< 34 / < 61)
        rows_28 = _make_ohlcv(28)
        mock_fetch.return_value = {
            "success": True, "ticker": "INFY.NS", "company_name": "Infosys", "period": "1y",
            "total_records": 28, "data": rows_28,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
        }
        res_28 = analyze_stock_technicals("INFY.NS", market="NSE", period="1y", include_series=True)
        self.assertTrue(res_28["success"])
        self.assertTrue(res_28["indicator_availability"]["macd"]["available"])
        self.assertFalse(res_28["indicator_availability"]["macd_signal"]["available"])
        self.assertIsNone(res_28["indicators"]["macd_signal"])
        self.assertTrue(res_28["indicator_availability"]["volatility_20"]["available"])
        self.assertFalse(res_28["indicator_availability"]["volatility_60"]["available"])
        self.assertEqual(res_28["volatility_summary"]["volatility_regime"], "UNAVAILABLE")

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_display_series_limit_does_not_alter_calculated_indicators(self, mock_fetch):
        mock_user = MagicMock(spec=User)
        mock_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: mock_user

        rows = _make_ohlcv(300)
        mock_fetch.return_value = {
            "success": True, "ticker": "INFY.NS", "company_name": "Infosys", "period": "2y",
            "total_records": 300, "data": rows,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
        }

        st_full, _, body_full = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/analyze",
                json_data={"symbol": "INFY.NS", "market": "NSE", "period": "2y", "include_series": True},
            )
        )
        st_lim, _, body_lim = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/technical/analyze",
                json_data={"symbol": "INFY.NS", "market": "NSE", "period": "2y", "include_series": True, "series_limit": 63},
            )
        )
        self.assertEqual(st_full, 200)
        self.assertEqual(st_lim, 200)
        self.assertEqual(len(body_full["chart_series"]), 300)
        self.assertEqual(len(body_lim["chart_series"]), 63)
        self.assertEqual(body_full["indicators"], body_lim["indicators"])
        self.assertEqual(body_full["volatility_summary"], body_lim["volatility_summary"])


if __name__ == "__main__":
    unittest.main()
