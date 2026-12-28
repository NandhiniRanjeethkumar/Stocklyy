"""
Module 8 Router: AI-Powered Research Report Generation & PDF/Markdown Export
Exposes structured report generation with customizable analysis sections
(Fundamental, Technical, News & Sentiment, Risk Assessment) and styled PDF export.
"""
from __future__ import annotations

import re
from typing import Any, Dict, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from auth.dependencies import get_current_user
from database.connection import get_db
from models.user import ResearchReport, ResearchTask, User
from services.report_generator import (
    generate_structured_research_report,
    render_markdown_report_pdf,
    render_structured_report_pdf,
)

router = APIRouter(prefix="/api/reports", tags=["research-reports"])
_optional_bearer = HTTPBearer(auto_error=False)


class ReportGenerateRequest(BaseModel):
    ticker: str = Field(..., min_length=1, description="Target ticker symbol")
    market: Optional[str] = Field(None, description="Optional market exchange hint")
    period: str = Field("1y", description="Lookback window: 3mo, 6mo, 1y, 2y, 5y, max")
    include_fundamental: bool = Field(True, description="Include Fundamental analysis section")
    include_technical: bool = Field(True, description="Include Technical analysis section")
    include_news: bool = Field(True, description="Include News & sentiment summary section")
    include_risk: bool = Field(True, description="Include Risk assessment section")
    save_to_history: bool = Field(True, description="Persist generated Markdown report in Research History")


class ReportPdfExportRequest(BaseModel):
    report: Optional[Dict[str, Any]] = Field(None, description="Structured Module 8 report payload")
    title: Optional[str] = Field("AI Stock Research Report", description="Fallback PDF title")
    ticker: Optional[str] = Field("STOCK", description="Ticker prefix for download filename")
    markdown_content: Optional[str] = Field(None, description="Fallback Markdown content to render as PDF")


async def _get_optional_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(_optional_bearer),
    db: AsyncSession = Depends(get_db),
) -> Optional[User]:
    if not credentials and not request.cookies.get("access_token"):
        return None
    try:
        return await get_current_user(request=request, credentials=credentials, db=db)
    except HTTPException:
        return None


@router.post("/generate")
async def generate_research_report(
    payload: ReportGenerateRequest,
    current_user: Optional[User] = Depends(_get_optional_user),
    db: AsyncSession = Depends(get_db),
) -> Dict[str, Any]:
    """
    Combine findings from selected research agents into a structured report
    distinguishing Factual Data, Calculated Metrics, and AI Interpretations.
    """
    if not any((
        payload.include_fundamental,
        payload.include_technical,
        payload.include_news,
        payload.include_risk,
    )):
        raise HTTPException(
            status_code=400,
            detail="Select at least one analysis section (Fundamental, Technical, News & Sentiment, or Risk).",
        )

    try:
        report_data = await generate_structured_research_report(
            payload.ticker,
            market=payload.market,
            period=payload.period,
            include_fundamental=payload.include_fundamental,
            include_technical=payload.include_technical,
            include_news=payload.include_news,
            include_risk=payload.include_risk,
            db=db,
        )
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Report generation failed: {exc}")

    saved_task_id: Optional[int] = None
    if payload.save_to_history and current_user is not None and report_data.get("markdown_content"):
        try:
            task = ResearchTask(
                user_id=current_user.id,
                company_name=str(report_data.get("company_name") or report_data.get("ticker"))[:255],
                ticker=str(report_data.get("ticker") or "UNKNOWN")[:50],
                market=str(report_data.get("market") or "NASDAQ")[:50],
                analysis_period=str(report_data.get("period") or "1y").upper()[:50],
                status="Completed",
            )
            db.add(task)
            await db.flush()
            db_report = ResearchReport(task_id=task.id, report_content=report_data["markdown_content"])
            db.add(db_report)
            await db.flush()
            saved_task_id = task.id
        except Exception:
            saved_task_id = None

    report_data["saved_task_id"] = saved_task_id
    return report_data


@router.post("/export/pdf")
async def export_research_report_pdf(payload: ReportPdfExportRequest) -> Response:
    """Render either a structured Module 8 report or raw Markdown report into a downloadable PDF."""
    try:
        if payload.report:
            pdf_bytes = render_structured_report_pdf(payload.report)
            raw_tkr = payload.report.get("ticker") or payload.ticker or "STOCK"
        elif payload.markdown_content:
            pdf_bytes = render_markdown_report_pdf(
                payload.title or "Stock Research Report",
                payload.markdown_content,
            )
            raw_tkr = payload.ticker or "STOCK"
        else:
            raise HTTPException(status_code=400, detail="Provide either 'report' JSON or 'markdown_content'.")
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"PDF export failed: {exc}")

    safe_ticker = re.sub(r"[^A-Za-z0-9._-]+", "_", str(raw_tkr)) or "STOCK"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{safe_ticker}_research_report.pdf"'},
    )
