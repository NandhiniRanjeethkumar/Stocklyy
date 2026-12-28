# Database Design Proposal (Planning Only — Zero Schema Changes Applied)

**Verified Existing PostgreSQL Schema State (`backend/app/models/`):**
- [user.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/user.py): `users` (`user_id` UUID PK, `full_name`, `email`, preferences, `created_at`).
- [watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/watchlist.py): `watchlist` (`watchlist_id` UUID PK, `user_id` FK -> `users.user_id` `ON DELETE CASCADE`, `company_name`, `ticker`, `market`, `created_at`, `UniqueConstraint("user_id", "ticker", "market")`).
- [research_task.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/research_task.py) & [research_report.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/research_report.py): `research_tasks` and `research_reports`.
- [saved_stock.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/saved_stock.py): Verified empty (0 bytes, unused).
- **Migration Tooling Note:** Neither `alembic/` nor `Base.metadata.create_all` exists anywhere in `backend/app/`. All tables are managed via PostgreSQL DDL; we strongly recommend initializing Alembic (or deterministic versioned SQL scripts + startup DDL verification) in **Phase C** prior to creating new tables.

---

## 1. Minimum Proposed PostgreSQL Tables

### 1.1 `user_watchlists` `[PROPOSED NEW]`
Stores private named watchlists owned by an authenticated user.
```sql
CREATE TABLE user_watchlists (
    watchlist_id UUID PRIMARY KEY,
    user_id      UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name         VARCHAR(80) NOT NULL,
    description  VARCHAR(255) NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_user_watchlists_user_id ON user_watchlists(user_id);
CREATE UNIQUE INDEX uq_user_watchlists_user_lower_name
    ON user_watchlists(user_id, LOWER(name));
```
- **Ownership & Privacy:** Every query filters by `user_id == current_user.user_id`.
- **Cascade Behavior:** Deleting a user removes all their watchlists (`ON DELETE CASCADE`).

### 1.2 `watchlist_items` `[PROPOSED NEW]`
Stores many-to-many membership between `user_watchlists` and market tickers (`ticker`, `market`).
```sql
CREATE TABLE watchlist_items (
    item_id      UUID PRIMARY KEY,
    watchlist_id UUID NOT NULL REFERENCES user_watchlists(watchlist_id) ON DELETE CASCADE,
    ticker       VARCHAR(30) NOT NULL,
    market       VARCHAR(20) NOT NULL,
    company_name VARCHAR(255) NOT NULL,
    added_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_watchlist_item_ticker_market UNIQUE (watchlist_id, ticker, market)
);

CREATE INDEX ix_watchlist_items_watchlist_id ON watchlist_items(watchlist_id);
```
- **Duplicate Prevention:** `UNIQUE (watchlist_id, ticker, market)` blocks adding the same stock twice to the same watchlist while allowing the **same** stock (`RELIANCE.NS` / `NSE`) to belong to **multiple different watchlists** (e.g., `"Nifty Energy"` and `"Core Long-Term"`).
- **Cascade Behavior:** Deleting a watchlist in `user_watchlists` automatically deletes all child rows in `watchlist_items` (`ON DELETE CASCADE`).

### 1.3 `forecast_snapshots` `[PROPOSED OPTIONAL — Phase F]`
Lightweight provenance table if persisted forecast retrieval (`GET /api/technical/forecast/{forecast_id}`) and historical `ResearchReport` linking are approved.
```sql
CREATE TABLE forecast_snapshots (
    forecast_id          UUID PRIMARY KEY,
    user_id              UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    symbol               VARCHAR(30) NOT NULL,
    market               VARCHAR(20) NOT NULL,
    horizon_code         VARCHAR(10) NOT NULL,
    method_id            VARCHAR(64) NOT NULL,
    data_cutoff_date     VARCHAR(10) NOT NULL,
    forecast_generated_at TIMESTAMPTZ NOT NULL,
    response_payload     JSONB NOT NULL,
    mandatory_disclaimer TEXT NOT NULL,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX ix_forecast_snapshots_user_symbol
    ON forecast_snapshots(user_id, symbol, created_at DESC);
```

---

## 2. Backward-Compatible Transition From Legacy `watchlist` Table

1. **Zero Breaking Deletion:** Do **not** drop or alter the existing `watchlist` table in Phase C so [watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlist.py), [Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx), and [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) continue working cleanly.
2. **Idempotent Backfill Migration Script (`Phase C`):**
   - For each user who has rows in `watchlist` and no `"My Watchlist"` row in `user_watchlists`, insert one `"My Watchlist"` record and copy their `watchlist` items into `watchlist_items` (`ON CONFLICT DO NOTHING`) preserving `created_at` -> `added_at`.
3. **Recommended Cleanup:** Remove empty unused `backend/app/models/saved_stock.py` (0 bytes) or verify whether any external script references it before removal in Phase C/H.
