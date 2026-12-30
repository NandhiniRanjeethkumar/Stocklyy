"""
Module 9: Consolidated Dashboard & Unified Research History Router
Aggregates saved Watchlist, Research Task Statuses, Fundamental, Technical (price & indicator charts),
News & Sentiment (with verified source links), Risk & Drawdown, LangGraph Supervisor runs, and
Unified AI Research Reports (with direct PDF & Markdown export links) for the authenticated user.
"""

import json
from typing import Any, Dict, List, Optional, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import (
    FundamentalAnalysis,
    NewsSentimentAnalysis,
    ResearchTask,
    RiskAnalysis,
    SavedStock,
    SupervisorOrchestrationRun,
    TechnicalAnalysis,
    UnifiedResearchReport,
    User,
)

router = APIRouter(prefix="/api/dashboard", tags=["Module 9: Dashboard & Research History"])


def _dedup_by_ticker_market(records: List[Any], limit: int = 25) -> List[Any]:
    seen = set()
    result = []
    for rec in records:
        key = ((rec.ticker or "").upper(), (rec.market or "").upper())
        if key not in seen:
            seen.add(key)
            result.append(rec)
        if len(result) >= limit:
            break
    return result


def _safe_json(raw: Optional[str], default: Any) -> Any:
    if not raw:
        return default
    try:
        return json.loads(raw)
    except Exception:
        return default


