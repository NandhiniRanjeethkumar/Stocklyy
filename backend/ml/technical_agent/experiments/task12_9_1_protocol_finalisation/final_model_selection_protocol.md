# Final Model Selection, Fitting & Test-Isolation Protocol (Task 12.9.1)

**Status:** FINAL LOCKED PROTOCOL  
**Replaces:** `task12_9_experimental_protocol/model_selection_protocol.md` (with corrections from Task 12.9.1 Issues 1–6)

---

## 1. Corrected Three-Tier Feature Group Architecture (Issue 1)

| Group | Count | Columns | Role in Task 12.10 | Permitted on `TEST`? |
| :--- | :---: | :--- | :--- | :---: |
| **Group A — Primary Feature Set** | **15** | `Daily_Return`, `Log_Return`, `Intraday_Return`, `Price_Range`, `Close_to_SMA_10`, `Close_to_SMA_20`, `Close_to_SMA_50`, `RSI_14`, `ATR_Pct_14`, `BB_Width`, `BB_PctB`, `Vol_20D`, `Volume_Ratio_20`, `Nifty50_Return`, `IndiaVIX_Daily_Change` | **Primary Experiment:** Tests pooled cross-stock predictability using verified ratio, return, first-difference, oscillator, and relative-volatility features. | **YES — Frozen Champions Only (`1` Binary + `1` 3-Class)** |
| **Group B — Macro Context Ablation** | **16** | Group A (`15`) + `IndiaVIX_Close` | **Controlled Ablation:** Tests on `TRAIN` + Walk-Forward `VAL` whether the absolute VIX volatility level adds signal beyond Group A. | **NO** (evaluated strictly on `TRAIN` + WF-`VAL`) |
| **Group C — Full Feature Ablation** | **33** | Group B (`16`) + `16` unnormalised level features + `Macro_Imputed_Flag` | **Diagnostic Ablation:** Quantifies `Symbol` fingerprinting and level-drift overfitting on `TRAIN` + Walk-Forward `VAL`. | **NO** (evaluated strictly on `TRAIN` + WF-`VAL`) |

*Diagnostic Metadata Rule:* `Macro_Imputed_Flag` remains diagnostic metadata for the primary protocol and is excluded from Groups A and B.

---

## 2. Exact Purged Walk-Forward Fold Schedule (Issue 3)

All folds sit strictly inside `TRAIN` (`2014-01-02`..`2020-12-31`) + `PURGE_1` (`2021-01-01`..`2021-01-07`) + `VAL` (`2021-01-08`..`2022-06-24`). Verified against `metadata.csv` (`walk_forward_fold_definitions.csv`):

| Fold | Train Dates / Rows | Purged Dates (5 Sessions) | Validation Dates / Rows | Last Train $t+5$ Date < Val Start? |
| :--- | :--- | :--- | :--- | :---: |
| **WF-Fold 1** | `2014-01-02`..`2017-07-07` (`856`d / `8,560` rows) | `2017-07-10`..`2017-07-14` (`5`d / `50` rows) | `2017-07-17`..`2019-04-08` (`425`d / `4,250` rows) | **YES** (`2017-07-14` < `2017-07-17`) |
| **WF-Fold 2** | `2014-01-02`..`2019-04-08` (`1,286`d / `12,860` rows) | `2019-04-09`..`2019-04-15` (`5`d / `50` rows) | `2019-04-16`..`2020-12-31` (`421`d / `4,210` rows) | **YES** (`2019-04-15` < `2019-04-16`) |
| **WF-Fold 3 (`VAL`)** | `2014-01-02`..`2020-12-31` (`1,712`d / `17,120` rows) | `2021-01-01`..`2021-01-07` (`5`d / `50` rows) | `2021-01-08`..`2022-06-24` (`362`d / `3,620` rows) | **YES** (`2021-01-07` < `2021-01-08`) |

- All 10 stocks share identical trading dates in every fold (`all_10_stocks_share_exact_dates = TRUE`).
- `PURGE_2` (`2022-06-27`..`2022-07-01`, `5`d / `50` rows) separates `VAL` from `TEST` (`2022-07-04`..`2023-12-29`, `369`d / `3,690` rows).

---

## 3. Explicit 5-Step Selection, Freezing & Final Fitting Rule (Issue 4)

To eliminate any ambiguity between `TRAIN`-only champion fitting and `TRAIN+VAL` refitting, this protocol locks **STRICT `TRAIN`-ONLY FINAL FITTING**:

