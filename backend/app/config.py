import os
import secrets
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = str(BASE_DIR / ".env")

# Record server boot timestamp to invalidate sessions from before server/system restart
SERVER_BOOT_TIME = datetime.now()
SERVER_INSTANCE_ID = secrets.token_hex(16)
_EPHEMERAL_DEV_SECRET = secrets.token_hex(32)


class Settings(BaseSettings):
    ENVIRONMENT: str = "development"  # development | production
    VERCEL: Optional[str] = None
    DATABASE_URL: str = "sqlite:///./stock_research.db"
    POSTGRES_URL: Optional[str] = None  # Vercel Postgres / Neon connection string
    SECRET_KEY: str = _EPHEMERAL_DEV_SECRET
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440  # 24 hours
    SESSION_INACTIVITY_MINUTES: int = 15     # 15 minutes inactivity timeout
    SESSION_COOKIE_NAME: str = "session_token"
    SESSION_COOKIE_SECURE: bool = False      # Auto-elevated in production HTTPS
    FORCE_HTTPS: bool = False
    LOG_LEVEL: str = "INFO"
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000,http://127.0.0.1:5173"
    ALLOWED_ORIGIN_REGEX: Optional[str] = r"https://.*\.vercel\.app"

    # Optional external API keys loaded strictly from environment variables (never hardcoded)
    OPENAI_API_KEY: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    ALPHA_VANTAGE_API_KEY: Optional[str] = None
    FINNHUB_API_KEY: Optional[str] = None
    NEWS_API_KEY: Optional[str] = None
    GOOGLE_CLIENT_ID: Optional[str] = None

    @property
    def is_production(self) -> bool:
        return self.ENVIRONMENT.strip().lower() == "production" or self.VERCEL == "1"

    @property
    def effective_cookie_secure(self) -> bool:
        return bool(self.SESSION_COOKIE_SECURE or self.is_production)

    @property
    def effective_cookie_samesite(self) -> str:
        return "none" if self.effective_cookie_secure else "lax"

    @property
    def resolved_database_url(self) -> str:
        raw_url = (
            self.POSTGRES_URL
            if self.POSTGRES_URL and (not self.DATABASE_URL or self.DATABASE_URL.startswith("sqlite"))
            else self.DATABASE_URL
        )
        if raw_url.startswith("postgres://"):
            raw_url = raw_url.replace("postgres://", "postgresql+psycopg2://", 1)
        elif raw_url.startswith("postgresql://") and "+psycopg2" not in raw_url:
            raw_url = raw_url.replace("postgresql://", "postgresql+psycopg2://", 1)
        return raw_url

    @property
    def cors_origins(self) -> List[str]:
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",") if origin.strip()]

    def get_masked_key_status(self) -> Dict[str, bool]:
        """Returns boolean presence flags for secrets/API keys without ever exposing raw values."""
        return {
            "secret_key_from_env": bool(os.getenv("SECRET_KEY") or self.SECRET_KEY != _EPHEMERAL_DEV_SECRET),
            "database_url_configured": bool(self.resolved_database_url),
            "openai_api_key_configured": bool(self.OPENAI_API_KEY),
            "gemini_api_key_configured": bool(self.GEMINI_API_KEY),
            "alpha_vantage_key_configured": bool(self.ALPHA_VANTAGE_API_KEY),
            "finnhub_key_configured": bool(self.FINNHUB_API_KEY),
            "news_api_key_configured": bool(self.NEWS_API_KEY),
            "google_client_id_configured": bool(self.GOOGLE_CLIENT_ID),
        }

    model_config = SettingsConfigDict(env_file=ENV_FILE, extra="ignore")


settings = Settings()
