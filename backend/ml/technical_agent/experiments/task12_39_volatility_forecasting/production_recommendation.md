# Task 12.39 — Phase F & G: Model Promotion Decision & Future Integration Blueprint

**Selected Final Status:** **`TASK 12.39 COMPLETED — NO VALIDATED VOLATILITY MODEL`**  
**Promotion Gate Outcomes:** [promotion_gate_results.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/promotion_gate_results.json)  
**Production System Preserved:** `M1_Shrunk_LogDrift_Conformal` (`m1-phase-e-v1.0` in [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py)) remains completely unchanged.

---

## 1. Phase F — Pre-Committed Promotion Gate Evaluation

Per the strict rule **"Do not lower promotion requirements"**, **zero candidates cleared all 6 gates simultaneously**:

| Promotion Gate | Threshold | Horizon `5` (`ML4_LightGBM_LogVol` + `I3`) | Horizon `21` (`ML4_LightGBM_LogVol` + `I3`) |
| --- | --- | :---: | :---: |
| **G1 — Beats EWMA & GARCH (`MAE`, `RMSE`, `QLIKE`)** | `MASE < 0.97` + min `RMSE` & min `QLIKE` | **FAIL** *(MAE `0.8734` PASS & RMSE PASS, **QLIKE `0.5654 > GJR 0.5170` FAIL**)* | **FAIL** *(MAE `0.8423` PASS, **RMSE `16.31 > GJR 16.16` & QLIKE `0.363 > 0.316` FAIL**)* |
| **G2 — `3/3` Folds vs EWMA & GARCH (`MAE` + `QLIKE`)** | `3/3` MAE and `3/3` QLIKE | **FAIL** *(`3/3` MAE PASS, **`0/3` QLIKE** FAIL)* | **FAIL** *(`2/3` MAE, **`0/3` QLIKE** FAIL)* |
| **G3 — `>= 70%` Stocks Beat EWMA & Max `MASE < 1.15`** | `>= 54/77` & `max < 1.15` | **PASS** (`77/77`, `max 0.9700`) | **PASS** (`75/77`, `max 1.1399`) |
| **G4 — No Regime Degradation (`MASE <= 1.00`)** | All `LOW`/`NORMAL`/`HIGH <= 1.00` | **PASS** (`worst 0.9048`) | **PASS** (`worst 0.9042`) |
| **G5 — Uncertainty Interval Calibration (`80%`/`95%` + `HIGH`)** | `80% in [77,83]`, `95% in [93,97]`, `HIGH >= 74/88` | **PASS** (`78.98% / 93.98%`, `HIGH 77.18% / 92.84%`) | **FAIL** *(`92.66%` slightly below `[93%, 97%]`)* |
| **G6 — Zero Leakage, Seed 42, Independent `5d`/`21d`** | Strict verification | **PASS** | **PASS** |
| **Overall Decision** | All `6/6` must pass | **NOT PROMOTED (`Retain M1`)** | **NOT PROMOTED (`Retain M1`)** |

---

## 2. Actionable Evidence & What Succeeds Next (`Task 12.40` Direction)

Task 12.39 delivered Stockly's first **dramatic, uniform cross-company ML breakthrough** (`-12.7%` to `-15.8%` volatility MAE across `77/77` stocks at `5d` and `75/77` at `21d`, plus `11%–19%` sharper prediction intervals), cleanly pinpointing why promotion stopped strictly at two fixable modeling gaps:
1. **QLIKE Variance-Loss & Hybrid GJR-GARCH Feature:** Trees trained on $\ln(\sigma)$ MSE lose `QLIKE` against `B3_GJR_GARCH_1_1` (`0.517` vs `0.565`). Training ML directly with a **variance-consistent `QLIKE`/Gamma/second-moment objective** AND feeding causal **`GJR-GARCH` filtered conditional variance** as a feature merges econometric tail responsiveness with GBDT's multi-factor `India VIX` + `Parkinson` + `Sector` accuracy.
2. **Per-Stock + Regime Hybrid Conformal Scaling (`I3_Hybrid`):** Blending cross-company regime conformal scales with local ticker trailing residual quantiles fixes `Min_Company_95%` heterogeneity (`80%–86%` -> `>= 91%`) and addresses `21d` under-coverage (`92.7%` -> `~95%`) using **Adaptive Conformal Inference (`ACI`, Gibbs & Candès 2021)**.

---

## 3. Proposed Future Production Integration Architecture *(Design Only — Not Applied Today)*

If a future iteration passes all 6 promotion gates:
1. **Strict Separation of Responsibilities:** `M1_Shrunk_LogDrift_Conformal` continues computing expected central price return (`mu * steps`), while the validated Volatility ML module supplies **only** `(forecast_vol_ann_h, uncertainty_regime, conformal_half_width_80, conformal_half_width_95, top_uncertainty_drivers)`.
2. **Contract Compatibility:** Zero breaking changes to `/api/technical/forecast`: `horizon` stays `1w` (`5` sessions) / `1m` (`21` sessions); ordering invariant `0 < lower_95 <= lower_80 <= point <= upper_80 <= upper_95` and the mandatory forecast disclaimer stay strictly enforced.
3. **Graceful Degradation:** Whenever external index/sector history (`^NSEI`, `^INDIAVIX`) or `< 60` warmup bars are missing on any live user ticker, the forecast service reverts atomically to `M1`'s univariate `EWMA_30` fallback without errors.
