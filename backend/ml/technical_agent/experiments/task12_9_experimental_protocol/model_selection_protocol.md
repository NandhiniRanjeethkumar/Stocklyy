# Model Selection, Preprocessing & Evaluation Protocol (Task 12.9 Locked Protocol)

**Status:** LOCKED FOR TASK 12.10  
**Parent Experiments:** Task 12.6 / 12.6.1 / 12.8.2 / 12.8.3  

---

## 1. Controlled Feature Ablation Architecture (Step 2)

To resolve Task 12.8.3 Finding **AUD-01** scientifically without compromising the primary experiment:

| Experiment ID | Role | Feature Count | Feature Source | Purpose |
| :--- | :--- | :---: | :--- | :--- |
| **Experiment A (Primary)** | **Primary Scientific Experiment** | **16** | `primary_feature_set.json["primary_features"]` | Tests whether scale-normalised, causal time-$t$ technical & macro ratio/return features contain pooled cross-stock predictive signal. |
| **Experiment B (Secondary)** | **Diagnostic Ablation Only** | **33** | `primary_feature_set.json["secondary_ablation_features"]` | Measures the effect of adding the 16 unnormalised price/rupee/volume/index level features and `Macro_Imputed_Flag`. |

### Strict Governance Rule Between Experiment A and Experiment B
- **Experiment B MUST NOT replace Experiment A** as the primary model/result based on `VAL` or `TEST` performance.
- **Why Level Features Are Diagnostic-Only:** Audit 1 (`feature_semantic_audit.csv`) verified **31.80x–36.53x** cross-stock mean scale ratios (`Adj_Close` ₹191.76 vs. ₹6,098.50; `Adj_Volume` 717k vs. 26.2M) and **~2x** `TRAIN` $\rightarrow$ `TEST` upward drift (`Nifty50_Close` `9,532.94` $\rightarrow$ `18,467.43`). In pooled models, level features allow tree splits to fingerprint individual `Symbol` identities in `TRAIN` and fail to extrapolate out-of-range prices in `TEST`.
- **Execution Order:** Experiment A completes model selection and frozen `TEST` evaluation first. Experiment B runs afterward on identical folds/splits strictly to quantify whether level features cause overfitting, symbol memorization, or `TRAIN`-to-`TEST` degradation.

---

## 2. Locked Data Splits & Leakage Controls (Steps 3–4)

Verified directly against `task12_8_2_remediation/metadata.csv` and `targets_y.csv` (`24,530` total rows = `10` stocks $\times$ `2,453` master trading dates):

| Partition | Total Rows | Unique Dates | First Date | Last Date | Target_5D UP % | Target_3Class (D / N / U %) | Role |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `TRAIN` | 17,120 | 1,712 | `2014-01-02` | `2020-12-31` | 53.83% | 25.59 / 41.80 / 32.61 | Model fitting & scaler estimation |
| `PURGE_1` | 50 | 5 | `2021-01-01` | `2021-01-07` | 82.00% | 14.00 / 18.00 / 68.00 | **Excluded** 5-session label embargo |
| `VAL` | 3,620 | 362 | `2021-01-08` | `2022-06-24` | 51.93% | 27.46 / 39.81 / 32.73 | Final walk-forward selection split |
| `PURGE_2` | 50 | 5 | `2022-06-27` | `2022-07-01` | 70.00% | 12.00 / 40.00 / 48.00 | **Excluded** 5-session label embargo |
| `TEST` | 3,690 | 369 | `2022-07-04` | `2023-12-29` | 56.91% | 24.66 / 39.24 / 36.10 | **Locked** one-shot champion evaluation |

### Mandatory Invariants
1. **No Random Splits:** Dates are never shuffled. All 10 stocks on date $t$ share the identical `Split` label.
2. **5-Session Purge Preserved:** Both between walk-forward CV folds and between `TRAIN`/`VAL` and `VAL`/`TEST`, exactly 5 master trading dates are purged so $(t, t+5)$ forward-return horizons never overlap evaluation dates.
3. **Train-Only Fitting:** All scalers, class weights, or threshold calibrators are fitted solely on the training slice of each fold/split.
4. **Target Isolation:** `Target_5D` (primary) and `Target_3Class_Num` (secondary, `0=DOWN, 1=NEUTRAL, 2=UP`) are trained and selected independently.

