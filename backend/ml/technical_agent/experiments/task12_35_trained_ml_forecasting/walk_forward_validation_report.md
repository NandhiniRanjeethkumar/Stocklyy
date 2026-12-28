# Task 12.35 — Chronological Walk-Forward, Regime & Per-Company Report

**Detailed CSVs:** [walk_forward_by_fold.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_35_trained_ml_forecasting/walk_forward_by_fold.csv), [stock_wise_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_35_trained_ml_forecasting/stock_wise_metrics.csv)

---

## 1. Chronological Fold Stability

1. **5-Session Horizon (`1w`):**
   - `WF-Fold 1` (`2017–2019`): ML models marginally improved (`XGBoost_d3` `MASE=0.9920`, `RandomForest_d5` `MASE=0.9939`) relative to `M1` (`0.9985`).
   - `WF-Fold 2` (`2019–2020`, COVID volatility shock): **Every** ML candidate degraded worse than both `B0` and `M1` (`MAE = 47.20..47.54`, `MASE = 1.0084..1.0157` vs `B0 = 46.80`, `M1 = 46.91`).
   - `WF-Fold 3` (Official VAL, `2021–2022`): `M1` stayed `MASE = 0.9985` while boosted trees & `Ridge_Alpha100` trailed at `MASE = 1.0059..1.0077` (`Huber` & `RF` at `0.9985`/`0.9986`).
2. **21-Session Horizon (`1m`):**
   - While tree models had `MASE = 0.978..0.992` in Folds 1–2, **every single ML candidate degraded severely in `WF-Fold 3` (`2021-01-08`..`2022-06-24`)**: `MASE = 1.0477` (`RandomForest_d5`) up to `1.0836` (`Huber_Robust`), vs `M1` (`1.0040`) and `B0` (`1.0000`).

---

## 2. Volatility Regime & Per-Stock Breakdown

- **High Volatility (`vol_ratio >= 1.25`):** At `1w`, `HighVol_MAE` for all ML models (`50.88..51.58`) lost to `B0` (`50.6304`). At `1m`, `RandomForest_d5` (`112.56`) lowered high-vol error slightly yet worsened `NormVol_MAE` (`86.29` vs `M1` `84.14` and `B0` `84.82`), showing classic variance-bias tradeoff overfitting on normal sessions.
- **Cross-Company Spread (`h=5` / `h=21`):** On `1w`, ML candidates beat `B0` on only **`2–3 / 10` stocks** (primarily `INFY.NS`, `TCS.NS`, `SUNPHARMA.NS`) while losing on `HDFCBANK.NS`, `HINDUNILVR.NS`, `ICICIBANK.NS`, `ITC.NS`, `LT.NS`, `MARUTI.NS`, and `RELIANCE.NS`. On `1m`, ML models still lost on `ITC.NS`, `LT.NS`, `MARUTI.NS`, and `RELIANCE.NS`.

---

## 3. Decision Outcome

Per Phase 4 promotion rules, **zero ML candidates passed repeatable multi-fold, cross-stock, and MAE/RMSE dominance over baselines**:

**Decision:** **`NO VALIDATED ML CHAMPION`** — Retain [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py) (`M1_Shrunk_LogDrift_Conformal`, `m1-phase-e-v1.0`) as the production **statistical fallback**.
