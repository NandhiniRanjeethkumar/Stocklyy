# Task 12.8.3 — Independent Read-Only Audit of Task 12.8.2 Remediation

**Auditor:** Technical ML Agent (Independent Read-Only Audit)  
**Date:** 2026-12-01  
**Audited Directory:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation/`  
**Audit Output Directory:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_3_independent_audit/`  
**Verdict:** **INDEPENDENT AUDIT PASSED WITH ISSUES**

---

## 1. Executive Summary

This independent, strictly read-only audit inspected every deliverable from Task 12.8.2 (`feature_whitelist.json`, `feature_manifest.csv`, `feature_safe_panel_dataset.csv`, `model_features_X.csv`, `targets_y.csv`, `metadata.csv`, `safe_macro_preprocessing.py`, `validate_leakage_prevention.py`, `corrected_cohort_verification_notes.md`, and `corrected_reporting_notes.md`) alongside the upstream Task 12.8 acquisition/panel scripts (`construct_panel_dataset.py`, `process_corporate_actions.py`, `adjusted_stock_data.csv`, `raw_macro_data.csv`, `multistock_panel_dataset.csv`).

### Bottom Line
- **Future-Target Leakage:** **NONE DETECTED.** All 33 approved features in `model_features_X.csv` were independently recomputed from `adjusted_stock_data.csv` and `raw_macro_data.csv` with a maximum absolute numerical discrepancy of **`0.00e+00`**. All 33 features are strictly causal at time $t$ or earlier, have zero future-bar shifts, zero cross-stock leakage, zero nulls, zero infinities, and near-zero correlation with `Forward_Return_5D` (`max |r| = 0.05815`).
- **Original Data & Remediation Integrity:** **VERIFIED.** Original SHA-256 checksums match identically across all 4 upstream files; all 5 panel/remediation matrices reconcile to exact `(24,530)` row-for-row alignment; `Forward_Close_5D`, `Forward_Return_5D`, `Threshold_5D`, raw OHLCV, targets, and metadata are completely excluded from `model_features_X.csv`.
- **Issues Identified:** The audit identified **2 MEDIUM** and **3 LOW** issues that do not represent future-target leakage but materially impact downstream pooled multi-stock model design and validation rigor:
  1. **AUD-01 (MEDIUM):** 16 of the 33 approved features are unnormalized rupee/volume/index levels with **31.8x–36.5x cross-stock scale differences** (indirect `Symbol` fingerprinting risk) and **~2x Train-to-Test level drift** (tree extrapolation failure risk), plus ex-post dividend scaling in `Adj_Close`.
  2. **AUD-02 (MEDIUM):** `validate_leakage_prevention.py` contains structural blind spots (does not verify row-by-row values of `model_features_X.csv`/`targets_y.csv`/`metadata.csv` or `np.isfinite()`, trusts whitelist column semantics blindly, omits purge-gap re-verification, and its AST check misses `shift(-k)` / backward `interpolate()`).
  3. **AUD-03 to AUD-05 (LOW):** Minor manifest wording gaps on `Adj_Close`/`Adj_Volume` ex-post scaling, pre-window Dec 2013 boundary edge case in `safe_macro_preprocessing.py`, and near-zero Train variance in `Macro_Imputed_Flag`.

---

## 2. Audit Methodology & Independent Checks Executed

Rather than trusting `validation_results.csv`, we wrote an independent audit script ([run_independent_audit.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_3_independent_audit/run_independent_audit.py)) and ran direct Python verification commands inspecting:
1. Full recomputation of all 33 features directly from `adjusted_stock_data.csv` and `raw_macro_data.csv` using `safe_macro_preprocessing.py`.
2. Numerical finite checks (`np.isnan`, `np.isinf`), dtype checks, exact row-by-row `.equals()` / `np.allclose()` comparisons across all 5 tabular artifacts.
3. Linear correlations of every feature against `Forward_Return_5D` and `Target_5D`.
4. Cross-symbol mean ratios (`max_symbol_mean / min_symbol_mean`) and `TRAIN` vs. `TEST` mean shifts for all 33 features.
5. SHA-256 hash verification of original raw/processed datasets and newly generated remediation files.
6. Line-by-line code review of `safe_macro_preprocessing.py` and `validate_leakage_prevention.py`.

