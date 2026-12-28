# Task 12.4 — Prediction Target & Data Strategy Research Report

**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Component:** Technical Analysis Agent — Quantitative & Machine Learning Engine  
**Task:** 12.4 (Prediction Target & Data Strategy Research)  
**Date:** 2026-11-30  
**Status:** Strict Research Phase (No models trained, no code modified, no artifacts overwritten)

---

## Executive Summary

Across Tasks 12, 12.1, and 12.3, a comprehensive series of baseline evaluations, feature subset experiments, hyperparameter tunings, and a 13-algorithm tournament established that **predicting next-day directional close-to-close returns on a single large-cap equity (Reliance) yields ~48%–51.3% test accuracy**. 

This research investigation analyzes **why** this ceiling exists from market microstructure and statistical perspectives, investigates **alternative prediction targets** (5-day horizon, 3-class thresholding, continuous return regression, regime conditioning), explores **data expansion strategies** (multi-stock panel, index/macro context, extended features), and establishes an empirical **roadmap** for future modeling.

---

## Phase 1 — Current Target Assessment

### 1.1 Target Formulation
The current model predicts a binary directional indicator for the subsequent trading session:
$$Target_t = \begin{cases} 1 & \text{if } Close_{t+1} > Close_t \\ 0 & \text{if } Close_{t+1} \le Close_t \end{cases}$$

- **Prediction Horizon:** Exactly 1 trading day ($h = 1$), representing overnight hold into market close of session $t+1$.
- **Features Used:** 17 technical and statistical features computed strictly on data up to date $t$.
- **Class Balance:** $\approx 50.3\%$ positive ($Up$) and $49.7\%$ negative ($Down$).

### 1.2 Identified Dataset Limitations
1. **Single-Asset Idiosyncrasy:** The dataset contains only `RELIANCE.NS`. The model learns patterns unique to Reliance Industries' trading history rather than generalizable market mechanics.
2. **Limited Sample Count:** Pruning for the 50-day rolling window leaves **2,599 observations** ($2010-04-15 \rightarrow 2020-09-30$). For tabular machine learning, 2,599 samples over a 10-year span provide very few independent market cycles.
3. **Temporal Staleness:** The dataset ends on **September 30, 2020**. It does not capture post-COVID market dynamics, higher retail participation, or subsequent interest-rate cycles (2021–2026).
4. **Lack of Broader Context:** The asset is analyzed in complete isolation. The model possesses no awareness of broader market sentiment (NIFTY 50), sector movements (NIFTY Energy/Oil & Gas), or volatility regimes (India VIX).

### 1.3 Why Next-Day Direction is Difficult to Predict
1. **Microstructure Noise & Random Walk:** Daily equity price movements in liquid securities follow a near-martingale process. In liquid large-cap stocks, any trivial 1-day predictive autocorrelation in price is eliminated almost instantly by institutional algorithms and market makers.
2. **Low Signal-to-Noise Ratio (SNR):** The signal component of a 1-day return is dwarfed by execution variance, intraday auction dynamics, block deals, and unexpected news breaks occurring outside market hours.
3. **Asymmetry Between Direction and Magnitude:** Predicting whether price moves by $+0.02\%$ vs $-0.02\%$ carries equal loss in binary classification as predicting a $+4.0\%$ vs $-4.0\%$ trend move. The model wastes capacity attempting to separate near-zero white noise.

---

## Phase 2 — Alternative Prediction Targets

```
                               ┌─────────────────────────────────────────────────────────────┐
                               │             PREDICTION TARGET PARADIGMS                     │
                               └──────────────────────────────┬──────────────────────────────┘
                                                              │
        ┌──────────────────────────────┬──────────────────────┴───────┬──────────────────────────────┐
        ▼                              ▼                              ▼                              ▼
  [A. 1-Day Direction]          [B. 5-Day Horizon]           [C. 3-Class (Neutral)]        [D. Return Regression]
  - Current baseline            - Multi-day trend            - Discards noise band         - Predicts continuous return
  - High noise (50-51%)         - Smoother signal            - Focuses on moves > ±tau     - Enables ranking & IC
  - Zero autocorrelation        - Overlapping label risk     - Requires balanced thresholds- Preserves magnitude
```

