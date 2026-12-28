# Phase 7 — Implementation Gap Analysis & Roadmap

**Constraint Reminder:** Read-only planning artifact. Zero files were modified during Task 12.21.

---

## 1. Consolidated Gaps Across Incomplete Requirements

| Gap Area | Affected Requirements | What Is Missing & Why Incomplete | Likely Files to Modify Later |
| :--- | :--- | :--- | :--- |
| **G1. Historical Trend Interpretation Engine** | `REQ-01` (and trend explanation) | Backend computes scalars (`sma_20/50/200`, `ema_12/26/50`, `return_5d/20d`, `rsi_14`, `macd*`), but lacks any rule-based classifier producing `Upward trend` / `Downward trend` / `Mixed signals` plus descriptive historical evidence bullets & caveats. | `backend/ml/technical_agent/core.py`, `backend/app/schemas/technical.py`, `backend/app/services/technical_agent_service.py`, tests |
| **G2. Predefined Technical Conditions Rule Engine** | `REQ-08` | Zero backend evaluation of deterministic conditions (RSI Overbought/Oversold/Neutral, Price vs SMA20/50/200, Golden/Death Cross, MACD above/below Signal & Zero, Bollinger Band Upper/Lower breach, Volatility Regime). Frontend only has an untested inline RSI badge in `Markets.jsx`. | `backend/ml/technical_agent/core.py`, `backend/app/schemas/technical.py`, `backend/ml/technical_agent/tests/test_core.py`, `backend/tests/test_technical_api.py` |
| **G3. Historical Volatility Annualization & Visualization** | `REQ-06`, `REQ-07` | Backend `volatility_20` is unannualized daily std dev only (no annualized `sqrt(252)` value, no `volatility_60` baseline, no regime interpretation). Frontend has zero volatility calculation or chart panel. | `backend/ml/technical_agent/core.py`, `backend/app/schemas/technical.py`, `frontend/src/pages/Markets.jsx` (and/or dedicated Technical view), `Preferences.jsx` |
| **G4. Backend Chart Time Series & Frontend API Integration** | `REQ-01`–`REQ-08` (End-to-End) | `POST /api/technical/analyze` returns scalars only and is never called by `frontend/src/`. `Markets.jsx` runs client-side JS indicators on `GET /stocks/history` (`auto_adjust=False`). `Dashboard.jsx` marks Technical Agent `"READY"` with no route/page. | `backend/app/schemas/technical.py`, `backend/app/services/technical_agent_service.py`, `frontend/src/services/technicalService.js` (new), `frontend/src/pages/Markets.jsx` or `Technicals.jsx` (new), `Dashboard.jsx` |
| **G5. Frontend Formula & Period Alignment** | `REQ-02`, `REQ-03`, `REQ-04`, `REQ-05`, `REQ-07` | (1) `get_stock_history` uses `auto_adjust=False` vs backend `True`; (2) Frontend plots `SMA(20)` + `EMA(20)` only (missing `SMA(50)`, `SMA(200)`, `EMA(12/26/50)`); (3) Short-window clamping mutates `RSI(14)`->`RSI(11)` and `MACD(12,26,9)`->`(8,16,5)` on `1mo`; (4) `calculateRSI` returns `100` instead of `50` on flat data; (5) `calculateSMA([])` returns `[]` instead of `{ values: [], period: 0 }`; (6) `0` frontend unit/UI tests. | `backend/app/services/yahoo_finance.py` (optional parity/series endpoint), `frontend/src/pages/Markets.jsx`, `frontend/package.json` (if test runner added later) |

---

## 2. Dependencies

1. **Data Consistency Dependency (`G5` -> `G4`):** Frontend must either consume adjusted OHLCV + backend-computed series from `POST /api/technical/analyze` (or a sibling chart series field) or align `auto_adjust` & warm-up rules before claiming backend-to-frontend parity.
2. **Backend Schema Before UI (`G1`, `G2`, `G3`, `G4-BE` -> `G4-FE`):** Defining Pydantic fields (`trend_analysis`, `technical_conditions`, `annualized_volatility`, optional bounded `series`) cleanly in `schemas/technical.py` keeps the API self-contained without breaking existing Task 12.16 scalar fields (`indicators`, `indicator_availability`, `metadata`).
3. **Non-Predictive Guardrail:** Every trend and condition rule in `G1` and `G2` must explicitly remain descriptive (`Upward trend`, `Downward trend`, `Mixed signals`, historical conditions observed) with **zero** future price targets, probabilities, or buy/sell directives.

