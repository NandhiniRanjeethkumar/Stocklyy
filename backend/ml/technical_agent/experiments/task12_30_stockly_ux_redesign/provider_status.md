# Task 12.30 — Live Market Data Provider Status Report

**Checked At:** `2026-12-03T19:39–19:46 IST`

---

## 1. Current Yahoo Finance Connectivity Status

Unlike Task 12.29 (`08:22 IST`, when `query1/query2.finance.yahoo.com` reset TLS ClientHello connections), live Yahoo Finance (`yfinance` with `auto_adjust=True`, Task 12.28 safe cleaner, and Task 12.29 `raise_errors=True` error mapping) responded cleanly during Task 12.30 checks:

| Check | Ticker(s) / Action | HTTP Status | Observed Data |
| --- | --- | --- | --- |
| Direct `yfinance` probe | `RELIANCE.NS`, `TCS.NS`, `INFY.NS`, `AAPL` (`5d`) | Live OK | `.NS` bars through `2026-12-03`; `AAPL` through `2026-12-02` |
| `POST /api/technical/analyze` (`2y`, `include_series=true`) | `RELIANCE.NS` | **200 OK** | `496` valid bars, latest `2026-12-03`, `close=1335.70`, `trend=MIXED`, `vol_regime=LOW_VS_60D` |
| `POST /api/technical/analyze` (`5y`, `include_series=true`) | `RELIANCE.NS` | **200 OK** | `1236` valid bars, latest `2026-12-03`, `close=1335.70`, `trend=MIXED` |
| `POST /api/technical/analyze` (`2y`, `include_series=true`) | `TCS.NS` | **200 OK** | `496` valid bars, latest `2026-12-03`, `close=2500.00`, `trend=UPWARD` |
| `POST /api/technical/analyze` (`2y`, `include_series=true`) | `INFY.NS` | **200 OK** | `496` valid bars, latest `2026-12-03`, `close=1151.80`, `trend=MIXED` |
| Live Multi-Watchlist CRUD + `/compare` | Temporary list (`RELIANCE.NS`, `TCS.NS`) | **201 / 200** | `comparison_status=READY`, `comparison_ready=True`, `247` dates; renamed & deleted cleanly |

---

## 2. Preserved Resilience Safeguards

- Task 12.28 safe OHLCV cleaner (`clean_yahoo_ohlcv_dataframe`) remains active without weakening strict `core.py` validation.
- Task 12.29 HTTP `502 PROVIDER_ERROR` handling remains intact so intermittent TLS resets are surfaced accurately in `TechnicalAnalysis.jsx` and `Watchlist.jsx` without showing fake prices or misreporting `404 NOT_FOUND`.
- No unverified external provider fallback added.