def _build_stock_hub_payload(
    db: Session,
    user_id: str,
    ticker: str,
    market: str,
) -> Dict[str, Any]:
    clean_ticker = ticker.strip().upper()
    clean_market = market.strip().upper()

    fund = (
        db.query(FundamentalAnalysis)
        .filter(
            FundamentalAnalysis.user_id == user_id,
            FundamentalAnalysis.ticker == clean_ticker,
            FundamentalAnalysis.market == clean_market,
        )
        .order_by(FundamentalAnalysis.retrieved_at.desc())
        .first()
    )
    tech = (
        db.query(TechnicalAnalysis)
        .filter(
            TechnicalAnalysis.user_id == user_id,
            TechnicalAnalysis.ticker == clean_ticker,
            TechnicalAnalysis.market == clean_market,
        )
        .order_by(TechnicalAnalysis.retrieved_at.desc())
        .first()
    )
    news = (
        db.query(NewsSentimentAnalysis)
        .filter(
            NewsSentimentAnalysis.user_id == user_id,
            NewsSentimentAnalysis.ticker == clean_ticker,
            NewsSentimentAnalysis.market == clean_market,
        )
        .order_by(NewsSentimentAnalysis.retrieved_at.desc())
        .first()
    )
    risk = (
        db.query(RiskAnalysis)
        .filter(
            RiskAnalysis.user_id == user_id,
            RiskAnalysis.ticker == clean_ticker,
            RiskAnalysis.market == clean_market,
        )
        .order_by(RiskAnalysis.retrieved_at.desc())
        .first()
    )
    unified = (
        db.query(UnifiedResearchReport)
        .filter(
            UnifiedResearchReport.user_id == user_id,
            UnifiedResearchReport.ticker == clean_ticker,
            UnifiedResearchReport.market == clean_market,
        )
        .order_by(UnifiedResearchReport.retrieved_at.desc())
        .first()
    )

    company_name = (
        (unified and unified.company_name)
        or (fund and fund.company_name)
        or (tech and tech.company_name)
        or (news and news.company_name)
        or (risk and risk.company_name)
        or clean_ticker
    )

    tech_series = _safe_json(tech.chart_series, []) if tech else []
    if isinstance(tech_series, list) and len(tech_series) > 120:
        tech_series = tech_series[-120:]

    news_articles = _safe_json(news.articles, []) if news else []
    if isinstance(news_articles, list):
        news_articles = [
            {
                "title": a.get("title"),
                "publisher": a.get("publisher"),
                "published_at": a.get("published_at_display") or a.get("published_at"),
                "url": a.get("url"),
                "sentiment": a.get("sentiment"),
                "event_category": a.get("event_category"),
            }
            for a in news_articles[:10]
            if a.get("url")
        ]

    return {
        "ticker": clean_ticker,
        "company_name": company_name,
        "market": clean_market,
        "fundamental": {
            "available": fund is not None,
            "analysis_id": fund.analysis_id if fund else None,
            "overall_score": fund.overall_score if fund else None,
            "overall_verdict": fund.overall_verdict if fund else None,
            "reporting_period": fund.reporting_period if fund else None,
            "metrics": _safe_json(fund.metrics, {}) if fund else {},
            "retrieved_at_local": fund.retrieved_at.strftime("%Y-%m-%d %H:%M") if fund else None,
        },
        "technical": {
            "available": tech is not None,
            "analysis_id": tech.analysis_id if tech else None,
            "period": tech.period if tech else None,
            "currency": tech.currency if tech else ("INR" if clean_market in ("NSE", "BSE") else "USD"),
            "overall_signal": tech.overall_signal if tech else None,
            "technical_score": tech.technical_score if tech else None,
            "trend_summary": _safe_json(tech.trend_summary, {}) if tech else {},
            "indicators_snapshot": _safe_json(tech.indicators_snapshot, {}) if tech else {},
            "chart_series": tech_series,
            "retrieved_at_local": tech.retrieved_at.strftime("%Y-%m-%d %H:%M") if tech else None,
        },
        "news_sentiment": {
            "available": news is not None,
            "analysis_id": news.analysis_id if news else None,
            "overall_sentiment": news.overall_sentiment if news else None,
            "sentiment_score": news.sentiment_score if news else None,
            "article_count": news.article_count if news else 0,
            "sentiment_breakdown": _safe_json(news.sentiment_breakdown, {}) if news else {},
            "articles": news_articles,
            "retrieved_at_local": news.retrieved_at.strftime("%Y-%m-%d %H:%M") if news else None,
        },
        "risk_reliability": {
            "available": risk is not None,
            "analysis_id": risk.analysis_id if risk else None,
            "overall_risk_level": risk.overall_risk_level if risk else None,
            "risk_score": risk.risk_score if risk else None,
            "reliability_score": risk.reliability_score if risk else None,
            "reliability_grade": risk.reliability_grade if risk else None,
            "volatility_drawdown": _safe_json(risk.volatility_drawdown, {}) if risk else {},
            "cross_agent_conflicts": _safe_json(risk.cross_agent_conflicts, {}) if risk else {},
            "retrieved_at_local": risk.retrieved_at.strftime("%Y-%m-%d %H:%M") if risk else None,
        },
        "unified_report": {
            "available": unified is not None,
            "report_id": unified.report_id if unified else None,
            "period": unified.period if unified else None,
            "status": unified.status if unified else None,
            "executive_takeaway": unified.executive_takeaway if unified else None,
            "conflicting_findings": _safe_json(unified.conflicting_findings, {}) if unified else {},
            "evidence_classification": _safe_json(unified.evidence_classification, {}) if unified else {},
            "retrieved_at_local": unified.retrieved_at.strftime("%Y-%m-%d %H:%M") if unified else None,
        },
    }


