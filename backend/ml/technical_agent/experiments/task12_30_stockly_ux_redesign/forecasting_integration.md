# Task 12.30 — Forecasting Integration & Empirical Gate Status

## 1. Current Validation Status

- **Production Forecasting Status:** **Validation Pending** (`forecast={null}` in `TechnicalAnalysis.jsx`).
- **Horizon Selectors Ready:** Both **`1 Week` (`1w` = `5` trading sessions)** and **`1 Month` (`1m` = `21` trading sessions)** update the chart header, pending status callout, and forecast availability card cleanly.

---

## 2. Why Live Mock / Unvalidated Forecasts Are Blocked

Per Task 12.22 (`forecast_validation_protocol.md`, `implementation_roadmap.md`) and Task 12.30 governance:
1. Prior multi-stock ML classification experiments did not clear pre-registered walk-forward gates.
2. Any production statistical forecasting backend (candidate baseline Naive Persistence vs Shrunk Log-Return Drift / Damped Holt ETS) must first pass chronological walk-forward validation inside approved development folds (`<= 2022-06-24`, zero access to permanently closed `TEST` data) reporting scale-free **MAE**, **RMSE**, **MASE**, and empirical **80% / 95% Prediction Interval Coverage** (`72%–88%` band for `80%` intervals).
3. Phase E walk-forward tournament and formal Phase F backend endpoint (`/api/technical/forecast`) remain unapproved at this milestone; therefore, `MainStockForecastChart.jsx` and `TechnicalInsightsCards.jsx` display an honest `Pending Walk-Forward Validation` state with zero synthetic forecast numbers or accuracy claims.

---

## 3. Ready Integration Points for Phase F Backend

- When `/api/technical/forecast` returns `forecast_status === "AVAILABLE"` with chronological `forecast_points[]` (`point_estimate`, `lower_80`, `upper_80`, `lower_95`, `upper_95`), `summary_projection`, and `evaluation` (`mase`, `mae`, `rmse`), `MainStockForecastChart.jsx` plots the dashed forecast extension, shaded uncertainty bands, endpoint callouts, hover interval tooltips, and renders `<ForecastDisclaimer />` automatically.
- `exportForecastReport.js` refuses export unless `forecast_status === "AVAILABLE"`.
