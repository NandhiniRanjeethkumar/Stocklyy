# Task 12.13 — Final Technical Agent Experiment Protocol Lock

> [!IMPORTANT]
> **Status / Verdict:** `FINAL PROTOCOL READY FOR REVIEW`
> This is a strictly pre-training protocol design and verification package. **Zero** models were trained, **zero** scalers were fitted, **zero** hyperparameters were tuned, and **zero** `TEST` labels or predictions were computed or inspected. All prior Task 12.8–12.12 datasets and audit artifacts remain bit-for-bit unchanged (verified via SHA-256).

---

## 1. Executive Summary & Core Proposed Decisions

Drawing exclusively on causal `TRAIN` (`2014-01-02`..`2020-12-31`, `17,120` rows) and approved walk-forward validation slices (`WF-Fold 1..3`, `Date <= 2022-06-24`) from Tasks 12.10–12.12, this protocol locks a controlled, two-track multi-stock experiment before any new model training begins:

1. **Co-Registered Targets (Preventing Multiple-Testing Inflation):**
   - **Primary Target:** `C3_Vol60D_k0.50` ($\theta^{(C3)}_{i,t} = 0.50 \times \text{Vol\_60D}_{i,t} \times \sqrt{5}$) — directly targets the regime-sensitivity failure diagnosed in Task 12.11 (`VAL` volatility-quartile `NEUTRAL` spread cut `55%` from `22.93 pp` under `C0` to `10.21 pp`, tightest `WF1..3` range at `3.58 pp`, `43.61%`/`41.38%` `NEUTRAL` balance, only `6.27%` `VAL` label shift from `C0`).
   - **Secondary Co-Registered Target:** `C7_Fixed_1.5pct` ($\theta^{(C7)}_{i,t} = 0.015$, i.e. $\pm 1.5\%$) — tests a zero-drift (`CV = 0.00%`), economically meaningful fixed transaction-cost hurdle (`5.97 pp` `VAL` volatility-quartile spread, `38.13%`/`36.19%` `NEUTRAL`).
   - **Sensitivity-Only (Excluded from Main Tournament):** `C4_Vol126D_k0.50` (`0.50 * Vol_126D * sqrt(5)`) is retained solely as documented Task 12.12 reference (`5.91 pp` quartile spread, `5.23 pp` WF range) so the tournament remains strictly two-track.
