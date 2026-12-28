# Task 12.33 — Root Cause Analysis: Watchlist Comparison Invalid Period (`6mo`)

**Observed Error:** `Invalid period '6mo'. Choose from: 1y, 2y, 5y.`  
**Git Branch:** `Nandhini_R`  
**Selected Final Status:** `TASK 12.33 COMPLETED — PERIOD HANDLING VERIFIED`

---

## 1. Exact Request Origin Traced Across Frontend & Backend

1. **Frontend Source of `period=6mo`:**
   - In [Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx), line 25 declared `const COMPARE_PERIODS = ["6mo", "1y", "2y", "5y"];` and rendered `6MO | 1Y | 2Y | 5Y` buttons inside the `"MULTI-COMPANY COMPARISON · BASE 100"` card header.
   - Clicking `6MO` executed `runComparison(selectedWatchlist, "6mo", ...)` -> `compareWatchlist(wlObj.watchlist_id, { period: "6mo" })` in [technicalService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/technicalService.js), issuing `GET /api/watchlists/{watchlist_id}/compare?period=6mo`.
   - Secondary legacy component [WatchlistsSection.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/WatchlistsSection.jsx) (line 33, currently unmounted by `/dashboard/watchlist`) also carried the identical `COMPARE_PERIODS = ["6mo", "1y", "2y", "5y"]` list.
   - Simultaneously, [MultiStockForecastComparisonChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MultiStockForecastComparisonChart.jsx) rendered its own separate `RANGE_OPTIONS` (`3M`, `6M`, `1Y`, `All`) that sliced `aligned_timeline` locally, creating duplicate and conflicting range selectors.

2. **Backend Validation Behavior (Preserved Intact):**
   - In [watchlist_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/watchlist_service.py), `ALLOWED_COMPARE_PERIODS = {"1y", "2y", "5y"}` enforces sufficient lookback history for 200-bar Technical Agent indicator warm-up when `compare_watchlist_companies` invokes `analyze_stock_technicals(..., period=clean_period)`.
   - Sending `period=6mo` triggered HTTP `422`: `"Invalid period '6mo'. Choose from: 1y, 2y, 5y."` as designed.

---

## 2. Root Cause Summary

The UI treated **display window selection** (`6M`) as an **API fetch period parameter** (`period=6mo`) instead of separating the two concepts: fetching a supported backend comparison period (`1y` or `5y`) and filtering the displayed `aligned_timeline` rows to the latest requested calendar window (`3M`, `6M`, `1Y`, `All`).
