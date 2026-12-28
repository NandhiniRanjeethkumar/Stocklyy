# Task 12.27 — Chart & Visualization Verification

## 1. Zero Frontend Financial Calculation Verification

All price curves, technical overlays, oscillators, volatility metrics, returns, and Base-100 normalised lines are rendered strictly from backend payloads:
- Single-stock charts (`TechnicalChartsStack.jsx`) bind directly to `analysis.chart_series[]`:
  - Price & Moving Averages: `close`, `sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50`
  - Volatility envelope: `bollinger_upper`, `bollinger_middle`, `bollinger_lower`
  - RSI panel: `rsi_14` (with `70` Overbought / `30` Oversold reference lines)
  - MACD panel: `macd`, `macd_signal`, `macd_histogram`
  - Volatility panel: toggleable between `volatility_20_annualized` / `volatility_60_annualized` and daily `volatility_20` / `volatility_60`
  - ATR panel: `atr_14` (currency) and `atr_pct_14` (%)
- Watchlist comparison (`WatchlistsSection.jsx` `ComparisonChartSVG`) binds directly to `comparison.aligned_timeline[]` (`row.values[ticker]`) and `comparison.normalised_series[]` (`points[].pct_change_from_start`).

`formatters.js` contains only display number/currency/percentage formatting and SVG polyline segmentation (`buildPolylineSegments`).

---

## 2. Missing Dates, Warm-Up Windows & Sparse Data Rules

- `buildPolylineSegments(coords)` splits SVG `<polyline>` runs whenever a point is `null`, `undefined`, or `NaN`.
- Consequence verified by static inspection:
  1. Warm-up intervals (e.g., first 19 bars of `SMA 20`, first 49 bars of `SMA 50`, first 199 bars of `SMA 200`, initial RSI/MACD/volatility warm-up bars) are omitted cleanly rather than plotted as `0`.
  2. Cross-market comparison holidays in `aligned_timeline` where a company's value is `null` produce real visual path breaks rather than forward-filling or dropping to zero.
  3. On hover, a `null` value reports `"Market closed"` instead of inventing a synthetic index value.

---

## 3. Scale Separation & Isolation Verification

- The multi-company Base-100 chart renders exclusively inside `ComparisonChartSVG` (`y` axis formatted as index units relative to `100.0`).
- Individual raw currency price charts (`INR ₹` vs `USD $`) and moving-average/oscillator panels never mix onto the Base-100 Y-axis; selecting any company row in `Watchlist Performance & Drilldown` opens an isolated `<TechnicalChartsStack />` labeled `"Displayed on its own raw price & indicator axes (never mixed with Base-100 scale)"`.

---

## 4. Verification Method

- `npx oxlint` on `TechnicalChartsStack.jsx`, `formatters.js`, `WatchlistsSection.jsx`: **0 errors, 0 warnings**.
- `npm run build` (`vite build`): **2165 modules bundled cleanly**.
- Backend schema/series parity verified across `69/69` backend tests (`test_chart_series_generation_warmup_order_and_consistency`, `test_multi_company_normalisation_missing_dates_and_technical_reuse`).
- Note: Interactive Chrome visual rendering check could not run because `chrome_devtools` MCP reported `DevToolsActivePort` missing (Chrome remote debugging not enabled in local environment).
