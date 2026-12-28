-- 002_backfill_legacy_watchlists.sql
-- Optional idempotent backfill copying entries from legacy flat `watchlist`
-- table into a default "My Watchlist" under `user_watchlists` / `watchlist_items`.
-- Does NOT modify or delete rows in legacy `watchlist`.

BEGIN;

INSERT INTO user_watchlists (watchlist_id, user_id, name, created_at, updated_at)
SELECT DISTINCT ON (w.user_id)
    gen_random_uuid(),
    w.user_id,
    'My Watchlist',
    COALESCE(MIN(w.created_at) OVER (PARTITION BY w.user_id), NOW()),
    NOW()
FROM watchlist w
WHERE NOT EXISTS (
    SELECT 1
    FROM user_watchlists uw
    WHERE uw.user_id = w.user_id
      AND LOWER(uw.name) = 'my watchlist'
);

INSERT INTO watchlist_items (item_id, watchlist_id, ticker, market, company_name, added_at)
SELECT
    w.watchlist_id,
    uw.watchlist_id,
    UPPER(TRIM(w.ticker)),
    UPPER(TRIM(w.market)),
    TRIM(w.company_name),
    COALESCE(w.created_at, NOW())
FROM watchlist w
JOIN user_watchlists uw
  ON uw.user_id = w.user_id
 AND LOWER(uw.name) = 'my watchlist'
ON CONFLICT (watchlist_id, ticker, market) DO NOTHING;

COMMIT;
