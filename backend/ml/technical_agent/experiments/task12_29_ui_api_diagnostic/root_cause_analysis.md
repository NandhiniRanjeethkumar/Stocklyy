# Task 12.29 — Root Cause Analysis: `"No historical market data found for 'RELIANCE.NS'."`

**Observed Symptom:** `/dashboard/technical` displayed `No historical market data found for 'RELIANCE.NS'.` when analyzing `RELIANCE.NS` (`NSE`, `2Y`) against port `8000`, despite Task 12.28 having previously succeeded on port `8012`.

---

## 1. Verified Infrastructure & Network Findings (`2026-12-03T08:21–08:30 IST`)

1. **Both servers were active and running the latest Task 12.28 code:**
   - Backend (`lsof` / `ps`): `uvicorn app.main:app --reload` listening on `127.0.0.1:8000` (started `08:18:41 IST`, `cwd=.../backend`).
   - Frontend: `vite` listening on `127.0.0.1:5173` (started `08:19:58 IST`).
   - Port `8012` was only an ephemeral one-shot subprocess during Task 12.28 and is not running persistently.
   - Frontend configuration (`authService.js`, `technicalService.js`, `TechnicalAnalysis.jsx`) matched backend API routes, request schemas (`POST /api/technical/analyze`, JSON body `{symbol, market, period, include_series}`), and response fields (`chart_series`, `metadata`, `indicators`, etc.) identically.

2. **Live Provider Connectivity Check (`08:22–08:27 IST`):**
   - `scutil --proxy` returned an empty dictionary (`{}` — no system proxy).
   - `https://www.google.com` -> `HTTP 200`; `https://fc.yahoo.com` -> `HTTP 404` (DNS & general internet working).
   - `curl -v "https://query1.finance.yahoo.com/v8/finance/chart/RELIANCE.NS?range=5d&interval=1d"` -> TCP connected to `69.147.80.15:443`, then immediately failed on TLS ClientHello:
     `curl: (35) Recv failure: Connection reset by peer` (`ConnectionResetError(54)`).
   - `requests.get(...)` and `curl_cffi.requests.get(...)` identically failed on both `query1.finance.yahoo.com` and `query2.finance.yahoo.com` with `ConnectionResetError(54)` / `SSLError`.

---

## 2. Exact Application Error-Masking Defect Found

Inspection of `yfinance/scrapers/history.py` + `yf.Ticker('RELIANCE.NS').history(...)` with `DEBUG` logging captured:
1. During `stock.history(period="2y", interval="1d", auto_adjust=True)`, `yfinance` defaults to `raise_errors=False` (`YfConfig.debug.hide_exceptions=True`).
2. When `curl_cffi` failed with `SSLError('curl: (35) Recv failure: Connection reset by peer')` inside `yfinance.scrapers.history._make_request()`, `yfinance` **swallowed the exception internally** and returned an **empty `pd.DataFrame` `(0, 6)`** while emitting:
   - `[WARNING] Cookie/crumb fetch failed (SSLError), continuing without crumb`
   - `[ERROR] $RELIANCE.NS: possibly delisted; no price data found (period=2y)`
3. `backend/app/services/yahoo_finance.py` then passed that empty DataFrame to `clean_yahoo_ohlcv_dataframe()`, which saw `data.empty == True` and returned:
   - `"error_type": "NOT_FOUND"` -> FastAPI mapped to **HTTP `404 Not Found`**
   - `"message": "No historical market data found for 'RELIANCE.NS'."`
4. Thus a live TLS/network connectivity outage to Yahoo Finance was **falsely presented in the UI as a missing/delisted stock** (`404 NOT_FOUND`) instead of a provider connectivity failure (`502 PROVIDER_ERROR`).

---

## 3. Conclusion

- There was **no** frontend/backend port mismatch, **no** parameter/contract bug, and **no** overly aggressive filtering by the Task 12.28 OHLCV cleaner (the cleaner received `0` rows from `yfinance`).
- Two factors combined cleanly:
  1. **Live Yahoo TLS Connectivity Failure (`query1/query2.finance.yahoo.com` `Connection reset by peer` at `08:22 IST`).**
  2. **Silent `SSLError` masking in `yfinance.Ticker.history(..., raise_errors=False)` inside `backend/app/services/yahoo_finance.py`, misclassifying network/TLS outages as `404 NOT_FOUND`.**
