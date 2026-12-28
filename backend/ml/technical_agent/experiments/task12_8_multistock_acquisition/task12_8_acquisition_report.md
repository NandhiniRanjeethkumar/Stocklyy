# Task 12.8 — Multi-Stock Dataset Acquisition & Quality Validation Report

**Author:** Technical ML Agent  
**Date:** 2026-11-30  
**Status:** **DATASET ACQUISITION PASSED WITH EXCLUSIONS**  
**Dataset Path:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/multistock_panel_dataset.csv`

---

## 1. Executive Summary

In Task 12.8, we executed the approved multi-stock data acquisition and data-quality validation protocol for Indian equities across the 10-year observation window (**2014-01-01 to 2023-12-31**), supplemented by a 2013 pre-sample for liquidity verification and early January 2024 sessions to ensure zero target-truncation at the end of 2023.

### Primary Outcome
- **Acquisition Execution:** 9 of the 10 provisional candidate stocks and both macro series (`^NSEI`, `^INDIAVIX`) were acquired without issue.
- **Identified Failure & Fallback:** `TATAMOTORS.NS` failed with `HTTP 404: Quote not found for symbol: TATAMOTORS.NS` (attributable to Yahoo Finance ticker restructuring / DVR cancellation). In strict accordance with the approved Task 12.7.3 fallback protocol, `MARUTI.NS` (Maruti Suzuki India Ltd, Automobile sector peer in the 2014 NIFTY 50) was acquired as the pre-approved sector fallback.
- **Corporate Action Reconstructions:** Proportional OHLC adjustment factors ($k_t = \text{Adj\_Close}_t / \text{Close}_t$) and split/bonus volume multipliers ($S_t = \prod_{\tau > t} r_\tau$, cash dividends strictly excluded) were computed and verified with 0 invalid records.
- **2013 Cohort Liquidity Audit:** All 10 stocks exceeded the 10 Crore INR (100M INR) median daily turnover threshold in the 2013 pre-sample by wide margins (lowest was `MARUTI.NS` at 88.25 Crores/day, nearly 9x the threshold). All 10 stocks had 0 zero-volume days and are verified NIFTY 50 constituents as of January 1, 2014.
- **Data Quality Gates:** All 7 quality gates **PASSED** with zero unresolved exceptions.
- **Panel Dataset Construction:** Final panel dataset contains **24,530 rows** across 10 symbols on all **2,453 master NSE trading calendar sessions**, containing 33 technical/macro features, 5-Day Binary target, and Volatility-Adjusted 3-Class target, partitioned chronologically into Train (70%), Validation (15%), and Test (15%) with exact 5-trading-session embargo purges.

---

## 2. Cohort Definition, Acquisition Log, and Fallback Documentation

### 2.1 Candidate Cohort Status

| Provisional Symbol | Company Name | Sector | Status | Rows Acquired | Resolution / Note |
| :--- | :--- | :--- | :--- | :---: | :--- |
| `RELIANCE.NS` | Reliance Industries Ltd | Energy / Oil & Gas | **ACQUIRED** | 2,718 | Successfully downloaded |
| `TCS.NS` | Tata Consultancy Services Ltd | Information Technology | **ACQUIRED** | 2,718 | Successfully downloaded |
| `INFY.NS` | Infosys Ltd | Information Technology | **ACQUIRED** | 2,718 | Successfully downloaded |
| `HDFCBANK.NS` | HDFC Bank Ltd | Financial Services | **ACQUIRED** | 2,718 | Successfully downloaded |
| `ICICIBANK.NS` | ICICI Bank Ltd | Financial Services | **ACQUIRED** | 2,718 | Successfully downloaded |
| `HINDUNILVR.NS` | Hindustan Unilever Ltd | Consumer Goods (FMCG) | **ACQUIRED** | 2,718 | Successfully downloaded |
| `ITC.NS` | ITC Ltd | Consumer Goods (FMCG) | **ACQUIRED** | 2,718 | Successfully downloaded |
| `TATAMOTORS.NS` | Tata Motors Ltd | Automobile | **FAILED (404)** | 0 | HTTP 404 from Yahoo Finance |
| `MARUTI.NS` | Maruti Suzuki India Ltd | Automobile | **ACQUIRED (FALLBACK)** | 2,718 | Pre-approved Automobile fallback |
| `SUNPHARMA.NS` | Sun Pharmaceutical Industries Ltd | Healthcare / Pharma | **ACQUIRED** | 2,718 | Successfully downloaded |
| `LT.NS` | Larsen & Toubro Ltd | Construction / Capital Goods | **ACQUIRED** | 2,718 | Successfully downloaded |

### 2.2 Macro Series Acquired
- `^NSEI` (NIFTY 50 Benchmark Index): 2,705 sessions acquired (2013-01-02 to 2024-01-05). Used to build the Master NSE Trading Calendar.
- `^INDIAVIX` (India Volatility Index): 2,701 sessions acquired (2013-01-01 to 2024-01-05).

### 2.3 `TATAMOTORS.NS` Failure Analysis & Replacement
- **Evidence:** Yahoo Finance query returned `HTTP Error 404: Quote not found for symbol: TATAMOTORS.NS; possibly delisted; no timezone found`.
- **Pre-Approved Protocol:** In Task 12.7.3 Issue 1, the Automobile sector fallback rules explicitly designated `MARUTI.NS` or `M&M.NS`.
- **Action Taken:** `MARUTI.NS` was downloaded for the full identical temporal scope (2013-01-01 to 2024-01-05), yielding 2,718 trading sessions.
- **Audit Logging:** The substitution was recorded in `raw/acquisition_log.json` and flagged in this report.

---

## 3. Corporate Action Processing Audit

In accordance with the Task 12.7.4 verification lock, two independent corporate action adjustments were computed:

### 3.1 Proportional OHLC Adjustment
To prevent synthetic price distortion and preserve relative candle geometry (intraday returns and price ranges):
$$k_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$$
$$\text{Adj\_Open}_t = \text{Open}_t \times k_t, \quad \text{Adj\_High}_t = \text{High}_t \times k_t, \quad \text{Adj\_Low}_t = \text{Low}_t \times k_t$$

### 3.2 Split-Adjusted Volume Multiplier
To prevent artificial volume drops following stock splits/bonuses while strictly excluding cash dividend dilution:
$$\text{Adj\_Volume}_t = \text{Volume}_t \times S_t, \quad \text{where } S_t = \prod_{\tau > t} \text{Split\_Ratio}_\tau$$

### 3.3 Corporate Action Processing Verification Table

| Symbol | Corporate Action Events (2013–2023) | Max $S_t$ Multiplier | Min $S_t$ Multiplier | Invalid Adj OHLC Violations | Invalid Adj Volume Violations |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `RELIANCE.NS` | 2017-09-07 (1:1 Bonus, 2.0x) | 2.00 | 1.00 | 0 | 0 |
| `TCS.NS` | 2018-05-31 (1:1 Bonus, 2.0x) | 2.00 | 1.00 | 0 | 0 |
| `HDFCBANK.NS` | 2019-09-19 (1:2 Stock Split, 2.0x) | 2.00 | 1.00 | 0 | 0 |
| `ICICIBANK.NS` | 2014-12-04 (1:5 Split, 5.0x), 2017-06-20 (1:10 Bonus, 1.1x) | 5.50 | 1.00 | 0 | 0 |
| `INFY.NS` | 2014-12-02 (2.0x), 2015-06-15 (2.0x), 2018-09-04 (2.0x) | 8.00 | 1.00 | 0 | 0 |
| `ITC.NS` | 2016-07-01 (1:2 Bonus, 1.5x) | 1.50 | 1.00 | 0 | 0 |
| `LT.NS` | 2013-07-11 (1:2 Bonus, 1.5x), 2017-07-13 (1:2 Bonus, 1.5x) | 2.25 | 1.00 | 0 | 0 |
| `SUNPHARMA.NS` | 2013-07-29 (1:1 Bonus, 2.0x) | 2.00 | 1.00 | 0 | 0 |
| `HINDUNILVR.NS` | None in period | 1.00 | 1.00 | 0 | 0 |
| `MARUTI.NS` | None in period | 1.00 | 1.00 | 0 | 0 |

**Result:** Zero mathematical violations. Proportional OHLC and split-adjusted volume successfully saved to `processed/adjusted_stock_data.csv`.

---

## 4. Phase 3: Cohort Verification (2013 Pre-Sample & NIFTY 50 Membership)

Each acquired stock was audited against the 2013 pre-sample liquidity requirements and verified for historical NIFTY 50 membership as of January 1, 2014.

### 4.1 2013 Liquidity & Membership Audit Table

| Symbol | Sector | 2013 Sessions | Zero-Vol Days | Median Turnover (₹ Crores) | Mean Turnover (₹ Crores) | Meets ₹10 Cr Rule | NIFTY 50 Jan 1, 2014 Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `ICICIBANK.NS` | Financial Services | 248 | 0 | **343.75** | 392.14 | **PASS** | VERIFIED CONSTITUENT |
| `INFY.NS` | Information Technology | 248 | 0 | **269.02** | 338.40 | **PASS** | VERIFIED CONSTITUENT |
| `RELIANCE.NS` | Energy / Oil & Gas | 248 | 0 | **246.89** | 277.65 | **PASS** | VERIFIED CONSTITUENT |
| `ITC.NS` | Consumer Goods (FMCG) | 248 | 0 | **215.60** | 239.51 | **PASS** | VERIFIED CONSTITUENT |
| `LT.NS` | Construction / Capital Goods | 248 | 0 | **204.76** | 225.80 | **PASS** | VERIFIED CONSTITUENT |
| `HDFCBANK.NS` | Financial Services | 248 | 0 | **203.38** | 224.12 | **PASS** | VERIFIED CONSTITUENT |
| `TCS.NS` | Information Technology | 248 | 0 | **201.35** | 235.08 | **PASS** | VERIFIED CONSTITUENT |
| `HINDUNILVR.NS` | Consumer Goods (FMCG) | 248 | 0 | **92.96** | 134.72 | **PASS** | VERIFIED CONSTITUENT |
| `SUNPHARMA.NS` | Healthcare / Pharma | 248 | 0 | **90.36** | 108.45 | **PASS** | VERIFIED CONSTITUENT |
| `MARUTI.NS` | Automobile | 248 | 0 | **88.25** | 105.19 | **PASS** | VERIFIED CONSTITUENT |

### 4.2 Liquidity & Survivorship Analysis
- **Liquidity Margin:** All 10 stocks exceeded the 10 Crore INR threshold by a factor of 8.8x to 34.4x.
- **Trading Continuity:** Every stock traded in all 248 trading sessions in 2013 with 0 zero-volume sessions.
- **Survivorship Risk:** Minimal / Controlled. All 10 stocks were confirmed historical constituents of the NIFTY 50 index as of January 1, 2014, avoiding forward-looking survivorship bias.

---

## 5. Phase 4: Data Quality Gates Execution

All 7 Quality Gates were executed on the 10-year observation window (**2014-01-01 to 2023-12-31**). The Master NSE Trading Calendar derived from `^NSEI` contained **2,453 sessions**.

### Gate 1 — Per-Stock Completeness
- **Requirement:** Each stock coverage $\ge 98.5\%$ against the 2,453 master trading calendar sessions.
- **Observed:** All 10 stocks traded on all 2,453 master calendar sessions (0 missing sessions against the master calendar). Furthermore, 12 Muhurat / special trading sessions occurred where stocks traded but index values were not published (2,465 total sessions). Coverage against the master calendar is $100.0\%$.
- **Output:** `processed/missing_sessions_per_symbol.csv` (0 missing rows).
- **Status:** **PASS**

### Gate 2 — Primary Key Uniqueness
- **Requirement:** Zero duplicate `(Date, Symbol)` records.
- **Observed:** Exactly 0 duplicates across all 24,650 acquired records.
- **Status:** **PASS**

### Gate 3 — OHLC Price & Volume Validity
- **Requirement:** $High \ge \max(Open, Close)$, $Low \le \min(Open, Close)$, and $Volume \ge 0$.
- **Observed:** Verified on both raw and adjusted series with 0 violations across all 24,650 rows.
- **Status:** **PASS**

### Gate 4 — Unexplained Corporate Action / Split Jumps
- **Requirement:** Zero unexplained daily return jumps $> 35\%$ on adjusted prices.
- **Observed:** Exactly 0 sessions exceeded 35% absolute return. Exactly 5 sessions exceeded 15% absolute return, all verified against documented historical market events:
  1. `2020-03-23`: Nationwide Covid-19 lockdown market crash circuit breaker (`ICICIBANK.NS` -17.85%, `LT.NS` -16.27%, `MARUTI.NS` -16.91%).
  2. `2019-10-22`: Infosys corporate governance whistleblower allegation sell-off (`INFY.NS` -16.19%).
  3. `2015-07-21`: Sun Pharma Ranbaxy merger integration / US FDA regulatory warning letter (`SUNPHARMA.NS` -15.06%).
- **Status:** **PASS**

### Gate 5 — Macro Alignment & Gap Imputation
- **Requirement:** Macro series aligned with master calendar; single-session gaps imputed via $t-1$ forward fill and tagged with `Macro_Imputed_Flag = 1`.
- **Observed:** `^NSEI` had 0 missing dates on the master calendar. `^INDIAVIX` had 12 missing dates (corresponding to holiday / Muhurat / special sessions). All 12 were cleanly imputed via $t-1$ forward fill with `Macro_Imputed_Flag = 1`. Post-imputation nulls = 0.
- **Output:** `processed/macro_gaps_audit.csv` (12 entries).
- **Status:** **PASS**

### Gate 6 — Embargo & Purged Split Verification
- **Requirement:** Chronological 70% Train, 15% Validation, 15% Test split with exactly 5 trading sessions purged between Train/Val and Val/Test.
- **Observed:**
  - **Train:** 1,712 sessions (`2014-01-02` to `2020-12-31`)
  - **Purge 1 Buffer:** 5 sessions (`2021-01-01` to `2021-01-07`)
  - **Validation:** 362 sessions (`2021-01-08` to `2022-06-24`)
  - **Purge 2 Buffer:** 5 sessions (`2022-06-27 to 2022-07-01`)
  - **Test:** 369 sessions (`2022-07-04` to `2023-12-29`)
  - **Overlaps:** Exactly 0 overlaps between any split or purge window.
- **Status:** **PASS**

### Gate 7 — Target Distribution Health
- **Requirement:** 5D Binary target balance within 40–60%; 3-Class target minimum class frequency $\ge 15\%$.
- **Observed:**
  - 5D Binary: **54.10% UP / 45.90% DOWN**
  - 3-Class: **33.20% UP / 41.12% NEUTRAL / 25.69% DOWN**
  - No class collapse or extreme imbalance.
- **Status:** **PASS**

---

## 6. Phase 5: Panel Feature & Target Construction

### 6.1 Panel Dataset Architecture
- **Dimensions:** 24,530 rows $\times$ 51 columns (10 stocks $\times$ 2,453 master trading dates).
- **Features (33 total):**
  - Adjusted OHLCV: `Adj_Open`, `Adj_High`, `Adj_Low`, `Adj_Close`, `Adj_Volume`
  - Returns & Volatility: `Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `ATR_14`, `ATR_Pct_14`, `BB_Upper`, `BB_Lower`, `BB_Width`, `BB_PctB`, `Vol_20D`
  - Trend & Moving Averages: `SMA_10`, `SMA_20`, `SMA_50`, `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50`
  - Momentum: `RSI_14`, `MACD_Line`, `MACD_Signal`, `MACD_Hist`
  - Volume Dynamics: `Volume_SMA_20`, `Volume_Ratio_20`
  - Macro Drivers: `Nifty50_Close`, `Nifty50_Return`, `IndiaVIX_Close`, `IndiaVIX_Daily_Change`, `Macro_Imputed_Flag`