@router.get("/summary")
def get_dashboard_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Returns aggregated counts, deduplicated previous research reports across all modules,
    task execution statuses, and the latest consolidated stock snapshot for Dashboard Overview.
    """
    uid = current_user.user_id

    watchlist_count = db.query(SavedStock).filter(SavedStock.user_id == uid).count()
    tasks = db.query(ResearchTask).filter(ResearchTask.user_id == uid).all()

    fund_rows = _dedup_by_ticker_market(
        db.query(FundamentalAnalysis).filter(FundamentalAnalysis.user_id == uid).order_by(FundamentalAnalysis.retrieved_at.desc()).all()
    )
    tech_rows = _dedup_by_ticker_market(
        db.query(TechnicalAnalysis).filter(TechnicalAnalysis.user_id == uid).order_by(TechnicalAnalysis.retrieved_at.desc()).all()
    )
    news_rows = _dedup_by_ticker_market(
        db.query(NewsSentimentAnalysis).filter(NewsSentimentAnalysis.user_id == uid).order_by(NewsSentimentAnalysis.retrieved_at.desc()).all()
    )
    risk_rows = _dedup_by_ticker_market(
        db.query(RiskAnalysis).filter(RiskAnalysis.user_id == uid).order_by(RiskAnalysis.retrieved_at.desc()).all()
    )
    sup_rows = _dedup_by_ticker_market(
        db.query(SupervisorOrchestrationRun).filter(SupervisorOrchestrationRun.user_id == uid).order_by(SupervisorOrchestrationRun.retrieved_at.desc()).all()
    )
    report_rows = _dedup_by_ticker_market(
        db.query(UnifiedResearchReport).filter(UnifiedResearchReport.user_id == uid).order_by(UnifiedResearchReport.retrieved_at.desc()).all()
    )

    # Pick most recent analyzed (ticker, market) for default overview snapshot
    latest_pair: Optional[Tuple[Any, str, str]] = None
    candidates: List[Tuple[Any, str, str]] = []
    for row in (report_rows[:1] + risk_rows[:1] + tech_rows[:1] + fund_rows[:1] + news_rows[:1]):
        candidates.append((row.retrieved_at, row.ticker, row.market))
    if candidates:
        candidates.sort(key=lambda x: x[0], reverse=True)
        latest_pair = candidates[0]

    latest_snapshot = (
        _build_stock_hub_payload(db, uid, latest_pair[1], latest_pair[2])
        if latest_pair
        else None
    )

    return {
        "counts": {
            "watchlist": watchlist_count,
            "tasks_total": len(tasks),
            "tasks_completed": sum(1 for t in tasks if t.status == "Completed"),
            "tasks_processing": sum(1 for t in tasks if t.status == "Processing"),
            "tasks_pending": sum(1 for t in tasks if t.status == "Pending"),
            "tasks_failed": sum(1 for t in tasks if t.status == "Failed"),
            "fundamental": len(fund_rows),
            "technical": len(tech_rows),
            "news_sentiment": len(news_rows),
            "risk_reliability": len(risk_rows),
            "supervisor_runs": len(sup_rows),
            "unified_reports": len(report_rows),
        },
        "unified_reports": [
            {
                "report_id": r.report_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "period": r.period,
                "status": r.status,
                "executive_takeaway": r.executive_takeaway,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in report_rows
        ],
        "fundamental_history": [
            {
                "analysis_id": r.analysis_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "overall_score": r.overall_score,
                "overall_verdict": r.overall_verdict,
                "reporting_period": r.reporting_period,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in fund_rows
        ],
        "technical_history": [
            {
                "analysis_id": r.analysis_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "period": r.period,
                "overall_signal": r.overall_signal,
                "technical_score": r.technical_score,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in tech_rows
        ],
        "news_history": [
            {
                "analysis_id": r.analysis_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "overall_sentiment": r.overall_sentiment,
                "sentiment_score": r.sentiment_score,
                "article_count": r.article_count,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in news_rows
        ],
        "risk_history": [
            {
                "analysis_id": r.analysis_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "overall_risk_level": r.overall_risk_level,
                "risk_score": r.risk_score,
                "reliability_score": r.reliability_score,
                "reliability_grade": r.reliability_grade,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in risk_rows
        ],
        "supervisor_history": [
            {
                "run_id": r.run_id,
                "ticker": r.ticker,
                "company_name": r.company_name,
                "market": r.market,
                "period": r.period,
                "status": r.status,
                "retrieved_at": r.retrieved_at.isoformat(),
            }
            for r in sup_rows
        ],
        "latest_stock_snapshot": latest_snapshot,
    }


@router.get("/stock-hub")
def get_stock_hub(
    ticker: str = Query(..., min_length=1, max_length=20),
    market: str = Query(..., min_length=2, max_length=20),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Loads consolidated saved telemetry across all agents for a given ticker and exchange."""
    market_upper = market.strip().upper()
    if market_upper not in ("NSE", "BSE", "NASDAQ", "NYSE"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Market must be one of NSE, BSE, NASDAQ, or NYSE.",
        )
    return _build_stock_hub_payload(db, current_user.user_id, ticker, market_upper)
