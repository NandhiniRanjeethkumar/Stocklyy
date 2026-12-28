# Comparison Security & Performance Verification

| Control Area | Verification Evidence | Test Confirmation |
| :--- | :--- | :--- |
| **JWT Authentication** | Protected by `Depends(get_current_user)`; zero modifications to [security.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/core/security.py). | Missing or invalid Bearer token returns `401 Unauthorized` (`test_auth_ownership_and_empty_watchlist`). |
| **Watchlist Ownership Isolation** | `_get_owned_watchlist_or_404` filters strictly on `(watchlist_id, current_user.user_id)`; legacy `watchlist` table never queried. | Foreign `user_b` token accessing `user_a`'s watchlist returns `404 Not Found`. |
| **Stored Symbol Validation** | Re-validates stored `(ticker, market)` with `resolve_symbol_and_market` before dispatch. | Corrupt stored symbol `BAD;SYM` isolated as `INVALID_STORED_ITEM` without exception leakage. |
| **Rate-Limit & Cache Protection** | Deduplicates repeated stored tickers before fetch, caps comparison at `MAX_COMPARE_COMPANIES = 20`, uses bounded `ThreadPoolExecutor(max_workers=4)`, and reuses Yahoo `300s` TTL `_TECH_OHLCV_CACHE`. | `mock_fetch.call_count == 1` confirmed on duplicate `INFY.NS` + `INFY` entries. |
| **Zero Secret / Stack-Trace Exposure** | Exception fallback catches per-ticker errors cleanly into sanitized error strings. | Verified via `json.dumps(..., allow_nan=False)` and strict schema validation. |
