"""
test_yahoo_ohlcv_cleaning.py
============================
Task 12.28 deterministic regression suite covering Yahoo Finance OHLCV ingestion cleaning,
non-finite detection (NaN / +/-Inf), MultiIndex flattening, date validity/deduplication,
threshold enforcement, non-fabrication guarantees, and end-to-end /api/technical/analyze integration.

100% synthetic/mocked data — zero network calls or database dependencies.
"""

import asyncio
from datetime import datetime, timedelta, timezone
import json
import math
import os
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid

import numpy as np
import pandas as pd

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from app.services.yahoo_finance import (
    clean_yahoo_ohlcv_dataframe,
    clear_technical_ohlcv_cache,
    get_technical_ohlcv_history,
)
from tests.test_technical_api import call_asgi


def _make_yf_dataframe(
    n_rows: int = 250,
    end_date_str: str = "2026-12-01",
    tz: str = "Asia/Kolkata",
    base_price: float = 1350.0,
) -> pd.DataFrame:
    """Build a synthetic yfinance-shaped DataFrame (DatetimeIndex + Open/High/Low/Close/Volume/Dividends/Stock Splits)."""
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
    dates = []
    cur = end_dt
    while len(dates) < n_rows:
        if cur.weekday() < 5:
            dates.append(cur)
        cur -= timedelta(days=1)
    dates.reverse()

    rows = []
    px = base_price
    for i, d in enumerate(dates):
        px = round(px * (1.0 + 0.0012 * ((i % 7) - 3) + 0.0004), 4)
        rows.append({
            "Open": round(px * 0.996, 4),
            "High": round(px * 1.009, 4),
            "Low": round(px * 0.991, 4),
            "Close": px,
            "Volume": 10_000_000 + i * 12345,
            "Dividends": 0.0,
            "Stock Splits": 0.0,
        })

    idx = pd.DatetimeIndex([pd.Timestamp(d.isoformat(), tz=tz) for d in dates], name="Date")
    return pd.DataFrame(rows, index=idx)


