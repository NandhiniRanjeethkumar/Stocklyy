# Task 12.40 — Phase B: Positive-Variance Training Objectives Comparison

**Target Variable:** Future annualised realised variance $v^{(h)}_t = (\sigma^{(h)}_{\text{ann}, t})^2 = \frac{252}{h} \sum_{j=1}^h r_{t+j}^2 > 0$.

---

## 1. Mathematical Formulations & Positivity / Stability Guarantees

1. **Exact QLIKE Objective & Log-Link Equivalence to Gamma Deviance (`M_LGBM_Gamma_Deviance`, `M_XGB_Gamma_Deviance`, `M_LGBM_ExactQLIKE_Custom`):**
   - For positive target variance $v > 0$ and positive prediction $\hat{v} = \exp(\eta) > 0$ (where $\eta \in \mathbb{R}$ is unconstrained tree margin, strictly clipped to $[-12, 4]$ so $\hat{v} \in [6.14\times 10^{-6}, 54.60]$):
     $$\ell_{\text{QLIKE}}(\eta; v) = v e^{-\eta} - (\ln v - \eta) - 1$$
     $$\frac{\partial \ell_{\text{QLIKE}}}{\partial \eta} = 1 - \frac{v}{\hat{v}}, \qquad \frac{\partial^2 \ell_{\text{QLIKE}}}{\partial \eta^2} = \frac{v}{\hat{v}} > 0$$
   - **Equivalence:** Canonical log-link **Gamma Deviance** is $\ell_{\Gamma}(\eta; v) = 2\bigl(\frac{v}{\hat{v}} - \ln(v/\hat{v}) - 1\bigr) = 2\,\ell_{\text{QLIKE}}(\eta; v)$. Thus, `LightGBM(objective="gamma")` and `XGBoost(objective="reg:gamma")` directly optimize exact QLIKE up to a positive constant factor `2` with **strict convexity** in $\eta$ and strictly positive $\hat{v} > 0$.
   - **Custom QLIKE Stability (`M_LGBM_ExactQLIKE_Custom`):** Uses $\frac{\partial \ell}{\partial \eta} = 1 - \text{clip}(v e^{-\eta}, 10^{-4}, 50)$ and bounded Newton Hessian $\text{clip}(v e^{-\eta}, 0.05, 25.0)$ initialized at $\eta_0 = \ln(\text{mean}(v_{\text{train}}))$ to eliminate extreme tail gradient jumps during March 2020 crisis batches.

2. **Tweedie Variance-Power Objective (`p = 1.9`, `M_XGB_Tweedie_19`):**
   - Minimizes Tweedie deviance $D_p(v, \hat{v}) = 2\bigl(\frac{v^{2-p}}{(1-p)(2-p)} - \frac{v \hat{v}^{1-p}}{1-p} + \frac{\hat{v}^{2-p}}{2-p}\bigr)$ with log link $\hat{v} = e^\eta$. As $p \to 2^-$, $D_p$ converges smoothly to Gamma deviance / QLIKE while giving slightly more weight to moderate-high levels ($p=1.9$).

3. **Log-Variance MSE with Second-Moment Variance Ratio Calibration (`M_Ridge_LogVar_Moment2`, `M_RF_LogVar_RegimeMoment2`):**
   - Fits MSE on $\eta = \ln(\max(v, 10^{-8}))$ and recovers unbiased conditional variance via training-only Duan second-moment calibration $\hat{v}_t = \exp(\hat{\eta}_t) \cdot \hat{c}_{\text{train}}$, where $\hat{c}_{\text{train}} = \text{clip}\!\left(\mathbb{E}_{\text{train}}\!\left[\frac{v}{\exp(\hat{\eta}_{\text{train}})}\right],\, 0.85,\, 2.50\right)$ (either globally for Ridge or stratified per causal regime `LOW/NORMAL/HIGH` for Random Forest).

---

## 2. Empirical Objective Benchmark (`h = 5` & `h = 21`, Pooled Out-of-Sample)

| Horizon | Objective / Formulation | Model | `MAE_AnnPct` | `RMSE_AnnPct` | `QLIKE` | `Folds < GJR QLIKE` |
| :---: | --- | --- | ---: | ---: | ---: | :---: |
| `5` | `1st-Order LogVol MSE` *(Task 12.39)* | `T39_LightGBM_LogVol` | **11.6505%** | 19.2554% | `0.5654` | `0/3` |
| `5` | `LogVar MSE + Moment2` | `M_Ridge_LogVar_Moment2` | 12.2562% | 19.2171% | `0.5036` | `2/3` |
| `5` | `LogVar MSE + Regime Moment2` | `M_RF_LogVar_RegimeMoment2` | **12.0669%** | **19.0434%** | `0.5063` | **`3/3`** |
| `5` | `XGB Gamma Deviance` | `M_XGB_Gamma_Deviance` | 12.1176% | 19.1611% | `0.5060` | `2/3` |
| `5` | `XGB Tweedie (p=1.9)` | `M_XGB_Tweedie_19` | 12.1239% | 19.1340% | `0.5041` | **`3/3`** |
| **`5`** | **`LGBM Gamma Deviance (= QLIKE)`** | **`M_LGBM_Gamma_Deviance`** | 12.0939% | 19.0783% | **`0.5034`** | **`3/3`** |
| `5` | `LGBM Exact QLIKE Custom` | `M_LGBM_ExactQLIKE_Custom` | 12.0940% | 19.1239% | `0.5049` | **`3/3`** |
| `21` | `1st-Order LogVol MSE` *(Task 12.39)* | `T39_LightGBM_LogVol` | **9.1644%** | 16.3092% | `0.3631` | `0/3` |
| `21` | `LogVar MSE + Moment2` | `M_Ridge_LogVar_Moment2` | 9.2782% | 16.0725% | `0.3238` | `2/3` |
| `21` | `LogVar MSE + Regime Moment2` | `M_RF_LogVar_RegimeMoment2` | 9.2004% | 16.1241% | `0.3330` | `2/3` |
| `21` | `XGB Gamma Deviance` | `M_XGB_Gamma_Deviance` | 9.2059% | 16.0983% | `0.3252` | `2/3` |
| `21` | `XGB Tweedie (p=1.9)` | `M_XGB_Tweedie_19` | 9.2188% | 16.1166% | `0.3259` | `2/3` |
| `21` | `LGBM Gamma Deviance (= QLIKE)` | `M_LGBM_Gamma_Deviance` | 9.1697% | **16.0206%** | `0.3226` | `2/3` |
| **`21`** | **`LGBM Exact QLIKE Custom`** | **`M_LGBM_ExactQLIKE_Custom`** | 9.1760% | 16.0244% | **`0.3225`** | `2/3` |

**Conclusion:** Switching from Task 12.39's 1st-order `LogVol MSE` to variance-consistent **Gamma deviance / Exact QLIKE** cut QLIKE dramatically (`0.5654 -> 0.5034` at `5d`; `0.3631 -> 0.3225` at `21d`) AND improved RMSE (`19.25% -> 19.08%`, `16.31% -> 16.02%`) while preserving ~`10%–16%` MAE superiority over EWMA. Notice **heteroscedastic / quantile CQR** was evaluated directly in Phase E (`I5_TailAware_CQR`) rather than conflating quantile spread objectives with point variance QLIKE.
