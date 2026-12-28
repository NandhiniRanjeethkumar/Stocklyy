"""
test_news_sentiment_api.py
==========================
Task 13.3 — Unit & ASGI Integration Tests for Live News Acquisition,
Official Announcements, Deduplication, Stale-Data Handling, SHA256 FinBERT
Inference Integrity, and Credential-Gated Providers (all external HTTP mocked).
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, patch
import uuid

import jwt

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.core.config import settings
from app.core.database import get_db
from app.main import app
from app.models.user import User
from app.services.news_sentiment.providers import (
    BSEAnnouncementProvider,
    CompanyIRAnnouncementProvider,
    EODHDNewsProvider,
    FinnhubNewsProvider,
    NSEAnnouncementProvider,
    SecEdgarAnnouncementProvider,
    YahooFinanceNewsProvider,
    _PROVIDER_CACHE,
)
from app.services.news_sentiment_service import (
    analyze_news_sentiment,
    deduplicate_news_items,
    run_news_sentiment_agent,
)
from ml.news_sentiment.inference import FinBERTSentimentPredictor, FinBERTIntegrityError, get_finbert_predictor


def _make_jwt(user_id: uuid.UUID) -> str:
    payload = {
        "sub": str(user_id),
        "email": "news_test@example.com",
        "exp": datetime.now(timezone.utc) + timedelta(minutes=30),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


async def _call_asgi(app_instance, method: str, path: str, headers: dict | None = None, json_data: dict | None = None):
    body = json.dumps(json_data).encode("utf-8") if json_data is not None else b""
    h = [(b"host", b"testserver")]
    if headers:
        h.extend([(k.lower().encode("utf-8"), v.encode("utf-8")) for k, v in headers.items()])
    if json_data is not None:
        h.append((b"content-type", b"application/json"))

    status_code = None
    body_chunks = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            body_chunks.append(message.get("body", b""))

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
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app_instance(scope, receive, send)
    raw = b"".join(body_chunks).decode("utf-8")
    return status_code, json.loads(raw) if raw else None


class _FakeResponse:
    def __init__(self, status_code=200, json_data=None, text_data="", headers=None):
        self.status_code = status_code
        self._json = json_data
        self.text = text_data
        self.headers = headers or {"Content-Type": "application/json"}
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._json

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


class TestNewsSentimentLiveBackend(unittest.TestCase):
    def setUp(self):
        with _PROVIDER_CACHE._lock:
            _PROVIDER_CACHE._store.clear()
        self.test_user_id = uuid.uuid4()
        self.test_user = User(
            user_id=self.test_user_id,
            full_name="News Verifier",
            email="news_test@example.com",
        )
        self.token = _make_jwt(self.test_user_id)

    def tearDown(self):
        app.dependency_overrides.clear()

    def _override_db(self):
        fake_db = MagicMock()
        fake_db.query.return_value.filter.return_value.first.return_value = self.test_user

        def _gen():
            yield fake_db

        app.dependency_overrides[get_db] = _gen

    def test_01_finbert_sha256_integrity_and_inference(self):
        predictor = get_finbert_predictor()
        meta = predictor.get_model_metadata()
        self.assertEqual(meta["model_version"], "news-sentiment-v1.0")
        self.assertEqual(meta["license"], "Apache-2.0")

        preds = predictor.predict_batch([
            "Apple Q4 revenue beats estimates by +7% on strong services growth.",
            "Company announces plant shutdown and sharp guidance cut.",
            "Board of directors scheduled annual general meeting on July 12.",
        ])
        self.assertEqual(len(preds), 3)
        self.assertEqual(preds[0]["label"], "POSITIVE")
        self.assertEqual(preds[1]["label"], "NEGATIVE")
        self.assertEqual(preds[2]["label"], "NEUTRAL")
        for p in preds:
            self.assertGreater(p["confidence"], 0.5)
            self.assertAlmostEqual(sum(p["probabilities"].values()), 1.0, places=4)

        with patch("ml.news_sentiment.inference._sha256_file", return_value="0" * 64):
            with self.assertRaises(FinBERTIntegrityError):
                predictor.verify_artifacts_sha256()

    def test_02_providers_handle_stale_bot_gate_and_missing_credentials(self):
        old_dt = (datetime.now(timezone.utc) - timedelta(days=120)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with patch("app.services.news_sentiment.providers.yf.Ticker") as mock_yf:
            mock_yf.return_value.news = [
                {
                    "id": "stale-1",
                    "content": {
                        "title": "Old news outside 30-day window",
                        "summary": "Archived update",
                        "pubDate": old_dt,
                        "provider": {"displayName": "Yahoo Finance"},
                        "canonicalUrl": {"url": "https://finance.yahoo.com/old"},
                    },
                }
            ]
            yf_res = YahooFinanceNewsProvider().fetch(
                normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.", window_days=30
            )
        self.assertEqual(yf_res["status"], "STALE")
        self.assertEqual(yf_res["items"], [])

        # NSE 403 bot-gate reported cleanly without inventing data
        with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(status_code=403, text_data="Blocked", headers={"Content-Type": "text/html"})):
            nse_res = NSEAnnouncementProvider().fetch(
                normalized_symbol="RELIANCE.NS", market="NSE", company_name="Reliance", window_days=30
            )
        self.assertEqual(nse_res["status"], "UNAVAILABLE")
        self.assertIn("403", nse_res["status_detail"])

        # Finnhub & EODHD without env keys report CREDENTIALS_REQUIRED explicitly
        with patch.dict(os.environ, {"FINNHUB_API_KEY": "", "EODHD_API_KEY": ""}, clear=False):
            fh_res = FinnhubNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
            eo_res = EODHDNewsProvider().fetch(normalized_symbol="RELIANCE.NS", market="NSE", company_name="Reliance")
        self.assertEqual(fh_res["status"], "CREDENTIALS_REQUIRED")
        self.assertEqual(eo_res["status"], "CREDENTIALS_REQUIRED")

        # SecEdgar skips domestic NSE stock cleanly as NOT_APPLICABLE
        sec_nse = SecEdgarAnnouncementProvider().fetch(normalized_symbol="TCS.NS", market="NSE", company_name="TCS")
        self.assertEqual(sec_nse["status"], "NOT_APPLICABLE")

    def test_03_mocked_sec_bse_ir_finnhub_eodhd_and_deduplication(self):
        recent_iso = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
        recent_date = (datetime.now(timezone.utc) - timedelta(days=1)).strftime("%Y-%m-%d")
        recent_epoch = int((datetime.now(timezone.utc) - timedelta(hours=4)).timestamp())
        recent_rfc = (datetime.now(timezone.utc) - timedelta(hours=3)).strftime("%a, %d %b %Y %H:%M:%S +0000")

        # Mocked SEC EDGAR
        def fake_sec_get(url, **kwargs):
            if "company_tickers.json" in url:
                return _FakeResponse(200, {"0": {"cik_str": 320193, "ticker": "AAPL", "title": "Apple Inc."}})
            return _FakeResponse(200, {
                "filings": {
                    "recent": {
                        "form": ["8-K"],
                        "filingDate": [recent_date],
                        "acceptanceDateTime": [recent_iso],
                        "accessionNumber": ["0000320193-26-000101"],
                        "primaryDocument": ["aapl8k.htm"],
                        "primaryDocDescription": ["EARNINGS RELEASE"],
                        "items": ["2.02,9.01"],
                    }
                }
            })

        with patch("app.services.news_sentiment.providers._http_get_with_retry", side_effect=fake_sec_get):
            sec_res = SecEdgarAnnouncementProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.", window_days=30)
        self.assertEqual(sec_res["status"], "AVAILABLE")
        self.assertEqual(sec_res["item_count"], 1)
        self.assertIn("Item 2.02: Results of Operations and Financial Condition", sec_res["items"][0]["raw_text"])

        # Mocked BSE search + announcements
        def fake_bse_get(url, **kwargs):
            if "PeerSmartSearch" in url:
                return _FakeResponse(200, text_data="<ul><li ng-click=\"liclick('500325','RELIANCE INDUSTRIES LTD')\"><a><span>RELIANCE   INE002A01018   500325</span></a></li></ul>", headers={"Content-Type": "text/html"})
            return _FakeResponse(200, json_data={
                "Table": [{
                    "NEWSID": "bse-1",
                    "NEWSSUB": "Reliance Retail reports record quarterly expansion",
                    "HEADLINE": "Disclosure under Regulation 30 submitted cleanly.",
                    "DT_TM": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"),
                    "ATTACHMENTNAME": "doc1.pdf",
                    "CATEGORYNAME": "Company Update",
                    "SUBCATNAME": "Press Release",
                    "SLONGNAME": "Reliance Industries Limited",
                }]
            })

        with patch("app.services.news_sentiment.providers._http_get_with_retry", side_effect=fake_bse_get):
            bse_res = BSEAnnouncementProvider().fetch(normalized_symbol="RELIANCE.NS", market="NSE", company_name="Reliance", window_days=30)
        self.assertEqual(bse_res["status"], "AVAILABLE")
        self.assertEqual(bse_res["items"][0]["metadata"]["scrip_cd"], "500325")

        # Mocked Official Company IR RSS
        rss_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
        <rss version="2.0"><channel><title>IR</title>
        <item><title>Apple expands US supply chain investments</title><link>https://www.apple.com/news/1</link><description>Strong multi-year manufacturing commitment.</description><pubDate>{recent_rfc}</pubDate></item>
        </channel></rss>"""
        with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(200, text_data=rss_xml, headers={"Content-Type": "application/rss+xml"})):
            ir_res = CompanyIRAnnouncementProvider().fetch(
                normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.", ir_feed_url="https://www.apple.com/newsroom/rss-feed.rss", window_days=30
            )
        self.assertEqual(ir_res["status"], "AVAILABLE")
        self.assertEqual(ir_res["item_count"], 1)

        # Mocked Finnhub & EODHD with API keys enabled
        with patch.dict(os.environ, {"FINNHUB_API_KEY": "demo-fh", "EODHD_API_KEY": "demo-eo"}, clear=False):
            with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(200, json_data=[{"id": 9, "headline": "Apple expands US supply chain investments", "summary": "Same story syndicated", "datetime": recent_epoch, "url": "https://finnhub.io/news/9", "source": "Reuters"}])):
                fh_res = FinnhubNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
            with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(200, json_data=[{"title": "Apple Services Revenue Hits All-Time High", "content": "Services surged 16% YoY.", "date": recent_iso, "link": "https://eodhd.com/news/1", "tags": ["AAPL"]}])):
                eo_res = EODHDNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
        self.assertEqual(fh_res["status"], "AVAILABLE")
        self.assertEqual(eo_res["status"], "AVAILABLE")

        # Cross-source deduplication preserves official IR over syndicated Finnhub duplicate
        combined = sec_res["items"] + ir_res["items"] + fh_res["items"] + eo_res["items"]
        deduped, removed = deduplicate_news_items(combined)
        self.assertEqual(removed, 1)
        self.assertEqual(len(deduped), 3)
        ir_entry = next(x for x in deduped if "supply chain" in x["title"])
        self.assertEqual(ir_entry["source_id"], "company_ir")
        self.assertIn("finnhub_company_news", ir_entry["also_seen_in"])

    def test_04_fastapi_endpoints_auth_and_end_to_end_pipeline(self):
        # Unauthenticated rejected 401
        st_unauth, _ = asyncio.run(_call_asgi(app, "POST", "/api/news-sentiment/analyze", json_data={"symbol": "AAPL", "market": "NASDAQ"}))
        self.assertEqual(st_unauth, 401)

        self._override_db()
        st_prov, body_prov = asyncio.run(_call_asgi(app, "GET", "/api/news-sentiment/providers", headers={"Authorization": f"Bearer {self.token}"}))
        self.assertEqual(st_prov, 200)
        self.assertEqual(len(body_prov["providers"]), 7)

        recent_iso = (datetime.now(timezone.utc) - timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
        with patch("app.services.news_sentiment_service._resolve_company_metadata", return_value=("Apple Inc.", None)):
            with patch("app.services.news_sentiment.providers.YahooFinanceNewsProvider.fetch", return_value={
                "provider_id": "yahoo_finance_news", "provider_name": "Yahoo", "source_kind": "news",
                "permission_tier": "research_non_commercial", "license_note": "ToS", "status": "AVAILABLE",
                "status_detail": "OK", "item_count": 2, "cached": False,
                "items": [
                    {
                        "item_id": "y1", "ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.",
                        "source_id": "yahoo_finance_news", "source_name": "Yahoo Finance", "source_type": "news",
                        "publisher": "Yahoo", "title": "Apple beats earnings estimates with record margins",
                        "raw_text": "Apple beats earnings estimates with record margins.", "url": "https://yhoo.it/1",
                        "published_at_utc": recent_iso, "retrieved_at_utc": recent_iso, "permission_tier": "research_non_commercial", "metadata": {},
                    },
                    {
                        "item_id": "y2", "ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.",
                        "source_id": "yahoo_finance_news", "source_name": "Yahoo Finance", "source_type": "news",
                        "publisher": "Yahoo", "title": "Apple faces supply chain headwinds and margin pressure",
                        "raw_text": "Apple faces supply chain headwinds and margin pressure.", "url": "https://yhoo.it/2",
                        "published_at_utc": recent_iso, "retrieved_at_utc": recent_iso, "permission_tier": "research_non_commercial", "metadata": {},
                    },
                ],
            }):
                with patch("app.services.news_sentiment.providers.SecEdgarAnnouncementProvider.fetch", return_value={
                    "provider_id": "sec_edgar", "provider_name": "SEC EDGAR", "source_kind": "official_announcement",
                    "permission_tier": "public_domain", "license_note": "Public Domain", "status": "AVAILABLE",
                    "status_detail": "OK", "item_count": 1, "cached": False,
                    "items": [{
                        "item_id": "s1", "ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.",
                        "source_id": "sec_edgar", "source_name": "SEC EDGAR", "source_type": "official_announcement",
                        "publisher": "SEC", "title": "Apple Inc. filed Form 8-K",
                        "raw_text": "Apple Inc. filed Form 8-K. Items disclosed: Item 2.02: Results of Operations",
                        "url": "https://www.sec.gov/Archives/edgar/1", "published_at_utc": recent_iso,
                        "retrieved_at_utc": recent_iso, "permission_tier": "public_domain", "metadata": {"form": "8-K"},
                    }],
                }):
                    with patch.dict(os.environ, {"FINNHUB_API_KEY": "", "EODHD_API_KEY": ""}, clear=False):
                        st_ok, body_ok = asyncio.run(_call_asgi(
                            app,
                            "POST",
                            "/api/news-sentiment/analyze",
                            headers={"Authorization": f"Bearer {self.token}"},
                            json_data={"symbol": "AAPL", "market": "NASDAQ", "window_days": 30, "include_ir_discovery": False},
                        ))

        self.assertEqual(st_ok, 200)
        self.assertTrue(body_ok["success"])
        self.assertEqual(body_ok["sentiment_status"], "AVAILABLE")
        self.assertEqual(body_ok["metadata"]["classified_items_count"], 3)
        self.assertEqual(body_ok["summary"]["news"]["count"], 2)
        self.assertEqual(body_ok["summary"]["official_announcements"]["count"], 1)
        for item in body_ok["items"]:
            self.assertIn(item["sentiment"]["label"], ("POSITIVE", "NEGATIVE", "NEUTRAL"))
            self.assertGreater(item["sentiment"]["confidence"], 0.0)
            self.assertTrue(item["raw_text"])

        # Unavailable fallback (zero invented items)
        with patch("app.services.news_sentiment_service._resolve_company_metadata", return_value=("EmptyCo", None)):
            with patch("app.services.news_sentiment.providers.YahooFinanceNewsProvider.fetch", return_value={"provider_id": "yahoo_finance_news", "provider_name": "Yahoo", "source_kind": "news", "permission_tier": "research_non_commercial", "license_note": "ToS", "status": "EMPTY", "status_detail": "Empty", "item_count": 0, "cached": False, "items": []}):
                with patch("app.services.news_sentiment.providers.SecEdgarAnnouncementProvider.fetch", return_value={"provider_id": "sec_edgar", "provider_name": "SEC", "source_kind": "official_announcement", "permission_tier": "public_domain", "license_note": "PD", "status": "EMPTY", "status_detail": "Empty", "item_count": 0, "cached": False, "items": []}):
                    st_empty, body_empty = asyncio.run(_call_asgi(
                        app,
                        "POST",
                        "/api/news-sentiment/analyze",
                        headers={"Authorization": f"Bearer {self.token}"},
                        json_data={"symbol": "AAPL", "market": "NASDAQ", "window_days": 30, "include_ir_discovery": False},
                    ))
        self.assertEqual(st_empty, 200)
        self.assertEqual(body_empty["sentiment_status"], "UNAVAILABLE")
        self.assertEqual(body_empty["items"], [])

    def test_05_inference_consistency_and_artifact_tamper_detection(self):
        texts = [
            "Operating margin expanded 180 bps YoY with strong free cash flow generation.",
            "Regulatory investigation triggered trading halt and downward revenue revision.",
            "Company filed quarterly compliance report with no material changes.",
        ]
        p1 = get_finbert_predictor()
        r1 = p1.predict_batch(texts)
        r2 = p1.predict_batch(texts)
        self.assertEqual(r1, r2)

        fresh = FinBERTSentimentPredictor()
        r_fresh = fresh.predict_batch(texts)
        self.assertEqual(r1, r_fresh)
        self.assertEqual(fresh.get_model_metadata()["num_verified_files"], 7)
        self.assertTrue(fresh.get_model_metadata()["sha256_verified"])

    def test_06_rate_limits_error_dicts_generic_nse_dedup_and_partial_failures(self):
        # HTTP 429 rate-limit reporting across BSE, Finnhub, EODHD without fabrication
        with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(status_code=429, text_data="Too Many Requests")):
            bse_429 = BSEAnnouncementProvider().fetch(normalized_symbol="RELIANCE.NS", market="NSE", company_name="Reliance")
            with patch.dict(os.environ, {"FINNHUB_API_KEY": "k", "EODHD_API_KEY": "k"}, clear=False):
                fh_429 = FinnhubNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
                eo_429 = EODHDNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
        self.assertEqual(bse_429["status"], "RATE_LIMITED")
        self.assertEqual(fh_429["status"], "RATE_LIMITED")
        self.assertEqual(eo_429["status"], "RATE_LIMITED")

        # Non-list Finnhub/EODHD HTTP 200 error dict must NOT crash or poison cache
        with patch.dict(os.environ, {"FINNHUB_API_KEY": "k", "EODHD_API_KEY": "k"}, clear=False):
            with patch("app.services.news_sentiment.providers._http_get_with_retry", return_value=_FakeResponse(200, json_data={"error": "Access restricted"})):
                fh_err = FinnhubNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
                eo_err = EODHDNewsProvider().fetch(normalized_symbol="AAPL", market="NASDAQ", company_name="Apple Inc.")
        self.assertEqual(fh_err["status"], "UNAVAILABLE")
        self.assertEqual(eo_err["status"], "UNAVAILABLE")

        # Distinct NSE "Updates" announcements with different bodies/URLs must NOT wrongly collapse
        recent_iso = (datetime.now(timezone.utc) - timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M:%SZ")
        nse_items = [
            {
                "item_id": "n1", "ticker": "RELIANCE.NS", "market": "NSE", "company_name": "Reliance",
                "source_id": "nse_announcements", "source_name": "NSE", "source_type": "official_announcement",
                "publisher": "NSE", "title": "Updates", "raw_text": "Updates. Change in Registrar and Transfer Agent office address.",
                "url": "https://nsearchives.nseindia.com/corporate/rta.pdf", "published_at_utc": recent_iso,
                "retrieved_at_utc": recent_iso, "permission_tier": "exchange_commercial_license_required", "metadata": {},
            },
            {
                "item_id": "n2", "ticker": "RELIANCE.NS", "market": "NSE", "company_name": "Reliance",
                "source_id": "nse_announcements", "source_name": "NSE", "source_type": "official_announcement",
                "publisher": "NSE", "title": "Updates", "raw_text": "Updates. Commissioning of new solar gigafactory line.",
                "url": "https://nsearchives.nseindia.com/corporate/solar.pdf", "published_at_utc": recent_iso,
                "retrieved_at_utc": recent_iso, "permission_tier": "exchange_commercial_license_required", "metadata": {},
            },
        ]
        dedup_nse, removed_nse = deduplicate_news_items(nse_items)
        self.assertEqual(removed_nse, 0)
        self.assertEqual(len(dedup_nse), 2)

        # Partial provider crash isolation + orchestrator entry point (`include_items=False`)
        with patch("app.services.news_sentiment_service._resolve_company_metadata", return_value=("Apple Inc.", None)):
            with patch("app.services.news_sentiment.providers.YahooFinanceNewsProvider.fetch", side_effect=RuntimeError("boom")):
                with patch("app.services.news_sentiment.providers.SecEdgarAnnouncementProvider.fetch", return_value={
                    "provider_id": "sec_edgar", "provider_name": "SEC EDGAR", "source_kind": "official_announcement",
                    "permission_tier": "public_domain", "license_note": "PD", "status": "AVAILABLE",
                    "status_detail": "OK", "item_count": 1, "cached": False,
                    "items": [{
                        "item_id": "s2", "ticker": "AAPL", "market": "NASDAQ", "company_name": "Apple Inc.",
                        "source_id": "sec_edgar", "source_name": "SEC EDGAR", "source_type": "official_announcement",
                        "publisher": "SEC", "title": "Apple Inc. filed Form 8-K",
                        "raw_text": "Apple Inc. filed Form 8-K with positive quarterly sales beat.",
                        "url": "https://www.sec.gov/Archives/edgar/2", "published_at_utc": recent_iso,
                        "retrieved_at_utc": recent_iso, "permission_tier": "public_domain", "metadata": {},
                    }],
                }):
                    orch_out = run_news_sentiment_agent(symbol="AAPL", market="NASDAQ", include_ir_discovery=False, include_items=False)

        self.assertTrue(orch_out["success"])
        self.assertEqual(orch_out["sentiment_status"], "AVAILABLE")
        self.assertEqual(orch_out["summary"]["overall"]["count"], 1)
        self.assertEqual(orch_out["items"], [])
        self.assertIn("public_domain", orch_out["metadata"]["permission_tiers_present"])
        self.assertFalse(orch_out["metadata"]["has_commercial_license_restrictions"])
        statuses = {p["provider_id"]: p["status"] for p in orch_out["provider_statuses"]}
        self.assertEqual(statuses["yahoo_finance_news"], "ERROR")
        self.assertEqual(statuses["sec_edgar"], "AVAILABLE")

    def test_07_router_unexpected_exception_boundary_returns_500_json(self):
        self._override_db()
        with patch("app.routers.news_sentiment.analyze_news_sentiment", side_effect=RuntimeError("unexpected crash")):
            st, body = asyncio.run(_call_asgi(
                app,
                "POST",
                "/api/news-sentiment/analyze",
                headers={"Authorization": f"Bearer {self.token}"},
                json_data={"symbol": "AAPL", "market": "NASDAQ"},
            ))
        self.assertEqual(st, 500)
        self.assertFalse(body["success"])
        self.assertEqual(body["error_code"], "INTERNAL_ERROR")
        self.assertNotIn("unexpected crash", body["error"])


if __name__ == "__main__":
    unittest.main()
