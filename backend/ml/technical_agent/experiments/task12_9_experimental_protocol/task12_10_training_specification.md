# Task 12.10 — Multi-Stock Training Implementation Specification

**Prerequisite Gate:** Task 12.10 **MUST NOT START** until Task 12.9 protocol artifacts are reviewed and approved by the user.  
**Execution Target Directory:** `backend/ml/technical_agent/experiments/task12_10_multistock_training/`  
**Python Environment:** `./backend/venv/bin/python` (`scikit-learn 1.9.1`, `lightgbm 4.7.0`, `numpy 2.5.4`, `pandas 3.1.1`)

---

## 1. Input Files (Strictly Read-Only Sources)

Load inputs exclusively from Task 12.8.2 remediated artifacts and Task 12.9 locked configurations:

| Role | Exact File Path | Verification Requirement |
| :--- | :--- | :--- |
| **Feature Matrix** | `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation/model_features_X.csv` | Shape `(24530, 33)`, SHA-256 verified before load |
| **Targets Matrix** | `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation/targets_y.csv` | Shape `(24530, 3)`, aligned row-for-row |
| **Metadata Matrix** | `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation/metadata.csv` | Shape `(24530, 3)`, aligned row-for-row |
| **Feature Config** | `backend/ml/technical_agent/experiments/task12_9_experimental_protocol/primary_feature_set.json` | Explicit column lists (`16` primary, `33` ablation) |
| **2013 Warmup Reference** | `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/adjusted_stock_data.csv` | Used strictly to seed 5-day trailing momentum for `2014-01-02`..`2014-01-07` |

**Prohibited Inputs:** Never load `processed/multistock_panel_dataset.csv` for feature selection. Never use `df.drop(...)` or `select_dtypes`.

---

## 2. Primary Feature Set & Secondary Ablation

- **Experiment A (Primary — 16 Features):** Load `X[cfg["primary_features"]]` (`Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50`, `RSI_14`, `ATR_Pct_14`, `BB_Width`, `BB_PctB`, `Vol_20D`, `Volume_Ratio_20`, `Nifty50_Return`, `IndiaVIX_Close`, `IndiaVIX_Daily_Change`).
- **Experiment B (Secondary Diagnostic Ablation — 33 Features):** Load `X[cfg["secondary_ablation_features"]]`. Executed only *after* Experiment A locks its champion and records `TEST` evaluation; **prohibited** from overriding Experiment A's champion choice or headline verdict.

---

## 3. Target Definitions

- **Primary Target:** `Target_5D` (`0.0` = 5-day forward return $\le 0$, `1.0` = 5-day forward return $> 0$). Cast strictly to `int` (`0`, `1`).
- **Secondary Target:** `Target_3Class_Num` (`0` = `DOWN`, `1` = `NEUTRAL`, `2` = `UP`) alongside `Target_3Class` string labels verified 1-to-1.

---

## 4. Split Dates & Embargo Boundaries

Partition exclusively using `metadata["Split"]` and sorted unique master dates:
- `TRAIN`: `2014-01-02` to `2020-12-31` (`1,712` dates, `17,120` rows)
- `PURGE_1`: `2021-01-01` to `2021-01-07` (`5` dates, `50` rows — **excluded**)
- `VAL`: `2021-01-08` to `2022-06-24` (`362` dates, `3,620` rows)
- `PURGE_2`: `2022-06-27` to `2022-07-01` (`5` dates, `50` rows — **excluded**)
- `TEST`: `2022-07-04` to `2023-12-29` (`369` dates, `3,690` rows — **locked until champion freeze**)

---

## 5. Baselines to Evaluate First

Compute and log all baselines before evaluating ML models:
- **Binary (`Target_5D`):** `B_5D_Majority`, `B_5D_AlwaysUP`, `B_5D_Prev1D_Mom`, `B_5D_Past5D_Mom`
- **3-Class (`Target_3Class_Num`):** `B_3C_Majority`, `B_3C_DetMomentum`, `B_3C_ClassFreq` (`seed=42`)

---

## 6. Model Candidates & Pre-Registered Regularized Configurations

Use fixed `random_state=42` throughout. Pre-registered shallow/regularized configurations (at most 2 presets per family to prevent hyperparameter overfitting across walk-forward CV):

1. **Logistic Regression (`LogisticRegression`):** `max_iter=1000`, `solver="lbfgs"`, `C in [0.1, 1.0]` (`StandardScaler` inside `Pipeline`).
2. **Random Forest (`RandomForestClassifier`):** `n_estimators=200`, `n_jobs=-1`, presets: `(max_depth=5, min_samples_leaf=50)` and `(max_depth=7, min_samples_leaf=25)`.
3. **Extra Trees (`ExtraTreesClassifier`):** `n_estimators=200`, `n_jobs=-1`, presets: `(max_depth=5, min_samples_leaf=50)` and `(max_depth=7, min_samples_leaf=25)`.
4. **Histogram Gradient Boosting (`HistGradientBoostingClassifier`):** `max_iter=150`, `early_stopping=False`, presets: `(learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, l2_regularization=5.0)` and `(learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=10.0)`.
5. **LightGBM (`LGBMClassifier`):** `n_estimators=150`, `subsample=0.8`, `subsample_freq=1`, `colsample_bytree=0.8`, `verbose=-1`, presets: `(learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=100, reg_lambda=5.0)` and `(learning_rate=0.05, max_depth=4, num_leaves=15, min_child_samples=50, reg_lambda=10.0)`.

