# Task 12.10 — Multi-Stock Technical Agent ML Tournament Final Report

**Date:** 2026-12-01  
**Protocol Executed:** Task 12.9.1 (`FINAL PROTOCOL APPROVED FOR TRAINING`)  
**Output Directory:** `backend/ml/technical_agent/experiments/task12_10_multistock_training/`  
**Execution Status:** **TRAINING COMPLETED — RESULTS VALID**

---

## 1. Executive Summary

Task 12.10 executed the locked Task 12.9.1 multi-stock experimental protocol across **10 large-cap Indian equities** (`24,530` panel rows, `2014-01-02` to `2023-12-29`). All 12 preflight validation checks passed prior to training, all candidate models were evaluated across 3 purged expanding walk-forward folds inside `TRAIN` + `VAL`, **exactly 1 binary champion** (`LGBM_lr03_d3`) and **exactly 1 three-class champion** (`RF_d7_l25_bal`) from the 15-feature Group A primary set were frozen and refitted strictly on `TRAIN` (`17,120` rows), and the held-out `TEST` set (`3,690` rows, `2022-07-04`..`2023-12-29`) was evaluated in a single isolated pass alongside the 7 pre-registered non-ML baselines.

### Core Scientific Findings
1. **Binary Direction (`Target_5D`) Shows No Useful Generalizable Edge Over Baselines:**
   - The frozen Group A binary champion (`LGBM_lr03_d3`) achieved `VAL` `Balanced Accuracy = 51.15%` (`ROC-AUC = 0.5152`), **but dropped to `Balanced Accuracy = 49.15%` (`Accuracy = 53.96%`, `ROC-AUC = 0.5098`) on `TEST`**, underperforming both `B_5D_AlwaysUP` / `B_5D_Majority` (`Balanced Accuracy = 50.00%`, `Accuracy = 56.91%`) and `B_5D_Past5D_Mom` (`Balanced Accuracy = 50.41%`).
   - Across the 10 individual stocks on `TEST`, `LGBM_lr03_d3` beat `Always-UP` (`50.00%`) on only **`4 / 10` stocks** (mean `Balanced Accuracy = 49.46%`, range `42.37%`–`55.81%`).
2. **Three-Class Volatility-Adjusted (`Target_3Class`) Beats Baselines on `Macro F1` / `Balanced Accuracy`, With Severe Regime Drift:**
   - The frozen Group A 3-class champion (`RF_d7_l25_bal`) outperformed all 3 non-ML baselines on `TEST` for both **`Macro F1` (`0.3355` vs. best baseline `0.3249`, `+0.0106`)** and **`Balanced Accuracy` (`37.55%` vs. `33.33%`, `+4.22 pp`)**, winning against `B_3C_Majority` on **`10 / 10` stocks** and `B_3C_DetMomentum` on **`8 / 10` stocks**.
   - **Practical Caveat:** Overall `Accuracy` (`34.93%`) trailed `B_3C_Majority` (`39.24%`), the `Macro F1` margin over random stratified priors (`B_3C_ClassFreq` `0.3249`) is only **`+0.0106`**, and `NEUTRAL` recall collapsed from `46.98%` in `VAL` to **`14.36%`** in `TEST` due to volatility regime compression (`Vol_20D` `1.62%` $\rightarrow$ `1.15%`).
3. **Validation-Only Ablations Confirm AUD-01 Risk:**
   - Adding `IndiaVIX_Close` (Group B, `16` features) gave tiny walk-forward gains (`+0.3–0.4 pp` on `VAL`).
   - Adding the 16 unnormalised price/rupee/volume/index level features (Group C, `33` features) **degraded** 3-class walk-forward `Macro F1` (`0.3725` $\rightarrow$ `0.3529`), empirically validating **AUD-01**'s warning against level drift and symbol memorization.

---

## 2. Phase 1 — Preflight & Protocol Compliance

All **12 / 12** preflight checks passed (`preflight_validation.csv`, `preflight_validation_report.md`):
- Input SHA-256 checksums matched Task 12.8.3 records identically (`0` tampering).
- Exact matrix dimensions verified: `X=(24530, 33)`, `y=(24530, 3)`, `meta=(24530, 3)`, `0` nulls, `0` infinities.
- Exact partition alignment verified across all 10 equities: `TRAIN` (`17,120` rows, `2014-01-02`..`2020-12-31`), `PURGE_1` (`50`), `VAL` (`3,620` rows, `2021-01-08`..`2022-06-24`), `PURGE_2` (`50`), `TEST` (`3,690` rows, `2022-07-04`..`2023-12-29`).

---

## 3. Baseline Performance (`VAL` and `TEST`)

