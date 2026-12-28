# Task 12.27 — Security & Ownership Boundary Verification

## 1. Frontend Auth & Session Guard

1. **Unauthenticated Redirect:** `TechnicalAnalysis.jsx` reads `sessionStorage.getItem("access_token")` lazily during state initialization (`readStoredSession()`). When unauthenticated (`!session.authenticated`), `TechnicalAnalysis` renders `null` and redirects via `navigate("/login", { replace: true })`, never issuing API requests without a JWT token.
2. **JWT Propagation:** All API calls go through shared Axios instance `API` (`frontend/src/services/authService.js`), which attaches `Authorization: Bearer <token>` on every outbound request.
3. **`401 Unauthorized` Handling:** `extractApiError(err, onUnauthorized)` clears `access_token` and `user` from `sessionStorage` and redirects to `/login` when any endpoint returns HTTP `401`.
4. **`403 Forbidden` Handling:** Displays a non-leaking authorization error message cleanly in the alert banner.

---

## 2. Backend Ownership Trust Boundary Preserved

- The React frontend never uses client-supplied `user_id` to filter or authorize watchlist resources.
- Every `/api/watchlists/*` request relies strictly on FastAPI `get_current_user` JWT identity checks and backend ownership queries (`404` on foreign watchlist access, verified by `test_watchlists_api.py` and `test_watchlist_comparison_api.py`).

---

## 3. Data Privacy, Scope Isolation & Upstream Immutability

- **Excluded Files Untouched:** Verified via `git status --short`: `Markets.jsx`, `Fundamentals.jsx`, `Watchlist.jsx`, backend formulas, database schemas, and closed `TEST` datasets remain completely untouched.
- **No Raw Error Traces:** `extractApiError` strips Axios/browser raw stack traces cleanly.
- **27/27 Upstream SHA-256 Hashes Verified:** All 27 files in `task12_14_final_training/SHA256_manifest.csv` passed byte-for-byte SHA-256 verification (`0` mismatches).
