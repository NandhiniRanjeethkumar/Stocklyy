"""
user_watchlist.py
=================
SQLAlchemy ORM models for multiple private user-created watchlists
(`user_watchlists` and `watchlist_items`).

Coexists cleanly with legacy `backend/app/models/watchlist.py` without
altering or deleting legacy user watchlist data.
"""

from __future__ import annotations

import uuid
from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


class UserWatchlist(Base):
    __tablename__ = "user_watchlists"

    __table_args__ = (
        Index("ix_user_watchlists_user_id", "user_id"),
        Index(
            "uq_user_watchlists_user_lower_name",
            "user_id",
            text("LOWER(name)"),
            unique=True,
        ),
    )

    watchlist_id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
    )

    name = Column(
        String(80),
        nullable=False,
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    items = relationship(
        "WatchlistItem",
        back_populates="watchlist",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="WatchlistItem.added_at.asc()",
    )


class WatchlistItem(Base):
    __tablename__ = "watchlist_items"

    __table_args__ = (
        Index("ix_watchlist_items_watchlist_id", "watchlist_id"),
        UniqueConstraint(
            "watchlist_id",
            "ticker",
            "market",
            name="uq_watchlist_items_watchlist_ticker_market",
        ),
    )

    item_id = Column(
        Uuid(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    watchlist_id = Column(
        Uuid(as_uuid=True),
        ForeignKey("user_watchlists.watchlist_id", ondelete="CASCADE"),
        nullable=False,
    )

    ticker = Column(
        String(30),
        nullable=False,
    )

    market = Column(
        String(20),
        nullable=False,
    )

    company_name = Column(
        String(255),
        nullable=False,
    )

    added_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    watchlist = relationship(
        "UserWatchlist",
        back_populates="items",
    )