| Target | Model / Baseline | `VAL` Acc | `VAL` BalAcc / MacroF1 | `TEST` Acc | `TEST` BalAcc | `TEST` ROC-AUC / MacroF1 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Binary (`Target_5D`)** | `B_5D_Majority` (`TRAIN` mode=UP) | 51.93% | 50.00% BalAcc | **56.91%** | 50.00% | 0.5000 ROC-AUC |
| **Binary (`Target_5D`)** | `B_5D_AlwaysUP` | 51.93% | 50.00% BalAcc | **56.91%** | 50.00% | 0.5000 ROC-AUC |
| **Binary (`Target_5D`)** | `B_5D_Prev1D_Mom` | 50.55% | **50.51%** BalAcc | 49.89% | 49.55% | 0.4983 ROC-AUC |
| **Binary (`Target_5D`)** | `B_5D_Past5D_Mom` | 50.25% | 50.18% BalAcc | 51.41% | **50.41%** | 0.4984 ROC-AUC |
| **3-Class (`Target_3Class`)** | `B_3C_Majority` (NEUTRAL) | **39.81%** | 0.1898 MacroF1 | **39.24%** | 33.33% | 0.1879 MacroF1 |
| **3-Class (`Target_3Class`)** | `B_3C_DetMomentum` | 33.92% | 0.3311 MacroF1 | 31.44% | 30.46% | 0.3043 MacroF1 |
| **3-Class (`Target_3Class`)** | `B_3C_ClassFreq` (`TRAIN` priors) | 35.52% | **0.3473** MacroF1 | 33.69% | 32.52% | **0.3249** MacroF1 |

---

## 4. Primary Group A Walk-Forward & Validation Results

### 4.1 Champion Walk-Forward Progression (Group A — `15` Features)

| Target & Frozen Champion | Fold | Train Rows | Eval Rows | Accuracy | Balanced Acc | ROC-AUC | Macro F1 | Cross-Stock Mean (Primary) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **`Target_5D`: `LGBM_lr03_d3`** | WF-Fold 1 (`2017-07`..`2019-04`) | 8,560 | 4,250 | 54.40% | 52.24% | 0.5364 | — | 52.55% BalAcc |
| **`Target_5D`: `LGBM_lr03_d3`** | WF-Fold 2 (`2019-04`..`2020-12`) | 12,860 | 4,210 | 49.74% | 48.64% | 0.4556 | — | 49.01% BalAcc |
| **`Target_5D`: `LGBM_lr03_d3`** | WF-Fold 3 (`VAL`, `2021-01`..`2022-06`) | 17,120 | 3,620 | 52.62% | 51.15% | 0.5152 | — | 51.16% BalAcc |
| **`Target_5D`: `LGBM_lr03_d3`** | **WF Mean ± Std** | — | — | 52.25% | **50.68% ± 1.85%** | 0.5024 | — | — |
| **`Target_3Class`: `RF_d7_l25_bal`** | WF-Fold 1 (`2017-07`..`2019-04`) | 8,560 | 4,250 | 38.16% | 39.16% | — | 0.3809 | 0.3562 MacroF1 |
| **`Target_3Class`: `RF_d7_l25_bal`** | WF-Fold 2 (`2019-04`..`2020-12`) | 12,860 | 4,210 | 37.67% | 35.00% | — | 0.3449 | 0.3417 MacroF1 |
| **`Target_3Class`: `RF_d7_l25_bal`** | WF-Fold 3 (`VAL`, `2021-01`..`2022-06`) | 17,120 | 3,620 | 39.45% | 38.85% | — | 0.3872 | 0.3816 MacroF1 |
| **`Target_3Class`: `RF_d7_l25_bal`** | **WF Mean ± Std** | — | — | 38.43% | 37.67% | — | **0.3710 ± 0.0228** | — |

*(Note: For `Target_5D`, 6 configurations (`RF_d5_l50`, `RF_d7_l25`, `ET_d5_l50`, `ET_d7_l25`, `LR_C0.1`, `LR_C1.0`) failed the `VAL` $\ge 10\%$ minority-class prediction rule; for `Target_3Class`, `RF_d7_l25_bal` won Tie-Breaker 1 over `LR_C1.0_bal` and `LR_C0.1_bal` via highest WF Mean `Balanced Accuracy = 0.3767`. See `champion_selection_report.md`.)*

---

## 5. Validation-Only Controlled Ablations (Groups B & C)

Evaluated strictly on `TRAIN` + Walk-Forward `VAL` (`ZERO` models evaluated on `TEST`):

