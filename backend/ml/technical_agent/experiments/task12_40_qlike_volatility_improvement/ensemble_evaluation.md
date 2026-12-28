# Task 12.40 — Phase C/D: Inner-CV ML + GJR-GARCH Ensemble Evaluation

**Inner-CV Weights Log:** [ensemble_inner_cv_weights.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/ensemble_inner_cv_weights.csv)

---

## 1. Strictly Causal Inner-CV Blend Protocol (Zero Outer Validation Peeking)

To evaluate combining non-linear cross-company multi-factor ML (`M_LGBM_Gamma_Deviance`) with recursive leverage econometrics (`B3_GJR_GARCH_1_1`):
$$\hat{v}_{\text{ens}} = w_{\text{ml}}\,\hat{v}_{\text{LGBM\_Gamma}} + (1 - w_{\text{ml}})\,\hat{v}_{\text{GJR\_GARCH}}$$
we selected $w_{\text{ml}} \in \{0.0, 0.25, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0\}$ **strictly inside each outer training fold** using only its chronological final 20% pre-purge slice (`target_date < val_start_date`):

| Horizon | Outer Fold | Inner Chronological Cut Date | Chosen $w_{\text{ML}}$ | Chosen $w_{\text{GJR}}$ | Inner-CV QLIKE |
| :---: | --- | :---: | ---: | ---: | ---: |
| `5` | `WF-Fold 1` (`2017–2019`) | `2016-06-03` | `0.90` | `0.10` | `0.4690` |
| `5` | `WF-Fold 2` (`2019–2020`) | `2017-10-26` | `0.80` | `0.20` | `0.4400` |
| `5` | `WF-Fold 3` (`2021–2022`) | `2019-03-15` | `0.40` | `0.60` | `0.5279` |
| `21` | `WF-Fold 1` (`2017–2019`) | `2016-05-17` | `1.00` | `0.00` | `0.2010` |
| `21` | `WF-Fold 2` (`2019–2020`) | `2017-10-09` | `0.40` | `0.60` | `0.2078` |
| `21` | `WF-Fold 3` (`2021–2022`) | `2019-02-25` | **`0.00`** | **`1.00`** | `0.3928` |

---

## 2. Out-of-Sample Ensemble Gains & Inner-CV Caveat

1. **`5d` Outcome (Strongest Overall Volatility Model in Task 12.40):**
   - `M_InnerCV_ML_GJR_Ensemble` achieved **`MAE = 12.1724%`** (`< GJR 12.6727%`, `< EWMA 13.3390%`), **`RMSE = 18.9004%`** (**lowest of all 15 methods**, `< GJR 19.4204%`), and **`QLIKE = 0.5006`** (beating `GJR-GARCH` `0.5170` across **`3/3` folds** AND **`69 / 77` (`89.6%`) equities**!).
   - Critically, blending stabilized worst-stock QLIKE ratios dramatically: `YESBANK.NS` fell from **`2.0704`** (Task 12.39) -> `1.6759` (LGBM Gamma) -> **`1.4437`** (`1.104x` GJR-GARCH), keeping `Worst_Stock_QLIKE_Ratio_vs_GJR = 1.1367` (`IDEA.NS`).
2. **`21d` Outcome (Pooled Winner, Inner-CV Post-COVID Weight Paradox):**
   - Pooled across all `88,215` observations, `M_InnerCV_ML_GJR_Ensemble` beat `B3_GJR_GARCH_1_1` on **every aggregate volatility metric**: `MAE = 9.2173%` (`< 9.5883%`), **`RMSE = 15.7937%`** (`< 16.1618%`), **`QLIKE = 0.3127`** (`< 0.3156`), beating `GJR-GARCH` QLIKE on **`51 / 77` stocks** and cutting `Worst_Stock_QLIKE_Ratio` to `1.1200`.
   - However, notice what happened honestly without outcome-peeking: in `WF-Fold 3`, the inner-CV validation window (`2019-02-25 .. 2020-12-31`) contained March 2020 when the inner ML had only trained up to Feb 2019 — causing inner-CV to defensively choose `w_ml = 0.0` (100% `GJR-GARCH`), so `Fold 3` ensemble tied `GJR-GARCH` (`0.2033 == 0.2033`, missing `3/3` strict win count -> `2/3` folds) even though full-train `M_LGBM_Gamma` (`0.1985`) actually beat `GJR-GARCH` in Fold 3!
