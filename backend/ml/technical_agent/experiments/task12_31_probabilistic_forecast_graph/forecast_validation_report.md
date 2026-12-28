# Task 12.31 — Empirical Walk-Forward Forecast Validation Report

**Protocol Followed:** `task12_22_enhanced_architecture/forecast_validation_protocol.md` & `task12_13_final_protocol_lock/final_walk_forward_protocol.csv`  
**Data Cutoff Enforced:** `Date <= 2022-06-24` (zero `PURGE_2` or permanently closed `TEST` rows accessed).  
**Script:** [run_walk_forward_validation.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_31_probabilistic_forecast_graph/run_walk_forward_validation.py)

---

## 1. Pooled Multi-Stock Results Across All 3 Walk-Forward Folds (`10` NSE Stocks)

| Horizon | Method | `N` | `MAE` | `RMSE` | `MASE` vs `B0` | `80% PICP` | `95% PICP` | `Avg Width 80%` | `Avg Width 95%` | `High-Vol 80% PICP` | `Norm-Vol 80% PICP` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `5` (`1w`) | `B0_Naive_Persistence` | 2,410 | 44.2995 | 96.6574 | 1.0000 | 0.7917 | 0.9162 | 9.74% | 14.92% | 0.8521 | 0.7828 |
| `5` (`1w`) | `B1_Moving_Avg_MeanRev` | 2,410 | 47.7891 | 103.6766 | 1.0788 | 0.7606 | 0.9062 | 9.74% | 14.91% | 0.8264 | 0.7508 |
| `5` (`1w`) | **`M1_Shrunk_LogDrift_Conformal`** | **2,410** | **44.2928** | 96.7281 | **0.9998** | **0.7739** | **0.9212** | 9.56% | 16.53% | **0.8489** | **0.7627** |
| `5` (`1w`) | `M2_Damped_Holt_Conformal` | 2,410 | 46.8468 | 101.1576 | 1.0575 | 0.8037 | 0.9282 | 10.65% | 18.59% | 0.8875 | 0.7913 |
| `21` (`1m`) | `B0_Naive_Persistence` | 570 | 88.7662 | 176.9512 | 1.0000 | 0.7737 | 0.9140 | 20.14% | 30.94% | 0.8955 | 0.7575 |
| `21` (`1m`) | `B1_Moving_Avg_MeanRev` | 570 | 100.1358 | 211.3675 | 1.1281 | 0.7439 | 0.8860 | 20.04% | 30.79% | 0.8657 | 0.7276 |
| `21` (`1m`) | **`M1_Shrunk_LogDrift_Conformal`** | **570** | **88.6417** | 177.4663 | **0.9986** | **0.7860** | **0.9246** | 20.50% | 33.89% | **0.9254** | **0.7674** |
| `21` (`1m`) | `M2_Damped_Holt_Conformal` | 570 | 92.4445 | 184.3922 | 1.0414 | 0.7965 | 0.9263 | 21.68% | 36.44% | 0.8657 | 0.7873 |

---

## 2. Fold Stability (`M1_Shrunk_LogDrift_Conformal`)

- **`WF-Fold 1` (`2017-07-17`..`2019-04-08`):** `1w` `MASE=0.9985, 80%=77.76%, 95%=93.18%` | `1m` `MASE=0.9753, 80%=76.50%, 95%=93.00%`.
- **`WF-Fold 2` (`2019-04-16`..`2020-12-31`, COVID shock):** `1w` `MASE=1.0022, 80%=77.50%, 95%=90.24%` | `1m` `MASE=1.0107, 80%=77.50%, 95%=89.50%`.
- **`WF-Fold 3` (`2021-01-08`..`2022-06-24`):** `1w` `MASE=0.9985, 80%=76.81%, 95%=93.06%` | `1m` `MASE=1.0040, 80%=82.35%, 95%=95.29%`.

---

## 3. Qualification Verdict

`M1_Shrunk_LogDrift_Conformal` passed all required Task 12.22 / 12.31 gates (`MASE < 1.000` vs both `B0` & `B1`, `80% PICP` comfortably within `[72%, 88%]`, `95% PICP >= 92%`, strong high-volatility expansion without regime collapse) and was promoted to `backend/ml/technical_agent/forecasting.py`. Because daily equity point edge is inherently small (`MASE ~ 0.999`), both `method_explanation` and `evaluation.baseline_comparison_note` explicitly report real live `MASE` and coverage rather than claiming false certainty.
