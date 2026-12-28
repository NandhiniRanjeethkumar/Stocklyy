# Enhanced Technical Analysis Agent — Phased Implementation Roadmap

**Sequencing Note:** Adapted carefully to verified codebase state (`POST /api/technical/analyze` exists with scalar indicators; `statsmodels` is not installed; Alembic is not initialized yet; `TEST` remains permanently closed). Each phase requires explicit approval before coding begins.

---

## Phase A — Complete Deterministic Technical Agent Engine
- **Objective:** Close backend gaps from Task 12.21 (`REQ-01` trend interpretation, `REQ-06` annualized volatility & regimes, `REQ-08` 8 predefined technical conditions, `include_series` pure helper) inside pure `core.py` & `technical_agent_service.py`.
- **Likely Files:** `backend/ml/technical_agent/core.py`, `backend/app/services/technical_agent_service.py`, `backend/ml/technical_agent/tests/test_core.py`, `backend/tests/test_technical_agent_service.py`.
- **Dependencies:** None (builds directly on Task 12.16).
- **Database Impact:** Zero.
- **API Impact:** Service dict enriched additively; existing router contract intact until Phase B exposes new Pydantic fields.
- **Frontend Impact:** Zero.
- **Tests:** Synthetic uptrend/downtrend/mixed unit tests, crossover/RSI/Bollinger/Volatility boundary tests (`flat=50.0`), annualization (`sqrt(252)`) assertions.
- **Acceptance Criteria:** `100%` pass on existing `53` tests + all new rule/trend/volatility unit tests; zero predictions or buy/sell language.
- **Risks:** Threshold sensitivity on `"Mixed signals"` tie-breaks — mitigate by documenting exact rules and testing edge boundaries.

---

## Phase B — Technical Analysis API Enhancements
- **Objective:** Expose additive fields (`trend_analysis`, `volatility_summary`, `technical_conditions`, optional `chart_series` when `include_series=True`) in `POST /api/technical/analyze`.
- **Likely Files:** `backend/app/schemas/technical.py`, `backend/app/routers/technical.py`, `backend/app/services/yahoo_finance.py` (`404` vs `502` crumb error hygiene), `backend/tests/test_technical_api.py`.
- **Dependencies:** Phase A completed & tested.
- **Database Impact:** Zero.
- **API Impact:** Backward-compatible additive response fields on `POST /api/technical/analyze`; default `include_series=False` preserves fast payload size for Task 12.16/12.17 callers.
- **Frontend Impact:** Zero yet (prepares API consumed in Phase D).
- **Tests:** ASGI FastAPI endpoint schema tests verifying `include_series=True/False`, strict JSON (`allow_nan=False`), conditions payload, and `401/400/404/502` mapping.
- **Acceptance Criteria:** All Task 12.17 API checks & expanded contract tests pass without breaking existing consumers.
- **Risks:** Large response size on `5y` series (~1,250 bars) — mitigate with `include_series` opt-in boolean + lightweight per-bar rounding (`4–6` decimals).

---

## Phase C — Multi-Watchlist Database & Backend APIs
- **Objective:** Implement private multi-watchlist PostgreSQL schema (`user_watchlists`, `watchlist_items`), legacy `watchlist` migration script, and `/api/watchlists/*` CRUD + `100`-rebased comparison API.
- **Likely Files:** `backend/alembic/` (or versioned SQL migrations), `backend/app/models/user_watchlist.py`, `backend/app/schemas/watchlist.py`, `backend/app/routers/watchlists.py`, `backend/app/services/watchlist_service.py`, `backend/app/main.py`, `backend/tests/test_watchlists_api.py`.
- **Dependencies:** PostgreSQL schema review; clean normalization reuse (`_build_yf_ticker`).
- **Database Impact:** Creates `user_watchlists` & `watchlist_items` with cascade deletes and unique constraints; legacy `watchlist` preserved & safely backfilled.
- **API Impact:** Adds `/api/watchlists/*` routes; zero breaking change to legacy `/watchlist/`.
- **Frontend Impact:** Zero yet.
- **Tests:** Cross-user IDOR isolation tests (`User B` receives `404` on `User A` watchlist/items), unique name conflicts (`409`), cascade deletion tests, `100`-base normalization & calendar-union alignment tests, partial Yahoo failure tolerance tests.
- **Acceptance Criteria:** Full CRUD + `/compare` tested with mocked multi-currency & holiday-mismatched OHLCV data.
- **Risks:** Concurrent Yahoo fetches during `/compare` hitting `429` rate limits — mitigate via `_TECH_OHLCV_CACHE` reuse & bounded `max_workers=4`.

