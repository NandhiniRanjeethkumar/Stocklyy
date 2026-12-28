# Data Quality & Provider Failure Handling Report

**Source Implementation:** `compare_watchlist_companies` in [watchlist_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/watchlist_service.py)

---

## Failure & Edge-Case Matrix (Verified via Isolated Tests)

| Scenario | Backend Behavior | HTTP Status | JSON Reporting |
| :--- | :--- | :---: | :--- |
| **Empty Watchlist (`0` items)** | Returns immediately with zero Yahoo calls | `200` | `comparison_status="EMPTY_WATCHLIST"`, `comparison_ready=False`, empty series |
| **Single Company (`1` valid item)** | Computes individual Technical Agent data (`supports_comparison=False` style readiness) | `200` | `comparison_status="INSUFFICIENT_COMPANIES"`, `comparison_ready=False`, `1` normalised entry + full `technical_analysis` |
| **Partial Provider Failure / Timeout** (`GOOD1.NS` + `GOOD2.NS` + `SHORT.NS` + `FAIL.NS`) | Isolates per-company results via bounded `ThreadPoolExecutor`; valid stocks still succeed & build normalised comparison | `200` | `comparison_status="PARTIAL_SUCCESS"`, `comparison_ready=True` (`succeeded_count=2`), failed rows report `status="FAILED"`, `error_code` (`INSUFFICIENT_HISTORY` / `PROVIDER_ERROR`), `error` |
| **Insufficient History (`< 20` bars)** | Technical Agent validation catches short OHLCV; failed company omitted from `normalised_series` | `200` (`PARTIAL`) / `400` (`ALL`) | `error_code="INSUFFICIENT_HISTORY"`, explicit required-session message |
| **Complete Provider Failure (`0` succeeded)** | Fails transparently without synthetic placeholders | `502` (`TIMEOUT`/`PROVIDER_ERROR`) / `404` (`NOT_FOUND`) / `400` | `success=False`, `comparison_status="ALL_COMPANIES_FAILED"`, per-company failure array intact |
| **Malformed / Duplicate Stored Ticker** (`BAD;SYM`, duplicate normalized `INFY`) | Pre-validates stored items with `resolve_symbol_and_market`; deduplicates `(ticker, market)` prior to calling `analyze_stock_technicals` | `200` / `400` | `INVALID_STORED_ITEM` / `DUPLICATE_STORED_ITEM` recorded; provider fetched once per unique valid ticker (`call_count=1`) |
| **`series_limit` + `auto_adjust=True` Consistency** | Reuses `analyze_stock_technicals(..., include_series=True, series_limit=series_limit)` | `200` | Guaranteed adjusted closes, `allow_nan=False`, and `> 20` company fan-out rejected `400` |
