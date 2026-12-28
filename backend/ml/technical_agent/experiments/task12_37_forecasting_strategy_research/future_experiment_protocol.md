# Task 12.37 — Phase F: Future Experiment Protocol & Promotion Gates

To prevent repeated validation overfitting ("tuning on `WF-Fold 3`") and enforce strict scientific discipline on future Stockly experiments, every future model evaluation must adhere to this locked protocol before inspecting out-of-sample outcomes.

---

## 1. Data Partitioning & Permanent Quarantine Rules

1. **Permanently Closed `TEST` Partition (`2022-07-04` to `2023-12-29` + `PURGE_2` `2022-06-27..2022-07-01`):**
   - **Must remain permanently sealed and untouched** across all Phase 1–3 data expansion and model-development cycles.
   - Any script reading historical panels for development/ablation must hard-assert `max(Date) <= "2022-06-24"` at ingest time.
   - Only a **single, final, pre-registered release candidate** (that has already passed every Development & Walk-Forward Gate below) may ever be authorized for a one-shot final confirmation check — zero post-test tuning permitted.
2. **Chronological Expanding-Window Walk-Forward Folds (`Date <= 2022-06-24`):**
   - Preserve expanding chronological validation folds aligned to market cycles, with **explicit horizon-aware purging**:
     - For horizon $h \in \{5, 21\}$ trading sessions, require $\text{target\_date}(x_{\text{train}}) = t_{\text{train}} + h < t_{\text{val, start}}$.
     - Therefore purge gap $\ge 5$ sessions for `1w` (`h=5`) and **$\ge 21$ sessions for `1m` (`h=21`)** between the last training observation and the first validation observation *(correcting fixed 5-day fold boundaries when evaluating `h=21`!)*.
     - Evaluate across **`>= 3` chronological folds** (expanding pre-2017 -> 2017–2019 low-vol -> 2019–2020 COVID shock -> 2021–2022 H1 liquidity/tightening cycle) + **sample-overlap weighting** (`w_i = 1 / h` or non-overlapping block cross-check) during training.

---

## 2. Reproducibility, Preprocessing & Evaluation Standards

- **Deterministic Seeding:** Fix `RANDOM_SEED = 42` across NumPy, Python `random`, scikit-learn, LightGBM, XGBoost, and PyTorch (if later evaluated). Log exact package/CPU versions alongside SHA-256 dataset hashes.
- **Training-Only Preprocessing:** Fit Winsorization quantiles, imputation medians, scalers, GARCH variance filters, and quantile conformal residual buffers **inside each fold's training window only** (`<= train_end_date`), never across pooled dev data.
- **Mandatory Baselines:** Every candidate must be benchmarked against:
  1. **`B0_Naive_Persistence`**: Flat $C_t$ persistence + trailing Gaussian volatility intervals.
  2. **`B1_Moving_Avg_MeanRev`**: Mean-reversion baseline toward trailing SMA-20.
  3. **`M1_Shrunk_LogDrift_Conformal`**: Current production fallback (`FIT_WINDOW_BARS=253`, `DRIFT_SHRINKAGE=0.25`, split-conformal bands).
- **Mandatory Evaluation Dimensions:**
  - **Horizons:** Both **`5` sessions (`1w`)** and **`21` sessions (`1m`)**.
  - **Point Metrics:** `MAE` (primary monetary accuracy), `RMSE` (tail error penalty), `MASE` vs `B0` ($\text{MAE}_{\text{model}} / \text{MAE}_{B0}$), and **Pinball / Quantile Loss** averaged across $\tau \in \{0.025, 0.10, 0.50, 0.90, 0.975\}$.
  - **Directional / Calibration Metrics:** `Balanced Accuracy` and `ROC-AUC` (for probabilities; strictly separating calibration from raw accuracy), plus **`PICP_80%`**, **`PICP_95%`**, mean relative **`Width_80%`**, mean relative **`Width_95%`**, and **Winkler / Interval Score**.
  - **Granularity:** Report metrics pooled across all observations **AND stratified by**:
    1. Chronological Walk-Forward Fold (`Fold 1..K`).
    2. Individual Company (`Per-Company` win rate).
    3. Causal Volatility Regime (`LOW`, `NORMAL`, `HIGH`) & Trend Regime (`UPWARD`, `DOWNWARD`, `SIDEWAYS`).