### Approach A: Next-Day Direction (Current Benchmark)
- **Concept:** Binary classification of $Close_{t+1} > Close_t$.
- **Advantages:** Simple to conceptualize; matches daily rebalancing; non-overlapping daily targets prevent serial correlation in labels.
- **Limitations:** Extremely low SNR; dominated by noise; misses magnitude; 50–51% accuracy ceiling.
- **Potential Improvements:** Filter predictions by confidence threshold ($|P(Up) - 0.5| \ge \Delta$); trade only when confidence $> 60\%$.

---

### Approach B: Five-Trading-Day Direction ($h = 5$)
- **Concept:** Predict whether the price 5 trading days ahead is higher than today:
  $$Target_t^{(5)} = \begin{cases} 1 & \text{if } Close_{t+5} > Close_t \\ 0 & \text{if } Close_{t+5} \le Close_t \end{cases}$$
- **Advantages:** 
  - Captures short-term swing trends (weekly momentum) rather than daily noise.
  - Institutional order execution and fundamental news repricing often take multiple sessions to fully propagate through the order book.
- **Statistical Challenge (Overlapping Labels):**
  - If sampled every day, label $Target_t^{(5)}$ and $Target_{t+1}^{(5)}$ share 4 trading days of identical price movement.
  - This introduces **severe serial correlation** into the target variable, which artificially deflates standard errors and causes standard cross-validation to overfit.
- **Methodological Remedy:** Must employ **Purged & Embargoed Cross-Validation** (López de Prado), where training samples within 5 days of validation folds are strictly purged.

---

### Approach C: Three-Class Thresholding (UP / NEUTRAL / DOWN)
- **Concept:** Discard near-zero fluctuations by defining a neutral "deadband" $[-\tau, +\tau]$:
  $$Target_t = \begin{cases} +1 \text{ (UP)} & \text{if } \frac{Close_{t+h} - Close_t}{Close_t} > +\tau \\ 0 \text{ (NEUTRAL)} & \text{if } \left|\frac{Close_{t+h} - Close_t}{Close_t}\right| \le \tau \\ -1 \text{ (DOWN)} & \text{if } \frac{Close_{t+h} - Close_t}{Close_t} < -\tau \end{cases}$$
- **Threshold Determination ($\tau$):**
  - *Fixed Threshold:* e.g. $\tau = 0.50\%$ or $0.75\%$.
  - *Dynamic Volatility Threshold (Recommended):* $\tau_t = k \times \sigma_{20, t}$ or $k \times \frac{ATR_{14, t}}{Close_t}$. This automatically expands the neutral band during high volatility and narrows it during quiet periods.
- **Advantages:** Directs the model to learn only **actionable moves**, filtering out ambiguous churn.
- **Risks:** Class imbalance if $\tau$ is poorly set; neutral class can overwhelm training (e.g. 60% neutral).
- **Evaluation Metrics:** Macro F1-score, Balanced Accuracy, and Cost-Weighted Confusion Matrix.

---

### Approach D: Continuous Return Regression ($R_{t+h}$)
- **Concept:** Predict the continuous forward return:
  $$y_t = \frac{Close_{t+h} - Close_t}{Close_t}$$
- **Advantages:**
  - Preserves magnitude: an anticipated $+4.5\%$ move carries more weight than $+0.05\%$.
  - Enables cross-sectional ranking across multiple stocks (long top decile, short bottom decile).
  - Permits custom decision rules: enter a position only if predicted return exceeds transaction costs + bid-ask spread ($\hat{y}_t > 2 \times \text{spread}$).
- **Suitable Metrics:**
  - **Information Coefficient (IC):** Spearman rank correlation between predicted returns $\hat{y}$ and realized returns $y$. (An IC of $0.03–0.06$ is considered strong in quantitative finance).
  - **Mean Absolute Error (MAE) & Root Mean Squared Error (RMSE)**.
  - **Directional Accuracy Derived from Sign:** $\text{Sign}(\hat{y}) == \text{Sign}(y)$.

