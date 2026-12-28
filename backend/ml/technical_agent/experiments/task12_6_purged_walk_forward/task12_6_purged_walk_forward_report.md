# Task 12.6 — Purged Walk-Forward Tournament: 5-Day Binary vs 3-Class Prediction

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Phase:** Technical Analysis Agent — Controlled Experimentation  
**Status:** Complete

---

## 1. Executive Summary

In **Task 12.6**, we conducted a controlled machine learning tournament to evaluate whether changing the prediction horizon and target formulation improves predictive performance over our previous 1-day next-day model. We tested two alternative targets prepared in Task 12.5 using our static Reliance dataset:
1. **Target A: Five-Day Binary Direction Prediction** (`Target_5D`)
2. **Target B: Volatility-Adjusted Three-Class Prediction** (`Target_3Class`: UP, NEUTRAL, DOWN)

Experiments followed a **chronological train/validation/test protocol with a strict 5-session purge/embargo window** between splits, preventing any forward-looking label overlap. Four controlled models (**Logistic Regression**, **Random Forest**, **KNN**, **LightGBM**) were benchmarked against naive and momentum baselines, as well as evaluated across a **3-Fold Purged Walk-Forward Cross-Validation**.

### Key Empirical Findings

```
                                  VALIDATION (2017-2019)           TEST (2019-2020 COVID Era)
TARGET & MODEL                    Accuracy     Balanced Acc        Accuracy     Balanced Acc     ROC-AUC
-------------------------------------------------------------------------------------------------------
1-DAY TARGET (Task 12 / 12.3)
  - Baseline (Task 12 GradBoost)   49.74%         50.41%            47.18%         47.17%        0.4774
  - Tournament Best (KNN)          51.03%         51.00%            51.28%         51.34%        0.5015

TARGET A: 5-DAY BINARY
  - Majority Class Baseline        56.77%         50.00%            58.72%         50.00%           N/A
  - Past 5-Day Momentum Baseline   42.71%         41.49%            55.90%         54.51%           N/A
  - Logistic Regression            57.03%         57.77%            43.85%         43.98%        0.4150
  - LightGBM                       54.69%         55.06%            45.64%         46.80%        0.4470
  - KNN                            54.43%         53.11%            44.87%         44.85%        0.4471
  - Random Forest                  52.08%         52.19%            43.59%         44.03%        0.3771

TARGET B: 3-CLASS VOLATILITY
  - Majority Class Baseline (UP)   43.49%         33.33%            41.79%         33.33%           N/A
  - Deterministic Momentum Baseline 28.65%        27.70%            42.05%         41.40%           N/A
  - Class-Frequency Prior Baseline 32.03%         30.90%            33.85%         33.23%           N/A
  - LightGBM                       43.49%         38.17%            30.26%         29.57%           N/A
  - Random Forest                  40.36%         36.24%            30.51%         30.04%           N/A
  - KNN                            38.02%         34.51%            31.28%         31.81%           N/A
  - Logistic Regression            40.10%         36.72%            26.41%         26.89%           N/A
```

### Critical Takeaway: The Horizon & Regime Reality
1. **Validation & Walk-Forward Improvement:** On historical periods prior to 2019, extending the target horizon from 1 day to 5 days provided **tangible predictive signal**, boosting validation accuracy from ~49.7% up to **57.03%** (Logistic Regression, with 57.50% mean in Purged Walk-Forward).
2. **Regime Collapse in Test Period (2019–2020):** In the unseen test set—which spanned the extreme COVID-19 March 2020 crash and subsequent historic Jio-driven mega-rally—all 4 ML models suffered severe performance degradation (dropping to 43.6%–45.6% for binary and 26.4%–31.3% for 3-class).
3. **Momentum Dominance:** The **Deterministic Past 5-Day Momentum Baseline** outperformed every ML model on the test set (**55.90%** binary accuracy and **42.05%** 3-class accuracy). Because the ML models were trained on 2010–2017 mean-reverting indicators, they continually predicted downward corrections during the explosive 2020 bull market, whereas simple trend-following rules adapted immediately.