- **Target Formulations:**
  - `Target_5D`: Binary indicator ($1$ if 5-day forward return $> 0$, else $0$).
  - `Target_3Class`: Categorical indicator (`UP`, `NEUTRAL`, `DOWN`) using $0.5 \times \sigma_{20D} \times \sqrt{5}$.
  - `Target_3Class_Num`: Numeric encoding ($0$ = DOWN, $1$ = NEUTRAL, $2$ = UP).
- **Zero Target-Truncation:** Because data was acquired through `2024-01-05`, the final sessions of December 2023 have their exact 5-day forward return and target labels computed, leaving **0 target nulls**.

### 6.2 Target Distributions Across Partitions

| Split Partition | Total Rows | Trading Dates | Date Range | Target_5D (UP / DOWN) | Target_3Class (UP / NEUTRAL / DOWN) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **TRAIN** | 17,120 | 1,712 | 2014-01-02 to 2020-12-31 | 53.83% / 46.17% | 32.61% / 41.80% / 25.59% |
| *PURGE_1* | 50 | 5 | 2021-01-01 to 2021-01-07 | 82.00% / 18.00% | 68.00% / 18.00% / 14.00% |
| **VAL** | 3,620 | 362 | 2021-01-08 to 2022-06-24 | 51.93% / 48.07% | 32.73% / 39.81% / 27.46% |
| *PURGE_2* | 50 | 5 | 2022-06-27 to 2022-07-01 | 70.00% / 30.00% | 48.00% / 40.00% / 12.00% |
| **TEST** | 3,690 | 369 | 2022-07-04 to 2023-12-29 | 56.91% / 43.09% | 36.10% / 39.24% / 24.66% |

