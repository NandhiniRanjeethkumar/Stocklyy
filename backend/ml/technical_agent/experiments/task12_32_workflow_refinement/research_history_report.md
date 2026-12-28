# Task 12.32 — Research History Integration Verification

**Backend Files:** `backend/app/routers/research.py`, `backend/app/schemas/research.py`, `backend/app/models/user_activity.py`  
**Frontend Files:** `frontend/src/pages/History.jsx`, `frontend/src/pages/Watchlist.jsx`, `frontend/src/pages/TechnicalAnalysis.jsx`

---

## 1. Activity Types Recorded & Separated from Research Reports

| Backend `activity_type` | `History.jsx` Label | Trigger Location | Stored Fields |
| --- | --- | --- | --- |
| `COMPANY_SEARCHED` | `Company Searched` | Search result selection in `Watchlist.jsx` / `TechnicalAnalysis.jsx` | `company_name`, `ticker`, `market`, `user_id`, `created_at` |
| `ADDED_TO_WATCHLIST` | `Added to Watchlist` | `Add to Watchlist` action in `Watchlist.jsx` | Same + `watchlist_id`, `watchlist_name` |
| `TECHNICAL_ANALYSIS_VIEWED` | `Technical Analysis Viewed` | Valid analysis load in `TechnicalAnalysis.jsx` (deduped via `loggedViewKeyRef`) | `company_name`, `ticker`, `market`, `user_id`, `created_at` |
| `WATCHLIST_COMPARISON_VIEWED` | `Watchlist Comparison Viewed` | `Compare` execution in `Watchlist.jsx` | Watchlist summary + selected tickers + `watchlist_id` + `watchlist_name` |

---

## 2. Safeguards Implemented

- Existing `My Research Activities` (`GET /research/history`) and `ResearchReport` modal (`GET /research/{task_id}/report`, including conditional `<ForecastDisclaimer />`) remain 100% intact.
- Searching or watchlisting a stock **never** creates fake rows inside `research_tasks` or `research_reports`.
- Server-side 15-second deduplication (`ACTIVITY_DEDUP_WINDOW_SECONDS = 15`) prevents duplicate database rows from React StrictMode double-effects or API retries.
- Verified live on port `8000` (`2026-12-03`): all 4 activity types persisted cleanly, duplicate calls collapsed to the existing `activity_id`, and `GET /research/history` count remained unchanged (`0` polluted tasks).
