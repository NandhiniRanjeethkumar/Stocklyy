# Task 12.28 — Live API Verification Report

## 1. Execution Environment & Server Verification

Started a live FastAPI server (`./venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8012`) outside the sandbox (required for live PostgreSQL TCP `5432` + outbound Yahoo Finance HTTPS `443`), generated a valid JWT token for an existing PostgreSQL user, and invoked `POST /api/technical/analyze` with `include_series=True` against live Yahoo Finance data. Temporary server process was cleanly terminated after verification.

---

## 2. Live API Results Observed (`2026-12-03T00:26 IST`)

| Symbol | Market | Period | HTTP Status | Raw Yahoo Rows -> Invalid Removed -> Remaining | Latest Bar Date | `data_quality_status` | Finite OHLCV Check (`open/high/low/close/volume`) | `close` & `sma_200` Series/Scalar Parity | Warning Emitted |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `RELIANCE.NS` | `NSE` | `5y` | **200** | `1236 -> 1 -> 1235` | `2026-12-01` | `valid_with_warnings` | **0** non-finite values | `True` / `True` | `Removed 1 invalid/incomplete provider OHLCV row(s) for 'RELIANCE.NS' (5y) [non-finite(open/high/low/close); date(s): 2026-12-02]; 1235 valid observations retained.` |
| `RELIANCE.NS` | `NSE` | `2y` | **200** | `496 -> 1 -> 495` | `2026-12-01` | `valid_with_warnings` | **0** non-finite values | `True` / `True` | `Removed 1 invalid/incomplete provider OHLCV row(s) for 'RELIANCE.NS' (2y) [non-finite(open/high/low/close); date(s): 2026-12-02]; 495 valid observations retained.` |
| `TCS.NS` | `NSE` | `5y` | **200** | `1236 -> 1 -> 1235` | `2026-12-01` | `valid_with_warnings` | **0** non-finite values | `True` / `True` | `Removed 1 invalid/incomplete provider OHLCV row(s) for 'TCS.NS' (5y) [non-finite(open/high/low/close); date(s): 2026-12-02]; 1235 valid observations retained.` |
| `INFY.NS` | `NSE` | `5y` | **200** | `1236 -> 1 -> 1235` | `2026-12-01` | `valid_with_warnings` | **0** non-finite values | `True` / `True` | `Removed 1 invalid/incomplete provider OHLCV row(s) for 'INFY.NS' (5y) [non-finite(open/high/low/close); date(s): 2026-12-02]; 1235 valid observations retained.` |

---

## 3. Frontend Impact Assessment

- Previously, `POST /api/technical/analyze` returned HTTP `400` (`"NaN or infinity values detected in OHLCV column 'open'."`), which `/dashboard/technical` displayed directly in the error alert card.
- With the fix active in the backend, `POST /api/technical/analyze` returns HTTP `200` with complete valid `chart_series`, scalars, and `validation_warnings`, resolving the blocking production error without suppressing warnings or modifying frontend error handling.
- *(Operational note: if a pre-existing `uvicorn` instance on port `8000` was started without `--reload`, restarting it loads the updated `yahoo_finance.py` and `technical_agent_service.py` code immediately. Automated Chrome click-through was not executed in this session because Chrome remote debugging / `DevToolsActivePort` was unavailable.)*