---

## 3. Detailed Audit Findings (Audits 1–8)

### Audit 1 — Actual Feature Whitelist (`feature_whitelist.json`)
- **Result:** **PASSED WITH ISSUES (MEDIUM — AUD-01, LOW — AUD-05)**
- **Numerical Verification:**
  - Exact count: **33** unique features.
  - All 33 features match independent recomputation from time-$t$ trailing windows (`max_abs_diff = 0.00e+00`).
  - Maximum absolute Pearson correlation with `Forward_Return_5D`: `0.05815` (`IndiaVIX_Close`), `0.05518` (`ATR_Pct_14`), `0.04874` (`Close_to_SMA_50`). Maximum with `Target_5D`: `0.04237` (`Close_to_SMA_50`). Confirms zero direct or indirect target encoding.
  - Zero cross-stock leakage: all stock-specific rolling/EWM indicators are grouped strictly by `Symbol` in `construct_panel_dataset.py:54`.
- **Issue Found (AUD-01, MEDIUM — Non-Stationarity, Indirect Symbol Fingerprinting & Ex-Post Dividend Scaling):**
  - 16 features are unnormalized price, rupee-unit, or volume levels: `Adj_Open`, `Adj_High`, `Adj_Low`, `Adj_Close`, `Adj_Volume`, `SMA_10`, `SMA_20`, `SMA_50`, `BB_Upper`, `BB_Lower`, `Volume_SMA_20`, `ATR_14`, `MACD_Line`, `MACD_Signal`, `MACD_Hist`, and `Nifty50_Close`.
  - Observed cross-symbol scale disparities:
    - `Adj_Close`: symbol means range from **₹191.76** (`ITC.NS` / lowest) to **₹6,098.50** (`MARUTI.NS` / highest) — **31.80x ratio**.
    - `SMA_50`: **₹189.25** to **₹6,014.04** (**31.78x ratio**).
    - `ATR_14`: **₹4.05** to **₹139.67** (**34.47x ratio**).
    - `MACD_Line`: **0.7170** to **24.1746** (**33.71x ratio**).
    - `Adj_Volume`: **716,643** to **26,180,376** (**36.53x ratio**).
  - Observed `TRAIN` (`2014–2020`) vs. `TEST` (`2022–2023`) covariate drift:
    - `Adj_Close` mean jumps from **₹1,089.92** (`TRAIN`) to **₹2,196.22** (`TEST`).
    - `Nifty50_Close` mean jumps from **9,532.94** (`TRAIN`) to **18,467.43** (`TEST`).
    - `Adj_Volume` drops from **13.39M** (`TRAIN`) to **7.99M** (`TEST`).
  - Furthermore, Yahoo Finance's `Adj_Close` incorporates cumulative ex-post dividend scaling (`k_t`) from 2014–2024, meaning absolute rupee levels in 2014 depend subtly on subsequent dividends, whereas the **17 dimensionless ratio/return features** (`Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `Close_to_SMA_10/20/50`, `RSI_14`, `ATR_Pct_14`, `BB_Width`, `BB_PctB`, `Vol_20D`, `Volume_Ratio_20`, `Nifty50_Return`, `IndiaVIX_Close`, `IndiaVIX_Daily_Change`) exhibit tight cross-stock parity (`1.01x–1.74x` ratios) and temporal stationarity.
- **Minor Issue (AUD-05, LOW):** `Macro_Imputed_Flag` has `0.0006` mean in `TRAIN` (1 date out of 1,712), `0.0249` in `VAL` (9 of 362), and `0.0027` in `TEST` (1 of 369) — near-zero variance data-quality indicator rather than an economic signal.
- *Full per-feature table:* [feature_semantic_audit.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_3_independent_audit/feature_semantic_audit.csv) (33 rows).

