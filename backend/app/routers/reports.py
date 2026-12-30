"""
Module 8: AI-Powered Research Report Generation Router
Combines findings from all agents into one structured report with explicit
Factual / Calculated / AI Interpretation separation and downloadable Markdown & PDF exports.
"""

from datetime import datetime, timezone
import json
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import SupervisorOrchestrationRun, UnifiedResearchReport, User
from app.schemas import UnifiedReportGenerateRequest, UnifiedReportSummary
from app.services.market_data import DEFAULT_TICKERS
from app.services.report_generator import (
    generate_report_pdf_bytes,
    generate_unified_research_report,
    render_markdown_report,
)

router = APIRouter(prefix="/api/reports", tags=["Module 8: Unified Research Report Generation"])


def _serialize_db_report(record: UnifiedResearchReport) -> Dict[str, Any]:
    return {
        "report_id": record.report_id,
        "supervisor_run_id": record.supervisor_run_id,
        "ticker": record.ticker,
        "company_name": record.company_name,
        "market": record.market,
        "period": record.period,
        "status": record.status,
        "executive_takeaway": record.executive_takeaway,
        "company_overview": json.loads(record.company_overview) if record.company_overview else {},
        "fundamental_section": json.loads(record.fundamental_section) if record.fundamental_section else {},
        "technical_section": json.loads(record.technical_section) if record.technical_section else {},
        "news_sentiment_section": json.loads(record.news_sentiment_section) if record.news_sentiment_section else {},
        "risk_assessment_section": json.loads(record.risk_assessment_section) if record.risk_assessment_section else {},
        "conflicting_findings": json.loads(record.conflicting_findings) if record.conflicting_findings else {},
        "sources_and_timestamps": json.loads(record.sources_and_timestamps) if record.sources_and_timestamps else {},
        "limitations_uncertainty": json.loads(record.limitations_uncertainty) if record.limitations_uncertainty else {},
        "evidence_classification": json.loads(record.evidence_classification) if record.evidence_classification else {},
        "markdown_content": record.markdown_content or "",
        "retrieved_at_utc": record.retrieved_at.isoformat(),
        "retrieved_at_local": record.retrieved_at.strftime("%Y-%m-%d %H:%M:%S"),
    }


