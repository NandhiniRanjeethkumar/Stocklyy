"""
watchlists.py – FastAPI router for user-owned multi-watchlists (`/api/watchlists`).
"""

from __future__ import annotations

from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.schemas.watchlists import (
    WatchlistComparisonResponse,
    WatchlistCreateRequest,
    WatchlistDeleteResponse,
    WatchlistItemCreateRequest,
    WatchlistItemDeleteResponse,
    WatchlistItemResponse,
    WatchlistRenameRequest,
    WatchlistResponse,
)
from app.services.watchlist_service import (
    add_company_to_watchlist,
    compare_watchlist_companies,
    create_user_watchlist,
    delete_user_watchlist,
    get_user_watchlist,
    list_user_watchlists,
    remove_company_from_watchlist,
    rename_user_watchlist,
)


router = APIRouter()


@router.post(
    "",
    response_model=WatchlistResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new user watchlist",
)
def create_watchlist_endpoint(
    payload: WatchlistCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return create_user_watchlist(db=db, current_user=current_user, name=payload.name)


@router.get(
    "",
    response_model=List[WatchlistResponse],
    status_code=status.HTTP_200_OK,
    summary="List authenticated user's watchlists",
)
def list_watchlists_endpoint(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return list_user_watchlists(db=db, current_user=current_user)


@router.get(
    "/{watchlist_id}",
    response_model=WatchlistResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a single watchlist and its companies",
)
def get_watchlist_endpoint(
    watchlist_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return get_user_watchlist(db=db, current_user=current_user, watchlist_id=watchlist_id)


@router.patch(
    "/{watchlist_id}",
    response_model=WatchlistResponse,
    status_code=status.HTTP_200_OK,
    summary="Rename an owned watchlist",
)
def rename_watchlist_endpoint(
    watchlist_id: uuid.UUID,
    payload: WatchlistRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return rename_user_watchlist(
        db=db,
        current_user=current_user,
        watchlist_id=watchlist_id,
        new_name=payload.name,
    )


@router.delete(
    "/{watchlist_id}",
    response_model=WatchlistDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Delete an owned watchlist and its items",
)
def delete_watchlist_endpoint(
    watchlist_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return delete_user_watchlist(db=db, current_user=current_user, watchlist_id=watchlist_id)


@router.post(
    "/{watchlist_id}/items",
    response_model=WatchlistItemResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add a company to an owned watchlist",
)
def add_watchlist_item_endpoint(
    watchlist_id: uuid.UUID,
    payload: WatchlistItemCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return add_company_to_watchlist(
        db=db,
        current_user=current_user,
        watchlist_id=watchlist_id,
        ticker=payload.ticker,
        market=payload.market,
        company_name=payload.company_name,
    )


@router.delete(
    "/{watchlist_id}/items/{item_id}",
    response_model=WatchlistItemDeleteResponse,
    status_code=status.HTTP_200_OK,
    summary="Remove a company from an owned watchlist",
)
def remove_watchlist_item_endpoint(
    watchlist_id: uuid.UUID,
    item_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return remove_company_from_watchlist(
        db=db,
        current_user=current_user,
        watchlist_id=watchlist_id,
        item_id=item_id,
    )


@router.get(
    "/{watchlist_id}/compare",
    response_model=WatchlistComparisonResponse,
    status_code=status.HTTP_200_OK,
    summary="Compare watchlist companies using base-100 normalised series and Technical Agent analyses",
    responses={
        200: {"description": "Comparison data returned cleanly (including partial or empty states)"},
        400: {"description": "All companies failed data validation / insufficient history"},
        401: {"description": "Authentication required"},
        404: {"description": "Watchlist not found or all tickers not found"},
        422: {"description": "Invalid query parameter or watchlist UUID"},
        502: {"description": "All market data providers failed or timed out"},
    },
)
def compare_watchlist_endpoint(
    watchlist_id: uuid.UUID,
    period: str = Query(default="2y", description="Lookback period (1y, 2y, or 5y) ensuring indicator warm-up."),
    series_limit: Optional[int] = Query(default=None, ge=1, le=2000, description="Optional trailing bar limit after warm-up."),
    include_individual_series: bool = Query(default=True, description="Include per-company Technical Agent chart_series."),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    http_status, payload = compare_watchlist_companies(
        db=db,
        current_user=current_user,
        watchlist_id=watchlist_id,
        period=period,
        series_limit=series_limit,
        include_individual_series=include_individual_series,
    )
    return JSONResponse(status_code=http_status, content=payload)