---

### Approach E: Market-Regime-Aware Prediction
- **Concept:** Market dynamics differ fundamentally between trending and mean-reverting regimes. Indicators like RSI generate false sell signals in strong bull trends and false buy signals in bear trends.
- **Regime Taxonomies:**
  1. *Trend Regime:* Bull trend ($Close > SMA_{200}$, $SMA_{50} > SMA_{200}$), Bear trend, or Range-bound/Chop.
  2. *Volatility Regime:* Low volatility ($\sigma < \text{P25}$), Normal, High volatility ($\sigma > \text{P75}$).
- **Architectural Approaches:**
  - **Approach 1 (Feature-Based):** Feed explicit regime features (e.g. ADX, normalized distance from 200 SMA, volatility percentile) into the model.
  - **Approach 2 (Conditional Routing / Mixture of Experts):** Train distinct models for trending vs range-bound regimes. A regime classifier routes the data to the appropriate specialized sub-model.
  - **Approach 3 (Unsupervised HMM):** Fit a 2-state or 3-state Hidden Markov Model on rolling returns and volatility up to day $t$ to infer the latent market state.
- **Leakage Prevention:** Regimes must be classified strictly using backward-looking indicators up to day $t$. Never use centered moving averages or future swing points (e.g. ZigZag).

---

## Phase 3 — Data Strategy Research

### 3.1 Multi-Stock Panel Training
Currently, our pipeline trains exclusively on Reliance Industries. Expanding to a **multi-stock panel** is the single highest-impact data strategy available.

#### Implementation Architecture:
```
  NIFTY Top Liquid Stocks (e.g., TCS, INFY, RELIANCE, HDFCBANK, ICICIBANK, TATAMOTORS)
                                      │
                                      ▼
                      Per-Stock Feature Engineering (OHLCV)
                                      │
                                      ▼
                   Cross-Sectional Normalization (Z-score at date T)
                                      │
                                      ▼
                   Unified Panel Dataset (Date x Stock x Features)
                                      │
                                      ▼
                Strict Temporal Split (All stocks for date T in same split)
```

#### Methodological Requirements:
1. **Sample Multiplication:** 10 liquid stocks over 8 years yields $\approx 20,000$ daily instances, enabling tree ensembles and shallow neural nets to learn generalizable market dynamics without memorizing single-stock quirks.
2. **Cross-Sectional Normalization:** Different stocks trade at different price and volatility scales. Features must be standardized:
   - Relative ratios (e.g., $Close / SMA_{20}$) are naturally scale-free.
   - Volatilities and returns can be cross-sectionally ranked or standardized across the universe on each day $t$:
     $$Z_{i, t} = \frac{x_{i, t} - \mu_t}{\sigma_t}$$
3. **Partitioning Discipline:** Splitting must remain **strictly temporal**. If Date $T$ is in the test set, observations for *all* stocks on Date $T$ must be in the test set. Shuffling across stocks would leak market-wide factors.
4. **Corporate Actions:** Prices must be dividend- and split-adjusted (already standard in yfinance).

---

### 3.2 Market and Sector Context
Individual equities do not move in a vacuum; approximately 40%–60% of an individual stock's daily variance is explained by market and sector co-movement (Beta).

#### Essential Contextual Inputs:
| Contextual Asset | Feature Engineered | Justification |
|---|---|---|
| **NIFTY 50 Index (`^NSEI`)** | Index Return ($1d, 5d$), Index RSI, Distance from Index 50 SMA | Measures broad market trend; separates stock-specific alpha from market beta. |
| **Sector Indices (e.g., Nifty Bank, Nifty IT)** | Sector Daily Return, Stock Relative Strength vs Sector | Captures sector rotation dynamics. |
| **India VIX (`^INDIAVIX`)** | VIX Level, VIX 5-day Change | Measures market-wide implied volatility and fear. |
| **Relative Strength ($RS_t$)** | $Return_{stock, t} - Return_{NIFTY, t}$ | Identifies market leadership and divergence. |

