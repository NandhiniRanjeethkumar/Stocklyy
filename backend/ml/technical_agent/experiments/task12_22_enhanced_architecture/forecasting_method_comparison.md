# Forecasting Methodology Research & Comparison (Update 2)

> [!CAUTION]
> **Empirical Lesson From Tasks 12.10–12.14:** Controlled walk-forward experiments across 10 NSE equities proved **`NO USEFUL ML CHAMPION`**—none of the 14 tree/linear classifiers beat simple non-ML baselines across pre-registered merit gates (`G1`–`G4`), largely due to non-stationarity and volatility-regime shifts. Therefore, **this architecture forbids assuming any complex ML model works without reproducible Phase E walk-forward superiority over simple statistical baselines.**

---

## 1. Horizon Definitions (Strict Session Convention)

To eliminate ambiguity around weekends and exchange holidays (`NSE`/`BSE`/`NASDAQ`/`NYSE`), forecast horizons **must be defined in exchange trading sessions** and mapped to prospective weekday dates (excluding weekends and clearly noting exchange holidays cannot be predicted dynamically beyond static calendars):

| User-Facing Label | Horizon Code | Trading Sessions ($h$) | Minimum History Required | Status in Initial Release |
| :--- | :--- | :---: | :---: | :--- |
| **1 Week** | `1w` | **`5` trading sessions** | `126` trading sessions (~6 months) | **Initial Target Horizon** |
| **1 Month** | `1m` | **`21` trading sessions** | `252` trading sessions (~1 year) | **Initial Target Horizon** |
| *Optional future extension (`3m`)* | `3m` *(gated)* | `63` trading sessions | `504` trading sessions (~2 years) | **DEFERRED** — allowed **only** if Phase E empirically validates interval coverage and MASE stability. |

---

## 2. Candidate Forecasting Methods Compared

*(Current runtime packages in [requirements.txt](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/requirements.txt): `numpy==2.5.4`, `pandas==3.1.1`; `scipy==1.18.1` is present in `venv`. **`statsmodels` is NOT installed.**)*