---

## Phase D — Dedicated Technical Analysis & Watchlists Frontend
- **Objective:** Build `TechnicalAnalysis.jsx` (`/dashboard/technical`) integrating Tabs A (`Technical Overview`), B (`My Watchlists` + normalised comparison), and D (`Technical Conditions`), wired into `DashboardLayout.jsx` & `App.jsx`. Leave `Markets.jsx` & `Fundamentals.jsx` functionally intact (optionally patching the `calculateRSI` flat=100 bug cleanly if desired).
- **Likely Files:** `frontend/src/pages/TechnicalAnalysis.jsx`, `frontend/src/pages/TechnicalAnalysis.css`, `frontend/src/services/technicalService.js`, `frontend/src/services/watchlistService.js`, `frontend/src/components/DashboardLayout.jsx`, `frontend/src/App.jsx`, `frontend/src/pages/Dashboard.jsx`.
- **Dependencies:** Phases B and C completed.
- **Database & API Impact:** Consumes Phase B & C endpoints.
- **Frontend Impact:** Adds `/dashboard/technical` route, responsive chart panels (`Price + SMA20/50/200 + EMA12/26/50`, `RSI`, `MACD`, `Volatility`), multi-watchlist manager, `Index=100` comparison chart, and technical conditions cards.
- **Tests:** `oxlint`, `vite build`, and headless/browser verification (or Vitest unit tests for chart transformers & normalization helpers).
- **Acceptance Criteria:** Live verification confirming end-to-end rendering of `RELIANCE.NS`, `TCS.NS`, `INFY.NS` + multi-watchlist normalised curves from real API data.
- **Risks:** Dense multi-chart rendering latency on low-spec browsers — mitigate by slicing visible window (`1mo..5y`) cleanly in SVG.

---

## Phase E — Forecasting Empirical Research & Walk-Forward Validation
- **Objective:** Implement and run the read-only chronological walk-forward tournament (`<= 2022-06-24`, zero `TEST` access) comparing Naive Persistence (`B0`), Moving-Average Baseline (`B1`), Shrunk Log-Return Drift (`M1`), and Bounded Damped Holt ETS (`M2`) across `1w` (`5d`) and `1m` (`21d`) horizons.
- **Likely Files:** Research experiment folder under `backend/ml/technical_agent/experiments/task12_23_forecast_validation/` (scripts + evaluation CSVs + decision report).
- **Dependencies:** Task 12.8–12.13 approved development dataset (`<= 2022-06-24` only).
- **Database / API / Frontend Impact:** Zero production changes (offline research gate).
- **Tests:** Leakage assertion checks (`origin_date < target_date <= fold_end`), `TEST` blinding assertion, reproducibility hash verification.
- **Acceptance Criteria:** Complete `MAE`, `RMSE`, `MASE`, `PICP (80%/95%)`, interval width, and regime-stability metrics reported cleanly; user/reviewer formally approves qualifying method(s) before Phase F.
- **Risks:** No method significantly outperforms Naive in point `MAE` (`MASE ~ 1.0`) — mitigate by optimizing calibrated uncertainty fans (`PICP`) and transparently documenting honest baseline parity.

---

