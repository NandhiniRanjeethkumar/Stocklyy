# Baseline Definitions & Evaluation Rules (Task 12.9 Locked Protocol)

**Status:** LOCKED FOR TASK 12.10  
**Scope:** Non-ML benchmark baselines evaluated prior to any ML model comparisons across `Target_5D` (binary) and `Target_3Class` (3-class).  
**Zero-Leakage Guarantee:** Every baseline rule uses solely `TRAIN` label priors or causal time-$t$ and earlier return/volatility features. `VAL` and `TEST` targets are never used to fit baseline parameters.

---

## 1. Binary Target (`Target_5D`) Baselines

Target definition:
$$\text{Target\_5D}_{i,t} = \mathbb{I}\left(\frac{\text{Adj\_Close}_{i,t+5} - \text{Adj\_Close}_{i,t}}{\text{Adj\_Close}_{i,t}} > 0\right) \in \{0, 1\}$$

Observed split positive (`1.0` = UP) base rates in `targets_y.csv`:
- `TRAIN` (`17,120` rows): `53.83%` UP (`9,216` UP / `7,904` DOWN)
- `VAL` (`3,620` rows): `51.93%` UP (`1,880` UP / `1,740` DOWN)
- `TEST` (`3,690` rows): `56.91%` UP (`2,100` UP / `1,590` DOWN)

### B1.1 Majority-Class Baseline (`B_5D_Majority`)
- **Formula / Decision Rule:**
  $$\hat{y}_{i,t} = \arg\max_{c \in \{0, 1\}} \sum_{(j, \tau) \in \text{TrainSlice}} \mathbb{I}(y_{j,\tau} = c)$$
  Predicted probability $\hat{p}_{i,t} = \frac{1}{|\text{TrainSlice}|} \sum_{(j,\tau) \in \text{TrainSlice}} y_{j,\tau}$ (constant across evaluation rows).
- **Behavior on Locked Split:** Because `TRAIN` is `53.83%` UP, `mode(TRAIN) = 1.0`.
- **Leakage Controls:** Mode and prior probability are fitted strictly on the current training slice (`TRAIN` or walk-forward train fold) and applied unchanged to `VAL` / `TEST`.
- **Limitations:** Zero discriminative power (`ROC-AUC = 0.5000`, `Balanced Accuracy = 50.00%`); accuracy tracks class skew drift (`51.93%` in `VAL`, `56.91%` in `TEST`).

### B1.2 Always-UP Baseline (`B_5D_AlwaysUP`)
- **Formula / Decision Rule:**
  $$\hat{y}_{i,t} = 1, \quad \hat{p}_{i,t} = 1.0 \quad \forall (i,t)$$
- **Leakage Controls:** Deterministic constant rule; requires no data fitting.
- **Limitations:** Reflects equity market upward drift without any conditional signal (`Recall_UP = 100%`, `Recall_DOWN = 0%`, `Balanced Accuracy = 50.00%`, `ROC-AUC = 0.5000`). Identical to Majority-Class on overall `TRAIN` $\rightarrow$ `VAL`/`TEST`, but distinct if a sub-fold has DOWN majority.

### B1.3 Previous-Day Momentum Baseline (`B_5D_Prev1D_Mom`)
- **Formula / Decision Rule:**
  $$\hat{y}_{i,t} = \mathbb{I}(\text{Daily\_Return}_{i,t} > 0), \quad \hat{p}_{i,t} = \text{clip}(0.5 + 0.5 \cdot \tanh(10 \cdot \text{Daily\_Return}_{i,t}), 0, 1)$$
  *(For threshold-free ROC-AUC ranking, raw score $s_{i,t} = \text{Daily\_Return}_{i,t}$ is used directly.)*
- **Leakage Controls:** Uses `Daily_Return` at session $t$ close (computed from $\text{Adj\_Close}_{i,t-1}$ to $\text{Adj\_Close}_{i,t}$). Strictly causal.
- **Limitations:** Assumes 1-day continuation over a 5-day horizon; vulnerable to short-term mean reversion or bid-ask bounce.

### B1.4 Past-5-Session Momentum Baseline (`B_5D_Past5D_Mom`)
- **Formula / Decision Rule:**
  Compute the causal trailing 5-session log return per symbol sorted chronologically:
  $$R^{\text{trail}}_{5D,i,t} = \exp\left(\sum_{k=0}^{4} \text{Log\_Return}_{i,t-k}\right) - 1$$
  Predict:
  $$\hat{y}_{i,t} = \mathbb{I}\left(R^{\text{trail}}_{5D,i,t} > 0\right)$$
  *(For ROC-AUC ranking, continuous score $s_{i,t} = R^{\text{trail}}_{5D,i,t}$ is used.)*
