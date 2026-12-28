# Task 12.34 — Live Provider, API & Rendered Component Verification (`2026-12-03`)

**Backend Endpoint Verified:** `POST http://127.0.0.1:8000/api/technical/analyze` (`period="2y"`, `include_series=True`)

---

## 1. Live Multi-Stock Matrix (`RELIANCE.NS`, `TCS.NS`, `INFY.NS`)

| Metric | `RELIANCE.NS` | `TCS.NS` | `INFY.NS` |
| --- | --- | --- | --- |
| Raw Yahoo Observations | `496` | `496` | `496` |
| Valid Cleaned Observations | `496` (`0` removed) | `496` (`0` removed) | `496` (`0` removed) |
| Observations Supplied to Indicator Engine | `496` | `496` | `496` |
| Observations Returned in `chart_series` | `496` (`truncated_to_limit=false`) | `496` (`truncated_to_limit=false`) | `496` (`truncated_to_limit=false`) |
| SMA 20 / 50 / 200 Available | `true / true / true` (`₹1,352.62 · ₹1,262.73 · ₹1,317.90`) | `true / true / true` (`₹2,478.77 · ₹2,353.19 · ₹2,330.93`) | `true / true / true` (`₹1,144.46 · ₹1,090.56 · ₹1,129.25`) |
| EMA 12 / 26 / 50 Available | `true / true / true` (`₹1,356.35 · ₹1,327.63 · ₹1,299.91`) | `true / true / true` (`₹2,516.89 · ₹2,470.03 · ₹2,408.27`) | `true / true / true` (`₹1,149.45 · ₹1,134.38 · ₹1,114.97`) |
| RSI 14 Available | `true` (`52.66`, `Neutral`) | `true` (`52.99`, `Neutral`) | `true` (`53.75`, `Neutral`) |
| MACD Available (Line / Signal / Hist) | `true` (`28.719 / 34.900 / -6.181`, `Softening (Below Signal)`) | `true` (`46.858 / 44.514 / 2.344`, `Bullish (Above Signal)`) | `true` (`15.065 / 14.807 / 0.258`, `Bullish (Above Signal)`) |
| Volatility 20 / 60 Available | `true / true` (`1.00% daily / 15.95% ann.` vs `1.99% / 31.63%`, `0.50x`) | `true / true` (`2.16% daily / 34.35% ann.` vs `2.05% / 32.52%`, `1.06x`) | `true / true` (`2.02% daily / 32.12% ann.` vs `2.15% / 34.10%`, `0.94x`) |
| Volatility Regime | `LOW_VS_60D` (`Low vs 60D`) | `NORMAL_VS_60D` (`Normal vs 60D`) | `NORMAL_VS_60D` (`Normal vs 60D`) |
| Scalar vs `chart_series[-1]` Max Diff | `0.0` | `0.0` | `0.0` |

## 2. React Component Rendering & Browser Tool Scope Note

- **React SSR Markup Verification (against the live port `8000` JSON payloads above):**
  - Executed `renderToStaticMarkup(<TechnicalInsightsCards analysis={api} />)` via Vite `ssrLoadModule` for all three stocks (`RELIANCE.NS`, `TCS.NS`, `INFY.NS`).
  - Verified zero occurrences of `"Volatility history unavailable"`, `"Moving-average comparison unavailable"`, `"MACD signal unavailable"`, or `"MACD requires 34 trading sessions"`.
- **Host Chrome DevTools Limitation:**
  - Live browser automation via Chrome DevTools (`browser` subagent) could not connect to host Chrome (`Could not find DevToolsActivePort for chrome at /Users/nandhini/Library/Application Support/Google/Chrome/DevToolsActivePort (ENOENT: no such file or directory)`). Live API data, OHLCV counts, indicator calculations, and React HTML output for `<TechnicalInsightsCards />` are fully verified.
