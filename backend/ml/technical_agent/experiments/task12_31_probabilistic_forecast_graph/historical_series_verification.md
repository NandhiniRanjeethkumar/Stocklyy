# Task 12.31 — Historical Series & Continuity Verification

1. **Chronological Ordering & Validated Closes:**
   - All historical adjusted closing prices originate from `POST /api/technical/analyze` (`validate_and_prepare_ohlcv()`), cleaned via Task 12.28 (`clean_yahoo_ohlcv_dataframe`).
2. **No Fabrication Across Gaps:**
   - `MainStockForecastChart.jsx` maps historical coordinates through `buildPolylineSegments(histCoords)`. Missing or `null` sessions split SVG `<polyline>` runs rather than interpolating or dropping to zero, and subtle area fill appears only under contiguous runs.
3. **Horizon Switching Stability:**
   - `TechnicalAnalysis.jsx` stores historical `analysis` state independently from `forecast` state (`fetchAnalysis` vs `fetchForecast`). Switching between `1 Week (5d)` and `1 Month (21d)` leaves the rendered historical curve unchanged while updating only the right-side forecast horizon.
   - Live HTTP check confirmed `f1w["historical_actuals"] == f1m["historical_actuals"]` across `RELIANCE.NS`, `TCS.NS`, and `INFY.NS`.
4. **Range Selectors:**
   - `3M` (63 bars), `6M` (126 bars), `1Y` (252 bars), and `All` filter visible trailing sessions cleanly while maintaining continuous X-axis dates up to the vertical boundary and across the forecast dates.
