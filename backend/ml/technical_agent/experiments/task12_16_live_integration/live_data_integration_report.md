# Live Data Integration & Freshness Audit Report

**Modified Data Service:** [yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py) (`get_technical_ohlcv_history`)  
**Coordinator Service:** [technical_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/technical_agent_service.py)

---

## 1. Reuse & Zero-Regression Impact Assessment

Prior to modifying `backend/app/services/yahoo_finance.py`, all existing callers were audited (`backend/app/routers/stocks.py`, `backend/app/routers/research.py`).
- **Decision:** Keep existing `get_stock_history(ticker, period)` **100% unchanged** in function signature, `auto_adjust=False` behavior, and JSON schema so existing UI charts (`Markets.jsx`, `Research.jsx`, `Dashboard.jsx`) experience zero regressions.
- **New Technical Acquisition Helper (`get_technical_ohlcv_history`):** Added inside `yahoo_finance.py` reusing `yfinance`, `DATA_SOURCE`, and adding:
  1. Default `period="2y"` (`~500` daily bars) providing full `>= 250`-session buffer for `SMA_200` warm-up.
  2. `auto_adjust=True` returning split/dividend-adjusted daily OHLCV so corporate actions do not corrupt indicators.
  3. Bounded `300s` (`5 min`, max `64` entries) thread-safe in-memory TTL cache preventing repeated upstream requests for the same `(ticker, period)`.
  4. Transient retry (`max_attempts=2`, `0.4s` delay) + explicit `error_type` classification (`NOT_FOUND` vs `TIMEOUT` vs `PROVIDER_ERROR`).
  5. Strict preservation of partial/malformed numeric rows (`dropna(how="all")` only) so `core.validate_and_prepare_ohlcv` rejects incomplete/NaN/Inf feeds without fabricating prices.
- **Ticker Normalization Reuse:** `technical_agent_service.resolve_symbol_and_market` reuses `app.services.company_data._build_yf_ticker` directly rather than duplicating `.NS`/`.BO`/US suffix rules.

---

## 2. Exchange Calendar, Holiday & Stale-Data Handling

`validate_data_freshness()` in `technical_agent_service.py` checks `latest_bar_date` against the exchange's latest completed weekday close (`Asia/Kolkata 15:30` for `NSE`/`BSE`; `America/New_York 16:00` for `NASDAQ`/`NYSE`):
- **`0` missed weekdays (`fresh`):** Current or expected closed session bar.
- **`1..4` missed weekdays (`fresh_closed_or_holiday`):** Allows weekends, pre-market/intra-session calls before closing bell, and multi-day exchange holiday clusters without raising false stale errors. Logs an informational warning when trailing by `2..4` weekdays.
- **`>= 5` missed weekdays (`stale`):** Rejects feed with `error_code = "STALE_DATA"` (`HTTP 400`).

---

## 3. Live Provider Smoke-Test Result (`LIVE VERIFICATION NOT PERFORMED`)

An end-to-end live verification script was executed cleanly through ASGI (`POST /api/technical/analyze`) for `RELIANCE.NS`, `TCS.NS`, and `INVALID9999XYZ.NS`:
- **Environment Network Observation:** Yahoo Finance TLS/cookie-crumb retrieval failed in the host network environment with:
  - `Cookie/crumb fetch failed (SSLError), continuing without crumb`
  - `Failed to get ticker 'INVALID9999XYZ.NS' reason: Failed to perform, curl: (35) Recv failure: Connection reset by peer`
- **Backend Graceful Handling Confirmed:**
  - `INVALID9999XYZ.NS` raised a network `Recv failure`, cleanly mapped to `HTTP 502` (`error_code = "PROVIDER_ERROR"`) with zero backend crash.
  - `RELIANCE.NS` and `TCS.NS` saw `yfinance` swallow the internal crumb `SSLError` and return an empty DataFrame, cleanly mapped to `HTTP 404` (`error_code = "NOT_FOUND"`) with zero placeholder or fabricated data returned.
- **Truthful Live Status:** **`LIVE VERIFICATION NOT PERFORMED`** (no external market data could be retrieved over TLS from Yahoo Finance in this environment). All 53 unit, service, and FastAPI endpoint tests using deterministic mocked responses passed.