| Method Family | Exact Mathematical Formulation | Uncertainty Interval Support | Runtime Dependencies | Strengths | Financial Equity Weaknesses & Risks | Phase E Role |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **1. Naive Persistence Baseline** | $\hat{P}_{t+k} = P_t$ for $k=1 \dots h$ | Symmetric empirical rolling residual quantiles (no drift assumption) | Pure Python / NumPy | Hardest-to-beat zero-parameter benchmark in weak-form efficient daily stock series (`random walk` $H_0$). | Zero directional trend response; flat forecast line. | **Mandatory Benchmark (`B0`)** |
| **2. Log-Return Drift + Volatility Fan (Random Walk w/ Drift)** | $\hat{\mu} = \frac{1}{W}\sum \ln(P_s/P_{s-1})$ over trailing window $W$ (e.g. `126` or `252` sessions); $\hat{P}_{t+k} = P_t \exp(k\hat{\mu})$ | **Analytical + Empirical Log-Normal Bands:** $P_t \exp(k\hat{\mu} \pm z_{\alpha/2}\sqrt{k}\,\hat{\sigma})$ where $\hat{\sigma}$ is EWMA or `Vol_60D`, optionally calibrated by conformal quantiles. | Pure NumPy / SciPy | Scale-invariant (`> 0` guaranteed), variance grows cleanly at $\sqrt{k}$, zero optimizer convergence failures, fast (`< 2 ms`), transparent. | Sensitive to $W$ if recent crash/rally dominates $\hat{\mu}$; shrinkage ($\lambda \hat{\mu}$) prevents over-extrapolating short booms. | **Primary Statistical Candidate (`M1`)** |
| **3. Moving-Average / Mean-Reversion Baseline** | Weighted blend toward `EMA(20)`/`SMA(50)` or `SMA` slope extrapolation ($\text{EMA}_{t} + \alpha \cdot \Delta\text{EMA}_t$) | Empirical walk-forward error quantiles for horizon $k$ | Pure NumPy | Smooths high-frequency daily noise; easy to explain visually alongside price chart. | Lags sudden regime shifts; linear MA slope extrapolation diverges quickly by $k=21$ without damping. | **Benchmark / Candidate (`B1`)** |
| **4. Damped Holt Exponential Smoothing (`ETS(A,Ad,N)`)** | Applied to $\ln(P_t)$: $\ell_t = \alpha y_t + (1-\alpha)(\ell_{t-1} + \phi b_{t-1})$, $b_t = \beta(\ell_t - \ell_{t-1}) + (1-\beta)\phi b_{t-1}$, $\hat{y}_{t+k} = \ell_t + \sum_{j=1}^k \phi^j b_t$ with damping $\phi \in [0.80, 0.96]$ | Analytical state-space innovation variance OR empirical rolling-origin conformal prediction bands (`80%` & `95%`). | Pure NumPy / SciPy (`optimize.minimize`) | Captures smooth level + damped local momentum while preventing runaway linear extrapolation over 21 days; interpretable parameters ($\alpha, \beta, \phi$). | Parameter optimization (`L-BFGS-B`) can occasionally overfit $\beta$ to recent short rallies unless bounded ($\beta \le 0.25, \phi \le 0.95$). | **Primary Smoothing Candidate (`M2`)** |
| **5. ARIMA / SARIMAX Family** | `ARIMA(p, 1, q)` on $\ln(P_t)$ via AICc order selection (`p,q <= 2`) | Exact analytical state-space standard errors + prediction intervals | **Requires adding `statsmodels`** to `requirements.txt` | Classical econometric standard for stationary differenced series (`I(1)`). | On daily liquid stocks, AICc frequently collapses to `ARIMA(0,1,0) + drift` (identical to `M1`) while risking Hessian non-convergence, slow latency (~`100-400 ms`), and heavy dependency bloat. | **Optional Phase E Comparison Only** *(only adopted if strictly superior to `M1`/`M2`)* |
| **6. Finance-Specific ML (Ridge / Gradient Boosting)** | Direct multi-horizon Ridge regression or LightGBM on lag returns + Group A volatility/RSI/MACD features predicting forward cumulative return $r_{t \to t+h}$ | Quantile regression (`pinball loss`) or split-conformal residuals | Requires `scikit-learn` / `lightgbm` in production image | Non-linear feature interactions if true predictability existed. | **Task 12.14 empirical failure** (`C3`/`C7` failed `G1`–`G4` merit gates); highest overfitting risk, opaque to end users, adds heavy binary dependencies. | **Rejected for Phase F unless Phase E proves strict `MASE < 0.95` & `4/4` gate pass** |

---

## 3. Recommended Candidate Selection & Decision Rule

1. **Zero Premature Winner Declaration:** During Task 12.22 planning, **no forecasting model is pre-approved for production or claimed accurate.**
2. **Phase E Tournament Shortlist (Zero New Runtime Bloat First):** Evaluate `B0` (Naive), `B1` (Moving-Average Baseline), `M1` (Shrunk Log-Drift + EWMA/Conformal Fan), and `M2` (Bounded Damped Holt ETS on log-price) in Phase E using [forecast_validation_protocol.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_22_enhanced_architecture/forecast_validation_protocol.md).
3. **Interval Calibration Priority:** Because daily stock point forecasts inherently carry high noise (`MASE ~ 0.98–1.02` near random walk), **properly calibrated `80%` and `95%` uncertainty intervals (`PICP`) are clinically as important as point MAE/RMSE**. Split-conformal residual scaling over recent trailing non-overlapping folds (`M1`/`M2` + empirical rolling residuals) ensures honest interval widths during both calm and turbulent volatility regimes.
4. **Honesty Fallback:** If Phase E shows no statistical edge over `B0` in point accuracy (`MASE >= 1.00`), Phase F should transparently select the method with best variance/interval calibration (typically shrunk Drift `M1` or Damped ETS `M2`) **and explicitly disclose the empirical `MASE >= 1.0` baseline comparison metric in the API and UI rather than hiding it.**
