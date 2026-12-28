# Task 12.36 — Phase D: Model Experiment & Cross-Company vs. Per-Company Report

**Comparison Table:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/model_comparison.csv)  
**Per-Company Table:** [per_company_advanced.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/per_company_advanced.csv)

---

## 1. Cross-Company Shared Pool vs. Separate Per-Company Models

| Scope | Horizon `5` Representative | `5d MAE` / `MASE` (`Stocks < B0`) | Horizon `21` Representative | `21d MAE` / `MASE` (`Stocks < B0`) |
| --- | --- | ---: | --- | ---: |
| **Statistical Fallback** | **`M1_Shrunk_LogDrift_Conformal`** | **`44.2928`** / **`0.9998`** (`3/10`) | **`M1_Shrunk_LogDrift_Conformal`** | **`88.6417`** / **`0.9986`** (`4/10`) |
| Cross-Company (Linear) | `ElasticNet_Exp38_LogRet` | `44.3869` / `1.0020` (`2/10`) | `ElasticNet_Exp38_LogRet` | `91.5076` / `1.0309` (`4/10`) |
| Cross-Company (Tree) | `XGBoost_Exp38_Reg` | `44.3814` / `1.0018` (`3/10`) | `XGBoost_Exp38_Reg` | `91.6144` / `1.0321` (`4/10`) |
| Cross-Company (Bagged) | `RandomForest_Exp38_Reg` | `44.3920` / `1.0021` (`3/10`) | `RandomForest_Exp38_Reg` | `92.5324` / `1.0424` (`1/10`) |
| **Per-Company (`Ridge`)** | `PerCompany_Ridge_Exp38` | `45.0997` / `1.0181` (**`0/10`**) | `PerCompany_Ridge_Exp38` | `94.7469` / `1.0674` (**`1/10`**) |
| **Per-Company (`LGBM`)** | `PerCompany_LightGBM_Exp38` | `45.0135` / `1.0161` (**`3/10`**) | `PerCompany_LightGBM_Exp38` | `95.7109` / `1.0782` (**`0/10`**, `Fold3=1.2180`) |

### Key Conclusions

1. **Cross-Company Sharing Strictly Beats Per-Company Fitting:** Reducing sample size from pooled ~15,000 training rows down to single-company ~850–1,700 rows caused `PerCompany_LightGBM_Exp38` at `21d` to jump to `MASE = 1.0782` (`Fold 3 = 1.2180`, **`0/10` stocks** beating `B0`), confirming individual daily stock histories lack sufficient independent signal-to-noise for standalone complex ML fitting.
2. **Heavier Regularization Helped Yet Remained Sub-Baseline:** Increasing L2 (`alpha=500`) and shrinking GBDT depth/learning-rate reduced overfitting relative to Task 12.35 (`XGBoost 5d MASE` improved from `1.0041` -> `1.0018`; `RandomForest 5d RMSE` dropped `97.52 -> 96.77`), yet **0 / 11** ML candidates cleared even `B0` Naive Persistence or `M1` on pooled MAE.
3. **Justified Exclusion of Deep Learning:** With negative linear/tree out-of-sample $R^2$, 10–14x variance ratios (`std(pred) << std(actual)`), and only `~1,712` distinct trading days per symbol in `TRAIN`, over-parameterized sequence/deep architectures carry extreme variance risk without any empirical justification.
