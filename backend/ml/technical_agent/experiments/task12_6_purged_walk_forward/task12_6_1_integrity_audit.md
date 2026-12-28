# Task 12.6.1 — Test-Set Usage & Experimental Integrity Audit

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Target Directory:** `backend/ml/technical_agent/experiments/task12_6_purged_walk_forward/`  
**Audit Type:** Strict Read-Only Experimental Integrity & Leakage Audit  
**Classification:** **PASS WITH LIMITATIONS**

---

## 1. Evidence Inspected

The following source files, scripts, configurations, and artifacts were audited in place without modification:

| Artifact Path | Size / Lines | SHA/Timestamp Verified | Description |
| :--- | :--- | :--- | :--- |
| `train_purged_tournament.py` | 661 lines / 27,854 bytes | 2026-11-30 21:01 | Full experimental script containing data loading, purging, baseline calculation, model fitting, and evaluation loops. |
| `tournament_metrics.json` | 654 lines / 19,247 bytes | 2026-11-30 21:01 | Machine-readable master metrics file recording baseline and model results across all splits. |
| `model_comparison_5day_binary.csv` | 9 rows / 2,020 bytes | 2026-11-30 21:01 | Tabular comparison table for Target A (4 baselines + 4 ML models). |
| `model_comparison_3class.csv` | 8 rows / 1,925 bytes | 2026-11-30 21:01 | Tabular comparison table for Target B (3 baselines + 4 ML models). |
| `task12_6_purged_walk_forward_report.md` | 316 lines / 15,727 bytes | 2026-11-30 21:03 | Human-readable experimental report. |
| `feature_scaler.joblib` | 1,471 bytes | 2026-11-30 21:01 | Serialized `StandardScaler` object fit strictly on the purged training set. |
| `model_5d_*.joblib` (4 files) | ~1.1 MB total | 2026-11-30 21:01 | Serialized binary models for Logistic Regression, Random Forest, KNN, LightGBM. |
| `model_3c_*.joblib` (4 files) | ~1.0 MB total | 2026-11-30 21:01 | Serialized 3-class models for Logistic Regression, Random Forest, KNN, LightGBM. |

---

## 2. Phase 1 — Test Evaluation Audit & Code Path Tracing

### 2.1 Code Points of Test-Set Creation & Access
In `train_purged_tournament.py`:
- **Test Partition Definition (Line 218):**
  ```python
  # Line 203: val_end_nominal = int(n * 0.85)  # Index 2204
  # Line 218:
  df_test = df_all.iloc[val_end_nominal:].copy()
  ```
- **Test Feature Transformation (Lines 230, 234):**
  ```python
  X_te_s = scaler.transform(df_test[FEATURE_COLS])
  X_te_r = df_test[FEATURE_COLS].values
  ```
  *Audit finding:* Scaler was fit on Line 227 strictly via `scaler = StandardScaler().fit(df_train[FEATURE_COLS])`. The test set was transformed out-of-sample; zero scaler leakage.

- **Test Target Extraction (Lines 276, 397):**
  ```python
  y_test_5d = df_test["Target_5D"].astype(int).values
  y_test_3c = df_test["Target_3Class_Num"].astype(int).values
  ```

### 2.2 Test Evaluation Loop Audit
- **Binary Target A (Lines 366–386):**
  ```python
  for m_name, (m_obj, use_sc) in models_5d.items():
      X_tr = X_tr_s if use_sc else X_tr_r
      X_va = X_va_s if use_sc else X_va_r
      X_te = X_te_s if use_sc else X_te_r

      m_obj.fit(X_tr, y_train_5d)
      p_val = m_obj.predict(X_va)
      ...
      p_test = m_obj.predict(X_te)
      pr_test = m_obj.predict_proba(X_te)[:, 1] if hasattr(m_obj, "predict_proba") else None
      test_res = eval_binary_metrics(y_test_5d, p_test, pr_test)
  ```
- **Three-Class Target B (Lines 501–521):**
  Identical batch loop over `models_3c` calling `m_obj.predict(X_te)`.

### 2.3 Key Audit Questions Answered
1. **How many binary models were evaluated on the test set?**
   **Four (4):** Logistic Regression, Random Forest, KNN, LightGBM.
2. **How many three-class models were evaluated on the test set?**
   **Four (4):** Logistic Regression, Random Forest, KNN, LightGBM.
3. **Were baselines also evaluated on the test set?**
   **Yes:**
   - Binary: Majority-Class (Line 288), Always-UP (Line 296), Previous-Day Momentum (Line 304), Past 5-Day Momentum (Line 312).
   - Three-Class: Majority-Class (Line 418), Deterministic Momentum (Line 440), Class-Frequency Prior (Line 452).
4. **Were test metrics calculated for every model automatically?**
   **Yes.** The loop evaluated every model on validation and test in a single pass without conditional branching.
