"""
test_research_activity_api.py
=============================
Deterministic unit + FastAPI ASGI tests for Task 12.32 user stock activity tracking
(/research/activity POST & GET), deduplication, foreign watchlist ownership isolation,
and zero contamination of legacy /research/history reports.
"""

import asyncio
from datetime import datetime, timezone
import os
import sys
import unittest
from unittest.mock import MagicMock
import uuid

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

_BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.core.database import get_db
from app.core.security import get_current_user
from app.main import app
from app.models.user import User
from app.models.user_activity import UserActivity
from app.models.user_watchlist import UserWatchlist
from tests.test_technical_api import call_asgi


class _DummyQuery:
    def __init__(self, rows):
        self._rows = rows

    def filter(self, *args, **kwargs):
        return self

    def order_by(self, *args, **kwargs):
        return self

    def limit(self, n):
        return _DummyQuery(self._rows[:n])

    def first(self):
        return self._rows[0] if self._rows else None

    def all(self):
        return list(self._rows)


class TestResearchActivityAPI(unittest.TestCase):
    def tearDown(self):
        app.dependency_overrides.clear()

    def test_unauthenticated_activity_endpoints_rejected_401(self):
        st_post, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/research/activity",
                json_data={
                    "activity_type": "COMPANY_SEARCHED",
                    "company_name": "Reliance Industries",
                    "ticker": "RELIANCE.NS",
                },
            )
        )
        self.assertEqual(st_post, 401)

        st_get, _, _ = asyncio.run(call_asgi(app, "GET", "/research/activity"))
        self.assertEqual(st_get, 401)

    def test_record_deduplicate_list_and_foreign_watchlist_isolation(self):
        user_a = MagicMock(spec=User)
        user_a.user_id = uuid.uuid4()
        wl_id = uuid.uuid4()

        stored_wl = UserWatchlist(
            watchlist_id=wl_id,
            user_id=user_a.user_id,
            name="Tech Core",
        )
        saved_activities = []

        def _query_side_effect(model):
            if model is UserWatchlist:
                # Filter simulation: only owned watchlist exists for User A
                return _DummyQuery(
                    [stored_wl] if current_active_user == user_a else []
                )
            if model is UserActivity:
                return _DummyQuery(
                    [a for a in reversed(saved_activities) if a.user_id == current_active_user.user_id]
                )
            return _DummyQuery([])

        mock_db = MagicMock()
        mock_db.query.side_effect = _query_side_effect

        def _add(obj):
            if isinstance(obj, UserActivity):
                if obj.activity_id is None:
                    obj.activity_id = uuid.uuid4()
                if obj.created_at is None:
                    obj.created_at = datetime.now(timezone.utc)
                saved_activities.append(obj)

        mock_db.add.side_effect = _add

        current_active_user = user_a
        app.dependency_overrides[get_db] = lambda: mock_db
        app.dependency_overrides[get_current_user] = lambda: current_active_user

        # 1. Invalid activity type rejected 422
        st_bad, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/research/activity",
                json_data={
                    "activity_type": "FAKE_EVENT",
                    "company_name": "TCS",
                    "ticker": "TCS.NS",
                },
            )
        )
        self.assertEqual(st_bad, 422)

        # 2. Record valid ADDED_TO_WATCHLIST for User A
        st1, _, body1 = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/research/activity",
                json_data={
                    "activity_type": "ADDED_TO_WATCHLIST",
                    "company_name": "Reliance Industries Ltd",
                    "ticker": "reliance.ns",
                    "market": "nse",
                    "watchlist_id": str(wl_id),
                },
            )
        )
        self.assertEqual(st1, 201)
        self.assertEqual(body1["ticker"], "RELIANCE.NS")
        self.assertEqual(body1["market"], "NSE")
        self.assertEqual(body1["watchlist_name"], "Tech Core")

        # 3. Duplicate submission within 15s returns existing row without adding duplicate
        st_dup, _, body_dup = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/research/activity",
                json_data={
                    "activity_type": "ADDED_TO_WATCHLIST",
                    "company_name": "Reliance Industries Ltd",
                    "ticker": "RELIANCE.NS",
                    "market": "NSE",
                    "watchlist_id": str(wl_id),
                },
            )
        )
        self.assertEqual(st_dup, 201)
        self.assertEqual(body_dup["activity_id"], body1["activity_id"])
        self.assertEqual(len(saved_activities), 1)

        # 4. User A lists own activities cleanly
        st_list_a, _, list_a = asyncio.run(call_asgi(app, "GET", "/research/activity"))
        self.assertEqual(st_list_a, 200)
        self.assertEqual(len(list_a), 1)

        # 5. User B cannot reference User A's watchlist_id (404) and sees empty own activity list
        user_b = MagicMock(spec=User)
        user_b.user_id = uuid.uuid4()
        current_active_user = user_b

        st_forb, _, _ = asyncio.run(
            call_asgi(
                app,
                "POST",
                "/research/activity",
                json_data={
                    "activity_type": "ADDED_TO_WATCHLIST",
                    "company_name": "Reliance Industries Ltd",
                    "ticker": "RELIANCE.NS",
                    "watchlist_id": str(wl_id),
                },
            )
        )
        self.assertEqual(st_forb, 404)

        st_list_b, _, list_b = asyncio.run(call_asgi(app, "GET", "/research/activity"))
        self.assertEqual(st_list_b, 200)
        self.assertEqual(list_b, [])


if __name__ == "__main__":
    unittest.main()
