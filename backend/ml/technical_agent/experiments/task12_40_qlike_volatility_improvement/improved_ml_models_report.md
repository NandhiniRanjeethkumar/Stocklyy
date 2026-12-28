# Task 12.40 — Phase C: Improved ML Volatility Models & Feature Engineering Report

**Full Results Table:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/model_comparison.csv)  
**Experiment Script:** [run_qlike_volatility_suite.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/run_qlike_volatility_suite.py)

---

## 1. Justified Modeling Improvements Over Task 12.39

1. **Variance-Aligned Features (`VOL_FEATURES` + `4` Causal Tail Predictors = `28` Features):**
   - Added causal **downside semivariance (`downside_rv_20d`)** capturing equity leverage shocks $\sqrt{252\cdot \text{mean}(\min(r_s,0)^2)}$, **`vix_over_rv60`** comparing market implied fear to stock long-run baseline vol, and causal fold-fit **`log_garch_var_h` & `log_gjr_var_h`** computed strictly using training-fold MLE recursion parameters without re-fitting on validation data.
2. **Elimination of Jensen Variance Bias:**
   - Replaced 1st-order volatility smearing with direct **Gamma deviance (`objective="gamma"` / `reg:gamma`)**, **bounded-Hessian Exact QLIKE**, **Tweedie (`p=1.9`)**, and **Regime-Stratified Moment2 calibration**.
3. **Cross-Company Sharing vs. Per-Company Fitting Controlled Ablation:**

| Horizon | Scope | Model | `MAE_AnnPct` | `RMSE_AnnPct` | `QLIKE` | `Folds < GJR QLIKE` | `Stocks < EWMA MAE` | `Worst Stock QLIKE Ratio` |
| :---: | --- | --- | ---: | ---: | ---: | :---: | :---: | ---: |
| `5` | **Cross-Company (`77`)** | **`M_Ridge_LogVar_Moment2`** | **12.2562%** | **19.2171%** | **0.5036** | `2/3` | **`75/77`** | **1.1379** |
| `5` | Per-Company (`1` per ticker) | `M_PerCompany_Ridge_LogVar` | 12.6930% | 19.4792% | 0.5309 | `1/3` | `54/77` | 1.3817 |
| `21` | **Cross-Company (`77`)** | **`M_Ridge_LogVar_Moment2`** | **9.2782%** | **16.0725%** | **0.3238** | `2/3` | **`74/77`** | **1.2678** |
| `21` | Per-Company (`1` per ticker) | `M_PerCompany_Ridge_LogVar` | 10.0719% | 17.0168% | **0.5094** | **`0/3`** | `63/77` | **11.9708** *(severe collapse)* |

**Cross-Company Verdict:** Cross-company pooling strictly crushed individual-company volatility fitting at both horizons (`21d` QLIKE `0.3238` vs per-company `0.5094`, where single distressed/short-history tickers blew up to **`11.97x` GJR-GARCH's QLIKE**!).

---

## 2. Stronger Regularised GBDT Performance Summary

- **At `5d` (`N=91,911`):**
  - **`M_LGBM_Gamma_Deviance`**: `MAE = 12.0939%`, `RMSE = 19.0783%`, **`QLIKE = 0.5034`** (beats `B3_GJR_GARCH_1_1` `0.5170` and `B1_EWMA` `0.5711` across **`3/3` folds** and **`68/77` stocks** on QLIKE; beats `EWMA` on **`76/77` stocks** on MAE!).
  - `M_RF_LogVar_RegimeMoment2`: lowest standalone ML RMSE (`19.0434%`) & MAE (`12.0669%`), `QLIKE = 0.5063` (`3/3` folds).
- **At `21d` (`N=88,215`):**
  - **`M_LGBM_Gamma_Deviance`** (`MAE = 9.1697%`, `RMSE = 16.0206%` < `GJR 16.1618%`, `QLIKE = 0.3226`) and **`M_LGBM_ExactQLIKE_Custom`** (`QLIKE = 0.3225`) beat `EWMA` (`0.4098`) and `GARCH(1,1)` (`0.3265`) pooled, beating `GJR-GARCH` QLIKE in **`2/3` chronological folds (`Fold 1` & `Fold 3`)** while trailing `GJR-GARCH` in `WF-Fold 2` (`0.5141` vs `0.4867`) during the unprecedented March 2020 crisis.
