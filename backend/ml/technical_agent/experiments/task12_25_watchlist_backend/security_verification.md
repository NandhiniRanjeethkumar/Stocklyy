# Watchlists Security & Isolation Verification

**Verified Security Modules:** [security.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/core/security.py), [watchlist_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/watchlist_service.py), [schemas/watchlists.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/watchlists.py)

---

## Verified Threat Mitigations

| Control | Implementation Mechanism | Automated Verification |
| :--- | :--- | :--- |
| **Mandatory JWT Auth** | `current_user: User = Depends(get_current_user)` on all 7 endpoints; checks Bearer presence, HS256 signature, `sub` UUID, `exp` expiry, and PostgreSQL user record. | `test_auth_missing_invalid_and_expired_jwt_rejected_401` (`21` assertions across all 7 routes: missing, expired `-60s`, bad secret -> `401`) |
| **Body `user_id` Spoofing Rejection** | Request Pydantic models (`WatchlistCreateRequest`, `WatchlistRenameRequest`, `WatchlistItemCreateRequest`) omit `user_id` completely; service always assigns `user_id = current_user.user_id`. | `test_create_list_rename_delete_multiple_and_empty_watchlists` passes `"user_id": user_b_id` under User A token -> created strictly for User A (`list_b == []`) |
| **Cross-User IDOR Prevention** | `_get_owned_watchlist_or_404` filters by both `watchlist_id == wid` **and** `user_id == current_user.user_id`, returning uniform `404` for both non-existent and unowned IDs. | `test_cross_user_isolation_and_cascade_foreign_keys_and_rollback` asserts `404` when User B sends `GET`, `PATCH`, `DELETE`, `POST /items`, `DELETE /items/{id}` on User A's watchlist |
| **SQL Injection Protection** | Strict SQLAlchemy ORM parameterized queries (`func.lower(...)`, zero string interpolation) + Pydantic regex `^[A-Z0-9.\-_]{1,25}$` rejecting `;`, spaces, and SQL metacharacters. | `test_add_remove_multiple_companies_duplicates_validation_no_price_fetches` verifies `BAD;DROP` -> `422` |
| **No External Price Leakage / Rate-Limit Side Effects** | CRUD paths never call Yahoo Finance or `_TECH_OHLCV_CACHE`; per-user caps (`MAX_WATCHLISTS_PER_USER=25`, `MAX_ITEMS_PER_WATCHLIST=50`) bound storage. | `mock_price_fetch.assert_not_called()` verified across CRUD flows |
