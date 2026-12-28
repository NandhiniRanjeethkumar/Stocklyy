# Final Champion Selection Rules (Task 12.13 Proposed Protocol Lock)

**Applicable Tracks:** Evaluated independently per co-registered target track:
1. **Primary Track:** `C3_Vol60D_k0.50` ($\theta^{(C3)}_{i,t} = 0.50 \times \text{Vol\_60D}_{i,t} \times \sqrt{5}$)
2. **Secondary Co-Registered Track:** `C7_Fixed_1.5pct` ($\theta^{(C7)}_{i,t} = 0.015$)

*(Sensitivity-only candidate `C4_Vol126D_k0.50` is excluded from model training and champion selection.)*

---

## 1. Evaluation Window & Blinding Rules

- **Candidate Pool:** Exactly the `14` fixed hyperparameter configurations in [final_model_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_model_protocol.csv), trained exclusively on causal Group A (`15` features) in [final_feature_manifest.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_feature_manifest.csv).
- **Walk-Forward Evaluation Scope:** Strictly `WF-Fold 1`, `WF-Fold 2`, and `WF-Fold 3 (Official VAL)` defined in [final_walk_forward_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_walk_forward_protocol.csv) (every date $\le$ `2022-06-24`, with `5`-session horizon purges enforced before every validation slice).
- **Hard TEST Blinding:** Zero rows from `PURGE_2` (`2022-06-27`..`2022-07-01`) or `TEST` (`2022-07-04`..`2023-12-29`) may be read, scored, or referenced during candidate ranking, tie-breaking, or merit qualification.

---

## 2. Step-by-Step Candidate Qualification & Ranking

For each target track (`C3_Vol60D_k0.50` and `C7_Fixed_1.5pct`), apply the following rules in strict sequence:

### Step A — Non-Degeneracy (Class-Collapse) Gate [MANDATORY]
A model candidate is **DISQUALIFIED** if any of the following occur on `WF-Fold 3 (Official VAL)` (or on the 3-fold `WF` aggregate):
1. **Predicted Class Minimum Share < 10.0%:**
   $$\min_{c \in \{0, 1, 2\}} \frac{N_{\text{pred}=c}}{N_{\text{VAL}}} < 0.10$$
   This blocks minority-class abandonment (`DOWN`/`UP` under-prediction or majority-`NEUTRAL` collapse observed in Task 12.10).
2. **Zero Per-Class Recall:** Any true class $c \in \{0, 1, 2\}$ has $\text{Recall}_c = 0.0$ on `WF-Fold 3 (Official VAL)`.

### Step B — Primary Ranking Criterion
Among non-degenerate candidates, rank in descending order of **Equal-Weighted Walk-Forward Mean Macro F1**:
$$\text{WF Mean Macro F1} = \frac{1}{3}\sum_{f=1}^{3} \text{Macro F1}(\text{WF-Fold } f)$$
Secondary reported metrics (logged for all candidates, never replacing Primary Rank): `WF Mean Balanced Accuracy`, `WF-Fold 3 (Official VAL) Pooled Macro F1`, `WF-Fold 3 Cross-Stock Mean Macro F1`, `WF-Fold 3 Weighted F1`, `WF-Fold 3 Accuracy`, and per-class Precision/Recall (`DOWN=0`, `NEUTRAL=1`, `UP=2`).

### Step C — Deterministic Tie-Breaker Hierarchy
If two non-degenerate candidates differ by `< 0.0020` in `WF Mean Macro F1`, break ties strictly in this order:
1. Higher **`WF Mean Balanced Accuracy`** across `WF-Fold 1..3`.
2. Higher **`WF-Fold 3 (Official VAL)` Cross-Stock Mean Macro F1** (unweighted average across the `10` NSE symbols).
3. Lower **`WF Macro F1` Standard Deviation** across `WF-Fold 1..3`.
4. **Model Simpler-Family & Regularization Precedence:** `LogisticRegression` $\succ$ `RandomForest` / `ExtraTrees` $\succ$ `HistGradientBoosting` / `LightGBM`; within the same family, prefer stronger regularization (`smaller C`, shallower `max_depth`/`num_leaves`, larger `min_samples_leaf`/`l2_regularization`).

