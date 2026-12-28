# Task 12.31 — Forecast Disclaimer Verification

- **Single Shared Frontend Constant:** `MANDATORY_FORECAST_DISCLAIMER` in [forecastDisclaimer.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/constants/forecastDisclaimer.js).
- **Single Backend Constant:** `MANDATORY_FORECAST_DISCLAIMER` in [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py) (verified byte-for-byte equal).
- **Placement Verified:**
  1. Directly below the unified forecast graph (`MainStockForecastChart.jsx` `<ForecastDisclaimer />` whenever `forecast_status === "AVAILABLE"`).
  2. Inside the Forecast Details card (`TechnicalInsightsCards.jsx` `<ForecastDisclaimer />`).
  3. Inside exported forecast reports (`exportForecastReport.js` `buildForecastMarkdownReport`).
  4. Inside the research report history modal (`History.jsx` `<ForecastDisclaimer />` when forecast content is present).
  5. Every `POST /api/technical/forecast` response includes `"mandatory_disclaimer"` non-null (`test_forecast_api.py` verified).