*Availability Verification:* All index and VIX closing prices are available at market close ($15:30$ IST) concurrently with individual stock closes, guaranteeing zero lookahead leakage for next-session predictions.

---

### 3.3 Advanced Feature Engineering Categories
Expanding beyond the basic 17 features:

1. **Multi-Timeframe Momentum:**
   - 1-day, 3-day, 5-day, 10-day, and 21-day log returns.
   - Momentum Rate of Change ($ROC_p$).
2. **Trend Strength:**
   - Average Directional Index (ADX-14) to separate strong trends from trendless chop.
   - SuperTrend / Parabolic SAR distance.
3. **Volume-Price Interaction:**
   - On-Balance Volume (OBV) trend slope.
   - Chaikin Money Flow (CMF-20) to measure institutional accumulation/distribution.
   - Volume-Weighted Average Price (VWAP) deviation.
4. **Volatility Estimators:**
   - Parkinson Volatility (based on High/Low range, significantly more efficient than close-to-close std).
   - Garman-Klass Volatility (incorporating Open, High, Low, Close).

---

## Phase 4 — Fair Evaluation Strategy for Future Experiments

To prevent the reporting ambiguities and data leaks identified in earlier audits, all future technical ML experiments must adhere to the following evaluation architecture:

```
Timeline:  2012 ───► 2018 ───► 2021 ───► 2023 ───► 2025
               Fold 1: [ Train ] [ Val ]
               Fold 2: [   Train   ] [ Val ]
               Fold 3: [     Train     ] [ Val ]
                                       [ PURGE GAP ] [ UNTOUCHED TEST SET ]
```

1. **Purged Walk-Forward Cross-Validation:**
   - For multi-day horizons ($h > 1$), consecutive folds must enforce a **purge window** equal to $h$ trading days between training and validation to prevent overlapping label leakage.
2. **Zero Test-Set Peeking:**
   - The test set must be isolated at the very beginning and evaluated **exactly once** after all model and hyperparameter decisions are finalized.
3. **Strict Baseline Comparisons:**
   - Every experiment must benchmark against:
     - Majority Class
     - Always Up
     - Previous-Period Momentum
     - Buy & Hold / Benchmark Index Return
4. **Target-Specific Metrics:**
   - *Binary Direction:* Balanced Accuracy, Precision, Recall, F1, ROC-AUC, Brier score.
   - *3-Class:* Macro-averaged F1, Cohen's Kappa, Confusion Matrix.
   - *Regression:* Information Coefficient (Spearman Rank Correlation), Mean Absolute Error (MAE), Hit Rate.

---

## Phase 5 — Comparative Decision Matrix

| # | Strategy | Target | Potential Benefit | Main Risk | Data Requirement | Complexity | Recommendation & Priority |
|---|---|---|---|---|---|---|---|
| **1** | **Current Next-Day Direction** | Binary ($h=1$) | Low latency; zero overlap | High noise; near-martingale walk ($\approx 50\%$) | Existing single-stock OHLCV | Low | **Baseline only.** Do not invest heavy resources into raw 1-day direction. |
| **2** | **Five-Day Direction** | Binary ($h=5$) | Smoother weekly trends; lower noise | Overlapping labels introduce serial correlation | Single-stock or multi-stock OHLCV | Medium | **High Priority (Phase A).** Test if multi-day momentum yields clearer signal. |
| **3** | **Three-Class Direction** | Multi-class (UP / NEUTRAL / DOWN) | Discards non-actionable near-zero churn; focuses on high-conviction moves | Class imbalance; choosing $\tau$ without lookahead | Single-stock or multi-stock OHLCV | Medium | **High Priority (Phase B).** Combine with volatility-adjusted dynamic thresholds. |
| **4** | **Return Regression** | Continuous ($R_{t+h}$) | Preserves magnitude; enables cross-sectional ranking | Outlier sensitivity; low $R^2$ typical in financial returns | Single-stock or multi-stock OHLCV | Medium | **Medium Priority (Phase C).** Useful for multi-stock ranking and portfolio allocation. |
| **5** | **Regime-Aware Direction** | Conditional binary / multi-class | Adapts to bull vs chop regimes; prevents trend indicators failing in ranges | Regime classification lag; potential over-parameterization | Index data (NIFTY), ADX, historical volatility | High | **Medium Priority (Phase D).** Implement initially as regime features rather than separate sub-models. |
| **6** | **Multi-Stock Next-Day Prediction** | Binary ($h=1$) across $N$ stocks | 10x–20x sample size; learns generalizable patterns | Cross-sectional normalization overhead; still constrained by 1-day noise | Multi-stock OHLCV (10+ stocks) | Medium-High | **Medium Priority.** Sample size increases, but daily noise remains dominant. |
| **7** | **Multi-Stock Five-Day Prediction** | Binary / 3-Class ($h=5$) across $N$ stocks | Combines multi-day signal smoothing with 10x sample size | Complex panel cross-validation with purging; data collection needed | Multi-stock OHLCV + NIFTY 50 index data | High | **Top Strategic Priority.** Highest probability of producing robust, generalizable alpha. |

