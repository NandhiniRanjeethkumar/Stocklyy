# Task 12.39 — Phase A: Volatility Target & Feature Formulation Design

**Implementation Module:** [vol_feature_pipeline.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/vol_feature_pipeline.py)  
**Approved Data Boundary:** Task 12.38 validated panel (`77` usable NSE equities, `Date <= 2022-06-24`, permanently quarantined `PURGE_2` & closed `TEST` untouched).

---

## 1. Exact Mathematical Target Formulations (`h = 5` and `h = 21`)

Let $r_s = \ln(C_s / C_{s-1})$ denote the daily close-to-close adjusted log-return at NSE trading session $s$. For an origin cutoff at session $t$ (close `15:30 IST`) and forecast horizon $h \in \{5, 21\}$ sessions:

1. **Future Realised Daily Volatility (Squared-Return Aggregation):**
   $$\sigma^{(h)}_{\text{daily}, t} = \sqrt{\frac{1}{h} \sum_{j=1}^{h} r_{t+j}^2}$$
   Using uncentered zero-mean squared log-returns over strictly future sessions $[t+1, t+h]$ avoids contaminating volatility estimation with noisy short-horizon drift estimation ($\bar{r}_{t+1..t+h} \approx 0$).

2. **Future Annualised Realised Volatility (Primary Evaluation Unit):**
   $$\sigma^{(h)}_{\text{ann}, t} = \sqrt{252} \cdot \sigma^{(h)}_{\text{daily}, t}$$
   Expressed cleanly as annualised percentage volatility (`* 100.0%` in reporting tables) for consistent cross-stock, cross-horizon, and `India VIX` comparison.

3. **Log-Realised Volatility Target (ML Training Objective):**
   $$y^{(h)}_{\text{logvol}, t} = \ln\left(\max\!\left(\sigma^{(h)}_{\text{ann}, t},\, 10^{-4}\right)\right)$$
   - *Justification:* Financial realised volatility is strictly positive and strongly right-skewed (`India VIX = 83.6` in Mar 2020 causes raw MSE loss to chase isolated crash tails). Modeling $\ln(\sigma)$ stabilizes conditional variance across `LOW`/`NORMAL`/`HIGH` regimes.
   - *Unbiased Inverse Mapping (Duan Smearing):* Given fold training residuals $\varepsilon_i = y_{\text{train}, i} - \hat{y}_{\text{train}, i}$, training-only Duan bias correction multiplies $\exp(\hat{y}_t)$ by $\hat{S}_{\text{train}} = \text{clip}\!\left(\frac{1}{N_{\text{train}}}\sum_i \exp(\varepsilon_i),\, 0.95,\, 1.35\right)$.

4. **Horizon-Separated Cumulative Price Return (Used Exclusively for Phase E Interval Verification):**
   $$y^{(h)}_{\text{cum}, t} = \ln\left(\frac{C_{t+h}}{C_t}\right) = \sum_{j=1}^{h} r_{t+j}$$
   Paired strictly around `M1_Shrunk_LogDrift_Conformal`'s causal shrunk drift expectation $h\hat{\mu}_{\text{M1}, t}$ so volatility models supply dispersion widths only — never inventing point return trajectories.

5. **Causal Volatility Regime Classification & Future Regime Spike Metric:**
   - **Origin Regime (strictly causal $\le t$):** Computed via Stockly's core ratio $R_t = \sigma_{20d, t} / \sigma_{60d, t}$:
     - `HIGH`: $R_t \ge 1.25$
     - `LOW`: $R_t \le 0.80$
     - `NORMAL`: $0.80 < R_t < 1.25$
   - **Future Elevated Volatility Spike Evaluation (`Spike_ROC_AUC`, `Spike_BalAcc`):** Evaluates whether predicted volatility accurately flags upcoming volatility spikes defined by $\sigma^{(h)}_{\text{ann}, t} \ge 1.25 \cdot \sigma_{60d, t}$.

---

## 2. Boundary Purging & Zero-Overlap Controls (`5d` vs. `21d`)

Every prediction generated at date $t$ uses label `target_date_{h}` corresponding to index $t+h$. Across expanding chronological folds (`WF-Fold 1`: val `2017-07-17..2019-04-08`; `WF-Fold 2`: val `2019-04-16..2020-12-31`; `WF-Fold 3`: val `2021-01-08..2022-06-24`):

- **Horizon-Aware Purge Enforcement:** Training samples satisfy `target_date_{h} < val_start_date` — strictly removing **`5` overlapping rows** before validation for `h=5` and **`21` overlapping rows** before validation for `h=21`.
- **Cutoff Guard:** Every validation origin enforces `target_date_{h} <= val_end` and `<= "2022-06-24"`.
- **Train-Only Feature Preprocessing:** `0.5%/99.5%` Winsorization limits, `StandardScaler` parameters, Duan smearing multipliers, `GARCH` parameters $(\omega,\alpha,\beta,\gamma)$, conformal scales, and CQR calibration adjustments are fit strictly within `Date <= last_pre_purge_train_date`.
