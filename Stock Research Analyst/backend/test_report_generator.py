"""
Module 8 Verification Suite: AI-Powered Research Report Generation & PDF/Markdown Export
Verifies:
1. Full 4-checkbox structured report generation on live equity (`AAPL`):
   - Company overview, Fundamental, Technical, News & Sentiment, Risk Assessment
   - Conflicting findings, Supporting source links & timestamps, Data limitations & uncertainty
   - Strict separation of Factual Data, Calculated Metrics, and AI Interpretations
2. Selective checkboxes (`include_fundamental=True, include_technical=False, include_news=False, include_risk=True`) on `RELIANCE.NS`.
3. Rejects empty selection (all 4 checkboxes unchecked -> HTTP 400).
4. Styled ReportLab PDF export for both structured report JSON and Markdown fallback (`%PDF-1.`).
"""
import asyncio
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import httpx
from main import app
from database.connection import get_db


async def _dummy_db():
    yield None


async def test_report_generation_and_pdf_export():
    app.dependency_overrides[get_db] = _dummy_db
    try:
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
            # 1. Empty checkbox selection -> HTTP 400
            r_bad = await client.post(
                "/api/reports/generate",
                json={
                    "ticker": "AAPL",
                    "include_fundamental": False,
                    "include_technical": False,
                    "include_news": False,
                    "include_risk": False,
                },
            )
            assert r_bad.status_code == 400
            print("[PASS] Rejects empty analysis selection (HTTP 400)")

            # 2. Full structured report on AAPL
            r_full = await client.post(
                "/api/reports/generate",
                json={
                    "ticker": "AAPL",
                    "market": "NASDAQ",
                    "period": "1y",
                    "include_fundamental": True,
                    "include_technical": True,
                    "include_news": True,
                    "include_risk": True,
                    "save_to_history": False,
                },
                timeout=60.0,
            )
            assert r_full.status_code == 200, r_full.text
            rep = r_full.json()

            assert rep["ticker"] == "AAPL"
            sec_map = {s["key"]: s for s in rep["sections"]}
            for k in ("company_overview", "fundamental", "technical", "news", "risk"):
                assert k in sec_map and sec_map[k]["included"] is True
                assert len(sec_map[k]["ai_interpretations"]) >= 1
            assert len(sec_map["company_overview"]["factual_data"]) >= 5
            assert len(sec_map["technical"]["calculated_metrics"]) >= 4

            md = rep["markdown_content"]
            assert "[FACTUAL DATA]" in md
            assert "[CALCULATED METRIC]" in md
            assert "[AI INTERPRETATION]" in md
            assert len(rep["supporting_sources"]) >= 2
            assert len(rep["price_chart"]["series"]) >= 10
            assert rep["data_limitations_and_uncertainty"]["reliability_score"] > 0
            print(
                f"[PASS] Full Structured Report AAPL: {len(rep['sections'])} sections, "
                f"{len(rep['supporting_sources'])} sources, reliability={rep['data_limitations_and_uncertainty']['reliability_score']}/100"
            )

            # 3. Selective checkboxes on RELIANCE.NS (Technical & News excluded)
            r_sub = await client.post(
                "/api/reports/generate",
                json={
                    "ticker": "RELIANCE.NS",
                    "market": "NSE",
                    "period": "1y",
                    "include_fundamental": True,
                    "include_technical": False,
                    "include_news": False,
                    "include_risk": True,
                    "save_to_history": False,
                },
                timeout=45.0,
            )
            assert r_sub.status_code == 200, r_sub.text
            sub_map = {s["key"]: s for s in r_sub.json()["sections"]}
            assert sub_map["company_overview"]["included"] is True
            assert sub_map["fundamental"]["included"] is True
            assert sub_map["risk"]["included"] is True
            assert sub_map["technical"]["included"] is False and sub_map["technical"]["status"] == "skipped"
            assert sub_map["news"]["included"] is False and sub_map["news"]["status"] == "skipped"
            print("[PASS] Selective Checkboxes Verification (RELIANCE.NS: Fundamental + Risk included, Technical & News skipped)")

            # 4. Structured PDF export (and verify zero [...] bracketed tags in PDF content)
            import re
            import zlib

            def _extract_pdf_text_tokens(pdf_bytes: bytes) -> str:
                chunks = []
                for raw_stream in re.findall(rb"stream\r?\n(.*?)\r?\nendstream", pdf_bytes, flags=re.S):
                    try:
                        text_blob = zlib.decompress(raw_stream).decode("latin-1", errors="ignore")
                    except Exception:
                        text_blob = raw_stream.decode("latin-1", errors="ignore")
                    chunks.extend(re.findall(r"\(([^()]*)\)", text_blob))
                return " ".join(chunks)

            r_pdf = await client.post("/api/reports/export/pdf", json={"report": rep})
            assert r_pdf.status_code == 200, r_pdf.text
            assert r_pdf.headers.get("content-type", "").startswith("application/pdf")
            assert r_pdf.content.startswith(b"%PDF-1.") and len(r_pdf.content) > 2500
            assert b"/Subtype /Image" in r_pdf.content, "Expected embedded PNG price chart inside exported PDF"
            pdf_text = _extract_pdf_text_tokens(r_pdf.content)
            pdf_brackets = re.findall(r"\[[^\]]+\]", pdf_text)
            assert not pdf_brackets, f"Found unexpected bracketed text in PDF: {pdf_brackets}"

            # 5. Markdown fallback PDF export
            r_md_pdf = await client.post(
                "/api/reports/export/pdf",
                json={"title": "Test Markdown PDF", "ticker": "AAPL", "markdown_content": md},
            )
            assert r_md_pdf.status_code == 200
            assert r_md_pdf.content.startswith(b"%PDF-1.") and len(r_md_pdf.content) > 2000
            md_pdf_text = _extract_pdf_text_tokens(r_md_pdf.content)
            md_brackets = re.findall(r"\[[^\]]+\]", md_pdf_text)
            assert not md_brackets, f"Found unexpected bracketed text in MD PDF: {md_brackets}"
            print(f"[PASS] ReportLab PDF Export Checks (structured={len(r_pdf.content)} bytes, markdown={len(r_md_pdf.content)} bytes)")
    finally:
        app.dependency_overrides.clear()


if __name__ == "__main__":
    asyncio.run(test_report_generation_and_pdf_export())
    print("\nALL MODULE 8 RESEARCH REPORT GENERATOR TESTS PASSED!")
