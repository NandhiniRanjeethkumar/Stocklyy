# Task 12.37 — Phase G: Prioritised Implementation Roadmap

This roadmap synthesizes the empirical evidence from Tasks 12.35–12.36 (`0/11` point-return ML candidates promoted; strong volatility predictability + regime-conformal gains) and Phases A–F of Task 12.37.

---

## 1. Which Approach to Attempt First (and Why)

### **First Concrete Modelling Milestone: Conditional Volatility (`GARCH(1,1)` / `HAR-RV` / `LightGBM Log-Vol`) + Regime-Aware Conformalized Quantile Regression (`I3_Regime_Conformal` / `CQR`)**

**Why start here BEFORE chasing point-price ML?**
1. **Highest Proven Signal-to-Noise Ratio:** Equity return variance clusters strongly across time (`India VIX`, `atr_pct_14`, and `vol_ratio_5_20` were the strongest out-of-sample predictors in Task 12.36), whereas point daily equity returns had negative out-of-sample $R^2$ (`-0.0003` to `-0.0217`).
2. **Immediately Fixes Task 12.36's Main Probabilistic Gap:** Task 12.36 proved `I3_Regime_Conformal` lifted `95% PICP` from `91.9%–92.8%` to `94.3%–95.4%` and corrected `HIGH`-volatility `80% PICP` from over-wide `92.75%` down to **`79.71%–79.87%`**, directly improving Stockly's core probabilistic UI bands (`80%` & `95%`) without fabricating noisy point fluctuations.
3. **Zero Data-Expansion Wait:** Volatility/quantile calibration works cleanly with the **already sufficient `2,339`-bar daily OHLCV + `India VIX` dataset**, establishing a sound probabilistic backbone while the larger `NIFTY 50` + sectoral dataset is engineered next.

---

## 2. Prioritised Backlog by Category

### Category A — Essential Data Improvements *(Prerequisite before Point-Return ML)*
1. **[P0] Add Authoritative NSE Trading Calendar & Clean Stale Zero-Volume Bars:** Filter stale flat `Volume == 0` holiday carry-overs (`2014-04-24`, `2014-10-15`, `2015-08-12`) and recover the `11` valid NSE/Muhurat sessions missing from Yahoo's `^NSEI` feed (`2019-10-27`, `2020-11-14`, etc.).
2. **[P0] Acquire Official NSE Sectoral Indices:** Add `NIFTY BANK`, `NIFTY IT`, `NIFTY PHARMA`, `NIFTY AUTO`, `NIFTY FMCG`, `NIFTY ENERGY`, and `NIFTY INFRA` (`NOT AVAILABLE` locally today) via official NSE archives / authorized provider so models separate sector beta from idiosyncratic alpha.
3. **[P0] Expand Equity Panel from `10` to `NIFTY 50 / NIFTY 100` (`2007–cutoff`) + Corporate-Action Verification:** Increase cross-sectional breadth `5x–10x` using EODHD or TrueData + NSE circular audit (`<= 2022-06-24` for dev; keep `TEST` sealed), adding the 2008 GFC bear cycle alongside 2020 COVID.
4. **[P1] Add Timestamped Macro/FX (`RBI Repo`, `USD/INR`, `India 10Y`, `lag-1 S&P 500/Brent`) & NSE Delivery % (`Bhavcopy`):** Enforce `merge_asof(..., direction="backward")` strictly on IST `15:30` availability timestamps.

### Category B — High-Priority Modelling Research *(Strictly Sequenced)*
1. **[P0 — Attempt First] Volatility + Regime-Conformal Probabilistic Calibration (`T5` + `I3_Regime_Conformal`):** Combine causal `GARCH(1,1)`/`EWMA` variance forecasts with causal volatility-regime conformal residuals for `80%`/`95%` intervals (preserving `M1`'s shrunk drift until point return ML earns promotion).
2. **[P1 — Attempt Second] Quantile Gradient Boosting + CQR (`T6`):** Train `LightGBM Quantile` ($\tau \in \{0.025, 0.10, 0.50, 0.90, 0.975\}$) wrapped with **Conformalized Quantile Regression (`CQR`)** across the expanded dataset to capture asymmetric downside skew cleanly.
3. **[P1 — Attempt Third (Post Category A Expansion)] Cross-Sectional Market/Sector-Neutral Excess Return ML (`T1_Excess`):** Predict stock excess log-returns relative to sector + NIFTY beta across `50–100` stocks using heavily regularized `ElasticNet`/`Ridge` and `LightGBM`/`XGBoost` with **21-day horizon purging (`purge >= 21`)** and overlap-deweighted loss (`w_i = 1/h`).
4. **[P2] Causal State-Space Dynamic Beta (`Kalman Filter`) & Downside Tail-Risk Probability (`T4`):** Model causal time-varying market beta $(\beta_t)$ and probability of drawdown `<-5%` calibrated strictly via Brier/Log-Loss on validation folds.

### Category C — Optional Advanced Models *(Only After Category A & B Succeed)*
1. **`NLinear` / `DLinear` Regularised Linear Multi-Horizon Benchmark:** Lightweight linear channel benchmark (`Zeng et al., 2023`) on expanded 50–100 stock cross-sectional residuals.
2. **`Temporal Fusion Transformer (TFT)` for Multi-Quantile Forecasting:** Evaluate **only if** panel scale reaches `>= 100,000+` clean rows across `100+` equities paired with timestamped macro/fundamental covariates.

### Category D — Not Recommended with Current Data *(Explicit Do-Not-Do List)*
1. **Unconstrained LSTM / GRU / PatchTST / N-BEATS on Current `10`-Stock Panel:** Over-parameterized neural architectures will severely overfit `~2,090` daily sessions per symbol and fail fold stability checks.
2. **Direct Absolute Price Regression (`T_abs`):** Proven non-stationary collapse (`12x–25x` MASE error).
3. **Multiplying Classifier Probabilities into Price Targets:** Strictly forbidden (`Balanced_Acc ~ 0.50` produces false directional certainty).
4. **Fine-Tuning Hyperparameters Against `WF-Fold 3 (VAL)` or Inspecting `TEST`:** Any repeated validation iteration requires nested inner CV inside `TRAIN`.

### Category E — Production Integration Requirements *(Before Any Future Model Replaces `M1`)*
1. **All 6 Phase F Gates Must Pass Simultaneously** (`MASE < 0.985`, `>= 2/3` folds + `Fold 3 < 1.000`, `>= 60%` companies, no regime collapse, `80%/95%` PICP inside `[77%,83%]` & `[93%,97%]`, zero perturbation leakage).
2. **Preserve Stockly's Frontend & API Contract:** Retain `1w` (`5` sessions) & `1m` (`21` sessions), continuous historical + central forecast + `80%`/`95%` bands, multi-company Base-100 comparison, Technical Insights, Watchlists, Research History, and the mandatory AI forecast disclaimer.
3. **Production Data Compliance:** Migrate production live market feeds off `yfinance` onto an exchange-authorized vendor (`TrueData` / `Global Datafeeds` / `Twelve Data Business` with verified NSE rights) prior to commercial launch.
4. **Monitoring & Automatic Fallback:** Log live out-of-sample trailing drift & coverage drift; auto-revert to `M1_Shrunk_LogDrift_Conformal` (`statistical_fallback`) cleanly if coverage degrades or provider inputs gap.