| Target | Feature Group | Best WF Config | Top WF Mean Primary | Top `VAL` Primary | Top `VAL` Secondary | Observation |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **`Target_5D`** | **Group A (`15` Primary)** | `RF_d5_l50`* / `LGBM_lr03_d3` | 0.5085* / **0.5068** | 0.5121* / **0.5115** | 0.5248* / 0.5152 | Primary non-level baseline |
| **`Target_5D`** | **Group B (`16` +VIX Close)** | `RF_d7_l25` / `HGB_lr03_ln15` | 0.5102 / 0.5097 | 0.5130 / **0.5289** | 0.5306 / 0.5306 | Modest `+0.3–1.7 pp` `VAL` lift from VIX level |
| **`Target_5D`** | **Group C (`33` Full Levels)** | `HGB_lr03_ln15` | 0.5123 | 0.5050 | 0.5268 | Overfits earlier folds, drops to `0.5050` on `VAL` |
| **`Target_3Class`** | **Group A (`15` Primary)** | `LR_C1.0_bal` / `RF_d7_l25_bal` | **0.3725** / 0.3710 | 0.3817 / **0.3872** | 0.3846 / 0.3885 | Strongest regularized out-of-sample stability |
| **`Target_3Class`** | **Group B (`16` +VIX Close)** | `LR_C1.0_bal` / `RF_d7_l25_bal` | **0.3757** / 0.3742 | 0.3900 / **0.3902** | 0.3908 / 0.3915 | Consistent small `Macro F1` lift (`+0.003`) |
| **`Target_3Class`** | **Group C (`33` Full Levels)** | `RF_d7_l25_bal` | **0.3529** | **0.3640** | 0.3635 | **Severe `-0.020` drop**, confirming AUD-01 harm |

*\*`RF_d5_l50` failed the `VAL` minority prediction threshold in Group A.*

---

## 6. Isolated Final `TEST` Evaluation (`3,690` Rows, `2022-07-04`..`2023-12-29`)

### 6.1 Pooled `TEST` Metrics (2 Frozen Champions vs. 7 Baselines)
- **Binary Champion (`LGBM_lr03_d3`, Group A):**
  - **Accuracy:** `53.96%` (vs. `B_5D_AlwaysUP` `56.91%`, `B_5D_Past5D_Mom` `51.41%`)
  - **Balanced Accuracy:** **`49.15%`** (vs. `B_5D_AlwaysUP` `50.00%`, `B_5D_Past5D_Mom` `50.41%`)
  - **ROC-AUC:** `0.5098` | **Precision (UP):** `56.42%` | **Recall (UP):** `83.95%` | **F1 (UP):** `0.6748`
  - **Predictions vs. Actuals:** Predicted `84.69% UP / 15.31% DOWN` vs. Actual `56.91% UP / 43.09% DOWN`
  - **Confusion Matrix:** `TN=228`, `FP=1,362`, `FN=337`, `TP=1,763`
- **Three-Class Champion (`RF_d7_l25_bal`, Group A):**
  - **Accuracy:** `34.93%` (vs. `B_3C_Majority` `39.24%`, `B_3C_ClassFreq` `33.69%`)
  - **Balanced Accuracy:** **`37.55%`** (vs. `33.33%` Majority, `32.52%` ClassFreq)
  - **Macro F1:** **`0.3355`** (vs. `0.1879` Majority, `0.3043` DetMomentum, `0.3249` ClassFreq)
  - **Weighted F1:** `0.3291`
  - **Per-Class Metrics:**
    - `DOWN (0)`: Precision `0.2705`, Recall `0.5407`, F1 `0.3606`
    - `NEUTRAL (1)`: Precision `0.5024`, Recall `0.1436`, F1 `0.2234`
    - `UP (2)`: Precision `0.4043`, Recall `0.4422`, F1 `0.4224`
  - **Predictions vs. Actuals:** Predicted `49.30% DOWN / 11.22% NEUTRAL / 39.49% UP` vs. Actual `24.66% DOWN / 39.24% NEUTRAL / 36.10% UP`

### 6.2 Per-Stock `TEST` Breakdown (`10` Equities)

| Symbol | `Target_5D` Acc | `Target_5D` BalAcc | `Target_5D` ROC-AUC | `Target_3Class` Acc | `Target_3Class` BalAcc | `Target_3Class` MacroF1 |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `HDFCBANK.NS` | 54.20% | 48.74% | 0.4781 | 30.08% | 32.79% | 0.2740 |
| `HINDUNILVR.NS` | 45.80% | 47.49% | 0.5080 | 36.04% | 39.93% | 0.3424 |
| `ICICIBANK.NS` | 49.05% | **42.37%** | 0.3858 | 27.10% | **29.46%** | **0.2359** |
| `INFY.NS` | 51.49% | 48.96% | 0.5442 | 42.01% | 42.92% | 0.4199 |
| `ITC.NS` | 57.72% | 50.46% | 0.5331 | 34.96% | 37.16% | 0.3255 |
| `LT.NS` | 63.41% | 53.57% | 0.5807 | 31.44% | 40.23% | 0.3053 |
| `MARUTI.NS` | 51.76% | 50.44% | 0.5317 | 35.23% | 37.10% | 0.3404 |
| `RELIANCE.NS` | 58.54% | **55.81%** | **0.6435** | **44.99%** | **46.65%** | **0.4303** |
| `SUNPHARMA.NS` | 55.56% | 49.87% | 0.5147 | 32.25% | 36.73% | 0.3027 |
| `TCS.NS` | 52.03% | 46.93% | 0.4436 | 35.23% | 36.62% | 0.3334 |

