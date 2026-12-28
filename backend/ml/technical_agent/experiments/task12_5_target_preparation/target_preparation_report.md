# Task 12.5 — Five-Day & Volatility-Adjusted Target Preparation: Audit Report

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Phase:** Technical Analysis Agent — Target Formulation & Statistical Audit  
**Status:** Complete (READ-ONLY Preparation & Statistical Audit; No Models Trained)

---

## 1. Executive Summary

In response to the statistical limitations identified in Task 12.4 regarding 1-day direction prediction (where random-walk noise limits accuracy to ~50–51%), **Task 12.5** prepared and audited two alternative prediction targets using the existing static Reliance historical dataset:
1. **Target A: Five-Trading-Day Direction Prediction** ($Target\_5D \in \{0, 1\}$)
2. **Target B: Volatility-Adjusted Three-Class Prediction** ($Target\_3Class \in \{\text{UP}, \text{NEUTRAL}, \text{DOWN}\}$)

All calculations were performed in strict compliance with non-leakage principles. **No ML models were trained or retrained, no existing datasets were overwritten, and previous experiment artifacts remain completely intact.**

### Key Statistical Highlights
| Metric | 1-Day Baseline | Target A: 5-Day Direction | Target B: Volatility-Adjusted 3-Class |
| :--- | :--- | :--- | :--- |
| **Prediction Horizon** | 1 Trading Day | 5 Trading Days | 5 Trading Days |
| **Eligible Samples** | 2,648 rows | 2,643 rows (dropped last 5) | 2,630 rows (dropped 13 warm-up + 5 end) |
| **Date Range** | 2010-02-01 to 2020-09-30 | 2010-02-01 to 2020-09-23 | 2010-02-18 to 2020-09-23 |
| **Class Distribution** | UP: 50.32%<br>DOWN: 49.68% | UP: 53.76% (1,421)<br>DOWN: 46.24% (1,222) | UP: 38.75% (1,019)<br>NEUTRAL: 27.38% (720)<br>DOWN: 33.88% (891) |
| **Dynamic Threshold** | None (Sign of 1D return) | None (Sign of 5D return) | $\tau_t = 0.5 \times \frac{ATR_{14}[t]}{Close_t}$<br>Mean: **1.25%** (Min: 0.73%, Max: 5.38%) |
| **Overlap Dynamics** | Independent days | Overlapping 5-day return | Overlapping 5-day return |
| **Purge Requirement** | None required | **5-session embargo** required | **5-session embargo** required |

---

## 2. Phase 1 — Dataset Inspection & Source Verification

