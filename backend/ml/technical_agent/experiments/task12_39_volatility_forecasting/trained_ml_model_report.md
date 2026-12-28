# Task 12.39 — Phase C: Trained ML Volatility Model Report

**Model Comparison Table:** [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/model_comparison.csv)  
**Feature Importance Table:** [feature_importance.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/feature_importance.csv)  
**Experimental Artifact Directory:** `backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/artifacts/` *(strictly isolated from production `artifacts/`)*

---

## 1. Cross-Company Pooled ML Architecture (`77` Equities, Seed `42`)

Using `24` causal features (HAR multi-scale realised volatility, Parkinson range & ATR, asymmetric negative shocks, volume liquidity pressure, NIFTY 50 volatility, India VIX levels/changes, VRP spread, and mapped NSE sector-index volatility), all four ML models predicted future $\ln(\sigma^{(h)}_{\text{ann}})$ across pooled `TRAIN` folds with training-only Winsorization, scaling, and Duan smearing adjustment:

| Horizon | Model | `MAE_AnnPct` | `RMSE_AnnPct` | `MASE_vs_EWMA` | `QLIKE` | `Spike_ROC_AUC` | `Folds Beat Both MAE` | `Folds Beat Both QLIKE` | `Stocks < EWMA` | `Worst Stock MASE` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | :---: | :---: | :---: | ---: |
| `5` | `B1_EWMA_Span30_Vol` | 13.3390% | 20.6064% | 1.0000 | 0.5711 | 0.6010 | `0/3` | `0/3` | `0/77` | 1.0000 |
| `5` | `B3_GJR_GARCH_1_1` | 12.6727% | 19.4204% | 0.9501 | **0.5170** | 0.6646 | `0/3` | `0/3` | `64/77` | 1.0948 |
| `5` | `ML1_Ridge_LogVol` | 11.6634% | 19.3438% | 0.8744 | 0.5653 | 0.6851 | `3/3` | `0/3` | **`77/77`** | **0.9504** |
| `5` | **`ML2_RandomForest_LogVol`** | **11.6120%** | **19.2301%** | **0.8705** | 0.5680 | 0.6839 | **`3/3`** | `0/3` | **`77/77`** | 0.9546 |
| `5` | `ML3_XGBoost_LogVol` | 11.6325% | 19.2352% | 0.8721 | 0.5649 | **0.6861** | `3/3` | `0/3` | **`77/77`** | 0.9683 |
| `5` | `ML4_LightGBM_LogVol` | 11.6505% | 19.2554% | 0.8734 | 0.5654 | 0.6849 | `3/3` | `0/3` | **`77/77`** | 0.9700 |
| `21` | `B1_EWMA_Span30_Vol` | 10.8801% | 17.9193% | 1.0000 | 0.4098 | 0.6010 | `0/3` | `0/3` | `0/77` | 1.0000 |
| `21` | `B3_GJR_GARCH_1_1` | 9.5883% | **16.1618%** | 0.8813 | **0.3156** | **0.7180** | `0/3` | `0/3` | `72/77` | **1.0447** |
| `21` | `ML1_Ridge_LogVol` | 9.2131% | 16.3900% | 0.8468 | 0.3695 | 0.7023 | `2/3` | `0/3` | `75/77` | 1.0580 |
| `21` | `ML2_RandomForest_LogVol` | 9.2552% | 16.4709% | 0.8507 | 0.3728 | 0.7065 | `2/3` | `0/3` | `74/77` | 1.1641 |
| `21` | `ML3_XGBoost_LogVol` | 9.1756% | 16.3301% | 0.8433 | 0.3651 | 0.7155 | `2/3` | `0/3` | `75/77` | 1.1442 |
| `21` | **`ML4_LightGBM_LogVol`** | **9.1644%** | 16.3092% | **0.8423** | 0.3631 | 0.7163 | `2/3` | `0/3` | **`75/77`** | 1.1399 |

---

## 2. Out-of-Sample Feature Importance (`WF-Fold 3`, `ML4_LightGBM_LogVol`)

- **Top `5d` Predictors:** `ewma_30_ann` (`+0.014635`), `parkinson_vol_20d` (`+0.010302`), `intraday_range_pct` (`+0.005422`), `vix_chg_5d` (`+0.003097`), `rv_60d_ann` (`+0.002452`), `vix_level` (`+0.002163`), `vol_ratio_20_60` (`+0.001330`), `nifty_rv_20d` (`+0.001017`), `ret_20d` (`+0.000865`), `sector_rv_20d` (`+0.000509`).
- **Top `21d` Predictors:** `ewma_30_ann` (`+0.016198`), `parkinson_vol_20d` (`+0.014602`), `nifty_rv_20d` (`+0.006914`), `rv_60d_ann` (`+0.006879`), `log_rv_60d` (`+0.004089`), `intraday_range_pct` (`+0.002815`), `vix_chg_5d` (`+0.002281`), `atr_pct_14` (`+0.001401`), `vol_ratio_20_60` (`+0.001360`), `sector_rv_20d` (`+0.000367`).

---

## 3. Why ML Dominates `MAE` Yet Trails `GJR-GARCH` on `QLIKE`

1. **Large & Uniform MAE Gains Across Stocks:** At `5d`, all four ML models reduced volatility MAE by **`12.6%–13.0%`** vs `EWMA` (`MASE = 0.8705–0.8744`) and **`~8.4%` vs `GJR-GARCH`**, beating `EWMA` on **`77 / 77` (`100%`)** of equities cleanly (`Worst_Stock_MASE <= 0.9700`) and improving `Spike_ROC_AUC` from `0.6010` to **`0.6861`**.
2. **Why `QLIKE` Lost (`0/3` folds vs `GJR-GARCH`):** Minimizing MSE on $\ln(\sigma)$ with first-order Duan smearing predicts $\mathbb{E}[\sigma \mid X]$, whereas `QLIKE` evaluates $\mathbb{E}[\sigma^2 \mid X]$ and heavily penalizes under-predicting sudden right-tail crisis variance (especially March 2020 in `WF-Fold 2`, where decision trees capped below extreme crisis returns while `GJR-GARCH`'s variance recursion updated dynamically without tree-leaf ceilings).