- **Cross-Stock Summary (`TEST`):**
  - `Target_5D` `Balanced Accuracy`: Mean `49.46%`, Median `49.41%`, Std `3.47%`, IQR `2.66%` (`42.37%`–`55.81%`). Beats `B_5D_AlwaysUP` (`50.00%`) on **`4 / 10`** stocks; beats `B_5D_Past5D_Mom` on **`7 / 10`** stocks.
  - `Target_3Class` `Macro F1`: Mean `0.3310`, Median `0.3295`, Std `0.0564`, IQR `0.0386` (`0.2359`–`0.4303`). Beats `B_3C_Majority` on **`10 / 10`** stocks; beats `B_3C_DetMomentum` on **`8 / 10`** stocks.

### 6.3 Causal `TRAIN`-Frozen VIX Regime Analysis (`regime_evaluation.csv`)

| Split | VIX Regime (`TRAIN` Terciles) | `n` | `Target_5D` BalAcc | `Target_5D` ROC-AUC | `Target_3Class` BalAcc | `Target_3Class` MacroF1 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `VAL` | `LOW_VIX` | 540 | 48.28% | 0.4808 | 34.83% | 0.3271 |
| `VAL` | `MEDIUM_VIX` | 760 | **53.20%** | 0.5515 | **40.86%** | **0.4009** |
| `VAL` | `HIGH_VIX` | 2,320 | 51.41% | 0.5175 | 39.02% | 0.3891 |
| `TEST` | `LOW_VIX` | 2,350 | 49.59% | 0.5168 | 38.66% | 0.3327 |
| `TEST` | `MEDIUM_VIX` | 660 | 48.62% | 0.5022 | 36.64% | 0.2981 |
| `TEST` | `HIGH_VIX` | 680 | 48.55% | 0.5123 | 38.54% | 0.3402 |

---

## 7. Interpretation, Practical Utility & Limitations

1. **No Meaningful Predictive Alpha Across Pooled Daily Technical Indicators:** Even after scaling from 1 stock (`RELIANCE`, Tasks 12.0–12.6) to 10 liquid blue-chip stocks (`24,530` rows), strictly causal 15-feature technical indicators fail to beat trivial baselines on 5-day binary direction (`49.15%` vs. `50.00%`/`50.41%` `TEST` Balanced Accuracy) and yield only a `+0.0106` `Macro F1` edge over random stratified sampling on 3-class direction (`0.3355` vs. `0.3249`).
2. **Cross-Stock Heterogeneity:** Performance varies widely across tickers (`RELIANCE.NS` `0.6435` ROC-AUC vs. `ICICIBANK.NS` `0.3858`), showing that pooled macro/volatility patterns do not generalize reliably across banking vs. energy/IT equities.
3. **Volatility Regime Shift (`TRAIN` vs. `TEST`):** `RF_d7_l25_bal` suffered severe `NEUTRAL` recall drop (`46.98%` $\rightarrow$ `14.36%`) because `Vol_20D`, `BB_Width`, and `ATR_Pct_14` compressed sharply in 2022–2023 relative to 2014–2020.
4. **Cohort & Scope Constraints:** Applies solely to this 10-stock large-cap Indian equity cohort (`MARUTI.NS` fallback for `TATAMOTORS.NS`; 2013 Top-50 rank unverified; 2014 NIFTY 50 membership assumed), without transaction costs, slippage, or fundamental/news features.

---

## 8. Deliverable Manifest & Reproducibility

All generated files inside `backend/ml/technical_agent/experiments/task12_10_multistock_training/`:
- `phase1_preflight.py`, `run_tournament.py`
- `preflight_validation_report.md`, `preflight_validation.csv`
- `baseline_metrics.csv`, `walk_forward_metrics.csv`, `model_comparison.csv`, `ablation_comparison.csv`
- `champion_selection_report.md`, `frozen_champion_configs.json`
- `champion_5d_group_a.joblib`, `champion_3c_group_a.joblib` *(no scaler artifacts generated because both champions are tree ensembles)*
- `test_metrics.csv`, `stock_wise_metrics.csv`, `regime_evaluation.csv`
- `confusion_matrices.json`, `confusion_matrices.csv`
- `feature_importance.csv`, `feature_importance_report.md`
- `reproducibility_environment.json`, `reproducibility_and_versions.md`, `training_log.txt`, `experiment_metrics.json`
- `task12_10_experiment_report.md`

---

```
TRAINING COMPLETED — RESULTS VALID
```
