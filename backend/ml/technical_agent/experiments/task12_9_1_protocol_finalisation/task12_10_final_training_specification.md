# Task 12.10 — Final Multi-Stock Training Implementation Specification

**Governing Protocol:** Task 12.9.1 (`task12_9_1_protocol_finalisation/`)  
**Execution Target Directory:** `backend/ml/technical_agent/experiments/task12_10_multistock_training/`  
**Environment:** `./backend/venv/bin/python` (`scikit-learn 1.9.1`, `lightgbm 4.7.0`, `numpy 2.5.4`, `pandas 3.1.1`)  
**Prerequisite:** Explicit user approval of Task 12.9.1 final protocol.

---

## 1. Three-Tier Feature Groups (Exact JSON Contracts)

| Tier | Config File | Count | Scope & Permitted Partition |
| :--- | :--- | :---: | :--- |
| **Group A (Primary)** | `task12_9_1_protocol_finalisation/primary_feature_set.json` | **15** | `Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50`, `RSI_14`, `ATR_Pct_14`, `BB_Width`, `BB_PctB`, `Vol_20D`, `Volume_Ratio_20`, `Nifty50_Return`, `IndiaVIX_Daily_Change`. Runs WF-CV (`VAL`) + single frozen champion on `TEST`. |
| **Group B (Macro Context Ablation)** | `task12_9_1_protocol_finalisation/macro_context_feature_set.json` | **16** | Group A (`15`) + `IndiaVIX_Close`. Runs **strictly on `TRAIN` + WF-`VAL`** (never on `TEST`, cannot override Group A). |
| **Group C (Full Diagnostic Ablation)** | `task12_9_1_protocol_finalisation/full_feature_ablation_set.json` | **33** | Full remediated feature set (`16` unnormalised levels + `Macro_Imputed_Flag` + `16` Group B). Runs **strictly on `TRAIN` + WF-`VAL`** (never on `TEST`, cannot override Group A). |

*Diagnostic Metadata:* `Macro_Imputed_Flag` is excluded from Group A and Group B and used solely for diagnostic missingness inspection.

---

## 2. Exact Input Files & Pre-Load Verification

1. `task12_8_2_remediation/model_features_X.csv` (`(24530, 33)`)
2. `task12_8_2_remediation/targets_y.csv` (`(24530, 3)`)
3. `task12_8_2_remediation/metadata.csv` (`(24530, 3)`)
4. `processed/adjusted_stock_data.csv` & `raw/raw_macro_data.csv` — read **exclusively** to seed causal 5-day trailing momentum (`^NSEI`-calendar-aligned 2013 pre-sample) for `2014-01-02`..`2014-01-07` per Baseline Clarification **C-01**.
5. `task12_9_1_protocol_finalisation/walk_forward_fold_definitions.csv` — exact master fold dates.

**Forbidden:** Never load `processed/multistock_panel_dataset.csv` for training features. Never use `select_dtypes` or `df.drop(...)`.

---

## 3. Target Definitions

- **Primary Target:** `Target_5D` (`0` = 5-trading-day forward adjusted return $\le 0$, `1` = $> 0$).
- **Secondary Target:** `Target_3Class_Num` (`0` = `DOWN`, `1` = `NEUTRAL`, `2` = `UP`), verified 1-to-1 with `Target_3Class`.

---

## 4. Split Dates, Exact Walk-Forward Folds & Purge Rules

### Official Splits (`metadata.csv`, `2,453` master dates)
- `TRAIN`: `2014-01-02`..`2020-12-31` (`1,712` dates, `17,120` rows)
- `PURGE_1`: `2021-01-01`..`2021-01-07` (`5` dates, `50` rows — excluded)
- `VAL`: `2021-01-08`..`2022-06-24` (`362` dates, `3,620` rows)
- `PURGE_2`: `2022-06-27`..`2022-07-01` (`5` dates, `50` rows — excluded)
- `TEST`: `2022-07-04`..`2023-12-29` (`369` dates, `3,690` rows — **isolated**)

### Purged Expanding Walk-Forward Folds (`walk_forward_fold_definitions.csv`)
- **WF-Fold 1:** Train `2014-01-02`..`2017-07-07` (`856`d / `8,560`r) $\rightarrow$ Purge `2017-07-10`..`2017-07-14` (`5`d) $\rightarrow$ Eval `2017-07-17`..`2019-04-08` (`425`d / `4,250`r)
- **WF-Fold 2:** Train `2014-01-02`..`2019-04-08` (`1,286`d / `12,860`r) $\rightarrow$ Purge `2019-04-09`..`2019-04-15` (`5`d) $\rightarrow$ Eval `2019-04-16`..`2020-12-31` (`421`d / `4,210`r)
- **WF-Fold 3 (`VAL`):** Train `2014-01-02`..`2020-12-31` (`1,712`d / `17,120`r) $\rightarrow$ Purge `2021-01-01`..`2021-01-07` (`5`d) $\rightarrow$ Eval `2021-01-08`..`2022-06-24` (`362`d / `3,620`r)

---

## 5. Baselines (`baseline_protocol_audit.md`)

- **Binary (`Target_5D`):**
  1. `B_5D_Majority`: Mode of current `TrainSlice` (`1.0` on full `TRAIN`).
  2. `B_5D_AlwaysUP`: Constant `1.0`.
  3. `B_5D_Prev1D_Mom`: $\mathbb{I}(\text{Daily\_Return}_{i,t} > 0)$, rank score = $\text{Daily\_Return}_{i,t}$.
  4. `B_5D_Past5D_Mom`: $\mathbb{I}(R^{\text{trail}}_{5D,i,t} > 0)$ computed on `^NSEI`-calendar-aligned `Log_Return` rolling sum (`seed` 2013 for `TRAIN` days `0..3` per C-01; `PURGE_1`/`PURGE_2` provide causal lags for `VAL`/`TEST`).