---

## 3. Model Tournament Specification (Step 6)

A compact, scientifically justified set of **5 model families** covering linear parametric models, variance-reducing bagging ensembles, and gradient-boosted decision trees (all verified installed in `./backend/venv/bin/python`: `scikit-learn 1.9.1`, `lightgbm 4.7.0`):

| Model | Library Class | Scientific Rationale for Inclusion | Preprocessing (Train-Only) | Overfitting Risk & Controls | Complexity | Pooled Panel Suitability |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Logistic Regression** | `sklearn.linear_model.LogisticRegression` | Interpretable linear baseline with L2 regularization; tests linear separability of ratio features. | Mandatory `StandardScaler` fitted on train slice only. | Low; controlled via `C` (`0.01`, `0.1`, `1.0`) and `class_weight='balanced'` ablation option. | $O(N \cdot d)$ fast. | High for Experiment A (normalised ratios); sensitive to outliers/skew in Experiment B. |
| **2. Random Forest** | `sklearn.ensemble.RandomForestClassifier` | Non-linear bagging ensemble robust to feature scaling and collinearity across ratios (`SMA` ratios, `RSI`, `BB`). | None required (tree splits invariant to monotonic scaling). | Moderate; controlled via shallow `max_depth` (`4`, `6`, `8`) and `min_samples_leaf` (`20`, `50`). | $O(T \cdot N \log N \cdot \sqrt{d})$. | High for Experiment A; vulnerable to `Symbol` fingerprinting on raw levels in Experiment B. |
| **3. Extra Trees** | `sklearn.ensemble.ExtraTreesClassifier` | Randomized split thresholds further reduce variance on noisy financial return features compared to greedy RF splits. | None required. | Low-Moderate; randomized thresholds resist overfitting isolated noise spikes (`max_depth` `4`–`8`, `min_samples_leaf` `20`–`50`). | Faster than RF ($O(T \cdot N \cdot \sqrt{d})$). | High; strong regularizer against single-stock noise memorization. |
| **4. Histogram Gradient Boosting** | `sklearn.ensemble.HistGradientBoostingClassifier` | Native scikit-learn histogram GBDT; captures shallow feature interactions (e.g., `IndiaVIX` $\times$ `RSI_14`) cleanly. | None required. | Moderate-High; controlled via low learning rate (`0.03`, `0.05`), shallow trees (`max_leaf_nodes=15, 31`), `l2_regularization`, and early stopping on inner chronological slice or fixed shallow iterations (`max_iter=150`). | Fast $O(B \cdot N \cdot d)$ binned splits. | High for Experiment A; strong diagnostic contrast in Experiment B. |
| **5. LightGBM** | `lightgbm.LGBMClassifier` (`4.7.0` verified) | Leaf-wise GBDT benchmark used in prior Task 12.6 single-stock experiments, enabling direct comparison from single-stock to multi-stock panel. | None required. | High if unconstrained; strictly bounded via `max_depth` (`3`, `4`), `num_leaves` (`7`, `15`), `min_child_samples` (`50`, `100`), `subsample=0.8`, `colsample_bytree=0.8`, `reg_lambda=5.0`. | Very fast $O(N \cdot d)$. | High when strictly regularized. |

*(Note: KNN from Task 12.6 is excluded because Euclidean distance across 16–33 financial ratios/volatility metrics degrades in pooled multi-stock panels and scales poorly as $O(N^2)$ at inference.)*

---

## 4. Evaluation Metrics (Step 7)

### 4.1 Binary Classification (`Target_5D`)
- **Primary Selection Metric:** `Balanced Accuracy` $= \frac{1}{2}(\text{TPR} + \text{TNR})$ *(prevents majority-class `53.8%`–`56.9%` inflation from masking DOWN failure)*.
- **Mandatory Logged Metrics:** `Accuracy`, `Balanced Accuracy`, `Precision` (UP class), `Recall` (UP class), `F1` (UP class), `ROC-AUC`, `Confusion Matrix` ($2 \times 2$), and predicted vs. actual `UP/DOWN` class distributions.

