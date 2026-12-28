# Task 12.8.1 — Independent Read-Only Integrity Audit of Acquired Multi-Stock Dataset

**Auditor:** Technical ML Agent (Independent Read-Only Audit)  
**Date:** 2026-11-30  
**Audit Target:** Task 12.8 Acquisition Pipeline, Raw Downloads, Processed Data, Calendar Alignment, and Reports  
**Audit Verdict:** **INTEGRITY AUDIT PASSED WITH ISSUES**  
**Audit Deliverable Path:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_1_integrity_audit.md`

---

## 1. Executive Summary & Audit Mandate

This independent, read-only integrity audit was conducted to critically examine the artifacts, data files, scripts, and reports produced in **Task 12.8 (Multi-Stock Dataset Acquisition & Quality Validation)**. In strict compliance with the audit protocol, no data was re-downloaded, no datasets were altered, no models were trained, and no production code was touched.

The audit verified mathematical consistency, chronological integrity, corporate action preservation, calendar alignment, and target construction across 27,180 raw rows, 27,180 adjusted rows, and 24,530 final panel dataset rows.

### Key Audit Conclusions:
1. **Row Count Discrepancy (24,530 vs 24,650):** Fully reconciled. Gate 2 audited the calendar-filtered stock table (24,650 rows across 2,465 dates), whereas the final panel was filtered via an inner join against the Master Trading Calendar (`^NSEI`, 2,453 dates), eliminating 12 dates (120 rows) where stocks traded but index values were absent.
2. **Chronological Splits & Embargo Purges:** Verified to be strictly non-overlapping. The 5-trading-session purge buffers mathematically eliminate all forward-looking label interval overlap for both 5-Day targets.
3. **Cohort Selection Rules:** The approved 2013 Top-50 exchange-wide traded liquidity criterion was **substituted with an absolute ₹10 Crore median daily turnover heuristic** because the cross-sectional 2013 Bhavcopy for the entire exchange was not acquired. NIFTY 50 membership was verified via **hardcoded domain knowledge** rather than official archival documents. Sector caps and deterministic fallback protocols were strictly followed.
4. **Completeness & Master Calendar:** All 10 stocks traded on 100% of the 2,453 master trading calendar dates (0 missing dates).
5. **Macro Imputation:** 12 missing India VIX sessions (0.4892% of the master calendar) were verified to be isolated single-session gaps (all consecutive lengths = 1), well below the 0.5% ceiling, and properly tagged.
6. **Corporate Action Math:** Proportional OHLC scaling ($k_t$) and split-adjusted volume scaling ($S_t$) are verified with 0.0 discrepancy.
7. **Downstream Leakage Risk:** Intermediate target construction columns (`Forward_Close_5D`, `Forward_Return_5D`) are present in the final panel CSV, creating a potential leakage trap for downstream modelers who fail to explicitly select feature columns.

---

## 2. Row Count Reconciliation Audit

### 2.1 The Discrepancy
- Expected panel row count formula: $N_{\text{dates}} \times N_{\text{symbols}}$
- Final panel rows (`multistock_panel_dataset.csv`): **24,530 rows**
- Task 12.8 Gate 2 reported rows: **24,650 rows**
- Difference: Exactly **120 rows** (12 dates $\times$ 10 symbols)

### 2.2 Reconciliation Analysis
By inspecting `execute_quality_gates.py` (lines 38–43) and `construct_panel_dataset.py` (lines 115–153), the exact source of this discrepancy was isolated:

```
[Raw Stock Data: 2,718 dates x 10 symbols = 27,180 rows]
                             │
                             ▼ (Filter: Date >= 2014-01-01 and Date <= 2023-12-31)
[Calendar-Filtered Stocks: 2,465 dates x 10 symbols = 24,650 rows]  <-- Audited by Gate 2
                             │
                             ▼ (Inner Join with Master Calendar from ^NSEI: 2,453 dates)
