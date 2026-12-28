import os
import re
import urllib.parse
from typing import Any, Dict, Tuple

from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool
from config import settings


def _encode_authority_password(url: str) -> str:
    """Safely percent-encode unescaped special characters (e.g. '@', '#', ':') in DB passwords."""
    if "://" not in url:
        return url
    scheme, rest = url.split("://", 1)
    m = re.match(r"^([^:/?#\s]+):(.+)@([A-Za-z0-9._-]+(?::\d+)?(?:/.*)?)$", rest, flags=re.DOTALL)
    if not m:
        return url
    user, raw_pw, tail = m.group(1), m.group(2), m.group(3)
    if re.search(r"[@:/?#\[\]\s]", raw_pw):
        encoded_pw = urllib.parse.quote(raw_pw, safe="")
    else:
        encoded_pw = raw_pw
    return f"{scheme}://{user}:{encoded_pw}@{tail}"


def _prepare_db_engine_args(raw_url: str, *, use_psycopg: bool = False) -> Tuple[str, Dict[str, Any]]:
    """Normalize PostgreSQL URLs and configure SSL / pooler settings for cloud DBs."""
    url = _encode_authority_password((raw_url or "").strip().strip('"').strip("'"))
    target_scheme = "postgresql+psycopg://" if use_psycopg else "postgresql+asyncpg://"
    if url.startswith("postgres://"):
        url = target_scheme + url[len("postgres://"):]
    elif "://" in url:
        scheme, rest = url.split("://", 1)
        if scheme.startswith("postgresql"):
            url = target_scheme + rest

    parsed = urllib.parse.urlsplit(url)
    query_pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    sslmode = None
    filtered_pairs = []
    for k, v in query_pairs:
        kl = k.lower()
        if kl == "sslmode":
            sslmode = v.lower()
        elif kl in ("channel_binding", "pgbouncer", "supa", "uselibpqcompat"):
            continue
        else:
            filtered_pairs.append((k, v))

    clean_query = urllib.parse.urlencode(filtered_pairs)
    clean_url = urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, clean_query, parsed.fragment)
    )

    host = (parsed.hostname or "").lower()
    is_local = host in ("localhost", "127.0.0.1", "::1", "")
    connect_args: Dict[str, Any] = {}
    need_ssl = sslmode in ("require", "verify-ca", "verify-full", "prefer") or (not is_local and sslmode != "disable")

    if use_psycopg:
        connect_args["prepare_threshold"] = None
        if need_ssl:
            connect_args["sslmode"] = sslmode or "require"
    else:
        if need_ssl:
            connect_args["ssl"] = "require"
        # Disable prepared statement cache on PgBouncer / serverless transaction poolers
        if os.getenv("VERCEL") or "-pooler" in host or parsed.port == 6543 or "pooler.supabase.com" in host:
            connect_args["statement_cache_size"] = 0

    return clean_url, connect_args


_effective_db_url = (
    os.getenv("DATABASE_URL")
    or os.getenv("POSTGRES_URL")
    or os.getenv("POSTGRES_URL_NON_POOLING")
    or settings.POSTGRES_URL
    or settings.POSTGRES_URL_NON_POOLING
    or settings.DATABASE_URL
)
_is_vercel = bool(os.getenv("VERCEL"))
_db_url, _connect_args = _prepare_db_engine_args(_effective_db_url, use_psycopg=_is_vercel)

if _is_vercel:
    engine = create_async_engine(
        _db_url,
        echo=False,
        poolclass=NullPool,
        connect_args=_connect_args,
    )
else:
    engine = create_async_engine(
        _db_url,
        echo=False,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        connect_args=_connect_args,
    )

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db():
    """FastAPI dependency that provides an async DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
