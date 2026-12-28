
from datetime import datetime, timedelta, timezone
import logging
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import JSONResponse, Response
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.user_activity import UserActivity
from app.models.user_watchlist import UserWatchlist
from app.models.research_task import ResearchTask
from app.models.research_report import ResearchReport
from app.services.orchestrator_service import (
    ORCHESTRATOR_DISCLAIMER,
    run_central_research_orchestrator,
)
from app.services.yahoo_finance import get_stock_history
from app.schemas.research import (
    OrchestratorResearchRequest,
    OrchestratorResearchResponse,
    ResearchTaskCreate,
    ResearchTaskResponse,
    ResearchReportResponse,
    UserActivityCreate,
    UserActivityResponse,
)

logger = logging.getLogger(__name__)


router = APIRouter()


def _normalize_ticker_for_market(ticker: str, market: str) -> str:
    ticker = ticker.strip().upper()
    market = market.strip().upper()

    if market == "NSE":
        if ticker.endswith(".BO"):
            ticker = ticker[:-3]
        if not ticker.endswith(".NS"):
            ticker = ticker + ".NS"
    elif market == "BSE":
        if ticker.endswith(".NS"):
            ticker = ticker[:-3]
        if not ticker.endswith(".BO"):
            ticker = ticker + ".BO"
    else:  # NASDAQ or NYSE
        if ticker.endswith(".NS") or ticker.endswith(".BO"):
            ticker = ticker[:-3]
        ticker = ticker.split(".")[0]

    return ticker


# Create a new research task
@router.post(
    "/",
    response_model=ResearchTaskResponse,
    status_code=status.HTTP_201_CREATED
)
def create_research_task(
    task_data: ResearchTaskCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    retrieval_timestamp = task_data.data_retrieved_at

    # If client did not supply a data retrieval timestamp, retrieve stock data to capture it
    if retrieval_timestamp is None:
        try:
            formatted_ticker = _normalize_ticker_for_market(
                task_data.ticker,
                task_data.market
            )
            period = task_data.analysis_period.strip()
            if period not in ["1mo", "3mo", "6mo", "1y", "5y"]:
                period = "1y"

            history_result = get_stock_history(formatted_ticker, period=period)
            if history_result.get("success") and history_result.get("retrieved_at"):
                retrieval_timestamp = datetime.fromisoformat(history_result["retrieved_at"])
        except Exception:
            retrieval_timestamp = None

    new_task = ResearchTask(
        user_id=current_user.user_id,
        company_name=task_data.company_name.strip(),
        ticker=task_data.ticker.strip().upper(),
        market=task_data.market.strip(),
        analysis_period=task_data.analysis_period.strip(),
        status="PENDING",
        data_retrieved_at=retrieval_timestamp
    )

    db.add(new_task)
    db.commit()
    db.refresh(new_task)

    return new_task


# Refresh / re-retrieve market data for an existing research task
@router.post(
    "/{task_id}/refresh-data",
    response_model=ResearchTaskResponse
)
def refresh_task_market_data(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Research task not found"
        )

    formatted_ticker = _normalize_ticker_for_market(
        task.ticker,
        task.market
    )
    period = task.analysis_period.strip()
    if period not in ["1mo", "3mo", "6mo", "1y", "5y"]:
        period = "1y"

    history_result = get_stock_history(formatted_ticker, period=period)
    if not history_result.get("success"):
        raise HTTPException(
            status_code=400,
            detail=history_result.get("message", "Unable to retrieve stock data")
        )

    if history_result.get("retrieved_at"):
        task.data_retrieved_at = datetime.fromisoformat(history_result["retrieved_at"])
        db.commit()
        db.refresh(task)

    return task


# Retrieve only the logged-in user's research history
@router.get(
    "/history",
    response_model=list[ResearchTaskResponse]
)
def get_research_history(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(ResearchTask).filter(
        ResearchTask.user_id == current_user.user_id
    ).order_by(
        ResearchTask.started_at.desc()
    ).all()


# Retrieve a completed report belonging to the logged-in user
@router.get(
    "/{task_id}/report",
    response_model=ResearchReportResponse
)
def get_research_report(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id
    ).first()

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Research task not found"
        )

    if task.status != "COMPLETED":
        raise HTTPException(
            status_code=409,
            detail="Research report is not completed yet"
        )

    report = db.query(ResearchReport).filter(
        ResearchReport.task_id == task.task_id
    ).first()

    if report is None:
        raise HTTPException(
            status_code=404,
            detail="Research report not found"
        )

    return report


# Download a persisted completed report as a Markdown (.md) attachment
@router.get(
    "/{task_id}/report/markdown",
    response_class=Response,
    summary="Download persisted full research report as a Markdown file",
)
def download_research_report_markdown(
    task_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    task = db.query(ResearchTask).filter(
        ResearchTask.task_id == task_id,
        ResearchTask.user_id == current_user.user_id,
    ).first()

    if task is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research task not found",
        )

    if task.status != "COMPLETED":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Research report is not completed yet",
        )

    report = db.query(ResearchReport).filter(
        ResearchReport.task_id == task.task_id
    ).first()

    if report is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Research report not found",
        )

    safe_ticker = re.sub(r"[^A-Za-z0-9._-]+", "_", (task.ticker or "STOCK").strip().upper())
    short_task_id = re.sub(r"[^A-Za-z0-9-]+", "", str(task.task_id))[:8] or "report"
    filename = f"{safe_ticker}_research_report_{short_task_id}.md"

    return Response(
        content=report.report_content,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
        },
    )


