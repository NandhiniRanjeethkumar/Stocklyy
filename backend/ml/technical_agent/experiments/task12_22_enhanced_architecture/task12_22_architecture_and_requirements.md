# Task 12.22 — Enhanced Technical Analysis Agent Architecture & Implementation Plan

> [!IMPORTANT]
> **Status:** `TASK 12.22 COMPLETED — ENHANCED ARCHITECTURE READY`
> **Strict Rule Compliance:** **PLANNING ONLY.** Zero application source files, frontend code, database schemas, migrations, or package dependencies were modified; zero models were trained or downloaded; **zero rows from the closed `TEST` dataset (`2022-07-04`..`2023-12-29`) were accessed**; zero fabricated performance metrics or unverified forecast accuracy claims are stated.

---

## 1. Executive Architectural Overview

This specification defines the complete target architecture for transforming the existing scalar indicator API into a full-featured **Technical Analysis Workspace** integrated inside the Stockly React & FastAPI platform. It resolves every Task 12.21 gap while incorporating three major new capabilities under strict scientific and regulatory guardrails:

1. **Deterministic Historical Technical Analysis (Original `REQ-01`..`REQ-08` + Explanations):**
   - Strictly **descriptive and non-ML** (`analysis_mode: "deterministic_measurement_non_ml"` / `"deterministic_technical_analysis_non_ml"`).
   - Computes and charts `SMA(20/50/200)`, `EMA(12/26/50)`, Wilder `RSI(14)`, `MACD(12,26,9)`, daily + annualized Historical Volatility (`Vol_20D`, `Vol_60D`), `ATR(14)`, and `Bollinger(20, 2)`.
   - Synthesizes transparent rule-based **Predefined Technical Conditions (`8` rules)** and **Historical Trend Classification (`Upward trend` | `Downward trend` | `Mixed signals`)** without making price predictions or buy/sell recommendations.
2. **Update 1 — Multiple User-Created Watchlists & Multi-Company Comparison:**
   - Upgrades the existing flat single-list `watchlist` table into user-owned named watchlists (`user_watchlists` + `watchlist_items`) with full CRUD (`>= 2` companies per watchlist supported for comparison).
   - Preserves backward compatibility for legacy `GET /watchlist/` callers ([Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx) & [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx)) while delivering a rich comparison engine using **`Normalised Value = (Current Price / Starting Price) × 100`** alongside single-stock raw price & technical indicator drilldown.
3. **Update 2 — Future Stock-Price Forecasting (Strict Empirical Separation):**
   - Explicitly separated from deterministic historical analysis (`analysis_mode: "statistical_forecasting_experimental"` / horizon-scoped module).
   - Covers `1 week` (`5` trading sessions) and `1 month` (`21` trading sessions) initial horizons.
   - **Empirical Gate (Phase E):** Because prior ML classification experiments (Task 12.14) failed merit gates (`NO USEFUL ML CHAMPION`), no model is assumed superior a priori. Phase E conducts purged chronological walk-forward testing (`<= 2022-06-24`, zero `TEST` access) comparing **Naive Persistence**, **Log-Return Drift + Volatility Fan**, **Damped Holt Exponential Smoothing (`ETS`)**, and optional ARIMA/regularized baselines on `MAE`, `RMSE`, `MASE`, and `80%/95%` interval coverage before Phase F locks a production forecaster.
4. **Update 3 — Mandatory Forecast Disclaimer:**
   - A reusable non-dismissible `<ForecastDisclaimer />` component and backend `mandatory_disclaimer` string enforced across the forecast chart, forecast details card, exported files, and any `ResearchReport` embedding forecast output.

---

## 2. Verified Current Baseline vs Codebase Contradictions

Direct inspection of `backend/` and `frontend/` on `2026-12-02` verified the following actual state:

