# Task 12.9 — Multi-Stock ML Experimental Design & Protocol Lock

**Date:** 2026-12-01  
**Output Directory:** `backend/ml/technical_agent/experiments/task12_9_experimental_protocol/`  
**Prerequisite Audit:** Task 12.8.3 (`INDEPENDENT AUDIT PASSED WITH ISSUES`)  
**Status:** **PROTOCOL READY FOR REVIEW**

---

## 1. Executive Summary & Purpose

This document locks the complete scientific, preprocessing, validation, selection, and evaluation protocol for the upcoming multi-stock Technical Agent ML experiments (**Task 12.10**). No models were trained, no scalers were fitted, no hyperparameters were tuned, and no predictions or test metrics were generated in this task.

### Core Protocol Decisions
1. **Primary Feature Set Audit Discrepancy Resolved (`16` vs. `17`):** Inspecting `feature_whitelist.json`, `feature_manifest.csv`, `model_features_X.csv`, and `feature_semantic_audit.csv` confirms that removing the **16** unnormalised level features flagged by **AUD-01** leaves **17** columns. However, only **16** of those 17 are verified scale-normalised ratio/return/oscillator/volatility features; the 17th column (`Macro_Imputed_Flag`) is a sparse binary data-quality missingness flag (`0.058%` positive in `TRAIN`, `2.49%` in `VAL`, `0.27%` in `TEST` per **AUD-05**). Rather than forcing the count to 17, **Experiment A (Primary)** locks the **16 confirmed scale-normalised predictive features**, while treating `Macro_Imputed_Flag` as diagnostic metadata.
2. **Controlled Diagnostic Ablation (`Experiment B`):** Compares the primary **16-feature** model against the **33-feature** full set (including the 16 unnormalised level features and `Macro_Imputed_Flag`) strictly as a secondary diagnostic experiment to quantify `Symbol` fingerprinting and `TRAIN`-to-`TEST` level drift. Experiment B cannot override Experiment A.
3. **Single-Champion Test Isolation (Task 12.6 Correction):** Corrects Task 12.6's batch test evaluation of all 4 models by enforcing purged 3-fold expanding walk-forward selection strictly within `TRAIN` + `VAL`, freezing **exactly one champion model per target**, and evaluating only that champion alongside pre-registered baselines on `TEST`.

---

## 2. Primary Feature Set & Controlled Ablation (Steps 1–2)

### 2.1 Primary Feature Set (`16` Confirmed Scale-Normalised Features)
Locked in [primary_feature_set.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_experimental_protocol/primary_feature_set.json) and reviewed individually in [primary_feature_set_review.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_experimental_protocol/primary_feature_set_review.csv):

| Group | Locked Primary Features (`16`) | Normalisation / Stationarity Class |
| :--- | :--- | :--- |
| **Returns & Intraday** | `Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range` | Scale-normalised & stationary |
| **Trend Ratios** | `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50` | Scale-normalised dimensionless ratios |
| **Momentum Oscillators** | `RSI_14`, `BB_PctB` | Approximately normalised bounded / $t$-ratio |
| **Volatility & Volume Ratios** | `ATR_Pct_14`, `BB_Width`, `Vol_20D`, `Volume_Ratio_20` | Scale-normalised dimensionless ratios |
| **Causal Macro Drivers** | `Nifty50_Return`, `IndiaVIX_Daily_Change`, `IndiaVIX_Close` | Stationary returns/changes + point volatility level (regime-sensitive) |

### 2.2 Excluded Features (`17` of `33`)
- **16 Unnormalised Level Features (AUD-01):** `Adj_Open`, `Adj_High`, `Adj_Low`, `Adj_Close`, `Adj_Volume`, `SMA_10`, `SMA_20`, `SMA_50`, `MACD_Line`, `MACD_Signal`, `MACD_Hist`, `ATR_14`, `BB_Upper`, `BB_Lower`, `Volume_SMA_20`, `Nifty50_Close`. Excluded from Experiment A due to **31.80x–36.53x** cross-stock scale ratios (enabling indirect `Symbol` fingerprinting) and **~2x** `TRAIN`-to-`TEST` upward drift.
- **1 Sparse Quality Flag (AUD-05):** `Macro_Imputed_Flag` excluded from primary predictive inputs and reserved for diagnostic auditability.

