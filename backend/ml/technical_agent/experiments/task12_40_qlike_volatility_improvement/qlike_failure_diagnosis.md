# Task 12.40 — Phase A: Quantitative QLIKE Failure Diagnosis

**Diagnostic Script:** [phase_a_diagnose_qlike.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/phase_a_diagnose_qlike.py)  
**Detailed Breakdown CSV:** [variance_error_analysis.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/variance_error_analysis.csv)

---

## 1. Root Cause Summary: Variance Bias & Right-Tail Underestimation

In Task 12.39, ML models predicted $\ln(\sigma)$ via MSE and inverted predictions using a **first-order Duan smearing multiplier** ($\mathbb{E}_{\text{train}}[\exp(\varepsilon)]$ calibrated for volatility $\sigma$, **not variance $\sigma^2$**). Because $\text{QLIKE}(v, \hat{v}) = \frac{v}{\hat{v}} - \ln(v/\hat{v}) - 1$ evaluates conditional expected variance $v = \sigma^2$, Jensen's inequality induced systematic downward variance bias whenever squared residuals were non-Gaussian:

| Horizon & Slice | Method | `N` | Mean $v_{\text{true}}/\hat{v}_{\text{pred}}$ | `p99` Ratio | `Mean QLIKE` | `% Rows Underest` | `% QLIKE from Underest` | `% QLIKE from >4x Shock` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `5d` (`ALL`) | `B1_EWMA_Span30` | 91,911 | 1.2417 | 8.3678 | 0.5711 | 37.57% | 54.47% | 37.68% |
| `5d` (`ALL`) | `B3_GJR_GARCH_1_1` | 91,911 | 1.1330 | 7.5334 | 0.5170 | 34.79% | 48.16% | 31.91% |
| `5d` (`ALL`) | `T39_RandomForest_LogVol` *(1st smear)* | 91,911 | **1.4190** | 9.2883 | **0.5680** | **44.48%** | **66.47%** | **45.92%** |
| **`5d` (`ALL`)** | **`T39_RF_VarMoment2`** *(2nd moment $\mathbb{E}[e^{2\varepsilon}]$)* | 91,911 | **1.1482** | **7.5060** | **0.5090** | 35.39% | 50.16% | 33.64% |
| `21d` (`ALL`) | `B1_EWMA_Span30` | 88,215 | 1.3666 | 8.7603 | 0.4098 | 46.23% | 73.94% | 47.98% |
| `21d` (`ALL`) | `B3_GJR_GARCH_1_1` | 88,215 | 1.1959 | 7.7612 | **0.3156** | 39.88% | 67.43% | 43.98% |
| `21d` (`ALL`) | `T39_LightGBM_LogVol` *(1st smear)* | 88,215 | **1.3628** | 9.0186 | **0.3631** | **46.65%** | **79.27%** | **53.84%** |
| **`21d` (`ALL`)** | **`T39_LGBM_VarMoment2`** *(2nd moment)* | 88,215 | **1.2377** | 8.2142 | **0.3343** | 40.48% | 71.64% | 49.12% |

---

## 2. Diagnostic Breakdown Across Shocks, Regimes, Folds & Companies

1. **Asymmetry of QLIKE Penalty (Why Low MAE Coexisted with High QLIKE):**
   - At `5d`, **`66.47%` of `T39_RandomForest`'s QLIKE (`45.92%` from extreme `>4x` variance shocks alone!)** came from variance underestimation (`44.48%` of rows), even though its `MAE` was `-12.95%` lower than EWMA.
   - Simply correcting the log-variance back-transform from $\mathbb{E}[\exp(\varepsilon)]^2$ to the exact second-moment variance expectation **$\mathbb{E}[\exp(2\varepsilon)]$ fit strictly on training residuals** cut `5d` QLIKE from `0.5680` to **`0.5090`**, immediately beating `B3_GJR_GARCH_1_1` (`0.5170`) across **all 3 chronological folds** (`0.4850 < 0.4903`, `0.5753 < 0.5810`, `0.4594 < 0.4736`)!
2. **March 2020 COVID Shock (`2020-02-24 .. 2020-05-29`, `N=4,851`):**
   - At `5d`: `T39_RF` spiked to `QLIKE = 1.2720` (`mean_var_ratio = 2.5675`, `90.44%` from underestimation, `77.37%` from `>4x` extreme underestimates); second-moment correction dropped `5d` March 2020 QLIKE to **`0.9921`** (`< GJR-GARCH 1.0518`).
   - At `21d`: During March 2020 (`QLIKE = 1.6644 -> 1.4728`, `95.35%` underestimation!) and `REGIME_HIGH` (`0.5176 -> 0.4690` vs `GJR 0.4351`), **`T39_LGBM_VarMoment2` still underperformed `GJR-GARCH`** because tree leaves cannot extrapolate unboundedly above extreme training jumps when lacking recursive conditional variance (`GJR-GARCH` state) and lacking direct variance-ratio training (`Gamma / QLIKE` loss).
3. **Worst-QLIKE Gap Stocks (Tail Distress Concentration):**
   - Highest QLIKE gaps were concentrated in distressed / event-driven equities experiencing unpredicted idiosyncratic surges:
     - `5d`: **`YESBANK.NS`** (`QLIKE = 2.0704`, `mean_var_ratio = 3.1312`, `83.27%` from `>4x` shocks), **`IDEA.NS`** (`1.4960`), **`PNB.NS`** (`0.9900`), **`ADANIENT.NS`** (`0.8068`), **`VEDL.NS`** (`0.7074`).
     - `21d`: **`YESBANK.NS`** (`2.0801`, `87.53%` `>4x`), **`IDEA.NS`** (`1.4815`), **`AXISBANK.NS`** (`0.5522`), **`ADANIENT.NS`** (`0.4825`), **`VEDL.NS`** (`0.4746`).
4. **Conclusion for Phase B & C Design:** Log-MSE with 1st-order smearing systematically underestimates right-tail conditional variance. Directly optimizing **Gamma deviance / QLIKE** ($\frac{\partial \ell}{\partial \eta} = 1 - \frac{v}{\hat{v}}$) and incorporating causal asymmetric `GJR-GARCH` conditional variance & downside semivariance directly targets both bias mechanisms.
