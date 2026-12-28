# Task 12.7.3 — Final Dataset Specification Approval Readiness Audit

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Document Type:** Approval Readiness Audit & Final Engineering Resolutions  
**Target File Path:** `backend/ml/technical_agent/experiments/task12_7_multistock_research/task12_7_3_approval_readiness_audit.md`  
**Status:** Audit Complete — Specification Finalized

---

## 1. Executive Summary

This audit evaluates the final operational readiness of the **Multi-Stock Dataset Specification** developed across Tasks 12.7.1 and 12.7.2. Rather than broadening the research scope, this document resolves six specific technical, mathematical, and procedural contradictions identified in the proposed specification:

1. **Cohort Selection Reconciliation:** Reconciles the selection methodology (2013 ADTV Top 50 + January 1, 2014 NIFTY 50 membership) with the provisional status of the 10 proposed equities, establishing a deterministic verification protocol for data acquisition.
2. **Mathematical Formalization of 5-Session Purging:** Formulates exact trading-session index intervals to eliminate forward-looking label leakage between chronological partitions and walk-forward expanding folds.
3. **Consistent Corporate Action OHLC Basis:** Eliminates cross-session indicator distortions (particularly in ATR and multi-day spreads) by defining mathematically sound proportional split-adjustment for Open, High, Low, and Close.
4. **Resolution of the Volume Distortion Flaw:** Replaces naive volume scaling with a cumulative split-factor adjustment, preventing the 20-day synthetic volume surge artifact caused by rolling averages across corporate action boundaries.
5. **Macro Missing Data Reconcilement:** Resolves the contradiction between prior-value macro imputation and the zero-gap quality gate by defining bounded single-day imputation with an explicit status flag.
6. **Decision & Readiness Verdict:** Concludes with an explicit decision table and a formal recommendation on whether the specification is **READY FOR USER APPROVAL**.

> [!IMPORTANT]
> **Strict Non-Execution Safeguards:** No market data was downloaded, no models were trained, no experiments were executed, no production application code was altered, and no Git commits or pushes were made.

---

## 2. Issue 1 — Cohort Consistency & Verification Protocol

### 2.1 The Inherent Contradiction
In Task 12.7.2, we established a point-in-time selection rule:
1. Top 50 most traded equities on the NSE by Average Daily Traded Value (ADTV) during calendar year 2013.
2. Official constituent membership in the NIFTY 50 Index as of January 1, 2014.
3. Sector diversification ceiling of $\le 2$ stocks per sector.

Simultaneously, Task 12.7.2 proposed an exact list of 10 equities (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `TATAMOTORS.NS`, `SUNPHARMA.NS`, `LT.NS`).
- **The Audit Finding:** Under experimental constraints, external data fetching is prohibited. Therefore, it is impossible to assert as a verified fact that all 10 proposed stocks ranked in the 2013 Top 50 ADTV or were NIFTY constituents on January 1, 2014, without running live queries.
- **The Resolution:** The 10-stock cohort must be formally designated as the **Provisional Illustrative Cohort**. 

### 2.2 Deterministic Selection Protocol at Acquisition Time
When data acquisition (Task 12.8) begins, the acquisition script must execute a deterministic 3-step verification gate before downloading full price histories:
- **Step 1 (Point-in-Time Membership Check):** Fetch official NIFTY 50 constituent historical archives for `2014-01-01`. Confirm candidate presence.
- **Step 2 (2013 Liquidity Rank Check):** Compute total traded turnover on NSE for calendar year 2013:
  $$\text{Turnover}_{2013} = \sum_{t \in 2013} (\text{Close}_t \times \text{Volume}_t)$$
  Confirm candidate ranks in the Top 50.
- **Step 3 (Pre-Defined Sector Fallback Rule):** If any provisional candidate fails Step 1 or Step 2, the script must automatically select the next highest-ranking 2013 ADTV stock from the identical sector:
  - *Banking Fallback:* `KOTAKBANK.NS` or `AXISBANK.NS`.
  - *IT Fallback:* `WIPRO.NS` or `HCLTECH.NS`.
  - *Automobile Fallback:* `MARUTI.NS` or `M&M.NS`.
  - *Healthcare Fallback:* `CIPLA.NS` or `DRREDDY.NS`.

---

## 3. Issue 2 — Mathematical Formalization of Label Purging