### Audit 2 — Feature Manifest (`feature_manifest.csv`)
- **Result:** **PASSED WITH ISSUES (LOW — AUD-03)**
- **Verification:**
  - Exact count: **51** entries (matching all 51 columns of `multistock_panel_dataset.csv` 1-to-1).
  - Exact split: **33** marked `TRUE` (matching `feature_whitelist.json["approved_features"]` in exact order) and **18** marked `FALSE`.
  - Explicitly verified `FALSE`: `Forward_Close_5D`, `Forward_Return_5D`, `Target_5D`, `Target_3Class`, `Target_3Class_Num`, `Date`, `Symbol`, `Split`, `Threshold_5D`, `Open`, `High`, `Low`, `Close`, `Volume`, `Adjustment_Factor_k`, `Split_Factor_S`, `Dividends`, `Stock Splits`.
- **Issue Found (AUD-03, LOW):** Rows `Adj_Close` and `Adj_Volume` describe data availability as `"time t (adjusted close series)"` and `"time t (split-adjusted share volume)"` without explicitly echoing the ex-post scaling caveat (`k_t` includes dividends through 2024; `S_t` multiplies by future split ratios), even though `Adj_Open`/`Adj_High`/`Adj_Low` include `"(note back-adjustment scaling)"`.

### Audit 3 — Actual Feature Matrices (`model_features_X.csv` & `feature_safe_panel_dataset.csv`)
- **Result:** **PASSED (NO ISSUES)**
- **Verification:**
  - `model_features_X.csv`: Exact shape **`(24530, 33)`**, column order identical to `feature_whitelist.json["approved_features"]`, all 33 columns numeric, **0 nulls**, **0 `inf`/`-inf`**, max absolute discrepancy vs. `orig[approved_features]` = **`0.0`**.
  - `feature_safe_panel_dataset.csv`: Exact shape **`(24530, 39)`** (3 metadata + 33 features + 3 targets), **0 nulls**, zero forbidden (`Forward_*`) or excluded auxiliary columns, exact `.equals()` / `0.0` diff match vs. `multistock_panel_dataset.csv`.

### Audit 4 — Targets and Metadata Separation (`targets_y.csv` & `metadata.csv`)
- **Result:** **PASSED (NO ISSUES)**
- **Verification:**
  - `targets_y.csv`: Exact shape **`(24530, 3)`** (`Target_5D`, `Target_3Class`, `Target_3Class_Num`), **0 nulls**, `.equals(orig[targets]) == True`.
    - `Target_5D` unique values: `[0.0, 1.0]`, 100% match against `(Forward_Return_5D > 0).astype(float)`.
    - `Target_3Class` unique values: `['DOWN', 'NEUTRAL', 'UP']`, 100% consistent with `Target_3Class_Num` (`{DOWN: 0, NEUTRAL: 1, UP: 2}`).
  - `metadata.csv`: Exact shape **`(24530, 3)`** (`Date`, `Symbol`, `Split`), **0 nulls**, `.equals(orig[metadata]) == True`.
  - Partition boundaries & 5-session embargoes independently re-verified:
    - `TRAIN`: `17,120` rows, `1,712` dates (`2014-01-02` to `2020-12-31`)
    - `PURGE_1`: `50` rows, `5` dates (`2021-01-01` to `2021-01-07`)
    - `VAL`: `3,620` rows, `362` dates (`2021-01-08` to `2022-06-24`)
    - `PURGE_2`: `50` rows, `5` dates (`2022-06-27` to `2022-07-01`)
    - `TEST`: `3,690` rows, `369` dates (`2022-07-04` to `2023-12-29`)
    - Every date maps to exactly 1 `Split` across all 10 symbols (`nunique == 1`).

