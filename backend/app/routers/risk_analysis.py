"""
Risk & Reliability Analysis Router
Agent 6: Endpoints for running multi-agent risk audits, cross-agent conflict checks,
volatility/drawdown metrics, missing/outdated disclosure audits, and persisting reports.
"""

from datetime import datetime, timezone
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import RiskAnalysis, User
from app.schemas import RiskAnalysisSummary, RiskAnalyzeRequest
from app.services.market_data import DEFAULT_TICKERS
from app.services.risk_agent import RISK_DISCLAIMER_TEXT, run_risk_agent_analysis

router = APIRouter(prefix="/api/risk", tags=["Agent 6: Risk & Reliability Analysis"])


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
def perform_risk_analysis(
    payload: RiskAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executes Agent 6 Risk & Reliability Analysis across Agents 3, 4, and 5.
    Upserts the report per (user, ticker, market) in PostgreSQL so repeated runs
    never generate duplicate history cards.
    """
    market_upper = payload.market.strip().upper()
    clean_ticker = payload.ticker.strip().upper()

    market_stocks = [s for s in DEFAULT_TICKERS if s["market"].upper() == market_upper]
    if not any(s["ticker"].upper() == clean_ticker for s in market_stocks):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Company symbol '{payload.ticker}' is not listed on the {market_upper} exchange. Please select a valid company.",
        )

    try:
        analysis_data = run_risk_agent_analysis(
            ticker=clean_ticker,
            market=market_upper,
            company_name=payload.company_name,
            period=payload.period or "1 Year",
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to execute cross-agent risk analysis: {exc}",
        )

    now_utc = datetime.now(timezone.utc)
    existing_rows = (
        db.query(RiskAnalysis)
        .filter(
            RiskAnalysis.user_id == current_user.user_id,
            RiskAnalysis.ticker == analysis_data["ticker"],
            RiskAnalysis.market == analysis_data["market"],
        )
        .order_by(RiskAnalysis.retrieved_at.desc())
        .all()
    )

    if existing_rows:
        db_entry = existing_rows[0]
        for dup in existing_rows[1:]:
            db.delete(dup)
        db_entry.company_name = analysis_data["company_name"]
        db_entry.period = analysis_data["period"]
        db_entry.data_sources = analysis_data["data_sources"]
        db_entry.retrieved_at = now_utc
        db_entry.overall_risk_level = analysis_data["overall_risk_level"]
        db_entry.risk_score = analysis_data["risk_score"]
        db_entry.reliability_score = analysis_data["reliability_score"]
        db_entry.reliability_grade = analysis_data["reliability_grade"]
        db_entry.volatility_drawdown = json.dumps(analysis_data["volatility_drawdown"])
        db_entry.financial_sector_risks = json.dumps(analysis_data["financial_sector_risks"])
        db_entry.cross_agent_conflicts = json.dumps(analysis_data["cross_agent_conflicts"])
        db_entry.missing_outdated_audit = json.dumps(analysis_data["missing_outdated_audit"])
        db_entry.alternative_scenarios = json.dumps(analysis_data["alternative_scenarios"])
        db_entry.uncertainty_limitations = json.dumps(analysis_data["uncertainty_limitations"])
        db_entry.agent_snapshots = json.dumps(analysis_data["agent_snapshots"])
        db_entry.executive_summary = analysis_data["executive_summary"]
    else:
        db_entry = RiskAnalysis(
            user_id=current_user.user_id,
            ticker=analysis_data["ticker"],
            company_name=analysis_data["company_name"],
            market=analysis_data["market"],
            period=analysis_data["period"],
            data_sources=analysis_data["data_sources"],
            retrieved_at=now_utc,
            overall_risk_level=analysis_data["overall_risk_level"],
            risk_score=analysis_data["risk_score"],
            reliability_score=analysis_data["reliability_score"],
            reliability_grade=analysis_data["reliability_grade"],
            volatility_drawdown=json.dumps(analysis_data["volatility_drawdown"]),
            financial_sector_risks=json.dumps(analysis_data["financial_sector_risks"]),
            cross_agent_conflicts=json.dumps(analysis_data["cross_agent_conflicts"]),
            missing_outdated_audit=json.dumps(analysis_data["missing_outdated_audit"]),
            alternative_scenarios=json.dumps(analysis_data["alternative_scenarios"]),
            uncertainty_limitations=json.dumps(analysis_data["uncertainty_limitations"]),
            agent_snapshots=json.dumps(analysis_data["agent_snapshots"]),
            executive_summary=analysis_data["executive_summary"],
        )
        db.add(db_entry)

    db.commit()
    db.refresh(db_entry)

    return {
        "analysis_id": db_entry.analysis_id,
        **analysis_data,
    }


@router.get("/history", response_model=List[RiskAnalysisSummary])
def list_risk_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Returns deduplicated risk & reliability reports for the authenticated user."""
    records = (
        db.query(RiskAnalysis)
        .filter(RiskAnalysis.user_id == current_user.user_id)
        .order_by(RiskAnalysis.retrieved_at.desc())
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


@router.get("/{analysis_id}")
def get_risk_report(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Loads a persisted Risk & Reliability report by ID."""
    record = (
        db.query(RiskAnalysis)
        .filter(
            RiskAnalysis.analysis_id == analysis_id,
            RiskAnalysis.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Risk & reliability report not found.",
        )

    currency = "INR" if record.market in ("NSE", "BSE") else "USD"
    return {
        "analysis_id": record.analysis_id,
        "ticker": record.ticker,
        "company_name": record.company_name,
        "market": record.market,
        "currency": currency,
        "period": record.period,
        "data_sources": record.data_sources,
        "retrieved_at_utc": record.retrieved_at.isoformat(),
        "retrieved_at_local": record.retrieved_at.strftime("%Y-%m-%d %H:%M:%S"),
        "overall_risk_level": record.overall_risk_level,
        "risk_score": record.risk_score,
        "reliability_score": record.reliability_score,
        "reliability_grade": record.reliability_grade,
        "volatility_drawdown": json.loads(record.volatility_drawdown) if record.volatility_drawdown else {},
        "financial_sector_risks": json.loads(record.financial_sector_risks) if record.financial_sector_risks else {},
        "cross_agent_conflicts": json.loads(record.cross_agent_conflicts) if record.cross_agent_conflicts else {},
        "missing_outdated_audit": json.loads(record.missing_outdated_audit) if record.missing_outdated_audit else {},
        "alternative_scenarios": json.loads(record.alternative_scenarios) if record.alternative_scenarios else [],
        "uncertainty_limitations": json.loads(record.uncertainty_limitations) if record.uncertainty_limitations else [],
        "agent_snapshots": json.loads(record.agent_snapshots) if record.agent_snapshots else {},
        "executive_summary": record.executive_summary,
        "disclaimer": RISK_DISCLAIMER_TEXT,
    }


@router.delete("/{analysis_id}")
def delete_risk_report(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a persisted Risk & Reliability report."""
    record = (
        db.query(RiskAnalysis)
        .filter(
            RiskAnalysis.analysis_id == analysis_id,
            RiskAnalysis.user_id == current_user.user_id,
        )
        .first()
    )
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Risk & reliability report not found.",
        )

    db.delete(record)
    db.commit()
    return {"message": f"Deleted risk & reliability analysis for {record.ticker}."}