@router.post("/generate", status_code=status.HTTP_201_CREATED)
def generate_unified_report(
    payload: UnifiedReportGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Generates a unified AI equity research report combining Market Data, Fundamental,
    Technical, News Sentiment, Risk & Drawdown, and Cross-Agent Conflict findings.
    If `supervisor_run_id` is supplied, builds directly from that persisted LangGraph run.
    Upserts per (user, ticker, market) in PostgreSQL.
    """
    market_upper = payload.market.strip().upper()
    clean_ticker = payload.ticker.strip().upper()

    market_stocks = [s for s in DEFAULT_TICKERS if s["market"].upper() == market_upper]
    if not any(s["ticker"].upper() == clean_ticker for s in market_stocks):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Company symbol '{payload.ticker}' is not listed on the {market_upper} exchange. Please select a valid company.",
        )

    precomputed_orch = None
    if payload.supervisor_run_id:
        sup_rec = (
            db.query(SupervisorOrchestrationRun)
            .filter(
                SupervisorOrchestrationRun.run_id == payload.supervisor_run_id,
                SupervisorOrchestrationRun.user_id == current_user.user_id,
            )
            .first()
        )
        if sup_rec:
            precomputed_orch = {
                "run_id": sup_rec.run_id,
                "ticker": sup_rec.ticker,
                "company_name": sup_rec.company_name,
                "market": sup_rec.market,
                "period": sup_rec.period,
                "status": sup_rec.status,
                "step_statuses": json.loads(sup_rec.step_statuses) if sup_rec.step_statuses else {},
                "validation_report": json.loads(sup_rec.validation_report) if sup_rec.validation_report else {},
                "agent_outputs": json.loads(sup_rec.agent_outputs) if sup_rec.agent_outputs else {},
                "conflicting_findings": json.loads(sup_rec.conflicting_findings) if sup_rec.conflicting_findings else {},
                "unavailable_agents": json.loads(sup_rec.unavailable_agents) if sup_rec.unavailable_agents else {},
                "retrieved_at_utc": sup_rec.retrieved_at.isoformat(),
            }

    try:
        report_data = generate_unified_research_report(
            ticker=clean_ticker,
            market=market_upper,
            company_name=payload.company_name,
            period=payload.period or "1 Year",
            prompt=payload.prompt,
            max_retries=payload.max_retries,
            precomputed_orchestration=precomputed_orch,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to generate unified research report: {exc}",
        )

    now_utc = datetime.now(timezone.utc)
    existing_rows = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.user_id == current_user.user_id,
            UnifiedResearchReport.ticker == report_data["ticker"],
            UnifiedResearchReport.market == report_data["market"],
        )
        .order_by(UnifiedResearchReport.retrieved_at.desc())
        .all()
    )

    if existing_rows:
        db_entry = existing_rows[0]
        for dup in existing_rows[1:]:
            db.delete(dup)
        report_data["report_id"] = db_entry.report_id
        report_data["markdown_content"] = render_markdown_report(report_data)
        db_entry.supervisor_run_id = report_data.get("supervisor_run_id")
        db_entry.company_name = report_data["company_name"]
        db_entry.period = report_data["period"]
        db_entry.status = report_data["status"]
        db_entry.company_overview = json.dumps(report_data["company_overview"])
        db_entry.fundamental_section = json.dumps(report_data["fundamental_section"])
        db_entry.technical_section = json.dumps(report_data["technical_section"])
        db_entry.news_sentiment_section = json.dumps(report_data["news_sentiment_section"])
        db_entry.risk_assessment_section = json.dumps(report_data["risk_assessment_section"])
        db_entry.conflicting_findings = json.dumps(report_data["conflicting_findings"])
        db_entry.sources_and_timestamps = json.dumps(report_data["sources_and_timestamps"])
        db_entry.limitations_uncertainty = json.dumps(report_data["limitations_uncertainty"])
        db_entry.evidence_classification = json.dumps(report_data["evidence_classification"])
        db_entry.markdown_content = report_data["markdown_content"]
        db_entry.executive_takeaway = report_data["executive_takeaway"]
        db_entry.retrieved_at = now_utc
    else:
        db_entry = UnifiedResearchReport(
            report_id=report_data["report_id"],
            user_id=current_user.user_id,
            supervisor_run_id=report_data.get("supervisor_run_id"),
            ticker=report_data["ticker"],
            company_name=report_data["company_name"],
            market=report_data["market"],
            period=report_data["period"],
            status=report_data["status"],
            company_overview=json.dumps(report_data["company_overview"]),
            fundamental_section=json.dumps(report_data["fundamental_section"]),
            technical_section=json.dumps(report_data["technical_section"]),
            news_sentiment_section=json.dumps(report_data["news_sentiment_section"]),
            risk_assessment_section=json.dumps(report_data["risk_assessment_section"]),
            conflicting_findings=json.dumps(report_data["conflicting_findings"]),
            sources_and_timestamps=json.dumps(report_data["sources_and_timestamps"]),
            limitations_uncertainty=json.dumps(report_data["limitations_uncertainty"]),
            evidence_classification=json.dumps(report_data["evidence_classification"]),
            markdown_content=report_data["markdown_content"],
            executive_takeaway=report_data["executive_takeaway"],
            retrieved_at=now_utc,
        )
        db.add(db_entry)

    db.commit()
    db.refresh(db_entry)

    return report_data


@router.get("/history", response_model=List[UnifiedReportSummary])
def list_unified_reports_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns deduplicated generated research reports for the authenticated user."""
    records = (
        db.query(UnifiedResearchReport)
        .filter(UnifiedResearchReport.user_id == current_user.user_id)
        .order_by(UnifiedResearchReport.retrieved_at.desc())
        .all()
    )

    seen = set()
    unique = []
    for rec in records:
        key = (rec.ticker.upper(), rec.market.upper())
        if key not in seen:
            seen.add(key)
            unique.append(rec)
        if len(unique) >= 25:
            break
    return unique


@router.get("/{report_id}")
def get_unified_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Loads a persisted unified research report by report_id."""
    record = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.report_id == report_id,
            UnifiedResearchReport.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unified research report not found.",
        )
    return _serialize_db_report(record)


@router.get("/{report_id}/download/markdown")
def download_report_markdown(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Downloads the unified research report as a formatted Markdown (.md) file."""
    record = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.report_id == report_id,
            UnifiedResearchReport.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unified research report not found.",
        )

    md_text = record.markdown_content or render_markdown_report(_serialize_db_report(record))
    filename = f"{record.ticker}_{record.market}_Research_Report.md"
    return Response(
        content=md_text.encode("utf-8"),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{report_id}/download/pdf")
def download_report_pdf(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Downloads the unified research report as a styled multi-page PDF (.pdf) file."""
    record = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.report_id == report_id,
            UnifiedResearchReport.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unified research report not found.",
        )

    serialized = _serialize_db_report(record)
    pdf_bytes = generate_report_pdf_bytes(serialized)
    filename = f"{record.ticker}_{record.market}_Research_Report.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{report_id}")
def delete_unified_report(
    report_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a persisted unified research report."""
    record = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.report_id == report_id,
            UnifiedResearchReport.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Unified research report not found.",
        )

    db.delete(record)
    db.commit()
    return {"message": f"Deleted unified research report for {record.ticker}."}
