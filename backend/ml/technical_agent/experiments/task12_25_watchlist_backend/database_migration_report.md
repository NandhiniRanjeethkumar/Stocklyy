# Database Migration Strategy & Verification Report

**Live PostgreSQL Target:** Verified local PostgreSQL (`backend/app/core/database.py`)  
**Alembic Present?** Verified `False` (neither installed in `venv` nor listed in `backend/requirements.txt`).  
**Startup `create_all` Used?** Verified `False` (not used in `main.py` or `database.py`).

---

## 1. Chosen Migration Strategy & Justification

Rather than introducing an unrequested `alembic` dependency or risky unreviewed runtime `Base.metadata.create_all()`, Task 12.25 adopts **explicit, reviewed, idempotent SQL DDL migrations** under `backend/migrations/`:
1. [001_add_multi_watchlists.sql](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/001_add_multi_watchlists.sql): Additive-only transaction creating `user_watchlists` and `watchlist_items` with constraints and indexes.
2. [apply_migration.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/apply_migration.py): Runs the DDL explicitly and asserts table existence, `uq_user_watchlists_user_lower_name`, `uq_watchlist_items_watchlist_ticker_market`, and untouched legacy row counts.
3. [002_backfill_legacy_watchlists.sql](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/002_backfill_legacy_watchlists.sql): Separate non-destructive backfill script kept unexecuted until Phase D frontend rollout so zero unsolicited rows are written to real user accounts today.

---

## 2. Provisioned PostgreSQL Schema Details

| Table | Columns | Constraints & Indexes | Cascade Behavior |
| :--- | :--- | :--- | :--- |
| **`user_watchlists`** | `watchlist_id` (`UUID` PK), `user_id` (`UUID` NOT NULL), `name` (`VARCHAR(80)` NOT NULL), `created_at` (`TIMESTAMPTZ`), `updated_at` (`TIMESTAMPTZ`) | `FK (user_id) REFERENCES users(user_id) ON DELETE CASCADE`; `ix_user_watchlists_user_id`; **`uq_user_watchlists_user_lower_name` ON `(user_id, LOWER(name))`** | Deleting user deletes all watchlists; deleting watchlist cascades to `watchlist_items`. |
| **`watchlist_items`** | `item_id` (`UUID` PK), `watchlist_id` (`UUID` NOT NULL), `ticker` (`VARCHAR(30)` NOT NULL), `market` (`VARCHAR(20)` NOT NULL), `company_name` (`VARCHAR(255)` NOT NULL), `added_at` (`TIMESTAMPTZ`) | `FK (watchlist_id) REFERENCES user_watchlists(watchlist_id) ON DELETE CASCADE`; `ix_watchlist_items_watchlist_id`; **`uq_watchlist_items_watchlist_ticker_market` UNIQUE `(watchlist_id, ticker, market)`** | Prevents duplicate ticker per watchlist & market; deleting watchlist removes all child items. |

---

## 3. Live PostgreSQL Verification Output

1. Migration execution: `MIGRATION_VERIFIED: tables_ok=True legacy_watchlist_rows=2 user_watchlists_rows=0 watchlist_items_rows=0`
2. Ephemeral rolled-back PostgreSQL constraint test (`SAVEPOINT` + `ROLLBACK`): Confirmed `uq_user_watchlists_user_lower_name` rejects `"pg constraint test"` colliding with `"PG Constraint Test"` and `uq_watchlist_items_watchlist_ticker_market` rejects duplicate `RELIANCE.NS` (`NSE`), then rolled back cleanly (`users=6`, `legacy_watchlist=2`, `user_watchlists=0`, `watchlist_items=0`).