---

## 3. Dataset, Targets & Chronological Split Controls (Steps 3–4)

Verified directly from `task12_8_2_remediation/metadata.csv` and `targets_y.csv`:
- **Panel Scope:** `24,530` rows (`10` stocks $\times$ `2,453` master trading dates, `2014-01-02` to `2023-12-29`), `0` nulls, `0` infinities.
- **Primary Target:** `Target_5D` — $1$ if 5-trading-day forward adjusted return $> 0$, else $0$.
- **Secondary Target:** `Target_3Class` / `Target_3Class_Num` (`0=DOWN`, `1=NEUTRAL`, `2=UP`) using causal time-$t$ threshold $\theta_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$.

| Partition | Rows | Master Dates | Exact Date Range | `Target_5D` UP % | `Target_3Class` (D / N / U %) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `TRAIN` | 17,120 | 1,712 | `2014-01-02` to `2020-12-31` | 53.83% | 25.59 / 41.80 / 32.61 |
| `PURGE_1` | 50 | 5 | `2021-01-01` to `2021-01-07` | 82.00% | 14.00 / 18.00 / 68.00 |
| `VAL` | 3,620 | 362 | `2021-01-08` to `2022-06-24` | 51.93% | 27.46 / 39.81 / 32.73 |
| `PURGE_2` | 50 | 5 | `2022-06-27` to `2022-07-01` | 70.00% | 12.00 / 40.00 / 48.00 |
| `TEST` | 3,690 | 369 | `2022-07-04` to `2023-12-29` | 56.91% | 24.66 / 39.24 / 36.10 |

All stocks share the identical `Split` per date, random splitting is prohibited, both 5-session purge buffers remain excluded, and all scalers/thresholds fit strictly on training slices.

---

## 4. Baselines, Models, Metrics & Selection Protocol (Steps 5–11)

Full specifications are locked in [baseline_definitions.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_experimental_protocol/baseline_definitions.md) and [model_selection_protocol.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_9_experimental_protocol/model_selection_protocol.md):

- **Pre-ML Baselines:**
  - *Binary (`Target_5D`):* `B_5D_Majority`, `B_5D_AlwaysUP`, `B_5D_Prev1D_Mom` ($\text{Daily\_Return}_t > 0$), `B_5D_Past5D_Mom` (causal trailing 5-session log return $> 0$, seeded from 2013 for `TRAIN` days `0..3`).
  - *3-Class (`Target_3Class`):* `B_3C_Majority`, `B_3C_DetMomentum` (causal 5D trailing return vs. $\pm 0.5 \cdot \text{Vol\_20D}_t \cdot \sqrt{5}$), `B_3C_ClassFreq` (`seed=42` `TRAIN` prior).
- **Model Tournament (`5` Families):**
  1. `LogisticRegression` (`StandardScaler` fitted train-only inside `Pipeline`)
  2. `RandomForestClassifier` (shallow depth & leaf constraints)
  3. `ExtraTreesClassifier` (variance-reducing randomized splits)
  4. `HistGradientBoostingClassifier` (shallow regularized native histogram GBDT)
  5. `LGBMClassifier` (`lightgbm 4.7.0`, strictly bounded depth/leaves/L2)
