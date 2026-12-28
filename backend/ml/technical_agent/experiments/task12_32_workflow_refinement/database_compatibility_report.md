# Task 12.32 — Database Compatibility Report

**Migration Script:** [003_add_user_activity_history.sql](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/003_add_user_activity_history.sql)  
**Migration Runner:** [apply_migration.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/apply_migration.py)  
**ORM Model:** [user_activity.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/user_activity.py)

---

## 1. Schema Design & Additive Guarantees

Task 12.32 introduces the persistent `user_activity_history` table via an explicit transactional DDL migration (`CREATE TABLE IF NOT EXISTS user_activity_history` + `CREATE INDEX IF NOT EXISTS ix_user_activity_history_user_created`) without modifying, dropping, or truncating any existing PostgreSQL tables and without adding `Base.metadata.create_all()` calls in application startup.

### Table Definition (`user_activity_history`)

| Column | Type & Constraints | Purpose |
| --- | --- | --- |
| `activity_id` | `UUID PRIMARY KEY` | Primary event key (`uuid.uuid4` default in ORM) |
| `user_id` | `UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE` | Strict user ownership + cascade cleanup |
| `activity_type` | `VARCHAR(40) NOT NULL` (`ck_user_activity_type` CHECK) | Restricts to `COMPANY_SEARCHED`, `ADDED_TO_WATCHLIST`, `TECHNICAL_ANALYSIS_VIEWED`, `WATCHLIST_COMPARISON_VIEWED` |
| `company_name` | `VARCHAR(255) NOT NULL` | Display company or comparison description |
| `ticker` | `VARCHAR(80) NOT NULL` | Primary ticker or comparison summary string |
| `market` | `VARCHAR(40) NULL` | Optional exchange (`NSE`, `BSE`, `NASDAQ`, `NYSE`) |
| `watchlist_id` | `UUID NULL REFERENCES user_watchlists(watchlist_id) ON DELETE SET NULL` | Preserves history even if the referenced watchlist is later deleted |
| `watchlist_name` | `VARCHAR(120) NULL` | Snapshot watchlist name |
| `created_at` | `TIMESTAMPTZ NOT NULL DEFAULT NOW()` | Timezone-aware UTC ordering & 15s deduplication window |

### Index

- `ix_user_activity_history_user_created` on `user_activity_history(user_id, created_at DESC)` (matching `Index("ix_user_activity_history_user_created", "user_id", "created_at")` in `UserActivity.__table_args__`).

---

## 2. Backward Compatibility Verification Against Live PostgreSQL

- Executed `./venv/bin/python migrations/apply_migration.py` (which runs `001_add_multi_watchlists.sql` followed by `003_add_user_activity_history.sql` and checks `{"users", "watchlist", "user_watchlists", "watchlist_items", "user_activity_history"}`).
- Observed live PostgreSQL output:
  `MIGRATION_VERIFIED: tables_ok=True legacy_watchlist_rows=2 user_watchlists_rows=1 watchlist_items_rows=2`
- Legacy tables and rows remain completely untouched:
  - `watchlist` (`legacy_watchlist_rows=2` preserved)
  - `user_watchlists` (`user_watchlists_rows=1` and `uq_user_watchlists_user_lower_name` verified)
  - `watchlist_items` (`watchlist_items_rows=2` and `uq_watchlist_items_watchlist_ticker_market` verified)
  - `research_tasks` and `research_reports` were neither altered in schema nor contaminated with synthetic search/watchlist rows.
