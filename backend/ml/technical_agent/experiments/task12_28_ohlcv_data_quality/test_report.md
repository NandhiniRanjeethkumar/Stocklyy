# Task 12.28 — Test & Regression Report

## 1. Executed Test Suites

Command run after final code changes:
```bash
cd backend && ./venv/bin/python -m unittest discover -s ml/technical_agent/tests -v && ./venv/bin/python -m unittest discover -s tests -v
```

| Test Module | Tests Passed | Status | Coverage |
| --- | --- | --- | --- |
| `ml/technical_agent/tests/test_core.py` | **11 / 11** (`0.065s`) | PASS | Exact SMA/EMA/RSI/MACD/Bollinger/ATR/Volatility formulas, trend, conditions, `chart_series`, strict `core.py` validation |
| `tests/test_fundamental_agent_service.py` | **10 / 10** | PASS | Fundamental Agent service regression |
| `tests/test_fundamental_api.py` | **11 / 11** | PASS | Fundamental API endpoint regression |
| `tests/test_peer_discovery.py` | **11 / 11** | PASS | Peer discovery regression |
| `tests/test_technical_agent_service.py` | **6 / 6** | PASS | Technical Agent service, freshness, warnings, strict `core` pass-through |
| `tests/test_technical_api.py` | **6 / 6** | PASS | `/api/technical/analyze` contract, auth, status codes, schema checks |
| `tests/test_watchlist_comparison_api.py` | **4 / 4** | PASS | Multi-stock Base-100 watchlist comparison regression |
| `tests/test_watchlists_api.py` | **5 / 5** | PASS | Multi-watchlist CRUD & ownership isolation regression |
| `tests/test_yahoo_ohlcv_cleaning.py` (new) | **10 / 10** | PASS | Clean OHLCV + `auto_adjust=True`, `NaN` in `open`, `±inf` in `open`, `NaN` in `H/L/C/V`, all-invalid dataset, `>10%` threshold, missing cols, booleans/strings, duplicate/unsorted dates + bad OHLC envelope + negative volume, MultiIndex headers, end-to-end `/api/technical/analyze` `RELIANCE.NS` `5y` (`include_series=True`) |
| **Combined Backend Total** | **79 / 79** (`0.728s`) | **ALL PASSED** | `0` failed, `0` skipped |

---

## 2. Frontend Build, Lint & Integrity Verification

- `cd frontend && npx oxlint src/pages/TechnicalAnalysis.jsx src/components/technical/ src/services/technicalService.js src/App.jsx src/components/DashboardLayout.jsx src/pages/Dashboard.jsx`: **0 warnings, 0 errors** (`10` files, `87ms`).
- `cd frontend && npm run build`: **PASS** (`2165` modules transformed in `383ms`).
- Upstream SHA-256 verification (`task12_14_final_training/SHA256_manifest.csv`): **27 / 27** files verified (`mismatches: 0`).
