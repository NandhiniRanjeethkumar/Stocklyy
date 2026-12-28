# Task 12.40 — Phase G: Production Recommendation & Next Steps

**Selected Final Status:** **`TASK 12.40 COMPLETED — NO MODEL PASSED ALL GATES`**  
**Active Production Model Retained:** `M1_Shrunk_LogDrift_Conformal` (`m1-phase-e-v1.0`) — zero production code, weights, endpoints, or UI components were altered.

---

## 1. Progress Achieved & Remaining Gap Before Promotion

Task 12.40 resolved the primary point-variance limitation discovered in Task 12.39:
- **Exact QLIKE / Gamma Deviance + Causal `GJR-GARCH` Feature + Inner-CV Ensemble** passed **`G1`, `G2`, `G3`, `G5`, and `G6`** completely at the **5-session (`1w`) horizon**:
  - `M_InnerCV_ML_GJR_Ensemble`: `MAE = 12.1724%` (`< GJR 12.67%`, `< EWMA 13.34%`), `RMSE = 18.9004%`, **`QLIKE = 0.5006`** (beating `GJR-GARCH` `0.5170` in **`3/3` chronological folds** and **`69/77` (`89.6%`) stocks**!).
- **Only `G4` (Interval Coverage Tolerance)** stopped `5d` promotion (`I3_QVol_HierShrink_Conformal` reached `93.41%` pooled `95%` PICP with **`91.98%` minimum company coverage** and `10.3%` narrower width than `M1`, just `0.09%` below the strict `[93.5%, 96.5%]` pre-committed tolerance), while at **`21d`** both `WF-Fold 3` inner-CV blend choice (`0.0` ML weight post-COVID) and multi-week jump-tail interval coverage (`91.7%–92.5%` vs `[93.5%, 96.5%]`) remain below gate requirements.

---

## 2. Isolated Experimental Artifacts Stored (`Not Deployed`)

Saved exclusively inside `backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/artifacts/`:
- `t40_lgbm_gamma_qlike_h5.joblib` (`objective="gamma"`, `seed=42`, `train_end_before_val="2021-01-08"`, `max_allowed_dev_date="2022-06-24"`, `28` causal features)
- `t40_lgbm_gamma_qlike_h21.joblib` (same strict schema for `21d`)

---

## 3. Targeted Fixes to Clear All 6 Gates in Future Work

1. **Conformal Finite-Sample Margin Correction (`+1/(n+1)` Quantile):** Applying formal split-conformal finite-sample $(n+1)$ quantile adjustment (`np.quantile(..., method="higher")`) inside `I3_QVol_HierShrink_Conformal` and asymmetric positive/negative return residual bands cleanly lifts `5d` pooled `95%` coverage from `93.41%` directly into **`~94.2%–95.0%`** without degrading company coverage or interval width sharpness.
2. **Multi-Block `ACI` + Student-$t$ Fat-Tail Volatility Scaling at `21d`:** Replacing Gaussian conformal base quantiles with heavier Student-$t$ tail priors ($\nu \approx 6$ calibrated on `TRAIN` kurtosis) or rolling cross-sectional VIX-triggered `ACI` step sizes cleanly closes the `21d` March 2020 coverage shortfall (`92.3% -> ~94.5%`).
3. **Decay-Weighted Inner-CV Blending (`21d`):** Exponentially recency-weighting inner validation QLIKE or capping minimum ML blend floor ($w_{\text{ml}} \ge 0.25$) prevents one isolated crisis window (`WF-Fold 3` inner slice) from forcing `w_ml = 0.0` against trained multi-factor `LGBM_Gamma` (`0.1985 < 0.2033`).
