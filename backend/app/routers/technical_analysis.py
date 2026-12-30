"""
Technical Analysis Router
Agent 4: Endpoints for executing technical indicator + ML price forecast evaluations,
retrieving model benchmark details, listing analysis history, and managing saved reports.
"""

from datetime import datetime, timezone
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import TechnicalAnalysis, User
from app.schemas import (
    TechnicalAnalyzeRequest,
    TechnicalAnalysisSummary,
    TechnicalTagSeriesRequest,
)
from app.services.market_data import DEFAULT_TICKERS
from app.services.technical_agent import (
    DISCLAIMER_TEXT,
    fetch_tagged_company_series,
    get_model_benchmark_summary,
    run_technical_agent_analysis,
)

router = APIRouter(prefix="/api/technical", tags=["Agent 4: Technical Analysis"])


@router.get("/model-info")
def get_technical_model_benchmark():
    """Returns dataset statistics and multi-model benchmark comparison metrics."""
    return get_model_benchmark_summary()


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
def perform_technical_analysis(
    payload: TechnicalAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executes Agent 4 Technical Analysis:
    - Historical price trend & slope analysis
    - SMA (20, 50, 200) & EMA (12, 26, 50)
    - RSI (14) & MACD (12, 26, 9)
    - Historical annualized volatility & max drawdown
    - Predefined technical conditions (Golden/Death Cross, MACD crossover, RSI zones)
    - Live future price projection using trained global model (bestmodel.keras)
    Persists structured analysis to PostgreSQL.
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
        analysis_data = run_technical_agent_analysis(
            ticker=clean_ticker,
            market=market_upper,
            company_name=payload.company_name,
            period=payload.period or "1 Year",
            include_forecast=bool(payload.include_forecast),
            forecast_days=payload.forecast_days if payload.forecast_days is not None else 14,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to retrieve market prices for technical analysis: {exc}",
        )

    now_utc = datetime.now(timezone.utc)
    # Upsert: update existing report for (user, ticker, market) and remove any duplicate rows
    existing_rows = (
        db.query(TechnicalAnalysis)
        .filter(
            TechnicalAnalysis.user_id == current_user.user_id,
            TechnicalAnalysis.ticker == analysis_data["ticker"],
            TechnicalAnalysis.market == analysis_data["market"],
        )
        .order_by(TechnicalAnalysis.retrieved_at.desc())
        .all()
    )

    if existing_rows:
        db_entry = existing_rows[0]
        for dup in existing_rows[1:]:
            db.delete(dup)
        db_entry.company_name = analysis_data["company_name"]
        db_entry.currency = analysis_data["currency"]
        db_entry.period = analysis_data["period"]
        db_entry.forecast_days = analysis_data["forecast_days"]
        db_entry.data_source = analysis_data["data_source"]
        db_entry.retrieved_at = now_utc
        db_entry.overall_signal = analysis_data["overall_signal"]
        db_entry.technical_score = analysis_data["technical_score"]
        db_entry.trend_summary = json.dumps(analysis_data["trend_summary"])
        db_entry.indicators_snapshot = json.dumps(analysis_data["indicators_snapshot"])
        db_entry.volatility_metrics = json.dumps(analysis_data["volatility_metrics"])
        db_entry.conditions_detected = json.dumps(analysis_data["conditions_detected"])
        db_entry.chart_series = json.dumps(analysis_data["chart_series"])
        db_entry.forecast_data = json.dumps(analysis_data["forecast"])
        db_entry.executive_summary = analysis_data["executive_summary"]
    else:
        db_entry = TechnicalAnalysis(
            user_id=current_user.user_id,
            ticker=analysis_data["ticker"],
            company_name=analysis_data["company_name"],
            market=analysis_data["market"],
            currency=analysis_data["currency"],
            period=analysis_data["period"],
            forecast_days=analysis_data["forecast_days"],
            data_source=analysis_data["data_source"],
            retrieved_at=now_utc,
            overall_signal=analysis_data["overall_signal"],
            technical_score=analysis_data["technical_score"],
            trend_summary=json.dumps(analysis_data["trend_summary"]),
            indicators_snapshot=json.dumps(analysis_data["indicators_snapshot"]),
            volatility_metrics=json.dumps(analysis_data["volatility_metrics"]),
            conditions_detected=json.dumps(analysis_data["conditions_detected"]),
            chart_series=json.dumps(analysis_data["chart_series"]),
            forecast_data=json.dumps(analysis_data["forecast"]),
            executive_summary=analysis_data["executive_summary"],
            created_at=now_utc,
        )
        db.add(db_entry)

    db.commit()
    db.refresh(db_entry)

    return {
        "analysis_id": db_entry.analysis_id,
        **analysis_data,
    }


@router.post("/tag-series")
def get_tagged_company_chart_series(
    payload: TechnicalTagSeriesRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Fetches historical price/indicator series + optional ML forecast for an additional
    tagged company overlaid on the same multi-company indicator chart.
    """
    market_upper = payload.market.strip().upper()
    clean_ticker = payload.ticker.strip().upper()

    market_stocks = [s for s in DEFAULT_TICKERS if s["market"].upper() == market_upper]
    if not any(s["ticker"].upper() == clean_ticker for s in market_stocks):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Company symbol '{payload.ticker}' is not listed on the {market_upper} exchange.",
        )

    try:
        return fetch_tagged_company_series(
            ticker=clean_ticker,
            market=market_upper,
            company_name=payload.company_name,
            period=payload.period or "1 Year",
            include_forecast=bool(payload.include_forecast),
            forecast_days=payload.forecast_days if payload.forecast_days is not None else 14,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to retrieve market series for tagged company {clean_ticker}: {exc}",
        )


@router.get("/history", response_model=List[TechnicalAnalysisSummary])
def get_technical_analysis_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves latest unique technical analyses per (ticker, market) for the authenticated user."""
    records = (
        db.query(TechnicalAnalysis)
        .filter(TechnicalAnalysis.user_id == current_user.user_id)
        .order_by(TechnicalAnalysis.retrieved_at.desc())
        .all()
    )
    seen = set()
    unique_records = []
    for r in records:
        key = (r.ticker.strip().upper(), r.market.strip().upper())
        if key not in seen:
            seen.add(key)
            unique_records.append(r)
    return unique_records


@router.get("/{analysis_id}")
def get_technical_analysis_detail(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves full details of a saved technical analysis report."""
    rec = (
        db.query(TechnicalAnalysis)
        .filter(
            TechnicalAnalysis.analysis_id == analysis_id,
            TechnicalAnalysis.user_id == current_user.user_id,
        )
        .first()
    )

    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Technical analysis report not found or unauthorized.",
        )

    return {
        "analysis_id": rec.analysis_id,
        "ticker": rec.ticker,
        "company_name": rec.company_name,
        "market": rec.market,
        "currency": rec.currency,
        "period": rec.period,
        "forecast_days": rec.forecast_days,
        "data_source": rec.data_source,
        "retrieved_at_utc": rec.retrieved_at.isoformat(),
        "retrieved_at_local": rec.retrieved_at.strftime("%Y-%m-%d %H:%M:%S"),
        "overall_signal": rec.overall_signal,
        "technical_score": rec.technical_score,
        "trend_summary": json.loads(rec.trend_summary) if rec.trend_summary else {},
        "indicators_snapshot": json.loads(rec.indicators_snapshot) if rec.indicators_snapshot else {},
        "volatility_metrics": json.loads(rec.volatility_metrics) if rec.volatility_metrics else {},
        "conditions_detected": json.loads(rec.conditions_detected) if rec.conditions_detected else [],
        "chart_series": json.loads(rec.chart_series) if rec.chart_series else [],
        "forecast": json.loads(rec.forecast_data) if rec.forecast_data else {},
        "model_benchmark": get_model_benchmark_summary(),
        "executive_summary": rec.executive_summary,
        "disclaimer": DISCLAIMER_TEXT,
    }


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_technical_analysis(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a saved technical analysis report."""
    rec = (
        db.query(TechnicalAnalysis)
        .filter(
            TechnicalAnalysis.analysis_id == analysis_id,
            TechnicalAnalysis.user_id == current_user.user_id,
        )
        .first()
    )

    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Technical analysis report not found.",
        )

    db.delete(rec)
    db.commit()
    return None