### 4.2 Three-Class Classification (`Target_3Class`)
- **Primary Selection Metric:** `Macro F1` $= \frac{1}{3}(F1_{\text{DOWN}} + F1_{\text{NEUTRAL}} + F1_{\text{UP}})$ *(requires predictive skill across all three regimes without collapsing into `NEUTRAL`)*.
- **Mandatory Logged Metrics:** `Accuracy`, `Balanced Accuracy`, per-class `Precision / Recall / F1` (`DOWN`, `NEUTRAL`, `UP`), `Macro F1`, `Weighted F1`, `Confusion Matrix` ($3 \times 3$), and predicted vs. actual class distributions.

---

## 5. Multi-Stock & Regime Evaluation Protocol (Step 8)

To guarantee that strong performance on 1–2 high-beta stocks cannot mask failure across the remaining cohort:
1. **Pooled Overall Metrics:** Computed across all evaluation rows (`N_dates * 10`).
2. **Per-Stock Breakdown (All 10 Symbols):** Filter predictions by `metadata["Symbol"]` and compute every locked metric separately for each of the 10 symbols (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `MARUTI.NS`, `SUNPHARMA.NS`, `LT.NS`).
3. **Cross-Stock Summary Statistics:** Report `Mean`, `Median`, `Std`, `Min`, `Max`, `IQR`, and **Stock Win Rate vs. Best Non-ML Baseline** (e.g., fraction of the 10 stocks where the ML champion beats each stock's own Majority/Momentum baseline on `Balanced Accuracy` / `Macro F1`). Because every symbol has identical dates (`1,712` Train, `362` Val, `369` Test), cross-stock comparisons have equal sample sizes ($n$ per stock) and zero sample-count imbalance.
4. **Chronological Period Breakdown:** Report metrics across each walk-forward fold (`Fold 1`, `Fold 2`, `Fold 3/VAL`) and yearly/half-yearly segments inside `TEST` (strictly post-freeze reporting).
5. **Causal Volatility-Regime Breakdown:** Define `LOW_VIX`, `MEDIUM_VIX`, and `HIGH_VIX` regimes using fixed `33.3%` and `66.7%` quantiles of `IndiaVIX_Close` **computed strictly on `TRAIN` (`2014-01-02` to `2020-12-31`)**. Because `IndiaVIX_Close_t` is known at session $t$ close and thresholds are frozen on `TRAIN`, regime tagging introduces zero leakage.

---

## 6. Purged Expanding Walk-Forward Validation & Selection Rules (Step 9)

### 6.1 Purged Expanding Fold Schedule (Strictly Inside `TRAIN` + `VAL`)
Master calendar indices `0..2078` (`TRAIN` `0..1711`, `PURGE_1` `1712..1716`, `VAL` `1717..2078`):

| Fold | Train Date Indices | Train Dates / Rows | Purge Buffer (5 Dates) | Validation Date Indices | Validation Dates / Rows |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **WF-Fold 1** | `0 .. 855` | `856` dates (`8,560` rows) | `856 .. 860` (`50` rows) | `861 .. 1285` | `425` dates (`4,250` rows) |
| **WF-Fold 2** | `0 .. 1285` | `1,286` dates (`12,860` rows) | `1286 .. 1290` (`50` rows) | `1291 .. 1711` | `421` dates (`4,210` rows) |
| **WF-Fold 3 (Official VAL)** | `0 .. 1711` (`TRAIN`) | `1,712` dates (`17,120` rows) | `1712 .. 1716` (`PURGE_1`, `50` rows) | `1717 .. 2078` (`VAL`) | `362` dates (`3,620` rows) |

*Note: Within each fold's training slice, a bounded pre-registered configuration grid (at most 2–3 regularization presets per model family) may be compared across WF-Fold 1 & WF-Fold 2 + WF-Fold 3 (`VAL`) strictly before locking the champion configuration.*

### 6.2 Exact Champion Selection & Tie-Breaking Rules
For each target (`Target_5D` and `Target_3Class`) within **Experiment A (Primary)**:
1. **Binary (`Target_5D`) Selection Hierarchy:**
   - **Step 1:** Mean Walk-Forward `Balanced Accuracy` across `[WF-Fold 1, WF-Fold 2, WF-Fold 3 (VAL)]` — **subject to beating the best non-ML baseline mean Balanced Accuracy** and avoiding single-class collapse (predicted minority class share $\ge 10\%$ on `VAL`).
   - **Tie-Breaker 1** (if mean `Balanced Accuracy` differs by `< 0.0025` / `0.25 pp`): Higher mean Walk-Forward `ROC-AUC`.
   - **Tie-Breaker 2:** Higher **Cross-Stock Mean `Balanced Accuracy`** on `WF-Fold 3 (VAL)` (ensures broad cross-stock generalization).
   - **Tie-Breaker 3:** Lower cross-fold standard deviation of `Balanced Accuracy`, then simpler model family (`LogisticRegression` < `ExtraTrees` < `RandomForest` < `HistGB` < `LightGBM`).
2. **Three-Class (`Target_3Class`) Selection Hierarchy:**
   - **Step 1:** Mean Walk-Forward `Macro F1` across `[WF-Fold 1, WF-Fold 2, WF-Fold 3 (VAL)]` — **subject to non-degenerate class coverage** (all 3 classes receive $\ge 5\%$ predicted share on `VAL`).
   - **Tie-Breaker 1** (if mean `Macro F1` differs by `< 0.0025`): Higher mean Walk-Forward `Balanced Accuracy`.
   - **Tie-Breaker 2:** Higher **Cross-Stock Mean `Macro F1`** on `WF-Fold 3 (VAL)`.
   - **Tie-Breaker 3:** Lower cross-fold standard deviation of `Macro F1`, then simpler model family.

*(What if NO ML model beats the best non-ML baseline on walk-forward/VAL? The protocol still freezes the top-ranked ML candidate for a single pre-registered `TEST` confirmation check AND explicitly records that it failed to outperform non-ML baselines during model selection—preventing post-hoc switching to another model on `TEST`.)*

---

## 7. Isolated Test-Set Protocol & Task 12.6 Correction (Step 10)

### 7.1 Clarification of Prior Task 12.6 Limitation
In Task 12.6 (`train_purged_tournament.py`), a batch loop evaluated **all 4 candidate models** (Logistic Regression, Random Forest, KNN, LightGBM) on `TEST` for both targets. Although Task 12.6.1 confirmed no test leakage into model fitting or selection, evaluating all candidates on `TEST` violated the single-champion protocol and inflated multiple-testing comparison risk.

### 7.2 Mandatory Task 12.10 Test-Set Protocol
1. Compute `TRAIN`/`VAL`/walk-forward metrics across all 5 candidate model families and select **exactly ONE champion model per target** (`1` binary champion, `1` three-class champion) using Section 6.2 rules.
2. **Freeze** the selected champion's hyperparameters, preprocessing pipeline (`StandardScaler` if Logistic Regression), and fit on `TRAIN` (`17,120` rows, `2014-01-02`..`2020-12-31`). *(Note: fitting on `TRAIN` rather than `TRAIN+VAL` preserves exact `PURGE_2` isolation and allows consistent `VAL` vs `TEST` comparison; or if an optional refit on `TRAIN + PURGE_1 + VAL` is desired, wait — **NO**: `TRAIN` + `VAL` refitting must still respect `PURGE_2`! Keeping the primary locked champion fitted on `TRAIN` (`17,120` rows) AND/OR specifying `TRAIN` fit as standard guarantees clean comparability between `VAL` and `TEST` and prevents `VAL` overfitting from leaking into `TEST` weights. Let's lock **fit on `TRAIN` (`17,120` rows)** as the mandatory frozen configuration!)*
3. Evaluate **ONLY that 1 frozen champion per target** (alongside the fixed non-ML baselines) on `TEST` (`3,690` rows, `2022-07-04`..`2023-12-29`).
4. **NEVER** re-select, re-tune, adjust decision thresholds, or run alternative models after observing `TEST` results. Any modification constitutes a brand-new pre-registered experiment.
5. For **Experiment B (Secondary 33-Feature Ablation)**: Evaluate ONLY the same champion architecture (retrained on `TRAIN` with the 33-feature set) or record Experiment B's diagnostic comparison strictly in a separate ablation table that **cannot override** Experiment A's champion or headline verdict.

