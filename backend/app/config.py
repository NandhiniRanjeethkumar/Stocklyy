import os
from pathlib import Path
from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent

class Settings(BaseSettings):
    PROJECT_NAME: str = "Multi-Agent Stock Research Analyst"
    API_V1_STR: str = "/api/v1"
    SECRET_KEY: str = os.getenv("SECRET_KEY", "super-secret-jwt-key-for-stock-research-platform-2026")
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours
    
    # PostgreSQL connection (configurable via .env / root .env.local or environment)
    # Pooled connection for application queries (Neon DATABASE_URL)
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/stock_research"
    # Direct (unpooled) connection for schema initialization / migrations (Neon DATABASE_URL_UNPOOLED)
    DATABASE_URL_UNPOOLED: Optional[str] = None

    model_config = SettingsConfigDict(
        case_sensitive=True,
        extra="ignore",
        env_file=(
            str(PROJECT_ROOT / ".env.local"),
            str(PROJECT_ROOT / ".env"),
            str(BACKEND_DIR / ".env.local"),
            str(BACKEND_DIR / ".env"),
        ),
    )

settings = Settings()

