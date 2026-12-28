"""
test_technical_agent_service.py
===============================
Deterministic unit tests for backend/app/services/technical_agent_service.py.
Uses 100% mocked market data retrieval (zero live Yahoo Finance network calls).
"""

from datetime import datetime, timedelta, timezone
import json
import unittest
from unittest.mock import patch

try:
    from app.services.technical_agent_service import (
        analyze_stock_technicals,
        resolve_symbol_and_market,
        validate_data_freshness,
    )
except ImportError:
    from backend.app.services.technical_agent_service import (
        analyze_stock_technicals,
        resolve_symbol_and_market,
        validate_data_freshness,
    )

SERVICE_MOD = analyze_stock_technicals.__module__


def _build_mock_ohlcv(n: int = 240, end_date_str: str = "2026-11-30"):
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
    dates = []
    cur = end_dt
    while len(dates) < n:
        if cur.weekday() < 5:
            dates.append(cur)
        cur -= timedelta(days=1)
    dates.reverse()

    rows = []
    px = 2400.0
    for i, d in enumerate(dates):
        px = px + (3.5 if i % 2 == 0 else -1.5)
        o = px - 2.0
        c = px
        h = max(o, c) + 5.0
        l = min(o, c) - 4.0
        rows.append({
            "date": d.isoformat(),
            "open": round(o, 2),
            "high": round(h, 2),
            "low": round(l, 2),
            "close": round(c, 2),
            "volume": 5000000 + i * 1000,
        })
    return rows


