# Task 12.14 — Reproducibility & Environment Verification Report

**Execution Timestamp:** 2026-12-01  
**Working Directory:** `/Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research`  
**Stage Scope:** Stage 1 Only (`TRAIN` + `WF-Fold 1..3 [Official VAL]`, `Date <= 2022-06-24`; zero `TEST` rows accessed).

---

## 1. Software & Runtime Environment

| Component | Exact Recorded Version |
| :--- | :--- |
| Python Interpreter | `./backend/venv/bin/python` (`Python 3.13.5`) |
| OS / Platform | macOS (`darwin`) |
| `scikit-learn` | `1.9.1` |
| `lightgbm` | `4.7.0` |
| `numpy` | `2.5.4` |
| `pandas` | `3.1.1` |
| Random Seed (`SEED`) | `42` across all `14` estimators and `B_ClassFreq` per-slice `np.random.default_rng(42)` |

---

## 2. Deterministic Execution Scripts

1. [phase1_preflight.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/phase1_preflight.py):
   - Captured `27` SHA-256 digests (`SHA256_manifest.csv`) prior to tournament execution.
   - Executed `8` mandatory preflight checks (`PF-01`..`PF-08`, all `PASS`).
2. [run_final_tournament.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/run_final_tournament.py):
   - Runtime: `45.22s` for all `2` targets (`C3_Vol60D_k0.50`, `C7_Fixed_1.5pct`) $\times$ `3` folds $\times$ (`5` baselines + `14` fixed models) plus per-stock (`10` equities) and pooled OOF aggregation.
   - Preprocessing (`StandardScaler` for `LogisticRegression` only) and `B_ClassFreq` empirical priors fit strictly inside each training fold.
   - `LGBM_lr03_d3` and `LGBM_lr05_d4_bal` invoke `subsample=0.8, subsample_freq=1` consistently with `task12_10_final_training_specification.md` so row bagging is active.

---

## 3. Data & Protocol Immutability

All `27` files recorded in [SHA256_manifest.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/SHA256_manifest.csv) (raw/adjusted datasets, Task 12.8.2 matrices, Task 12.9.1 contracts, Task 12.10–12.12 artifacts, and Task 12.13 protocol locks) verified unchanged post-execution (`integrity_check.csv`).
