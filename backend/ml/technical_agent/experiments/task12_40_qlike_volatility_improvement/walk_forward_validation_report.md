# Task 12.40 — Phase D: Multi-Horizon Walk-Forward Validation Report

**Detailed Outputs:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/model_comparison.csv), [per_fold_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/per_fold_results.csv), [per_regime_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/per_regime_results.csv), [per_company_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/per_company_results.csv)

---

## 1. Chronological Fold Summary (`B1_EWMA`, `B3_GJR_GARCH`, `T39_LGBM`, `T40_LGBM_Gamma`, `T40_Ensemble`)

| Horizon | Fold (`N`) | `EWMA_30` (`MAE / QLIKE`) | `GJR_GARCH` (`MAE / QLIKE`) | `T39_LGBM` (`MAE / QLIKE`) | `M_LGBM_Gamma` (`MAE / QLIKE`) | `M_InnerCV_Ensemble` (`MAE / QLIKE`) |
| :---: | --- | ---: | ---: | ---: | ---: | ---: |
| `5` | `WF-Fold 1` (`2017–2019`, `32,236`) | `11.0781% / 0.5582` | `11.0872% / 0.4903` | **`9.6932%`**` / 0.5268` | `10.2399% / 0.4777` | `10.3007% / `**`0.4767`** |
| `5` | `WF-Fold 2` (`2019–2020`, `32,186`) | `16.5779% / 0.6299` | `14.6931% / 0.5810` | `14.3467% / 0.6630` | `14.3428% / 0.5745` | **`14.2628% / 0.5587`** |
| `5` | `WF-Fold 3` (`2021–2022`, `27,489`) | `12.1978% / 0.5173` | `12.1664% / 0.4736` | **`10.7890%`**` / 0.4963` | `11.6348% / `**`0.4505`** | `11.9196% / 0.4605` |
| `21` | `WF-Fold 1` (`2017–2019`, `31,004`) | `8.6170% / 0.3351` | `8.0870% / 0.2399` | **`7.2105%`**` / 0.2542` | `7.2928% / `**`0.2364`** | `7.2928% / 0.2364` |
| `21` | `WF-Fold 2` (`2019–2020`, `30,954`) | `14.8801% / 0.6051` | `12.2071% / 0.4867` | `12.3990% / 0.5967` | `12.0113% / 0.5141` | **`11.9454% / 0.4820`** |
| `21` | `WF-Fold 3` (`2021–2022`, `26,257`) | `8.8367% / 0.2680` | `8.2737% / 0.2033` | **`7.6582%`**` / 0.2161` | `8.0360% / `**`0.1985`** | `8.2737% / 0.2033` |

---

## 2. Volatility Regime & Company Consistency Analysis (`77` Equities)

- **Regime Performance (`per_regime_results.csv`):**
  - At `5d`: **`M_InnerCV_ML_GJR_Ensemble`** beat BOTH `EWMA` & `GJR-GARCH` on QLIKE inside **EVERY regime (`HIGH`: `0.5318 < 0.5644`; `NORMAL`: `0.4996 < 0.5121`; `LOW`: `0.4856 < 0.5040`)**, with worst-regime MAE `MASE = 0.9506`.
  - At `21d`: `M_InnerCV_ML_GJR_Ensemble` beat `GJR-GARCH` on QLIKE in all 3 regimes (`HIGH`: `0.4232 < 0.4351`; `LOW`: `0.2548 < 0.2579`; `NORMAL`: `0.3112 < 0.3121`), while `M_Ridge_LogVar_Moment2` excelled in `LOW` vol (`QLIKE = 0.2349`).
- **Per-Company Consistency (`per_company_results.csv`):**
  - On stable stocks (`NESTLEIND.NS`, `BSE.NS`, `SBILIFE.NS`, `HEROMOTOCO.NS`, `NTPC.NS`), ML Gamma & Ensemble beat `GJR-GARCH` QLIKE by `10%–28%` (`ratio 0.723–0.902`).
  - Only distressed idiosyncratic shocks (`YESBANK.NS`, `IDEA.NS`, `BANKBARODA.NS`) trailed `GJR-GARCH` slightly (`1.092x–1.137x` ratio for Ensemble vs `1.58x–2.02x` in Task 12.39).
