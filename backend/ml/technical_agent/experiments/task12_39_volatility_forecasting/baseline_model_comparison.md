# Task 12.39 — Phase B: Statistical Baseline Volatility Comparison

**Convergence Log:** [garch_convergence_log.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/garch_convergence_log.csv)  
**Comparison Table:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/model_comparison.csv)

---

## 1. Evaluated Statistical Baselines (`77` Equities, `WF-Fold 1..3`, `Date <= 2022-06-24`)

| Horizon | Method | `N` | `MAE_AnnPct` | `RMSE_AnnPct` | `MASE_vs_EWMA` | `QLIKE` | `Spike_ROC_AUC` | `Spike_BalAcc` | `Stocks < EWMA` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `5` | `B0_Rolling20_Vol` | 91,911 | 13.7290% | 21.5110% | 1.0292 | 0.6470 | 0.5874 | 0.5211 | `2/77` |
| `5` | `B1_EWMA_Span30_Vol` *(M1 baseline)* | 91,911 | 13.3390% | 20.6064% | 1.0000 | 0.5711 | 0.6010 | 0.5283 | `0/77` |
| `5` | `B2_GARCH_1_1` | 91,911 | 12.7251% | 19.6033% | 0.9540 | 0.5260 | 0.6566 | 0.5671 | `60/77` |
| `5` | **`B3_GJR_GARCH_1_1`** | 91,911 | **12.6727%** | **19.4204%** | **0.9501** | **0.5170** | **0.6646** | **0.5777** | **`64/77`** |
| `21` | `B0_Rolling20_Vol` | 88,215 | 11.5611% | 19.0106% | 1.0626 | 0.4895 | 0.5860 | 0.5135 | `0/77` |
| `21` | `B1_EWMA_Span30_Vol` *(M1 baseline)* | 88,215 | 10.8801% | 17.9193% | 1.0000 | 0.4098 | 0.6010 | 0.5202 | `0/77` |
| `21` | `B2_GARCH_1_1` | 88,215 | 9.5931% | 16.2732% | 0.8817 | 0.3265 | 0.7118 | 0.6038 | `74/77` |
| `21` | **`B3_GJR_GARCH_1_1`** | 88,215 | **9.5883%** | **16.1618%** | **0.8813** | **0.3156** | **0.7180** | **0.6178** | **`72/77`** |

---

## 2. Econometric Insights & Convergence Diagnostics

1. **Multi-Step Mean Reversion Beats Static Persistence (`B3_GJR_GARCH_1_1` > `EWMA` > `Rolling20`):**
   - Naive `EWMA` projects flat infinite-persistence variance into $h=5$ and $h=21$, over-predicting calm mean reversion during spikes and under-predicting `LOW` volatility regimes (`MASE = 1.00` vs `GJR-GARCH` `0.9501` at `5d` and **`0.8813`** at `21d`).
   - Incorporating the asymmetric threshold leverage parameter $\gamma r_{t-1}^2 \mathbb{I}(r_{t-1} < 0)$ in **`B3_GJR_GARCH_1_1`** improved `QLIKE` over symmetric `GARCH(1,1)` at both horizons (`0.5170 < 0.5260` at `5d`; `0.3156 < 0.3265` at `21d`) and lifted volatility-spike identification (`Spike_ROC_AUC = 0.7180` vs `EWMA` `0.6010`).
2. **Convergence & Fallback Reliability (`231` Symbol-Fold Fits per Horizon):**
   - `B2_GARCH_1_1`: **`228 / 231` (`98.7%`) converged** (`WF-Fold 1`: `74/77` with `3` deterministic EWMA fallbacks on short-history IPOs `<252` pre-purge rows; `WF-Fold 2`: `77/77`; `WF-Fold 3`: `77/77`). Mean persistence $\phi = \alpha+\beta \in [0.9348, 0.9483]$.
   - `B3_GJR_GARCH_1_1`: **`227 / 231` (`98.3%`) converged** (`WF-Fold 1`: `74/77`, `3` EWMA fallbacks; `WF-Fold 2`: `77/77`; `WF-Fold 3`: `76/77`, `1` non-stationary optimization fallback).
   - **Notable Weakness on Stable Defensives:** On low-volatility consumer defensives (`NESTLEIND.NS`, `BRITANNIA.NS`, `DABUR.NS`), parametric GARCH trailed `EWMA` slightly (`MASE = 1.0287–1.0948`), showing GARCH's mean-reversion bias can misprice persistently calm stocks.
