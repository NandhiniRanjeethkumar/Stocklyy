# Task 12.29 — Port `8000` vs Port `8012` Comparison

| Dimension | Port `8012` (Task 12.28 Verification at `00:26 IST`) | Port `8000` (Pre-Fix Diagnostic at `08:22 IST`) | Port `8000` (Post-Fix Verification at `08:30 IST`) |
| --- | --- | --- | --- |
| Server Process | Ephemeral subprocess started for Task 12.28 & terminated afterward | Existing `uvicorn app.main:app --reload` (PID `3384`/`3487`, started `08:18:41 IST`) | Same `uvicorn --reload` process after reloading `yahoo_finance.py` |
| Code Version | Task 12.28 cleaner + `raise_errors=False` (default) | Task 12.28 cleaner + `raise_errors=False` | Task 12.29 fix (`raise_errors=True` + `_classify_provider_error` TLS detection) |
| Upstream Yahoo TLS (`query1`/`query2`) | Reachable (`RELIANCE.NS` returned `496`/`1236` rows) | Reset by peer at TLS ClientHello (`SSLError` / `curl: 35`) | Reset by peer at TLS ClientHello (`SSLError` / `curl: 35`) |
| `RELIANCE.NS` (`2y`) HTTP Status & Code | **200** (`obs=495`, `valid_with_warnings`) | **404 `NOT_FOUND`** (`No historical market data found for 'RELIANCE.NS'.`) | **502 `PROVIDER_ERROR`** (`Unable to reach market data provider for 'RELIANCE.NS' (SSLError)...`) |
| `RELIANCE.NS` (`5y`) HTTP Status & Code | **200** (`obs=1235`, `valid_with_warnings`) | **404 `NOT_FOUND`** | **502 `PROVIDER_ERROR`** |
| `TCS.NS` (`2y`/`5y`) HTTP Status & Code | **200** (`5y`: `obs=1235`, `valid_with_warnings`) | **404 `NOT_FOUND`** (`2y`) | **502 `PROVIDER_ERROR`** (`2y`) |
| `INFY.NS` (`2y`/`5y`) HTTP Status & Code | **200** (`5y`: `obs=1235`, `valid_with_warnings`) | **404 `NOT_FOUND`** (`2y`) | **502 `PROVIDER_ERROR`** (`2y`) |

**Key Conclusion:** The behavioral difference between port `8012` (Task 12.28) and port `8000` (Task 12.29) was **not** caused by stale code or wrong ports — it occurred because Yahoo `query1/query2` TLS connections succeeded at `00:26 IST` and failed with `Connection reset by peer` at `08:22 IST`, while `yfinance`'s default `raise_errors=False` converted that `SSLError` into an empty DataFrame and caused our backend to return a misleading `404 NOT_FOUND`.
