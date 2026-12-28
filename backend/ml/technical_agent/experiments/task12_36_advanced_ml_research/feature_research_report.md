# Task 12.36 — Phase B: Causal Feature Research & Ablation Report

**Feature Implementation:** [feature_pipeline.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/feature_pipeline.py)  
**Measured Importance Output:** [feature_importance.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/feature_importance.csv)

---

## 1. Expanded Causal Feature Set (`BASE_22_FEATURES` → `EXPANDED_FEATURES = 38`)

All 16 additions use verified historical bars `<= t` (zero `bfill`, zero future bars) from `adjusted_stock_data.csv`, `raw_NSEI.csv` (Nifty 50), and `raw_INDIAVIX.csv` (India VIX) truncated strictly `<= 2022-06-24`:

| Category | Feature Name | Causal Formula (`<= t`) | Lookback |
| --- | --- | --- | ---: |
| Price Behavior | `ret_2d` | $\ln(C_t / C_{t-2})$ | `3` |
| Price Behavior | `mom_accel_5_20` | $\text{ret}_{5d} - 0.25 \cdot \text{ret}_{20d}$ | `21` |
| Price Behavior | `pct_from_20d_high` / `low` | $C_t / \max(H_{t-19..t}) - 1$, $C_t / \min(L_{t-19..t}) - 1$ | `20` |
| Volatility | `vol_ratio_5_20` | $\sigma_{5d} / \sigma_{20d}$ (volatility clustering ratio) | `21` |
| Volatility | `vol20_chg_5d` | $\sigma_{20d, t} / \sigma_{20d, t-5} - 1$ | `26` |
| Volume | `vol_ratio_5_20d` | $\text{SMA}_5(\ln(1+V)) - \text{SMA}_{20}(\ln(1+V))$ | `20` |
| Volume | `pv_impulse_5d` | $\frac{1}{5}\sum_{i=0}^4 \text{sign}(r_{t-i}) \cdot (\ln(1+V_{t-i}) - \text{SMA}_{20, t-i})$ | `24` |
| Market Context | `nifty_ret_5d` / `20d` | Nifty 50 (`ffill` index closes $\le t$) 5D/20D log-return | `20` |
| Relative Context | `rel_vs_nifty_5d` / `20d` | Stock $\text{ret}_{5d/20d} - \text{nifty\_ret}_{5d/20d}$ | `20` |
| Peer Cohort | `rel_vs_cohort_5d` / `20d` | Stock $\text{ret}_{5d/20d}$ minus equal-weight 10-stock mean at $t$ | `20` |
| Market Vol | `indiavix_z_252` / `chg_5d` | India VIX trailing 252d rolling z-score & 5D log-change | `252` |

---

## 2. Empirical Feature Ablation & OOS Permutation Findings

1. **`Base22` vs. `Exp38` Ablation (`Ridge_Base22_LogRet` vs `Ridge_Exp38_LogRet`):**
   - `5d`: `MAE = 44.4803` (`Base22`) → `44.4204` (`Exp38`), still worse than `B0` (`44.2995`) and `M1` (`44.2928`).
   - `21d`: `MAE = 91.1503` (`Base22`) → **`91.8702`** (`Exp38`), showing extra macro/peer features added variance faster than signal at `21d`.
2. **Out-of-Sample Permutation Importance (`feature_importance.csv`):**
   - At `5d`, top OOS permutation deltas (`indiavix_chg_5d = +9.67e-6`, `atr_pct_14 = +7.33e-6`, `vol_ratio_5_20 = +4.67e-6`, `nifty_ret_20d = +4.00e-6`) were tiny compared to typical `~0.04` return noise; several features (`vol_60d`, `pct_from_20d_low`) had negative OOS permutation importance (`-2.67e-5`, `-1.73e-5`).
   - At `21d`, `nifty_ret_20d` (`+1.08e-4`), `vol_60d` (`+6.7e-5`), `indiavix_chg_5d` (`+3.67e-5`) ranked highest, yet `indiavix_z_252` (`-8.45e-4`) and `ema26_to_ema50` (`-2.35e-4`) actively harmed OOS MAE when split non-linearly across folds (explaining Fold 3's regime shift under COVID-elevated VIX levels).