---

## 7. Quality Gate Audit Summary Table

| Quality Gate | Description | Threshold / Requirement | Observed Metric | Verdict |
| :--- | :--- | :--- | :--- | :---: |
| **Gate 1** | Per-Stock Completeness | $\ge 98.5\%$ Master Calendar | Min: 100.00%, Max: 100.00% (0 missing) | **PASS** |
| **Gate 2** | Primary Key Uniqueness | Zero duplicate (Date, Symbol) | Exactly 0 duplicates | **PASS** |
| **Gate 3** | OHLC Price/Vol Validity | Valid OHLC relationships & Vol $\ge 0$ | 0 raw violations, 0 adj violations | **PASS** |
| **Gate 4** | Unexplained Split Jumps | Zero jumps $> 35\%$ on adj price | 0 jumps $> 35\%$ (5 verified macro moves $>15\%$) | **PASS** |
| **Gate 5** | Macro Series Alignment | NIFTY complete, VIX imputed | 0 NIFTY missing, 12 VIX gaps imputed with flag | **PASS** |
| **Gate 6** | Embargo & Purge Buffers | Exact 5 sessions purged between splits | Purge 1: 5 sessions, Purge 2: 5 sessions, Overlaps: 0 | **PASS** |
| **Gate 7** | Target Distribution Health | Binary 40–60%, 3-Class each $\ge 15\%$ | Binary UP: 54.10%, 3-Class Min: 25.69% | **PASS** |

