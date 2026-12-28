# Task 12.11 — Three-Class Model Diagnostic Investigation Report

**Date:** 2026-12-01  
**Investigation Type:** Strictly Read-Only Post-Hoc Diagnostic  
**Output Directory:** `backend/ml/technical_agent/experiments/task12_11_three_class_diagnostics/`  
**Subject Model:** Frozen Group A Three-Class Champion `RF_d7_l25_bal` (`champion_3c_group_a.joblib`)  

---

## 1. Executive Summary & Root-Cause Findings

This read-only diagnostic investigated why the frozen Task 12.10 three-class champion (`RF_d7_l25_bal`, `RandomForestClassifier` trained strictly on `TRAIN`) experienced weak `TEST` generalization (`Macro F1`: `0.3872` `VAL` $\rightarrow$ `0.3355` `TEST`) and a severe collapse in `NEUTRAL`-class recall (`46.98%` `VAL` $\rightarrow$ **`14.36%` `TEST`**). Zero models were retrained, tuned, or altered.

### Primary Root Causes Established From Existing Artifacts
1. **Volatility-Metric Accuracy Clarification (`VAL` vs. `TRAIN`):** Task 12.10's summary wording referenced `1.62%` $\rightarrow$ `1.15%`. Exact audit of `Vol_20D` shows **`1.6182%`** was the **`TRAIN`** mean, whereas **`VAL`** mean `Vol_20D` was **`1.5714%`** (`median 1.5128%`) and **`TEST`** mean `Vol_20D` dropped **`-26.7%`** vs. `VAL` to **`1.1519%`** (`median 1.1053%`; two-sample KS `D = 0.3996, p = 3.77e-261`).
2. **True `NEUTRAL` Prevalence Did Not Collapse — The Threshold Adapted Self-Consistently:** Because `Target_3Class` scales its boundary linearly with `Vol_20D` ($\theta_t = 0.5 \cdot \text{Vol\_20D}_t \cdot \sqrt{5}$), `Threshold_5D` dropped identically from `1.7569%` (`VAL`) to `1.2879%` (`TEST`). The ratio $|\text{Forward\_Return\_5D}| / \text{Threshold\_5D}$ stayed virtually constant (`1.7054` `TRAIN`, `1.7105` `VAL`, `1.7101` `TEST`), so **actual `NEUTRAL` prevalence remained stable (`41.80%` `TRAIN` $\rightarrow$ `39.81%` `VAL` $\rightarrow$ `39.24%` `TEST`)**.
3. **Why `NEUTRAL` Recall Collapsed (`46.98%` $\rightarrow$ `14.36%`) — Learned Volatility-Level Gating + `class_weight="balanced"`:**
   - Nearly half (**`98 / 200 = 49.0%`**) of all root nodes in `champion_3c_group_a.joblib` split directly on the three trailing volatility features (`Vol_20D = 35`, `BB_Width = 33`, `ATR_Pct_14 = 30`).
   - Simultaneously, `class_weight="balanced"` on `TRAIN` downweighted `NEUTRAL` (`0.7974x`) relative to `DOWN` (`1.3026x`) and `UP` (`1.0223x`).
   - Inside `TRAIN`, high-volatility rows (`Q4 > 1.86%`) had `51.82%` true `NEUTRAL` rate, whereas low-volatility rows (`Q1 <= 1.16%`) had `33.15%` true `NEUTRAL` rate. After `0.797x` balanced downweighting, `RF_d7_l25_bal` assigned `Q1` rows a mean `p_NEUTRAL = 0.2741` vs. `p_DOWN = 0.3617` and `p_UP = 0.3642` — predicting `NEUTRAL` on **`0.07%`** of `TRAIN Q1` rows (`0.14%` recall)!
   - In `VAL`, `55.41%` of rows sat in `Q3/Q4` (`Vol_20D > 1.44%`), allowing `RF_d7_l25_bal` to predict `NEUTRAL` on `38.01%` of `VAL` rows (`46.98%` recall).
   - In `TEST`, because realized volatility compressed sharply, **`56.88%`** (`2,099 / 3,690`) of `TEST` rows fell into `Q1` (`0.00%` `NEUTRAL` predictions, `0.00%` recall) and **`26.18%`** (`966 / 3,690`) fell into `Q2` (`6.63%` `NEUTRAL` predictions, `6.64%` recall) — pushing **`83.06%`** of `TEST` into low-volatility leaves that systematically refuse to predict `NEUTRAL`!

