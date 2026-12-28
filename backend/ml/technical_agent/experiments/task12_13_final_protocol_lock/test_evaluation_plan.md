# Holdout & TEST Evaluation Plan (Task 12.13 Proposed Protocol Lock)

## 1. Historical Contamination Disclosure (`2022-07-04`..`2023-12-29`)

In the upstream workspace history:
- `TEST` (`2022-07-04`..`2023-12-29`, `369` master trading dates, `3,690` panel rows, isolated by `PURGE_2` `2022-06-27`..`2022-07-01`) was **already evaluated** in Task 12.10 on `C0_Existing_Vol20D_k0.50` (`champion_3c_group_a.joblib` achieved `VAL Macro F1 = 0.3872` vs. `TEST Macro F1 = 0.3355`; `NEUTRAL` recall collapsed from `46.98%` to `14.36%`).
- Task 12.11 diagnosed that window's realized volatility drop (`1.62%` `VAL` $\rightarrow$ `1.15%` `TEST`) and label distribution shifts under `C0`.
- Although neither `C3_Vol60D_k0.50` nor `C7_Fixed_1.5pct` model scores on `TEST` were ever computed or used in Task 12.12 or Task 12.13, **the `2022-07-04`..`2023-12-29` macro-volatility regime is historically known** to the research team.

Therefore, this protocol establishes **two explicit holdout governance rules**:
1. **Zero `TEST` Usage During Research & Model Selection:** No rows from `PURGE_2` or `TEST` (`>= 2022-06-27`) may be read, scored, or referenced during Task 12.13 execution prior to freezing champions on `TRAIN` + `WF-Fold 1..3`.
2. **Legacy `TEST` Limitations vs. Prospective Holdout:** Any evaluation on historical `2022-07-04`..`2023-12-29` `TEST` must be reported as an **out-of-sample retrospective benchmark on a historically known macro regime (2022–2023)** rather than a purely blind discovery holdout. For true zero-prior-knowledge validation, acquiring a **prospective post-2023 holdout** is recommended (Section 4).

---

## 2. Two-Stage Execution & Authorization Gate

Future execution of the locked protocol must proceed in **two strictly separated phases**:

### Stage 1 — Blind Validation Tournament (`TRAIN` & `WF-Fold 1..3` Only)
1. Compute `C3` (`Vol_60D`) and `C7` (`±1.5%`) labels cleanly from `adjusted_stock_data.csv` using strictly causal rules (`Date <= 2022-06-24`).
2. Run all `5` pre-registered baselines ([final_baseline_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_baseline_protocol.csv)) and all `14` model configurations ([final_model_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_model_protocol.csv)) over `WF-Fold 1..3` (`Date <= 2022-06-24`).
3. Apply [final_champion_selection_rules.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_champion_selection_rules.md) to determine whether `C3` and/or `C7` qualifies a champion or yields `NO_USEFUL_ML_CHAMPION_DECLARED`.
4. **Hard Checkpoint / Pause Before Any Holdout Pass:** Report Stage 1 validation results and wait for explicit review/authorization before unlocking Stage 2. If **both** `C3` and `C7` fail the Champion Merit Gate (`NO_USEFUL_ML_CHAMPION_DECLARED`), **Stage 2 is cancelled automatically**.

### Stage 2 — Single-Pass Frozen Evaluation (Strictly Conditional & Authorized)
Executed **only** for tracks that passed Stage 1 Merit Gates (`G1–G4`) and received explicit user authorization:
- **Maximum Permitted ML Evaluations:** At most **1 frozen `C3` champion** (refitted strictly on `TRAIN` `2014-01-02`..`2020-12-31`, `17,120` rows) and/or **1 frozen `C7` champion** (refitted strictly on `TRAIN` `2014-01-02`..`2020-12-31`, `17,120` rows).
- **Required Baseline Comparators:** Evaluate the matching pre-registered baselines (`B_Majority`, `B_ClassFreq`, `B_DetMomentum_VolScaled` / `B_DetMomentum_Fixed1.5pct`, and `B_Prev1D_SignMatch`) on the identical evaluation window.
- **No Unapproved Side Evaluations:** Other `13` runner-up models per track, `C4` sensitivity models, `12`-feature ablations, Group B (`IndiaVIX_Close`), and Group C (`32` full features) are **strictly prohibited** from being evaluated on `TEST`.

---

## 3. Required Holdout Reporting Metrics & Guardrails

If Stage 2 runs (on either authorized legacy `TEST` or a fresh prospective holdout), report without cherry-picking:
1. **Pooled Metrics:** `Macro F1`, `Balanced Accuracy`, `Weighted F1`, `Accuracy`, and full `3×3` confusion matrix (`DOWN=0`, `NEUTRAL=1`, `UP=2`).
2. **Per-Class Diagnostics:** Class support shares vs. predicted class shares (`±pp` bias check), per-class `Precision`, `Recall`, and `F1`.
3. **Per-Stock Breakdown:** Individual `Macro F1` and beat/loss count (`?/10` stocks) vs. `max(non-ML baselines)`.
4. **Volatility-Quartile Stability Check (Diagnostic Output Only):** Verify whether `NEUTRAL` recall and prediction share remain stable across realized volatility quartiles.
5. **Single-Shot Immutability:** Whatever result appears in Stage 2 is **final and logged verbatim**. No post-hoc retraining, threshold shifting, or champion swapping is permitted.

---

## 4. Recommended Alternative: Brand-New Prospective Post-2023 Holdout

Because `2022-07-04`..`2023-12-29` has already been inspected once in Task 12.10/12.11, the scientifically cleanest option after passing Stage 1 validation is to acquire a **fresh prospective NSE holdout window** (`2024-01-08` through latest available adjusted close, preceded by a `>= 5`-session purge after `2023-12-29`):
- Constructed identically from `^NSEI`-aligned `yfinance` adjusted OHLCV data, seeding `Vol_60D` continuously from `2023` sessions so there is zero warmup gap.
- Tested with the **exact Stage 1 frozen `TRAIN`-fit champions** (`C3` and/or `C7`), zero parameter updates, zero feature drift, and zero prior knowledge of 2024+ regime behavior.
- If the user prefers instead to benchmark strictly within the locked 2014–2023 Task 12.8 panel without external network acquisition, legacy `2022-07-04`..`2023-12-29` `TEST` may be evaluated **strictly once** under the Stage 1 Merit Gate and Stage 2 single-pass limits above, clearly labeled as a semi-contaminated retrospective 2022–2023 benchmark.
