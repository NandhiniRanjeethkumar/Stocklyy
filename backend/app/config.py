import logging
import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

_log = logging.getLogger(__name__)


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes"}


def _parse_csv(name: str, default: str) -> list[str]:
    return [item.strip() for item in os.getenv(name, default).split(",") if item.strip()]


def _normalize_database_url(url: str) -> str:
    """Ensure Neon/Vercel/Render postgres URLs use the psycopg2 SQLAlchemy driver."""
    cleaned = url.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg2://" + cleaned[len("postgres://") :]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg2://" + cleaned[len("postgresql://") :]
    return cleaned


def _default_public_url() -> str:
    prod_host = os.getenv("VERCEL_PROJECT_PRODUCTION_URL", "").strip()
    if prod_host:
        return f"https://{prod_host}"
    preview_host = os.getenv("VERCEL_URL", "").strip()
    if preview_host:
        return f"https://{preview_host}"
    return "http://localhost:5173"


def _parse_cors_origins(public_url: str) -> list[str]:
    origins = _parse_csv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")
    safe = [o for o in origins if o != "*"]
    if len(safe) != len(origins):
        _log.warning("Wildcard '*' in CORS_ORIGINS ignored because allow_credentials=True requires explicit origins.")
    for candidate in (
        public_url,
        f"https://{os.getenv('VERCEL_URL', '').strip()}" if os.getenv("VERCEL_URL", "").strip() else "",
    ):
        if candidate and candidate not in safe:
            safe.append(candidate)
    return safe or ["http://localhost:5173"]


_PUBLIC_URL = (os.getenv("PUBLIC_URL", "").strip() or _default_public_url()).rstrip("/")
_IS_SERVERLESS = bool(os.getenv("VERCEL") or os.getenv("AWS_LAMBDA_FUNCTION_NAME"))


class Settings:
    IS_SERVERLESS: bool = _IS_SERVERLESS
    ENVIRONMENT: str = os.getenv(
        "ENVIRONMENT",
        "production" if _IS_SERVERLESS else "development",
    ).strip().lower() or "development"
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").strip().upper() or "INFO"

    DATABASE_URL: str = _normalize_database_url(
        os.getenv("DATABASE_URL")
        or os.getenv("POSTGRES_URL")
        or "postgresql+psycopg2://postgres:postgres@localhost:5432/stock_analyst"
    )

    # JWT
    JWT_SECRET: str = os.getenv("JWT_SECRET", "")
    JWT_ALGORITHM: str = "HS256"
    JWT_EXPIRE_MINUTES: int = int(os.getenv("JWT_EXPIRE_MINUTES", "60"))

    # bcrypt work factor (12 is a sensible default; tests lower it for speed)
    BCRYPT_ROUNDS: int = int(os.getenv("BCRYPT_ROUNDS", "12"))

    # Cost model (rule-based + local ML pipeline defaults to $0.00/report; configurable if paid LLM APIs added)
    REPORT_BASE_COST_USD: float = float(os.getenv("REPORT_BASE_COST_USD", "0.0"))
    LLM_COST_PER_1K_TOKENS_USD: float = float(os.getenv("LLM_COST_PER_1K_TOKENS_USD", "0.0"))

    # Password reset (optional SMTP; when SMTP_HOST is empty on localhost, local dev link is returned)
    RESET_TOKEN_EXPIRE_MINUTES: int = int(os.getenv("RESET_TOKEN_EXPIRE_MINUTES", "30"))
    SMTP_HOST: str = os.getenv("SMTP_HOST", "").strip()
    SMTP_PORT: int = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER: str = os.getenv("SMTP_USER", "").strip()
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "").strip()
    SMTP_FROM: str = os.getenv("SMTP_FROM", "").strip()
    SMTP_USE_TLS: bool = _bool("SMTP_USE_TLS", True)
    DEV_RETURN_RESET_LINK: bool = _bool(
        "DEV_RETURN_RESET_LINK",
        not bool(os.getenv("SMTP_HOST", "").strip()),
    )

    # Datasets / market-data providers (on read-only serverless hosts like Vercel, default cache to /tmp)
    _default_data_dir = (
        "/tmp/stock_analyst_data"
        if os.getenv("VERCEL")
        else str(Path(__file__).resolve().parents[1] / "data")
    )
    DATA_DIR: Path = Path(os.getenv("DATA_DIR", _default_data_dir))
    # SEC EDGAR requires a descriptive User-Agent with contact info, e.g. "Your Name you@example.com".
    # If empty, EDGAR is skipped and Yahoo Finance fundamentals are used instead.
    SEC_USER_AGENT: str = os.getenv("SEC_USER_AGENT", "").strip()
    HTTP_TIMEOUT: int = int(os.getenv("DATA_HTTP_TIMEOUT", "15"))

    # Social sign-in (all optional; a provider is enabled when its credentials are set).
    # PUBLIC_URL is the address users open in the browser (the frontend). Redirect URIs
    # registered with each provider are  PUBLIC_URL + /api/auth/oauth/<provider>/callback
    PUBLIC_URL: str = _PUBLIC_URL
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "").strip()
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "").strip()
    MICROSOFT_CLIENT_ID: str = os.getenv("MICROSOFT_CLIENT_ID", "").strip()
    MICROSOFT_CLIENT_SECRET: str = os.getenv("MICROSOFT_CLIENT_SECRET", "").strip()
    MICROSOFT_TENANT: str = os.getenv("MICROSOFT_TENANT", "common").strip() or "common"
    X_CLIENT_ID: str = os.getenv("X_CLIENT_ID", "").strip()
    X_CLIENT_SECRET: str = os.getenv("X_CLIENT_SECRET", "").strip()

    # Cookies, HTTPS & Security
    COOKIE_NAME: str = "access_token"
    CSRF_COOKIE_NAME: str = "csrf_token"
    CSRF_HEADER_NAME: str = "X-CSRF-Token"
    # Secure=True means the browser only sends the cookie over HTTPS.
    # Set COOKIE_SECURE=false ONLY for local http development.
    COOKIE_SECURE: bool = _bool("COOKIE_SECURE", True)
    COOKIE_SAMESITE: str = os.getenv("COOKIE_SAMESITE", "lax")
    FORCE_HTTPS: bool = _bool("FORCE_HTTPS", False)
    HSTS_MAX_AGE: int = int(os.getenv("HSTS_MAX_AGE", "31536000"))

    CORS_ORIGINS: list[str] = _parse_cors_origins(_PUBLIC_URL)


settings = Settings()

if len(settings.JWT_SECRET) < 32:
    raise RuntimeError(
        "JWT_SECRET must be set to a random string of at least 32 characters.\n"
        'Generate one with: python -c "import secrets; print(secrets.token_urlsafe(48))"'
    )
