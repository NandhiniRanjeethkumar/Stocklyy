# PostgreSQL Database Migrations

## Strategy Decision (Task 12.25)

Inspection showed this repository previously managed PostgreSQL schemas directly via DDL without `alembic` (not in `backend/requirements.txt`) and without calling `Base.metadata.create_all()` at FastAPI startup.

To add `user_watchlists` and `watchlist_items` cleanly without installing unrequested migration dependencies (`alembic`) or risking unreviewed runtime `create_all()`:
1. **Explicit Reviewed SQL Migrations:** `001_add_multi_watchlists.sql` defines idempotent `CREATE TABLE IF NOT EXISTS` and functional `CREATE UNIQUE INDEX IF NOT EXISTS` (`uq_user_watchlists_user_lower_name`).
2. **Legacy Table Preservation:** Existing `watchlist` table (`watchlist_id`, `user_id`, `company_name`, `ticker`, `market`, `created_at`) and `/watchlist/` routes remain untouched (`0` rows modified or deleted). `002_backfill_legacy_watchlists.sql` is provided separately for non-destructive backfill when transitioning the frontend UI in Phase D.
3. **Explicit Execution:** Run `cd backend && ./venv/bin/python migrations/apply_migration.py` to apply and verify indexes/constraints.