2. **Locked Feature Matrix (15 Causal Group A Features):**
   - Retains the exact `15` scale-normalised, causal features from `task12_9_1_protocol_finalisation/primary_feature_set.json`, excluding all `16` unnormalised price/volume/level features, `IndiaVIX_Close`, `Macro_Imputed_Flag`, `Forward_*`, `Target_*`, `Date`, `Symbol`, `Split`, and **`Vol_60D`** (preventing tree models from directly reading `C3`'s threshold denominator).
   - Explicitly flags `Vol_20D`, `BB_Width`, and `ATR_Pct_14` as `INCLUDED_MONITORED`: moving from `C0` to `C3` reduces their `is_NEUTRAL` target coupling by `50%–65%` on `TRAIN`+`VAL`, and under `C7` their sign flips negative (physical dispersion risk).
3. **Locked Model Grid & Baselines (Zero Hyperparameter Search):**
   - `14` fixed model configurations across `5` families (`LogisticRegression` ×4 with `StandardScaler` fit train-fold only, `RandomForest` ×4, `ExtraTrees` ×2 balanced-only, `HistGradientBoosting` ×2, `LightGBM` ×2), all `random_state=42`.
   - `5` causal non-ML comparators (`B_Majority`, `B_ClassFreq`, `B_DetMomentum_VolScaled`, `B_DetMomentum_Fixed1.5pct`, `B_Prev1D_SignMatch`).
4. **Strict Merit Gates & Null-Hypothesis Protection:**
   - Primary ranker is `WF Mean Macro F1` subject to a **hard `< 10%` predicted class-share non-degeneracy gate** on `WF-Fold 3 (Official VAL)`.
   - To earn champion status, a model must beat `B_ClassFreq` by **$\ge +0.020$ Macro F1** on both `WF Mean` and `Official VAL`, beat **all** non-ML baselines (`> 0.000`), and outperform on **$\ge 6 / 10$ stocks** and **$\ge 2 / 3$ folds**. Otherwise, the protocol **must declare `NO_USEFUL_ML_CHAMPION_DECLARED` and halt before holdout evaluation**.
5. **TEST Governance & Clean Holdout Recommendation:**
   - Formally discloses that historical `TEST` (`2022-07-04`..`2023-12-29`, `3,690` rows) was previously observed under `C0` in Tasks 12.10–12.11 (`0.3872` $\rightarrow$ `0.3355` Macro F1, `1.62%` $\rightarrow$ `1.15%` realized volatility) and is therefore **semi-contaminated** for purely blind claims.
   - Enforces Stage 1 (validation-only tournament) followed by a hard authorization gate before Stage 2 (`<= 1` frozen `C3` champion and/or `<= 1` frozen `C7` champion), and recommends acquiring a **fresh post-2023 prospective holdout (`2024-01-08+`)** if true blind out-of-sample testing is desired.

---

## 2. Target Validation & Causal Feature-Coupling Summary (`TRAIN` & `VAL` Only)

### 2.1 Target Balance & Volatility Stability (From Task 12.12, Zero `TEST`)

| Candidate ID | Role | `TRAIN` Neutral | `WF-Fold 1` Neutral | `WF-Fold 2` Neutral | `WF-Fold 3 (VAL)` Class Split (`D / N / U`) | `WF` Range | `VAL` Vol-Quartile Neutral Spread |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `C0_Existing_Vol20D_k0.50` | Legacy Reference | `41.80%` | — | — | `— / 39.81% / —` | `2.43 pp` | **`22.93 pp`** |
| **`C3_Vol60D_k0.50`** | **Primary Target** | `43.61%` | `43.76%` | `44.96%` | `26.66% / 41.38% / 31.96%` | **`3.58 pp`** | **`10.21 pp`** |
| **`C7_Fixed_1.5pct`** | **Secondary Target** | `38.13%` | `41.36%` | `33.73%` | `29.28% / 36.19% / 34.53%` | `7.64 pp` | **`5.97 pp`** |
| `C4_Vol126D_k0.50` | Sensitivity Docs-Only | `44.94%` | — | — | `— / 41.99% / —` | `5.23 pp` | `5.91 pp` |

### 2.2 Volatility-Proxy Feature Audit (`corr_is_neut`, `TRAIN` `17,120` / `VAL` `3,620` Only)

| Feature | Manifest Status | `C0` (`Vol_20D`) `TRAIN` / `VAL` | `C3` (`Vol_60D`) `TRAIN` / `VAL` | `C7` (`±1.5%`) `TRAIN` / `VAL` | Audit Interpretation |
| :--- | :--- | :---: | :---: | :---: | :--- |
| `Vol_20D` | `INCLUDED_MONITORED` | `+0.1399` / `+0.1756` | `+0.0557` / `+0.0627` | `-0.1053` / `-0.0510` | Denominator self-coupling removed in `C3` (`-60%`/`-64%`); inverse physical dispersion under `C7`. |
| `BB_Width` | `INCLUDED_MONITORED` | `+0.1064` / `+0.1239` | `+0.0381` / `+0.0415` | `-0.0764` / `-0.0297` | Coupling reduced `~65%` under `C3`; inverse physical dispersion under `C7`. |
| `ATR_Pct_14` | `INCLUDED_MONITORED` | `+0.0720` / `+0.1241` | `+0.0333` / `+0.0660` | `-0.1323` / `-0.0565` | Causal intraday range volatility; coupling drops `~47%–54%` under `C3`. |

*(One pre-registered validation-only `12`-feature diagnostic excluding `{Vol_20D, BB_Width, ATR_Pct_14}` may be logged after primary `15`-feature selection, without modifying champion decisions.)*

---

## 3. Protocol Integrity & Deliverable Checklist

All **10** deliverables in `backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/` are complete and verified:

| # | Deliverable | Verified Contents |
| :---: | :--- | :--- |
| 1 | [task12_13_protocol_lock_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/task12_13_protocol_lock_report.md) | Executive protocol synthesis, evidence summary, and review sign-off items. |
| 2 | [final_target_specification.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_target_specification.md) | Exact `C3`, `C7`, and `C4` formulas, `ddof=1` `Vol_60D` warmup from 2013, inclusive `NEUTRAL` boundaries, and purge rules. |
| 3 | [final_feature_manifest.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_feature_manifest.csv) | `41` manifest rows: exact match to Task 12.9.1 `15` Group A features + explicit exclusions (`IndiaVIX_Close`, `Macro_Imputed_Flag`, `16` level cols, `Forward_*`, `Target_*`, IDs). |
| 4 | [final_model_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_model_protocol.csv) | `14` fixed estimator configs (`LR`×4, `RF`×4, `ET`×2, `HGB`×2, `LGBM`×2), `random_state=42`, `TRAIN_ONLY` fit policy. |
| 5 | [final_baseline_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_baseline_protocol.csv) | `5` causal baselines (`B_Majority`, `B_ClassFreq`, `B_DetMomentum_VolScaled`, `B_DetMomentum_Fixed1.5pct`, `B_Prev1D_SignMatch`). |
| 6 | [final_walk_forward_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_walk_forward_protocol.csv) | `3` expanding folds matching Task 12.9.1 dates (`max val_end_date = 2022-06-24`), each with `5`-session horizon purges. |
| 7 | [final_champion_selection_rules.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_champion_selection_rules.md) | `< 10%` collapse disqualification, `WF Mean Macro F1` ranking, 4-step tie-breakers, `G1–G4` merit gates, and explicit `NO_USEFUL_ML_CHAMPION_DECLARED` halt rule. |
| 8 | [test_evaluation_plan.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/test_evaluation_plan.md) | Two-stage execution gate, `<= 1` frozen model per qualifying track, legacy 2022–2023 disclosure, and prospective post-2023 holdout option. |
| 9 | [protocol_integrity_check.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/protocol_integrity_check.csv) | `11/11` integrity and compliance checks passed (`CHK-01` through `CHK-11`). |
| 10 | [diagnostic_log.txt](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/diagnostic_log.txt) | Full SHA-256 checksums, target/feature audit telemetry, and schema fixes applied during lock verification. |

---

## 4. Proposed Decisions Awaiting User Review

Before authorizing training execution under Task 12.14+, confirm:
1. **Target Lock Approval:** Proceed with **`C3_Vol60D_k0.50`** (Primary) and **`C7_Fixed_1.5pct`** (Secondary co-registered), leaving `C4` strictly documentation-only.
2. **Feature Lock Approval:** Retain all **`15` Group A features** (`Vol_20D`, `BB_Width`, `ATR_Pct_14` flagged `INCLUDED_MONITORED`) with one validation-only `12`-feature sensitivity check logged post-selection.
3. **Holdout Strategy Choice (Post-Validation Only, Conditional on Passing Merit Gates G1–G4):**
   - *Option A (Recommended):* Run Stage 1 validation (`TRAIN` + `WF1..3`) first; if a champion passes Merit Gates `G1–G4`, acquire a brand-new **post-2023 prospective holdout (`2024-01-08+`)** for uncontaminated final testing.
   - *Option B:* Run Stage 1 validation first; if a champion passes Merit Gates `G1–G4`, perform a single-pass frozen benchmark on legacy `TEST` (`2022-07-04`..`2023-12-29`) clearly labeled as a semi-contaminated retrospective window.

`FINAL PROTOCOL READY FOR REVIEW`
