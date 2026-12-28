# Task 12.30 — Mandatory AI Forecast Disclaimer Verification

## 1. Shared Constant & Reusable Component

- **Shared Constant:** `MANDATORY_FORECAST_DISCLAIMER` exported from [forecastDisclaimer.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/constants/forecastDisclaimer.js):
  > `"IMPORTANT: AI-generated forecasts are estimates based on historical market data and volatility. They are not guaranteed outcomes. Actual stock prices may differ significantly. This information is for research purposes only and should not be the sole basis for investment decisions."`
- **Reusable Component:** `<ForecastDisclaimer />` ([ForecastDisclaimer.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/ForecastDisclaimer.jsx)), styled prominently in amber/yellow warning colors (`.ta-forecast-disclaimer` in `App.css`: `rgba(245, 158, 11, 0.13)` background, `#F59E0B` left accent bar, `#FBBF24` alert icon & title, `#FEF3C7` readable prose — never hidden in tooltips or small footnotes).

---

## 2. Placement & Conditional Display Enforcement

| Surface | Behavior Implemented |
| --- | --- |
| Main Forecast Graph (`MainStockForecastChart.jsx`) | Renders `<ForecastDisclaimer />` directly below the SVG chart frame whenever `forecast_status === "AVAILABLE"`; otherwise displays an explicit `Forecast Overlay Unavailable` / pending validation message instead of implying a prediction exists. |
| Forecast Details Card (`TechnicalInsightsCards.jsx`) | Renders `<ForecastDisclaimer />` above the projection metrics when `forecast_status === "AVAILABLE"`. |
| Exported Forecast Reports (`exportForecastReport.js`) | Embeds `MANDATORY_FORECAST_DISCLAIMER` at the top and bottom of exported `.md` forecast reports (`downloadForecastMarkdownReport`). Refuses export when `forecast_status !== "AVAILABLE"`. |
| Research Reports (`History.jsx`) | Conditionally renders `<ForecastDisclaimer />` inside the report viewer modal whenever a saved report contains forecast output or `forecast_points`. |