*(Optional class-balance sensitivity check: for `LogisticRegression` and `RandomForestClassifier`, allow balanced vs default weighting strictly inside WF-CV selection, governed by the same locked selection rules.)*

---

## 7. Train-Only Preprocessing Rules

- Assert `not np.isnan(X).any()` and `np.isfinite(X).all()`.
- Fit `StandardScaler` exclusively inside `sklearn.pipeline.Pipeline` on `X_train_slice`.
- Never pass `Date`, `Symbol`, `Split`, `Macro_Imputed_Flag` (in Exp A), or `Target_*` into `model.fit()`.

---

## 8. Purged Walk-Forward Validation & Selection Procedure

Execute across the 3 expanding folds inside `TRAIN` + `VAL`:
- `WF-Fold 1`: Train dates `0..855` $\rightarrow$ Purge `856..860` $\rightarrow$ Eval dates `861..1285`
- `WF-Fold 2`: Train dates `0..1285` $\rightarrow$ Purge `1286..1290` $\rightarrow$ Eval dates `1291..1711`
- `WF-Fold 3 (Official VAL)`: Train dates `0..1711` (`TRAIN`) $\rightarrow$ Purge `1712..1716` (`PURGE_1`) $\rightarrow$ Eval dates `1717..2078` (`VAL`)

Select **1 Champion** for `Target_5D` (primary metric: mean WF `Balanced Accuracy`; tie-breakers: `ROC-AUC`, `VAL` cross-stock mean `Balanced Accuracy`, lower WF std, simpler model) and **1 Champion** for `Target_3Class` (primary metric: mean WF `Macro F1`; tie-breakers: `Balanced Accuracy`, `VAL` cross-stock mean `Macro F1`, lower WF std, simpler model).

---

## 9. Evaluation Metrics & Stock-Wise Breakdown

- **Binary:** Accuracy, Balanced Accuracy, Precision, Recall, F1, ROC-AUC, Confusion Matrix, UP/DOWN predicted vs. actual distributions.
- **3-Class:** Accuracy, Balanced Accuracy, per-class Precision/Recall/F1, Macro F1, Weighted F1, Confusion Matrix, class distributions.
- **Stock-Wise & Regime Reporting:** Compute all metrics separately for all 10 stocks (`Mean`, `Median`, `Std`, `IQR`, `Min`, `Max`, stock win-rate vs. best baseline), per chronological fold, and across `TRAIN`-derived `IndiaVIX_Close` tercile regimes (`LOW_VIX`, `MEDIUM_VIX`, `HIGH_VIX`).

---

## 10. Test-Set Isolation Rules

1. Run walk-forward selection and log all candidate metrics on `WF-Fold 1..3` **before** accessing `TEST` indices.
2. Freeze the 1 binary champion and 1 three-class champion fitted strictly on `TRAIN` (`17,120` rows).
3. Serialize frozen champions (`champion_5d.joblib`, `champion_3c.joblib`) prior to `TEST` inference.
4. Evaluate **ONLY** those 2 frozen champions + the 7 fixed baselines on `TEST` (`3,690` rows).
5. Run Experiment B (33-feature diagnostic ablation) separately after Experiment A finishes, storing ablation outputs in a clearly labelled diagnostic file (`ablation_33_features_diagnostic.csv`).

---

## 11. Output Artifact Structure (`task12_10_multistock_training/`)

- `train_multistock_experiment.py`
- `walk_forward_results_exp_a.csv` (all candidate configurations across WF-Fold 1..3)
- `baseline_results.csv` (all 7 baselines on `VAL` and `TEST`)
- `champion_test_results.csv` (only the 1 frozen binary champion + 1 frozen 3-class champion on `TEST`)
- `per_stock_evaluation.csv` (10-stock breakdown for baselines & champions on `VAL` and `TEST`)
- `regime_evaluation.csv` (`TRAIN`-frozen VIX tercile breakdown on `VAL` and `TEST`)
- `ablation_33_features_diagnostic.csv` (Experiment B diagnostic comparison)
- `experiment_metrics.json` (complete structured log + confusion matrices + feature importances)
- `champion_5d.joblib`, `champion_3c.joblib`
- `task12_10_experiment_report.md`

---

## 12. Automated Validation Checks & Stop/Fail Conditions

### Pre-Flight Validation Checks (Must Pass Before Training)
1. Original dataset SHA-256 hashes match Task 12.8.3 records.
2. `X.shape == (24530, 33)`, `y.shape == (24530, 3)`, `meta.shape == (24530, 3)`.
3. Zero `NaN` and zero `±inf` in `X` and `y`.
4. Primary subset columns match `primary_feature_set.json["primary_features"]` (`16` cols) identically.
5. `PURGE_1` and `PURGE_2` have exact length `5` unique dates (`50` rows) and zero intersection with `TRAIN`, `VAL`, or `TEST`.

### Explicit STOP / FAIL Conditions (Immediate Abort)
- **STOP-1:** Any checksum mismatch, null/infinite value, or row misalignment across `X`, `y`, and `meta`.
- **STOP-2:** Any `Forward_*`, `Target_*`, `Date`, `Symbol`, or `Split` column appears inside `X_train` or `X_eval`.
- **STOP-3:** Any scaler or VIX tercile threshold is fitted on `VAL` or `TEST` data.
- **STOP-4:** Any date overlap or `< 5`-session purge gap between a training slice and an evaluation slice.
- **STOP-5:** Any code path attempts to evaluate $> 1$ ML model per target in the primary `TEST` evaluation table or re-selects a model after observing `TEST` metrics.
