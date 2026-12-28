# Task 12.35 — ML Candidates vs. Baselines Model Comparison Report

**Raw Output Table:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_35_trained_ml_forecasting/model_comparison.csv)  
**Target Formulation:** Direct scale-free forward cumulative log-return $y_{t,h} = \log(P_{t+h}/P_t)$ evaluated across 10 NSE equities (`Date <= 2022-06-24`, `random_state=42`).

---

## 1. Horizon `5` Sessions (`1w`, `N = 2,410` Non-Overlapping Origins)

| Method | Family | `MAE` | `RMSE` | `MASE` | `DirAcc` | `80% PICP` | `95% PICP` | `Folds < B0` | `Fold 3 MASE` | `Stocks < B0` | Gate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | :---: | :---: |
| `B0_Naive_Persistence` | Naive | 44.2995 | **96.6574** | 1.0000 | 0.08% | 79.17% | 91.62% | 0/3 | 1.0000 | 0/10 | Floor |
| `B1_Moving_Avg_MeanRev` | SMA20 MeanRev | 47.7891 | 103.6766 | 1.0788 | 50.83% | 76.06% | 90.62% | 0/3 | 1.0729 | 0/10 | Fail |
| **`M1_Shrunk_LogDrift_Conformal`** | **Statistical** | **44.2928** | 96.7281 | **0.9998** | 50.71% | 77.39% | 92.12% | **2/3** | **0.9985** | 3/10 | **Retained** |
| `Ridge_Alpha100` | Linear L2 ML | 44.5172 | 97.6706 | 1.0049 | 51.41% | 78.88% | 94.61% | 1/3 | 1.0059 | 2/10 | **FAIL** |
| `Huber_Robust` | Robust Linear | 44.4094 | 97.7276 | 1.0025 | **52.20%** | 78.96% | 94.81% | 2/3 | 0.9985 | 3/10 | **FAIL** |
| `RandomForest_d5` | Bagged Trees | 44.4276 | 97.5235 | 1.0029 | 51.87% | 78.88% | 94.48% | 2/3 | 0.9986 | 3/10 | **FAIL** |
| `HistGB_d3` | Hist GBDT | 44.5962 | 97.6126 | 1.0067 | 50.91% | 78.59% | 94.65% | 1/3 | 1.0077 | 3/10 | **FAIL** |
| `LightGBM_d4` | LightGBM | 44.5543 | 97.2826 | 1.0058 | 51.16% | 78.09% | 94.85% | 1/3 | 1.0060 | 3/10 | **FAIL** |
| `XGBoost_d3` | XGBoost | 44.4815 | 97.3053 | 1.0041 | 51.83% | 78.26% | 94.69% | 1/3 | 1.0074 | 2/10 | **FAIL** |

---

## 2. Horizon `21` Sessions (`1m`, `N = 570` Non-Overlapping Origins)

| Method | Family | `MAE` | `RMSE` | `MASE` | `DirAcc` | `80% PICP` | `95% PICP` | `Folds < B0` | `Fold 3 MASE` | `Stocks < B0` | Gate |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | :---: | ---: | :---: | :---: |
| `B0_Naive_Persistence` | Naive | 88.7662 | **176.9512** | 1.0000 | 0.00% | 77.37% | 91.40% | 0/3 | 1.0000 | 0/10 | Floor |
| `B1_Moving_Avg_MeanRev` | SMA20 MeanRev | 100.1358 | 211.3675 | 1.1281 | 46.49% | 74.39% | 88.60% | 0/3 | 1.1026 | 0/10 | Fail |
| **`M1_Shrunk_LogDrift_Conformal`** | **Statistical** | **88.6417** | 177.4663 | **0.9986** | 51.23% | 78.60% | 92.46% | 1/3 | **1.0040** | 4/10 | **Retained** |
| `Ridge_Alpha100` | Linear L2 ML | 91.2147 | 184.6472 | 1.0276 | 54.21% | 81.75% | 95.44% | 1/3 | 1.0679 | 3/10 | **FAIL** |
| `Huber_Robust` | Robust Linear | 91.8148 | 185.0466 | 1.0343 | 54.04% | 81.40% | 95.44% | 1/3 | 1.0836 | 3/10 | **FAIL** |
| `RandomForest_d5` | Bagged Trees | 89.4671 | 182.6376 | 1.0079 | 53.86% | 82.28% | 95.61% | 2/3 | 1.0477 | 5/10 | **FAIL** |
| `HistGB_d3` | Hist GBDT | 89.7465 | 182.9110 | 1.0110 | **54.56%** | 81.93% | 95.44% | 2/3 | 1.0593 | 6/10 | **FAIL** |
| `LightGBM_d4` | LightGBM | 89.6282 | 183.0097 | 1.0097 | 53.33% | 81.75% | 95.44% | 2/3 | 1.0699 | 6/10 | **FAIL** |
| `XGBoost_d3` | XGBoost | 89.8549 | 183.1815 | 1.0123 | 53.33% | 80.88% | 95.44% | 2/3 | 1.0701 | 6/10 | **FAIL** |

*(Additional heavily regularised volatility-normalised ablations — `RidgeVolZ(alpha=5000)` `1w MASE=1.0075 / 1m MASE=1.0720` and `HGBVolZ(depth=2, lr=0.01, l2=100)` `1w MASE=1.0024`, `1m Fold 3 MAE=102.78 vs B0=97.12` — also failed repeatable out-of-sample improvement across folds.)*
