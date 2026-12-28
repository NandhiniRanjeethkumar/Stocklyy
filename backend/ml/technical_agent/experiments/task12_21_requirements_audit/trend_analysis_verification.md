# Phase 3 — Historical Trend Analysis & Explanation Audit

**Audit Question:** Does the system actually interpret historical price and indicator information, and can it explain whether selected indicators show an **Upward trend**, **Downward trend**, or **Mixed signals** without making predictions or buy/sell recommendations?

---

## 1. Summary Verdict

| Layer | Status | Findings |
| :--- | :--- | :--- |
| **Backend (`core.py` & `technical_agent_service.py`)** | **PARTIALLY COMPLETED** (Calculations only; **NOT IMPLEMENTED** for interpretation) | Computes numeric returns (`daily_return`, `return_5d`, `return_20d`) and moving average levels (`sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50`), **but contains zero trend classification or textual explanation logic**. |
| **Frontend (`Markets.jsx`, `Research.jsx`, `Dashboard.jsx`)** | **PARTIALLY COMPLETED** (UI labels & % change only; **NOT IMPLEMENTED** for interpretation) | Shows daily price delta (`▲ +` / `▼ `) and `Period Net Return %`, plus static labels (`"Price Trend"`, `"SMA, EMA, RSI, MACD signals & trend detection"`). Contains **zero** logic distinguishing upward trend, downward trend, or mixed signals. |
| **End-to-End** | **NOT IMPLEMENTED** | Neither backend nor frontend explains historical trend direction or indicator agreement/conflict. |

---

## 2. Inspection of Existing Logic vs Real Trend Interpretation

### What Actually Exists Today
1. **Numeric Returns Only (`backend/ml/technical_agent/core.py:408-415, 475-477`):**
   - `compute_trailing_return(c, 1)` -> `daily_return`
   - `compute_trailing_return(c, 5)` -> `return_5d`
   - `compute_trailing_return(c, 20)` -> `return_20d`
   - These are raw decimal numbers (e.g., `0.175294`) without interpretation, moving-average alignment analysis, or regime text.
2. **Non-ML Disclaimer (`backend/app/services/technical_agent_service.py:50-53`):**
   - Explicitly states: *"Descriptive historical indicator measurements only (non-ML). This endpoint does not predict future stock prices or provide buy/sell investment advice."*
   - Wait — while non-predictive framing is properly enforced, **descriptive trend interpretation itself was omitted** in Task 12.16 (unlike Task 12.15's proposed `trend_assessment` and `conflicting_evidence`, which were deferred).
3. **Frontend Visual Direction Only (`Markets.jsx:239-257, 398, 409-412, 905-912`):**
   - Uses text label `"{period.toUpperCase()} Price Trend"` (`Markets.jsx:398`) purely as a chart header.
   - Colors chart gradient/line green or red strictly from **1-day change** (`dailyStats.isUp = latest - prev >= 0`, `Markets.jsx:245`) — meaning a stock down `-30%` over the year still colors its main chart green if the very last trading day ticked up `+0.1%`.
   - Footer shows `Period Net Return` (`periodDiff.pct`, `Markets.jsx:905-912`).
4. **Placeholder Copy in `Dashboard.jsx:37-40, 473-487`:**
   - Displays `Technical Agent`: `"SMA, EMA, RSI, MACD signals & trend detection"` with status `"READY"`, even though no Technical Agent page, trend detection service, or API integration exists from the Dashboard.

### What Is Missing for Requirement 1 + Trend Explanation
- **Zero checks comparing Close vs moving averages** (e.g., `Close > SMA(20) > SMA(50) > SMA(200)` vs `Close < SMA(20) < SMA(50) < SMA(200)` vs crossing/diverging states).
- **Zero classification into `Upward trend`, `Downward trend`, or `Mixed signals`.**
- **Zero structured historical explanation** showing *why* indicators align or conflict (e.g., price above rising SMA-50 and positive MACD histogram while RSI is neutral or SMA-200 trails) framed descriptively without predictive guarantees or trade advice.
