from contextlib import asynccontextmanager
import logging
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from .config import settings
from .database import init_db
from .deps import get_current_user
from .models import User
from .routers import auth, market_data, oauth, preferences, research, stocks
from .schemas import UserOut
from .workflow import mark_interrupted_tasks

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
access_log = logging.getLogger("app.access")


_db_initialized = False


def _ensure_db_initialized() -> None:
    global _db_initialized
    if not _db_initialized:
        init_db()
        _db_initialized = True


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Creates tables if they don't exist. For schema changes later,
    # move to Alembic migrations.
    global _db_initialized
    init_db()
    _db_initialized = True
    if not settings.IS_SERVERLESS:
        mark_interrupted_tasks()
    access_log.info(
        "API startup complete (env=%s, serverless=%s, cookie_secure=%s)",
        settings.ENVIRONMENT,
        settings.IS_SERVERLESS,
        settings.COOKIE_SECURE,
    )
    yield


app = FastAPI(title="Multi-Agent Stock Research Analyst API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", settings.CSRF_HEADER_NAME],
    expose_headers=["Content-Disposition", "X-Request-ID"],
)


# Holds the short-lived OAuth state/nonce/PKCE values between the redirect to a provider
# and the callback. Apple returns via a cross-site POST, which needs SameSite=None (HTTPS only).
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.JWT_SECRET,
    session_cookie="oauth_session",
    max_age=600,
    same_site="none" if settings.COOKIE_SECURE else "lax",
    https_only=settings.COOKIE_SECURE,
)


@app.middleware("http")
async def security_and_logging_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip().lower()

    if settings.FORCE_HTTPS and proto != "https" and request.url.path != "/api/health":
        https_url = request.url.replace(scheme="https")
        return RedirectResponse(url=str(https_url), status_code=307)

    _ensure_db_initialized()
    started = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

    response.headers["X-Request-ID"] = request_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if settings.COOKIE_SECURE or proto == "https":
        response.headers["Strict-Transport-Security"] = f"max-age={settings.HSTS_MAX_AGE}; includeSubDomains"

    client_host = request.client.host if request.client else "-"
    access_log.info(
        "req_id=%s method=%s path=%s status=%s duration_ms=%.2f client=%s",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        elapsed_ms,
        client_host,
    )
    return response


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, exc: RequestValidationError):
    """Return {field: message} so the React forms can show errors under each input."""
    errors: dict[str, str] = {}
    for err in exc.errors():
        loc = [str(p) for p in err["loc"] if p != "body"]
        field = loc[-1] if loc else "body"
        if err["type"] == "missing":
            msg = "This field is required."
        elif field == "email":
            msg = "Enter a valid email address."
        elif err["type"] == "literal_error":
            msg = "Choose one of the available options."
        else:
            msg = err["msg"].removeprefix("Value error, ")
        errors.setdefault(field, msg)
    return JSONResponse(
        status_code=422,
        content={"detail": "Please correct the highlighted fields.", "errors": errors},
    )


app.include_router(auth.router)
app.include_router(oauth.router)
app.include_router(research.router)
app.include_router(stocks.router)
app.include_router(market_data.router)
app.include_router(preferences.router)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(get_current_user)):
    """Example protected route; the research workspace will build on this."""
    return {
        "message": f"Welcome back, {user.full_name}!",
        "user": UserOut.model_validate(user),
    }
