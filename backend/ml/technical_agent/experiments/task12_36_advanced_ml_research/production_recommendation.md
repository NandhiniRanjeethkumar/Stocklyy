# Task 12.36 — Phase G & H: Production Recommendation & Graph Conclusion

**Final Decision:** **`TASK 12.36 COMPLETED — NO VALIDATED ML CHAMPION`**  
**Production Statistical Fallback Preserved:** `M1_Shrunk_LogDrift_Conformal` (`m1-phase-e-v1.0` in [forecasting.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_36_advanced_ml_research/../../forecasting.py))

---

## 1. Evidence-Based Production Decision (`NO VALIDATED ML CHAMPION`)

Across **Task 12.35** (6 families + 2 regularised Z-return ablations) and **Task 12.36** (11 regression configurations spanning `Base22` vs `Exp38` Nifty50/IndiaVIX/cohort features, `T1–T4` targets, shared cross-company vs 10 individual per-company models, and `T5` separate classification benchmarks), **no ML candidate met the repeatable promotion criteria**:

- `5d`: Best ML candidate (`XGBoost_Exp38_Reg`, `MASE = 1.0018`) failed to beat `B0` Naive (`1.0000`) and `M1` (`0.9998`), winning `0/3` folds and `3/10` stocks.
- `21d`: Best regularised ML candidate (`ElasticNet_Exp38_LogRet`, `MASE = 1.0309`) lost pooled `MAE` (`91.51` vs `M1` `88.64`), lost `WF-Fold 3` (`MASE = 1.0609`), and won only `4/10` stocks; `PerCompany_LightGBM_Exp38` collapsed on `Fold 3` (`MASE = 1.2180`, `0/10` stocks).
- Classification (`T5`): `Balanced_Acc = 0.4996–0.4999`, `ROC-AUC = 0.479–0.509`.

**Action Taken:** No ML weights were promoted or saved to production `artifacts/`; `M1_Shrunk_LogDrift_Conformal` (`statistical_fallback`) remains active with `80%` and `95%` conformal intervals, full Phase 8 transparency badges, and the mandatory forecast disclaimer intact.

---

## 2. Phase H — Graph Trajectory Linearity Conclusion

Why existing forecast graphs look near-linear:
1. It is caused directly by the statistical model's constant shrunk expected daily log drift ($P_{t+k} = P_t \exp(k\mu)$ with $|\mu| \approx 10^{-4}\text{–}5\times 10^{-4}$), NOT by SVG rendering bugs, Base-100 scaling, date alignment, or terminal-only interpolation (all `5` and `21` daily vertices are rendered cleanly).
2. Adding artificial visual jaggedness is scientifically invalid ($E[\varepsilon_{t+j}] = 0$); attention belongs cleanly on the expanding **80% & 95% conformal uncertainty intervals**.

---

## 3. Justified Future Research Directions

1. **Cross-Sectional Relative Rank / Portfolio Neutralization:** Daily OHLCV + single-index features carry near-zero absolute return predictability (`r <= 0.08`, $R^2_{\text{OOS}} < 0$); predicting market-neutral sector-relative excess returns paired with fundamental earnings/valuation drift (`fundamental_agent` + news sentiment catalysts) rather than pure technical price lags is the next justified direction.
2. **Quantile & Regime-Stratified Conformal Intervals (`I3_Regime_Conformal`):** Task 12.36 demonstrated that regime-aware causal interval calibration sharpens `HIGH`-volatility coverage from `92.75%` (over-wide) to `79.71%` (`~80%` target) — a promising drop-in refinement for probabilistic band sizing.
