# Task 12.32 — Watchlist Search & Add Workflow Verification

**Page:** [Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx)

---

## 1. Streamlined Watchlist Flow

1. **`Start Research` Removed:** Removed `Start Research` buttons and `createResearchTask` calls completely from Watchlist rows.
2. **Search -> Select -> Target Watchlist -> `Add to Watchlist`:**
   - Debounced company discovery searches via `searchStocks(query)`.
   - Clicking a search result selects `{ company_name, ticker, market }`, records `COMPANY_SEARCHED`, and opens the selection confirmation bar with a watchlist `<select>` dropdown (`watchlists`) and **`Add to Watchlist`** button (plus `+ Create Watchlist` inline above and `+ Enter ticker directly` manual fallback).
   - Duplicate entries in the chosen watchlist are blocked client-side (clear warning banner) and backend-enforced (`409 Conflict` unique constraint).
   - Successful addition persists via `POST /api/watchlists/{watchlist_id}/items`, records `ADDED_TO_WATCHLIST`, refreshes watchlist state immediately, and enables comparison & `Technical Analysis` per row.
3. **Preserved Watchlist CRUD & Navigation:**
   - Named watchlist create (`POST /api/watchlists`), rename (`PATCH /api/watchlists/{id}`), confirmed delete (`DELETE /api/watchlists/{id}`), item remove (`DELETE /api/watchlists/{id}/items/{item_id}`), comparison checkboxes/chips (`selectedCompareTickers`, duplicate-free), and per-row **`Technical Analysis`** buttons all work smoothly.
