# Task 12.32 — Security Verification Report

**Router:** [research.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/research.py)  
**Schemas:** [research.py (schemas)](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/research.py)  
**Security Tests:** [test_research_activity_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_research_activity_api.py)

---

## 1. Authentication & Authorization Controls

1. **JWT Authentication Required on Activity Endpoints:**
   - `POST /research/activity` (`record_user_activity`) and `GET /research/activity` (`list_user_activity`) both depend on `current_user: User = Depends(get_current_user)`.
   - Unauthenticated calls (`POST /research/activity`, `GET /research/activity`) are rejected with `401 Unauthorized` (verified in `test_unauthenticated_activity_endpoints_rejected_401`).
   - Existing technical, forecast, and watchlist endpoints (`/api/technical/analyze`, `/api/technical/forecast`, `/api/watchlists/*`) continue requiring valid JWT authentication and return `401` on missing/invalid/expired tokens.

2. **Strict User Ownership & Cross-Tenant Isolation:**
   - `GET /research/activity` filters strictly by `UserActivity.user_id == current_user.user_id` (`limit` bounded `ge=1, le=200`).
   - When `watchlist_id` is supplied to `POST /research/activity`, `record_user_activity` queries `UserWatchlist` filtering both `UserWatchlist.watchlist_id == resolved_wl_id` and `UserWatchlist.user_id == current_user.user_id`. Attempting to reference another user's watchlist fails with `404 Not Found` (`"Watchlist not found."`), verified in `test_record_deduplicate_list_and_foreign_watchlist_isolation`.
   - User B querying `GET /research/activity` cannot observe User A's recorded events (`[]` when empty).

3. **Input Validation & Sanitization:**
   - Pydantic schema `UserActivityCreate` restricts `activity_type` to `ActivityTypeLiteral` (`COMPANY_SEARCHED`, `ADDED_TO_WATCHLIST`, `TECHNICAL_ANALYSIS_VIEWED`, `WATCHLIST_COMPARISON_VIEWED`) and enforces max lengths on `company_name` (`255`), `ticker` (`80`), `market` (`40`), and `watchlist_name` (`120`).
   - Database constraint `ck_user_activity_type` provides defense-in-depth at the PostgreSQL layer.
   - `record_user_activity` strips and normalizes `ticker` (`.strip().upper()[:80]`) and `market` (`.strip().upper()[:40]`) and resolves authoritative `watchlist_name` from the owned `UserWatchlist` if omitted.

4. **Abuse / Noise Prevention & Secret Hygiene:**
   - Server-side `ACTIVITY_DEDUP_WINDOW_SECONDS = 15` prevents React StrictMode double-effects or rapid UI retries from flooding `user_activity_history`.
   - No JWT tokens, passwords, Google OAuth secrets, database URLs, or credentials are logged or stored in `user_activity_history`, API responses, or markdown reports.