### Audit 5 — Macro Preprocessing (`safe_macro_preprocessing.py`)
- **Result:** **PASSED WITH ISSUES (LOW — AUD-04)**
- **Verification:**
  - Zero `.bfill()`, `.backfill()`, backward `interpolate()`, or negative `shift(-k)` anywhere in the file.
  - Uses strictly causal `.ffill()` on chronologically sorted dates (`line 107`) after retaining pre-window 2013 VIX history.
  - Explicit `ValueError` guard if `obs_vix.loc[0, "IndiaVIX_Close"]` is null (`lines 113–117`), if consecutive missing count inside `[start_obs, end_obs]` exceeds `1` (`lines 91–95`), or if VIX imputation rate exceeds `0.005` (`lines 98–101`).
  - Observed VIX imputations on actual data: **12 / 2,453 = `0.4892%`** ($\le 0.50\%$), max consecutive gap = **1**, `Macro_Imputed_Flag == 1` accurately marks all 12 dates, and `IndiaVIX_Daily_Change` is cleanly `0.0` on imputed dates and `Close[t] - Close[t_prev]` on observed dates.
- **Minor Issue (AUD-04, LOW):** `_max_consecutive_true(obs_vix_missing)` inspects only `obs_mask` (`[start_obs, end_obs]`), so a multi-day gap spanning across `start_obs` from late December 2013 onto `2014-01-02` would register as consecutive gap length `1` inside `obs_mask`. (Did not affect this dataset because `2014-01-02` raw VIX was observed.)

### Audit 6 — Validation Logic (`validate_leakage_prevention.py`)
- **Result:** **PASSED WITH ISSUES (MEDIUM — AUD-02)**
- **Specific Logical Weaknesses Identified:**
  1. **Unverified Row Order & Values in Check 5 (`lines 122–133`):** Asserts `len == 24530`, column lists, and `X_df.isnull().sum().sum() == 0`, **without verifying row-by-row value alignment** of `model_features_X.csv`, `targets_y.csv`, and `metadata.csv` against `orig_panel` (scrambled rows in `model_features_X.csv` would pass!), and without checking `y_df`/`meta_df` nulls.
  2. **No `np.isfinite()` Check:** Infinite values (`inf` / `-inf`) pass `.isnull().sum() == 0`.
  3. **Semantic Blindness in Checks 2–3 (`lines 66–100`):** Accepts `feature_whitelist.json` on trust as long as names do not start with `"Forward_"` and are not in `targets`/`meta`. No correlation check (`|corr|`) or statistical sanity check is performed.
  4. **Incomplete AST Leakage Scan (`lines 40–53`):** `check_no_bfill_in_ast` detects `.bfill`, `.backfill`, and `fillna(method=...)`, **but misses** `shift(-1)` (future lookup), `interpolate(limit_direction="backward"/"both")`, or dynamic `getattr(..., "bfill")`.
  5. **No Direct Embargo Re-Verification:** Trusts `Split` values from `orig_panel` without independently verifying disjoint split dates and 5-session purge intervals.
  6. **Hardcoded Hash Subset (`lines 24–29`):** Verifies 4 combined CSVs via hardcoded hashes inside the script, skipping `raw_splits.csv`, `raw_dividends.csv`, `acquisition_log.json`, and individual `raw_*.csv` files.

