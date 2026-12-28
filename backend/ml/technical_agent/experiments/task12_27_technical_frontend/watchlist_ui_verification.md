# Task 12.27 — Watchlist UI & Multi-Company Comparison Verification

**Component:** `frontend/src/components/technical/WatchlistsSection.jsx`  
**Backend Contracts Consumed:** Task 12.25 (`/api/watchlists/*`) and Task 12.26 (`/api/watchlists/{watchlist_id}/compare`)

---

## 1. Multi-Watchlist CRUD Flows Implemented

1. **List & Empty State:** Calls `GET /api/watchlists` on mount using safe async cleanup (`active` flag). Displays user-owned watchlists with stock counts and `Comparison Ready` / `Add 2+ companies to compare` status tags, or a guided empty state when `watchlists.length === 0`.
2. **Create Watchlist:** Submits `POST /api/watchlists` with inline client empty validation and backend `409`/validation error display. Automatically selects the newly created watchlist.
3. **Rename Watchlist:** Inline rename form (`PATCH /api/watchlists/{watchlist_id}`) with `Save` / `Cancel` controls and error feedback.
4. **Delete Watchlist Confirmation:** Inline two-step confirmation (`Delete` -> `Confirm delete? Yes, Delete / Cancel`) calling `DELETE /api/watchlists/{watchlist_id}` without browser blocking dialogs (`window.confirm`).
5. **Add / Remove Companies:**
   - Debounced company search powered by `searchStocks(query)` (`authService.js`), displaying symbol, company name, and exchange/market tag.
   - Optional `+ Enter ticker directly` manual entry row supporting `NSE`, `BSE`, `NASDAQ`, `NYSE` for tickers not indexed in static search.
   - Chip removal buttons (`×`) calling `DELETE /api/watchlists/{watchlist_id}/items/{item_id}`.

---

## 2. Multi-Company Comparison States Covered

| Backend `comparison_status` / UI Condition | UI Behavior Implemented |
| --- | --- |
| `EMPTY_WATCHLIST` (`total_items === 0`) | Guided empty prompt to add at least two companies; comparison chart hidden. |
| `INSUFFICIENT_COMPANIES` (`succeeded_count < 2`) | Non-blocking warning banner; renders succeeded single-company summary & drilldown while keeping Base-100 chart hidden. |
| `READY` (`succeeded_count >= 2`, `failed_count === 0`) | Full Base-100 `ComparisonChartSVG`, hover date bar, company visibility toggles, summary table, and per-company raw `<TechnicalChartsStack />` drilldown. |
| `PARTIAL_SUCCESS` (`succeeded_count >= 2`, `failed_count > 0`) | Warning banner + dedicated `Provider / Data Failures` card detailing failed ticker/market/error code while plotting all succeeded companies on the Base-100 chart. |
| `ALL_COMPANIES_FAILED` (HTTP `400`/`404`/`502` or JSON status) | Extracts structured response payload, renders error alert + `Provider / Data Failures` diagnostics + `Retry Comparison` button. |
| Network / Unexpected API failure | Renders error banner with `Retry Comparison`; `401` redirects to `/login`. |

---

## 3. Drilldown & Cross-Tab Navigation

- Clicking `View Charts` in the `Watchlist Performance & Drilldown` table loads `<TechnicalChartsStack />` below the comparison card using `company.technical_analysis` returned inside `GET /api/watchlists/{id}/compare` (no redundant extra `/analyze` call required).
- Clicking `Open in Overview ↗` transfers the selected company (`symbol`, `market`, `company_name`) into `TechnicalAnalysis.jsx` and switches to the `Technical Overview` tab.
