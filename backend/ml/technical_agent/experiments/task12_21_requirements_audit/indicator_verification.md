# Phase 2 — Technical Indicator Formula & Consistency Verification

**Scope:** Read-only comparison between the backend engine ([core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) + [technical_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/technical_agent_service.py)) and frontend charts ([Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) fed by [yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py) `get_stock_history`).

---

## 1. Input Data & Corporate Action Consistency

| Dimension | Backend Technical Agent (`get_technical_ohlcv_history`) | Frontend Charts (`get_stock_history` via `GET /stocks/history`) | Parity Finding |
| :--- | :--- | :--- | :--- |
| **Adjustment Mode** | `auto_adjust=True` ([yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py#L63)) | `auto_adjust=False` ([yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py#L164)) | **DIVERGENCE:** Splits/dividends create artificial price drops in frontend SMAs/EMAs/RSI/MACD while backend adjusts smoothly. |
| **NaN / Missing Data Handling** | Preserves malformed rows so `validate_and_prepare_ohlcv` rejects `NaN`/`Inf`, non-positive prices, `H < L`, or `< 20` rows with explicit error codes. | `dropna(subset=["Open","High","Low","Close","Volume"])` silently drops incomplete rows before JSON output. | **DIVERGENCE:** Silent row drops on frontend path vs strict fail-closed validation on Technical Agent path. |
| **Warm-up Strategy** | Fixed canonical periods (`2y` default `~495` bars); returns `None` + `indicator_availability` when `< N` bars. | Dynamically clamps `period` parameters (`Math.min`) on short views (`1mo` ~22 bars) instead of withholding unready indicators. | **DIVERGENCE:** Frontend silently changes indicator definitions on `1mo` lookbacks. |

---

## 2. Indicator-by-Indicator Mathematical Verification

### 2.1 Simple Moving Average (`SMA`)
- **Backend (`core.py:239-247`):** Computes `SMA(20)`, `SMA(50)`, `SMA(200)` via exact cumulative sum arithmetic mean (`sum(close[t-N+1 : t+1]) / N`). Leading `N - 1` bars are `NaN`; JSON serializes insufficient warm-up as `null` (`None`).
- **Frontend (`Markets.jsx:84-99`):** `calculateSMA(data, 20)` computes rolling arithmetic mean for **`SMA(20)` only** (`SMA(50)` and `SMA(200)` do not exist on frontend).
  - **Edge Defect 1:** If `!data || data.length === 0`, `calculateSMA` returns `[]` (array) instead of `{ values: [], period: 0 }`.
  - **Edge Defect 2:** Clamps `p = Math.min(period, Math.max(2, data.length))` if `data.length < 20`.
- **Numerical Parity Check (synthetic `250` bars, 1-year simulation):**
  - Backend `sma_20`: `937.8320554821767`
  - Frontend `calculateSMA(20)`: `937.8320554821724` (matches within IEEE-754 float tolerance `~4e-12`).

### 2.2 Exponential Moving Average (`EMA`)
- **Backend (`core.py:250-269`):** Computes `EMA(12)`, `EMA(26)`, `EMA(50)` seeded at `index = period - 1` with `mean(close[:period])` and smoothing multiplier `k = 2.0 / (period + 1.0)`.
- **Frontend (`Markets.jsx:105-126`):** `calculateEMA(data, 20)` uses the **identical** SMA-seeded recursion with `k = 2 / (p + 1)`.
  - **Scope Mismatch:** Chart overlay computes **`EMA(20)`** while backend API exposes **`EMA(12)`, `EMA(26)`, `EMA(50)`** (and omits `ema_20`).
  - **Clamping Divergence:** Clamps `p = Math.min(period, Math.max(2, data.length))` when `< 20` bars.
- **Numerical Parity Check (`compute_ema_series(20)` vs JS `calculateEMA(20)` on `250` bars):**
  - Python `EMA(20)`: `929.303958829727`
  - Frontend `EMA(20)`: `929.303958829727` (exact match when given identical adjusted closes and `>= 20` bars).

### 2.3 Relative Strength Index (`RSI`)
- **Backend (`core.py:272-306`):** Wilder's `RSI(14)`, SMA-seeded over first `14` price differences (`min 15` bars), recursive Wilder update `(avg * 13 + curr) / 14`. Explicitly checks `if ag == 0.0 and al == 0.0: return 50.0` (flat series neutrality) and `if al == 0.0: return 100.0`.
- **Frontend (`Markets.jsx:132-167`):** Wilder's RSI using `p = Math.min(period, Math.max(3, Math.floor(data.length / 2)))`.
  - **Verified Exact Match on `>= 28` non-flat bars (`250` bars):** Both return `46.241779431918914`.
  - **Defect 1 (Period Shrinking on `1mo`):** On `22` trading days (`1mo`), `Math.floor(22 / 2) = 11`, so frontend computes **`RSI(11) = 58.4345`** while canonical **`RSI(14) = 57.2319`** (`1.20` point divergence), though UI still tries to display RSI(11).
  - **Defect 2 (Flat Series Bug on `flat_30_bars`):** Because `calculateRSI` only checks `avgLoss === 0 ? 100 : ...` without checking `avgGain === 0`, a flat price series returns **`100.0` (`Overbought ≥70`)** on frontend instead of **`50.0` (`Neutral`)** on backend.

### 2.4 Moving Average Convergence Divergence (`MACD`)
- **Backend (`core.py:309-340`):** `MACD(12, 26, 9)`:
  - `MACD Line = EMA(12) - EMA(26)` (valid at `index 25`, i.e., `26` bars).
  - `Signal Line = SMA-seeded EMA(9)` over `macd_line[25:]` (valid at `index 33`, i.e., `34` bars).
  - `Histogram = MACD Line - Signal Line` (`34` bars).
- **Frontend (`Markets.jsx:174-218`):** Identical mathematical definition when `data.length >= 36`:
  - **Verified Exact Match (`250` bars):**
    - Backend `(MACD, Signal, Hist)`: `(-19.119749523601286, -18.556574675511957, -0.5631748480893286)`
    - Frontend `(MACD, Signal, Hist)`: `(-19.119749523601286, -18.556574675511957, -0.5631748480893286)` (`< 1e-15` diff).
  - **Defect (`< 35` bars such as `1mo`):** Frontend scales parameters to **`MACD(8, 16, 5)`** (`(1.6782, 0.3754, 1.3028)`) whereas backend accurately reports `None` (`insufficient observations < 26 / 34`).

### 2.5 Historical Volatility (`volatility_20`, `atr_14`, `bollinger_*`)
- **Backend (`core.py:396-405`):**
  - `volatility_20`: Rolling 20-session sample standard deviation (`ddof=1`) of daily simple returns (`pd.Series(close).pct_change()`). Minimum warm-up: `21` bars.
  - **Annualization Status:** **NOT ANNUALIZED** — returns raw daily volatility in decimal fraction (e.g., `0.020477` = `2.05%` daily std dev; annualized `daily * sqrt(252)` = `0.325056` / `32.51%` is **not** computed or returned).
  - Supporting volatility indicators in `core.py`: `atr_14` (Wilder ATR, min `15` bars) and `bollinger_middle/upper/lower` (20-period SMA +/- `2.0 * sample_std(ddof=1)`, min `20` bars).
  - Additional gaps: No `volatility_60` / longer-term baseline comparison, no volatility regime classification (`Low` / `Normal` / `Elevated`), and no volatility time-series array.
- **Frontend (`Markets.jsx`, `Research.jsx`):**
  - **Zero historical volatility calculation or visualization exists anywhere in frontend.**
  - Note: `Research.jsx:1132` renders `Beta (Volatility)` from `GET /company/profile` (`info["beta"]`), which is third-party market Beta, not calculated historical return volatility.
