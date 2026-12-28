# Task 12.33 — Historical Display Range & Backend Period Mapping Report

**Canonical Mapping Module:** [comparisonPeriod.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/utils/comparisonPeriod.js)  
**Service Guard:** `compareWatchlist()` in [technicalService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/technicalService.js)

---

## 1. Separated UI Range vs. Backend Fetch Period Mapping

`HISTORICAL_RANGE_OPTIONS` in [comparisonPeriod.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/utils/comparisonPeriod.js) defines the exact canonical separation used by both [Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx) and [WatchlistsSection.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/WatchlistsSection.jsx) (with zero remaining `COMPARE_PERIODS` occurrences in `frontend/src`):

| UI Selection (`id` / `label`) | Backend Fetch Period (`mapUiRangeToBackendPeriod`) | Frontend Display Filter (`filterAlignedTimelineByRange`) |
| --- | --- | --- |
| `3m` / `3M` | `"1y"` | `date >= subtractMonthsIso(latestDate, 3)` |
| `6m` / `6M` | `"1y"` | `date >= subtractMonthsIso(latestDate, 6)` |
| `1y` / `1Y` | `"1y"` | `date >= subtractMonthsIso(latestDate, 12)` |
| `all` / `All` | `"5y"` | Full aligned timeline (`months: null`) |

---

## 2. Strict Error Handling & Request Guardrails

1. **Frontend Guardrail (`assertValidCompareBackendPeriod`):**
   - `compareWatchlist()` validates `period` against `ALLOWED_COMPARE_BACKEND_PERIODS = ["1y", "2y", "5y"]` and throws `RangeError("Invalid comparison period '...'. Choose from: 1y, 2y, 5y.")` before any HTTP request is issued if an unsupported period such as `"6mo"` or `"3mo"` is passed internally.
2. **Backend Validation Unchanged (`ALLOWED_COMPARE_PERIODS = {"1y", "2y", "5y"}`):**
   - Direct calls to `GET /api/watchlists/{watchlist_id}/compare?period=6mo` or `?period=3mo` continue returning HTTP `422 Unprocessable Entity` with `"Invalid period '<p>'. Choose from: 1y, 2y, 5y."` without fabricating prices or swallowing validation errors.
3. **Efficient Re-use Across `3M` / `6M` / `1Y` (`needsComparisonBackendFetch`):**
   - Because `3M`, `6M`, and `1Y` share backend period `"1y"`, switching among those three ranges once `1y` comparison data is loaded filters the existing `aligned_timeline` locally in memory (`subtractMonthsIso`) without issuing redundant API calls; switching between `{3M, 6M, 1Y}` (`1y`) and `All` (`5y`) cleanly fetches the corresponding supported backend period.