5. **Were test metrics used anywhere for model selection, ranking, tuning, threshold selection, or decision-making?**
   **NO.** Inspection of lines 1–661 confirms:
   - No `GridSearchCV`, `RandomizedSearchCV`, or Optuna loops exist.
   - Hyperparameters were statically hardcoded before data loading (lines 237–265).
   - No conditional branches or sorting functions read `test_res`.
   - No threshold adjustments used test ROC curves.
6. **Was model selection completed before test evaluation, or was the test set used to compare models?**
   - The script did not isolate a single winning model programmatically prior to calling `.predict(X_te)`. Instead, it executed test evaluations across all 4 models and output them to the comparison tables.
   - However, the script **never used the test results to pick or tune a model**. The evaluation was strictly observational/reporting.

---

## 3. Phase 2 — Model Selection Audit

1. **Validation & Walk-Forward Isolation:**
   - 3-Fold Walk-Forward Cross-Validation was conducted across `train_val_df_5d` (Lines 320–360 for Binary, Lines 459–496 for 3-Class).
   - `train_val_df_5d = df_all.iloc[:val_end_nominal].reset_index(drop=True)` strictly excludes the test set (which starts at index 2,204).
   - Walk-forward summary metrics were computed solely over the expanding folds within the train+validation partitions.
2. **Model Freezing Prior to Test Evaluation:**
   - In lines 371 and 506, `m_obj.fit(X_tr, y_train)` is executed once on the training set.
   - Between `m_obj.fit()` and `m_obj.predict(X_te)`, no hyperparameter changes, re-fitting, or weight updates occur.
   - The models were 100% frozen when presented with `X_te`.
3. **Distinction of Test Set Role:**
   - **Test set used for reporting only:** **YES.** All 4 models were evaluated and reported side-by-side in the tables.
   - **Test set used for comparing models:** **YES (in report presentation).** The report discussed the comparative test accuracy of the 4 models against baselines.
   - **Test set used for selecting or tuning a model:** **NO.** No model was selected, tuned, or re-run based on test performance.

---

## 4. Phase 3 — Purging & Temporal Integrity Audit

### 4.1 Chronological Split Verification
- Total Clean Modeling Samples: $N = 2,594$ (`2010-04-15` to `2020-09-23`).
- Train Split: Indices $0$ to $1,809$ ($1,810$ samples, `2010-04-15` to `2017-07-24`).
- **Purge Buffer 1:** Indices $1,810$ to $1,814$ ($5$ samples, `2017-07-25` to `2017-07-31`).
- Validation Split: Indices $1,815$ to $2,198$ ($384$ samples, `2017-08-01` to `2019-02-15`).
- **Purge Buffer 2:** Indices $2,199$ to $2,203$ ($5$ samples, `2019-02-18` to `2019-02-22`).
- Test Split: Indices $2,204$ to $2,593$ ($390$ samples, `2019-02-25` to `2020-09-23`).

### 4.2 Mathematical Embargo Verification
- Target definition uses: $\text{Forward\_Return\_5D}_t = \frac{\text{Close}_{t+5} - \text{Close}_t}{\text{Close}_t}$.
- Final sample in `df_train` is index $1,809$ (`2017-07-24`).
  - Its label depends on $\text{Close}_{1809 + 5} = \text{Close}_{1814}$ (`2017-07-31`).
  - Validation set begins on index $1,815$ (`2017-08-01`).
  - **Result:** The label realization for the last training sample occurred on `2017-07-31`, completely prior to the validation start date (`2017-08-01`). **Zero leakage between Train and Validation.**
- Final sample in `df_val` is index $2,198$ (`2019-02-15`).
  - Its label depends on $\text{Close}_{2198 + 5} = \text{Close}_{2203}$ (`2019-02-22`).
  - Test set begins on index $2,204$ (`2019-02-25`).
  - **Result:** The label realization for the last validation sample occurred on `2019-02-22`, completely prior to the test start date (`2019-02-25`). **Zero leakage between Validation and Test.**
- Walk-Forward Expanding Folds: Line 332 executes `tr_f = train_val_df_5d.iloc[: split_idx - PURGE_WINDOW]`, dropping the 5 sessions prior to `va_f`. **Zero leakage in walk-forward folds.**

---

## 5. Phase 4 — Baseline Audit

### 5.1 Binary Baselines
1. **Majority-Class Baseline (Line 286):**
   - Mode computed strictly on `y_train_5d`: `maj_class_5d = int(pd.Series(y_train_5d).mode()[0])`.
   - Did it use test frequencies? **NO.** Train frequency of UP was 51.71%, so mode was 1. (Test UP frequency was 58.72%, but this was not known to the baseline rule).
2. **Always-UP Baseline (Line 295):**
   - Formulated as `np.ones_like(y_test_5d)`. Fixed static benchmark rule.
3. **Previous-Day Momentum Baseline (Line 304):**
   - Evaluated as `(df_test["Daily_Return"].values > 0).astype(int)`. Uses only contemporaneous past return known at session $t$.
4. **Past 5-Day Momentum Baseline (Line 312):**
   - Evaluated as `(df_test["Past_Return_5D"].values > 0).astype(int)`. Uses only $(Close_t - Close_{t-5}) / Close_{t-5}$, known at session $t$.