---

## 8. Final Classification

```
================================================================================
FINAL VERDICT: DATASET ACQUISITION PASSED WITH EXCLUSIONS
================================================================================
```

### Justification for Exclusion Status:
1. `TATAMOTORS.NS` was excluded due to an unrecoverable Yahoo Finance HTTP 404 error and replaced with the pre-approved Automobile sector fallback `MARUTI.NS`.
2. All 10 final stocks (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `MARUTI.NS`, `SUNPHARMA.NS`, `LT.NS`) rigorously passed every 2013 liquidity check, corporate action validation, and all 7 data quality gates.
3. The resulting multi-stock panel dataset is fully validated, leakage-free, and approval-ready for subsequent modeling tasks.

---

## 9. Artifact and File Manifest

All generated code, raw downloads, intermediate audits, and processed panel datasets are stored under:
`backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/`

- **Acquisition Code:**
  - `acquire_data.py`: Initial download script for provisional cohort and macro series.
  - `acquire_maruti.py`: Automobile fallback acquisition script.
  - `process_corporate_actions.py`: Proportional OHLC and split-adjusted volume calculator.
  - `verify_cohort.py`: 2013 pre-sample liquidity and NIFTY 50 membership auditor.
  - `execute_quality_gates.py`: Implementation and automated verification of all 7 quality gates.
  - `construct_panel_dataset.py`: Panel builder, indicator calculator, and purged chronological partitioner.
