# Phase 4 — Price & Indicator Charts Verification

**Sources Inspected:** [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx), [Research.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Research.jsx), [Landing.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Landing.jsx), [authService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/authService.js), [stocks.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/stocks.py), [technical.py router](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py).

---

## 1. Chart Inventory & Data Provenance

| Chart / Visual | Where Implemented | Data Source | Live API vs Mock | Current Status |
| :--- | :--- | :--- | :--- | :--- |
| **Historical Stock Price Chart** | `Markets.jsx` (`MediumStockChart`, L497-619) & `Research.jsx` (L785-859) | `GET /stocks/history` (`auto_adjust=False`) via `authService.getStockHistory` | **Actual API Data** (Yahoo Finance via `yfinance`) | **Implemented** (uses unadjusted close, not `/api/technical/analyze`) |
| **Multi-Company Comparison Chart** | `Markets.jsx` (`MultiCompanyComparison`, L927-1242) | `GET /stocks/history` | **Actual API Data** (0% baseline normalized) | **Implemented** (up to 6 stocks; price only) |
| **SMA Overlay** | `Markets.jsx` (L265-268, L348-360, L560-566) | Client-side JS `calculateSMA(data, 20)` over `GET /stocks/history` | **Actual API OHLCV** (JS-computed) | **Partial:** Plots **`SMA(20)` only**; omits `SMA(50)` & `SMA(200)` computed by backend |
| **EMA Overlay** | `Markets.jsx` (L270-273, L362-375, L568-574) | Client-side JS `calculateEMA(data, 20)` over `GET /stocks/history` | **Actual API OHLCV** (JS-computed) | **Partial:** Plots **`EMA(20)` only**; omits backend `EMA(12)`, `EMA(26)`, `EMA(50)` |
| **RSI Sub-Panel Chart** | `Markets.jsx` (L624-729) | Client-side JS `calculateRSI(data, 14)` over `GET /stocks/history` | **Actual API OHLCV** (JS-computed) | **Partial:** Interactive SVG (`70`/`50`/`30` bands), but clamps to `RSI(11)` on `1mo` & flat-series bug (`100` instead of `50`) |
| **MACD Sub-Panel Chart** | `Markets.jsx` (L732-867) | Client-side JS `calculateMACD(data, 12, 26, 9)` over `GET /stocks/history` | **Actual API OHLCV** (JS-computed) | **Partial:** Renders MACD line, Signal dashed line, Histogram bars, zero line; alters `(12,26,9)` to `(8,16,5)` on `1mo` |
| **Historical Volatility Visualization** | Nowhere (`Markets.jsx`, `Research.jsx`, `Dashboard.jsx`) | None | N/A | **NOT IMPLEMENTED** (no Volatility line/band, no Bollinger Band overlay, no ATR panel) |

*(Note: Decorative marketing bars in [Landing.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Landing.jsx#L50-L56) use static `[35, 55, 42, 75, 60, 90, 72, 100]` purely as a landing-page illustration, not a stock chart. All workspace stock charts use live API responses from `GET /stocks/history`.)*

---

## 2. Backend-to-Frontend Chart Pipeline Gaps

1. **Zero Integration with `POST /api/technical/analyze`:**
   - Searching all files under `frontend/src/` confirms `/api/technical/analyze` is **never called**. Unlike `Fundamental Agent` (which has [fundamentalService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/fundamentalService.js) and [Fundamentals.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Fundamentals.jsx)), there is no `technicalService.js` and no Technical Analysis page or panel consuming `/api/technical/analyze`.
2. **Backend API Returns Scalars Only:**
   - [TechnicalAnalysisResponse](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/technical.py#L129-L141) only outputs latest-session scalar values (`sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50`, `rsi_14`, `macd`, `macd_signal`, `macd_histogram`, `bollinger_*`, `atr_14`, `volatility_20`), **without historical time-series arrays** needed to plot backend-authoritative adjusted charts without re-computing in React.
3. **Price & Period Misalignments:**
   - `Markets.jsx` uses `GET /stocks/history` (`auto_adjust=False`) and defaults `period = "1y"` (also allows `1mo`, `3mo`, `6mo`, `5y`), whereas `/api/technical/analyze` requires `period in {"1y", "2y", "5y"}` (`default="2y"`) with `auto_adjust=True`.
   - `Research.jsx` plots closing price OHLCV cleanly, with **zero indicator overlays** (no SMA, EMA, RSI, MACD, or volatility).
4. **Test Coverage Gap:**
   - `frontend/package.json` has `oxlint` (`0` errors, `13` warnings) and `vite build` (passes), **but 0 unit/component/E2E tests exist** for `Markets.jsx` or `Research.jsx` charts.
