# Baseline Protocol Audit (Task 12.9.1 — Issue 5)

**Audited Source:** `backend/ml/technical_agent/experiments/task12_9_experimental_protocol/baseline_definitions.md`  
**Audit Date:** 2026-12-01  
**Verdict:** **VERIFIED WITH 2 IMPLEMENTATION CLARIFICATIONS**

---

## 1. Per-Baseline Leakage & Formula Audit

| Baseline ID | Target | Decision Rule / Formula Audited | Uses VAL/TEST Labels? | Uses Only $\le t$ Info? | Audit Status | Required Clarification / Correction |
| :--- | :--- | :--- | :---: | :---: | :---: | :--- |
| **`B_5D_Majority`** | `Target_5D` | $\hat{y}_{i,t} = \arg\max_{c \in \{0,1\}} \sum_{\text{TrainSlice}} \mathbb{I}(y = c)$ | **NO** (strictly `TrainSlice` mode; `1.0` on `TRAIN` at `53.83%`) | **YES** | **PASS** | None. Must recompute `TrainSlice` mode inside each walk-forward fold separately rather than hardcoding `1.0` across sub-folds. |
| **`B_5D_AlwaysUP`** | `Target_5D` | $\hat{y}_{i,t} = 1, \; \hat{p}_{i,t} = 1.0$ | **NO** | **YES** (deterministic constant) | **PASS** | None. |
| **`B_5D_Prev1D_Mom`** | `Target_5D` | $\hat{y}_{i,t} = \mathbb{I}(\text{Daily\_Return}_{i,t} > 0)$; rank score $s_{i,t} = \text{Daily\_Return}_{i,t}$ | **NO** | **YES** (`Daily_Return` closes at $t$) | **PASS** | None. Tie rule ($\text{Daily\_Return}_{i,t} = 0 \implies \hat{y} = 0$) is deterministic and causal. |
| **`B_5D_Past5D_Mom`** | `Target_5D` | $R^{\text{trail}}_{5D,i,t} = \exp\left(\sum_{k=0}^4 \text{Log\_Return}_{i,t-k}\right) - 1$; $\hat{y}_{i,t} = \mathbb{I}(R^{\text{trail}}_{5D,i,t} > 0)$ | **NO** | **YES** (uses $t-4 \dots t$) | **PASS WITH CLARIFICATION** | **Clarification C-01 (Master-Calendar Seeding):** `adjusted_stock_data.csv` contains 12 non-master calendar dates in 2014–2020 (including `2014-01-01`). When seeding the first 4 dates of `TRAIN` (`2014-01-02`..`2014-01-07`) from 2013 data, filter `adjusted_stock_data.csv` to `^NSEI` calendar dates (2013 `^NSEI` + 2014–2023 master calendar) so `Log_Return` matches `model_features_X.csv` identically and skips `2014-01-01` cleanly. For `VAL` and `TEST`, compute `rolling(5)` on the continuous 2,453-session panel (`PURGE_1`/`PURGE_2` supply causal $t-4 \dots t-1$ returns) before slicing `VAL`/`TEST`. |
| **`B_3C_Majority`** | `Target_3Class` | $\hat{y}_{i,t} = \arg\max_{c \in \{0,1,2\}} \sum_{\text{TrainSlice}} \mathbb{I}(y = c)$ | **NO** (strictly `TrainSlice` mode; `1` = `NEUTRAL` at `41.80%`) | **YES** | **PASS** | None. |
| **`B_3C_DetMomentum`** | `Target_3Class` | Predict `2 (UP)` if $R^{\text{trail}}_{5D,i,t} > \theta_{i,t}$, `0 (DOWN)` if $R^{\text{trail}}_{5D,i,t} < -\theta_{i,t}$, else `1 (NEUTRAL)`, where $\theta_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$ | **NO** | **YES** (both $R^{\text{trail}}_{5D}$ and $\text{Vol\_20D}$ available at close $t$) | **PASS** | Class mapping (`0=DOWN, 1=NEUTRAL, 2=UP`) verified 100% consistent with `Target_3Class_Num` in `targets_y.csv`. Apply Clarification C-01 for `TRAIN` days `0..3`. |
| **`B_3C_ClassFreq`** | `Target_3Class` | $\hat{y}_{i,t} \sim \text{Categorical}(\hat{p}_{\text{TrainSlice}})$, `np.random.default_rng(42)` | **NO** (priors fit on `TrainSlice` only) | **YES** | **PASS WITH CLARIFICATION** | **Clarification C-02 (Per-Fold RNG Reset & Train-Only Priors):** Must estimate $\hat{p}_{\text{TrainSlice}}$ strictly on each fold's training slice (never pooled `TRAIN+VAL` or `TEST`), and use independent deterministic seeds per evaluation slice (e.g., `seed=42` for `VAL`, `seed=43` for `TEST`) so `VAL` draws do not shift `TEST` draws. Also log deterministic expected probabilities $\hat{p}_{\text{TrainSlice}}$ alongside sampled labels. |

---

## 2. Final Verification Summary
- **Zero Target Leakage:** None of the 7 baselines access `VAL` or `TEST` targets when forming decision rules.
- **Zero Future-Bar Features:** Momentum baselines rely strictly on $\text{Adj\_Close}$ returns and $\text{Vol\_20D}$ computed up to close of session $t$.
- **Incorporation:** Clarifications **C-01** and **C-02** are locked into `task12_10_final_training_specification.md`.
