# Task 12.14 — Protocol Audit & Preflight Report

**Preflight Verdict:** `PREFLIGHT PASSED — CLEARED FOR STAGE 1 TRAINING`

## 1. Mandatory Pre-Execution Protocol Audit Summary

Audited all **7** locked Task 12.13 protocol files (`final_target_specification.md`, `final_feature_manifest.csv`, `final_model_protocol.csv`, `final_baseline_protocol.csv`, `final_walk_forward_protocol.csv`, `final_champion_selection_rules.md`, `test_evaluation_plan.md`) alongside Task 12.9.1 canonical references (`primary_feature_set.json`, `walk_forward_fold_definitions.csv`, `baseline_protocol_audit.md`, `final_model_selection_protocol.md`, `task12_10_final_training_specification.md`).

### Clarification Notes Documented Prior to Execution
1. **Baseline Scope Alignment:** `final_baseline_protocol.csv` registers `5` baselines where `B_DetMomentum_VolScaled` (`applicable_targets = C3_Primary`) and `B_DetMomentum_Fixed1.5pct` (`applicable_targets = C7_Secondary`) are target-matched, while `B_Majority`, `B_ClassFreq`, and `B_Prev1D_SignMatch` apply to both tracks. To satisfy both `final_baseline_protocol.csv` and Task 12.14 Section 12, all `5` baselines are scored on both `C3` and `C7` with `applicable_per_protocol=True/False`, while Gate G2 uses strictly each track's `applicable_per_protocol=True` baselines.
2. **LightGBM Subsampling Activation:** `final_model_protocol.csv` specifies `subsample=0.8` for both `LGBM_lr03_d3` and `LGBM_lr05_d4_bal`. Consistent with `task12_10_final_training_specification.md` Section 6, `subsample_freq=1` is passed so row subsampling (`0.8`) is active rather than silently ignored.
3. **Inclusive Boundary & `Vol_60D` Match:** Causal `Forward_Return_5D` (`Adj_Close[t+5]/Adj_Close[t] - 1` pre-master-alignment, strictly `<= 2022-07-01`) and `Vol_60D` (`ddof=1`, `2013`-seeded) are verified prior to training with **zero** loading of `TEST` (`>= 2022-07-04`).

## 2. Preflight Check Results

| Check ID | Section | Description | Status | Observed |
| :--- | :--- | :--- | :---: | :--- |
| `PF-01` | Protocol_Docs | Task 12.13 protocol integrity checks all PASS | **PASS** | `11/11 PASS` |
| `PF-02` | Features | 15 Group A features exact match & zero forbidden columns | **PASS** | `count=15, exact_order=True` |
| `PF-03` | Models | 14 fixed model configurations with seed=42 and TRAIN_ONLY policy | **PASS** | `n_models=14, families=5` |
| `PF-04` | Baselines | 5 locked causal baselines verified | **PASS** | `n_baselines=5, causal=5` |
| `PF-05` | Walk_Forward | 3 expanding WF folds & 5-session purges exact match; max Date <= 2022-06-24 | **PASS** | `folds=3, max_val_end=2022-06-24` |
| `PF-06` | Data_Isolation | Pre-TEST slice alignment, WF row counts, zero nulls/inf, zero TEST rows | **PASS** | `pre_rows=20790, wf_counts_ok=True, nulls_or_inf=False` |
| `PF-07` | Governance | Target formulas, Merit Gates (G1-G4), and TEST governance locked | **PASS** | `C3+C7 specs, G1-G4 gates, and Stage-1/Stage-2 rules verified` |
| `PF-08` | Model_Params_Audit | LGBM subsample=0.8 paired with subsample_freq=1 per Task 12.9.1 spec | **PASS** | `Task 12.9.1 specifies subsample_freq=1 for active 0.8 bagging` |

## 3. Pre-Run SHA-256 Manifest
Recorded `27` upstream datasets, Task 12.9.1 contracts, Task 12.10–12.12 prior artifacts, and Task 12.13 protocol locks in `SHA256_manifest.csv`.