---

## 3. Recommended Implementation Order

1. **Step 1 — Backend Rule & Volatility Extensions (`G1` + `G2` + `G3`):**
   - Extend `backend/ml/technical_agent/core.py` (pure functions) to add:
     - `volatility_20_annualized` (`volatility_20 * sqrt(252)`), optional `volatility_60` / `volatility_60_annualized` (when `>= 61` bars).
     - Deterministic **Predefined Technical Conditions** evaluator (e.g., Price vs SMA20/50/200, Golden/Death Cross `SMA50` vs `SMA200`, RSI Overbought `>=70` / Oversold `<=30` / Neutral, MACD Signal/Zero cross, Bollinger Band position, Volatility regime) with explicit `triggered`, `status`, `evidence`, and `unavailable` warm-up states.
     - Deterministic **Historical Trend Analysis** synthesizer returning `trend_classification` (`"Upward trend"`, `"Downward trend"`, `"Mixed signals"`), supporting signals, conflicting signals, and plain-English historical explanation text without recommendations.
   - Update `schemas/technical.py` & `technical_agent_service.py` (preserving backward compatibility on all existing fields) and expand `test_core.py`, `test_technical_agent_service.py`, and `test_technical_api.py`.
2. **Step 2 — Backend Series Support / Adjustment Alignment (`G4-BE` + `G5-BE`):**
   - Expose historical indicator series in `POST /api/technical/analyze` (or via an opt-in request flag `include_series: bool = False` so default lightweight responses stay small) backed by `auto_adjust=True` warm-up data (`SMA20/50/200`, `EMA12/26/50`, `Bollinger`, `RSI14`, `MACD`, `Volatility20`).
3. **Step 3 — Frontend Service & UI Integration (`G4-FE` + `G5-FE`):**
   - Create `frontend/src/services/technicalService.js` calling `POST /api/technical/analyze`.
   - Fix local edge bugs in `Markets.jsx` (`calculateRSI` flat-series `50.0` check, `calculateSMA` empty-return shape, warm-up integrity warnings instead of silent parameter distortion) OR switch overlays/subpanels to render backend-authoritative `series`, add `SMA(50)`, `SMA(200)`, Bollinger Bands, and Volatility visualization.
   - Surface the Trend Classification (`Upward trend` / `Downward trend` / `Mixed signals`), Historical Explanation, and Predefined Technical Conditions cards cleanly in the UI (and wire `Dashboard.jsx` Technical Agent navigation consistently).

---

## 4. Acceptance Criteria (For Future Implementation Tasks)

- **AC-1 (Trend Analysis):** For synthetic uptrend, downtrend, and conflicting series, backend deterministically classifies `"Upward trend"`, `"Downward trend"`, or `"Mixed signals"` and explains why using non-predictive historical language; frontend displays it accurately.
- **AC-2 (Indicator Parity & Warm-up):** Backend and frontend display identical `SMA(20/50/200)`, `EMA(12/26/50)`, `RSI(14)` (including flat=`50.0` and `<15` bar unavailable handling), `MACD(12,26,9)`, and `Volatility(20)` values sourced from consistent corporate-action-adjusted closes (`auto_adjust=True`).
- **AC-3 (Volatility):** Both daily (`volatility_20`) and annualized (`volatility_20 * sqrt(252)`) historical volatility are computed on backend, visually charted or displayed on frontend, and covered by unit tests.
- **AC-4 (Predefined Conditions):** Every predefined technical condition reports name, exact rule threshold/state, observed inputs, warm-up availability, and renders cleanly to users with zero buy/sell or prediction fields.
- **AC-5 (Verification):** All existing 53 backend tests plus new trend/condition/volatility unit & API tests and frontend build/component verification pass 100%.
