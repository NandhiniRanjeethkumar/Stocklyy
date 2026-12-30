import os
import sys
import logging

# Ensure backend/ is on sys.path even when executed directly as `python backend/init_db.py`
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

os.environ.setdefault("DISABLE_SQLALCHEMY_CEXT", "1")

from sqlalchemy import create_engine
from app.config import settings
from app.database import engine as app_engine, normalize_database_url, Base
from app.models import (
    User,
    SavedStock,
    ResearchTask,
    ResearchReport,
    AgentResult,
    SourceDocument,
    UserPreference,
    MarketDataRecord,
    CompanyProfile,
    CompanyFinancial,
    DataValidationLog,
)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("init_db")


def get_migration_engine():
    """Prefer direct (unpooled) Postgres connection for DDL per Neon best practices."""
    direct_url = settings.DATABASE_URL_UNPOOLED
    if direct_url:
        return create_engine(
            normalize_database_url(direct_url),
            pool_pre_ping=True,
            connect_args={"connect_timeout": 10},
        )
    return app_engine


def init_database():
    migration_engine = get_migration_engine()
    logger.info(f"Target Database Engine URL: {migration_engine.url}")
    try:
        Base.metadata.create_all(bind=migration_engine)
        logger.info("Successfully created/verified tables:")
        logger.info("- users (user_id PK, full_name, email UNIQUE, password_hash, created_at)")
        logger.info("- saved_stocks (saved_stock_id PK, user_id FK, ticker, created_at, UNIQUE(user_id, ticker))")
        logger.info("- research_tasks (task_id PK, user_id FK, ticker, market, requested_period, status, created_at, completed_at)")
        logger.info("- user_preferences (preference_id PK, user_id FK UNIQUE, preferred_market, preferred_analysis_period, updated_at)")
        print("\nDatabase Schema Initialization Complete!")
    except Exception as e:
        logger.error(f"Failed to initialize database: {e}")
        sys.exit(1)

if __name__ == "__main__":
    init_database()

