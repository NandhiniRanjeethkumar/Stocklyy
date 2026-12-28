# Task 12.9.1 — Final Experimental Protocol Corrections and Lock Report

**Date:** 2026-12-01  
**Protocol Version:** v2.0 (Final Locked)  
**Directory:** `backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation/`  
**Verdict:** **FINAL PROTOCOL APPROVED FOR TRAINING**

---

## 1. Executive Summary

Task 12.9.1 resolved all seven methodological and technical protocol corrections identified after reviewing Task 12.9, creating a clean versioned specification directory without modifying Task 12.8.x data/audits or overwriting original Task 12.9 artifacts. Zero models were trained, zero scalers were fitted, zero tuning occurred, and `TEST` was untouched.

### Summary of Corrections Applied
1. **Corrected Primary Feature Set (`15` Features, Issue 1):** Removed `IndiaVIX_Close` (absolute volatility-index level showing `17.52` `TRAIN` $\rightarrow$ `19.10` `VAL` $\rightarrow$ `14.06` `TEST` regime drift) from Group A and isolated it inside **Group B — Macro Context Ablation (`16` features)**. Retained **15** verified ratio, return, first-difference, oscillator, and relative-volatility features in **Group A**, retained the **33-feature** set as **Group C (Diagnostic Ablation)**, and kept `Macro_Imputed_Flag` as diagnostic metadata only.
2. **Rigorous Feature & Stationarity Classification (Issue 2):** Documented in [feature_group_review.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation/feature_group_review.csv) that formal stationarity tests (ADF/KPSS) were not run, avoiding false claims of "established stationarity." Volatility metrics (`Price_Range`, `ATR_Pct_14`, `BB_Width`, `Vol_20D`) and `IndiaVIX_Daily_Change` (`std` `1.21` in `TRAIN` vs. `0.60` in `TEST`) are explicitly classified as `UNKNOWN / REGIME-DEPENDENT` or `MERELY_EXPECTED` rather than proven stationary.
3. **Exact Verified Walk-Forward Fold Boundaries (Issue 3):** Verified all 3 expanding folds and 5-session embargoes directly against `metadata.csv` in [walk_forward_fold_definitions.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation/walk_forward_fold_definitions.csv). Confirmed all 10 stocks share identical dates and zero 5-day forward-label intervals overlap across fold boundaries.
4. **Explicit Single Final Model-Fitting Rule (Issue 4):** Resolved potential ambiguity by locking **strict `TRAIN`-only final fitting** (`17,120` rows, `2014-01-02`..`2020-12-31`) and rejecting `TRAIN+VAL` refitting, preserving exact `VAL`-to-`TEST` comparability and a 367-session (`VAL` + `PURGE_2`) temporal isolation gap at the documented trade-off of excluding 362 `VAL` dates from final weights.
5. **Baseline Audit & Clarifications (Issue 5):** Audited all 7 baselines in [baseline_protocol_audit.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation/baseline_protocol_audit.md), confirming zero future leakage and locking Clarifications **C-01** (`^NSEI`-calendar-aligned 2013 seeding for `Past5D_Mom` on `2014-01-02`..`2014-01-07`) and **C-02** (per-slice deterministic RNG seeds & train-only priors for `B_3C_ClassFreq`).
6. **Strict `TEST` Isolation (Issue 6):** Locked `TEST` evaluation (`2022-07-04`..`2023-12-29`, `3,690` rows) exclusively to **exactly 2 ML models** (`1` frozen Group A Binary champion + `1` frozen Group A 3-Class champion) plus the **7 fixed non-ML baselines**. Group B (`16`) and Group C (`33`) run strictly on `TRAIN` + Walk-Forward `VAL`.
7. **Updated Task 12.10 Blueprint (Issue 7):** Published complete updated specification in [task12_10_final_training_specification.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation/task12_10_final_training_specification.md).

---

## 2. Verified Feature Groups Overview