### 3.1 Trading Sessions vs. Calendar Days
A simplistic rule ("remove 5 rows" or "drop 5 calendar days") fails in a multi-stock panel:
- A calendar window of 5 days spanning a weekend or Indian market holiday (e.g. Diwali/Holi) covers only 2 or 3 trading sessions.
- In contrast, a 5-trading-session forward return evaluates price realization across **5 consecutive trading sessions in the NSE master calendar**.
- Therefore, purging must be defined strictly over **Master Trading Session Indices**.

### 3.2 Mathematical Definition of the Purge Window
Let $M = [d_0, d_1, \dots, d_{N-1}]$ be the ordered sequence of unique trading sessions in the master market calendar.
For any equity $s$ and session index $i$:
- The feature vector $\mathbf{X}_{s, i}$ uses information available up to market close of session $d_i$.
- The 5-session forward target uses price realization at session $d_{i+5}$:
  $$\text{Forward\_Return\_5D}_{s, i} = \frac{P_{s, i+5} - P_{s, i}}{P_{s, i}}$$
- Thus, the active label realization interval for sample $(s, i)$ is:
  $$L_i = [d_i, d_{i+5}]$$

### 3.3 Partition Non-Overlap Guarantee
Suppose the master calendar $M$ is partitioned into two chronologically adjacent sets:
- Partition $A$ (e.g. Train): Sessions $0 \le i < i_{\text{split}}$
- Partition $B$ (e.g. Validation): Sessions $i_{\text{split}} \le i < i_{\text{next}}$

To guarantee that zero samples in Partition $A$ have label intervals $L_i$ that reach into Partition $B$:
$$\max_{i \in A} (i + 5) < i_{\text{split}}$$
$$\implies i_{\max, A} + 5 \le i_{\text{split}} - 1 \implies i_{\max, A} \le i_{\text{split}} - 6$$

Therefore, the last valid session retained in Partition $A$ is index $i_{\text{split}} - 6$.
The sessions:
$$\text{Purge Buffer} = \{ d_{i_{\text{split}} - 5}, \, d_{i_{\text{split}} - 4}, \, d_{i_{\text{split}} - 3}, \, d_{i_{\text{split}} - 2}, \, d_{i_{\text{split}} - 1} \}$$
must be **strictly dropped from Partition $A$**.

```
Master Index:  ... [i_split - 6] | [i_split - 5]  [i_split - 4]  [i_split - 3]  [i_split - 2]  [i_split - 1] | [i_split] ...
Status:            Retained Train | <------------------- PURGE BUFFER (DROPPED) --------------------> | Start Validation
Forward Target:    Realized at    | Realized at   Realized at    Realized at    Realized at    Realized at   |
                   [i_split - 1]  | [i_split]     [i_split + 1]  [i_split + 2]  [i_split + 3]  [i_split + 4] |
Leakage Status:    ZERO LEAKAGE   | LEAKS TO VAL  LEAKS TO VAL   LEAKS TO VAL   LEAKS TO VAL   LEAKS TO VAL  |
```

### 3.4 Expanding Walk-Forward CV Purging Rule
For each expanding fold $k$ where validation begins at session index $i_{\text{val\_start}, k}$:
- Training Fold $k$ includes sessions $0 \le i \le i_{\text{val\_start}, k} - 6$.
- Sessions $i \in [i_{\text{val\_start}, k} - 5, \dots, i_{\text{val\_start}, k} - 1]$ are purged.
- This condition applies **identically and synchronously to all 10 stocks on calendar date $d_i$**.

---

## 4. Issue 3 — Consistent Corporate Action Price Basis

### 4.1 Audit of OHLC Distortion Across Splits
A critical mathematical flaw arises when technical indicators mix adjusted closing prices with unadjusted intraday prices:
- **Intraday Spreads:** On non-action days, $(High - Low)/Close$ is scale-invariant because split factors cancel out: $\frac{H \cdot k - L \cdot k}{C \cdot k} = \frac{H - L}{C}$.
- **Inter-Day True Range (ATR):**
  $$TR_t = \max\left( High_t - Low_t, \, |High_t - Close_{t-1}|, \, |Low_t - Close_{t-1}| \right)$$
  If $Close_{t-1}$ is unadjusted (e.g. ₹1,000 before a 1:2 split) and $High_t$ is split-adjusted (₹500), $|High_t - Close_{t-1}| = |500 - 1000| = 500$, generating a catastrophic synthetic ATR spike of 500 points!

### 4.2 Proportional OHLC Adjustment Protocol
To guarantee mathematical continuity across all indicators, **all OHLC fields must be converted to an identical split-adjusted basis**:

1. Extract the split-adjustment ratio $k_t$:
   $$k_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$$
