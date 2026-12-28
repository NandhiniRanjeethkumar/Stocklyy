import os
import sys
from contextlib import asynccontextmanager

_BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

if os.getenv("VERCEL"):
    os.environ.setdefault("MPLCONFIGDIR", "/tmp/.matplotlib")
    os.environ.setdefault("XDG_CACHE_HOME", "/tmp/.cache")
    try:
        import yfinance as yf
        os.makedirs("/tmp/py-yfinance", exist_ok=True)
        yf.set_tz_cache_location("/tmp/py-yfinance")
    except Exception:
        pass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from database.connection import Base, engine
import models.user  # noqa: F401 - register ORM models for metadata creation

from routers.auth import router as auth_router
from routers.research import router as research_router
from routers.google_auth import router as google_auth_router
from routers.stocks import router as stocks_router
from routers.watchlist import router as watchlist_router
from routers.preferences import router as preferences_router
from routers.fundamental_agent import router as fundamental_agent_router
from routers.technical_agent import router as technical_agent_router
from routers.news_agent import router as news_agent_router
from routers.risk_agent import router as risk_agent_router
from routers.supervisor_agent import router as supervisor_agent_router
from routers.report_generator import router as report_generator_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Ensure schema tables exist locally on startup; production Supabase schema is managed via migrations."""
    if not os.getenv("VERCEL"):
        try:
            async with engine.begin() as conn:
                await conn.run_sync(Base.metadata.create_all)
        except Exception as exc:
            print(f"[startup] Database table check skipped/failed: {exc}")
    yield


app = FastAPI(
    title="Multi-Agent Stock Research Analyst",
    description="Backend API for the Multi-Agent Stock Research Analyst platform.",
    version="1.0.0",
    lifespan=lifespan,
)

# ─── CORS ────────────────────────────────────────────────────────────────────
_allowed_origins = [
    "http://localhost:3000",
    "http://127.0.0.1:3000",
    "http://localhost:5173",
]
for _env_key in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL"):
    _host = os.getenv(_env_key, "").strip()
    if _host:
        _allowed_origins.append(_host if _host.startswith("http") else f"https://{_host}")
for _extra in os.getenv("ALLOWED_ORIGINS", "").split(","):
    _extra = _extra.strip()
    if _extra:
        _allowed_origins.append(_extra)

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(dict.fromkeys(_allowed_origins)),
    allow_origin_regex=r"https://.*\.vercel\.app",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ─── Routers ─────────────────────────────────────────────────────────────────
app.include_router(auth_router)
app.include_router(research_router)
app.include_router(google_auth_router)
app.include_router(stocks_router)
app.include_router(watchlist_router)
app.include_router(preferences_router)
app.include_router(fundamental_agent_router)
app.include_router(technical_agent_router)
app.include_router(news_agent_router)
app.include_router(risk_agent_router)
app.include_router(supervisor_agent_router)
app.include_router(report_generator_router)


# ─── Health Check ─────────────────────────────────────────────────────────────
@app.get("/health", tags=["health"])
@app.get("/api/health", tags=["health"])
async def health_check() -> dict:
    """Liveness and database readiness probe."""
    db_status = "unknown"
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        db_status = "connected"
    except Exception as exc:
        import re
        import traceback
        traceback.print_exc()
        safe_msg = re.sub(r"://[^@]+@", "://***@", str(exc))
        db_status = f"error: {type(exc).__name__} ({getattr(exc, 'errno', '') or safe_msg[:120]})"
    return {"status": "ok", "database": db_status}