| Feature Group | Count | Included Features | Primary Role | Permitted on `TEST`? |
| :--- | :---: | :--- | :--- | :---: |
| **Group A (Primary)** | **15** | `Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50`, `RSI_14`, `ATR_Pct_14`, `BB_Width`, `BB_PctB`, `Vol_20D`, `Volume_Ratio_20`, `Nifty50_Return`, `IndiaVIX_Daily_Change` | Primary multi-stock pooled ML modeling | **YES (2 frozen champions only)** |
| **Group B (Macro Context)** | **16** | Group A (`15`) + `IndiaVIX_Close` | Controlled ablation testing absolute VIX level value on WF-`VAL` | **NO** |
| **Group C (Full Diagnostic)** | **33** | Group B (`16`) + `16` unnormalised levels + `Macro_Imputed_Flag` | Secondary diagnostic quantifying `Symbol` fingerprinting & drift on WF-`VAL` | **NO** |

---

## 3. Verified Walk-Forward Folds & Official Splits

| Partition / Fold | Train Dates / Rows | Purge Dates (5 Sessions) | Evaluation Dates / Rows | Label Overlap |
| :--- | :--- | :--- | :--- | :---: |
| **WF-Fold 1** | `2014-01-02`..`2017-07-07` (`856`d / `8,560`r) | `2017-07-10`..`2017-07-14` (`5`d / `50`r) | `2017-07-17`..`2019-04-08` (`425`d / `4,250`r) | **ZERO** |
| **WF-Fold 2** | `2014-01-02`..`2019-04-08` (`1,286`d / `12,860`r) | `2019-04-09`..`2019-04-15` (`5`d / `50`r) | `2019-04-16`..`2020-12-31` (`421`d / `4,210`r) | **ZERO** |
| **WF-Fold 3 (`VAL`)** | `2014-01-02`..`2020-12-31` (`1,712`d / `17,120`r) | `2021-01-01`..`2021-01-07` (`PURGE_1`, `5`d) | `2021-01-08`..`2022-06-24` (`VAL`, `362`d / `3,620`r) | **ZERO** |
| **Held-Out `TEST`** | Frozen `TRAIN` fit (`1,712`d / `17,120`r) | `2022-06-27`..`2022-07-01` (`PURGE_2`, `5`d) | `2022-07-04`..`2023-12-29` (`TEST`, `369`d / `3,690`r) | **ZERO** |

---

## 4. Documented Limitations & Structural Caveats (Non-Blocking)

While all protocol ambiguities and leakage risks are fully resolved, the following known domain/data limitations remain documented for Task 12.10 interpretation:
1. **`IndiaVIX_Daily_Change` Variance Scaling:** Computed as point difference (`VIX_t - VIX_{t-1}`) rather than percentage change; its standard deviation halves from `TRAIN`/`VAL` (`1.21`/`1.19`) to `TEST` (`0.60`), and formal unit-root stationarity tests were not performed.
2. **Stationarity Status:** None of the 15 Group A features have formally tested ADF/KPSS stationarity; return/volatility features experience empirical regime shifts (`Vol_20D` `1.62%` $\rightarrow$ `1.15%`).
3. **Regime Imbalance in `TEST`:** Freezing `IndiaVIX_Close` tercile cutoffs strictly on `TRAIN` (`2014–2020`) causes `TEST` (`2022–2023`, mean VIX `14.06`) to concentrate heavily in the `LOW_VIX` regime.
4. **Cohort Scope & Survivorship:** Results apply exclusively to this static 10-stock large-cap Indian equity panel (`₹10 Cr` turnover verified; 2013 Top-50 rank **UNVERIFIED**; Jan 1, 2014 NIFTY 50 membership **ASSUMED**; `MARUTI.NS` fallback for `TATAMOTORS.NS`).

---

## 5. Deliverable Manifest (`task12_9_1_protocol_finalisation/`)

1. `task12_9_1_final_protocol_report.md`
2. `primary_feature_set.json`
3. `macro_context_feature_set.json`
4. `full_feature_ablation_set.json`
5. `feature_group_review.csv`
6. `walk_forward_fold_definitions.csv`
7. `baseline_protocol_audit.md`
8. `final_model_selection_protocol.md`
9. `task12_10_final_training_specification.md`
10. `protocol_final_validation.csv`

---

```
FINAL PROTOCOL APPROVED FOR TRAINING
```