| Area | Verified Existing Functionality | Contradictions / Actual State vs Task Assumptions |
| :--- | :--- | :--- |
| **Technical Agent Backend** | [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py), [technical_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/technical_agent_service.py), [technical.py router](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py) (`POST /api/technical/analyze`, JWT protected, `53/53` mocked tests pass, live NSE verified in Task 12.17). | Returns **scalar latest values only**; zero time-series arrays for charts, zero `Upward/Downward/Mixed` trend explanation, zero backend predefined technical conditions, zero annualized volatility. |
| **Frontend Technical UI & Navigation** | [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) computes `SMA(20)`, `EMA(20)`, `RSI(14)`, `MACD(12,26,9)` in client-side JS on `GET /stocks/history` (`auto_adjust=False`). Sidebar in [DashboardLayout.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/DashboardLayout.jsx#L5-L12) has `Overview`, `Watchlist`, `Markets`, `Research`, `Fundamentals`, `History`. | Frontend **never calls** `POST /api/technical/analyze`. Proposed `"News & Sentiment"` and `"AI Research / Orchestrator"` routes in Prompt §3 do **not** exist yet (`NOT IMPLEMENTED`); [Dashboard.jsx:30-54](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Dashboard.jsx#L30-L54) inaccurately displays `"READY"` on unlinked agent cards. |
| **Database & Watchlists** | PostgreSQL via SQLAlchemy ([database.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/core/database.py)); `watchlist` table ([watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/watchlist.py)) supports 1 flat list per user via `/watchlist/`. | No Alembic or `Base.metadata.create_all` exists in `backend/app/`; `models/saved_stock.py` is an empty 0-byte file. New multi-watchlist tables must coexist safely with `/watchlist/` during transition. |
| **Reports & Exports** | `ResearchTask` / `ResearchReport` tables persist Markdown/text summaries ([History.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/History.jsx)); `Research.jsx` only has `"Download CSV"` for raw OHLCV. | No automated forecast-to-report export generator exists yet; Phase F/G/H must explicitly build disclaimer-preserving Markdown/CSV/print-PDF export hooks. |
| **Statistical Packages** | `backend/requirements.txt` includes `numpy==2.5.4`, `pandas==3.1.1` (`scipy==1.18.1` in venv). | `statsmodels` is **not installed**. Pure NumPy/SciPy statistical forecasters (`Drift`, `Damped Holt ETS`, conformal/parametric intervals) avoid unvetted runtime dependencies unless Phase E specifically justifies adding one. |

---

## 3. Target System Architecture

```
+---------------------------------------------------------------------------------------------+
| React Frontend (DashboardLayout + #080E1C/#111D30 Navy & #C6F36B Lime Theme)                |
|  Existing (Unchanged): Markets.jsx | Fundamentals.jsx | Research.jsx | Watchlist.jsx        |
|  New Page (/dashboard/technical): TechnicalAnalysis.jsx                                      |
|   [Tab A: Technical Overview]  [Tab B: My Watchlists]  [Tab C: Forecasting]  [Tab D: Rules] |
|   (Uses technicalService.js -> POST /api/technical/* & /api/watchlists/*; ForecastDisclaimer)|
+--------------------------------------+--------------------------------------+---------------+
                                       | HTTPS / Bearer JWT
                                       v
+---------------------------------------------------------------------------------------------+
| FastAPI Backend (backend/app/)                                                               |
|  Existing Routes (Additive Compat): POST /api/technical/analyze | /watchlist/* (legacy)      |
|  New Routes:                                                                                 |
|   - POST /api/technical/analyze (+ optional include_series, trend, conditions, vol_annual)   |
|   - /api/watchlists/* (Multi-watchlist CRUD, member add/remove, normalised compare)          |
|   - POST /api/technical/forecast & GET /api/technical/forecast/methodology (Phase E/F)       |
+---------------------+-----------------------------------+-----------------------------------+
                      |                                   |
                      v                                   v
+-------------------------------------------+   +---------------------------------------------+
| Pure Analytical & Forecast Engines        |   | PostgreSQL Database                         |
|  - ml/technical_agent/core.py             |   |  Existing: users, watchlist,                |
|    (SMA, EMA, RSI, MACD, BB, ATR, Vol,    |   |            research_tasks, research_reports |
|     Trend Classifier, 8 Conditions)       |   |  Proposed New:                              |
|  - ml/technical_agent/forecasting.py      |   |   - user_watchlists                         |
|    (Validated Phase E Method + Intervals  |   |   - watchlist_items                         |
|     + Mandatory Disclaimer Metadata)      |   |   - forecast_snapshots (optional provenance)|
+---------------------+---------------------+   +---------------------------------------------+
                      |
                      v
+---------------------------------------------------------------------------------------------+
| Yahoo Finance Service (services/yahoo_finance.py)                                           |
|  - auto_adjust=True, bounded retry, 300s TTL thread-safe OHLCV cache                        |
|  - Stale-weekday & exchange calendar checks (NSE/BSE/NASDAQ/NYSE), explicit 404/502 states  |
+---------------------------------------------------------------------------------------------+
```

---

## 4. Complete Deliverable Index (`task12_22_enhanced_architecture/`)

1. [original_requirements_completion_matrix.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/original_requirements_completion_matrix.csv) — Verified baseline status (`REQ-01`..`REQ-08`) and target resolution phase.
2. [technical_analysis_api_enhancements.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/technical_analysis_api_enhancements.md) — Complete specification for `REQ-01` trend rules, `REQ-02`..`06` parity & volatility annualization, `REQ-07` `include_series` chart data, and `REQ-08` predefined technical conditions.
3. [watchlist_architecture.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/watchlist_architecture.md) — Multi-watchlist functional flows, `100`-rebased comparison math, sparse calendar handling, and indicator separation.
4. [forecasting_method_comparison.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/forecasting_method_comparison.md) — Horizon definitions & rigorous comparison of Naive, Drift, Damped Holt ETS, ARIMA, and ML methods.
5. [forecast_validation_protocol.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/forecast_validation_protocol.md) — Chronological walk-forward design (`<= 2022-06-24`, zero `TEST` access), metrics, and qualification gates.
6. [forecast_api_contract.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/forecast_api_contract.md) — Forecast API endpoints, schemas, evaluation provenance, and Update 3 mandatory disclaimer contract.
7. [frontend_page_architecture.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/frontend_page_architecture.md) — `TechnicalAnalysis.jsx`, navigation integration, reusable component tree, charts, and disclaimer enforcement.
8. [database_design_proposal.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/database_design_proposal.md) — Minimal PostgreSQL schema extensions, constraints, cascade behavior, and legacy `watchlist` compatibility.
9. [security_and_reliability_plan.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/security_and_reliability_plan.md) — JWT ownership isolation, input checks, cache isolation, provider outage transparency, and non-fabrication controls.
10. [implementation_roadmap.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/implementation_roadmap.md) — Sequential 8-phase execution plan (`Phase A`–`Phase H`) with acceptance criteria & risks.
11. [integrity_check.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/integrity_check.csv) — Read-only verification & upstream immutability audit log.

`TASK 12.22 COMPLETED — ENHANCED ARCHITECTURE READY`
