# Task 12.39 — Phase D: Chronological Walk-Forward, Regime & Company Breakdown

**Detailed CSV Tables:** [per_fold_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/per_fold_results.csv), [per_regime_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/per_regime_results.csv), [per_company_results.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/per_company_results.csv)

---

## 1. Chronological Fold Stability (`WF-Fold 1`, `WF-Fold 2`, `WF-Fold 3`)

| Horizon | Fold (`N`) | `B1_EWMA_Span30` `MAE` / `QLIKE` | `B3_GJR_GARCH` `MAE` / `QLIKE` | `ML1_Ridge_LogVol` `MAE` / `QLIKE` | `ML4_LightGBM_LogVol` `MAE` / `QLIKE` |
| :---: | --- | ---: | ---: | ---: | ---: |
| `5` | `WF-Fold 1` (`2017–2019`, `32,236`) | `11.0781%` / `0.5582` | `11.0872%` / **`0.4903`** | **`9.6859%`** / `0.5184` | `9.6932%` / `0.5268` |
| `5` | `WF-Fold 2` (`2019–2020 COVID`, `32,186`) | `16.5779%` / `0.6299` | `14.6931%` / **`0.5810`** | `14.4005%` / `0.6744` | **`14.3467%`** / `0.6630` *(RF: `14.1840%`)* |
| `5` | `WF-Fold 3` (`2021–2022`, `27,489`) | `12.1978%` / `0.5173` | `12.1664%` / **`0.4736`** | **`10.7776%`** / `0.4923` | `10.7890%` / `0.4963` |
| `21` | `WF-Fold 1` (`2017–2019`, `31,004`) | `8.6170%` / `0.3351` | `8.0870%` / **`0.2399`** | **`7.1691%`** / `0.2457` | `7.2105%` / `0.2542` |
| `21` | `WF-Fold 2` (`2019–2020 COVID`, `30,954`) | `14.8801%` / `0.6051` | **`12.2071%`** / **`0.4867`** | `12.6652%` / `0.6320` | `12.3990%` / `0.5967` |
| `21` | `WF-Fold 3` (`2021–2022`, `26,257`) | `8.8367%` / `0.2680` | `8.2737%` / **`0.2033`** | **`7.5568%`** / `0.2062` | `7.6582%` / `0.2161` |

**Key Chronological Observation:** While ML models beat EWMA in **`100%` of folds** on MAE (`MASE 0.832–0.890`) and beat GARCH in `3/3` folds at `5d` (`MAE`) and `2/3` folds at `21d`, during `WF-Fold 2` (`2020 COVID shock`) `B3_GJR_GARCH_1_1` beat every ML model at `21d` on MAE (`12.21%` vs `12.40%`), RMSE (`22.33%` vs `22.99%`), AND QLIKE (`0.4867` vs `0.5967`) because recursive variance reacts instantaneously to unprecedented shocks outside prior training quantiles.

---

## 2. Volatility Regime Stratification (`HIGH`, `NORMAL`, `LOW`)

- **At `5d` (`ML4_LightGBM_LogVol` / `ML3_XGBoost_LogVol` vs `EWMA`):**
  - `HIGH` vol (`N=11,979`): `ML3_XGBoost` achieved **`MASE = 0.7489`** (`15.46%` vs `EWMA` `20.65%`, `GJR-GARCH` `17.89%`) and **`Spike_ROC_AUC = 0.7292`**, yet trailed `GJR-GARCH` on `QLIKE` (`0.6159` vs `0.5644`).
  - `NORMAL` (`N=58,680`): `ML1_Ridge` (`0.9009`) & `ML4_LightGBM` (`0.9048`) beat both `EWMA` (`1.00`) and `GJR-GARCH` (`0.9849`) on MAE.
  - `LOW` (`N=21,252`): `ML2_RandomForest` (`0.8938`) beat `EWMA` (`1.00`) and `GJR-GARCH` (`0.9328`) on MAE.
- **At `21d` (`ML4_LightGBM_LogVol` vs `EWMA` / `GJR-GARCH`):**
  - `HIGH` vol (`N=11,585`): **`MASE = 0.6684`** (`12.29%` vs `EWMA` `18.39%` — huge mean-reversion capture after volatility peaks!) and `Spike_ROC_AUC = 0.7360`, yet `GJR-GARCH` led `QLIKE` (`0.4351` vs `0.5176`).
  - `LOW` (`N=20,592`): `ML1_Ridge` achieved `MASE = 0.8451` and `QLIKE = 0.2489` (beating `GJR-GARCH` `0.2579`).

---

## 3. Company-Level Consistency & Tail Outliers (`77` Equities)

- **`5d` (`ML4_LightGBM_LogVol`):** Beat `EWMA` MAE on **`77 / 77` equities** (`MASE` range **`0.7774`** [`ZEEL.NS`], `0.7949` [`YESBANK.NS`], `0.7959` [`PNB.NS`] up to `0.9582` [`DABUR.NS`], `0.9660` [`HINDUNILVR.NS`], `0.9700` [`NESTLEIND.NS`]). Note extreme event-shock QLIKE tails occurred on single distressed stocks (`YESBANK.NS` `QLIKE = 2.0988`, `ZEEL.NS` `1.2674`).
- **`21d` (`ML4_LightGBM_LogVol`):** Beat `EWMA` MAE on **`75 / 77` equities** (`APOLLOHOSP.NS` `0.7272`, `TITAN.NS` `0.7500`, `HINDPETRO.NS` `0.7548`); only **`2` equities** trailed EWMA: **`DABUR.NS` (`1.0062`)** and distressed **`IDEA.NS` (`1.1399`, `QLIKE = 1.4815`)**.
