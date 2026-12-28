# Security, Data Integrity & Reliability Plan

**Verified Baseline Security:**
- JWT validation implemented via `get_current_user` ([security.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/core/security.py)) requiring `sub` UUID & `exp` via HS256 secret (`settings.JWT_SECRET_KEY`).
- Yahoo Finance OHLCV cache (`_TECH_OHLCV_CACHE`, `300s` TTL, `64` max entries, protected by `threading.Lock`) implemented in [yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py#L11-L15).

---

## 1. Authentication, Authorization & Ownership Isolation

| Control Domain | Specific Requirement | Enforcement Design |
| :--- | :--- | :--- |
| **Route Protection** | Every Technical Analysis, Watchlist v2, and Forecast endpoint requires valid Bearer JWT. | `current_user: User = Depends(get_current_user)` on every endpoint (`401` on missing/expired/tampered token). |
| **Private Watchlist Isolation (IDOR Prevention)** | Prevent User B from reading, renaming, deleting, adding/removing companies, or comparing User A's `watchlist_id`. | All SQL queries scope strictly by `and_(UserWatchlist.watchlist_id == wid, UserWatchlist.user_id == current_user.user_id)`. Return uniform **`404 Not Found`** whether `watchlist_id` is absent or belongs to another user (prevents UUID probing). |
| **Forecast Snapshot Privacy** | If persisted in `forecast_snapshots`, `GET /api/technical/forecast/{id}` must filter on `user_id == current_user.user_id`. | Return `404` on mismatch. |
| **Input & Path Validation** | Prevent SQL injection, regex DoS, invalid tickers, or unbounded fan-out. | Pydantic validators: `symbol` `^[A-Z0-9.\-_]{1,25}$`, `market in {NSE,BSE,NASDAQ,NYSE}`, trimmed watchlist names `1..80` chars, strict `UUID` path typing, `selected_tickers <= 10` per `/compare` call. |

---

## 2. External Data Provider Resilience & Provenance

*(Informed by Task 12.17 live connectivity audit)*
1. **Transport & Retry Resiliency (`yahoo_finance.py`):**
   - Preserve `max_attempts=2` with bounded backoff (`0.4s`) on transient socket resets (`Errno 54`).
   - Log diagnostic nuance noted in Task 12.17: `yfinance==1.8.0` sometimes catches TLS/crumb exceptions internally and returns an empty DataFrame (`NOT_FOUND`). Consider inspecting/catching network crumb errors cleanly in `Phase A/B` so temporary Yahoo edge resets map cleanly to **`502 PROVIDER_ERROR`** rather than falsely reporting **`404 NOT_FOUND`**.
2. **Stale & Incomplete Market Data Rejection:**
   - Maintain exchange-aware calendar validation (`validate_data_freshness`, `MAX_STALE_WEEKDAYS = 5` for NSE/BSE/NASDAQ/NYSE).
   - Never fabricate, zero-fill, or forward-fill missing OHLC prices (`validate_and_prepare_ohlcv` fails closed on `NaN`/`Inf`, negative volume, non-positive close, or `H < L`).
3. **Watchlist Comparison Partial Failure:**
   - Bound concurrent Yahoo fetches inside `/compare` (`max_workers=4`, per-ticker timeout cap). Never allow one broken ticker to crash the other valid tickers; isolate failures in `failed_tickers[]`.

---

## 3. Caching, Rate Limits & Non-Fabrication Controls

| Risk | Mitigation |
| :--- | :--- |
| **Private Data Cache Poisoning** | `_TECH_OHLCV_CACHE` and any optional forecast cache key strictly on **public immutable market inputs** (`symbol::period::adjusted` or `symbol::horizon::cutoff_date`), **NEVER** storing user watchlist rows or user IDs in shared global in-memory caches. |
| **Watchlist Comparison Burst Abuse** | Enforce per-user rate limiting (e.g., token bucket: `20` `/forecast` req/min and `15` `/compare` req/min per `user_id`) returning `HTTP 429` + `Retry-After` if exceeded, alongside max `25` items per watchlist (`<= 10` active comparison lines at once). |
| **NaN / Inf Serialization Crashes** | Pass every JSON response through `sanitize_for_strict_json` (`allow_nan=False`) before serialization. |
| **Missing / Insufficient Forecast History** | Return `forecast_status: "UNAVAILABLE"` / `HTTP 400 INSUFFICIENT_HISTORY` whenever bars `< 126` (`1w`) or `< 252` (`1m`); never fabricate synthetic forecasts. |
| **Credential & PII Hygiene** | Store zero API secrets in code/artifacts; keep `DATABASE_URL` and `JWT_SECRET_KEY` strictly in `.env` (`settings`); sanitize internal stack traces from `500` responses (`technical.py:68-83`). |
| **Disclaimer Tamper Protection** | Populate `mandatory_disclaimer` on backend server-side Pydantic model (`Literal` / default constant) so clients render verbatim text rather than hardcoded mismatched UI text alone. |
