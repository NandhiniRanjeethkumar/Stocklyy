# Task 12.35 — Forecast Graph Linearity Investigation & Transparency Verification

**Forecast Engine:** [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/forecasting.py)  
**Graph Components:** [MainStockForecastChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MainStockForecastChart.jsx), [MultiStockForecastComparisonChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MultiStockForecastComparisonChart.jsx), [TechnicalInsightsCards.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/TechnicalInsightsCards.jsx)

---

## 1. Phase 7 Root Cause Investigation: Why Forecasts Look Almost Linear

| Inspection Check | Observed Finding | Verdict |
| --- | --- | --- |
| Statistical Forecasting Algorithm (`_raw_drift_trajectory`) | Computes $P_{t+k} = P_t \cdot \exp(k \cdot \mu)$ for steps $k = 1 \dots H$ where $\mu = 0.25 \cdot \overline{r}_{\text{252d}}$ (typically $|\mu| \approx 10^{-4}$ to $5 \times 10^{-4}$/day). By construction, the conditional expected log-price has a constant slope $\mu$, yielding a visually linear central line across $k \in [1, 21]$. Real realized paths are jagged only because zero-mean daily shocks ($\varepsilon_{t+j}$) occur unexpectedly — their ex-ante expectation is zero ($E[\varepsilon_{t+j}]=0$). | **Exact Mathematical Root Cause** |
| Missing Intermediate Prediction Points / Terminal Interpolation | Backend emits all `5` (`1w`) and `21` (`1m`) step predictions cleanly (`step = 1..5`, `1..21`); neither backend nor frontend interpolates linearly from cutoff to terminal only. | **No Bug** |
| Base-100 Normalisation (`normaliseForecastToBase100`) | Pure linear scaling `100.0 / startingAdjustedClose` preserves curve geometry faithfully per company on a shared Base-100 axis. | **No Bug** |
| SVG Coordinates & Date Alignment | Uniform horizontal `xAt(idx)` over `[hist..., forecastDates...]` plots all intermediate polyline vertices (`fcLine`) and expanding conformal bands (`poly80`, `poly95`) anchored at `cutoffX`. | **No Bug** |
| Artificial Noise Check | **Strictly prohibited:** zero synthetic random jitter or artificial wiggle added to mimic historical volatility. | **Compliant** |

---

## 2. Phase 8 Model Transparency & Disclaimer Verification

1. **Backend API (`POST /api/technical/forecast` live check on `RELIANCE.NS` & `TCS.NS`):**
   - Verified `method_id="M1_Shrunk_LogDrift_Conformal"`, `model_version="m1-phase-e-v1.0"`, `model_kind="statistical_fallback"`, `training_data_cutoff="2022-06-24"`, `ml_gate_outcome="NO VALIDATED ML CHAMPION"`, `prediction_intervals=["80%", "95%"]`, `1w` (`5` steps) & `1m` (`21` steps), and mandatory disclaimer present.
2. **Frontend Display ([TechnicalInsightsCards.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/TechnicalInsightsCards.jsx) & [MultiStockForecastComparisonChart.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/MultiStockForecastComparisonChart.jsx)):**
   - Displays **Model & Version**, **Model Classification** (`Statistical Fallback (NO VALIDATED ML CHAMPION)`), **Training / Live Data Cutoff**, **Forecast Horizon & Intervals**, live validation metrics (`MAE`, `RMSE`, `MASE`, `Directional Accuracy`, `80%/95% Coverage`), and mandatory `<ForecastDisclaimer />`.