## Phase F — Approved Forecasting Engine & API Implementation
- **Objective:** Productionize the Phase-E-approved forecasting method(s), rolling-origin on-demand backtest metrics, and `MANDATORY_FORECAST_DISCLAIMER` inside `forecasting.py` + `POST /api/technical/forecast`.
- **Likely Files:** `backend/ml/technical_agent/forecasting.py`, `backend/app/services/forecast_service.py`, `backend/app/schemas/forecast.py`, `backend/app/routers/technical.py` (or `forecast.py`), `backend/models/forecast_snapshot.py` (if persistence enabled), unit & API tests.
- **Dependencies:** Phase E sign-off & Phase B service patterns.
- **Database Impact:** Optional `forecast_snapshots` table if snapshot audit/history selected.
- **API Impact:** Adds `POST /api/technical/forecast` & `GET /api/technical/forecast/evaluation`.
- **Frontend Impact:** Zero yet.
- **Tests:** Unit tests validating horizon session counts (`5`, `21`), strict `>= 126`/`252` bar enforcement, `UNAVAILABLE` on short/stale series, interval ordering (`lower_95 <= lower_80 <= point <= upper_80 <= upper_95`), and mandatory disclaimer presence on every payload.
- **Acceptance Criteria:** Deterministic/reproducible forecast output + zero fabricated evaluation metrics + `100%` backend test pass.
- **Risks:** Optimizer instability in damped ETS if edge cases arise — mitigate with bounded parameters + tested drift fallback / analytical exception logging.

---

## Phase G — Forecast Frontend & Mandatory Disclaimer Rollout
- **Objective:** Build Tab C (`Forecasting`) in `TechnicalAnalysis.jsx`, reusable `<ForecastDisclaimer />`, SVG historical + forecast fan chart (`80%`/`95%` intervals), horizon switcher, evaluation metrics panel, and disclaimer-enforced export (`Markdown` / Print-PDF / CSV).
- **Likely Files:** `frontend/src/components/ForecastChart.jsx`, `frontend/src/components/ForecastDisclaimer.jsx`, `frontend/src/pages/TechnicalAnalysis.jsx`, `frontend/src/utils/exportForecastReport.js`, `frontend/src/pages/History.jsx` (verify disclaimer rendering when future ResearchReports contain forecasts).
- **Dependencies:** Phase D + Phase F completed.
- **Database & API Impact:** Consumes `/api/technical/forecast`.
- **Frontend Impact:** Completes Tab C & Update 3 disclaimer visibility across chart, details, and exports.
- **Tests:** `oxlint`, `vite build`, component render checks confirming disclaimer text is visible without hover/tooltip interaction and embedded verbatim in exported files.
- **Acceptance Criteria:** Live verification across `1w` and `1m` horizons showing real actuals, intervals, evaluation metrics, and unavoidable disclaimers.
- **Risks:** Misinterpretation of point line by end users — mitigate via subdued visual emphasis on point line vs prominent `80%/95%` uncertainty cones and mandatory disclaimer styling.

---

## Phase H — End-to-End Integration, Security & Regression Verification
- **Objective:** Comprehensive local runtime verification (live Yahoo Finance calls, multi-watchlist ownership penetration tests, rate-limit checks, full regression suite, performance/latency audit, documentation freeze).
- **Likely Files:** Smoke verification scripts, updated test suites, final sign-off audit report (`task12_xx_verification`).
- **Dependencies:** Phases A–G completed.
- **Database / API / Frontend Impact:** Stabilization & hardening fixes only (zero breaking schema changes).
- **Tests:** Full backend `unittest` suite, DB migration rollback/forward check, multi-user JWT IDOR tests, browser UI E2E flow check across Tabs A–D, `secret_leak=False` verification.
- **Acceptance Criteria:** `100%` passing automated tests, verified live market & watchlist comparison flows, verified forecast disclaimer presence across all 4 required surfaces, and zero regressions on `Markets.jsx` or `Fundamentals.jsx`.
- **Risks:** Upstream Yahoo Finance intermittent `429` or TLS resets during bulk watchlist comparisons — verify graceful partial degradation & error messaging.