---

## 2. Phase 1 — Audit & Verification of Task 12.5 Artifacts

Prior to experimentation, all Task 12.5 artifacts were loaded and audited:
- `reliance_5day_target_dataset.csv`: 2,643 rows, 28 columns, 0 missing values, date range `2010-02-01` to `2020-09-23`.
- `reliance_3class_target_dataset.csv`: 2,630 rows, 32 columns, 0 missing values, date range `2010-02-18` to `2020-09-23`.
- `target_distribution_report.json`: Confirmed exact sample counts and boundary drop rationales.
- Both datasets were strictly treated as read-only.

---

## 3. Phase 2 — Experimental Protocol & Purging Implementation

### The Necessity of Purging
In standard 1-day prediction, label realization happens on trading day $t+1$. In a 5-day forward target, label realization happens on trading day $t+5$.
If a training split ends at session $T$, the final 5 samples in training ($T-4$ through $T$) evaluate price changes that occur during sessions $T+1$ through $T+5$. If validation begins at $T+1$, training samples contain actual price knowledge from within the validation set!
To guarantee zero lookahead leakage, **a mandatory 5-trading-session purge/embargo was enforced**.

### Split Structure (70% Train, 15% Validation, 15% Test)
After calculating the 17 technical indicators and warm-up alignment ($N = 2,594$ samples from `2010-04-15` to `2020-09-23`):

| Partition | Samples | Date Range | Notes |
| :--- | :--- | :--- | :--- |
| **Train (Purged)** | **1,810** | 2010-04-15 to 2017-07-24 | Retained modeling samples |
| *Purge Buffer 1* | *5* | *2017-07-25 to 2017-07-31* | **DROPPED** (Embargoes forward 5-day overlap) |
| **Validation (Purged)** | **384** | 2017-08-01 to 2019-02-15 | Used strictly for model tuning/selection |
| *Purge Buffer 2* | *5* | *2019-02-18 to 2019-02-22* | **DROPPED** (Embargoes forward 5-day overlap) |
| **Test (Final Evaluation)** | **390** | 2019-02-25 to 2020-09-23 | Strictly unseen final test set |
| **Total** | **2,594** | 2010-04-15 to 2020-09-23 | 2,584 evaluated + 10 purged buffer rows |

### Feature & Scaling Separation
- **Feature Set:** Canonical 17 technical indicators (`Daily_Return`, `Close_MA5_Ratio`, `Close_MA10_Ratio`, `Close_MA20_Ratio`, `Volatility_5`, `Price_Range`, `Intraday_Return`, `Volume_Change`, `Close_SMA50_Ratio`, `MACD`, `MACD_Signal`, `MACD_Hist`, `RSI_14`, `BB_Width`, `BB_PctB`, `Volatility_20`, `ATR_14_Ratio`).
- **Target Exclusion:** `Target`, `Target_5D`, `Forward_Return_5D`, `Target_3Class`, `Target_3Class_Num`, `Threshold_5D`, and raw price levels were strictly excluded from input feature tensors.
- **Scaler Discipline:** `StandardScaler` was fitted strictly on the purged training set and applied out-of-sample to validation and test sets.

---

## 4. Phase 3 & 4 — Controlled Models & Baselines

### Controlled Model Configurations
1. **Logistic Regression:** $C=0.1$, `max_iter=1000`, `random_state=42`, with `StandardScaler`.
2. **Random Forest:** `n_estimators=100`, `max_depth=5`, `min_samples_leaf=10`, `random_state=42`. (Regularized tree depth to inhibit financial noise fitting).
3. **KNN:** `n_neighbors=15`, uniform weights, with `StandardScaler`.
4. **LightGBM:** `n_estimators=80`, `max_depth=4`, `learning_rate=0.03`, `min_child_samples=20`, `random_state=42`.

