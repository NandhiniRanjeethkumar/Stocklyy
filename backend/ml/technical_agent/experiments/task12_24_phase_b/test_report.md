# Task 12.24 — Phase B Automated Test Report

**Test Interpreter:** `./backend/venv/bin/python` (`Python 3.13.5`)  
**Execution Nature:** 100% deterministic synthetic/mocked automated suites (`0` live network calls, `0` closed `TEST` data).

---

## 1. Exact Regression Suite Counts

| Suite | Scope | Run | Passed | Failed | Skipped | Duration | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`backend/ml/technical_agent/tests`** | [test_core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/tests/test_core.py) | `11` | **`11`** | `0` | `0` | `0.081s` | **PASS** |
| **`backend/tests`** (Technical Service) | [test_technical_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_technical_agent_service.py) | `6` | **`6`** | `0` | `0` | *(part of 0.403s)* | **PASS** |
| **`backend/tests`** (Technical API ASGI) | [test_technical_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_technical_api.py) | `6` | **`6`** | `0` | `0` | *(part of 0.403s)* | **PASS** |
| **`backend/tests`** (Fundamental & Peer Discovery) | `test_fundamental_agent_service.py` (`10`), `test_fundamental_api.py` (`14`), `test_peer_discovery.py` (`13`) | `37` | **`37`** | `0` | `0` | *(part of 0.403s)* | **PASS** |
| **Total Combined Automated Regression** | All Python test suites | **`60`** | **`60`** | **`0`** | **`0`** | **`0.484s`** | **100% PASS** |

---

## 2. Phase 7 Checklist Verification

1. Existing requests without `include_series` -> verified omitted (`test_successful_analysis_returns_200_and_strict_json`, `test_include_series_true_false_parity_and_preservation`).
2. Explicit `include_series=false` -> verified omitted & uncalculated (`test_include_series_true_and_explicit_false_endpoint_contracts`).
3. Explicit `include_series=true` (+ `series_limit`) -> verified (`test_chart_series_generation_warmup_order_and_consistency`).
4. Chronological date ordering -> asserted `dates == sorted(dates)` ascending.
5. Indicator warm-up `null` values -> verified exact boundaries (`daily_return`, `5d`, `20d`, `sma_20`, `sma_200`, `rsi_14`, `macd`, `macd_signal`, `volatility_60`).
6. OHLCV integrity -> asserted `open > 0`, `close > 0`, `high >= max(open, close)`, `low <= min(open, close)`, `volume >= 0` across all `260` series points.
7. `NaN` / `Infinity` prevention -> asserted `json.dumps(..., allow_nan=False)`.
8. Final series element vs scalar indicators + `latest_market_values` consistency -> asserted exact equality across every shared key.
9. Trend analysis preservation -> asserted identical across `include_series=False/True` + `series_limit`.
10. Volatility summary preservation -> asserted identical.
11. Technical conditions preservation -> asserted identical.
12. Authentication & error handling -> `401` missing/bad JWT, `422` invalid `series_limit` (`0`, `5000`), `400`/`404`/`500`/`502` error maps all verified.
