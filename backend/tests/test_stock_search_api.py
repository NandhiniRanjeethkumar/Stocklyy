import asyncio
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("DATABASE_URL", "postgresql://test_user:test_pass@localhost:5432/test_db")
os.environ.setdefault("JWT_SECRET_KEY", "test_jwt_secret_key_antigravity_123456789012")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id-12345")

from app.main import app


async def call_asgi_get(app_instance, path: str, query_string: bytes = b""):
    status_code = None
    body_chunks = []
    sent = False

    async def receive():
        nonlocal sent
        if not sent:
            sent = True
            return {"type": "http.request", "body": b"", "more_body": False}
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
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("utf-8"),
        "query_string": query_string,
        "headers": [(b"host", b"testserver")],
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }
    await app_instance(scope, receive, send)
    raw = b"".join(body_chunks).decode("utf-8")
    return status_code, json.loads(raw) if raw else None


class TestStockSearchAPI(unittest.TestCase):
    def test_search_normalizes_nse_bse_nasdaq_nyse_and_filters_non_equities(self):
        mock_quotes = [
            {
                "symbol": "TCS.NS",
                "typeDisp": "Equity",
                "exchDisp": "NSE",
                "exchange": "NSI",
                "longname": "Tata Consultancy Services Limited",
                "sector": "Technology",
            },
            {
                "symbol": "TCS",
                "typeDisp": "Equity",
                "exchDisp": "Bombay",
                "exchange": "BOM",
                "shortname": "Tata Consultancy Services Ltd.",
            },
            {
                "symbol": "INFY",
                "typeDisp": "Equity",
                "exchDisp": "NYSE",
                "exchange": "NYQ",
                "longname": "Infosys Limited",
            },
            {
                "symbol": "AAPL",
                "typeDisp": "Equity",
                "exchDisp": "NASDAQ",
                "exchange": "NGM",
                "longname": "Apple Inc.",
            },
            {
                "symbol": "INFY270115P00015000",
                "typeDisp": "Option",
                "exchDisp": "OPR",
                "exchange": "OPR",
                "shortname": "Option contract",
            },
            {
                "symbol": "TCS.TO",
                "typeDisp": "Equity",
                "exchDisp": "Toronto",
                "exchange": "TOR",
                "shortname": "Foreign unsupported exchange",
            },
        ]

        with patch("app.services.stock_search.yf.Search", return_value=SimpleNamespace(quotes=mock_quotes)):
            status_code, body = asyncio.run(call_asgi_get(app, "/stocks/search", b"query=TCS"))

        self.assertEqual(status_code, 200)
        self.assertTrue(body["success"])
        self.assertEqual(body["total_results"], 4)
        tickers = [(item["ticker"], item["market"], item["company_name"]) for item in body["results"]]
        self.assertIn(("TCS.NS", "NSE", "Tata Consultancy Services Limited"), tickers)
        self.assertIn(("TCS.BO", "BSE", "Tata Consultancy Services Ltd."), tickers)
        self.assertIn(("INFY", "NYSE", "Infosys Limited"), tickers)
        self.assertIn(("AAPL", "NASDAQ", "Apple Inc."), tickers)

    def test_search_rejects_short_whitespace_query_and_handles_provider_failure(self):
        short_status, short_body = asyncio.run(call_asgi_get(app, "/stocks/search", b"query=%20T"))
        self.assertEqual(short_status, 400)
        self.assertIn("2 non-whitespace", short_body["detail"])

        one_char_status, _ = asyncio.run(call_asgi_get(app, "/stocks/search", b"query=T"))
        self.assertEqual(one_char_status, 422)

        with patch("app.services.stock_search.yf.Search", side_effect=RuntimeError("Yahoo Search rate limited")):
            with patch("app.services.stock_search.time.sleep", return_value=None):
                fail_status, fail_body = asyncio.run(call_asgi_get(app, "/stocks/search", b"query=RELIANCE"))
        self.assertEqual(fail_status, 502)
        self.assertIn("Yahoo Search rate limited", fail_body["detail"])


if __name__ == "__main__":
    unittest.main()