---

## 3. Champion Merit Gate (Proof of Signal Beyond Baselines)

Even the highest-ranked non-degenerate ML model **MUST NOT** automatically be declared a valid champion. To qualify as a useful ML champion on its target track, the top-ranked candidate must pass **ALL FOUR** of the following pre-registered merit gates against [final_baseline_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_baseline_protocol.csv):

| Gate ID | Criterion | Exact Pass Condition |
| :--- | :--- | :--- |
| **G1 — Prior Margin** | Meaningful gain over calibrated empirical class-prior sampling (`B_ClassFreq`) | `WF Mean Macro F1 >= B_ClassFreq_WF_Mean + 0.020` **AND** `VAL Macro F1 >= B_ClassFreq_VAL + 0.020` |
| **G2 — Baseline Dominance** | Strict superiority over all pre-registered non-ML baselines (`B_Majority`, `B_ClassFreq`, `B_DetMomentum_*`, `B_Prev1D_SignMatch`) | `WF Mean Macro F1 > max(WF_Mean_Baselines)` **AND** `VAL Macro F1 > max(VAL_Baselines)` (`margin > 0.000`) |
| **G3 — Cross-Stock Generalization** | Breadth across the 10-stock panel on `WF-Fold 3 (Official VAL)` | Beats `max(B_ClassFreq, B_DetMomentum_*, B_Prev1D_SignMatch)` per-stock Macro F1 on **$\ge 6 / 10$ stocks** |
| **G4 — Temporal Consistency** | Stability across historical regimes (`WF-Fold 1..3`) | Beats `B_ClassFreq` in **$\ge 2 / 3$ walk-forward folds**, with every fold Macro F1 $\ge 0.300$ |

---

## 4. Explicit Rule for Declining Champion Selection (Null Hypothesis)

If **zero** of the `14` model configurations passes both **Step A (Non-Degeneracy)** and **all four Champion Merit Gates (G1–G4)** on a given target track:
1. The experiment **MUST formally decline to select an ML champion** on that track and emit:
   `CHAMPION STATUS: NO_USEFUL_ML_CHAMPION_DECLARED`
2. Do **NOT** relax the `+0.020` Macro F1 margin, lower the `< 10%` collapse floor, substitute unapproved Group B/C features, inspect `TEST` to rescue a model, or hand-pick a different hyperparameter configuration after seeing validation results.
3. Both tracks failing their merit gates is a **scientifically valid negative result**: it demonstrates that the 15 causal Group A technical indicators alone do not provide generalizable multi-stock 5-day directional edge above baseline heuristics on pre-2022 data, halting unnecessary holdout/test risk.

---

## 5. Frozen Refit & Validation-Only Feature Sensitivity Check

- **Strict Champion Refit Scope:** Whenever a champion qualifies on a track, the final deployable/evaluable artifact is refitted strictly on `TRAIN` (`2014-01-02`..`2020-12-31`, `17,120` rows), keeping `random_state=42`, with any `StandardScaler` fit strictly on `TRAIN` (`17,120` rows). `VAL` (`3,620` rows) is **NEVER** merged into training prior to holdout evaluation.
- **Validation-Only 12-Feature Volatility Sensitivity Diagnostic:** After primary champion selection/rejection is finalized on the locked `15`-feature Group A matrix, one pre-registered diagnostic may be executed strictly on `WF-Fold 1..3` excluding `{Vol_20D, BB_Width, ATR_Pct_14}` (`12` features) to quantify regime-proxy dependence. This diagnostic **cannot** alter champion selection or trigger extra `TEST` passes under this protocol lock.
