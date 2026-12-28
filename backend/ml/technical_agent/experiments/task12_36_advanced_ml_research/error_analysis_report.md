# Task 12.36 — Phase A: Deep Error Analysis Report

**Analysis Script:** [phase_a_error_analysis.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/phase_a_error_analysis.py)  
**Granular CSV Outputs:** [per_company_error_analysis.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/per_company_error_analysis.csv), [per_regime_error_analysis.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/per_regime_error_analysis.csv), [phase_a_overfit_diagnostics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/phase_a_overfit_diagnostics.csv)

---

## 1. Overfitting & Signal-to-Noise Decomposition (Train vs. OOS Validation)

| Horizon | Method | Mean `train_r2` | Mean `val_oos_r2` | `overfit_gap_r2` | `pred_lr_std` | `actual_lr_std` | Mean OOS Corr |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `5` | `Huber_Robust` | `0.00850` | **`-0.00608`** | `0.01459` | `0.00388` | `0.04031` | `+0.02237` |
| `5` | `Ridge_Alpha100` | `0.01058` | **`-0.01231`** | `0.02289` | `0.00366` | `0.04031` | `-0.02205` |
| `5` | `RandomForest_d5` | `0.05547` | **`-0.00658`** | `0.06204` | `0.00384` | `0.04031` | `+0.01193` |
| `5` | `HistGB_d3` | `0.05759` | **`-0.00901`** | `0.06660` | `0.00399` | `0.04031` | `-0.00071` |
| `5` | `XGBoost_d3` | `0.05763` | **`-0.00909`** | `0.06673` | `0.00382` | `0.04031` | `-0.00364` |
| `5` | `LightGBM_d4` | `0.07996` | **`-0.01110`** | `0.09106` | `0.00454` | `0.04031` | `+0.00627` |
| `21` | `HistGB_d3` | `0.09368` | **`-0.00032`** | `0.09399` | `0.01119` | `0.07908` | **`+0.08215`** |
| `21` | `RandomForest_d5` | `0.09593` | **`-0.00192`** | `0.09785` | `0.01181` | `0.07908` | `+0.07702` |
| `21` | `LightGBM_d4` | **`0.14346`** | **`-0.00666`** | **`0.15012`** | `0.01310` | `0.07908` | `+0.06983` |

**Diagnosis #1 (Overfitting & Weak Predictive SNR):** In-sample $R^2$ (`0.055–0.143`) collapses to negative out-of-sample $R^2$ (`-0.0003` to `-0.0217`) because overlapping multi-day targets induce serial correlation that trees memorize without generalizable out-of-sample payoff. Notice `pred_lr_std` (`~0.004` at `5d`, `~0.012` at `21d`) is larger than `M1`'s conservative shrunk drift (`0.0012` / `0.0050`) without proportional directional precision, directly inflating MAE and RMSE.

---

## 2. Regime Decomposition (`Volatility_Regime` × `Trend_Regime`)

- **By Volatility Regime (`HIGH`, `NORMAL`, `LOW`):**
  - `5d`: During `HIGH` volatility (`N=303`, actual return std `0.0556`), ALL ML models lost (`MASE = 1.0050–1.0188`); during `LOW` (`N=570`) and `NORMAL` (`N=1,537`), `M1_Stat` (`0.9992` and `0.9982`) stayed best and stabler than ML (`1.0003–1.0122`).
  - `21d`: During `HIGH` volatility (`N=69`), `RandomForest_d5` (`0.9583`) showed localized crisis rebound gain, yet across `LOW` (`N=133`, `M1=0.9832` vs ML `0.9960–1.0285`) and `NORMAL` (`N=368`, `M1=0.9945` vs ML `1.0118–1.0399`) ML models lost systematically.
- **By Historical Trend Regime (`UPWARD`, `DOWNWARD`, `SIDEWAYS`):**
  - `5d`: Only `Huber_Robust` during `UPWARD` regimes (`0.9935`) edged out `M1` (`0.9986`); during `SIDEWAYS` (`N=1,227`, half of all sessions!) and `DOWNWARD` (`N=343`), EVERY ML model lost (`1.0014–1.0116`).
  - `21d`: Tree models gained strongly during **`DOWNWARD`** regimes (`RandomForest_d5 = 0.9329`, `HistGB_d3 = 0.9620`, `LightGBM_d4 = 0.9756`) and edged `B0` in `UPWARD` (`0.9841`), **but collapsed in `SIDEWAYS` consolidation (`N=270`, `Huber=1.0920`, `RF=1.0563`, `LGBM=1.0467` vs `M1=1.0067`)**.

---

## 3. Company & Chronological Fold Breakdown Summary

- **By Company:** At `5d`, ML models beat `B0` on only **`3 / 10` stocks** (`INFY.NS`, `SUNPHARMA.NS`, `TCS.NS`) while losing consistently on `HDFCBANK.NS`, `HINDUNILVR.NS`, `ICICIBANK.NS`, `ITC.NS`, `LT.NS`, `MARUTI.NS`, and `RELIANCE.NS`. At `21d`, ML models lost on `ITC.NS` (`1.038–1.064`), `LT.NS` (`1.017–1.038`), `MARUTI.NS` (`1.025–1.053`), and `RELIANCE.NS` (`1.001–1.026`).
- **By Fold:** While `WF-Fold 1` (`2017–2019`) favored `XGBoost`/`RF` on `5d` (`0.9920`/`0.9939`), every ML model lost in `WF-Fold 2` (`1.008–1.016`) on `5d` and lost across **every single ML architecture on `WF-Fold 3` at `21d` (`MASE = 1.0477..1.0836`)**, confirming regime non-stationarity across chronological market cycles.