class TestYahooOHLCVCleaning(unittest.TestCase):
    def setUp(self):
        clear_technical_ohlcv_cache()

    def tearDown(self):
        app.dependency_overrides.clear()

    def test_clean_valid_ohlcv_accepted_and_preserves_auto_adjust(self):
        df = _make_yf_dataframe(60)
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = df
        mock_ticker.info = {"longName": "Reliance Industries Limited"}

        with patch("app.services.yahoo_finance.yf.Ticker", return_value=mock_ticker):
            res = get_technical_ohlcv_history("RELIANCE.NS", period="2y", use_cache=False)

        mock_ticker.history.assert_called_once_with(
            period="2y", interval="1d", auto_adjust=True, raise_errors=True
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["total_records"], 60)
        self.assertEqual(res["warnings"], [])
        self.assertEqual(res["cleaning_summary"]["invalid_rows_removed"], 0)
        self.assertEqual(res["cleaning_summary"]["valid_rows"], 60)
        # Preserve exact IST calendar date (never shifted backward across UTC)
        self.assertEqual(res["data"][-1]["date"], "2026-12-01")

    def test_nan_in_open_and_trailing_live_yahoo_anomaly_handled_safely(self):
        """Reproduces exact live RELIANCE.NS 5y anomaly: trailing bar with NaN OHLC and non-zero Volume."""
        valid_df = _make_yf_dataframe(300, end_date_str="2026-12-01")
        bad_row = pd.DataFrame(
            [{
                "Open": float("nan"),
                "High": float("nan"),
                "Low": float("nan"),
                "Close": float("nan"),
                "Volume": 16130968,
                "Dividends": 0.0,
                "Stock Splits": 0.0,
            }],
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-02", tz="Asia/Kolkata")], name="Date"),
        )
        combined = pd.concat([valid_df, bad_row])

        res = clean_yahoo_ohlcv_dataframe(combined, ticker="RELIANCE.NS", period="5y")
        self.assertTrue(res["success"])
        self.assertEqual(res["cleaning_summary"]["raw_rows"], 301)
        self.assertEqual(res["cleaning_summary"]["invalid_rows_removed"], 1)
        self.assertEqual(res["cleaning_summary"]["valid_rows"], 300)
        self.assertEqual(res["cleaning_summary"]["non_finite_by_column"]["open"], 1)
        # Corrupted date removed — never zero-filled, forward-filled, or interpolated
        dates = [r["date"] for r in res["data"]]
        self.assertNotIn("2026-12-02", dates)
        self.assertEqual(dates[-1], "2026-12-01")
        self.assertTrue(any("Removed 1 invalid/incomplete provider OHLCV row(s)" in w for w in res["warnings"]))

    def test_infinity_in_open_detected_and_removed(self):
        df = _make_yf_dataframe(40)
        df.iloc[10, df.columns.get_loc("Open")] = float("inf")
        df.iloc[11, df.columns.get_loc("Open")] = float("-inf")

        res = clean_yahoo_ohlcv_dataframe(df, ticker="RELIANCE.NS", period="2y")
        self.assertTrue(res["success"])
        self.assertEqual(res["cleaning_summary"]["invalid_rows_removed"], 2)
        self.assertEqual(res["cleaning_summary"]["non_finite_by_column"]["open"], 2)
        self.assertEqual(len(res["data"]), 38)
        for rec in res["data"]:
            for col in ("open", "high", "low", "close", "volume"):
                self.assertTrue(math.isfinite(rec[col]))

    def test_nan_in_high_low_close_volume_removed_not_fabricated(self):
        df = _make_yf_dataframe(60)
        dropped_dates = [
            df.index[2].strftime("%Y-%m-%d"),
            df.index[5].strftime("%Y-%m-%d"),
            df.index[8].strftime("%Y-%m-%d"),
            df.index[11].strftime("%Y-%m-%d"),
        ]
        df.iloc[2, df.columns.get_loc("High")] = float("nan")
        df.iloc[5, df.columns.get_loc("Low")] = float("nan")
        df.iloc[8, df.columns.get_loc("Close")] = float("nan")
        df.iloc[11, df.columns.get_loc("Volume")] = float("nan")

        res = clean_yahoo_ohlcv_dataframe(df, ticker="TCS.NS", period="5y")
        self.assertTrue(res["success"])
        self.assertEqual(res["cleaning_summary"]["invalid_rows_removed"], 4)
        self.assertEqual(len(res["data"]), 56)
        remaining_dates = {r["date"] for r in res["data"]}
        for bd in dropped_dates:
            self.assertNotIn(bd, remaining_dates)

    def test_entirely_invalid_ohlcv_returns_clear_error(self):
        df = _make_yf_dataframe(30)
        df["Open"] = float("nan")
        df["Close"] = float("inf")

        res = clean_yahoo_ohlcv_dataframe(df, ticker="BROKEN.NS", period="5y")
        self.assertFalse(res["success"])
        self.assertEqual(res["error_type"], "NON_FINITE_VALUES")
        self.assertEqual(res["cleaning_summary"]["valid_rows"], 0)
        self.assertEqual(res["cleaning_summary"]["invalid_rows_removed"], 30)

    def test_excessive_corruption_threshold_rejected_loudly(self):
        """Threshold stops silent discarding when >10% of rows are invalid."""
        df = _make_yf_dataframe(50)
        for i in range(0, 12):  # 24% bad > 10% limit
            df.iloc[i, df.columns.get_loc("Open")] = float("nan")

        res = clean_yahoo_ohlcv_dataframe(df, ticker="CORRUPT.NS", period="2y")
        self.assertFalse(res["success"])
        self.assertEqual(res["error_type"], "DATA_QUALITY_THRESHOLD_EXCEEDED")
        self.assertIn("24.0%", res["message"])

    def test_missing_required_columns_and_non_numeric_and_booleans(self):
        df_missing = pd.DataFrame(
            {"Open": [100.0], "High": [105.0], "Low": [95.0], "Close": [102.0]},
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-01")], name="Date"),
        )
        res_missing = clean_yahoo_ohlcv_dataframe(df_missing, ticker="X.NS", period="1y")
        self.assertFalse(res_missing["success"])
        self.assertEqual(res_missing["error_type"], "MISSING_COLUMNS")
        self.assertIn("volume", res_missing["message"].lower())

        # Booleans and strings inside numeric column must be rejected per row (not 0/1 coerced)
        df_mixed = _make_yf_dataframe(30)
        df_mixed["Open"] = df_mixed["Open"].astype(object)
        df_mixed.iloc[3, df_mixed.columns.get_loc("Open")] = True
        df_mixed.iloc[4, df_mixed.columns.get_loc("Open")] = "not-a-number"
        res_mixed = clean_yahoo_ohlcv_dataframe(df_mixed, ticker="X.NS", period="1y")
        self.assertTrue(res_mixed["success"])
        self.assertEqual(res_mixed["cleaning_summary"]["invalid_rows_removed"], 2)
        self.assertEqual(len(res_mixed["data"]), 28)

    def test_duplicate_dates_invalid_ohlc_and_chronological_reordering(self):
        df = _make_yf_dataframe(40)
        # Shuffle rows out of order
        df_shuffled = df.iloc[::-1].copy()
        # Add duplicate valid date + duplicate invalid date
        dup_valid = df.iloc[[-1]].copy()
        dup_invalid = df.iloc[[15]].copy()
        dup_invalid.iloc[0, dup_invalid.columns.get_loc("High")] = (
            float(dup_invalid.iloc[0]["Low"]) - 5.0  # Invalid High < Low
        )
        neg_vol = df.iloc[[18]].copy()
        neg_vol.iloc[0, neg_vol.columns.get_loc("Volume")] = -100
        # Override a clean row's volume to -100 on an extra trailing synthetic row so it is counted explicitly
        neg_vol.index = pd.DatetimeIndex([pd.Timestamp("2026-12-02", tz="Asia/Kolkata")], name="Date")
        df_test = pd.concat([df_shuffled, dup_valid, dup_invalid, neg_vol])

        res = clean_yahoo_ohlcv_dataframe(df_test, ticker="INFY.NS", period="2y")
        self.assertTrue(res["success"])
        self.assertEqual(res["cleaning_summary"]["envelope_violation_rows"], 1)
        self.assertEqual(res["cleaning_summary"]["negative_volume_rows"], 1)
        self.assertEqual(res["cleaning_summary"]["duplicate_dates_removed"], 1)
        dates = [r["date"] for r in res["data"]]
        self.assertEqual(dates, sorted(dates))
        self.assertEqual(len(dates), len(set(dates)))
        self.assertEqual(len(dates), 40)  # invalid envelope + neg volume removed, valid dup collapsed

    def test_multiindex_columns_flattened_cleanly(self):
        base = _make_yf_dataframe(35)
        mi_cols = pd.MultiIndex.from_tuples([(c, "RELIANCE.NS") for c in base.columns])
        base.columns = mi_cols

        res = clean_yahoo_ohlcv_dataframe(base, ticker="RELIANCE.NS", period="1y")
        self.assertTrue(res["success"])
        self.assertEqual(len(res["data"]), 35)

    def test_end_to_end_api_reliance_5y_with_trailing_nan_and_include_series(self):
        """End-to-end /api/technical/analyze verification for RELIANCE.NS 5y + include_series=True."""
        valid_df = _make_yf_dataframe(1235, end_date_str="2026-12-01", tz="Asia/Kolkata")
        trailing_nan_row = pd.DataFrame(
            [{
                "Open": float("nan"),
                "High": float("nan"),
                "Low": float("nan"),
                "Close": float("nan"),
                "Volume": 16130968,
                "Dividends": 0.0,
                "Stock Splits": 0.0,
            }],
            index=pd.DatetimeIndex([pd.Timestamp("2026-12-02", tz="Asia/Kolkata")], name="Date"),
        )
        mock_df = pd.concat([valid_df, trailing_nan_row])
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = mock_df
        mock_ticker.info = {"longName": "Reliance Industries Limited"}

        fake_user = MagicMock(spec=User)
        fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: fake_user

        with (
            patch("app.services.yahoo_finance.yf.Ticker", return_value=mock_ticker),
            patch(
                "app.services.technical_agent_service.validate_data_freshness",
                return_value={
                    "freshness_status": "fresh",
                    "is_stale": False,
                    "missed_weekdays": 0,
                    "expected_latest_session": "2026-12-01",
                    "message": "Market data reflects latest session.",
                },
            ),
        ):
            status_code, _headers, body = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/analyze",
                    json_data={
                        "symbol": "RELIANCE.NS",
                        "market": "NSE",
                        "period": "5y",
                        "include_series": True,
                    },
                )
            )

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["metadata"]["symbol"], "RELIANCE.NS")
        self.assertEqual(body["metadata"]["observation_count"], 1235)
        self.assertEqual(body["metadata"]["latest_bar_date"], "2026-12-01")
        self.assertEqual(body["metadata"]["data_quality_status"], "valid_with_warnings")
        self.assertTrue(
            any("Removed 1 invalid/incomplete provider OHLCV row(s)" in w for w in body["metadata"]["validation_warnings"])
        )

        # Verify chart series finite OHLCV & last point agrees with scalar metrics
        series = body["chart_series"]
        self.assertEqual(len(series), 1235)
        for pt in series:
            for k in ("open", "high", "low", "close", "volume"):
                self.assertIsNotNone(pt[k])
                self.assertTrue(math.isfinite(float(pt[k])))
        self.assertAlmostEqual(series[-1]["close"], body["latest_market_values"]["close"], places=4)
        self.assertAlmostEqual(series[-1]["sma_200"], body["indicators"]["sma_200"], places=6)
        json.dumps(body, allow_nan=False)

    def test_provider_ssl_connection_reset_returns_502_provider_error_not_404(self):
        """TLS/network errors from yfinance (raise_errors=True) must return 502 PROVIDER_ERROR, not 404 NOT_FOUND."""
        class MockSSLError(Exception):
            pass

        mock_ticker = MagicMock()
        mock_ticker.history.side_effect = MockSSLError(
            "Failed to perform, curl: (35) Recv failure: Connection reset by peer"
        )

        fake_user = MagicMock(spec=User)
        fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: fake_user

        with patch("app.services.yahoo_finance.yf.Ticker", return_value=mock_ticker):
            status_code, _headers, body = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/analyze",
                    json_data={
                        "symbol": "RELIANCE.NS",
                        "market": "NSE",
                        "period": "2y",
                        "include_series": True,
                    },
                )
            )

        self.assertEqual(status_code, 502)
        self.assertFalse(body["success"])
        self.assertEqual(body["error_code"], "PROVIDER_ERROR")
        self.assertNotIn("No historical market data found", body["error"])
        self.assertIn("Unable to reach market data provider", body["error"])

    def test_genuine_missing_symbol_returns_404_not_found(self):
        """When Yahoo explicitly reports missing/delisted symbol with no network error, return 404 NOT_FOUND."""
        mock_ticker = MagicMock()
        mock_ticker.history.side_effect = RuntimeError(
            "$BADTICKER.NS: possibly delisted; no price data found (period=2y)"
        )

        fake_user = MagicMock(spec=User)
        fake_user.user_id = uuid.uuid4()
        app.dependency_overrides[get_current_user] = lambda: fake_user

        with patch("app.services.yahoo_finance.yf.Ticker", return_value=mock_ticker):
            status_code, _headers, body = asyncio.run(
                call_asgi(
                    app,
                    "POST",
                    "/api/technical/analyze",
                    json_data={
                        "symbol": "BADTICKER.NS",
                        "market": "NSE",
                        "period": "2y",
                        "include_series": True,
                    },
                )
            )

        self.assertEqual(status_code, 404)
        self.assertFalse(body["success"])
        self.assertEqual(body["error_code"], "NOT_FOUND")
        self.assertIn("No historical market data found", body["error"])


if __name__ == "__main__":
    unittest.main()
