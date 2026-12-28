import asyncio
from datetime import datetime, timedelta, timezone
import os
from pathlib import Path
import sys
import unittest
from unittest.mock import MagicMock, patch
import uuid

import jwt

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "unit-test-secret-key-at-least-32-bytes")
os.environ.setdefault("GOOGLE_CLIENT_ID", "unit-test-google-client-id")

from fastapi import FastAPI

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.research_report import ResearchReport
from app.models.research_task import ResearchTask
from app.routers import research as research_router


SAMPLE_MARKDOWN = """# Unified Stock Research Report: Reliance Industries Limited (RELIANCE.NS, NSE)

- **Generated UTC:** 2026-12-23T08:00:00Z
- **[Retrieved Factual Data]** Sector: Energy
- **[Calculated Metrics]** ROE: 8.93%
- **[AI-Generated / Model Interpretations]** Trend: MIXED

## 9. Supporting Sources & Timestamps
- [Reliance Headline](https://example.com/news/reliance-margins) — Example Wire (Published: 2026-12-22T09:30:00Z)

## 10. Missing Data, Limitations & Uncertainty
- risk_analysis: 52w drawdown unavailable with 247 bars.
"""


async def _call_asgi(app_instance, method: str, path: str, headers: dict | None = None):
    h = [(b"host", b"testserver")]
    if headers:
        h.extend([(k.lower().encode("utf-8"), v.encode("utf-8")) for k, v in headers.items()])

    status_code = None
    resp_headers: dict[str, str] = {}
    chunks: list[bytes] = []

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
            for k, v in message.get("headers", []):
                resp_headers[k.decode("latin-1").lower()] = v.decode("latin-1")
        elif message["type"] == "http.response.body":
            chunks.append(message.get("body", b""))

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": b"",
        "headers": h,
    }
    await app_instance(scope, receive, send)
    return status_code, resp_headers, b"".join(chunks).decode("utf-8")


class _FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


class TestReportMarkdownEndpoint(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(research_router.router, prefix="/research")
        self.owner_id = uuid.uuid4()
        self.other_id = uuid.uuid4()
        self.task_id = uuid.uuid4()

        self.owner_user = MagicMock()
        self.owner_user.user_id = self.owner_id

    def _override_deps(self, task_obj, report_obj, user_obj=None):
        def _fake_db():
            db = MagicMock()

            def _query(model):
                if model is ResearchTask:
                    return _FakeQuery(task_obj)
                if model is ResearchReport:
                    return _FakeQuery(report_obj)
                return _FakeQuery(None)

            db.query.side_effect = _query
            yield db

        self.app.dependency_overrides[get_db] = _fake_db
        if user_obj is not None:
            self.app.dependency_overrides[get_current_user] = lambda: user_obj
        else:
            self.app.dependency_overrides.pop(get_current_user, None)

    def _make_task(self, *, status="COMPLETED", ticker="RELIANCE.NS", user_id=None):
        task = MagicMock()
        task.task_id = self.task_id
        task.user_id = user_id or self.owner_id
        task.ticker = ticker
        task.status = status
        return task

    def _make_report(self):
        rep = MagicMock()
        rep.report_id = uuid.uuid4()
        rep.task_id = self.task_id
        rep.report_content = SAMPLE_MARKDOWN
        rep.summary = "Summary text"
        rep.limitations = "risk_analysis: 52w drawdown unavailable."
        rep.created_at = datetime.now(timezone.utc)
        return rep

    def test_download_markdown_success_preserves_content_and_headers(self):
        task = self._make_task(status="COMPLETED", ticker="RELIANCE.NS")
        report = self._make_report()
        self._override_deps(task, report, self.owner_user)

        with patch("app.services.report_generator_service.generate_markdown_research_report") as mock_gen:
            status_code, headers, body = asyncio.run(
                _call_asgi(self.app, "GET", f"/research/{self.task_id}/report/markdown")
            )
            mock_gen.assert_not_called()

        self.assertEqual(status_code, 200)
        self.assertIn("text/markdown", headers.get("content-type", ""))
        disposition = headers.get("content-disposition", "")
        self.assertIn("attachment", disposition)
        self.assertIn("RELIANCE.NS_research_report_", disposition)
        self.assertIn(str(self.task_id)[:8], disposition)
        self.assertTrue(disposition.endswith('.md"'))

        self.assertEqual(body, SAMPLE_MARKDOWN)
        self.assertIn("https://example.com/news/reliance-margins", body)
        self.assertIn("[Retrieved Factual Data]", body)
        self.assertIn("[Calculated Metrics]", body)
        self.assertIn("[AI-Generated / Model Interpretations]", body)
        self.assertIn("2026-12-23T08:00:00Z", body)

    def test_download_markdown_requires_authentication(self):
        task = self._make_task(status="COMPLETED")
        report = self._make_report()
        self._override_deps(task, report, user_obj=None)

        status_code, _, body = asyncio.run(
            _call_asgi(self.app, "GET", f"/research/{self.task_id}/report/markdown")
        )
        self.assertEqual(status_code, 401)
        self.assertNotIn("RELIANCE.NS", body)

    def test_download_markdown_nonexistent_or_other_user_task_returns_404(self):
        # Task query filtered by user_id returns None for both nonexistent & another user's task
        self._override_deps(None, None, self.owner_user)
        status_code, _, body = asyncio.run(
            _call_asgi(self.app, "GET", f"/research/{uuid.uuid4()}/report/markdown")
        )
        self.assertEqual(status_code, 404)
        self.assertIn("Research task not found", body)

    def test_download_markdown_pending_and_failed_tasks_return_409(self):
        for st in ("PENDING", "PROCESSING", "FAILED"):
            task = self._make_task(status=st)
            self._override_deps(task, None, self.owner_user)
            status_code, _, body = asyncio.run(
                _call_asgi(self.app, "GET", f"/research/{self.task_id}/report/markdown")
            )
            self.assertEqual(status_code, 409, f"Expected 409 for status={st}")
            self.assertIn("not completed yet", body)

    def test_existing_json_report_endpoint_remains_unaffected(self):
        task = self._make_task(status="COMPLETED")
        report = self._make_report()
        self._override_deps(task, report, self.owner_user)

        status_code, headers, body = asyncio.run(
            _call_asgi(self.app, "GET", f"/research/{self.task_id}/report")
        )
        self.assertEqual(status_code, 200)
        self.assertIn("application/json", headers.get("content-type", ""))
        self.assertIn('"report_content"', body)


if __name__ == "__main__":
    unittest.main()