- **Locked Selection Metrics & Multi-Stock Reporting:**
  - *Binary Primary Selection Metric:* Mean Purged Walk-Forward **Balanced Accuracy** (tie-breakers: `ROC-AUC` $\rightarrow$ `VAL` cross-stock mean Balanced Accuracy $\rightarrow$ lower WF std $\rightarrow$ simpler model). Also logs Accuracy, Precision, Recall, F1, Confusion Matrix, UP/DOWN distributions.
  - *3-Class Primary Selection Metric:* Mean Purged Walk-Forward **Macro F1** (tie-breakers: `Balanced Accuracy` $\rightarrow$ `VAL` cross-stock mean Macro F1 $\rightarrow$ lower WF std $\rightarrow$ simpler model). Also logs Accuracy, Balanced Accuracy, per-class P/R/F1, Weighted F1, Confusion Matrix, class distributions.
  - *Multi-Stock & Regime Breakdown:* Pooled metrics + all **10 individual stocks** (`Mean`, `Median`, `Std`, `IQR`, `Min`, `Max`, stock win-rate vs. baseline) + chronological fold breakdown + **causal `TRAIN`-tercile `IndiaVIX_Close` volatility regimes**.
- **Purged Expanding Walk-Forward CV & Test Isolation:**
  - `WF-Fold 1`: Train `0..855` $\rightarrow$ Purge `856..860` $\rightarrow$ Eval `861..1285`
  - `WF-Fold 2`: Train `0..1285` $\rightarrow$ Purge `1286..1290` $\rightarrow$ Eval `1291..1711`
  - `WF-Fold 3`: `TRAIN` (`0..1711`) $\rightarrow$ `PURGE_1` (`1712..1716`) $\rightarrow$ `VAL` (`1717..2078`)
  - **One-Shot `TEST` Rule:** Freeze exactly 1 champion per target on `TRAIN`, serialize, and run single-shot `TEST` evaluation alongside the 7 fixed baselines. No post-test tuning or model switching allowed.

---

## 5. Cohort Limitations & Unresolved Decisions / Assumptions (Step 12 + Final Gate)

### Unresolved Decisions / Assumptions for User Review Before Task 12.10
1. **Primary Feature Count Choice (`16` vs. `17`):** We excluded `Macro_Imputed_Flag` from Experiment A (`16` features) per AUD-05 rather than forcing `17` features. Confirm whether you approve locking `16` features for Experiment A (recommended) or prefer keeping `Macro_Imputed_Flag` inside Experiment A.
2. **Final Champion Fit Window (`TRAIN`-only vs. `TRAIN+VAL`):** This protocol locks fitting the frozen champion on `TRAIN` (`17,120` rows, `2014–2020`) rather than refitting on `TRAIN + PURGE_1 + VAL` (`2014–2022`), preserving clean `VAL` vs. `TEST` out-of-sample comparability and `PURGE_2` isolation. Confirm if `TRAIN`-only refit is approved.
3. **Class Imbalance Weighting Policy:** `Target_5D` is mildly imbalanced (`53.83%` UP in `TRAIN`), while `Target_3Class` is moderately imbalanced (`25.59% / 41.80% / 32.61%`). Testing `class_weight='balanced'` vs. default unweighted inside WF-CV (governed by `Balanced Accuracy` / `Macro F1`) is included as a pre-registered option; confirm approval.
4. **Cohort Generalization Boundary:** All results remain strictly scoped to a static 10-stock large-cap Indian equity cohort (`₹10 Cr` turnover verified; 2013 Top-50 exchange ranking **UNVERIFIED**; Jan 1, 2014 NIFTY 50 membership **ASSUMED**; `MARUTI.NS` fallback for `TATAMOTORS.NS`), carrying survivorship selection caveats and non-generalizability to broader NSE stocks.

---

## 6. Deliverable Manifest & Task 12.10 Readiness

All 7 Task 12.9 deliverables in `backend/ml/technical_agent/experiments/task12_9_experimental_protocol/`:
1. `task12_9_protocol_report.md` (this master protocol report)
2. `primary_feature_set.json` (`16` primary features + `33` secondary ablation list)
3. `primary_feature_set_review.csv` (full audit review of all `33` features)
4. `model_selection_protocol.md` (ablation, models, metrics, walk-forward CV, multi-stock & test rules)
5. `baseline_definitions.md` (4 binary + 3 three-class causal baselines)
6. `task12_10_training_specification.md` (implementation blueprint, STOP/FAIL guards, output manifest)
7. `protocol_validation_checklist.csv` (step-by-step verification checklist)

```
PROTOCOL READY FOR REVIEW
```