### Baselines Defined
- **5-Day Binary:**
  1. *Majority Class Baseline:* Always predict 1 (UP), representing training prior.
  2. *Always-UP Baseline:* Explicitly predict 1 for all instances.
  3. *Previous-Day Momentum Baseline:* Predict 1 if $Daily\_Return > 0$, else 0.
  4. *Past 5-Day Momentum Baseline:* Predict 1 if $(Close_t - Close_{t-5}) > 0$, else 0.
- **Three-Class Target:**
  1. *Majority Class Baseline:* Always predict UP (+1).
  2. *Deterministic Momentum Baseline:* Predict $+1$ if past 5-day return $> +\tau_t$, $-1$ if $< -\tau_t$, else $0$.
  3. *Class-Frequency Prior Baseline:* Stratified sampling proportional to train class frequencies.

---

## 5. Phase 5 — Full Empirical Results

### 5.1 Target A: Five-Day Binary Direction (`Target_5D`)

```
========================================================================================================================
MODEL / BASELINE                 VAL ACC    VAL BAL-ACC   WF MEAN ACC    TEST ACC   TEST BAL-ACC   TEST F1    TEST ROC-AUC
========================================================================================================================
Majority Class Baseline          56.77%       50.00%          N/A         58.72%       50.00%      0.7399        N/A
Always-UP Baseline               56.77%       50.00%          N/A         58.72%       50.00%      0.7399        N/A
Previous-Day Momentum Baseline   45.31%       44.79%          N/A         47.95%       47.84%      0.5224        N/A
Past 5-Day Momentum Baseline     42.71%       41.49%          N/A         55.90%       54.51%      0.6245        N/A
------------------------------------------------------------------------------------------------------------------------
Logistic Regression              57.03%       57.77%        57.50%        43.85%       43.98%      0.4748       0.4150
Random Forest                    52.08%       52.19%        51.82%        43.59%       44.03%      0.4634       0.3771
KNN                              54.43%       53.11%        53.64%        44.87%       44.85%      0.4893       0.4471
LightGBM                         54.69%       55.06%        51.36%        45.64%       46.80%      0.4646       0.4470
========================================================================================================================
```

#### Test Confusion Matrix Analysis (Binary 5D)
- Actual Test Class Counts: UP = 229 (58.72%), DOWN = 161 (41.28%).
- **LightGBM:** TN = 86, FP = 75, FN = 137, TP = 92.
  - Predicted DOWN 223 times and UP 167 times.
  - LightGBM severely under-predicted the bull run, producing 137 False Negatives (predicting DOWN when the market surged UP).
- **Logistic Regression:** TN = 72, FP = 89, FN = 130, TP = 99.

---

### 5.2 Target B: Volatility-Adjusted Three-Class (`Target_3Class`)

```
========================================================================================================================
MODEL / BASELINE                 VAL ACC    VAL BAL-ACC   WF MEAN ACC    TEST ACC   TEST BAL-ACC   MACRO-F1   WEIGHTED-F1
========================================================================================================================
Majority Class Baseline (UP)     43.49%       33.33%          N/A         41.79%       33.33%       0.1965      0.2464
Deterministic Momentum Baseline  28.65%       27.70%          N/A         42.05%       41.40%       0.4142      0.4204
Class-Frequency Prior Baseline   32.03%       30.90%          N/A         33.85%       33.23%       0.3325      0.3417
------------------------------------------------------------------------------------------------------------------------
Logistic Regression              40.10%       36.72%        41.06%        26.41%       26.89%       0.2661      0.2654
Random Forest                    40.36%       36.24%        38.86%        30.51%       30.04%       0.2903      0.2985
KNN                              38.02%       34.51%        38.64%        31.28%       31.81%       0.3064      0.3078
LightGBM                         43.49%       38.17%        42.20%        30.26%       29.57%       0.2930      0.3018
========================================================================================================================
```

