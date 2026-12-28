# Task 12.28 — Root Cause Analysis: `NaN or infinity values detected in OHLCV column 'open'.`

## 1. Exact Root Cause Identified

When calling `yfinance.Ticker(sym).history(period="5y" | "2y", interval="1d", auto_adjust=True)` for Indian NSE equities (`RELIANCE.NS`, `TCS.NS`, `INFY.NS`) on `2026-12-02 / 2026-12-03 IST`, Yahoo Finance returned the trailing session bar (`2026-12-02 00:00:00+05:30`) in a partially populated / settlement-pending state:

```
Date                        Open   High   Low    Close    Volume     Dividends  Stock Splits
2026-11-30 00:00:00+05:30   1389.0 1391.0 1373.7 1383.40  13388167   0.0        0.0
2026-12-01 00:00:00+05:30   1378.0 1388.0 1367.7 1369.10  20591561   0.0        0.0
2026-12-02 00:00:00+05:30   NaN    NaN    NaN    NaN      16130968   0.0        0.0   <-- INCOMPLETE BAR
```

Measured live counts across providers on `2026-12-03T00:21 IST`:
- `RELIANCE.NS` (`2y`): `496` rows, `NaN` counts `{'Open': 1, 'High': 1, 'Low': 1, 'Close': 1, 'Volume': 0}` (date `2026-12-02`, Volume `16130968`).
- `RELIANCE.NS` (`5y`): `1236` rows, `NaN` counts `{'Open': 1, 'High': 1, 'Low': 1, 'Close': 1, 'Volume': 0}` (date `2026-12-02`, Volume `16130968`).
- `TCS.NS` (`2y` & `5y`): `496` / `1236` rows, `NaN` counts `{'Open': 1, 'High': 1, 'Low': 1, 'Close': 1, 'Volume': 0}` (date `2026-12-02`, Volume `3528576`).
- `INFY.NS` (`2y` & `5y`): `496` / `1236` rows, `NaN` counts `{'Open': 1, 'High': 1, 'Low': 1, 'Close': 1, 'Volume': 0}` (date `2026-12-02`, Volume `7394170`).
- US ticker checked for contrast (`AAPL` `5y`): zero `NaN` rows.

---

## 2. Step-by-Step Pipeline Trace Showing Why Failure Occurred

1. **Yahoo Finance Retrieval (`backend/app/services/yahoo_finance.py`):**
   `stock.history(period=period, interval="1d", auto_adjust=True)` returned a DataFrame where `2026-12-02` had `NaN` for `Open`, `High`, `Low`, `Close`, while `Volume` (`16130968`), `Dividends` (`0.0`), and `Stock Splits` (`0.0`) were populated.
2. **Insufficient Row Filtering (`yahoo_finance.py` line 79 previously):**
   `data = data.dropna(how="all").reset_index()` only drops rows where **all** columns are `NaN`. Because `Volume`, `Dividends`, and `Stock Splits` were non-null, `dropna(how="all")` preserved the corrupted `2026-12-02` row.
3. **Record Construction (`yahoo_finance.py` lines 89–96 previously):**
   Each row was copied verbatim as dicts (`{"date": "2026-12-02", "open": nan, "high": nan, "low": nan, "close": nan, "volume": 16130968}`) without checking column types, MultiIndex headers, numeric finiteness, `±inf`, or OHLC invariants.
4. **Service Boundary (`backend/app/services/technical_agent_service.py` line 230):**
   `analyze_stock_technicals()` passed `raw_records` directly to `run_technical_analysis()`.
5. **Core Engine Strict Validation (`backend/ml/technical_agent/core.py` lines 194–209):**
   Loop `for col in ["open", "high", "low", "close", "volume"]:` inspected `"open"` first, hit `np.isnan(arr).any() == True`, and raised:
   `OHLCVValidationError("NON_FINITE_VALUES", "NaN or infinity values detected in OHLCV column 'open'.")`
6. **Router Response (`backend/app/routers/technical.py` lines 87–90):**
   Mapped `NON_FINITE_VALUES` to HTTP `400 Bad Request`, causing `/dashboard/technical` to surface `NaN or infinity values detected in OHLCV column 'open'.`

---

## 3. Additional Ingestion Risks Verified

Inspection also identified related defensive gaps at the provider boundary (now addressed):
- `pd.MultiIndex` columns in certain `yfinance` calls (`('Open', 'RELIANCE.NS')`) were not flattened cleanly.
- Missing required columns could fail downstream rather than immediately with structured diagnostics.
- `±inf`, boolean coercion (`True`/`False` -> `1`/`0`), non-numeric strings, bad OHLC envelopes (`High < Low`), unparseable dates, unsorted rows, and mixed-offset timestamps could corrupt or fail without clear invalid-row threshold tracking.
- Timezone conversion via `.tz_convert("UTC")` must **not** be applied at ingestion because NSE local midnights (`+05:30`) would shift backward by 1 calendar day (`2026-12-01` -> `2026-11-30`).
