from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..analysis.compare import compare_stocks
from ..data.search import live_search
from ..database import get_db
from ..deps import get_current_user
from ..models import CustomWatchlist, CustomWatchlistItem, SavedStock, User
from ..schemas import (
    CompareStocksIn,
    CustomWatchlistIn,
    CustomWatchlistItemOut,
    CustomWatchlistOut,
    Market,
    StockOut,
    WatchlistIn,
    WatchlistOut,
)
from ..stocks import find_stock, search_stocks

router = APIRouter(prefix="/api", tags=["stocks"])


@router.get("/stocks/search", response_model=list[StockOut])
def search(
    q: str = Query(min_length=1, max_length=50),
    market: Market | None = None,
    user: User = Depends(get_current_user),
):
    """Search the validated ticker list by company name or ticker."""
    return search_stocks(q, market)


@router.get("/watchlist", response_model=list[WatchlistOut])
def list_watchlist(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    """Only the logged-in user's saved stocks."""
    stmt = (
        select(SavedStock)
        .where(SavedStock.user_id == user.id)
        .order_by(SavedStock.created_at.desc(), SavedStock.id.desc())
    )
    return db.scalars(stmt).all()


@router.post("/watchlist", response_model=WatchlistOut, status_code=status.HTTP_201_CREATED)
def add_to_watchlist(
    payload: WatchlistIn, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    stock = find_stock(payload.market, payload.ticker)
    if stock is None:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND, "That stock isn't in the supported list for this market."
        )

    exists = db.scalar(
        select(SavedStock.id).where(
            SavedStock.user_id == user.id,
            SavedStock.market == stock["market"],
            SavedStock.ticker == stock["ticker"],
        )
    )
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already in your watchlist.")

    saved = SavedStock(
        user_id=user.id,  # from the verified JWT, never from the request
        ticker=stock["ticker"],
        company_name=stock["company_name"],
        market=stock["market"],
    )
    db.add(saved)
    try:
        db.commit()
    except IntegrityError:  # double-click / simultaneous requests: the DB constraint wins
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already in your watchlist.")
    return saved


@router.delete("/watchlist/{saved_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_watchlist(
    saved_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)
):
    saved = db.scalar(
        select(SavedStock).where(SavedStock.id == saved_id, SavedStock.user_id == user.id)
    )
    if saved is None:  # someone else's entry looks exactly like a missing one
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Saved stock not found.")
    db.delete(saved)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- Custom Watchlists & Side-by-Side Comparison ----------


def _serialize_custom_watchlist(wl: CustomWatchlist, items: list[CustomWatchlistItem]) -> dict:
    return {
        "id": wl.id,
        "name": wl.name,
        "description": wl.description,
        "created_at": wl.created_at,
        "items": items,
    }


def _resolve_stock_for_custom_watchlist(market: str, ticker: str) -> dict:
    stock = find_stock(market, ticker)
    if stock is not None:
        return stock
    for candidate in live_search(ticker, market):
        if candidate["market"] == market and candidate["ticker"].upper() == ticker.upper():
            return candidate
    raise HTTPException(status.HTTP_404_NOT_FOUND, "That stock isn't in the supported list for this market.")


@router.get("/watchlists", response_model=list[CustomWatchlistOut])
def list_custom_watchlists(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lists = db.scalars(
        select(CustomWatchlist)
        .where(CustomWatchlist.user_id == user.id)
        .order_by(CustomWatchlist.created_at.desc(), CustomWatchlist.id.desc())
    ).all()
    if not lists:
        return []
    items = db.scalars(
        select(CustomWatchlistItem)
        .where(CustomWatchlistItem.user_id == user.id)
        .order_by(CustomWatchlistItem.created_at.desc(), CustomWatchlistItem.id.desc())
    ).all()
    by_wl: dict[int, list[CustomWatchlistItem]] = {}
    for item in items:
        by_wl.setdefault(item.watchlist_id, []).append(item)
    return [_serialize_custom_watchlist(wl, by_wl.get(wl.id, [])) for wl in lists]


@router.post("/watchlists", response_model=CustomWatchlistOut, status_code=status.HTTP_201_CREATED)
def create_custom_watchlist(
    payload: CustomWatchlistIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    exists = db.scalar(
        select(CustomWatchlist.id).where(
            CustomWatchlist.user_id == user.id,
            CustomWatchlist.name == payload.name,
        )
    )
    if exists is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "A watchlist with that name already exists.")
    wl = CustomWatchlist(user_id=user.id, name=payload.name, description=payload.description)
    db.add(wl)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A watchlist with that name already exists.")
    db.refresh(wl)
    return _serialize_custom_watchlist(wl, [])


@router.patch("/watchlists/{watchlist_id}", response_model=CustomWatchlistOut)
def update_custom_watchlist(
    watchlist_id: int,
    payload: CustomWatchlistIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CustomWatchlist).where(CustomWatchlist.id == watchlist_id, CustomWatchlist.user_id == user.id)
    )
    if wl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Custom watchlist not found.")
    wl.name = payload.name
    wl.description = payload.description
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "A watchlist with that name already exists.")
    db.refresh(wl)
    items = db.scalars(
        select(CustomWatchlistItem)
        .where(CustomWatchlistItem.watchlist_id == wl.id, CustomWatchlistItem.user_id == user.id)
        .order_by(CustomWatchlistItem.created_at.desc(), CustomWatchlistItem.id.desc())
    ).all()
    return _serialize_custom_watchlist(wl, list(items))


@router.delete("/watchlists/{watchlist_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_custom_watchlist(
    watchlist_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CustomWatchlist).where(CustomWatchlist.id == watchlist_id, CustomWatchlist.user_id == user.id)
    )
    if wl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Custom watchlist not found.")
    db.delete(wl)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/watchlists/{watchlist_id}/items",
    response_model=CustomWatchlistItemOut,
    status_code=status.HTTP_201_CREATED,
)
def add_item_to_custom_watchlist(
    watchlist_id: int,
    payload: WatchlistIn,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    wl = db.scalar(
        select(CustomWatchlist.id).where(CustomWatchlist.id == watchlist_id, CustomWatchlist.user_id == user.id)
    )
    if wl is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Custom watchlist not found.")
    stock = _resolve_stock_for_custom_watchlist(payload.market, payload.ticker)
    item = CustomWatchlistItem(
        watchlist_id=watchlist_id,
        user_id=user.id,
        ticker=stock["ticker"],
        company_name=stock["company_name"][:100],
        market=stock["market"],
    )
    db.add(item)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Already in this watchlist.")
    db.refresh(item)
    return item


@router.delete("/watchlists/{watchlist_id}/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_item_from_custom_watchlist(
    watchlist_id: int,
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.scalar(
        select(CustomWatchlistItem).where(
            CustomWatchlistItem.id == item_id,
            CustomWatchlistItem.watchlist_id == watchlist_id,
            CustomWatchlistItem.user_id == user.id,
        )
    )
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Watchlist item not found.")
    db.delete(item)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/stocks/compare")
def compare_watchlist_stocks(
    payload: CompareStocksIn,
    user: User = Depends(get_current_user),
):
    """Compare 2-5 companies across return series, fundamentals, technicals, risk, and sentiment."""
    try:
        targets = [(item.market, item.ticker) for item in payload.items]
        return compare_stocks(targets, payload.period)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc))