[Final Multi-Stock Panel:  2,453 dates x 10 symbols = 24,530 rows]  <-- Stored in multistock_panel_dataset.csv
```

### 2.3 The 12 Excluded Sessions
The 12 dates where individual stocks had trading records in Yahoo Finance but `^NSEI` was absent are:
1. `2014-01-01` (New Year's Day)
2. `2014-02-17` (Special exchange settlement)
3. `2014-04-24` (Parliamentary Election holiday)
4. `2014-10-15` (Maharashtra Assembly Election holiday)
5. `2015-01-01` (New Year's Day)
6. `2015-04-15` (Dr. Ambedkar Jayanti / settlement)
7. `2016-01-01` (New Year's Day)
8. `2016-08-12` (Special trading)
9. `2018-01-01` (New Year's Day)
10. `2019-01-01` (New Year's Day)
11. `2019-10-27` (Diwali Muhurat Trading)
12. `2020-11-14` (Diwali Muhurat Trading)

On these 12 dates, all 10 stocks traded. However, because the benchmark index `^NSEI` was unobserved, the panel construction script pruned them to maintain a strictly balanced panel with complete macro coverage ($2,465 - 12 = 2,453$ dates). Gate 2 verified composite key uniqueness on the 24,650 stock records prior to this prune. There are exactly 0 duplicate keys in either dataset.

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_row_count_reconciliation.csv`

---

## 3. Exact Chronological Split & Embargo Verification

### 3.1 Date Boundaries and Session Counts

| Partition | Row Count | Unique Dates | First Date | Last Date | Target Horizon End (Last Sample) | Next Partition Start | Label Overlap |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **TRAIN** | 17,120 | 1,712 | 2014-01-02 | 2020-12-31 | 2021-01-07 (Index 1716) | 2021-01-08 (Val, Index 1717) | **ZERO** |
| *PURGE_1* | 50 | 5 | 2021-01-01 | 2021-01-07 | N/A (Excluded from training) | 2021-01-08 | **ZERO** |
| **VAL** | 3,620 | 362 | 2021-01-08 | 2022-06-24 | 2022-07-01 (Index 2083) | 2022-07-04 (Test, Index 2084) | **ZERO** |
| *PURGE_2* | 50 | 5 | 2022-06-27 | 2022-07-01 | N/A (Excluded from training) | 2022-07-04 | **ZERO** |
| **TEST** | 3,690 | 369 | 2022-07-04 | 2023-12-29 | 2024-01-05 (Resolved via buffer) | End of sample | **ZERO** |

### 3.2 Mathematical Verification of Embargo Purge
The 5-day forward return of sample $t$ is defined as $(Close_{t+5} - Close_t) / Close_t$.
- **Train to Validation Transition:**
  - The final Train sample is at master calendar index $1711$ (`2020-12-31`).
  - Its $t+5$ target return evaluates the closing price at index $1711 + 5 = 1716$ (`2021-01-07`).
  - Index $1716$ is the final session of `PURGE_1`.
  - The first Validation sample begins strictly at index $1717$ (`2021-01-08`).
  - Therefore, the training target horizon does not overlap with any validation observation.
- **Validation to Test Transition:**
  - The final Validation sample is at index $2078$ (`2022-06-24`).
  - Its $t+5$ target return evaluates the closing price at index $2078 + 5 = 2083$ (`2022-07-01`).
  - Index $2083$ is the final session of `PURGE_2`.
  - The first Test sample begins strictly at index $2084$ (`2022-07-04`).
  - Therefore, the validation target horizon does not overlap with any test observation.

