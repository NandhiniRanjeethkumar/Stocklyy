import uuid

from sqlalchemy import Column, DateTime, ForeignKey, Index, String, func
from sqlalchemy.dialects.postgresql import UUID

from app.core.database import Base


class UserActivity(Base):
    __tablename__ = "user_activity_history"
    __table_args__ = (
        Index("ix_user_activity_history_user_created", "user_id", "created_at"),
    )

    activity_id = Column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4,
    )

    user_id = Column(
        UUID(as_uuid=True),
        ForeignKey("users.user_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    activity_type = Column(String(40), nullable=False)
    company_name = Column(String(255), nullable=False)
    ticker = Column(String(80), nullable=False)
    market = Column(String(40), nullable=True)

    watchlist_id = Column(
        UUID(as_uuid=True),
        ForeignKey("user_watchlists.watchlist_id", ondelete="SET NULL"),
        nullable=True,
    )
    watchlist_name = Column(String(120), nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
