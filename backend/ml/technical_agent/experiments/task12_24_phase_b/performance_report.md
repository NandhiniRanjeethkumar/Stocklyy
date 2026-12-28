# Phase 6 — Performance & Payload Size Evaluation

**Test Harness:** Deterministic in-memory benchmark (`Python 3.13.5`) running `run_technical_analysis` + `sanitize_for_strict_json` + `json.dumps(..., allow_nan=False)` over `250` (`1y`), `500` (`2y`), and `1,250` (`5y`) OHLCV bars without modifying `yahoo_finance.py` caching.

---

## 1. Measured Latency & Response Payload Sizes

| Input Bars (`Lookback`) | `include_series` | `series_limit` | Returned Points | Compute Time | Sanitize + JSON Serialize Time | Total Serialization Size |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `250` (`~1y`) | `False` | `None` | `0` | `6.28 ms` *(cold)* | `0.17 ms` | **`11,055` bytes** (`10.8 KB`) |
| `250` (`~1y`) | `True` | `None` | `250` | `3.46 ms` | `3.23 ms` | **`225,944` bytes** (`220.6 KB`) |
| `500` (`~2y`) | `False` | `None` | `0` | `3.26 ms` | `0.21 ms` | **`11,065` bytes** (`10.8 KB`) |
| `500` (`~2y`) | `True` | `None` | `500` | `4.31 ms` | `6.82 ms` | **`450,949` bytes** (`440.4 KB`) |
| `500` (`~2y`) | `True` | `252` | `252` | `3.77 ms` | `3.71 ms` | **`238,583` bytes** (`233.0 KB`) |
| `1,250` (`~5y`) | `False` | `None` | `0` | `4.76 ms` | `0.24 ms` | **`11,092` bytes** (`10.8 KB`) |
| `1,250` (`~5y`) | `True` | `None` | `1,250` | `7.84 ms` | `17.42 ms` | **`1,126,374` bytes** (`1.07 MB`) |
| `1,250` (`~5y`) | `True` | `252` | `252` | `6.05 ms` | `4.00 ms` | **`238,752` bytes** (`233.2 KB`) |

---

## 2. Architectural Assessment & Recommendations

1. **Zero Compute Bottleneck:** Even `5y` (`1,250` bars × `27` fields/bar) computes + strict-JSON serializes in **`~25.3 ms`** total CPU time (a fraction of the `~430–530 ms` Yahoo network call when cache is cold).
2. **Reasonable Payload Bounds (`series_limit` + Schema Cap):**
   - Uncapped `5y` (`1,250` bars) produces `~1.07 MB` uncompressed JSON (typically `~200–300 KB` gzipped over HTTP).
   - Supporting configurable `series_limit` (`1..2000` hard schema ceiling) allows Phase D React UI charts to fetch `period="2y"` (or `5y`) for full `SMA(200)` / `Vol(60)` warm-up while requesting `series_limit=252` (`1y` visible window, `~233 KB`) or `65` (`3mo` window) — cutting response size by **`78.8%`** without losing warm-up accuracy.
3. **Zero Cache/Dependency Changes Needed:** Keeping `include_series=False` by default preserves `~11 KB` footprint for lightweight/scripted API consumers.