class TestTechnicalAgentService(unittest.TestCase):

    def test_symbol_normalization_and_market_inference(self):
        self.assertEqual(resolve_symbol_and_market("reliance.ns"), ("RELIANCE.NS", "NSE"))
        self.assertEqual(resolve_symbol_and_market("tcs"), ("TCS.NS", "NSE"))
        self.assertEqual(resolve_symbol_and_market("tcs.bo"), ("TCS.BO", "BSE"))
        self.assertEqual(resolve_symbol_and_market("aapl", "NASDAQ"), ("AAPL", "NASDAQ"))
        with self.assertRaises(ValueError):
            resolve_symbol_and_market("")
        with self.assertRaises(ValueError):
            resolve_symbol_and_market("TCS", "UNKNOWN_MKT")

    def test_freshness_respects_weekends_holidays_and_detects_stale(self):
        # Sunday check against Friday bar -> fresh
        sun_ref = datetime(2026, 11, 29, 10, 0, tzinfo=timezone.utc)
        res_sun = validate_data_freshness("2026-11-27", "NSE", reference_utc=sun_ref)
        self.assertFalse(res_sun["is_stale"])
        self.assertEqual(res_sun["freshness_status"], "fresh")

        # 2-weekday holiday gap (Wed bar checked Mon morning IST before close) -> NOT stale
        mon_pre = datetime(2026, 11, 30, 5, 0, tzinfo=timezone.utc)  # 10:30 IST (before 15:30 close -> Fri expected)
        res_hol = validate_data_freshness("2026-11-25", "NSE", reference_utc=mon_pre)
        self.assertFalse(res_hol["is_stale"])
        self.assertEqual(res_hol["freshness_status"], "fresh_closed_or_holiday")

        # 10+ weekdays behind -> STALE
        res_stale = validate_data_freshness("2026-11-10", "NSE", reference_utc=mon_pre)
        self.assertTrue(res_stale["is_stale"])
        self.assertEqual(res_stale["freshness_status"], "stale")

    @patch(f"{SERVICE_MOD}.get_technical_ohlcv_history")
    def test_valid_ticker_full_indicators_and_no_predictions(self, mock_fetch):
        rows = _build_mock_ohlcv(250, end_date_str="2026-11-30")
        mock_fetch.return_value = {
            "success": True,
            "ticker": "RELIANCE.NS",
            "company_name": "Reliance Industries Limited",
            "period": "2y",
            "total_records": len(rows),
            "data": rows,
            "retrieved_at": "2026-11-30T11:00:00+00:00",
            "data_source": "Yahoo Finance (mock)",
        }

        ref_utc = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)  # 17:30 IST
        res = analyze_stock_technicals("RELIANCE.NS", reference_utc=ref_utc)

        self.assertTrue(res["success"])
        self.assertEqual(res["metadata"]["symbol"], "RELIANCE.NS")
        self.assertEqual(res["metadata"]["company_name"], "Reliance Industries Limited")
        self.assertEqual(res["metadata"]["data_quality_status"], "valid")
        self.assertEqual(res["metadata"]["observation_count"], 250)
        self.assertIsNotNone(res["indicators"]["sma_200"])
        self.assertIsNotNone(res["indicators"]["rsi_14"])
        self.assertIsNotNone(res["indicators"]["atr_14"])
        self.assertIsNotNone(res["indicators"]["volatility_20"])
        self.assertIsNotNone(res["indicators"]["volatility_20_annualized"])
        self.assertIsNotNone(res["indicators"]["volatility_60"])
        self.assertIsNotNone(res["indicators"]["volatility_60_annualized"])
        self.assertIsNotNone(res["indicators"]["atr_pct_14"])

        # Phase A structured sections
        self.assertIn(res["trend_analysis"]["classification"], {"UPWARD", "DOWNWARD", "MIXED"})
        self.assertIn("not a future price prediction", res["trend_analysis"]["explanation"].lower())
        self.assertEqual(res["volatility_summary"]["return_definition"], "daily_simple_return")
        self.assertEqual(len(res["technical_conditions"]), 10)
        self.assertNotIn("chart_series", res)

        serialized = json.dumps(res, allow_nan=False)
        lowered = serialized.lower()
        for forbidden in ["strong buy", "strong sell", "predicted_price", "probability_up"]:
            self.assertNotIn(forbidden, lowered)

    @patch(f"{SERVICE_MOD}.get_technical_ohlcv_history")
    def test_provider_timeout_and_error(self, mock_fetch):
        mock_fetch.return_value = {
            "success": False,
            "error_type": "TIMEOUT",
            "message": "Read timed out",
            "data": [],
        }
        res = analyze_stock_technicals("TCS.NS")
        self.assertFalse(res["success"])
        self.assertEqual(res["error_code"], "TIMEOUT")

        mock_fetch.side_effect = RuntimeError("upstream socket reset")
        res2 = analyze_stock_technicals("TCS.NS")
        self.assertFalse(res2["success"])
        self.assertEqual(res2["error_code"], "PROVIDER_ERROR")

    @patch(f"{SERVICE_MOD}.get_technical_ohlcv_history")
    def test_empty_invalid_insufficient_and_stale_datasets(self, mock_fetch):
        ref_utc = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

        # Empty
        mock_fetch.return_value = {"success": True, "ticker": "TCS.NS", "data": []}
        res_empty = analyze_stock_technicals("TCS.NS", reference_utc=ref_utc)
        self.assertFalse(res_empty["success"])
        self.assertEqual(res_empty["error_code"], "EMPTY_DATASET")

        # Invalid NaN OHLC
        bad_rows = _build_mock_ohlcv(40, end_date_str="2026-11-30")
        bad_rows[5]["close"] = float("nan")
        mock_fetch.return_value = {"success": True, "ticker": "TCS.NS", "data": bad_rows}
        res_bad = analyze_stock_technicals("TCS.NS", reference_utc=ref_utc)
        self.assertFalse(res_bad["success"])
        self.assertEqual(res_bad["error_code"], "NON_FINITE_VALUES")

        # Insufficient (< 20 bars)
        short_rows = _build_mock_ohlcv(12, end_date_str="2026-11-30")
        mock_fetch.return_value = {"success": True, "ticker": "TCS.NS", "data": short_rows}
        res_short = analyze_stock_technicals("TCS.NS", reference_utc=ref_utc)
        self.assertFalse(res_short["success"])
        self.assertEqual(res_short["error_code"], "INSUFFICIENT_HISTORY")

        # Partial warm-up (60 bars -> valid partial_warmup with sma_200=None & volatility_60=None)
        part_rows = _build_mock_ohlcv(60, end_date_str="2026-11-30")
        mock_fetch.return_value = {"success": True, "ticker": "TCS.NS", "data": part_rows}
        res_part = analyze_stock_technicals("TCS.NS", reference_utc=ref_utc)
        self.assertTrue(res_part["success"])
        self.assertEqual(res_part["metadata"]["data_quality_status"], "partial_warmup")
        self.assertIsNone(res_part["indicators"]["sma_200"])
        self.assertIsNone(res_part["indicators"]["volatility_60"])
        self.assertIsNotNone(res_part["indicators"]["volatility_20_annualized"])
        self.assertEqual(res_part["volatility_summary"]["volatility_regime"], "UNAVAILABLE")

        # Stale data (ended 2026-11-10 checked 2026-11-30)
        stale_rows = _build_mock_ohlcv(220, end_date_str="2026-11-10")
        mock_fetch.return_value = {"success": True, "ticker": "TCS.NS", "data": stale_rows}
        res_stale = analyze_stock_technicals("TCS.NS", reference_utc=ref_utc)
        self.assertFalse(res_stale["success"])
        self.assertEqual(res_stale["error_code"], "STALE_DATA")

    @patch(f"{SERVICE_MOD}.get_technical_ohlcv_history")
    def test_include_series_true_false_parity_and_preservation(self, mock_fetch):
        rows = _build_mock_ohlcv(260, end_date_str="2026-11-30")
        mock_fetch.return_value = {
            "success": True,
            "ticker": "INFY.NS",
            "company_name": "Infosys Limited",
            "period": "2y",
            "total_records": len(rows),
            "data": rows,
            "retrieved_at": "2026-11-30T11:00:00+00:00",
            "data_source": "Yahoo Finance (mock)",
        }
        ref_utc = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)

        res_default = analyze_stock_technicals("INFY.NS", reference_utc=ref_utc)
        res_false = analyze_stock_technicals("INFY.NS", reference_utc=ref_utc, include_series=False)
        res_true = analyze_stock_technicals("INFY.NS", reference_utc=ref_utc, include_series=True)
        res_sliced = analyze_stock_technicals("INFY.NS", reference_utc=ref_utc, include_series=True, series_limit=60)

        self.assertNotIn("chart_series", res_default)
        self.assertNotIn("chart_series", res_false)
        self.assertIn("chart_series", res_true)
        self.assertEqual(len(res_true["chart_series"]), 260)
        self.assertEqual(len(res_sliced["chart_series"]), 60)
        self.assertTrue(res_sliced["chart_series_metadata"]["truncated_to_limit"])
        self.assertEqual(res_sliced["chart_series_metadata"]["total_computed_points"], 260)

        # Preservation checks across default, include_series=False, and include_series=True
        for key in ("indicators", "indicator_availability", "trend_analysis", "volatility_summary", "technical_conditions"):
            self.assertEqual(res_default[key], res_false[key])
            self.assertEqual(res_default[key], res_true[key])
            self.assertEqual(res_default[key], res_sliced[key])

        # Exact equality between final chart_series element and scalar indicators + latest_market_values
        last_pt = res_true["chart_series"][-1]
        for k, v in res_true["latest_market_values"].items():
            self.assertEqual(last_pt[k], v)
        for k, v in res_true["indicators"].items():
            if k in last_pt:
                self.assertEqual(last_pt[k], v, f"Mismatch on final series field {k}")
        json.dumps(res_true, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
