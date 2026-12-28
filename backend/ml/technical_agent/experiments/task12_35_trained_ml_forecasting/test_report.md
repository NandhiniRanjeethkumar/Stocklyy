# Task 12.35 — Verification & Regression Test Report

**Git Branch:** `Nandhini_R`  
**Selected Final Status:** `TASK 12.35 COMPLETED — NO VALIDATED ML CHAMPION; STATISTICAL FALLBACK RETAINED`

---

## 1. Automated Backend Suites (`unittest`)

1. **Technical Core Indicator Tests:**
   - Command: `cd backend && ./venv/bin/python -m unittest discover -s ml/technical_agent/tests -v`
   - Result: **Ran 11 tests in 0.064s — OK** (`0` failures, `0` skipped).
2. **Backend API & Service Suites (including new `test_model_transparency_reproducibility_and_causal_leakage_safety`):**
   - Command: `cd backend && ./venv/bin/python -m unittest discover -s tests -v`
   - Result: **Ran 79 tests in 2.195s — OK** (`0` failures, `0` skipped).
   - **Combined Backend Total:** **90 / 90 PASS**.
   - Verified zero future-data leakage (3.5x/10x perturbation on rows `> 260` leaves all `<= 260` features identical), deterministic forecast repeatability, Phase 8 metadata fields, Fundamental, Peer, Technical Insights, and Watchlist Comparison APIs intact.

---

## 2. Frontend Unit Tests, Lint, Production Build & Live API Check

1. **Frontend Unit Tests (`node --test`):**
   - `cd frontend && node --test src/utils/comparisonPeriod.test.js src/utils/technicalInsights.test.js` -> **8 / 8 PASS** (`85.23ms`).
2. **Lint & Build:**
   - Targeted `npx oxlint src/components/technical/TechnicalInsightsCards.jsx src/components/technical/MultiStockForecastComparisonChart.jsx`: **0 errors, 0 warnings** (`69ms`).
   - Full `npm run lint`: **0 errors, 12 pre-existing warnings** (`197ms`, exit `0`).
   - `npm run build`: **2170 modules transformed cleanly in `310ms`** (`dist/assets/index-B7ZowhiY.css` `113.86 kB`, `dist/assets/index-Df4JALSG.js` `531.77 kB`).
3. **Live Port `8000` `/api/technical/forecast` Check:**
   - `RELIANCE.NS`: `1w` (`5` steps, `1334.7891`, `-0.07%`) & `1m` (`21` steps, `1331.8787`, `-0.29%`).
   - `TCS.NS`: `1w` (`5` steps, `2497.7808`, `-0.09%`) & `1m` (`21` steps, `2490.6928`, `-0.37%`).
   - Both carry `model_version="m1-phase-e-v1.0"`, `model_kind="statistical_fallback"`, `training_data_cutoff="2022-06-24"`, `ml_gate_outcome="NO VALIDATED ML CHAMPION"`, and mandatory disclaimer.
   - *(Note: Interactive Chrome browser DOM verification was not run because host Chrome remote debugging `DevToolsActivePort` was unavailable.)*