2. Reconstruct proportional adjusted intraday bars:
   $$\text{Adj\_Open}_t = \text{Open}_t \times k_t$$
   $$\text{Adj\_High}_t = \text{High}_t \times k_t$$
   $$\text{Adj\_Low}_t = \text{Low}_t \times k_t$$
3. Use $\text{Adj\_Open}, \text{Adj\_High}, \text{Adj\_Low}, \text{Adj\_Close}$ as the unified input basis for:
   - Returns (`Daily_Return`)
   - Moving Averages and Ratios (`Close_MA_Ratio`)
   - Wilder's `RSI_14`
   - `MACD` and Signal Lines
   - Bollinger Bands (`BB_Width`, `BB_PctB`)
   - Average True Range (`ATR_14_Ratio`)
   - `Price_Range` and `Intraday_Return`

### 4.3 Safe Stop Condition
If any downloaded equity exhibits $Adj\_High_t < Adj\_Low_t$, or if $k_t \le 0$, the ingestion pipeline must trigger **GATE-3 / GATE-4 FAILURE (BLOCKER)**, aborting execution until corrected via Bhavcopy ground truth.

---

## 5. Issue 4 — Volume Policy and Corporate Actions

### 5.1 Audit of the Rolling Normalization Fallacy
Task 12.7.2 proposed relying on `SMA_20(Volume)` to absorb splits without adjusting historical share counts.
- **Mathematical Audit:**
  Suppose a company executes a 2-for-1 stock split. On the split date, the nominal share count doubles, and daily volume jumps from 1M shares to 2M shares.
  For the first 19 sessions post-split:
  - On day 1: $\text{Volume}_t = 2\text{M}$.
  - The 20-day denominator is: $\frac{19 \times 1\text{M} + 2\text{M}}{20} \approx 1.05\text{M}$.
  - The feature $\frac{\text{Volume}_t}{\text{SMA}_{20}(\text{Volume})_t} = \frac{2\text{M}}{1.05\text{M}} = 1.90$ (+90% synthetic surge!).
  - **Verdict:** Unadjusted volume creates a severe, month-long false volume breakout signal that corrupts machine learning models.

### 5.2 Corrected Split-Adjusted Volume Protocol
To eliminate corporate-action volume artifacts without distorting dividend economics:
1. Parse the pure cumulative split multiplier $S_t$ from exchange split records:
   $$S_t = \prod_{j > t} \text{Split\_Factor}_j$$
   *(Example: For a 1:1 bonus issue or 2-for-1 split, $S_t = 2$ for all historical sessions prior to the split).*
2. Compute **Split-Adjusted Volume**:
   $$\text{Adj\_Volume}_t = \text{Volume}_t \times S_t$$
   *(Historical share counts are scaled up to equivalent post-split shares; cash dividends have zero impact).*
3. Compute volume indicators strictly using $\text{Adj\_Volume}$:
   $$\text{Volume\_MA20\_Ratio}_t = \frac{\text{Adj\_Volume}_t}{\frac{1}{20}\sum_{i=0}^{19} \text{Adj\_Volume}_{t-i}}$$
   $$\text{Volume\_Change}_t = \frac{\text{Adj\_Volume}_t - \text{Adj\_Volume}_{t-1}}{\text{Adj\_Volume}_{t-1} + 1}$$
   *Result: Across the split boundary, both numerator and denominator scale proportionally, producing zero synthetic volume shocks.*

---

## 6. Issue 5 — Macro Missing Data Rules & Gate Reconcilement

### 6.1 The Apparent Contradiction
Task 12.7.2 proposed prior-value imputation for missing macro context, yet simultaneously specified Gate 5 as "Zero unhandled macro gaps".

### 6.2 Definitive Reconciliation
The contradiction is resolved by formalizing **Permitted Bounded Imputation** versus **Unreconciled Missingness**:

1. **Permitted Macro Imputation (Zero-Lookahead):**
   - Imputation of NIFTY 50 (`^NSEI`) or India VIX (`^INDIAVIX`) is permitted **if and only if**:
     a) The gap is strictly an **isolated single trading session** ($\text{gap\_length} == 1$).
     b) The gap occurs on a verified special equity trading session (e.g. Diwali Muhurat trading) where equity trading occurred but derivatives/VIX clearing was suspended.
   - **Imputation Formula:**
     $$\text{Macro\_Feature}_t = \text{Macro\_Feature}_{t-1}$$
     $$\text{Macro\_Imputed\_Flag}_t = 1 \quad (\text{default } 0)$$
   - *Integrity Proof:* Because it carries forward $t-1$, it uses strictly past information known prior to session $t$, introducing zero future lookahead.