### 3.3 Year Description Clarification
In casual reporting, partitions were described as "Train (2014–2020), Val (2021–2022), Test (2022–2023)". This audit verifies that while both Val and Test touch the calendar year 2022, there is no temporal overlap: Validation ends on June 24, 2022, and Test begins on July 4, 2022, separated by the 5-session embargo.

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_split_boundaries.csv`

---

## 4. Cohort Selection Rule & Liquidity Verification

### 4.1 Evaluation Against Approved Selection Methodology
The approved protocol in Task 12.7.1–12.7.3 required:
1. Top-50 most traded NSE stocks during 2013
2. NIFTY 50 membership as of January 1, 2014
3. Maximum 2 stocks per sector
4. Deterministic sector fallback protocol

### 4.2 Detailed Symbol Audit Table

| Symbol | Status | Sector | 2013 Median Traded Value | Liquidity Rule Status | NIFTY 50 Jan 2014 Status | Sector Cap Compliance | Inclusion Verdict |
| :--- | :--- | :--- | :---: | :--- | :--- | :---: | :---: |
| `RELIANCE.NS` | Original Candidate | Energy / Oil & Gas | ₹246.89 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (1 of max 2) | **INCLUDED** |
| `TCS.NS` | Original Candidate | Information Technology | ₹201.35 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `INFY.NS` | Original Candidate | Information Technology | ₹269.02 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `HDFCBANK.NS` | Original Candidate | Financial Services | ₹203.38 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `ICICIBANK.NS` | Original Candidate | Financial Services | ₹343.75 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `HINDUNILVR.NS` | Original Candidate | Consumer Goods (FMCG) | ₹92.96 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `ITC.NS` | Original Candidate | Consumer Goods (FMCG) | ₹215.60 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `TATAMOTORS.NS` | Original Candidate | Automobile | N/A (404 Error) | **FAILED ACQUISITION** | **FAILED ACQUISITION** | Replaced | **EXCLUDED** |
| `MARUTI.NS` | Approved Fallback | Automobile | ₹88.25 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (1 of max 2) | **INCLUDED** |
| `SUNPHARMA.NS` | Original Candidate | Healthcare / Pharma | ₹90.36 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (2 of max 2) | **INCLUDED** |
| `LT.NS` | Original Candidate | Construction / Capital Goods | ₹204.76 Cr/day | **VERIFIED** (>10 Cr rule) | **ASSUMED** (Domain knowledge) | **VERIFIED** (1 of max 2) | **INCLUDED** |

### 4.3 Key Audit Findings on Cohort Selection
1. **The ₹10 Crore Rule is a Heuristic Substitute:** The Task 12.8 pipeline did NOT download all 1,500+ NSE stocks in 2013 to calculate rank 1 to 50. Instead, it tested the 10 acquired mega-caps against an absolute ₹10 Crore/day threshold. While all 10 stocks comfortably cleared this bar by 8.8x to 34.4x, the claim of "Top-50 rank" across the entire exchange is an **extrapolated assumption**, not a mathematically proven fact from the raw files.
2. **NIFTY 50 Membership Verification:** In `verify_cohort.py`, the evidence was hardcoded in a Python dictionary. No official NSE historical circular, index composition PDF, or archival Bhavcopy was acquired. Thus, NIFTY 50 membership is classified as **ASSUMED based on domain knowledge**.
3. **Sector Diversity Compliance:** Verified. 10 stocks across 7 distinct sectors. No sector exceeds 2 stocks.
4. **Deterministic Fallback:** `TATAMOTORS.NS` returned an HTTP 404. Replacing it with `MARUTI.NS` followed the pre-approved Task 12.7.3 sector fallback rule exactly.

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_cohort_selection_rules.csv`

---

## 5. Completeness & Master Calendar Audit

### 5.1 Per-Symbol Coverage Metrics

| Symbol | Master Calendar Sessions (Denominator) | Raw Acquired Sessions (2014–2023) | Missing Master Sessions | Extra Non-Master Sessions | Final Panel Rows | Coverage % | Key Duplicates |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `HDFCBANK.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `HINDUNILVR.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `ICICIBANK.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `INFY.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `ITC.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `LT.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `MARUTI.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `RELIANCE.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `SUNPHARMA.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |
| `TCS.NS` | 2,453 | 2,465 | 0 | 12 | 2,453 | 100.00% | 0 |

### 5.2 Audit Finding on the Reported 100% Coverage
In `execute_quality_gates.py`, the completeness percentage was computed as:
$$\text{Coverage} = \frac{2,465}{2,453} \times 100\% = 100.4892\%$$
In the acquisition report, this was simplified to "100.00% (0 missing)". 
This audit confirms that no stock experienced missing sessions or trading suspensions on any master trading day. The master calendar denominator (2,453) derived from `^NSEI` represents the true tradeable intersection of the equity market and benchmark.

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_completeness_per_symbol.csv`

---

## 6. Macro Data Audit

### 6.1 Benchmark Coverage & Imputation Health
- **NIFTY 50 Benchmark (`^NSEI`):** 2,453 sessions in observation window. Missing sessions on master calendar = **0**.
- **India VIX (`^INDIAVIX`):** 2,441 observed sessions in observation window. Missing sessions on master calendar = **12**.
- **Total Master Sessions:** 2,453.
- **Imputation Rate:** $12 / 2,453 = \mathbf{0.4892\%}$, which is strictly below the approved ceiling of **0.50%**.