- **Boundary Handling:** On `VAL` and `TEST`, all 5 lags exist within the continuous 2,453-session panel (`PURGE_1` / `PURGE_2` sessions provide causal $t-4 \dots t-1$ returns). For the first 4 dates of `TRAIN` (`2014-01-02`..`2014-01-07`), the 5-day trailing return is seeded causally from the 2013 pre-sample in `processed/adjusted_stock_data.csv` (verified available back to `2013-01-01`).
- **Leakage Controls:** Strictly uses past returns $t-4 \dots t$; never reads future prices.
- **Limitations:** Fixed trend-following heuristic; suffers whipsaw losses during range-bound markets or sharp reversals.

---

## 2. Three-Class Volatility-Adjusted Target (`Target_3Class`) Baselines

Target definition (`Vol_20D` is trailing 20-day daily return std at time $t$; $\theta_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$):
$$\text{Target\_3Class}_{i,t} = \begin{cases} \text{UP } (2) & \text{if } \text{Forward\_Return\_5D}_{i,t} > \theta_{i,t} \\ \text{DOWN } (0) & \text{if } \text{Forward\_Return\_5D}_{i,t} < -\theta_{i,t} \\ \text{NEUTRAL } (1) & \text{otherwise} \end{cases}$$

Observed class distributions in `targets_y.csv`:
- `TRAIN` (`17,120`): `DOWN = 25.59%`, `NEUTRAL = 41.80%`, `UP = 32.61%`
- `VAL` (`3,620`): `DOWN = 27.46%`, `NEUTRAL = 39.81%`, `UP = 32.73%`
- `TEST` (`3,690`): `DOWN = 24.66%`, `NEUTRAL = 39.24%`, `UP = 36.10%`

### B2.1 Majority-Class Baseline (`B_3C_Majority`)
- **Formula / Decision Rule:**
  $$\hat{y}_{i,t} = \arg\max_{c \in \{0, 1, 2\}} \sum_{(j,\tau) \in \text{TrainSlice}} \mathbb{I}(y_{j,\tau} = c)$$
- **Behavior on Locked Split:** Predicts `1` (`NEUTRAL`) for all rows (`41.80%` `TRAIN` prior).
- **Leakage Controls:** Mode derived strictly from `TrainSlice`.
- **Limitations:** Achieves zero recall on `UP` and `DOWN` classes (`Balanced Accuracy = 33.33%`, `Macro F1` severely penalized).

### B2.2 Deterministic Volatility-Scaled Momentum Baseline (`B_3C_DetMomentum`)
- **Formula / Decision Rule:**
  Using strictly causal time-$t$ trailing 5-session return $R^{\text{trail}}_{5D,i,t}$ and time-$t$ threshold $\theta_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$:
  $$\hat{y}_{i,t} = \begin{cases} 2 \text{ (UP)} & \text{if } R^{\text{trail}}_{5D,i,t} > \theta_{i,t} \\ 0 \text{ (DOWN)} & \text{if } R^{\text{trail}}_{5D,i,t} < -\theta_{i,t} \\ 1 \text{ (NEUTRAL)} & \text{otherwise} \end{cases}$$
- **Leakage Controls:** Both $R^{\text{trail}}_{5D,i,t}$ and $\text{Vol\_20D}_{i,t}$ are strictly causal at session $t$ close.
- **Limitations:** Assumes 5-day return momentum persists at the exact volatility threshold scale; may over-predict directional moves during mean-reverting regimes.

### B2.3 Class-Frequency Prior Baseline (`B_3C_ClassFreq`)
- **Formula / Decision Rule:**
  Estimate empirical training frequencies strictly on `TrainSlice`:
  $$\hat{p}_{\text{train}} = \left(\hat{p}_{\text{DOWN}}, \hat{p}_{\text{NEUTRAL}}, \hat{p}_{\text{UP}}\right)$$
  Generate deterministic reproducible class predictions via fixed-seed stratified sampling:
  $$\hat{y}_{i,t} \sim \text{Categorical}(\hat{p}_{\text{train}}), \quad \text{seed} = 42$$
- **Leakage Controls:** Empirical class probabilities $\hat{p}_{\text{train}}$ come strictly from `TrainSlice`; seeded RNG makes runs deterministic.
- **Limitations:** Random sampling yields expected `Balanced Accuracy ≈ 33.33%` and `Macro F1 ≈ 0.32–0.33`; useful solely as a calibrated prior floor.

---

## 3. Execution & Reporting Requirement for Task 12.10

1. Every baseline must be evaluated across:
   - Expanding walk-forward folds (for `VAL`/CV comparison against ML models), **AND**
   - The held-out `TEST` partition (`3,690` rows) as fixed non-ML reference benchmarks alongside the single frozen champion ML model per target.
2. Baselines must be reported at both **pooled panel level** and **per-stock level** across all 10 equities so ML champions must demonstrably beat both pooled and stock-level baselines.