---

## 2. Class Distribution Analysis & Statistical Tests

### 2.1 Counts & Percentages Across Splits and Walk-Forward Folds (`class_distribution_by_period.csv`)

| Partition Type | Partition Name | Date Range | Total $n$ | DOWN (0) Count (%) | NEUTRAL (1) Count (%) | UP (2) Count (%) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| Official Split | `TRAIN` | `2014-01-02`..`2020-12-31` | 17,120 | 4,381 (25.59%) | 7,157 (41.80%) | 5,582 (32.61%) |
| Official Split | `VAL` | `2021-01-08`..`2022-06-24` | 3,620 | 994 (27.46%) | 1,441 (39.81%) | 1,185 (32.73%) |
| Official Split | `TEST` | `2022-07-04`..`2023-12-29` | 3,690 | 910 (24.66%) | 1,448 (39.24%) | 1,332 (36.10%) |
| WF Slice | `WF-Fold 1 [Train]` | `2014-01-02`..`2017-07-07` | 8,560 | 2,139 (24.99%) | 3,563 (41.62%) | 2,858 (33.39%) |
| WF Slice | `WF-Fold 1 [Val]` | `2017-07-17`..`2019-04-08` | 4,250 | 1,073 (25.25%) | 1,795 (42.24%) | 1,382 (32.52%) |
| WF Slice | `WF-Fold 2 [Train]` | `2014-01-02`..`2019-04-08` | 12,860 | 3,220 (25.04%) | 5,374 (41.79%) | 4,266 (33.17%) |
| WF Slice | `WF-Fold 2 [Val]` | `2019-04-16`..`2020-12-31` | 4,210 | 1,151 (27.34%) | 1,766 (41.95%) | 1,293 (30.71%) |

### 2.2 Formal Statistical Significance Tests (`class_distribution_chi2_tests.csv`)
Pearson's Chi-square ($\chi^2$) test of independence was run on raw `(Split x Target_3Class_Num)` contingency tables:

| Comparison | $\chi^2$ Statistic | Degrees of Freedom | $p$-value | Cramér's $V$ |
| :--- | :---: | :---: | :---: | :---: |
| All Splits (`TRAIN` vs. `VAL` vs. `TEST`) | 24.0037 | 4 | `0.000080` | 0.0222 |
| `TRAIN` vs. `VAL` | 6.9196 | 2 | `0.031436` | 0.0183 |
| `VAL` vs. `TEST` | 11.6388 | 2 | `0.002969` | 0.0399 |
| `TRAIN` vs. `TEST` | 16.9994 | 2 | `0.000204` | 0.0286 |

