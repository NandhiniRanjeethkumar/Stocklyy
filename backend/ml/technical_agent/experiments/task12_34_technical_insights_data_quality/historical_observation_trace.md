# Task 12.34 — Historical Observation Trace Across Pipeline Stages

**Lookback Requested by Technical Analysis UI:** `period = "2y"`, `include_series = True` (via [TechnicalAnalysis.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/TechnicalAnalysis.jsx) & [technicalService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/technicalService.js))

---

## 1. Stage-by-Stage Observation Count Verification (Live Data `2026-12-03`)

| Stage | `RELIANCE.NS` | `TCS.NS` | `INFY.NS` | Code Module |
| --- | ---: | ---: | ---: | --- |
| 1. Raw Yahoo Finance (`yf.Ticker(...).history(period="2y", auto_adjust=True)`) | `496` | `496` | `496` | `yahoo_finance.py` |
| 2. OHLCV Cleaning (`clean_yahoo_ohlcv_dataframe` valid rows) | `496` | `496` | `496` | [yahoo_finance.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/yahoo_finance.py) |
| 3. Technical Core Input (`run_technical_analysis` / `metadata.observation_count`) | `496` | `496` | `496` | [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) |
| 4. Scalar Indicators Calculated (`sma_200`, `macd`, `volatility_60`, etc.) | All 12 valid | All 12 valid | All 12 valid | [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) |
| 5. API `chart_series` (`returned_points` / `truncated_to_limit`) | `496` (`false`) | `496` (`false`) | `496` (`false`) | [technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py) |
| 6. Scalar vs. Last `chart_series` Row Max Abs Diff | `0.0` | `0.0` | `0.0` | Live API check |

*(Note: Forecast evaluation metrics showing `"40 origins"` in `Price Projection Status` represent walk-forward backtest origin count, completely separate from the `496` daily historical market bars.)*