- **3-Class (`Target_3Class_Num`):**
  1. `B_3C_Majority`: Mode of current `TrainSlice` (`1` = `NEUTRAL` on full `TRAIN`).
  2. `B_3C_DetMomentum`: `2 (UP)` if $R^{\text{trail}}_{5D,i,t} > \theta_{i,t}$, `0 (DOWN)` if $< -\theta_{i,t}$, else `1 (NEUTRAL)` where $\theta_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$.
  3. `B_3C_ClassFreq`: Categorical draw from `TrainSlice` empirical priors using slice-specific seed (`seed=42` on `VAL`, `seed=43` on `TEST` per C-02).

---

## 6. Model Families & Train-Only Preprocessing

All models run with `random_state=42`:
1. `LogisticRegression`: `Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(max_iter=1000, random_state=42))])`, presets `C in [0.1, 1.0]`, `class_weight in [None, "balanced"]`.
2. `RandomForestClassifier`: `n_estimators=200, n_jobs=-1, random_state=42`, presets `(max_depth=5, min_samples_leaf=50)` and `(max_depth=7, min_samples_leaf=25)`, `class_weight in [None, "balanced"]`.
3. `ExtraTreesClassifier`: `n_estimators=200, n_jobs=-1, random_state=42`, presets `(max_depth=5, min_samples_leaf=50)` and `(max_depth=7, min_samples_leaf=25)`.
4. `HistGradientBoostingClassifier`: `max_iter=150, early_stopping=False, random_state=42`, presets `(learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, l2_regularization=5.0)` and `(learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=10.0)`.
5. `LGBMClassifier`: `n_estimators=150, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=42, verbose=-1`, presets `(learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=100, reg_lambda=5.0)` and `(learning_rate=0.05, max_depth=4, num_leaves=15, min_child_samples=50, reg_lambda=10.0)`.

**Train-Only Preprocessing:** `StandardScaler` fits strictly inside `Pipeline` on `X_train_fold` (for `LogisticRegression` only). Pre-flight checks verify zero `NaN`/`±inf` across all matrices.

---

## 7. Metrics, Multi-Stock, Regime & Selection Rules

- **Binary Metrics:** `Balanced Accuracy` (primary), `Accuracy`, `Precision`, `Recall`, `F1`, `ROC-AUC`, `Confusion Matrix`, UP/DOWN distributions.
- **3-Class Metrics:** `Macro F1` (primary), `Balanced Accuracy`, `Accuracy`, per-class `P/R/F1`, `Weighted F1`, `Confusion Matrix`, class distributions.
- **Multi-Stock Evaluation:** Pooled overall + individual metrics for all **10 stocks** + `Mean`, `Median`, `Std`, `IQR`, `Min`, `Max`, and stock win-rate vs. best non-ML baseline.
- **Regime Evaluation & Limitation:** `IndiaVIX_Close` terciles fitted strictly on `TRAIN` (`2014–2020`). Note that `TEST` (`2022–2023`, mean VIX `14.06`) falls predominantly into the `LOW_VIX` tercile, limiting `HIGH_VIX` sample size during `TEST`.
- **Champion Selection & Final Fit Rule:** Select **1 Binary** and **1 Three-Class** champion strictly from Group A WF-Fold 1..3 (`VAL`) using the locked tie-breakers (`final_model_selection_protocol.md` Section 3), freeze all settings, **fit strictly on `TRAIN` (`17,120` rows)**, serialize champions, and evaluate on `TEST` once.

---

## 8. `TEST` Isolation, Validation Checks & Stop/Fail Conditions

### Permitted `TEST` Evaluations
- **ONLY 2 ML models:** 1 frozen Group A Binary champion + 1 frozen Group A 3-Class champion.
- **Fixed Baselines:** All 7 pre-registered baselines.
- **Zero Group B / Group C ML models** and **zero non-champion Group A models** may be evaluated on `TEST`.

### Pre-Flight Validation & STOP/FAIL Conditions
- **STOP-1:** Any SHA-256 mismatch, shape mismatch, null/`±inf`, or `(Date, Symbol)` misalignment.
- **STOP-2:** Any `Forward_*`, `Target_*`, `Date`, `Symbol`, `Split`, or unapproved level column inside Group A `X`.
- **STOP-3:** Any scaler, prior, or VIX threshold fitted on `VAL` or `TEST`.
- **STOP-4:** Any date overlap or `< 5`-session purge gap between fold train and eval slices.
- **STOP-5:** Any code path evaluating `> 1` ML model per target on `TEST` or modifying selection/thresholds after `TEST`.

---

## 9. Required Output Artifacts (`task12_10_multistock_training/`)

- `train_multistock_experiment.py`
- `group_a_walk_forward_results.csv`
- `group_b_macro_ablation_val.csv` (`TRAIN` + WF-`VAL` only)
- `group_c_full_ablation_val.csv` (`TRAIN` + WF-`VAL` only)
- `baseline_results.csv` (`VAL` & `TEST`)
- `champion_test_results.csv` (1 binary champion + 1 3-class champion on `TEST` only)
- `per_stock_evaluation.csv` (all 10 stocks on `VAL` & `TEST`)
- `regime_evaluation.csv` (`TRAIN`-frozen VIX terciles on `VAL` & `TEST`)
- `experiment_metrics.json`
- `champion_5d_group_a.joblib`, `champion_3c_group_a.joblib`
- `task12_10_experiment_report.md`
