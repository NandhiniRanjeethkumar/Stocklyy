"""
test_watchlist_comparison_api.py
================================
Isolated automated tests for `GET /api/watchlists/{watchlist_id}/compare`
(Task 12.26 Phase C2).

Uses an isolated in-memory SQLite DB (`PRAGMA foreign_keys=ON`) and deterministic
mocked `get_technical_ohlcv_history` provider responses so the real Technical Agent
service + pure core engine (`analyze_stock_technicals` + `run_technical_analysis`)
executes end-to-end without network calls or touching real PostgreSQL rows.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, time as dt_time, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch
import uuid
from zoneinfo import ZoneInfo

import jwt
from sqlalchemy import create_engine, event
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.core.config import settings
from app.core.database import Base, get_db
from app.main import app
from app.models.user import User
from app.models.user_watchlist import UserWatchlist, WatchlistItem
from app.models.watchlist import Watchlist
from app.schemas.watchlists import WatchlistComparisonResponse


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite_cmp(type_, compiler, **kw):
    return "JSON"


async def call_asgi(app_instance, method: str, path: str, headers: dict = None, json_data: dict = None):
    body = json.dumps(json_data).encode("utf-8") if json_data is not None else b""
    h = [(b"host", b"testserver")]
    if headers:
        for k, v in headers.items():
            h.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    if json_data is not None:
        h.append((b"content-type", b"application/json"))
        h.append((b"content-length", str(len(body)).encode("latin-1")))

    base_path, _, qs = path.partition("?")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "path": base_path,
        "raw_path": base_path.encode("latin-1"),
        "query_string": qs.encode("latin-1"),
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


def _make_jwt(user_id: uuid.UUID, exp_delta_seconds: int = 3600, secret: str = None) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(seconds=exp_delta_seconds),
    }
    return jwt.encode(payload, secret or settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def _latest_completed_session(market: str):
    tz_name, close_t = ("America/New_York", dt_time(16, 0)) if market in ("NASDAQ", "NYSE") else ("Asia/Kolkata", dt_time(15, 30))
    local_now = datetime.now(timezone.utc).astimezone(ZoneInfo(tz_name))
    cur = local_now.date()
    if local_now.weekday() == 5:
        cur -= timedelta(days=1)
    elif local_now.weekday() == 6:
        cur -= timedelta(days=2)
    elif local_now.time() < close_t:
        cur -= timedelta(days=3 if local_now.weekday() == 0 else 1)
    return cur


def _make_series(
    n_sessions: int = 240,
    start_price: float = 100.0,
    end_price: float = 120.0,
    end_date_str: str = "2026-11-30",
    skip_date_str: str = None,
):
    end_dt = datetime.strptime(end_date_str, "%Y-%m-%d").date()
    dates = []
    cur = end_dt
    while len(dates) < n_sessions + (1 if skip_date_str else 0):
        if cur.weekday() < 5:
            d_iso = cur.isoformat()
            if d_iso != skip_date_str:
                dates.append(d_iso)
        cur -= timedelta(days=1)
    dates = sorted(dates[:n_sessions])

    rows = []
    total_steps = max(len(dates) - 1, 1)
    for i, d_str in enumerate(dates):
        frac = i / total_steps
        c = start_price + (end_price - start_price) * frac
        o = c * 0.996
        h = max(o, c) * 1.004
        l = min(o, c) * 0.995
        rows.append({
            "date": d_str,
            "open": round(o, 4),
            "high": round(h, 4),
            "low": round(l, 4),
            "close": round(c, 4),
            "volume": 1000000 + i * 500,
        })
    return rows


class TestWatchlistComparisonAPI(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def _fk_on(dbapi_conn, _):
            dbapi_conn.execute("PRAGMA foreign_keys=ON")

        Base.metadata.create_all(
            bind=self.engine,
            tables=[
                User.__table__,
                Watchlist.__table__,
                UserWatchlist.__table__,
                WatchlistItem.__table__,
            ],
        )
        self.SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=self.engine)

        def _override_get_db():
            db = self.SessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db

        db = self.SessionLocal()
        try:
            self.user_a_id = uuid.uuid4()
            self.user_b_id = uuid.uuid4()
            db.add(User(user_id=self.user_a_id, full_name="Alice", email="alice.cmp@test.local"))
            db.add(User(user_id=self.user_b_id, full_name="Bob", email="bob.cmp@test.local"))
            db.commit()
        finally:
            db.close()

        self.headers_a = {"Authorization": f"Bearer {_make_jwt(self.user_a_id)}"}
        self.headers_b = {"Authorization": f"Bearer {_make_jwt(self.user_b_id)}"}

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()

    def _create_wl(self, headers, name: str, items=None) -> str:
        st, _, wl = asyncio.run(call_asgi(app, "POST", "/api/watchlists", headers=headers, json_data={"name": name}))
        self.assertEqual(st, 201)
        wid = wl["watchlist_id"]
        for it in (items or []):
            st_i, _, _ = asyncio.run(
                call_asgi(app, "POST", f"/api/watchlists/{wid}/items", headers=headers, json_data=it)
            )
            self.assertEqual(st_i, 201)
        return wid

    def test_auth_ownership_and_empty_watchlist(self):
        wid = self._create_wl(self.headers_a, "Empty List")

        # Missing JWT -> 401
        st_no, _, _ = asyncio.run(call_asgi(app, "GET", f"/api/watchlists/{wid}/compare"))
        self.assertEqual(st_no, 401)

        # Invalid/expired JWT -> 401
        bad_hdr = {"Authorization": "Bearer invalid.jwt.token"}
        st_bad, _, _ = asyncio.run(call_asgi(app, "GET", f"/api/watchlists/{wid}/compare", headers=bad_hdr))
        self.assertEqual(st_bad, 401)

        # Cross-user access -> 404
        st_foreign, _, _ = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{wid}/compare", headers=self.headers_b)
        )
        self.assertEqual(st_foreign, 404)

        # Empty watchlist -> 200 with explicit EMPTY_WATCHLIST state
        st_empty, _, body = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{wid}/compare", headers=self.headers_a)
        )
        self.assertEqual(st_empty, 200)
        parsed = WatchlistComparisonResponse(**body)
        self.assertTrue(parsed.success)
        self.assertEqual(parsed.comparison_status, "EMPTY_WATCHLIST")
        self.assertFalse(parsed.comparison_ready)
        self.assertEqual(parsed.total_items, 0)
        self.assertEqual(parsed.normalised_series, [])
        self.assertEqual(parsed.aligned_timeline, [])

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_multi_company_normalisation_missing_dates_and_technical_reuse(self, mock_fetch):
        wid = self._create_wl(
            self.headers_a,
            "Cross-Market Tech",
            items=[
                {"ticker": "LOWPX.NS", "market": "NSE", "company_name": "Low Price Co"},
                {"ticker": "HIGHPX", "market": "NASDAQ", "company_name": "High Price Co"},
            ],
        )

        # Stock 1: starts at 100.0 -> ends at 125.0 (+25% growth)
        # Stock 2: starts at 4000.0 -> ends at 5000.0 (+25% growth, 40x higher raw price)
        # Use latest weekday already completed in BOTH NSE and NASDAQ so neither receives unclosed future bars
        cur = min(_latest_completed_session("NSE"), _latest_completed_session("NASDAQ"))
        end_iso = cur.isoformat()
        # Pick a recent weekday 3 days prior to omit on HIGHPX
        skip_cur = cur - timedelta(days=3)
        while skip_cur.weekday() >= 5 or skip_cur >= cur:
            skip_cur -= timedelta(days=1)
        skip_iso = skip_cur.isoformat()

        rows_low = _make_series(240, start_price=100.0, end_price=125.0, end_date_str=end_iso)
        rows_high = _make_series(240, start_price=4000.0, end_price=5000.0, end_date_str=end_iso, skip_date_str=skip_iso)

        def _fake_fetch(ticker, period="2y"):
            data = rows_low if ticker == "LOWPX.NS" else rows_high
            return {
                "success": True,
                "ticker": ticker,
                "company_name": ticker,
                "period": period,
                "total_records": len(data),
                "data": data,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "data_source": "Yahoo Finance (mock auto_adjust=True)",
            }

        mock_fetch.side_effect = _fake_fetch

        st, _, data = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{wid}/compare?period=2y", headers=self.headers_a)
        )
        self.assertEqual(st, 200)
        parsed = WatchlistComparisonResponse(**data)
        self.assertEqual(parsed.comparison_status, "READY")
        self.assertTrue(parsed.comparison_ready)
        self.assertEqual(parsed.succeeded_count, 2)
        self.assertEqual(parsed.failed_count, 0)

        # Base-100 normalisation verified across 40x starting price gap
        ns_map = {s.ticker: s for s in parsed.normalised_series}
        self.assertAlmostEqual(ns_map["LOWPX.NS"].points[0].normalised_value, 100.0, places=6)
        self.assertAlmostEqual(ns_map["HIGHPX"].points[0].normalised_value, 100.0, places=6)
        self.assertAlmostEqual(ns_map["LOWPX.NS"].points[-1].normalised_value, 125.0, places=6)
        self.assertAlmostEqual(ns_map["HIGHPX"].points[-1].normalised_value, 125.0, places=6)
        self.assertAlmostEqual(ns_map["LOWPX.NS"].period_return_pct, 25.0, places=5)
        self.assertAlmostEqual(ns_map["HIGHPX"].period_return_pct, 25.0, places=5)

        # Missing dates MUST preserve null in aligned_timeline and MUST NOT appear in HIGHPX points
        high_dates = {p.date for p in ns_map["HIGHPX"].points}
        self.assertNotIn(skip_iso, high_dates)
        timeline_row = next(r for r in parsed.aligned_timeline if r.date == skip_iso)
        self.assertIsNotNone(timeline_row.values["LOWPX.NS"])
        self.assertIsNone(timeline_row.values["HIGHPX"])

        # Individual company Technical Agent output preserved separately with full indicators
        comp_map = {c.ticker: c for c in parsed.companies}
        for sym in ("LOWPX.NS", "HIGHPX"):
            tech = comp_map[sym].technical_analysis
            self.assertTrue(tech["success"])
            self.assertEqual(tech["analysis_mode"], "deterministic_measurement_non_ml")
            for k in ("sma_20", "sma_50", "sma_200", "ema_12", "ema_26", "ema_50", "rsi_14", "macd", "atr_14", "volatility_20", "volatility_20_annualized"):
                self.assertIn(k, tech["indicators"])
                self.assertIsNotNone(tech["indicators"][k])
            self.assertIn("trend_analysis", tech)
            self.assertIn("technical_conditions", tech)
            self.assertEqual(len(tech["chart_series"]), 240)
            self.assertEqual(tech["chart_series"][-1]["close"], tech["latest_market_values"]["close"])

        # Strict JSON serialization
        json.dumps(data, allow_nan=False)

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_partial_provider_failure_insufficient_history_and_total_failure(self, mock_fetch):
        wid = self._create_wl(
            self.headers_a,
            "Mixed Provider Outcomes",
            items=[
                {"ticker": "GOOD1.NS", "market": "NSE", "company_name": "Good One"},
                {"ticker": "GOOD2.NS", "market": "NSE", "company_name": "Good Two"},
                {"ticker": "SHORT.NS", "market": "NSE", "company_name": "Short History Co"},
                {"ticker": "FAIL.NS", "market": "NSE", "company_name": "Failing Provider Co"},
            ],
        )

        end_iso = _latest_completed_session("NSE").isoformat()

        good_rows = _make_series(220, 200.0, 240.0, end_date_str=end_iso)
        short_rows = _make_series(10, 50.0, 55.0, end_date_str=end_iso)  # < 20 min bars -> INSUFFICIENT_HISTORY

        def _partial_fetch(ticker, period="2y"):
            if ticker in ("GOOD1.NS", "GOOD2.NS"):
                return {
                    "success": True, "ticker": ticker, "company_name": ticker, "period": period,
                    "total_records": len(good_rows), "data": good_rows,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
                }
            if ticker == "SHORT.NS":
                return {
                    "success": True, "ticker": ticker, "company_name": ticker, "period": period,
                    "total_records": len(short_rows), "data": short_rows,
                    "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
                }
            return {
                "success": False,
                "error_type": "PROVIDER_ERROR",
                "message": "Simulated upstream timeout/reset for FAIL.NS",
                "data": [],
            }

        mock_fetch.side_effect = _partial_fetch

        st_part, _, part_body = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{wid}/compare?series_limit=60", headers=self.headers_a)
        )
        self.assertEqual(st_part, 200)
        parsed = WatchlistComparisonResponse(**part_body)
        self.assertTrue(parsed.success)
        self.assertEqual(parsed.comparison_status, "PARTIAL_SUCCESS")
        self.assertTrue(parsed.comparison_ready)
        self.assertEqual(parsed.succeeded_count, 2)
        self.assertEqual(parsed.failed_count, 2)

        by_ticker = {c.ticker: c for c in parsed.companies}
        self.assertEqual(by_ticker["GOOD1.NS"].status, "OK")
        self.assertEqual(len(by_ticker["GOOD1.NS"].technical_analysis["chart_series"]), 60)
        self.assertEqual(by_ticker["SHORT.NS"].status, "FAILED")
        self.assertEqual(by_ticker["SHORT.NS"].error_code, "INSUFFICIENT_HISTORY")
        self.assertEqual(by_ticker["FAIL.NS"].status, "FAILED")
        self.assertEqual(by_ticker["FAIL.NS"].error_code, "PROVIDER_ERROR")

        # Complete provider failure on another watchlist returns 502 with full per-company errors
        wid_fail = self._create_wl(
            self.headers_a,
            "All Fail List",
            items=[
                {"ticker": "DOWN1.NS", "market": "NSE", "company_name": "Down 1"},
                {"ticker": "DOWN2.NS", "market": "NSE", "company_name": "Down 2"},
            ],
        )
        mock_fetch.side_effect = None
        mock_fetch.return_value = {
            "success": False,
            "error_type": "TIMEOUT",
            "message": "Upstream timeout",
            "data": [],
        }
        st_all_fail, _, fail_body = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{wid_fail}/compare", headers=self.headers_a)
        )
        self.assertEqual(st_all_fail, 502)
        parsed_fail = WatchlistComparisonResponse(**fail_body)
        self.assertFalse(parsed_fail.success)
        self.assertEqual(parsed_fail.comparison_status, "ALL_COMPANIES_FAILED")
        self.assertFalse(parsed_fail.comparison_ready)
        self.assertEqual(parsed_fail.succeeded_count, 0)
        self.assertEqual(parsed_fail.failed_count, 2)

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_malformed_and_duplicate_stored_items_handled_safely(self, mock_fetch):
        wid = self._create_wl(
            self.headers_a,
            "Stored Edge List",
            items=[{"ticker": "INFY.NS", "market": "NSE", "company_name": "Infosys"}],
        )
        # Inject malformed and duplicate stored rows directly in test SQLite DB to test resilience
        db = self.SessionLocal()
        try:
            db.add(WatchlistItem(item_id=uuid.uuid4(), watchlist_id=uuid.UUID(wid), ticker="BAD;SYM", market="NSE", company_name="Corrupt Row"))
            db.add(WatchlistItem(item_id=uuid.uuid4(), watchlist_id=uuid.UUID(wid), ticker="INFY", market="NSE", company_name="Infosys Dup Format"))
            db.commit()
        finally:
            db.close()

        rows_infy = _make_series(90, 1000.0, 1100.0, end_date_str=_latest_completed_session("NSE").isoformat())
        mock_fetch.return_value = {
            "success": True, "ticker": "INFY.NS", "company_name": "Infosys", "period": "2y",
            "total_records": len(rows_infy), "data": rows_infy,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "data_source": "Yahoo mock",
        }

        st, _, body = asyncio.run(call_asgi(app, "GET", f"/api/watchlists/{wid}/compare", headers=self.headers_a))
        self.assertEqual(st, 200)
        self.assertEqual(body["comparison_status"], "PARTIAL_SUCCESS")
        self.assertFalse(body["comparison_ready"])  # only 1 valid stock remains
        self.assertEqual(body["succeeded_count"], 1)
        self.assertEqual(body["failed_count"], 2)
        # Duplicate normalized INFY was NOT fetched twice
        self.assertEqual(mock_fetch.call_count, 1)

    @patch("app.services.technical_agent_service.get_technical_ohlcv_history")
    def test_compare_period_validation_strict_and_supported_periods(self, mock_fetch):
        wid = self._create_wl(
            self.headers_a,
            "Period Validation List",
            items=[
                {"ticker": "RELIANCE.NS", "market": "NSE", "company_name": "Reliance"},
                {"ticker": "TCS.NS", "market": "NSE", "company_name": "TCS"},
            ],
        )

        rows = _make_series(260, 1000.0, 1200.0, end_date_str=_latest_completed_session("NSE").isoformat())

        def _fake_fetch(ticker, period="2y"):
            return {
                "success": True,
                "ticker": ticker,
                "company_name": ticker,
                "period": period,
                "total_records": len(rows),
                "data": rows,
                "retrieved_at": datetime.now(timezone.utc).isoformat(),
                "data_source": "Yahoo mock",
            }

        mock_fetch.side_effect = _fake_fetch

        # Supported backend periods (1y, 2y, 5y) succeed cleanly
        for ok_period in ("1y", "2y", "5y"):
            st, _, body = asyncio.run(
                call_asgi(
                    app,
                    "GET",
                    f"/api/watchlists/{wid}/compare?period={ok_period}",
                    headers=self.headers_a,
                )
            )
            self.assertEqual(st, 200)
            self.assertEqual(body["period"], ok_period)
            self.assertEqual(body["comparison_status"], "READY")

        # Unsupported periods (6mo, 3mo, 1mo, 9y) must remain strictly rejected with 422
        for bad_period in ("6mo", "3mo", "1mo", "9y"):
            st_bad, _, err_body = asyncio.run(
                call_asgi(
                    app,
                    "GET",
                    f"/api/watchlists/{wid}/compare?period={bad_period}",
                    headers=self.headers_a,
                )
            )
            self.assertEqual(st_bad, 422)
            self.assertIn(f"Invalid period '{bad_period}'.", err_body["detail"])
            self.assertIn("1y, 2y, 5y", err_body["detail"])


if __name__ == "__main__":
    unittest.main()
