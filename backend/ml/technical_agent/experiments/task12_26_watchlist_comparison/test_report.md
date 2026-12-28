# Task 12.26 — Comparison API & Regression Test Report

**Interpreter:** `./backend/venv/bin/python` (`Python 3.13.5`)  
**Environment:** Isolated SQLite `:memory:` DB (`PRAGMA foreign_keys=ON`) + mocked `get_technical_ohlcv_history` executing real `analyze_stock_technicals` & `run_technical_analysis`.

---

## 1. Exact Regression Suite Counts

| Suite | Coverage | Run | Passed | Failed | Skipped | Duration | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`backend/ml/technical_agent/tests`** | [test_core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/tests/test_core.py) | `11` | **`11`** | `0` | `0` | `0.079s` | **PASS** |
| **`backend/tests`** (Comparison API) | [test_watchlist_comparison_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_watchlist_comparison_api.py) | `4` | **`4`** | `0` | `0` | *(part of 0.514s)* | **PASS** |
| **`backend/tests`** (Watchlists CRUD + Legacy) | [test_watchlists_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_watchlists_api.py) | `5` | **`5`** | `0` | `0` | *(part of 0.514s)* | **PASS** |
| **`backend/tests`** (Technical Service & API) | `test_technical_agent_service.py` (`6`), `test_technical_api.py` (`6`) | `12` | **`12`** | `0` | `0` | *(part of 0.514s)* | **PASS** |
| **`backend/tests`** (Fundamental & Peers) | `test_fundamental_agent_service.py` (`10`), `test_fundamental_api.py` (`14`), `test_peer_discovery.py` (`13`) | `37` | **`37`** | `0` | `0` | *(part of 0.514s)* | **PASS** |
| **Combined Automated Regression Total** | All Python test suites | **`69`** | **`69`** | **`0`** | **`0`** | **`0.593s`** | **100% PASS** |

---

## 2. All 15 Section-7 Verification Scenarios Covered

1. Authenticated comparison succeeds (`200`, `READY`).
2. Missing JWT returns `401`.
3. Invalid/expired JWT returns `401`.
4. Foreign user watchlist returns `404`.
5. Empty watchlist handled cleanly (`200`, `EMPTY_WATCHLIST`, empty arrays).
6. Multiple companies return separate series cleanly.
7. Base-100 formula exact (`100.0 -> 125.0`, `+25%`).
8. 40× starting price gap (`100` vs `4,000`) normalized cleanly onto common index.
9. Missing exchange-holiday dates preserved strictly as `null` (`None`) without fabrication.
10. Partial provider failure (`GOOD1`, `GOOD2`, `SHORT`, `FAIL`) preserves valid company series & normalised comparison.
11. Complete provider failure returns `502` with clear per-company error details (`ALL_COMPANIES_FAILED`).
12. Insufficient history (`10` bars) reported cleanly per company (`INSUFFICIENT_HISTORY`).
13. Individual technical data runs real `analyze_stock_technicals(..., include_series=True)` (`SMA 20/50/200`, `EMA 12/26/50`, `RSI 14`, `MACD`, `Bollinger`, `ATR 14`, `Vol 20/60 + Annualised`, `trend_analysis`, `technical_conditions`).
14. Existing Task 12.25 CRUD tests (`5/5 PASS`) continue passing cleanly.
15. Existing Technical (`23/23 PASS`) and Fundamental/Peer (`37/37 PASS`) regression suites pass cleanly.