- **Raw Data (`raw/`):**
  - `raw_stock_data.csv`: Combined raw data for 10 stocks (27,180 rows).
  - `raw_macro_data.csv`: Combined raw data for `^NSEI` and `^INDIAVIX` (5,406 rows).
  - `raw_splits.csv`: 12 verified split/bonus corporate actions.
  - `raw_dividends.csv`: 178 dividend events.
  - `acquisition_log.json`: Structured event and diagnostic acquisition log.
- **Processed Datasets & Audits (`processed/`):**
  - `multistock_panel_dataset.csv`: Final 10-stock panel dataset (24,530 rows $\times$ 51 columns).
  - `adjusted_stock_data.csv`: Adjusted OHLCV dataset with $k_t$ and $S_t$.
  - `split_processing_summary.csv`: Multipliers summary per stock.
  - `cohort_verification_report.csv`: 2013 liquidity statistics and NIFTY 50 membership verification.
  - `quality_gate_audit.csv`: Automated audit output for all 7 quality gates.
  - `missing_sessions_per_symbol.csv`: Detailed session coverage log per stock.
  - `macro_gaps_audit.csv`: Log of the 12 imputed India VIX trading sessions.
  - `target_distribution_by_split.csv`: Target balance metrics across Train, Purge 1, Val, Purge 2, and Test splits.
  - `panel_summary_metrics.json`: High-level panel metadata and column dictionary.
