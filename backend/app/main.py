import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse
from sqlalchemy import text

from app.database import engine, Base
from app.config import settings
from app.models import User, UserPreference, SavedStock, ResearchTask, ResearchReport, UserSession, MarketDataCollection, FundamentalAnalysis, TechnicalAnalysis, NewsSentimentAnalysis, RiskAnalysis, SupervisorOrchestrationRun, UnifiedResearchReport
from app.routers import auth, preferences, watchlist, tasks, market_data_collection, fundamental_analysis, technical_analysis, news_sentiment, risk_analysis, supervisor, reports, dashboard

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
logger = logging.getLogger("stock_analyst.api")

# Auto-create all database tables on application startup
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Multi-Agent Stock Research Analyst API",
    description="Modules 1-10: Auth | Market Data | Fundamental | Technical | News & Sentiment | Risk & Reliability | LangGraph Supervisor | Unified Report Generation | Dashboard & Research History | Production Deployment",
    version="10.0.0",
)


@app.middleware("http")
async def security_and_audit_middleware(request: Request, call_next):
    """Enforces HTTPS behind proxies when configured, logs structured request telemetry, and applies security headers."""
    if settings.FORCE_HTTPS:
        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        if proto == "http":
            https_url = request.url.replace(scheme="https")
            return RedirectResponse(url=str(https_url), status_code=307)

    request_id = str(uuid.uuid4())[:8]
    start = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error | req_id=%s | method=%s | path=%s", request_id, request.method, request.url.path)
        raise

    elapsed_ms = round((time.perf_counter() - start) * 1000.0, 2)
    logger.info(
        "req_id=%s method=%s path=%s status=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
    )

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Process-Time-Ms"] = str(elapsed_ms)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production or settings.FORCE_HTTPS:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# Configure environment-driven CORS (supports localhost dev + Vercel production origins)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.ALLOWED_ORIGIN_REGEX,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Requested-With"],
    expose_headers=["Content-Disposition", "X-Request-ID", "X-Process-Time-Ms"],
)

# Register routers
app.include_router(auth.router)
app.include_router(preferences.router)
app.include_router(watchlist.router)
app.include_router(tasks.router)
app.include_router(market_data_collection.router)
app.include_router(fundamental_analysis.router)
app.include_router(technical_analysis.router)
app.include_router(news_sentiment.router)
app.include_router(risk_analysis.router)
app.include_router(supervisor.router)
app.include_router(reports.router)
app.include_router(dashboard.router)


@app.get("/")
def root():
    return {
        "project": "Multi-Agent Stock Research Analyst",
        "module": "Full Multi-Agent Platform (Modules 1-10)",
        "environment": settings.ENVIRONMENT,
        "status": "online",
        "docs_url": "/docs",
    }


@app.get("/health")
def health_check():
    db_ok = False
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        db_ok = True
    except Exception as exc:
        logger.warning("Health check database ping failed: %s", exc)

    return {
        "status": "ok" if db_ok else "degraded",
        "database": "connected" if db_ok else "unreachable",
        "environment": settings.ENVIRONMENT,
        "https_cookie_secure": settings.effective_cookie_secure,
        "cors_origins_count": len(settings.cors_origins),
        "security_env_status": settings.get_masked_key_status(),
    }