**Methodological Interpretation & Independence Caveat:** Under standard i.i.d. Chi-square assumptions, $p < 0.003$ reflects mild class-proportion shifts driven primarily by `TEST` having slightly more `UP` (`36.10%` vs `32.73%` in `VAL`) and slightly fewer `DOWN` (`24.66%` vs `27.46%`), while `NEUTRAL` barely changed (`39.81%` $\rightarrow$ `39.24%`). Crucially, the effect size is **negligible** (Cramér's $V \le 0.04$), and because rows share 5-day overlapping forward horizons and 10 cross-sectionally correlated stocks per date, effective sample size is smaller than $N$, making unadjusted $p$-values anticonservative. **Class-distribution shift in `NEUTRAL` (`-0.57 pp`) cannot explain a `-32.62 pp` drop in `NEUTRAL` recall.**

---

## 3. Target Threshold & Volatility Distribution Audit

Descriptive statistics across splits (`threshold_and_volatility_stats.csv`, `distribution_shift_tests.csv`):

| Variable | Split | Mean | Std | Q25 | Median | Q75 | IQR | Two-Sample KS (`VAL` vs. `TEST`) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Vol_20D` | `TRAIN` | 0.01618 | 0.00764 | 0.01159 | 0.01443 | 0.01858 | 0.00699 | — |
| `Vol_20D` | `VAL` | **0.01571** | 0.00490 | 0.01215 | 0.01513 | 0.01871 | 0.00656 | $D = 0.3996, p = 3.77 \times 10^{-261}$ |
| `Vol_20D` | `TEST` | **0.01152** | 0.00328 | 0.00920 | 0.01105 | 0.01349 | 0.00428 | *(MW-U $p \approx 0$)* |
| `Threshold_5D` | `TRAIN` | 0.01809 | 0.00854 | 0.01296 | 0.01613 | 0.02078 | 0.00782 | — |
| `Threshold_5D` | `VAL` | **0.01757** | 0.00548 | 0.01358 | 0.01691 | 0.02092 | 0.00734 | $D = 0.3996, p = 3.77 \times 10^{-261}$ |
| `Threshold_5D` | `TEST` | **0.01288** | 0.00367 | 0.01029 | 0.01236 | 0.01508 | 0.00479 | — |
| `BB_Width` | `VAL` / `TEST` | 0.1083 / 0.0837 | 0.0482 / 0.0363 | 0.0736 / 0.0572 | 0.1024 / 0.0763 | 0.1322 / 0.1032 | — | $D = 0.2574, p = 7.65 \times 10^{-107}$ |
| `ATR_Pct_14` | `VAL` / `TEST` | 0.0236 / 0.0177 | 0.0049 / 0.0032 | 0.0198 / 0.0154 | 0.0233 / 0.0173 | 0.0270 / 0.0198 | — | $D = 0.5142, p \approx 0$ |
| `IndiaVIX_Close` | `VAL` / `TEST` | 19.10 / 14.06 | 3.99 / 2.93 | 16.13 / 11.63 | 19.15 / 13.22 | 22.18 / 15.94 | — | $D = 0.5244, p \approx 0$ |
| `|Forward_Return_5D| / Threshold_5D` | `TRAIN` / `VAL` / `TEST` | 1.705 / 1.710 / 1.710 | — | 0.565 / 0.601 / 0.613 | 1.247 / 1.289 / 1.341 | — | — | Constant ratio preserves ~39–42% `NEUTRAL` |

---

## 4. Mechanism of `NEUTRAL` Recall Collapse Inside Frozen `RF_d7_l25_bal`

### 4.1 Predicted Probability Shift Across Splits (`champion_probability_shift.csv`)
- `TRAIN`: Mean probs `p_DOWN = 0.3309`, `p_NEUTRAL = 0.3366`, `p_UP = 0.3325` $\rightarrow$ `36.17%` predicted `NEUTRAL`.
- `VAL`: Mean probs `p_DOWN = 0.3299`, `p_NEUTRAL = 0.3367`, `p_UP = 0.3335` $\rightarrow$ `38.01%` predicted `NEUTRAL` (`46.98%` recall).
- `TEST`: Mean probs shifted sharply against `NEUTRAL`: **`p_DOWN = 0.3494`**, **`p_NEUTRAL = 0.2963`**, **`p_UP = 0.3543`** $\rightarrow$ only **`11.22%`** predicted `NEUTRAL` (`14.36%` recall)!

### 4.2 Behavior Stratified by `TRAIN` `Vol_20D` Quartiles (`vol_quartile_behavior.csv`)

| `TRAIN` `Vol_20D` Quartile | `VAL` Share (%) | `VAL` Pred `NEUTRAL` % | `VAL` `NEUTRAL` Recall | `TEST` Share (%) | `TEST` True `NEUTRAL` % | `TEST` Pred `NEUTRAL` % | `TEST` `NEUTRAL` Recall | `TEST` Mean `p_NEUTRAL` |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Q1 Lowest** ($\le 1.16\%$) | 21.99% | 0.25% | 0.00% | **56.88%** | 32.97% | **0.00%** | **0.00%** | 0.2716 |
| **Q2** ($1.16\%..1.44\%$) | 22.60% | 9.41% | 7.87% | **26.18%** | 43.69% | **6.63%** | **6.64%** | 0.3122 |
| **Q3** ($1.44\%..1.86\%$) | 29.89% | 47.69% | 51.19% | 14.04% | 50.97% | 49.03% | 45.08% | 0.3440 |
| **Q4 Highest** ($> 1.86\%$) | 25.52% | 84.52% | 87.29% | **2.90%** | 65.42% | 89.72% | 87.14% | 0.4050 |

Look at `Q1`–`Q4` recall consistency **within** each fixed quartile:
- Conditional on `Vol_20D` quartile, the model's `NEUTRAL` recall did **not** break randomly — in `Q3` (`51.19%` `VAL` vs `45.08%` `TEST`) and `Q4` (`87.29%` `VAL` vs `87.14%` `TEST`) it behaved nearly identically across splits!
- The collapse occurred because the random forest encoded `Vol_20D`, `BB_Width`, and `ATR_Pct_14` as **monotone volatility-level thresholds** (median top-depth splits: `Vol_20D = 1.30%`, `BB_Width = 5.95%`, `ATR_Pct_14 = 1.90%`), combined with `class_weight="balanced"` penalizing `NEUTRAL` (`0.797x`). When **`83.06%`** of `TEST` fell below `1.44%` (`Q1+Q2`), `TEST` triggered almost exclusively the low-`Vol_20D` directional leaves (`0%–6.6%` `NEUTRAL` prediction rate).

### 4.3 Per-Stock Evidence Confirming Volatility-Compression Mechanism (`per_stock_neutral_collapse.csv`)
- **Largest Volatility Drop (`ICICIBANK.NS`):** `Vol_20D` dropped from `1.77%` (`VAL`) to `1.04%` (`TEST`, lowest in cohort) $\implies$ `NEUTRAL` recall fell **`-58.06 pp`** (`60.96%` $\rightarrow$ **`2.90%`**), and `Macro F1` fell to `0.2359` (worst of all 10 stocks).
- **Second Largest Drop (`MARUTI.NS`):** `Vol_20D` fell `1.76%` $\rightarrow$ `1.13%` $\implies$ `NEUTRAL` recall fell **`-48.54 pp`** (`63.82%` $\rightarrow$ `15.28%`).
- **Smallest Volatility Drop (`INFY.NS`):** `INFY.NS` remained elevated in IT volatility during 2022–2023 (`1.47%` `VAL` $\rightarrow$ `1.43%` `TEST`) $\implies$ `NEUTRAL` recall fell only **`-5.05 pp`** (`41.67%` $\rightarrow$ **`36.62%`**), and `Macro F1` remained **`0.4199`**!

---

## 5. Diagnostic Conclusions & Scientific Implications

1. **Structural Feature-Target Coupling Defect:** Including raw trailing volatility levels (`Vol_20D`, `BB_Width`, `ATR_Pct_14`) inside a pooled tree model predicting a **volatility-scaled target** under `class_weight="balanced"` caused trees to partition primarily by **volatility regime level** rather than directional return predictability.
2. **Covariate Shift Sensitivity:** Although `Vol_20D`, `BB_Width`, and `ATR_Pct_14` are scale-invariant *across stocks* (`1.4x` spread), they are **strongly non-stationary across time** (`KS D = 0.26–0.51` between `VAL` and `TEST`), driving severe probability calibration shift (`mean p_NEUTRAL` `0.337` $\rightarrow$ `0.296`).
3. **Why `VAL` Looked Better Than `TEST` (`Macro F1` `0.3872` vs. `0.3355`):** `VAL` (`2021–2022`, mean `Vol_20D = 1.57%`) closely matched `TRAIN` (`1.62%`) in volatility regime occupancy (`55.41%` in `Q3+Q4`), whereas `TEST` (`2022–2023`, mean `Vol_20D = 1.15%`) shifted `83.06%` into `Q1+Q2`.

*(No model changes, retraining, or threshold tuning were performed in this read-only diagnostic task.)*

---

## 6. Diagnostic Artifacts Produced (`task12_11_three_class_diagnostics/`)

- `run_diagnostics.py` (read-only analysis script)
- `class_distribution_by_period.csv`
- `class_distribution_chi2_tests.csv`
- `threshold_and_volatility_stats.csv`
- `distribution_shift_tests.csv`
- `champion_probability_shift.csv`
- `vol_quartile_behavior.csv`
- `per_stock_neutral_collapse.csv`
- `diagnostic_summary.json`
- `task12_11_diagnostic_report.md`
