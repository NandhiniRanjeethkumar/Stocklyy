# Legacy Watchlist Inspection & Compatibility Report

**Inspected Components:**
- ORM Model: [backend/app/models/watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/watchlist.py) (legacy `watchlist` table)
- Unused Model: [backend/app/models/saved_stock.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/saved_stock.py) (`0` bytes, empty file — left untouched cleanly)
- Legacy Router: [backend/app/routers/watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlist.py) (`/watchlist/`)
- Frontend Consumers: [frontend/src/pages/Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx), [frontend/src/pages/Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) (`getWatchlist()`, `addToWatchlist()`, `removeFromWatchlist()`).

---

## 1. Active Usage & PostgreSQL Row State (`Counts Only, Zero PII Exposed`)

Inspection of the live local PostgreSQL database prior to and after migration confirmed:
- `users`: `6` rows
- `watchlist` (legacy flat table): `2` rows (`UniqueConstraint("user_id", "ticker", "market", name="uq_user_watchlist_stock")`, FK -> `users.user_id ON DELETE CASCADE`)
- `research_tasks`: `22` rows
- `research_reports`: `1` row

**Conclusion:** The legacy watchlist feature IS actively populated in PostgreSQL and actively consumed by `Watchlist.jsx` and `Markets.jsx`. It MUST remain intact.

---

## 2. Coexistence & Transition Design

1. **Zero Modification / Zero Deletion:** `backend/app/models/watchlist.py`, `backend/app/routers/watchlist.py`, `/watchlist/` routes, and all `2` existing PostgreSQL rows in `watchlist` remain completely untouched (`legacy_watchlist=2` post-migration).
2. **Namespace Separation:** Legacy routes remain under `/watchlist/*`; new multi-watchlist endpoints live under `/api/watchlists/*`.
3. **Optional Non-Destructive Backfill:** Provided [002_backfill_legacy_watchlists.sql](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/migrations/002_backfill_legacy_watchlists.sql) so existing users' saved items from `watchlist` can be idempotently copied into a default `"My Watchlist"` (`ON CONFLICT DO NOTHING`) during Phase D frontend rollout without touching legacy rows.
4. **Compatibility Note Observed During Testing:** Legacy [watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlist.py#L66) declares `watchlist_id: str` rather than `uuid.UUID` (relying on PostgreSQL `psycopg` str->UUID coercion), whereas new `/api/watchlists` properly uses `uuid.UUID` path parameters + universal `sqlalchemy.Uuid` so both PostgreSQL and SQLite test harnesses operate seamlessly.
