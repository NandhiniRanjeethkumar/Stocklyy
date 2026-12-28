import helpers
from app.agents.report import build_report
from app.agents.supervisor import run_supervised_analysis
from app.analysis.pdf_report import markdown_to_pdf_bytes
from app.database import SessionLocal, init_db
from app.models import COMPLETED, ResearchTask, User
from app.routers.research import download_research, export_markdown_as_pdf
from app.schemas import ExportPdfIn


class _Task:
    company_name = "Apple Inc."
    ticker = "AAPL"
    market = "NASDAQ"
    analysis_period = "1 year"
    research_goal = "Full research report with risk and source verification"


def test_structured_report_separates_factual_calculated_and_ai_sections():
    report, _ = run_supervised_analysis(_Task())

    for required in (
        "## COMPANY OVERVIEW",
        "## FUNDAMENTALS AGENT:",
        "## TECHNICAL AGENT:",
        "## SENTIMENT AGENT:",
        "## RISK AGENT:",
        "## CONFLICTING FINDINGS",
        "## DATA SOURCES & SUPPORTING TIMESTAMPS",
        "## DATA LIMITATIONS & UNCERTAINTY",
        "[FACTUAL DATA]",
        "[CALCULATED METRICS]",
        "[AI-GENERATED INTERPRETATION]",
        "not financial advice",
    ):
        assert required in report, f"Missing section/tag: {required}"


def test_markdown_to_pdf_handles_unicode_and_renders_pdf_header():
    md = (
        "# Equity Research Report: Reliance Industries (RELIANCE)\n\n"
        "- `[FACTUAL DATA]` Latest Close: ₹2,495.50 — retrieved `2026-12-23T10:00:00Z`\n"
        "- `[CALCULATED METRICS]` Max Drawdown: -27.28% (2026-01-02 → 2026-10-28)\n"
        "- `[AI-GENERATED INTERPRETATION]` Stance: Bullish ✓\n\n"
        "## SENTIMENT AGENT: Positive (+0.45)\n"
        "  - Analysed 12 articles (2026-06-01 to 2026-12-23): 7 positive, 3 neutral, 2 negative.\n\n"
        "## Supporting Source Links\n"
        "- [Example Filing](https://www.sec.gov/edgar)\n"
    )
    charts_data = {
        "agent_scores": {"Technical": 0.45, "Fundamentals": 0.30, "Sentiment": 0.55, "Risk": -0.15},
        "sentiment_counts": {"positive": 7, "neutral": 3, "negative": 2},
        "ml_probabilities": {"upward": 0.58, "mixed": 0.30, "downward": 0.12},
        "price_series": [
            {"date": "2026-01-02", "close": 1400.0},
            {"date": "2026-06-01", "close": 1520.0},
            {"date": "2026-12-23", "close": 1610.0},
        ],
        "drawdown_series": [
            {"date": "2026-01-02", "drawdown": 0.0},
            {"date": "2026-06-01", "drawdown": -0.18},
            {"date": "2026-12-23", "drawdown": -0.05},
        ],
        "drawdown_episodes": [
            {"peak_date": "2026-01-02", "trough_date": "2026-06-01", "recovery_date": "Ongoing", "drawdown": -0.18}
        ],
    }
    pdf_bytes = markdown_to_pdf_bytes("Reliance Industries (RELIANCE)", md, charts_data=charts_data)
    assert isinstance(pdf_bytes, bytes)
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 2000


def test_download_endpoints_return_pdf_and_markdown():
    import json

    report, orch = run_supervised_analysis(_Task())
    init_db()
    with SessionLocal() as db:
        user = User(full_name="Report User", email="report_m8@example.com", password_hash=None)
        db.add(user)
        db.commit()
        db.refresh(user)

        task = ResearchTask(
            user_id=user.id,
            company_name="Apple Inc.",
            ticker="AAPL",
            market="NASDAQ",
            analysis_period="1 year",
            status=COMPLETED,
            report=report,
            orchestration_state=json.dumps(orch),
        )
        db.add(task)
        db.commit()
        db.refresh(task)

        pdf_resp = download_research(task_id=task.id, format="pdf", user=user, db=db)
        assert pdf_resp.media_type == "application/pdf"
        assert bytes(pdf_resp.body).startswith(b"%PDF-")
        assert ".pdf" in pdf_resp.headers["content-disposition"]

        md_resp = download_research(task_id=task.id, format="md", user=user, db=db)
        assert "text/markdown" in md_resp.media_type
        assert "## COMPANY OVERVIEW" in md_resp.body.decode("utf-8")

        custom_pdf = export_markdown_as_pdf(
            payload=ExportPdfIn(
                title="Custom Report",
                markdown=report,
                filename="AAPL_custom.pdf",
                charts_data={"agent_scores": {"Technical": 0.5, "Risk": -0.1}},
            ),
            user=user,
        )
        assert custom_pdf.media_type == "application/pdf"
        assert bytes(custom_pdf.body).startswith(b"%PDF-")
        assert 'filename="AAPL_custom.pdf"' in custom_pdf.headers["content-disposition"]

        # Single-agent downloads (PDF & Markdown)
        risk_pdf = download_research(task_id=task.id, format="pdf", agent="Risk", user=user, db=db)
        assert risk_pdf.media_type == "application/pdf"
        assert bytes(risk_pdf.body).startswith(b"%PDF-")
        assert f"AAPL_risk_agent_report_{task.id}.pdf" in risk_pdf.headers["content-disposition"]

        tech_md = download_research(task_id=task.id, format="md", agent="Technical", user=user, db=db)
        tech_body = tech_md.body.decode("utf-8")
        assert f"AAPL_technical_agent_report_{task.id}.md" in tech_md.headers["content-disposition"]
        assert "## TECHNICAL AGENT:" in tech_body
        assert "## FUNDAMENTALS AGENT:" not in tech_body
        assert "## SENTIMENT AGENT:" not in tech_body