---

## 3. Anti-Data-Snooping & Anti-Repeated-Tuning Protocol

To avoid repeating false-discovery overfitting across `Fold 3 (VAL)`:
1. **Separate Inner Search vs. Outer Evaluation:** Hyperparameter selection (`alpha`, `max_depth`, quantile penalties) must run exclusively inside an **inner purged time-series split within `TRAIN` (`<= 2020-12-31`)**. **Zero iterative tuning directly against `VAL` (`2021-01-08..2022-06-24`)** is allowed.
2. **Experiment Trial Budget & Deflated Tracking:** Pre-register candidate hypotheses (`<= 12` structured model configs per milestone) and track **multiple-testing count ($N_{\text{trials}}$)**; reject narrow `0.1%` noisy improvements that disappear under tiny seed or window shifts.

---

## 4. Objective Production Promotion Gates (Pre-Committed)

A candidate ML model may replace or upgrade `M1_Shrunk_LogDrift_Conformal` for a given horizon **ONLY if ALL 6 gates pass simultaneously**:

| Gate | Requirement | Objective Threshold |
| :---: | --- | --- |
| **G1 — Superior Point/Median Accuracy** | Beat **`B0`**, **`B1`**, AND **`M1`** on pooled out-of-sample `MAE` and `RMSE` | **`MASE < 0.985`** vs `B0` **AND** strict pooled `MAE < MAE(M1)` & `RMSE <= RMSE(M1)` (meaningful improvement, not noise `0.999`) |
| **G2 — Cross-Fold Repeatability** | Consistent superiority across chronological folds | Beats both `B0` and `M1` on **`>= 2 / 3` folds** (or `>= 75%` of folds) **AND** final validation fold `MASE < 1.000` (eliminating Fold-3 collapses) |
| **G3 — Cross-Company Breadth** | Not carried by 1–2 outlier tickers | Beats `B0` on **`>= 60%` of evaluated stocks** (`>= 6 / 10` on baseline panel, or `>= 30 / 50` on expanded panel) without >5% MAE degradation on any constituent |
| **G4 — Regime Robustness** | Safe behavior across `SIDEWAYS`, `HIGH` vol & crisis states | Must **not regress below `MASE = 1.015`** in any volatility or trend regime (`LOW`/`NORMAL`/`HIGH`, `UPWARD`/`DOWNWARD`/`SIDEWAYS`) |
| **G5 — Uncertainty Calibration (`80%` & `95%`)** | Reliable, regime-responsive prediction intervals | **`PICP_80` within `[77%, 83%]`** and **`PICP_95` within `[93%, 97%]`** globally AND **`>= 74%` (`80%`) / `>= 88%` (`95%`) inside `HIGH` volatility**, with strictly narrower or comparable interval score than `M1` |
| **G6 — Latency, Leakage & Production Safety** | Reproducible causal execution under FastAPI constraints | Zero future-perturbation failures; deterministic SHA-verified artifact; inference **< 250ms per stock**; preserves `1w`/`1m`, Base-100, and mandatory disclaimer contracts |

> **Partial Upgrade Rule:** If conditional **uncertainty calibration** (`G5`, e.g., GARCH + `I3_Regime_Conformal` bands) passes `G5–G6` cleanly while point-return ML still fails `G1–G4`, **only the uncertainty interval layer** may be promoted independently while retaining `M1`'s conservative shrunk drift trajectory (`NO FALSE DIRECTIONAL CLAIMS`).
