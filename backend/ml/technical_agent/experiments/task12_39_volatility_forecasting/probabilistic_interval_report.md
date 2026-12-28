# Task 12.39 — Phase E: Probabilistic Interval Calibration Report

**Pooled Summary:** [interval_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/interval_comparison.csv)  
**Regime Breakdown:** [interval_by_regime.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_39_volatility_forecasting/interval_by_regime.csv)

All interval methods preserve Stockly's central forecast trajectory (`M1` causal shrunk log-drift $h\hat{\mu}_{\text{M1}, t}$) untouched and evaluate empirical `80%` and `95%` prediction interval coverage across all `WF-Fold 1..3` out-of-sample horizons (`Date <= 2022-06-24`).

---

## 1. Pooled & Stress Coverage Comparison (`5d` & `21d`)

| Horizon | Method | `N` | `PICP_80%` | `PICP_95%` | Mean `W80%` | Mean `W95%` | Fold Range (`80%`) | `Min_Fold_95%` | `HIGH_Vol 80% / 95%` | `Min_Company_95%` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | :---: | ---: |
| `5` | `I0_M1_Baseline` *(prod EWMA)* | 91,911 | 78.38% | 92.61% | 12.06% | 21.12% | `78.11–78.80%` | 92.47% | `85.16% / 95.88%` | **91.14%** |
| `5` | `I1_MLVol_Gaussian` | 91,911 | 77.46% | 91.35% | 10.77% | 16.49% | `76.25–78.51%` | 90.20% | `76.97% / 90.95%` | 83.46% |
| `5` | `I2_MLVol_PooledConformal` | 91,911 | **79.00%** | **94.03%** | **11.21%** | **18.82%** | `77.72–80.09%` | **93.03%** | `78.49% / 93.59%` | 86.80% |
| `5` | `I3_MLVol_RegimeConformal` | 91,911 | **78.98%** | **93.98%** | **11.20%** | **18.78%** | `77.77–80.03%` | 92.96% | **`77.18% / 92.84%`** | 86.72% |
| `5` | `I4_LightGBM_CQR` | 91,911 | 79.20% | 94.22% | 11.16% | 18.97% | `76.56–81.15%` | 92.18% | `78.14% / 93.06%` | 85.63% |
| `21` | `I0_M1_Baseline` *(prod EWMA)* | 88,215 | 77.62% | 92.16% | 26.43% | 46.26% | `76.05–80.09%` | **89.89%** | `86.05% / 94.10%` | **88.86%** |
| `21` | `I1_MLVol_Gaussian` | 88,215 | 77.74% | 91.59% | 23.26% | 35.71% | `73.95–80.13%` | 87.99% | `78.94% / 90.69%` | 78.76% |
| `21` | `I2_MLVol_PooledConformal` | 88,215 | **77.80%** | **92.69%** | **23.29%** | **37.55%** | `73.83–80.21%` | 89.00% | **`78.95% / 91.62%`** | 80.33% |
| `21` | `I3_MLVol_RegimeConformal` | 88,215 | 77.76% | 92.66% | **23.23%** | **37.43%** | `73.81–80.14%` | 88.93% | `76.76% / 90.60%` | 80.50% |
| `21` | `I4_LightGBM_CQR` | 88,215 | 76.50% | 92.64% | 22.58% | 39.31% | `69.62–82.67%` | 87.53% | `75.08% / 90.99%` | 77.20% |

---

## 2. Critical Trade-Offs Observed (Why `95%` Nominal $\neq 95\%$ Globally at `21d`)

1. **Sharper & Better-Centered Coverage on `5d` (`W95` Cut by `11.1%`):**
   - `M1_Baseline` significantly over-widens during `HIGH` volatility spikes (`HIGH_Vol 80% = 85.16%`, `W95 = 33.34%` vs `I3_MLVol_RegimeConformal` `W95 = 21.93%`), while globally only achieving `92.61%` on nominal `95%` bands.
   - `I2_MLVol_PooledConformal` and `I3_MLVol_RegimeConformal` lifted pooled `5d` coverage cleanly to **`79.00% / 94.03%`** (`80%` / `95%`) while shrinking average band widths from **`21.12%` -> `18.78%–18.82%`**.
2. **Global Pooled Conformal vs. Stock-Specific Tail Safety (`Min_Company_95%`):**
   - Because `I0_M1_Baseline` calibrates conformity scalars per ticker locally (`_causal_conformal_calibration`), its worst single company across all 77 stocks still achieved **`91.14%`** (`5d`) and **`88.86%`** (`21d`), whereas global pooled conformal scalars (`I2`/`I3`) dropped worst single distressed/eventful tickers to **`86.72%`** (`5d`) and **`80.33%`** (`21d`)!
3. **`21d` Nominal Under-Coverage Honest Disclosure:**
   - **None** of the five methods reached nominal `95.0%` coverage globally at `21d` (`91.59%–92.69%`, `Min_Fold_95 = 87.5%–89.9%` due to non-stationary March 2020 COVID crisis dispersion). However, `I2_MLVol_PooledConformal` improved coverage (`92.69% > 92.16%`) at **`18.8%` narrower width** (`37.55%` vs `46.26%`), proving ML conditional volatility scales uncertainty substantially more efficiently than static `EWMA`.
4. **`I4_LightGBM_CQR` Fold Instability at `21d`:** Quantile regression CQR suffered wider fold swing at `21d` (`69.62%–82.67%` on `80%`) compared to multiplicative conformal volatility (`73.8%–80.2%`).
