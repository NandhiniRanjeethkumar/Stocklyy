# Task 12.35 — Approved Production Engine & Fallback Report

**Decision Status:** **`NO VALIDATED ML CHAMPION`** (`TASK 12.35 COMPLETED — NO VALIDATED ML CHAMPION; STATISTICAL FALLBACK RETAINED`)  
**Production Forecasting Module:** [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py)

---

## 1. Retained Production Statistical Model Summary

Because empirical walk-forward testing proved no ML model (`Ridge`, `Huber`, `RandomForest`, `HistGradientBoosting`, `LightGBM`, `XGBoost`) could reproducibly outperform `B0_Naive_Persistence` and `M1_Shrunk_LogDrift_Conformal` without overfitting Fold 3 and low-volatility sessions, Stockly retains `M1_Shrunk_LogDrift_Conformal` with enhanced **Phase 8 Model Transparency**:

- **Method ID / Name:** `M1_Shrunk_LogDrift_Conformal` — `Shrunk Log-Return Drift + EWMA Conformal Intervals`
- **Model Version:** `m1-phase-e-v1.0`
- **Model Classification (`model_kind`):** `statistical_fallback` (`ml_gate_outcome = "NO VALIDATED ML CHAMPION"`)
- **Development Cutoff:** `2022-06-24` (live inference conditions only on verified market bars `<= cutoff_date`)
- **Horizons:** `1w` (`5` trading sessions, min `126` bars) & `1m` (`21` trading sessions, min `252` bars)
- **Prediction Intervals:** `80%` & `95%` causal rolling-origin conformal bounds
- **Legacy Artifacts Protection:** `backend/ml/technical_agent/artifacts/*` (`Nov 30` files) were **never overwritten or deployed into live serving**.
