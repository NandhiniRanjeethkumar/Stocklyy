# Task 12.36 — Phase E: Walk-Forward Protocol & Stability Report

**Fold Breakdown CSV:** [walk_forward_by_fold_advanced.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/walk_forward_by_fold_advanced.csv)  
**Pooled Metrics:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/model_comparison.csv)

---

## 1. Chronological Split Boundaries & Zero TEST Policy

- **Data Horizon Enforced:** `Date <= 2022-06-24` (`adjusted_stock_data.csv`, `raw_NSEI.csv`, `raw_INDIAVIX.csv`). Zero `PURGE_2` or permanently closed `TEST` (`2022-07-04..2023-12-29`) records were opened or evaluated.
- **Horizon-Aware Purging:** Every fold strictly enforced `target_date < val_start_date` for both `h=5` and `h=21`.

---

## 2. Selected Fold-by-Fold MASE Stability (`< 1.000` Beats Naive Persistence)

| Horizon | Method | `WF-Fold 1` (`2017–2019`) | `WF-Fold 2` (`2019–2020`) | `WF-Fold 3` (`2021–2022 VAL`) | Pooled `MASE` | Repeatable? |
| :---: | --- | ---: | ---: | ---: | ---: | :---: |
| `5` | `M1_Shrunk_LogDrift_Conformal` | **`0.9985`** | `1.0022` | **`0.9985`** | **`0.9998`** | **Baseline Stat** |
| `5` | `Ridge_Exp38_LogRet` | `0.9967` | `1.0064` | `1.0038` | `1.0027` | **FAIL (1/3 folds)** |
| `5` | `ElasticNet_Exp38_LogRet` | `1.0028` | `1.0003` | `1.0030` | `1.0020` | **FAIL (0/3 folds)** |
| `5` | `LightGBM_Exp38_Reg` | `0.9998` | `1.0037` | `1.0038` | `1.0026` | **FAIL (1/3 folds)** |
| `5` | `XGBoost_Exp38_Reg` | `1.0003` | `1.0048` | `1.0000` | `1.0018` | **FAIL (0/3 folds)** |
| `21` | `M1_Shrunk_LogDrift_Conformal` | **`0.9753`** | `1.0107` | **`1.0040`** | **`0.9986`** | **Baseline Stat** |
| `21` | `ElasticNet_Exp38_LogRet` | `1.0416` | `0.9983` | `1.0609` | `1.0309` | **FAIL (`Fold3=1.0609`)** |
| `21` | `LightGBM_Exp38_Reg` | `1.1099` | `0.9926` | `1.0462` | `1.0430` | **FAIL (`Fold3=1.0462`)** |
| `21` | `XGBoost_Exp38_Reg` | `1.0619` | `0.9911` | `1.0558` | `1.0321` | **FAIL (`Fold3=1.0558`)** |
| `21` | `PerCompany_LightGBM_Exp38` | `1.1192` | `0.9330` | **`1.2180`** | `1.0782` | **FAIL (`Fold3=1.2180`)** |

**Qualification Result:** Across all 11 tested regression configurations (`Base22`, `Exp38`, `VolAdj`, `ResidVsM1`, `AbsPrice`, `Cross` vs `PerCompany`), **0 / 11** passed the promotion gates (`Gate_Passed = False` for all candidates).