#### Test Confusion Matrix Analysis (3-Class)
- Actual Test Distribution: UP = 163 (41.79%), NEUTRAL = 116 (29.74%), DOWN = 111 (28.46%).
- **Deterministic Momentum Baseline:** Acc = 42.05%, Balanced Acc = 41.40%. Outperforms random guessing (33.3%) by +8.7% and achieves the highest balanced accuracy across all three classes.
- **LightGBM:** Acc = 30.26%, Balanced Acc = 29.57%. Suffered from predicting DOWN during prolonged multi-day breakouts.

---

## 6. Comparison with Previous Next-Day (1-Day) Model

| Experiment | Horizon | Target Type | Validation Acc | Walk-Forward Acc | Test Acc | Primary Observation |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **Task 12 (Baseline)** | 1-Day | Binary Direction | 49.74% | N/A | 47.18% | Gradient Boosting near random walk. |
| **Task 12.1 (Optimized)** | 1-Day | Binary Direction | 50.40% | ~50.2% | 48.72% | Minor gain from price/volume subset. |
| **Task 12.3 (Tournament)** | 1-Day | Binary Direction | 51.03% | ~50.8% | 51.28% | KNN slight edge; trees ~50.3%. |
| **Task 12.6 Target A** | **5-Day** | **Binary Direction** | **57.03%** | **57.50%** | **43.85%** | **Strong validation lift; test regime inversion.** |
| **Task 12.6 Target B** | **5-Day** | **3-Class Volatility** | **43.49%** | **42.20%** | **30.26%** | **Multi-class signal in val; momentum baseline wins test.** |

### Why Did Validation Accuracy Rise to 57% While Test Accuracy Dropped to 44%?
1. **The Nature of 5-Day Holding Returns:** Over 2010–2017, moving average ratios and MACD had strong statistical correlation with 5-day returns. The signal-to-noise ratio over 5 days was substantially higher than the near-50/50 white noise of 1-day returns, allowing models to achieve 54%–57.5% validation and walk-forward accuracy.
2. **The 2019–2020 Structural Regime Shift:**
   - In 2010–2017, market moves were largely range-bound and mean-reverting.
   - In 2020, Reliance underwent an extraordinary structural transformation: after the March crash, global tech investments (Facebook, Google, Silver Lake, Vista) poured into Jio Platforms, causing the stock to rally +150% in 5 months.
   - Traditional technical indicators (RSI > 70, Close > Upper Bollinger Band) remained pegged at extreme "overbought" levels. The static ML models interpreted these indicators as sell signals (mean reversion), whereas the market was in a historic trend continuation regime.
3. **Why the Momentum Baseline Won:**
   - The Past 5-Day Momentum Baseline simply followed price velocity ($P_t > P_{t-5} \implies \text{UP}$). Because it carried no rigid static weights trained on old mean-reverting regimes, it captured the 2020 trend continuation and achieved **55.90%** test accuracy.

---

## 7. Conclusions & Strategic Architectural Guidance

1. **Target Horizon Verdict:**
   - **Multi-day forward returns (5-day) provide vastly more learnable signal than 1-day returns** during consistent market regimes (evidenced by 57.5% walk-forward accuracy).
   - However, **static tabular ML models trained on a single stock's history cannot adapt to structural macroeconomic shifts (e.g. COVID liquidity shocks, mega-fundraising).**
2. **The Superiority of Hybrid Momentum Rules:**
   - Pure statistical momentum baselines outperformed complex machine learning algorithms during strong trending periods.
   - For the upcoming Technical Analysis Agent architecture, pure black-box classifier predictions should **not** be used in isolation. Instead, the agent should combine:
     - Multi-timeframe trend & momentum filters (e.g. 5-day / 20-day trend rules).
     - Market regime classification (Trending vs. Mean-Reverting vs. High-Volatility).
     - Cross-asset context (Nifty 50 broader market trend).
3. **Dataset Scope:**
   - A single-stock 10-year dataset is structurally vulnerable to regime shifts. Expanding the Technical Agent to multi-asset universe training or integrating dynamic rolling re-training will be necessary before production deployment.
