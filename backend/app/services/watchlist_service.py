"""
watchlist_service.py
====================
Business logic and PostgreSQL/SQLAlchemy CRUD operations for user-owned
multi-watchlists (`/api/watchlists`).

Security & Data Rules:
  - Always derives owner `user_id` exclusively from authenticated `current_user`.
  - Never accesses or exposes watchlists belonging to another user (uniform 404).
  - Never fetches external market prices during CRUD operations.
  - Reuses `resolve_symbol_and_market` for deterministic market-aware ticker
    normalization without fabricating company names.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.user import User
from app.models.user_watchlist import UserWatchlist, WatchlistItem
from app.services.fundamental_agent_service import sanitize_for_strict_json
from app.services.technical_agent_service import (
    analyze_stock_technicals,
    resolve_symbol_and_market,
)


MAX_WATCHLISTS_PER_USER = 25
MAX_ITEMS_PER_WATCHLIST = 50
MAX_COMPARE_COMPANIES = 20
ALLOWED_COMPARE_PERIODS = {"1y", "2y", "5y"}


def _iso_dt(dt: Optional[datetime]) -> str:
    if dt is None:
        return datetime.now(timezone.utc).isoformat()
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.isoformat()


def _serialize_item(item: WatchlistItem) -> Dict[str, Any]:
    return {
        "item_id": str(item.item_id),
        "watchlist_id": str(item.watchlist_id),
        "ticker": item.ticker,
        "market": item.market,
        "company_name": item.company_name,
        "added_at": _iso_dt(item.added_at),
    }


def _serialize_watchlist(wl: UserWatchlist) -> Dict[str, Any]:
    items = [_serialize_item(it) for it in (wl.items or [])]
    return {
        "watchlist_id": str(wl.watchlist_id),
        "name": wl.name,
        "item_count": len(items),
        "supports_comparison": len(items) >= 2,
        "created_at": _iso_dt(wl.created_at),
        "updated_at": _iso_dt(wl.updated_at),
        "items": items,
    }


def _get_owned_watchlist_or_404(
    db: Session,
    watchlist_id: uuid.UUID,
    user_id: uuid.UUID,
) -> UserWatchlist:
    wl = (
        db.query(UserWatchlist)
        .filter(
            UserWatchlist.watchlist_id == watchlist_id,
            UserWatchlist.user_id == user_id,
        )
        .first()
    )
    if wl is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watchlist not found.",
        )
    return wl


def create_user_watchlist(
    db: Session,
    current_user: User,
    name: str,
) -> Dict[str, Any]:
    """Create a new private watchlist owned by `current_user`."""
    count = (
        db.query(func.count(UserWatchlist.watchlist_id))
        .filter(UserWatchlist.user_id == current_user.user_id)
        .scalar()
        or 0
    )
    if count >= MAX_WATCHLISTS_PER_USER:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum of {MAX_WATCHLISTS_PER_USER} watchlists per user reached.",
        )

    duplicate = (
        db.query(UserWatchlist)
        .filter(
            UserWatchlist.user_id == current_user.user_id,
            func.lower(UserWatchlist.name) == name.lower(),
        )
        .first()
    )
    if duplicate is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists.",
        )

    now = datetime.now(timezone.utc)
    wl = UserWatchlist(
        watchlist_id=uuid.uuid4(),
        user_id=current_user.user_id,
        name=name,
        created_at=now,
        updated_at=now,
    )
    db.add(wl)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists.",
        )
    db.refresh(wl)
    return _serialize_watchlist(wl)


def list_user_watchlists(db: Session, current_user: User) -> List[Dict[str, Any]]:
    """Return all watchlists owned exclusively by `current_user`."""
    watchlists = (
        db.query(UserWatchlist)
        .filter(UserWatchlist.user_id == current_user.user_id)
        .order_by(UserWatchlist.created_at.asc(), UserWatchlist.name.asc())
        .all()
    )
    return [_serialize_watchlist(wl) for wl in watchlists]


def get_user_watchlist(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
) -> Dict[str, Any]:
    """Retrieve a single watchlist owned by `current_user` with its companies."""
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)
    return _serialize_watchlist(wl)


def rename_user_watchlist(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
    new_name: str,
) -> Dict[str, Any]:
    """Rename a watchlist after verifying ownership and case-insensitive uniqueness."""
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)

    conflict = (
        db.query(UserWatchlist)
        .filter(
            UserWatchlist.user_id == current_user.user_id,
            func.lower(UserWatchlist.name) == new_name.lower(),
            UserWatchlist.watchlist_id != wl.watchlist_id,
        )
        .first()
    )
    if conflict is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists.",
        )

    wl.name = new_name
    wl.updated_at = datetime.now(timezone.utc)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A watchlist with this name already exists.",
        )
    db.refresh(wl)
    return _serialize_watchlist(wl)


def delete_user_watchlist(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
) -> Dict[str, str]:
    """Delete an owned watchlist and cascade-delete all of its companies."""
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)
    deleted_id = str(wl.watchlist_id)
    db.delete(wl)
    db.commit()
    return {
        "message": "Watchlist deleted successfully.",
        "watchlist_id": deleted_id,
    }


def add_company_to_watchlist(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
    ticker: str,
    market: Optional[str],
    company_name: str,
) -> Dict[str, Any]:
    """
    Validate market/ticker via canonical project normalizer and add company to an
    owned watchlist without fetching live prices or fabricating company details.
    """
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)

    try:
        normalized_ticker, resolved_market = resolve_symbol_and_market(ticker, market)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
            if hasattr(status, "HTTP_422_UNPROCESSABLE_CONTENT")
            else status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )

    item_count = (
        db.query(func.count(WatchlistItem.item_id))
        .filter(WatchlistItem.watchlist_id == wl.watchlist_id)
        .scalar()
        or 0
    )
    if item_count >= MAX_ITEMS_PER_WATCHLIST:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Maximum of {MAX_ITEMS_PER_WATCHLIST} companies per watchlist reached.",
        )

    existing = (
        db.query(WatchlistItem)
        .filter(
            WatchlistItem.watchlist_id == wl.watchlist_id,
            WatchlistItem.ticker == normalized_ticker,
            WatchlistItem.market == resolved_market,
        )
        .first()
    )
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{normalized_ticker} ({resolved_market}) already exists in this watchlist.",
        )

    now = datetime.now(timezone.utc)
    item = WatchlistItem(
        item_id=uuid.uuid4(),
        watchlist_id=wl.watchlist_id,
        ticker=normalized_ticker,
        market=resolved_market,
        company_name=company_name,
        added_at=now,
    )
    wl.updated_at = now
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"{normalized_ticker} ({resolved_market}) already exists in this watchlist.",
        )
    db.refresh(item)
    return _serialize_item(item)


def remove_company_from_watchlist(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
    item_id: uuid.UUID,
) -> Dict[str, str]:
    """Remove a company from an owned watchlist after verifying both IDs belong to `current_user`."""
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)

    item = (
        db.query(WatchlistItem)
        .filter(
            WatchlistItem.item_id == item_id,
            WatchlistItem.watchlist_id == wl.watchlist_id,
        )
        .first()
    )
    if item is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found in this watchlist.",
        )

    deleted_item_id = str(item.item_id)
    wl.updated_at = datetime.now(timezone.utc)
    db.delete(item)
    db.commit()
    return {
        "message": "Company removed from watchlist.",
        "watchlist_id": str(wl.watchlist_id),
        "item_id": deleted_item_id,
    }


def _normalise_company_series(
    item_meta: Dict[str, Any],
    tech_res: Dict[str, Any],
) -> Optional[Tuple[Dict[str, Any], Dict[str, float]]]:
    """
    Compute base-100 normalised series from Technical Agent `chart_series`
    (auto_adjust=True closes). Never fabricates missing prices.
    """
    raw_series = tech_res.get("chart_series") or []
    valid_bars = [
        pt for pt in raw_series
        if pt.get("date") is not None
        and pt.get("close") is not None
        and float(pt["close"]) > 0.0
    ]
    if not valid_bars:
        return None

    base_bar = valid_bars[0]
    start_close = float(base_bar["close"])
    points: List[Dict[str, Any]] = []
    date_map: Dict[str, float] = {}

    for pt in valid_bars:
        close_val = float(pt["close"])
        norm_val = (close_val / start_close) * 100.0
        pct_change = ((close_val / start_close) - 1.0) * 100.0
        d_str = str(pt["date"])
        date_map[d_str] = norm_val
        points.append({
            "date": d_str,
            "normalised_value": norm_val,
            "pct_change_from_start": pct_change,
        })

    latest_bar = valid_bars[-1]
    latest_close = float(latest_bar["close"])
    norm_entry = {
        "item_id": item_meta["item_id"],
        "ticker": item_meta["ticker"],
        "market": item_meta["market"],
        "company_name": item_meta["company_name"],
        "first_valid_date": str(base_bar["date"]),
        "latest_valid_date": str(latest_bar["date"]),
        "starting_adjusted_close": start_close,
        "latest_adjusted_close": latest_close,
        "period_return_pct": ((latest_close / start_close) - 1.0) * 100.0,
        "observation_count": len(points),
        "missing_timeline_dates_count": 0,  # backfilled once union timeline is known
        "points": points,
    }
    return norm_entry, date_map


def compare_watchlist_companies(
    db: Session,
    current_user: User,
    watchlist_id: uuid.UUID,
    period: str = "2y",
    series_limit: Optional[int] = None,
    include_individual_series: bool = True,
) -> Tuple[int, Dict[str, Any]]:
    """
    Retrieve historical technical data (via Technical Agent `include_series=True`)
    for every company in a user-owned watchlist and prepare base-100 normalised
    comparison series alongside per-company technical analysis outputs.
    Returns `(http_status_code, strict_json_payload)`.
    """
    wl = _get_owned_watchlist_or_404(db, watchlist_id, current_user.user_id)

    clean_period = (period or "2y").strip().lower()
    if clean_period not in ALLOWED_COMPARE_PERIODS:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT
            if hasattr(status, "HTTP_422_UNPROCESSABLE_CONTENT")
            else status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid period '{clean_period}'. Choose from: {', '.join(sorted(ALLOWED_COMPARE_PERIODS))}.",
        )

    normalisation_meta = {
        "base_value": 100.0,
        "formula": "normalised_value = (current_adjusted_close / first_valid_adjusted_close) * 100.0",
        "price_basis": "auto_adjust=True (corporate-action adjusted daily closes)",
        "missing_date_policy": "no_price_fabrication_preserve_null",
        "scale_separation_note": (
            "Normalised series use a common 100.0 starting index for relative comparison; "
            "raw prices and technical indicators are returned separately per company."
        ),
    }

    stored_items = list(wl.items or [])
    if len(stored_items) == 0:
        return status.HTTP_200_OK, sanitize_for_strict_json({
            "success": True,
            "watchlist_id": str(wl.watchlist_id),
            "watchlist_name": wl.name,
            "period": clean_period,
            "series_limit": series_limit,
            "comparison_status": "EMPTY_WATCHLIST",
            "comparison_ready": False,
            "message": "This watchlist contains no companies. Add at least two companies to compare relative performance.",
            "total_items": 0,
            "succeeded_count": 0,
            "failed_count": 0,
            "normalisation_metadata": normalisation_meta,
            "comparison_dates": [],
            "normalised_series": [],
            "aligned_timeline": [],
            "companies": [],
        })

    if len(stored_items) > MAX_COMPARE_COMPANIES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Watchlist contains {len(stored_items)} items; maximum {MAX_COMPARE_COMPANIES} companies can be compared per request.",
        )

    # Validate & deduplicate stored ticker items before calling Technical Agent
    prepared_items: List[Dict[str, Any]] = []
    seen_pairs = set()
    for it in stored_items:
        raw_ticker = (it.ticker or "").strip()
        raw_market = (it.market or "").strip()
        base_entry: Dict[str, Any] = {
            "item_id": str(it.item_id),
            "stored_ticker": raw_ticker,
            "ticker": raw_ticker.upper(),
            "market": raw_market.upper(),
            "company_name": it.company_name,
            "fetch": False,
            "pre_error_code": None,
            "pre_error": None,
        }
        try:
            norm_ticker, norm_market = resolve_symbol_and_market(raw_ticker, raw_market or None)
        except ValueError as exc:
            base_entry["pre_error_code"] = "INVALID_STORED_ITEM"
            base_entry["pre_error"] = f"Invalid stored company symbol or market: {exc}"
            prepared_items.append(base_entry)
            continue

        pair_key = (norm_ticker, norm_market)
        if pair_key in seen_pairs:
            base_entry["ticker"] = norm_ticker
            base_entry["market"] = norm_market
            base_entry["pre_error_code"] = "DUPLICATE_STORED_ITEM"
            base_entry["pre_error"] = f"Duplicate stored watchlist entry for {norm_ticker} ({norm_market}) skipped."
            prepared_items.append(base_entry)
            continue

        seen_pairs.add(pair_key)
        base_entry["ticker"] = norm_ticker
        base_entry["market"] = norm_market
        base_entry["fetch"] = True
        prepared_items.append(base_entry)

    def _run_one(entry: Dict[str, Any]) -> Dict[str, Any]:
        try:
            return analyze_stock_technicals(
                symbol=entry["ticker"],
                market=entry["market"],
                period=clean_period,
                include_series=True,
                series_limit=series_limit,
            )
        except Exception:
            return {
                "success": False,
                "error_code": "PROVIDER_ERROR",
                "error": f"Unexpected failure retrieving technical data for {entry['ticker']}.",
            }

    to_fetch = [e for e in prepared_items if e["fetch"]]
    fetched_map: Dict[str, Dict[str, Any]] = {}
    if len(to_fetch) == 1:
        fetched_map[to_fetch[0]["item_id"]] = _run_one(to_fetch[0])
    elif len(to_fetch) > 1:
        max_w = min(4, len(to_fetch))
        with ThreadPoolExecutor(max_workers=max_w) as pool:
            futures = {e["item_id"]: pool.submit(_run_one, e) for e in to_fetch}
            for item_id, fut in futures.items():
                fetched_map[item_id] = fut.result()

    companies_out: List[Dict[str, Any]] = []
    normalised_series: List[Dict[str, Any]] = []
    per_company_date_maps: Dict[str, Dict[str, float]] = {}
    all_dates_set = set()
    failure_codes: List[str] = []

    for entry in prepared_items:
        if not entry["fetch"]:
            err_code = entry["pre_error_code"] or "INVALID_STORED_ITEM"
            failure_codes.append(err_code)
            companies_out.append({
                "item_id": entry["item_id"],
                "ticker": entry["ticker"],
                "stored_ticker": entry["stored_ticker"],
                "market": entry["market"],
                "company_name": entry["company_name"],
                "status": "FAILED",
                "error_code": err_code,
                "error": entry["pre_error"],
                "technical_analysis": None,
            })
            continue

        tech_res = fetched_map.get(entry["item_id"]) or {}
        if not tech_res.get("success"):
            err_code = tech_res.get("error_code") or "PROVIDER_ERROR"
            err_msg = tech_res.get("error") or f"Failed to retrieve technical analysis for {entry['ticker']}."
            failure_codes.append(err_code)
            companies_out.append({
                "item_id": entry["item_id"],
                "ticker": entry["ticker"],
                "stored_ticker": entry["stored_ticker"],
                "market": entry["market"],
                "company_name": entry["company_name"],
                "status": "FAILED",
                "error_code": err_code,
                "error": err_msg,
                "technical_analysis": None,
            })
            continue

        norm_result = _normalise_company_series(entry, tech_res)
        if norm_result is None:
            failure_codes.append("EMPTY_DATASET")
            companies_out.append({
                "item_id": entry["item_id"],
                "ticker": entry["ticker"],
                "stored_ticker": entry["stored_ticker"],
                "market": entry["market"],
                "company_name": entry["company_name"],
                "status": "FAILED",
                "error_code": "EMPTY_DATASET",
                "error": f"No valid positive adjusted close bars returned for {entry['ticker']}.",
                "technical_analysis": None,
            })
            continue

        norm_entry, date_map = norm_result
        normalised_series.append(norm_entry)
        per_company_date_maps[entry["ticker"]] = date_map
        all_dates_set.update(date_map.keys())

        tech_copy = dict(tech_res)
        if not include_individual_series:
            tech_copy.pop("chart_series", None)
            tech_copy.pop("chart_series_metadata", None)

        companies_out.append({
            "item_id": entry["item_id"],
            "ticker": entry["ticker"],
            "stored_ticker": entry["stored_ticker"],
            "market": entry["market"],
            "company_name": entry["company_name"],
            "status": "OK",
            "error_code": None,
            "error": None,
            "technical_analysis": tech_copy,
        })

    comparison_dates = sorted(all_dates_set)
    for ns in normalised_series:
        ns["missing_timeline_dates_count"] = max(0, len(comparison_dates) - ns["observation_count"])

    # Aligned calendar rows strictly preserving missing dates as None/null (never fabricated)
    active_tickers = [ns["ticker"] for ns in normalised_series]
    aligned_timeline: List[Dict[str, Any]] = []
    for d in comparison_dates:
        aligned_timeline.append({
            "date": d,
            "values": {t: per_company_date_maps[t].get(d) for t in active_tickers},
        })

    succeeded_count = len(normalised_series)
    failed_count = len(companies_out) - succeeded_count
    total_items = len(companies_out)

    if succeeded_count == 0:
        success_flag = False
        comp_status = "ALL_COMPANIES_FAILED"
        comp_ready = False
        msg = "Unable to retrieve valid historical market data for any company in this watchlist."
        if any(c in ("TIMEOUT", "PROVIDER_ERROR") for c in failure_codes):
            http_status = status.HTTP_502_BAD_GATEWAY
        elif all(c in ("NOT_FOUND", "EMPTY_DATASET") for c in failure_codes):
            http_status = status.HTTP_404_NOT_FOUND
        else:
            http_status = status.HTTP_400_BAD_REQUEST
    elif failed_count > 0:
        success_flag = True
        comp_status = "PARTIAL_SUCCESS"
        comp_ready = succeeded_count >= 2
        msg = f"Comparison generated with partial provider/data failures: {succeeded_count} succeeded, {failed_count} failed."
        http_status = status.HTTP_200_OK
    elif succeeded_count < 2:
        success_flag = True
        comp_status = "INSUFFICIENT_COMPANIES"
        comp_ready = False
        msg = "Only one company succeeded; add at least two valid companies for multi-company comparison."
        http_status = status.HTTP_200_OK
    else:
        success_flag = True
        comp_status = "READY"
        comp_ready = True
        msg = None
        http_status = status.HTTP_200_OK

    return http_status, sanitize_for_strict_json({
        "success": success_flag,
        "watchlist_id": str(wl.watchlist_id),
        "watchlist_name": wl.name,
        "period": clean_period,
        "series_limit": series_limit,
        "comparison_status": comp_status,
        "comparison_ready": comp_ready,
        "message": msg,
        "total_items": total_items,
        "succeeded_count": succeeded_count,
        "failed_count": failed_count,
        "normalisation_metadata": normalisation_meta,
        "comparison_dates": comparison_dates,
        "normalised_series": normalised_series,
        "aligned_timeline": aligned_timeline,
        "companies": companies_out,
    })
