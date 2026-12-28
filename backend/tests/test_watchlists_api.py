"""
test_watchlists_api.py
======================
Comprehensive isolated DB & ASGI FastAPI tests for `/api/watchlists` (Phase C)
and backward compatibility with legacy `/watchlist/`.

Uses an isolated in-memory SQLite database with `PRAGMA foreign_keys=ON`
(and SQLite JSONB compilation adapter for `User.preferred_indicators`), so
real PostgreSQL user records are NEVER modified during automated tests.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
import unittest
from unittest.mock import patch
import uuid

import jwt
from sqlalchemy import create_engine, event, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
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


@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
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


class TestMultiWatchlistsAPI(unittest.TestCase):

    def setUp(self):
        self.engine = create_engine(
            "sqlite://",
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )

        @event.listens_for(self.engine, "connect")
        def _enable_sqlite_fks(dbapi_conn, _):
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

        # Seed two isolated test users in SQLite
        db = self.SessionLocal()
        try:
            self.user_a_id = uuid.uuid4()
            self.user_b_id = uuid.uuid4()
            db.add(User(user_id=self.user_a_id, full_name="Alice Analyst", email="alice@example.test"))
            db.add(User(user_id=self.user_b_id, full_name="Bob Analyst", email="bob@example.test"))
            db.commit()
        finally:
            db.close()

        self.headers_a = {"Authorization": f"Bearer {_make_jwt(self.user_a_id)}"}
        self.headers_b = {"Authorization": f"Bearer {_make_jwt(self.user_b_id)}"}

    def tearDown(self):
        app.dependency_overrides.clear()
        self.engine.dispose()

    def test_auth_missing_invalid_and_expired_jwt_rejected_401(self):
        fake_id = uuid.uuid4()
        expired_hdr = {"Authorization": f"Bearer {_make_jwt(self.user_a_id, exp_delta_seconds=-60)}"}
        bad_sig_hdr = {"Authorization": f"Bearer {_make_jwt(self.user_a_id, secret='wrong_secret_key_that_fails_hmac_123')}"}

        endpoints = [
            ("GET", "/api/watchlists", None),
            ("POST", "/api/watchlists", {"name": "Unauth List"}),
            ("GET", f"/api/watchlists/{fake_id}", None),
            ("PATCH", f"/api/watchlists/{fake_id}", {"name": "Rename"}),
            ("DELETE", f"/api/watchlists/{fake_id}", None),
            ("POST", f"/api/watchlists/{fake_id}/items", {"ticker": "TCS.NS", "market": "NSE", "company_name": "TCS"}),
            ("DELETE", f"/api/watchlists/{fake_id}/items/{uuid.uuid4()}", None),
        ]
        for method, path, body in endpoints:
            st_no, _, _ = asyncio.run(call_asgi(app, method, path, json_data=body))
            self.assertEqual(st_no, 401, f"Missing auth should be 401 on {method} {path}")

            st_exp, _, _ = asyncio.run(call_asgi(app, method, path, headers=expired_hdr, json_data=body))
            self.assertEqual(st_exp, 401, f"Expired JWT should be 401 on {method} {path}")

            st_bad, _, _ = asyncio.run(call_asgi(app, method, path, headers=bad_sig_hdr, json_data=body))
            self.assertEqual(st_bad, 401, f"Invalid signature JWT should be 401 on {method} {path}")

    def test_create_list_rename_delete_multiple_and_empty_watchlists(self):
        # Initially empty
        st0, _, list0 = asyncio.run(call_asgi(app, "GET", "/api/watchlists", headers=self.headers_a))
        self.assertEqual(st0, 200)
        self.assertEqual(list0, [])

        # Create two watchlists (including attempt to spoof user_id in body -> ignored)
        st1, _, w1 = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/api/watchlists",
                headers=self.headers_a,
                json_data={"name": "India IT", "user_id": str(self.user_b_id)},
            )
        )
        self.assertEqual(st1, 201)
        self.assertEqual(w1["name"], "India IT")
        self.assertEqual(w1["item_count"], 0)
        self.assertFalse(w1["supports_comparison"])
        self.assertEqual(w1["items"], [])

        st2, _, w2 = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_a, json_data={"name": "Banking Picks"})
        )
        self.assertEqual(st2, 201)

        # User A lists both; User B lists zero (spoofed user_id in body did NOT assign to User B)
        _, _, list_a = asyncio.run(call_asgi(app, "GET", "/api/watchlists", headers=self.headers_a))
        _, _, list_b = asyncio.run(call_asgi(app, "GET", "/api/watchlists", headers=self.headers_b))
        self.assertEqual(len(list_a), 2)
        self.assertEqual(len(list_b), 0)

        # Retrieve single empty watchlist
        st_get, _, got_w1 = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{w1['watchlist_id']}", headers=self.headers_a)
        )
        self.assertEqual(st_get, 200)
        self.assertEqual(got_w1["watchlist_id"], w1["watchlist_id"])

        # Rename watchlist
        st_ren, _, renamed = asyncio.run(
            call_asgi(
                app,
                "PATCH",
                f"/api/watchlists/{w1['watchlist_id']}",
                headers=self.headers_a,
                json_data={"name": "Tier-1 Indian Tech"},
            )
        )
        self.assertEqual(st_ren, 200)
        self.assertEqual(renamed["name"], "Tier-1 Indian Tech")

        # Duplicate name prevention (case-insensitive & whitespace collapsed) on create and rename
        st_dup, _, _ = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_a, json_data={"name": "  tier-1   indian tech "})
        )
        self.assertEqual(st_dup, 409)

        st_dup_ren, _, _ = asyncio.run(
            call_asgi(
                app,
                "PATCH",
                f"/api/watchlists/{w2['watchlist_id']}",
                headers=self.headers_a,
                json_data={"name": "TIER-1 INDIAN TECH"},
            )
        )
        self.assertEqual(st_dup_ren, 409)

        # User B CAN use the exact same name ("Tier-1 Indian Tech") privately
        st_b_same, _, _ = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_b, json_data={"name": "Tier-1 Indian Tech"})
        )
        self.assertEqual(st_b_same, 201)

        # Delete watchlist
        st_del, _, _ = asyncio.run(
            call_asgi(app, "DELETE", f"/api/watchlists/{w2['watchlist_id']}", headers=self.headers_a)
        )
        self.assertEqual(st_del, 200)
        st_gone, _, _ = asyncio.run(
            call_asgi(app, "GET", f"/api/watchlists/{w2['watchlist_id']}", headers=self.headers_a)
        )
        self.assertEqual(st_gone, 404)

    @patch("app.services.yahoo_finance.get_technical_ohlcv_history")
    def test_add_remove_multiple_companies_duplicates_validation_no_price_fetches(self, mock_price_fetch):
        _, _, wl = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_a, json_data={"name": "Multi Stock Set"})
        )
        wid = wl["watchlist_id"]

        # Add 1st company (infers .NS & normalizes to TCS.NS)
        st1, _, item1 = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wid}/items",
                headers=self.headers_a,
                json_data={"ticker": "tcs", "market": "NSE", "company_name": "Tata Consultancy Services"},
            )
        )
        self.assertEqual(st1, 201)
        self.assertEqual(item1["ticker"], "TCS.NS")
        self.assertEqual(item1["market"], "NSE")

        # Duplicate prevention even with explicit suffix variant ("TCS.NS")
        st_dup, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wid}/items",
                headers=self.headers_a,
                json_data={"ticker": "TCS.NS", "market": "NSE", "company_name": "Tata Consultancy Services"},
            )
        )
        self.assertEqual(st_dup, 409)

        # Add 2nd & 3rd companies (NSE + NASDAQ) -> supports_comparison becomes True
        st2, _, item2 = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wid}/items",
                headers=self.headers_a,
                json_data={"ticker": "INFY.NS", "company_name": "Infosys Limited"},
            )
        )
        self.assertEqual(st2, 201)
        self.assertEqual(item2["market"], "NSE")

        st3, _, item3 = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wid}/items",
                headers=self.headers_a,
                json_data={"ticker": "aapl", "market": "NASDAQ", "company_name": "Apple Inc."},
            )
        )
        self.assertEqual(st3, 201)
        self.assertEqual(item3["ticker"], "AAPL")

        # Verify watchlist reports 3 items and supports_comparison=True
        _, _, detail = asyncio.run(call_asgi(app, "GET", f"/api/watchlists/{wid}", headers=self.headers_a))
        self.assertEqual(detail["item_count"], 3)
        self.assertTrue(detail["supports_comparison"])

        # Same company CAN be added to a DIFFERENT watchlist of the same user
        _, _, wl2 = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_a, json_data={"name": "US & India"})
        )
        st_wl2, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wl2['watchlist_id']}/items",
                headers=self.headers_a,
                json_data={"ticker": "TCS.NS", "market": "NSE", "company_name": "Tata Consultancy Services"},
            )
        )
        self.assertEqual(st_wl2, 201)

        # Invalid ticker / market / blank company_name inputs rejected 422
        for bad_item in [
            {"ticker": "BAD;DROP", "market": "NSE", "company_name": "Bad"},
            {"ticker": "   ", "market": "NSE", "company_name": "Blank"},
            {"ticker": "RELIANCE.NS", "market": "LSE", "company_name": "Wrong Market"},
            {"ticker": "RELIANCE.NS", "market": "NSE", "company_name": "   "},
        ]:
            st_bad, _, _ = asyncio.run(
                call_asgi(app, "POST", f"/api/watchlists/{wid}/items", headers=self.headers_a, json_data=bad_item)
            )
            self.assertEqual(st_bad, 422, f"Expected 422 for {bad_item}")

        # Remove item
        st_rm, _, _ = asyncio.run(
            call_asgi(app, "DELETE", f"/api/watchlists/{wid}/items/{item2['item_id']}", headers=self.headers_a)
        )
        self.assertEqual(st_rm, 200)
        _, _, detail_after = asyncio.run(call_asgi(app, "GET", f"/api/watchlists/{wid}", headers=self.headers_a))
        self.assertEqual(detail_after["item_count"], 2)

        # Zero price fetches during CRUD
        mock_price_fetch.assert_not_called()

    def test_cross_user_isolation_and_cascade_foreign_keys_and_rollback(self):
        # User A creates watchlist + 2 companies
        _, _, wl_a = asyncio.run(
            call_asgi(app, "POST", "/api/watchlists", headers=self.headers_a, json_data={"name": "Alice Private"})
        )
        wid_a = wl_a["watchlist_id"]
        _, _, item_a = asyncio.run(
            call_asgi(
                app,
                "POST",
                f"/api/watchlists/{wid_a}/items",
                headers=self.headers_a,
                json_data={"ticker": "RELIANCE.NS", "market": "NSE", "company_name": "Reliance Industries"},
            )
        )

        # User B cannot read, rename, delete, add to, or delete items from User A's watchlist
        for method, path, body in [
            ("GET", f"/api/watchlists/{wid_a}", None),
            ("PATCH", f"/api/watchlists/{wid_a}", {"name": "Hijacked"}),
            ("DELETE", f"/api/watchlists/{wid_a}", None),
            ("POST", f"/api/watchlists/{wid_a}/items", {"ticker": "TCS.NS", "market": "NSE", "company_name": "TCS"}),
            ("DELETE", f"/api/watchlists/{wid_a}/items/{item_a['item_id']}", None),
        ]:
            st, _, _ = asyncio.run(call_asgi(app, method, path, headers=self.headers_b, json_data=body))
            self.assertEqual(st, 404, f"Cross-user access leaked on {method} {path}")

        # Verify FK constraint & rollback behavior directly on DB session
        db = self.SessionLocal()
        try:
            # 1. FK violation for nonexistent watchlist_id rolls back cleanly
            orphan = WatchlistItem(
                item_id=uuid.uuid4(),
                watchlist_id=uuid.uuid4(),
                ticker="SBIN.NS",
                market="NSE",
                company_name="SBI",
            )
            db.add(orphan)
            with self.assertRaises(IntegrityError):
                db.commit()
            db.rollback()

            # 2. Explicit transaction rollback leaves committed count untouched
            before_cnt = db.query(UserWatchlist).count()
            db.add(UserWatchlist(watchlist_id=uuid.uuid4(), user_id=self.user_a_id, name="Rolled Back"))
            db.flush()
            db.rollback()
            self.assertEqual(db.query(UserWatchlist).count(), before_cnt)
        finally:
            db.close()

        # Deleting User A's watchlist via API cascades and removes WatchlistItem rows
        st_del, _, _ = asyncio.run(call_asgi(app, "DELETE", f"/api/watchlists/{wid_a}", headers=self.headers_a))
        self.assertEqual(st_del, 200)
        db = self.SessionLocal()
        try:
            self.assertEqual(db.query(WatchlistItem).count(), 0)
        finally:
            db.close()

    def test_legacy_watchlist_endpoints_remain_compatible(self):
        # Legacy POST /watchlist/ & GET /watchlist/ coexist cleanly with /api/watchlists
        st_post, _, created = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/watchlist/?company_name=Infosys&ticker=INFY.NS&market=NSE",
                headers=self.headers_a,
            )
        )
        self.assertEqual(st_post, 201)
        legacy_id = created["watchlist_id"]

        st_get, _, legacy_rows = asyncio.run(call_asgi(app, "GET", "/watchlist/", headers=self.headers_a))
        self.assertEqual(st_get, 200)
        self.assertEqual(len(legacy_rows), 1)
        self.assertEqual(legacy_rows[0]["ticker"], "INFY.NS")

        # Multi-watchlist /api/watchlists remains empty & independent
        _, _, multi_rows = asyncio.run(call_asgi(app, "GET", "/api/watchlists", headers=self.headers_a))
        self.assertEqual(multi_rows, [])

        # Confirm legacy record removal via UUID lookup (legacy router uses str->Postgres UUID coercion)
        db = self.SessionLocal()
        try:
            row = db.query(Watchlist).filter(Watchlist.watchlist_id == uuid.UUID(legacy_id)).first()
            self.assertIsNotNone(row)
            db.delete(row)
            db.commit()
        finally:
            db.close()


if __name__ == "__main__":
    unittest.main()
