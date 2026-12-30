import os
os.environ["DISABLE_SQLALCHEMY_CEXT"] = "1"
import logging
from sqlalchemy import create_engine, event
from sqlalchemy.engine import make_url
from sqlalchemy.orm import declarative_base, sessionmaker
from app.config import settings

logger = logging.getLogger("stock_research.database")
logging.basicConfig(level=logging.INFO)


def normalize_database_url(url: str) -> str:
    """Normalize pasted or legacy Postgres URLs for SQLAlchemy 2.x."""
    cleaned = url.strip()
    if cleaned.startswith("DATABASE_URL="):
        cleaned = cleaned[len("DATABASE_URL="):].strip()
    if (cleaned.startswith('"') and cleaned.endswith('"')) or (cleaned.startswith("'") and cleaned.endswith("'")):
        cleaned = cleaned[1:-1].strip()
    if cleaned.startswith("postgres://"):
        cleaned = "postgresql://" + cleaned[len("postgres://"):]
    return cleaned


DATABASE_URL = normalize_database_url(settings.DATABASE_URL)
engine = None
DB_FALLBACK_REASON = None

if DATABASE_URL.startswith("postgresql"):
    safe_url = str(make_url(DATABASE_URL))
    try:
        temp_engine = create_engine(
            DATABASE_URL,
            pool_pre_ping=True,
            pool_recycle=300,
            connect_args={"connect_timeout": 10}
        )
        with temp_engine.connect() as conn:
            logger.info(f"Successfully connected to PostgreSQL database ({safe_url})!")
        engine = temp_engine
    except Exception as e:
        DB_FALLBACK_REASON = f"{type(e).__name__}: {e}"
        logger.warning(
            f"PostgreSQL connection to {safe_url} failed ({DB_FALLBACK_REASON}). "
            "Using SQLite database 'sqlite:///./stock_research.db' for continuous availability."
        )
        backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        sqlite_file = os.path.join(backend_dir, "stock_research.db").replace("\\", "/")
        engine = create_engine(f"sqlite:///{sqlite_file}", connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

if engine.dialect.name == "sqlite":
    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