### 5.2 Three-Class Baselines
1. **Majority-Class Baseline (Line 416):**
   - Mode computed strictly on `y_train_3c`: `maj_class_3c = int(pd.Series(y_train_3c).mode()[0])` (Class 1 / UP). No test information used.
2. **Deterministic Momentum Baseline (Lines 426–437):**
   - Evaluates whether past 5-day return exceeds the contemporaneous ATR-based threshold: $\text{Past\_Return\_5D}_t > \text{Threshold\_5D}_t \implies +1$, $< -\text{Threshold\_5D}_t \implies -1$, else $0$. Both inputs are known strictly at time $t$. Zero forward lookahead.
3. **Class-Frequency Prior Baseline (Lines 447–452):**
   - `p_up = np.mean(y_train_3c == 1)`
   - `p_neu = np.mean(y_train_3c == 0)`
   - `p_dn = np.mean(y_train_3c == -1)`
   - Sampling probabilities were computed strictly from the training partition `y_train_3c`, with fixed `RandomState(42)`. No test-period class frequencies were used.

---

## 6. Phase 5 — Reproducibility & Artifact Verification

- **Random Seed Discipline:** `RANDOM_SEED = 42` is set globally and passed explicitly to all stochastic estimators (`RandomForestClassifier`, `LGBMClassifier`, `LogisticRegression`, and `RandomState`).
- **Artifact Verification:**
  - `feature_scaler.joblib`, `model_5d_*.joblib`, and `model_3c_*.joblib` are verified present on disk.
  - Test predictions generated directly from `model_5d_logistic_regression.joblib` using `feature_scaler.joblib` reproduce the exact test accuracy reported in `tournament_metrics.json` ($0.438462$).
- **Integrity of Recommendations:**
  - The experiment report did **not** recommend deploying any of the ML models based on test results.
  - Rather, the report accurately concluded that all static ML models experienced regime-shift failure during the COVID-19/2020 mega-rally period and recommended adopting hybrid momentum architectures.

---

## 7. Phase 6 — Final Integrity Verdict

### Verdict: **PASS WITH LIMITATIONS**

```
========================================================================================
FINAL AUDIT CLASSIFICATION: PASS WITH LIMITATIONS
========================================================================================
Summary Assessment:
1. Data Isolation & Non-Leakage:           PASS (Flawless 5-session purging & embargo)
2. Scaler & Feature Engineering Timing:    PASS (Fit strictly on training set)
3. Model Parameter Freezing:               PASS (Models frozen before test evaluation)
4. Absence of Test-Set Tuning:             PASS (Zero hyperparameter tuning on test data)
5. Absence of Test-Set Selection:          PASS (Zero selection feedback loops from test data)
6. Multiple Model Evaluation on Test:      LIMITATION (4 binary + 4 3-class models evaluated)
========================================================================================
```

### Detailed Justification

1. **Why the experiment is NOT "COMPROMISED":**
   - Under the audit definition, *COMPROMISED* occurs when *"Test data was used for model selection, tuning, or iterative decision-making, so test metrics are no longer an unbiased final estimate."*
   - In Task 12.6, test data was **never** used to select hyperparameters, tune thresholds, prune feature sets, or choose a winning model.
   - The test set was accessed strictly at the very end of model execution via `.predict(X_te)` as an out-of-sample forward evaluation. The resulting test metrics remain completely valid and unbiased out-of-sample performance estimates for each respective frozen model.
2. **Why the experiment has "LIMITATIONS":**
   - The experimental protocol stated that candidate models should be compared on validation/walk-forward folds, and at most **one selected model per target** should be evaluated on the final test set.
   - In `train_purged_tournament.py`, all four candidate models (plus baselines) were evaluated on the test set automatically inside a batch loop and presented side-by-side in the reporting tables.
   - While no selection decisions were made using test data, evaluating multiple candidate models on the final test set constitutes multiple testing across the final test partition.

---

## 8. Recommended Next Action

To ensure strict adherence to single-model test isolation in future tasks:
1. **Decouple Tournament Training from Test Evaluation:**
   - Script 1 (`train_and_validate.py`): Fits candidate models on train, evaluates on validation / purged walk-forward, logs validation ranking, and isolates **one single champion model**.
   - Script 2 (`evaluate_test_champion.py`): Takes strictly the isolated champion model artifact and evaluates it against the final test set once.
2. **Formalize Champion Selection Gate:**
   - In Task 12.6, based strictly on Validation & Purged Walk-Forward metrics:
     - Target A Champion: **Logistic Regression** (Val Acc: 57.03%, WF Acc: 57.50%).
     - Target B Champion: **LightGBM** (Val Acc: 43.49%, WF Acc: 42.20%).
   - If single-model test evaluation is enforced retroactively, only Logistic Regression (Target A) and LightGBM (Target B) should be retained as the designated test benchmarks, with other model test rows designated as supplementary exploratory diagnostics.
