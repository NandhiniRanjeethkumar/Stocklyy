"""
apply_migration.py
==================
Safe, explicit, idempotent PostgreSQL migration runner for Task 12.25.
Applies SQL DDL files without relying on `Base.metadata.create_all()` in app
startup and without modifying legacy tables.
"""

from __future__ import annotations

import pathlib
import sys
from sqlalchemy import inspect, text

BACKEND_DIR = pathlib.Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.database import engine  # noqa: E402


def apply_sql_file(sql_path: pathlib.Path) -> None:
    sql_text = sql_path.read_text(encoding="utf-8")
    with engine.connect() as conn:
        raw_conn = conn.connection
        with raw_conn.cursor() as cur:
            cur.execute(sql_text)
        raw_conn.commit()


def verify_multi_watchlist_schema() -> None:
    insp = inspect(engine)
    tables = set(insp.get_table_names())
    required = {"users", "watchlist", "user_watchlists", "watchlist_items", "user_activity_history"}
    missing = required - tables
    if missing:
        raise RuntimeError(f"Missing expected PostgreSQL tables: {sorted(missing)}")

    uw_indexes = {idx["name"]: idx for idx in insp.get_indexes("user_watchlists")}
    if "uq_user_watchlists_user_lower_name" not in uw_indexes:
        raise RuntimeError("Missing unique case-insensitive index uq_user_watchlists_user_lower_name")

    wi_uqs = {uq["name"] for uq in insp.get_unique_constraints("watchlist_items")}
    if "uq_watchlist_items_watchlist_ticker_market" not in wi_uqs:
        raise RuntimeError("Missing unique constraint uq_watchlist_items_watchlist_ticker_market")

    with engine.connect() as conn:
        legacy_count = conn.execute(text("SELECT COUNT(*) FROM watchlist")).scalar()
        uw_count = conn.execute(text("SELECT COUNT(*) FROM user_watchlists")).scalar()
        wi_count = conn.execute(text("SELECT COUNT(*) FROM watchlist_items")).scalar()

    print(
        f"MIGRATION_VERIFIED: tables_ok=True legacy_watchlist_rows={legacy_count} "
        f"user_watchlists_rows={uw_count} watchlist_items_rows={wi_count}"
    )


if __name__ == "__main__":
    mig_dir = pathlib.Path(__file__).resolve().parent
    for fname in ("001_add_multi_watchlists.sql", "003_add_user_activity_history.sql"):
        apply_sql_file(mig_dir / fname)
    verify_multi_watchlist_schema()