### 6.2 Consecutive Gap Analysis
All 12 missing VIX dates were inspected:
- Dates: `2020-01-01`, `2021-01-01`, `2021-01-22`, `2021-02-15`, `2021-02-17`, `2021-05-05`, `2021-05-11`, `2021-05-20`, `2021-05-25`, `2021-05-31`, `2021-07-05`, `2022-12-26`.
- **Consecutive Gap Length:** Exactly **1** for all 12 events.
- **Minimum Distance Between Imputations:** 2 trading days (between `2021-02-15` and `2021-02-17`, separated by `2021-02-16` which had verified VIX data).
- **Rule Compliance:** Every imputed observation complies with the approved **isolated-single-session rule**.
- **Imputation Method:** Forward-fill from session $t-1$. All imputed rows carry `Macro_Imputed_Flag = 1`.

### 6.3 Code Hygiene Finding on `.bfill()`
In `construct_panel_dataset.py` (line 147):
```python
macro_combined["IndiaVIX_Close"] = (
    macro_combined["IndiaVIX_Close"].ffill().bfill()
)
```
The audit verified that `.bfill()` had zero effect because the earliest missing date was `2020-01-01` (index 1462). However, chaining `.bfill()` is an unsafe practice in financial ML as it introduces backward-looking future leakage if the first observation is null.

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_macro_imputation.csv`

---

## 7. Corporate Action & Price Reconstruction Audit

### 7.1 Preservation of Raw OHLCV
An independent merge between `raw/raw_stock_data.csv` and `processed/adjusted_stock_data.csv` revealed:
- `Open_raw` vs `Open_adj`: Max diff = **0.0**
- `High_raw` vs `High_adj`: Max diff = **0.0**
- `Low_raw` vs `Low_adj`: Max diff = **0.0**
- `Close_raw` vs `Close_adj`: Max diff = **0.0**
- `Volume_raw` vs `Volume_adj`: Max diff = **0**
All raw prices and trading volumes are uncorrupted and preserved.

### 7.2 Proportional OHLC Multiplier ($k_t$)
- Formula: $k_t = \text{Adj\_Close}_t / \text{Close}_t$
- Verification: Maximum discrepancy between observed $k_t$ and independent recalculation is **0.0**.
- Geometric Consistency: Across all 27,180 rows, $\text{Adj\_High} \ge \max(\text{Adj\_Open}, \text{Adj\_Close})$ and $\text{Adj\_Low} \le \min(\text{Adj\_Open}, \text{Adj\_Close})$ with **0 violations**.

### 7.3 Split-Adjusted Volume Multiplier ($S_t$)
- Formula: $S_t = \prod_{\tau > t, \text{split}} r_\tau$ (strictly excluding cash dividends).
- Directional Verification:
  - Reliance bonus on 2017-09-07 (ratio 2.0x): Pre-split session `2017-09-06` has $S_t = 2.0$ and $\text{Adj\_Volume} = \text{Raw\_Volume} \times 2.0$. Post-split session `2017-09-07` has $S_t = 1.0$ and $\text{Adj\_Volume} = \text{Raw\_Volume} \times 1.0$.
  - All 12 split events across Infosys (8.0x max), ICICI Bank (5.5x max), L&T (2.25x max), TCS (2.0x max), HDFC Bank (2.0x max), Reliance (2.0x max), Sun Pharma (2.0x max), and ITC (1.5x max) scaled historical volumes upward correctly.

---

## 8. Target, Feature, and Leakage Audit

### 8.1 Null Value Check
- Features (33 technical and macro indicators): **0 nulls**
- Target A (`Target_5D`): **0 nulls**
- Target B (`Target_3Class`, `Target_3Class_Num`): **0 nulls**
- Total panel dataset null count across all 51 columns $\times$ 24,530 rows: **0 nulls**.

### 8.2 Warmup Evaluation
The 2013 pre-sample data (248 trading sessions) provided complete warmup for:
- 50-day moving average (`SMA_50`)
- 26-day MACD EMA
- 20-day rolling volatility (`Vol_20D`)
- 14-day Wilder RSI and ATR
Consequently, when the panel begins on `2014-01-02`, all indicators are warm and fully populated without synthetically imputing initial values.

### 8.3 Target Formula Audits
1. `Target_5D`: Verified against $(Close_{t+5} - Close_t) / Close_t > 0$. Formula match = **100.0%**.
2. `Target_3Class`: Verified against $0.5 \times \text{Vol\_20D} \times \sqrt{5}$.
   - Trailing volatility $\text{Vol\_20D}$ is computed from trailing 20-day daily returns ending at time $t$.
   - The threshold is known at time $t$.
   - Forward return is evaluated over $t+1$ to $t+5$.
   - Formula match across random sample = **100.0%** (0 mismatches).

### 8.4 Critical Downstream Leakage Trap
The CSV `multistock_panel_dataset.csv` contains all columns used in intermediate calculations:
- Column 39: `Forward_Close_5D`
- Column 40: `Forward_Return_5D`
- Column 42: `Threshold_5D`
If downstream model training scripts naively drop only the target column (e.g. `df.drop(columns=['Target_5D'])`), **the continuous forward return and future close will remain in the feature matrix**, causing 100% target leakage. Downstream scripts **MUST explicitly whitelist the 33 approved feature columns** defined in `panel_summary_metrics.json`.

---

## 9. Comprehensive Findings Summary

| Finding ID | Topic | Severity | Evidence Reference | Finding Description | Required Downstream Action |
| :---: | :--- | :---: | :--- | :--- | :--- |
| **F-01** | Row Count Discrepancy | **MEDIUM** | `execute_quality_gates.py:42` vs `construct_panel_dataset.py:151` | Gate 2 audited 24,650 calendar stock rows; final panel has 24,530 rows due to pruning 12 non-master dates. | Fully reconciled in audit report. Reconcile documentation so consumers understand why 120 rows were pruned. |
| **F-02** | Selection Rule Substitution | **MEDIUM** | `verify_cohort.py:16–92` | Approved Top-50 exchange-wide liquidity criterion was substituted with a ₹10 Cr/day turnover heuristic. NIFTY 50 membership was verified via domain knowledge rather than official files. | Acknowledge ₹10 Cr rule as an operational heuristic; classify Top-50 rank and 2014 NIFTY constituent status as ASSUMED. |
| **F-03** | Downstream Leakage Trap | **HIGH** | `multistock_panel_dataset.csv` (Cols 39–40) | Intermediate forward-looking columns (`Forward_Close_5D`, `Forward_Return_5D`) are stored in the final panel CSV. | In Task 12.9 / training code, explicitly select only the 33 approved feature columns from `panel_summary_metrics.json`. |
| **F-04** | Code Hygiene on `.bfill()` | **LOW** | `construct_panel_dataset.py:147` | Chained `.ffill().bfill()` on macro VIX data creates theoretical lookahead risk if date 1 is null (had 0 actual impact). | Refactor in future acquisition scripts to use strict `.ffill()` with an initial-value assertion. |
| **F-05** | Reporting Nuance on Coverage | **LOW** | `execute_quality_gates.py:63` | Completeness was calculated as 100.4892% and rounded to 100.00% without explaining the 12 extra non-master sessions. | Explicitly report master calendar denominator (2,453) vs raw stock session count (2,465) in documentation. |

*Machine-readable artifact:* `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_findings_summary.csv`

---

## 10. Audit Deliverable Manifest

The following machine-readable audit CSV files were generated during this independent audit:
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_row_count_reconciliation.csv`
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_split_boundaries.csv`
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_cohort_selection_rules.csv`
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_completeness_per_symbol.csv`
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_macro_imputation.csv`
- `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/audit_findings_summary.csv`

---

## 11. Final Audit Verdict

```
================================================================================
FINAL VERDICT: INTEGRITY AUDIT PASSED WITH ISSUES
================================================================================
```

### Verdict Justification:
1. **No Fatal Data Corruption or Leakage:** All prices, corporate action factors, technical indicators, and forward targets are mathematically sound, uncorrupted, and strictly non-overlapping across chronological splits.
2. **Issues Requiring Acknowledgment:**
   - The exchange-wide Top-50 liquidity ranking and historical NIFTY 50 membership were verified via an absolute turnover heuristic (₹10 Cr median) and domain knowledge rather than full-exchange Bhavcopy files.
   - The reported 24,650 audited rows vs 24,530 final panel rows represents a pre-join vs post-join calendar alignment step that was previously unexplained.
   - Downstream modeling pipelines must be explicitly safeguarded against intermediate target calculation columns (`Forward_Close_5D`, `Forward_Return_5D`) present in the panel CSV.
