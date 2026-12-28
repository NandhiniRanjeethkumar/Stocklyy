# Indicator Alignment Report: Core Engine vs. Frontend (`Markets.jsx`) vs. Offline Scripts

**Purpose:** Document every alignment match and deliberate difference observed across:
1. **New Canonical Engine:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py)
2. **Existing Frontend Client Engine:** [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx#L84-L218)
3. **Offline Research Scripts:** [construct_panel_dataset.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/construct_panel_dataset.py#L23-L95) & [train_technical_model.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/scripts/train_technical_model.py#L42-L104)

---

## 1. Formula Comparison Matrix

| Indicator | `core.py` (Canonical Backend) | Frontend `Markets.jsx` | Offline `construct_panel_dataset.py` | Alignment & Rationale |
| :--- | :--- | :--- | :--- | :--- |
| **Price Basis** | Corporate-action adjusted OHLCV (`auto_adjust=True` in `get_technical_ohlcv_history`) | Unadjusted `Close` from `GET /stocks/history` (`auto_adjust=False`) | Proportional adjusted `Adj_Open/High/Low/Close` via $k_t = \text{Adj\_Close}/\text{Close}$ | **ALIGNED WITH OFFLINE RESEARCH:** Prevents fake `-50%`–`-80%` drops across stock splits/bonuses while preserving exact spot price on latest session (`k=1`). `Markets.jsx` untouched in Task 12.16 per UI freeze. |
| **SMA (20 / 50 / 200)** | Fixed exact periods (`20`, `50`, `200`); returns `null` if observations `< N` | `calculateSMA(data, 20)` clamps `p = Math.min(20, Math.max(2, len))` for tiny arrays (`Markets.jsx:86`) | `rolling(N, min_periods=N).mean()` | **MATHEMATICALLY IDENTICAL** when $N \ge 20$. `core.py` refuses period-shrinking so `"SMA_200"` never silently computes a shorter average. |
| **EMA (12 / 26 / 50)** | **SMA-seeded** (`EMA[p-1] = mean(Close[:p])`), $k = 2/(p+1)$ | **SMA-seeded** (`Markets.jsx:111-125`), $k = 2/(p+1)$ | `ewm(span=p, adjust=False).mean()` (unseeded from bar 0) | **100% ALIGNED WITH `Markets.jsx`** & TA-Lib convention. Over `2y` (~500 bars), $(1 - 2/51)^{450} < 10^{-8}$ so difference vs unseeded pandas `ewm` vanishes cleanly after warm-up. |
| **MACD (12, 26, 9)** | `EMA12 - EMA26`; Signal = **SMA-seeded** `EMA(9)` starting at index `25` | Same SMA-seeded EMA9 signal (`Markets.jsx:198-215`), clamps `(fast, slow, signal)` on short arrays | Unseeded `ewm(span=12/26/9, adjust=False)` | **100% ALIGNED WITH `Markets.jsx`** on `>= 34` bars without silent parameter shrinking. |
| **RSI (14)** | **Wilder SMA-seeded** over bars `1..14`, recursive $(13\bar{G} + G_t)/14$ (`core.py`) | **Wilder SMA-seeded** (`Markets.jsx:138-164`), clamps period if short | `ewm(alpha=1/14, min_periods=14, adjust=False)` (seeded at bar 0 without initial 14-bar SMA) | **100% ALIGNED WITH `Markets.jsx`** & TA-Lib Wilder textbook definition. After 200+ sessions, early-bar difference vs unseeded `ewm` decays below `10^-6`. Flat zero-variance sequences explicitly return `50.0`. |
| **Bollinger Bands (20, 2.0)** | `Middle = SMA(20)`; `Upper/Lower = Middle +/- 2 * std(ddof=1)` | `NOT IMPLEMENTED` in UI | `SMA(20) +/- 2 * rolling(20).std()` (`ddof=1`) | **100% IDENTICAL** to `construct_panel_dataset.py:85-88`. |
| **ATR (14)** | True Range + **Wilder SMA-seeded** mean over bars `1..14`, alpha `1/14` | `NOT IMPLEMENTED` in UI | `tr.ewm(alpha=1/14, min_periods=14, adjust=False)` | Canonical Wilder SMA-seeded initialization (`15` bars required); converges to `ewm` over `2y` lookback. |
| **Volatility (20)** | `Daily_Return.rolling(20).std(ddof=1)` (`21` bars min) | `NOT IMPLEMENTED` in UI | `Daily_Return.rolling(20).std(ddof=1)` (`construct_panel_dataset.py:91`) | **100% IDENTICAL** (`ddof=1` daily sample standard deviation). |
| **Trailing Returns (1D/5D/20D)** | Simple fractional return $(C_t / C_{t-h}) - 1$ | `MultiCompanyComparison` cumulative `%` since window start only | `Adj_Close.pct_change()`, `shift(-5)` | **IDENTICAL** causal simple return convention. |

---

## 2. Frontend Files Verification

Per Requirement 11, **zero edits** were applied to `frontend/src/pages/Markets.jsx` or any React file during Task 12.16. Notice `Markets.jsx` calculates `SMA-20`, `EMA-20`, `RSI-14`, and `MACD` client-side on `GET /stocks/history`; in a future frontend integration task, `Markets.jsx` or a new `/dashboard/technical` view can consume `/api/technical/analyze` directly so both UI and backend report identical adjusted indicators.