---

## Phase 6 — Final Recommendations & Next Experiment Roadmap

### 6.1 Recommended Next Experiment (Immediate Step)
**Investigate Strategy 2 & 3: Multi-Day Horizon ($h = 5$) and Volatility-Adjusted 3-Class Target on the Existing Dataset First.**
- *Rationale:* Before embarking on large-scale data collection, we should first test whether modifying the target horizon on our existing verified dataset changes the signal-to-noise ratio.
- *Test Hypothesis:* Does moving from $h=1$ to $h=5$ with a volatility-adjusted neutral threshold increase balanced accuracy or precision above the 50% baseline?

### 6.2 Prioritized Data Expansion Strategy
**Collect a 10-Stock Liquid Panel + NIFTY 50 Index (2015–2026).**
- *Universe:* TCS, INFY, RELIANCE, HDFCBANK, ICICIBANK, TATAMOTORS, LT, BHARTIARTL, ITC, SBIN.
- *Context Asset:* NIFTY 50 (`^NSEI`) and India VIX (`^INDIAVIX`).
- *Expected Yield:* $\approx 25,000$ daily observations covering multiple macroeconomic regimes (pre-COVID, COVID crash, recovery, and recent markets).

### 6.3 Experiments to Defer
1. **Deep Recurrent Neural Networks (LSTM/GRU/Transformers):** Defer until tabular ensemble baselines clearly demonstrate predictable structure.
2. **Complex Continuous Hidden Markov Models:** Defer; use rule-based regime indicators (200-day SMA, ADX-14) first.

### 6.4 Proposed Staged Roadmap
```
┌─────────────────────────────────────────────────────────────────────────────────┐
│                                STAGED ROADMAP                                   │
└───────────────────────────────────────┬─────────────────────────────────────────┘
                                        │
    ┌───────────────────────────────────┴───────────────────────────────────┐
    ▼                                                                       ▼
[Stage 1: Target Re-engineering]                            [Stage 2: Data Expansion]
- Keep Reliance dataset                                     - Fetch 10 NIFTY stocks (2015-2026)
- Test 5-day horizon (h=5)                                  - Fetch NIFTY 50 & India VIX
- Test 3-class target with dynamic threshold                - Build cross-sectional normalization
- Apply purged walk-forward CV                              - Train panel tree ensembles
                                                                            │
    ┌───────────────────────────────────────────────────────────────────────┘
    ▼
[Stage 3: Hybrid Technical Agent Integration]
- Combine best calibrated ML probability score with deterministic indicators (RSI, MACD)
- Integrate into FastAPI service layer & React frontend
```

---

## 7. Strict Process Confirmation

- **Research only:** No model training or retraining was performed.
- **Dataset integrity:** No existing datasets or labels were modified.
- **Artifact isolation:** All Task 12, Task 12.1, and Task 12.3 model artifacts remain completely untouched.
- **Git status:** No commits or pushes were made.
- **Artifact Location:** Report saved to `backend/ml/technical_agent/experiments/task12_4_target_strategy_research/task12_4_research_report.md`.