### Audit 7 — Dataset Integrity and Reconciliation
- **Result:** **PASSED (NO ISSUES)**
- **Reconciliation & Checksums:**
  - `multistock_panel_dataset.csv`: `24,530 × 51`, SHA-256 `5b119e93a004576a4c057445fd558ca1c315eda109d521679dccd4c3199e5d4e` (**MATCHES** Task 12.8.2 record).
  - `raw_stock_data.csv`: SHA-256 `c8328b115c9a25577bf084c69c46a4fa8163651eb662cbe21d87913af4adf47a` (**MATCHES**).
  - `raw_macro_data.csv`: SHA-256 `355b2d541689a14ae9fae39c35b2f0dae18af1ffc09e19852c68687b1d493686` (**MATCHES**).
  - `adjusted_stock_data.csv`: SHA-256 `34f4a16c89b305534d2bbf410c72499219117a8cd89b8d48c8a10cb64a55eb51` (**MATCHES**).
  - `feature_safe_panel_dataset.csv`: `24,530 × 39`, SHA-256 `b762116b35d15ba75922f5ae4e9e3ed3a2d259e6aba8ec31d406e5cf6164ee4e` (exact match).
  - `model_features_X.csv`: `24,530 × 33`, SHA-256 `a02e069d049434da61c00f01ce1de9b079acbd3b3c49836fe1281a1a44f61f6a` (exact match).
  - `targets_y.csv`: `24,530 × 3`, SHA-256 `64dbbf2f411a00e1c07640fc71025cd1aac07cb79ca0f02afc49ff593289731e` (exact match).
  - `metadata.csv`: `24,530 × 3`, SHA-256 `3ff035350ceba765b84396106f3915d21aa86d2a8d0e253daec3c00acb1a7ea1` (exact match).
- *Full reconciliation CSV:* [dataset_reconciliation.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_3_independent_audit/dataset_reconciliation.csv).

### Audit 8 — Cohort Limitations
- **Result:** **PASSED (NO ISSUES)**
- Verified in `corrected_cohort_verification_notes.md` and `corrected_reporting_notes.md`:
  - ₹10 Crore median daily turnover operational rule: **VERIFIED** (all 10 stocks $\ge$ ₹88.25 Cr/day in 2013).
  - Exchange-wide 2013 Top-50 ranking: explicitly labeled **UNVERIFIED**.
  - Historical NIFTY 50 membership on 2014-01-01: explicitly labeled **ASSUMED**.
  - Sector-cap compliance ($\le 2$ per sector): **VERIFIED** against the actual 7-sector breakdown (`IT=2, Financials=2, FMCG=2, Energy=1, Auto=1 [MARUTI.NS], Pharma=1, Capital Goods=1`), and the `SUNPHARMA.NS` prose typo (`2 of max 2`) from Task 12.8.1 was explicitly corrected to `1 of max 2`.

---

## 4. Safety Verdict for Next Experimental Stage & Pre-Training Conditions

- **Is the dataset safe to use for the next experimental stage?**
  - **YES** regarding future-target leakage, row alignment, missingness, and split/embargo integrity.
- **Specific Conditions Required Before Training:**
  1. Load inputs strictly from `task12_8_2_remediation/model_features_X.csv` (or `feature_safe_panel_dataset.csv` + `feature_whitelist.json`), never directly from `processed/multistock_panel_dataset.csv`.
  2. Mitigate **AUD-01** in the Task 12.9 modeling protocol by either restricting pooled multi-stock models to the **17 stationary / normalized features** or running an explicit ablation against the unnormalized level features (`Adj_Close`, `SMA_*`, `BB_Upper/Lower`, `ATR_14`, `MACD_*`, `Adj_Volume`, `Volume_SMA_20`, `Nifty50_Close`) so stock identity memorization and 2x price-level drift do not invalidate out-of-sample tests.
  3. Frame all findings accurately as belonging to a **10-stock liquid NIFTY-50-domain-selected cohort** (`MARUTI.NS` fallback for `TATAMOTORS.NS`), not an audited exchange-wide Top-50 universe.

---

## 5. Deliverable Manifest

All Task 12.8.3 audit deliverables in `task12_8_3_independent_audit/`:
- `independent_audit_report.md`
- `independent_audit_results.csv`
- `feature_semantic_audit.csv`
- `dataset_reconciliation.csv`
- `issues_and_recommendations.md`
- `run_independent_audit.py` (read-only audit script used to compute and export verified tables)

---

## 6. Final Verdict

```
INDEPENDENT AUDIT PASSED WITH ISSUES
```