---

## 8. Feature Scaling, Preprocessing & Missingness Policy (Step 11)

| Rule Area | Locked Specification |
| :--- | :--- |
| **Column Selection** | Strictly explicit loading via `primary_feature_set.json["primary_features"]` (`16` features) for Experiment A and `secondary_ablation_features` (`33` features) for Experiment B. Automatic `select_dtypes` or `df.drop(...)` selection is **STRICTLY PROHIBITED**. |
| **Models Requiring Scaling** | `LogisticRegression` ONLY (`sklearn.preprocessing.StandardScaler` wrapped inside `sklearn.pipeline.Pipeline`). |
| **Tree Models** | `RandomForestClassifier`, `ExtraTreesClassifier`, `HistGradientBoostingClassifier`, `LGBMClassifier` receive raw unscaled feature values (monotonic split invariance). |
| **Train-Only Fitting** | Inside every walk-forward fold and final `TRAIN` fit, `StandardScaler.fit(X_train_fold)` is called strictly on training indices; validation and `TEST` slices use `.transform()` only. |
| **Treatment of `Macro_Imputed_Flag`** | **Excluded** from Experiment A's 16 predictive features (treated as diagnostic/metadata only due to `0.058%` Train prevalence per AUD-05). Included only inside Experiment B's full-33 diagnostic ablation. |
| **Missing / Non-Finite Values** | Pre-flight guard must assert `X.isnull().sum().sum() == 0` and `np.isfinite(X.to_numpy()).all()`. If any `NaN` or `±inf` is encountered, **abort execution immediately** (no runtime imputation). |

