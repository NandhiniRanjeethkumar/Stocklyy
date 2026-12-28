# Task 12.35 — Existing Forecasting Architecture Audit

**Git Branch:** `Nandhini_R`  
**Selected Final Status:** `TASK 12.35 COMPLETED — NO VALIDATED ML CHAMPION; STATISTICAL FALLBACK RETAINED`

---

## 1. Audited Production Components

| Layer | Module | Role & Current State |
| --- | --- | --- |
| Statistical Forecast Core | [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py) | Implements `M1_Shrunk_LogDrift_Conformal`: trailing 252-return drift shrunk by `0.25`, EWMA daily volatility (`span=30`), and causal conformal residual quantiles for 80%/95% intervals (`1w=5` min `126` bars; `1m=21` min `252` bars). Now enriched with `model_version="m1-phase-e-v1.0"`, `model_kind="statistical_fallback"`, `training_data_cutoff="2022-06-24"`, and `ml_gate_outcome="NO VALIDATED ML CHAMPION"`. |
| API Orchestration Service | [forecast_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/forecast_service.py) | Fetches live adjusted OHLCV via `get_technical_ohlcv_history(auto_adjust=True)`, validates integrity (`validate_and_prepare_ohlcv`) and exchange calendar freshness (`validate_data_freshness`), executes `generate_probabilistic_forecast()`, and enforces `MANDATORY_FORECAST_DISCLAIMER`. |
| Schema & Endpoint | [forecast.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/forecast.py), [technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py) | JWT-authenticated `POST /api/technical/forecast` (`horizon: "1w" | "1m"`, `period: "1y" | "2y" | "5y"`). |
| Frontend Visuals | [MainStockForecastChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MainStockForecastChart.jsx), [MultiStockForecastComparisonChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MultiStockForecastComparisonChart.jsx), [TechnicalInsightsCards.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/TechnicalInsightsCards.jsx) | Continuous historical + forecast SVG plots (`5` and `21` steps), Base-100 multi-company normalisation, endpoint summary callouts, Phase 8 model transparency grid, and `<ForecastDisclaimer />`. |

---

## 2. Prior ML Experiment History Audited

1. **Legacy Single-Stock Classifier ([model_metadata.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/artifacts/model_metadata.json), [training_metrics.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/artifacts/training_metrics.json)):**
   - Binary `RELIANCE.NS`-only `GradientBoostingClassifier` (`Close[T+1] > Close[T]`, `2010–2020`). Validation balanced accuracy reached `0.5041`, and final test dropped to `0.4718` (`AUC = 0.4774`), worse than coin-flip — preserved untouched in `artifacts/` and never wired into live UI.
2. **Task 12.14 Multi-Stock 3-Class Classification Tournament ([champion_selection_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/champion_selection_report.md)):**
   - Tested 14 configurations across `RandomForest`, `ExtraTrees`, `LightGBM`, `HistGradientBoosting`, and `LogisticRegression` on 10 NSE stocks (`Date <= 2022-06-24`). **0 / 14 candidates** cleared all promotion gates (`G1..G4`), yielding `NO_USEFUL_ML_CHAMPION_DECLARED` because gains concentrated in `4–5 / 10` high-beta stocks and failed generalization across `TCS.NS`, `INFY.NS`, and `HINDUNILVR.NS`.
3. **Task 12.31 Statistical Probabilistic Baseline ([forecast_validation_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_31_probabilistic_forecast_graph/forecast_validation_report.md)):**
   - Validated `M1_Shrunk_LogDrift_Conformal` (`MASE = 0.9998` at `1w`, `0.9986` at `1m`, `77.4%–78.6%` 80%-PICP, `92.1%–92.5%` 95%-PICP).
