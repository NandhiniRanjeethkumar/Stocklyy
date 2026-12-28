-- 003_add_user_activity_history.sql
-- Additive non-destructive schema migration for persistent user stock workflow activity tracking.
-- Keeps existing `research_tasks` and `research_reports` strictly isolated from search/watchlist actions.

BEGIN;

CREATE TABLE IF NOT EXISTS user_activity_history (
    activity_id    UUID PRIMARY KEY,
    user_id        UUID NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
    activity_type  VARCHAR(40) NOT NULL,
    company_name   VARCHAR(255) NOT NULL,
    ticker         VARCHAR(80) NOT NULL,
    market         VARCHAR(40),
    watchlist_id   UUID REFERENCES user_watchlists(watchlist_id) ON DELETE SET NULL,
    watchlist_name VARCHAR(120),
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT ck_user_activity_type CHECK (
        activity_type IN (
            'COMPANY_SEARCHED',
            'ADDED_TO_WATCHLIST',
            'TECHNICAL_ANALYSIS_VIEWED',
            'WATCHLIST_COMPARISON_VIEWED'
        )
    )
);

CREATE INDEX IF NOT EXISTS ix_user_activity_history_user_created
    ON user_activity_history(user_id, created_at DESC);

COMMIT;