---

## 9. Stock Identity, Survivorship & Generalization Limitations (Step 12)

1. **Static 10-Stock Blue-Chip Cohort:** The panel tracks 10 large-cap Indian equities (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `MARUTI.NS`, `SUNPHARMA.NS`, `LT.NS`) over `2014–2023`. It does not represent mid-cap, small-cap, or illiquid NSE equities.
2. **Cohort Selection & Survivorship Caveats:** Per Task 12.8.2 corrected notes, `₹10 Crore/day` median turnover was verified on 2013 pre-sample data, sector caps ($\le 2$ per sector across 7 sectors) were verified, and `TATAMOTORS.NS` (Yahoo 404) was replaced by `MARUTI.NS`. However, exchange-wide 2013 Top-50 ranking is **UNVERIFIED** and Jan 1, 2014 NIFTY 50 membership is **ASSUMED**. Because `TATAMOTORS.NS` was excluded due to data unavailability and all 10 final stocks survived smoothly through 2023, subtle survivorship/selection bias remains.
3. **Indirect Symbol Fingerprinting vs. Pooled Learning:** Excluding `Symbol` and the 16 unnormalised level features prevents trivial ticker memorization in Experiment A, forcing models to learn cross-stock price/volatility structure (`16` stationary ratios/oscillators). Even then, pooled models share identical daily macro rows (`Nifty50_Return`, `IndiaVIX_Close`, `IndiaVIX_Daily_Change`) across all 10 stocks, creating cross-sectional residual correlation on each date $t$.
4. **Non-Generalizability:** Any positive or negative predictive finding from Task 12.10 applies strictly to this 10-stock large-cap Indian equity panel over `2014–2023` and **must not** be generalized automatically to the broader NSE market, delisted stocks, or intraday/live trading without accounting for transaction costs and out-of-cohort testing.
