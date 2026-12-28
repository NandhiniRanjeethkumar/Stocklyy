# Task 12.36 — Phase C: Target Design Comparison Report

**Evaluation Suite:** [run_advanced_ml_research.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/run_advanced_ml_research.py)  
**Supporting Data:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/model_comparison.csv), [direction_classification_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/direction_classification_metrics.csv)

---

## 1. Regression Targets Compared on Identical Walk-Forward Protocol (`Exp38`)

| Target Formulation | Representative Model | `5d MAE` / `MASE` | `21d MAE` / `MASE` | Reconstruction & Assessment |
| --- | --- | ---: | ---: | --- |
| **`T2` Absolute Future Price (`P_{t+h}`)** | `Ridge_AbsPrice_Target` | `1111.23` / **`25.0845`** | `1116.99` / **`12.5835`** | **CATASTROPHIC FAILURE** (`80% PICP = 7.2%` / `11.6%`). Cross-company price dispersion (₹200–₹9,000) and trend non-stationarity break scale-dependent price regression. |
| **`T1` Direct Cumulative Log Return** | `XGBoost_Exp38_Reg` / `ElasticNet` | `44.3814` / `1.0018` | `91.5076` / `1.0309` | Scale-invariant via $\hat{P}_{t+h}=P_t\exp(\hat{y})$. Best behaved ML target, yet fails to beat `B0` (`1.0000`) or `M1` (`0.9998`/`0.9986`). |
| **`T3` Volatility-Adjusted Return** | `Huber_Exp38_VolAdj` | `44.7925` / `1.0111` | `96.0820` / `1.0824` | Reconstructed via $\hat{P}_{t+h}=P_t\exp(\hat{y}\cdot\sigma_t\sqrt{h})$. Rescaling by trailing vol magnifies noisy tail predictions at `21d`. |
| **`T4` Residual Over M1 Shrunk Drift** | `LightGBM_Exp38_ResidVsM1` | `44.4686` / `1.0038` | `92.7980` / `1.0454` | Predicting deviations around $\mu_{\text{M1}}$ adds variance (`Fold 3 21d = 1.0515`), slightly worse than pure `M1`. |

---

## 2. Separate Direction Classification Benchmark (`T5` — Zero Price Fabrication)

Evaluated strictly separately on Balanced Accuracy, ROC-AUC, and LogLoss without converting probabilities into synthetic prices:

| Horizon | Classifier (`Exp38` Features) | Balanced Accuracy | ROC-AUC | LogLoss | Verdict |
| :---: | --- | ---: | ---: | ---: | --- |
| `5` | `M1_DriftSign` (Statistical baseline) | `0.4938` | `0.4938` | `6.8103` | Random parity |
| `5` | `DirClass_Logistic` | `0.4996` | `0.5094` | `0.6987` | Indistinguishable from `0.50` coin toss |
| `5` | `DirClass_LightGBM` | `0.4999` | `0.5063` | `0.6937` | Indistinguishable from `0.50` coin toss |
| `21` | `M1_DriftSign` (Statistical baseline) | `0.4721` | `0.4721` | `6.7381` | Random parity |
| `21` | `DirClass_Logistic` | `0.4962` | `0.4794` | `0.7098` | Sub-random (`< 0.50`) |
| `21` | `DirClass_LightGBM` | `0.4996` | `0.4973` | `0.6918` | Indistinguishable from `0.50` coin toss |

**Conclusion:** Neither cumulative log-return regression, volatility-normalized targets, M1 residual modeling, nor pure binary direction classification finds a reproducible edge over `M1_Shrunk_LogDrift_Conformal`.
