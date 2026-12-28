# Task 12.34 — Indicator Availability & Warmup Verification Report

**Canonical Engine:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py)  
**Frontend Card Logic:** [technicalInsights.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/utils/technicalInsights.js)

---

## 1. Preserved Canonical Warmup Thresholds (`INDICATOR_WARMUP_REQUIREMENTS`)

All backend indicator formulas and warmup thresholds remain strictly untouched:

| Indicator | Required Valid Bars | Verified Behavior (`>= req` vs `< req`) |
| --- | ---: | --- |
| `sma_20` | `20` | Populated at `N >= 20`; `"Unavailable"` below `20` |
| `sma_50` | `50` | Populated at `N >= 50`; `"Unavailable"` below `50` |
| `sma_200` | `200` | Populated at `N = 250` & live `496`; strictly `available=False` at `N = 120` (`Insufficient observations (120 < 200 required)`) |
| `ema_12` / `ema_26` / `ema_50` | `12` / `26` / `50` | Populated at respective warmup thresholds; displayed in Moving Averages values strip when non-null |
| `rsi_14` | `15` | Reads `RSI_MOMENTUM_ZONE` + `indicator_availability.rsi_14` |
| `macd` / `macd_signal` / `macd_histogram` | `26` / `34` / `34` | Verified at `N = 28`: `macd` available, `macd_signal`/`macd_histogram` strictly `None`; frontend shows `status: "Unavailable"` (never `"No clear momentum signal"`) when `< 34` |
| `volatility_20` / `volatility_60` | `21` / `61` | Verified at `N = 28`: `volatility_20` available, `volatility_60` strictly `None`; at `N >= 61` both valid with ratio |

## 2. Display-Window vs Calculation Separation

- Verified in [test_technical_insights_completeness.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_technical_insights_completeness.py) that passing `series_limit=63` truncates only the chart array (`63` bars) while leaving `indicators` (`sma_200`, `volatility_60`, `macd`) and `volatility_summary` identically computed from all `300` full history bars.
- In [MainStockForecastChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MainStockForecastChart.jsx), toggling `3M` / `6M` / `1Y` / `All` alters only `histSeries` for SVG zooming and never touches `TechnicalInsightsCards`.
