-- 001_add_multi_watchlists.sql
-- Additive schema migration for multiple user-owned watchlists.
-- Strictly non-destructive: preserves existing `users`, `watchlist`,
-- `research_tasks`, and `research_reports` tables unchanged.

BEGIN;

CREATE TABLE IF NOT EXISTS user_watchlists (
    watchlist_id UUID PRIMARY KEY,
    user_id      UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    name         VARCHAR(80) NOT NULL,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_user_watchlists_user_id
    ON user_watchlists(user_id);

CREATE UNIQUE INDEX IF NOT EXISTS uq_user_watchlists_user_lower_name
    ON user_watchlists(user_id, LOWER(name));

CREATE TABLE IF NOT EXISTS watchlist_items (
    item_id      UUID PRIMARY KEY,
    watchlist_id UUID NOT NULL REFERENCES user_watchlists(watchlist_id) ON DELETE CASCADE,
    ticker       VARCHAR(30) NOT NULL,
    market       VARCHAR(20) NOT NULL,
    company_name VARCHAR(255) NOT NULL,
    added_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_watchlist_items_watchlist_ticker_market
        UNIQUE (watchlist_id, ticker, market)
);

CREATE INDEX IF NOT EXISTS ix_watchlist_items_watchlist_id
    ON watchlist_items(watchlist_id);

COMMIT;