### Source Dataset Path
- **Specified in Prompt:** `backend/ml/technical_agent/data/processed/reliance_features.csv` *(Did not exist; confirmed directory structure uses `financial_agent` for original data assets)*.
- **Actual Verified Path:** `backend/ml/financial_agent/data/processed/reliance_features.csv`
- **Total Rows:** 2,648 trading sessions
- **Date Range:** 2010-02-01 to 2020-09-30
- **Missing / Duplicate Values:** 0 nulls, 0 duplicate rows
- **Available Raw OHLC Fields:** `Open`, `High`, `Low`, `Close`, `Prev Close`, `VWAP`, `Volume`, `Turnover` are all present.
- **Existing Pre-computed Features:** 17 features including moving averages (`MA_5`, `MA_10`, `MA_20`), MA ratios, `Volatility_5`, `Price_Range`, `Intraday_Return`, and `Volume_Change`.
- **Existing 1-Day Target:** `Target` (1 if next-day close > today's close, else 0; 1,330 UP vs 1,313 DOWN, 50.32% / 49.68%).

---

## 3. Phase 2 — Target Construction & Mathematical Definitions

### Target A: Five-Day Direction Prediction
For trading day $t$, the 5-day forward return is defined as:
$$\text{Forward\_Return\_5D}_t = \frac{\text{Close}_{t+5} - \text{Close}_t}{\text{Close}_t}$$

The binary classification label is assigned as:
$$\text{Target\_5D}_t = \begin{cases} 1 & \text{if } \text{Forward\_Return\_5D}_t > 0 \\ 0 & \text{if } \text{Forward\_Return\_5D}_t \le 0 \end{cases}$$

- **Boundary Handling:** The final 5 rows (`2020-09-24` to `2020-09-30`) have no 5-session future close. These rows were truncated from the eligible dataset to eliminate forward-looking imputation or undefined labels.
- **Total Valid Observations:** 2,643 rows (2010-02-01 to 2020-09-23).

### Target B: Volatility-Adjusted Three-Class Prediction
To separate meaningful market trends from chop and noise, a dynamic volatility threshold based on Wilder's 14-period Average True Range ($ATR_{14}$) was formulated:

1. **True Range ($TR_t$):**
   $$TR_t = \max\left( \text{High}_t - \text{Low}_t, \, |\text{High}_t - \text{Close}_{t-1}|, \, |\text{Low}_t - \text{Close}_{t-1}| \right)$$
2. **Wilder's 14-Day Exponential ATR:**
   $$ATR_{14}[t] = \alpha \cdot TR_t + (1 - \alpha) \cdot ATR_{14}[t-1], \quad \text{where } \alpha = \frac{1}{14}$$
3. **Dynamic Percentage Threshold ($\tau_t$):**
   $$\tau_t = 0.5 \times \frac{ATR_{14}[t]}{\text{Close}_t}$$
4. **Three-Class Label Assignment:**
   $$\text{Target\_3Class}_t = \begin{cases} \text{UP (+1)} & \text{if } \text{Forward\_Return\_5D}_t > +\tau_t \\ \text{NEUTRAL (0)} & \text{if } -\tau_t \le \text{Forward\_Return\_5D}_t \le +\tau_t \\ \text{DOWN (-1)} & \text{if } \text{Forward\_Return\_5D}_t < -\tau_t \end{cases}$$

- **Boundary Handling:**
  - Initial 13 rows (`2010-02-01` to `2010-02-17`) were dropped to allow $ATR_{14}$ warm-up.
  - Final 5 rows (`2020-09-24` to `2020-09-30`) were dropped due to future window truncation.
- **Total Valid Observations:** 2,630 rows (2010-02-18 to 2020-09-23).

---

## 4. Phase 3 — Statistical Audit & Distribution Analysis

### 4.1 Target A Class Balance vs. 1-Day Baseline
- **1-Day Target (Baseline):**
  - UP (1): 1,330 (50.32%)
  - DOWN (0): 1,313 (49.68%)
- **5-Day Target (Target A):**
  - UP (1): 1,421 (**53.76%**)
  - DOWN (0): 1,222 (**46.24%**)
- **Empirical Finding:** Over a 5-day holding horizon, the long-term upward equity drift of Reliance becomes statistically noticeable (+3.44% higher UP frequency compared to 1-day). This reflects compounding momentum over multi-day swings rather than pure daily Brownian noise.

### 4.2 Target B Threshold Properties & Distribution
- **Dynamic Threshold Statistics:**
  - Mean: **1.246%** (0.012460)
  - Standard Deviation: **0.420%**
  - Median: **1.150%**
  - 25th Percentile: **0.963%**
  - 75th Percentile: **1.423%**
  - Minimum: **0.729%** (low-volatility consolidation regime)
  - Maximum: **5.383%** (extreme March 2020 COVID volatility spike)
- **Forward 5-Day Return Statistics:**
  - Mean: +0.269%
  - Standard Deviation: 4.533%
  - Range: -49.54% to +18.59%
- **Target B Class Distribution:**
  - **UP:** 1,019 samples (**38.75%**)
  - **NEUTRAL:** 720 samples (**27.38%**)
  - **DOWN:** 891 samples (**33.88%**)
- **Health Verification:**
  - The neutral class captures chop without drowning out directional signals (~27.4% neutral).
  - Both active classes are well populated (>1,000 UP, ~890 DOWN), providing sufficient training mass for machine learning algorithms.

---

## 5. Phase 4 — Leakage Audit & Feature/Target Alignment

### Strict Non-Leakage Audit
1. **Feature Computation Window:**
   - All input features (`MA_5`, `MA_10`, `MA_20`, `Volatility_5`, `Price_Range`, `Intraday_Return`, `Volume_Change`, `ATR_14`) are strictly calculated using data available up to and including session $t$ ($\text{Time} \le t$).
   - `ATR_14` at day $t$ uses High, Low, and Close prices up to day $t$.
2. **Target Computation Window:**
   - $\text{Close}_{t+5}$ is strictly extracted from 5 sessions in the future.
   - Future prices appear **exclusively** in the target columns (`Forward_Return_5D`, `Target_5D`, `Target_3Class`, `Target_3Class_Num`).
3. **No Overwrite Guarantee:**
   - `backend/ml/financial_agent/data/processed/reliance_features.csv` was treated as strictly read-only.
   - All derived datasets were written to isolated experiment folders.

### Overlapping Label Dynamics & Purging Strategy
- Consecutive trading sessions $t$ and $t+1$ share 4 sessions of forward price movement ($t+1$ through $t+4$).
- **Crucial Modeling Implication for Future Steps:**
  - Random K-Fold cross-validation would cause severe data leakage due to serial correlation in the overlapping labels.
  - When models are trained on these targets in future tasks, **Purged Walk-Forward Cross-Validation** with an **embargo window of at least 5 trading days** between train and validation folds must be enforced (following Marcos López de Prado's de-overlapping methodology).

---

## 6. Phase 5 — Output Artifacts

The following files have been generated in `backend/ml/technical_agent/experiments/task12_5_target_preparation/`:
1. `prepare_targets.py` — Fully documented, deterministic Python generation and audit script.
2. `reliance_5day_target_dataset.csv` — 2,643 rows, 28 columns (contains all original features + `Forward_Return_5D` + `Target_5D`).
3. `reliance_3class_target_dataset.csv` — 2,630 rows, 33 columns (contains all original features + `Forward_Return_5D` + `Target_5D` + `ATR_14` + `Threshold_5D` + `Target_3Class` + `Target_3Class_Num`).
4. `target_distribution_report.json` — Machine-readable summary of sample counts, distributions, threshold statistics, and leakage audit metadata.
5. `target_preparation_report.md` — Complete audit report.

---

## 7. Phase 6 — Recommendations for Subsequent Tasks

1. **Target Selection for Tournament 2.0:**
   - Target A (5-Day Direction) provides a direct comparison to 1-Day direction to test whether macro momentum reduces label noise.
   - Target B (3-Class Volatility Adjusted) is optimal for algorithmic trading systems that require high conviction before triggering trades (treating neutral predictions as "HOLD / CASH").
2. **Purged Walk-Forward Validation:**
   - Future model evaluations must incorporate a 5-day blackout / purge period between chronological training windows and validation sets.
3. **Multi-Stock & Feature Enrichment:**
   - While 5-day targets reduce noise, achieving >60% accuracy will ultimately require broader cross-asset signals (Nifty 50 index context, sector trends, crude oil correlations).