1. **Step 1 — Purged Walk-Forward Model Selection (Group A):** Evaluate all 5 model families (`LogisticRegression` with train-only `StandardScaler`, `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier`, `LGBMClassifier`) across `[WF-Fold 1, WF-Fold 2, WF-Fold 3 (Official VAL)]`.
2. **Step 2 — Single `VAL` Evaluation Check:** Inspect `WF-Fold 3 (VAL)` metrics alongside mean `[WF-Fold 1..3]` metrics strictly once for selection using the locked tie-breaker hierarchy (Binary: `Balanced Accuracy` $\rightarrow$ `ROC-AUC` $\rightarrow$ `VAL` cross-stock mean `Balanced Accuracy` $\rightarrow$ lower WF std $\rightarrow$ simpler model; 3-Class: `Macro F1` $\rightarrow$ `Balanced Accuracy` $\rightarrow$ `VAL` cross-stock mean `Macro F1` $\rightarrow$ lower WF std $\rightarrow$ simpler model).
3. **Step 3 — Complete Configuration Freeze:** Freeze exactly **1 binary champion** and **1 three-class champion** from Group A (including model family, hyperparameters, preprocessing pipeline, and decision threshold `0.5`/argmax).
4. **Step 4 — Explicit Approved Final Fit (`TRAIN`-Only):** Fit each frozen champion **strictly on `TRAIN` (`17,120` rows, `2014-01-02`..`2020-12-31`)**. Refitting on `TRAIN + VAL` is **explicitly rejected**.
   - **Consequences Documented:**
     - *Benefit:* Exact same trained model weights evaluated on `VAL` (`WF-Fold 3`) are evaluated on `TEST`, guaranteeing clean `VAL`-to-`TEST` comparability without overfitting `VAL` into model weights or shortening the `367`-session temporal separation (`VAL` + `PURGE_2`).
     - *Trade-off:* Excludes the `362` more recent `VAL` dates (`2021-01-08`..`2022-06-24`, `17.5%` of pre-test history) from final champion weights, assuming concept stability or accepting regime-shift measurement between 2021–2022 (`VAL`) and 2022–2023 (`TEST`).
5. **Step 5 — One-Shot `TEST` Evaluation:** Evaluate the 2 frozen Group A champions and the 7 fixed pre-registered baselines on `TEST` (`3,690` rows) **exactly once**.

---

## 4. Strict `TEST` Isolation Rules (Issue 6)

On the held-out `TEST` partition (`2022-07-04`..`2023-12-29`, `3,690` rows):
1. **Permitted ML Evaluations on `TEST`:** **EXACTLY TWO** ML models:
   - The **1 frozen binary champion** (`Target_5D`) from **Group A (`15` features)**.
   - The **1 frozen three-class champion** (`Target_3Class_Num`) from **Group A (`15` features)**.
2. **Permitted Baseline Evaluations on `TEST`:** Only the **7 pre-registered non-ML baselines** (`B_5D_Majority`, `B_5D_AlwaysUP`, `B_5D_Prev1D_Mom`, `B_5D_Past5D_Mom`, `B_3C_Majority`, `B_3C_DetMomentum`, `B_3C_ClassFreq`).
3. **Strictly Prohibited on `TEST`:**
   - **NO** other Group A candidate ML models may be evaluated on `TEST`.
   - **NO** Group B (`16` features) or Group C (`33` features) ML models may be evaluated on `TEST` inside Task 12.10 (Groups B and C are restricted strictly to `TRAIN` + Walk-Forward `VAL` diagnostic comparisons).
   - **NO** feature group, feature count, model family, threshold, or hyperparameter may be selected, revised, or re-evaluated using `TEST`.

---

## 5. Evaluation Metrics, Multi-Stock Breakdown & Causal Regime Caveats

- **Binary (`Target_5D`):** `Balanced Accuracy` (primary), `Accuracy`, `Precision`, `Recall`, `F1`, `ROC-AUC`, `Confusion Matrix`, actual vs. predicted `UP/DOWN` distributions.
- **3-Class (`Target_3Class_Num`):** `Macro F1` (primary), `Balanced Accuracy`, `Accuracy`, per-class `Precision/Recall/F1`, `Weighted F1`, `Confusion Matrix`, class distributions.
- **Multi-Stock Reporting:** Pooled overall + per-stock across all **10** equities (`Mean`, `Median`, `Std`, `IQR`, `Min`, `Max`, stock win-rate vs. best non-ML baseline).
- **Regime Evaluation & Limitations:** `IndiaVIX_Close` terciles (`LOW_VIX`, `MEDIUM_VIX`, `HIGH_VIX`) computed strictly from `TRAIN` (`2014–2020`). Note limitation: because `TEST` (`2022–2023`) had substantially lower volatility (`IndiaVIX_Close` mean `14.06` vs `17.52` in `TRAIN`), `TEST` observations skew heavily toward the `LOW_VIX` tercile, reducing `HIGH_VIX` sample sizes in `TEST` without violating causality.
