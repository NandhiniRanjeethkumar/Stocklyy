# Task 12.27 — Frontend API Integration Verification

## 1. Service Module (`frontend/src/services/technicalService.js`)

Reuses the shared Axios instance (`API`) exported by `frontend/src/services/authService.js` (`baseURL: "http://127.0.0.1:8000"`), which automatically injects `Authorization: Bearer ${sessionStorage.getItem("access_token")}` on every request.

| Function | Method & Endpoint | Request Payload / Params | Backend Phase |
| --- | --- | --- | --- |
| `analyzeStockTechnicals` | `POST /api/technical/analyze` | `{ symbol, market?, period: "1y"\|"2y"\|"5y", include_series: true, series_limit? }` | Phase A + B |
| `listWatchlists` | `GET /api/watchlists` | JWT required | Phase C |
| `createWatchlist` | `POST /api/watchlists` | `{ name }` | Phase C |
| `getWatchlistDetail` | `GET /api/watchlists/{watchlist_id}` | Path UUID | Phase C |
| `renameWatchlist` | `PATCH /api/watchlists/{watchlist_id}` | `{ name }` | Phase C |
| `deleteWatchlist` | `DELETE /api/watchlists/{watchlist_id}` | Path UUID | Phase C |
| `addWatchlistCompany` | `POST /api/watchlists/{watchlist_id}/items` | `{ ticker, market?, company_name }` | Phase C |
| `removeWatchlistCompany` | `DELETE /api/watchlists/{watchlist_id}/items/{item_id}` | Path UUIDs | Phase C |
| `compareWatchlist` | `GET /api/watchlists/{watchlist_id}/compare` | `?period=6mo\|1y\|2y\|5y&include_individual_series=true&series_limit?` | Phase C2 |

Additionally, company lookup in both `TechnicalAnalysis.jsx` and `WatchlistsSection.jsx` reuses `searchStocks(query)` (`GET /stocks/search?query=...`) from `authService.js`.

---

## 2. Period Contract Safety & Caching

- `POST /api/technical/analyze` validates `period` against `{"1y", "2y", "5y"}` (`ALLOWED_LOOKBACK_PERIODS` in `backend/app/schemas/technical.py`). `TechnicalAnalysis.jsx` restricts its global lookback toggle to `["1y", "2y", "5y"]`.
- `GET /api/watchlists/{id}/compare` supports `["6mo", "1y", "2y", "5y"]`. `WatchlistsSection.jsx` manages `period` locally (`useState("2y")`), preventing `"6mo"` from propagating to `/api/technical/analyze`.
- Both `TechnicalAnalysis.jsx` and `WatchlistsSection.jsx` pass `AbortController.signal` and track monotonic request sequence counters (`requestIdRef` / `compareReqIdRef`) so fast symbol or watchlist switches never overwrite fresh state with stale responses.
- `TechnicalAnalysis.jsx` caches responses in `cacheRef.current` keyed by `${symbol}::${market}::${period}`, bypassed explicitly when clicking `Refresh`.

---

## 3. Error & HTTP Status Handling (`extractApiError`)

- **Request canceled (`AbortController`)**: Silently ignored (`canceled: true`).
- **`401 Unauthorized`**: Invokes `onUnauthorized()`, clearing `access_token` and `user` from `sessionStorage` and redirecting to `/login`.
- **`403 Forbidden`**: Displays clean permission denial message.
- **`400` / `404` / `409` / `422` / `502` / `504`**: Extracts clean `data.error`, `data.detail` (string or Pydantic validation array), or `data.message` without leaking stack traces.
- **`ALL_COMPANIES_FAILED` during comparison**: `WatchlistsSection.jsx` catches structured non-200 JSON responses (`err.response.data.comparison_status`) so failed tickers and provider diagnostics still render cleanly with a `Retry Comparison` action.
