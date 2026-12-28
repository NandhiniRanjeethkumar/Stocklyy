# Task 12.40 — Phase F: Pre-Committed Promotion Gate Report

**Machine-Readable Outcome:** [promotion_gate_results.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/promotion_gate_results.json)

All six thresholds (`G1–G6`) were declared in [run_qlike_volatility_suite.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/run_qlike_volatility_suite.py) **before final run inspection** and enforced strictly without post-hoc threshold relaxation.

---

## 1. Promotion Gate Scorecard

| Gate | Pre-Committed Requirement | `5d` `M_LGBM_Gamma` | `5d` `M_InnerCV_Ensemble` | `21d` `M_LGBM_Gamma` | `21d` `M_InnerCV_Ensemble` |
| --- | --- | :---: | :---: | :---: | :---: |
| **G1 — Variance & Point Accuracy** | `QLIKE < GJR-GARCH` AND `MAE < min(EWMA, GJR)` AND `RMSE <= GJR` | **PASS** (`0.5034 < 0.5170`) | **PASS** (`0.5006 < 0.5170`) | **FAIL** (`0.3226 > 0.3156`) | **PASS** (`0.3127 < 0.3156`) |
| **G2 — Cross-Fold Repeatability** | Beat `GJR` QLIKE `3/3` folds AND `EWMA` MAE `3/3` folds | **PASS** (`3/3` & `3/3`) | **PASS** (`3/3` & `3/3`) | **FAIL** (`2/3` QLIKE) | **FAIL** (`2/3` QLIKE) |
| **G3 — Company & Regime Safety** | `>=75%` stocks `< EWMA MAE`, `>=65%` `< GJR QLIKE`, `Max MASE < 1.15`, `Regime <= 1.00` | **PASS** (`76/77`, `68/77`, `1.0329`, `0.9444`) | **PASS** (`74/77`, `69/77`, `1.0388`, `0.9506`) | **FAIL** (`43/77` `< GJR QLIKE`) | **PASS** (`75/77`, `51/77`, `1.0479`, `0.9050`) |
| **G4 — Interval Calibration (`80/95%`)** | `PICP80 in [77,83]`, `PICP95 in [93.5,96.5]`, `MinFold95 >= 91`, `MinComp95 >= 88`, `MaxComp95 <= 99.5`, `HIGH >= 75/91`, `W95 < M1` | **FAIL** *(`I3` `93.41% < 93.5%`; `I1` `MinComp 87.55% < 88%`)* | **FAIL** *(same `I3`/`I1` gap)* | **FAIL** *(all methods `< 93.5%` pooled & `MinFold95 < 91%`)* | **FAIL** *(same `21d` under-coverage)* |
| **G5 — Zero Leakage / Purge** | `Date <= 2022-06-24`, zero `TEST`/`PURGE_2`, horizon purge, inner-CV weights | **PASS** | **PASS** | **PASS** | **PASS** |
| **G6 — Reproducible Positive Output** | `seed = 42`, `v_hat > 0`, isolated artifacts verified | **PASS** | **PASS** | **PASS** | **PASS** |
| **Final Gate Verdict** | **All `6/6` required** | **NOT PASSED** | **NOT PASSED** | **NOT PASSED** | **NOT PASSED** |

**Outcome:** **Zero candidates cleared all 6 gates simultaneously.** Per the strict promotion policy, **gates were NOT weakened** and **`M1_Shrunk_LogDrift_Conformal` remains the production fallback**.