ACTIVITY_DEDUP_WINDOW_SECONDS = 15


@router.post(
    "/activity",
    response_model=UserActivityResponse,
    status_code=status.HTTP_201_CREATED,
)
def record_user_activity(
    payload: UserActivityCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Persist a genuine authenticated user stock/watchlist workflow activity event
    strictly separated from `research_tasks` and completed AI `research_reports`.
    Enforces ownership and a 15-second deduplication window against duplicate React
    StrictMode re-renders or retry loops.
    """
    cleaned_ticker = payload.ticker.strip().upper()[:80]
    cleaned_company = payload.company_name.strip()[:255]
    cleaned_market = payload.market.strip().upper()[:40] if payload.market else None
    cleaned_wl_name = payload.watchlist_name.strip()[:120] if payload.watchlist_name else None
    resolved_wl_id = payload.watchlist_id

    if resolved_wl_id is not None:
        wl = (
            db.query(UserWatchlist)
            .filter(
                UserWatchlist.watchlist_id == resolved_wl_id,
                UserWatchlist.user_id == current_user.user_id,
            )
            .first()
        )
        if wl is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Watchlist not found.",
            )
        if not cleaned_wl_name:
            cleaned_wl_name = wl.name

    cutoff_time = datetime.now(timezone.utc) - timedelta(seconds=ACTIVITY_DEDUP_WINDOW_SECONDS)
    existing_recent = (
        db.query(UserActivity)
        .filter(
            UserActivity.user_id == current_user.user_id,
            UserActivity.activity_type == payload.activity_type,
            UserActivity.ticker == cleaned_ticker,
            UserActivity.watchlist_id == resolved_wl_id,
            UserActivity.created_at >= cutoff_time,
        )
        .order_by(UserActivity.created_at.desc())
        .first()
    )
    if existing_recent is not None:
        return existing_recent

    entry = UserActivity(
        user_id=current_user.user_id,
        activity_type=payload.activity_type,
        company_name=cleaned_company,
        ticker=cleaned_ticker,
        market=cleaned_market,
        watchlist_id=resolved_wl_id,
        watchlist_name=cleaned_wl_name,
    )
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


@router.get(
    "/activity",
    response_model=list[UserActivityResponse],
)
def list_user_activity(
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Retrieve only the authenticated user's recent stock and watchlist workflow events."""
    return (
        db.query(UserActivity)
        .filter(UserActivity.user_id == current_user.user_id)
        .order_by(UserActivity.created_at.desc())
        .limit(limit)
        .all()
    )


@router.post(
    "/orchestrate",
    response_model=OrchestratorResearchResponse,
    summary="Execute unified Central Multi-Agent Research across Fundamental, Technical, and News & Sentiment Agents",
    status_code=status.HTTP_200_OK,
)
def orchestrate_stock_research(
    request: OrchestratorResearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Authenticated central research endpoint invoking Fundamental, Technical (+ optional Forecast),
    and News & Sentiment Agents concurrently, persisting execution inside user-owned research history.
    """
    try:
        result = run_central_research_orchestrator(
            ticker=request.ticker,
            market=request.market,
            company_name=request.company_name,
            analysis_period=request.analysis_period,
            news_window_days=request.news_window_days,
            news_max_items_per_source=request.news_max_items_per_source,
            include_technical_series=request.include_technical_series,
            include_forecast=request.include_forecast,
            forecast_horizon=request.forecast_horizon,
            include_news_items=request.include_news_items,
            include_risk=request.include_risk,
            agent_timeout_sec=request.agent_timeout_sec,
            persist=request.persist_history,
            db=db,
            user_id=current_user.user_id,
        )
    except Exception as exc:
        logger.error(f"Unexpected exception orchestrating research for {request.ticker}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "orchestrator": "Central Multi-Agent Orchestrator",
                "orchestration_status": "INTERNAL_ERROR",
                "disclaimer": ORCHESTRATOR_DISCLAIMER,
                "error_code": "INTERNAL_ERROR",
                "error": "An unexpected error occurred during multi-agent orchestration.",
            },
        )

    if not result.get("success"):
        err_code = result.get("error_code")
        http_status = (
            status.HTTP_400_BAD_REQUEST
            if err_code == "INVALID_SYMBOL"
            else status.HTTP_502_BAD_GATEWAY
        )
        return JSONResponse(status_code=http_status, content=result)
    return JSONResponse(status_code=status.HTTP_200_OK, content=result)