2. **Quality Gate 5 (Re-formalized):**
   - **Gate 5 Condition:**
     - Zero unhandled NaNs exist in macro fields.
     - Total imputed sessions across the 10-year window $\le 0.5\%$ ($\le 12$ sessions in 2,470 days).
     - Maximum consecutive imputed sessions $\le 1$.
   - **Stop Trigger:** If any macro series is missing for $> 1$ consecutive trading session, **GATE 5 FAILS (BLOCKER)**, immediately halting pipeline execution for manual exchange calendar investigation.

---

## 7. Issue 6 — Final Decision Table

| # | Specification Issue | Final Proposed Technical Resolution | Verification Evidence Required | Final Status |
| :--- | :--- | :--- | :--- | :--- |
| **1** | **Stock Universe Consistency** | Treat 10 stocks as provisional. Execute automated 2013 ADTV Top 50 and January 1, 2014 NIFTY 50 membership check at ingestion time with pre-defined sector fallbacks. | Historical 2013 NSE turnover Bhavcopy and 2014-01-01 index constituent file. | **Resolved by Specification** (Execution deferred to Task 12.8) |
| **2** | **Label Purging Interval** | Purge exactly 5 trading sessions $[i_{\text{split}} - 5, \dots, i_{\text{split}} - 1]$ based on master market calendar index, guaranteeing zero label overlap into validation/test. | Verified calendar index difference: $i_{\text{val\_start}} - i_{\text{train\_max}} \ge 6$. | **Resolved by Specification** |
| **3** | **OHLC Corporate Actions** | Reconstruct proportional adjusted OHLC using $k_t = \text{Adj\_Close}_t / \text{Close}_t$ to ensure cross-session ATR and intraday indicators are scale-consistent. | Automated assertion: $\text{Adj\_High}_t \ge \text{Adj\_Low}_t$ and zero split jumps in ATR. | **Resolved by Specification** |
| **4** | **Volume Adjustment** | Scale historical volume using pure cumulative split factors $S_t$ (excluding cash dividends). Compute volume ratios strictly on $\text{Adj\_Volume}$. | Split ratio log from corporate actions table; zero synthetic volume ratio spikes. | **Resolved by Specification** |
| **5** | **Macro Missing Data Gate** | Permit single-session prior-value imputation ($t-1$) for isolated special sessions with binary flag. Fail Gate 5 if gaps $> 1$ consecutive day or cumulative $> 0.5\%$. | Master NSE calendar join; audit count of rows where `Macro_Imputed_Flag == 1`. | **Resolved by Specification** |
| **6** | **Completeness Hurdle** | Mandate $\ge 98.5\%$ valid CAT-1 sessions evaluated strictly per individual stock against the master NSE calendar denominator. | Individual stock metric: $\text{Completeness}_S \ge 98.5\%$ for all 10 symbols. | **Requires User Approval** |
| **7** | **Observation Window** | Standardize on 10-year period: `2014-01-01` to `2023-12-31`. | Master calendar session count ($N \approx 2,470$). | **Requires User Approval** |
| **8** | **Target Selection** | Retain 5-Day Binary (`Target_5D`) and 3-Class Volatility-Adjusted (`Target_3Class_Num`) to directly benchmark against Task 12.6. | Class distributions in Train, Val, Test. | **Requires User Approval** |

---

## 8. Final Approval Readiness Verdict

### Recommendation: **READY FOR USER APPROVAL**

All mathematical, procedural, and engineering ambiguities identified in earlier iterations have been resolved into formal, leak-free, deterministic rules. The pipeline specification is complete and frozen.

### Exact Decisions Requiring User Approval Prior to Data Acquisition:
1. **Approval of the Data Acquisition Execution (Task 12.8):** Grant permission to execute the automated data ingestion script using Yahoo Finance (with Bhavcopy fallback).
2. **Approval of the 10-Year Calendar Window:** Confirm `2014-01-01` to `2023-12-31`.
3. **Approval of the Provisional Cohort & Sector Fallback Rule:** Confirm the 10 candidate symbols and the automated sector fallback protocol if any ticker fails the 2013 liquidity/membership gate.
4. **Approval of the Quality Gate Ceilings:** Confirm the 7 Stop/Go Quality Gates (including $\ge 98.5\%$ per-stock completeness and 5-trading-session purge embargo).
