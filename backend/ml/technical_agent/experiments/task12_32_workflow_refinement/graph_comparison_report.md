# Task 12.32 — Multi-Company Graph Comparison Verification

**Components:** `MainStockForecastChart.jsx` (Phase 1 clean divider), `MultiStockForecastComparisonChart.jsx` (Phase 2 Base-100 multi-forecast chart), `normaliseForecastToBase100()` in `technicalService.js`

---

## 1. Phase 1 Heading Removal

- Removed `"Historical"` / `"Forecast"` `<text>` SVG labels and redundant chart card eyebrow heading from `MainStockForecastChart.jsx`.
- Preserved vertical dashed divider line at `cutoffX`, solid light-blue historical curve + gradient fill, dashed purple forecast line, translucent purple 80% interval, translucent teal 95% interval, hover tooltips, legend, and `<ForecastDisclaimer />`.

---

## 2. Phase 2 Common Base-100 Normalisation Parity

For each selected company `ns` returned by `GET /api/watchlists/{id}/compare`:
- Historical normalised series: `normalised_value = (P_t / starting_adjusted_close) * 100.0`.
- Forecast trajectory & uncertainty bounds (`point_estimate`, `lower_80`, `upper_80`, `lower_95`, `upper_95`) transformed via `normaliseForecastToBase100()` using the exact same divisor (`100.0 / ns.starting_adjusted_close`).
- Verified live on port `8000` (`2026-12-03`):
  - `RELIANCE.NS` (`start=1311.97`): `last_norm=101.81` -> `1w` end `101.74` / `1m` end `101.52`
  - `TCS.NS` (`start=3986.08`): `last_norm=62.72` -> `1w` end `62.66` / `1m` end `62.48`
  - Boundary continuity error `< 0.05` points; raw currency prices never mixed onto one axis.

---

## 3. Partial Failures, Horizons & Gap Handling

- `Promise.allSettled` calls `/api/technical/forecast` independently per selected ticker: failed or short-history (`< 126`/`252` bars) tickers keep rendering their historical Base-100 line while surfacing `"Forecast unavailable (<reason>)"` banners.
- Switching `1 Week (5d)` <-> `1 Month (21d)` calls `fetchSelectedForecasts()` cleanly without re-fetching or altering `comparison` historical series.
- Missing historical dates (`null` in `aligned_timeline`) split `<polyline>` segments via `buildPolylineSegments()` cleanly.
