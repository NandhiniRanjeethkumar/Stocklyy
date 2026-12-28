# Task 12.14 — Final Controlled Multi-Target Technical Agent Training Tournament Report

> [!IMPORTANT]
> **Final Verdict:** `FINAL TRAINING COMPLETED — NO USEFUL ML CHAMPION`
> **Stage 1 Scope Strictly Enforced:** Executed on `TRAIN` and `WF-Fold 1..3 (Official VAL)` (`Date <= 2022-06-24`). **Zero** `TEST` labels, predictions, or metrics were generated or inspected. Neither `C3_Vol60D_k0.50` (`0/14` qualified) nor `C7_Fixed_1.5pct` (`0/14` qualified) passed all pre-registered Champion Merit Gates; both tracks formally declare **`NO_USEFUL_ML_CHAMPION_DECLARED`**, halting progression to Stage 2.

---

## 1. Executive Summary

- **Protocol Fidelity:** Executed the locked Task 12.13 experiment (`15` causal Group A features $\times$ `14` fixed estimators $\times$ `5` causal baselines $\times$ `3` expanding purged walk-forward folds) across both co-registered targets (`C3_Vol60D_k0.50` Primary, `C7_Fixed_1.5pct` Secondary) with zero deviations and zero `TEST` access (`8/8` preflight checks `PASS`, `27/27` upstream SHA-256 hashes verified unchanged).
- **Clear Separation of Numerical Leaders vs. Merit-Gate Qualifiers:**
  - **`C3_Vol60D_k0.50` (Primary):** Top numerical non-degenerate model was **`RF_d5_l50_bal`** (`WF Mean Macro F1 = 0.3487`, `VAL = 0.3618`), edging the best baseline `B_Prev1D_SignMatch` (`0.3461` `WF Mean`, `0.3493` `VAL`) by just `+0.0026` on `WF Mean`. **Models passing Merit Gates: `0 / 14`. Champion declared: `NO_USEFUL_ML_CHAMPION_DECLARED`.** Every model failed `G1` (`+0.020` over `B_ClassFreq` on both `WF Mean` and `VAL`) and `G3` (`>= 6/10` stocks on `VAL`; max was `5/10`).
  - **`C7_Fixed_1.5pct` (Secondary):** Top numerical non-degenerate model was **`ET_d7_l25_bal`** (`WF Mean Macro F1 = 0.3678`, `VAL = 0.3569`), while `RF_d5_l50_bal` (`0.3665` / `0.3667`) and `RF_d7_l25_bal` (`0.3644` / `0.3643`) cleared the `+0.020` `G1` prior margin (`+0.0252/+0.0246` and `+0.0231/+0.0222`). However, both RFs failed cross-stock gate `G3` (`4/10` and `5/10` stocks), whereas `LGBM_lr05_d4_bal` passed `G3` (`7/10`) yet failed `G1` (`+0.0124/+0.0143`). **Models passing Merit Gates: `0 / 14`. Champion declared: `NO_USEFUL_ML_CHAMPION_DECLARED`.**
- **Scientific Outcome:** Removing `C0`'s 20-day volatility self-coupling exposes that `15` daily technical price/volume indicators alone do not deliver generalizable cross-stock 5-day directional alpha across Indian large-cap equities beyond naive/causal baseline floors. Accepting the null hypothesis (`NO_USEFUL_ML_CHAMPION_DECLARED`) prevents overfitting a weak model forward.

---

## 2. Protocol Audit

Mandatory pre-execution checks against Task 12.13 and Task 12.9.1 passed `8 / 8` ([protocol_preflight.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/protocol_preflight.csv), [protocol_preflight_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/protocol_preflight_report.md)):
- **Features:** Exact `15` Group A columns in exact `primary_feature_set.json` order; `0` nulls, `0` infinities; `C4_Vol126D` and `12`-feature diagnostics excluded from training.
- **Splits & Folds:** Exact `WF-Fold 1..3` dates matching `walk_forward_fold_definitions.csv`, `5`-session horizon purges verified (`train_end + 5d < val_start`), `max Date = 2022-06-24`.
- **Models & Baselines:** Exact `14` configs with `random_state=42` and `TRAIN_ONLY` scaler fitting; `LGBM` `subsample=0.8` paired with `subsample_freq=1` per `task12_10_final_training_specification.md`; all `5` baselines evaluated on both tracks with `applicable_per_protocol=True/False` cleanly enforced in Gate `G2`.

---

## 3. Data and Target Verification

([target_validation_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/target_validation_report.md), [target_distribution_by_split.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/target_distribution_by_split.csv))

- Pre-`TEST` panel contains **`20,790`** rows (`TRAIN` `17,120`, `PURGE_1` `50`, `VAL` `3,620`). `Forward_Return_5D` constructed per `Symbol` on `adjusted_stock_data.csv` capped at `<= 2022-07-01` (`0` nulls, max divergence `1.11e-16` vs upstream `Forward_Return_5D`, zero `TEST` prices accessed).
- Both targets reproduced Task 12.12 `research_candidate_summary.csv` distributions identically:
  - **`C3_Vol60D_k0.50`:** `TRAIN` `24.60%` D / `43.61%` N / `31.79%` U; `WF-Fold 1` `43.76%` N; `WF-Fold 2` `44.96%` N; `VAL` `26.66%` D / `41.38%` N / `31.96%` U.
  - **`C7_Fixed_1.5pct`:** `TRAIN` `27.28%` D / `38.13%` N / `34.59%` U; `WF-Fold 1` `41.36%` N; `WF-Fold 2` `33.73%` N; `VAL` `29.28%` D / `36.19%` N / `34.53%` U.

---

## 4. Baseline Results

([baseline_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/baseline_metrics.csv))

| Target Track | Baseline ID | Applicable per Protocol? | `WF-Fold 1` Macro F1 | `WF-Fold 2` Macro F1 | `Official VAL` Macro F1 | `WF Mean` Macro F1 | `WF Mean` Bal Acc |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `C3_Vol60D_k0.50` | `B_Majority` | `TRUE` | `0.2029` | `0.2068` | `0.1951` | `0.2016` | `0.3333` |
| `C3_Vol60D_k0.50` | `B_ClassFreq` | `TRUE` | `0.3406` | `0.3387` | `0.3417` | `0.3403` | `0.3404` |
| `C3_Vol60D_k0.50` | `B_DetMomentum_VolScaled` | `TRUE` | `0.3260` | `0.3518` | `0.3336` | `0.3371` | `0.3371` |
| `C3_Vol60D_k0.50` | `B_DetMomentum_Fixed1.5pct` | `FALSE` (cross-ref) | `0.3157` | `0.3338` | `0.3245` | `0.3247` | `0.3267` |
| `C3_Vol60D_k0.50` | **`B_Prev1D_SignMatch`** | `TRUE` | `0.3346` | `0.3545` | **`0.3493`** | **`0.3461`** | **`0.3465`** |
| `C7_Fixed_1.5pct` | `B_Majority` | `TRUE` | `0.1951` | `0.1681` | `0.1771` | `0.1801` | `0.3333` |
| `C7_Fixed_1.5pct` | **`B_ClassFreq`** | `TRUE` | `0.3392` | `0.3424` | **`0.3421`** | `0.3412` | `0.3419` |
| `C7_Fixed_1.5pct` | `B_DetMomentum_VolScaled` | `FALSE` (cross-ref) | `0.3244` | `0.3422` | `0.3314` | `0.3327` | `0.3344` |
| `C7_Fixed_1.5pct` | `B_DetMomentum_Fixed1.5pct` | `TRUE` | `0.3312` | `0.3578` | `0.3300` | `0.3397` | `0.3397` |
| `C7_Fixed_1.5pct` | **`B_Prev1D_SignMatch`** | `TRUE` | `0.3475` | `0.3518` | `0.3403` | **`0.3465`** | **`0.3470`** |

Notice how informative `B_Prev1D_SignMatch` is: a trivial 1-day return threshold rule reaches `0.3461` (`C3`) and `0.3465` (`C7`) `WF Mean Macro F1`, setting an honest non-ML bar that ML models largely failed to decisively clear.

---

## 5. Walk-Forward Results & 6. Model Tournament Results

([walk_forward_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/walk_forward_metrics.csv), [model_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/model_comparison.csv))

Across all `28` target-model pairs (`14 × 2`):
- **All unbalanced models collapsed into majority-`NEUTRAL` prediction** (`0.00%–6.19%` `VAL` minimum predicted class share on `C3`; `0.00%–4.20%` on `C7` except `HGB_lr05_ln31` at `12.27%`), failing Step A (`< 10%` floor).
- **`class_weight='balanced'` restored non-degeneracy** across every balanced config (`16.13%–31.13%` min predicted class share), isolating real directional signal cleanly from class-frequency priors.

---

## 7. Primary Target — `C3_Vol60D_k0.50` Findings

- **Top Non-Degenerate Ranked Models (`WF Mean Macro F1`):**
  1. `RF_d5_l50_bal`: `WF Mean = 0.3487` (`WF1=0.3592`, `WF2=0.3251`, `VAL=0.3618`), `min_share = 25.61%`, `4/10` stocks > best baseline.
  2. `RF_d7_l25_bal`: `WF Mean = 0.3471` (`VAL = 0.3612`), `4/10` stocks.
  3. `LGBM_lr05_d4_bal`: `WF Mean = 0.3450` (`VAL = 0.3594`), `2/10` stocks.
  4. `LR_C1.0_bal` (`0.3403`), `LR_C0.1_bal` (`0.3398`), `ET_d7_l25_bal` (`0.3388`), `ET_d5_l50_bal` (`0.3314`).
- **Diagnostic Implication:** In `WF-Fold 2` (which covers the 2020 COVID volatility regime, `theta_mean = 0.023199`), **every single model trailed `B_Prev1D_SignMatch` (`0.3545`) and `B_ClassFreq` (`0.3387`)**, confirming that `C3`'s slower `Vol_60D` band removed the volatility-timing boost models exploited under `C0`, leaving near-zero ML edge (`+0.0084` over random prior `WF Mean`). **Champion Status:** `NO_USEFUL_ML_CHAMPION_DECLARED`.

---

## 8. Secondary Target — `C7_Fixed_1.5pct` Findings

- **Top Non-Degenerate Ranked Models (`WF Mean Macro F1`):**
  1. `ET_d7_l25_bal`: `WF Mean = 0.3678` (`WF1=0.3905`, `WF2=0.3560`, `VAL=0.3569`), `min_share = 17.49%`, `5/10` stocks > best baseline.
  2. `RF_d5_l50_bal`: `WF Mean = 0.3665` (`WF1=0.3866`, `WF2=0.3462`, `VAL=0.3667`), `4/10` stocks.
  3. `RF_d7_l25_bal`: `WF Mean = 0.3644` (`VAL = 0.3643`), `5/10` stocks.
  4. `ET_d5_l50_bal` (`0.3642`), `LGBM_lr05_d4_bal` (`0.3537`, **`7/10` stocks**), `LR_C1.0_bal` (`0.3499`), `LR_C0.1_bal` (`0.3491`), `HGB_lr05_ln31` (`0.3460`).
- **Why Stronger `WF1` Scores Failed Full Qualification:** `C7` rewards models for sorting high-volatility regimes (which break `±1.5%` frequently) vs quiet regimes (`NEUTRAL`). On pooled `WF1` (`2017–2019`) and `WF2` (`2019–2020`), `ET`/`RF` beat `B_ClassFreq` by `+0.014` to `+0.049`, yet on `Official VAL` (`2021–2022`) cross-stock wins dropped to `4/10` (`RF_d5_l50_bal`) or `5/10` (`ET_d7_l25_bal`, `RF_d7_l25_bal`). Meanwhile, `LGBM_lr05_d4_bal` had broad stock wins (`7/10`) but sub-threshold Macro F1 margins (`+0.0124` `WF`, `+0.0143` `VAL`). **Champion Status:** `NO_USEFUL_ML_CHAMPION_DECLARED`.

---

## 9. Pooled Results

([pooled_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/pooled_metrics.csv))

On concatenated `Pooled_WF_OOF` (`12,080` out-of-fold validation predictions across `WF1..3`) vs `Official_VAL` (`3,620`):
- **`C3`:** `RF_d5_l50_bal` achieved `0.3536` pooled WF OOF Macro F1 (`0.3551` Bal Acc) vs `0.3463` for `B_Prev1D_SignMatch` (`+0.0073`) and `0.3405` for `B_ClassFreq` (`+0.0131`). Unbalanced `RF_d5_l50` dropped to `0.2615` OOF Macro F1 (`0.00%` DOWN recall).
- **`C7`:** `ET_d7_l25_bal` achieved `0.3720` pooled WF OOF Macro F1 (`0.3762` Bal Acc) vs `0.3482` for `B_Prev1D_SignMatch` (`+0.0238`); `RF_d5_l50_bal` achieved `0.3683` (`0.3712` Bal Acc). Unbalanced models scored `0.3055–0.3464` OOF Macro F1 (`< 17%` `DOWN` recall).

---

## 10. Cross-Stock Robustness

([stock_wise_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/stock_wise_metrics.csv))

On `WF-Fold 3 (Official VAL)` cross-stock comparisons against `max(applicable non-ML baselines)`:
- **`C3` (`RF_d5_l50_bal`, `4/10` wins; `LR_C1.0_bal`, `5/10` wins):** `RF_d5_l50_bal` beat baselines only on `INFY.NS` (`+0.0433`), `TCS.NS` (`+0.0397`), `MARUTI.NS` (`+0.0196`), and `RELIANCE.NS` (`+0.0152`), underperforming on `HINDUNILVR.NS` (`-0.0611`), `ICICIBANK.NS` (`-0.0383`), `SUNPHARMA.NS` (`-0.0238`), `HDFCBANK.NS` (`-0.0200`), `LT.NS` (`-0.0143`), and `ITC.NS` (`-0.0062`).
- **`C7` (`ET_d7_l25_bal`, `5/10` wins; `RF_d5_l50_bal`, `4/10` wins; `LGBM_lr05_d4_bal`, `7/10` wins):** `ET_d7_l25_bal` won on `MARUTI.NS` (`+0.0709`), `RELIANCE.NS` (`+0.0362`), `ITC.NS` (`+0.0250`), `HDFCBANK.NS` (`+0.0202`), and `LT.NS` (`+0.0011`), yet trailed on `TCS.NS` (`-0.0704`), `ICICIBANK.NS` (`-0.0542`), `INFY.NS` (`-0.0405`), `SUNPHARMA.NS` (`-0.0246`), and `HINDUNILVR.NS` (`-0.0093`). This split behavior confirms **cross-stock fragility** when pooling heterogeneous sectors behind a fixed threshold.

---

## 11. Fold Stability

([fold_stability_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/fold_stability_metrics.csv))

- Non-degenerate `C3` balanced models had `wf_std_macro_f1` between `0.0062` (`ET_d5_l50_bal`) and `0.0247` (`RF_d7_l25_bal`), dipping in `WF-Fold 2` (`0.3186–0.3259`).
- Non-degenerate `C7` balanced models achieved `3/3` folds beating `B_ClassFreq` for `ET_d7_l25_bal`, `ET_d5_l50_bal`, `RF_d5_l50_bal`, and `RF_d7_l25_bal` (`wf_std_macro_f1 = 0.0181–0.0202`), demonstrating better temporal consistency than `C3`, though still insufficient across `G1` (`ET`) or `G3` (`RF`).

---

## 12. Champion Merit-Gate Results

Detailed gate table recorded in [champion_selection_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/champion_selection_report.md) and [champion_configs.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/champion_configs.json):
- **Models performing best numerically:** `RF_d5_l50_bal` (`C3`, `0.3487` `WF Mean`) and `ET_d7_l25_bal` (`C7`, `0.3678` `WF Mean`).
- **Models passing all merit gates (`Step A + G1 + G2 + G3 + G4`):** **`0 / 14` on `C3`**; **`0 / 14` on `C7`**.
- **Models failing to demonstrate useful evidence:**
  - All `7` unbalanced models failed Step A (`< 10%` class share collapse).
  - All `7` balanced `C3` models failed both `G1` (`WF Mean`) and `G3` (`<= 5/10` stocks).
  - Balanced `C7` `RF_d5_l50_bal` & `RF_d7_l25_bal` failed only `G3` (`4/10` and `5/10` stocks); `ET_d7_l25_bal` failed both `G1` (`VAL`) and `G3` (`5/10`); `LGBM_lr05_d4_bal` failed `G1` (`+0.0124/+0.0143`); balanced `LR` and `HGB` failed `G1` and `G3`.
- **Formal Champion Declarations:**
  - **`C3_Vol60D_k0.50`:** **`NO_USEFUL_ML_CHAMPION_DECLARED`**
  - **`C7_Fixed_1.5pct`:** **`NO_USEFUL_ML_CHAMPION_DECLARED`**

---

## 13. Feature Importance

([feature_importance_report.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_14_final_training/feature_importance_report.md))

- Under `C3`, `RF_d5_l50_bal` concentrated **`33.13%`** of Gini split weight in the 3 monitored volatility proxies (`Vol_20D` `0.1186`, `ATR_Pct_14` `0.1149`, `BB_Width` `0.0978`) plus `Close_to_SMA_50` (`0.1010`), while 1-day return features contributed `< 7%` combined.
- Under `C7`, `ET_d7_l25_bal` concentrated **`43.16%`** in `ATR_Pct_14` (`0.2139`), `Vol_20D` (`0.1502`), and `BB_Width` (`0.0675`), confirming that tree models primarily distinguish high-vs-low excursion regimes (`NEUTRAL` vs extremes) rather than directional alpha (`UP` vs `DOWN`).

---

## 14. Limitations

1. **Feature Information Ceiling:** The locked `15` causal daily price/volume/index-return features lack cross-sectional factor structure, fundamentals, order-flow, earnings/event Surprise, or sector-relative features needed to separate 5-day directional winners cleanly.
2. **Global Threshold vs. Heterogeneity:** Pooled cross-stock training under a single global decision boundary underperforms ticker-specific baselines on `5–6 / 10` stocks even under `C7`.
3. **Diagnostic Absence of Tuned/Ablated Extensions (Intentional Lock):** Neither Group B (`IndiaVIX_Close`), Group C, nor hyperparameter tuning was run here per Task 12.14 freeze—leaving open whether different feature modalities or problem formulations (e.g., cross-sectional ranking rather than ternary 5-day band classification) hold stronger signal.

---

## 15. Final Research Conclusion

Across Tasks 12.8 through 12.14, leakage-free data remediation, target stabilization (`C3`, `C7`), class-balance stabilization (`balanced` weighting), and strict pre-registered walk-forward merit gates converged on one clear empirical conclusion:
**Daily OHLCV-derived technical indicators alone (15 causal Group A features) do not provide statistically robust, cross-stock generalizable 5-day ternary directional prediction alpha across NSE large-cap equities.** Under disciplined non-collapse and baseline-dominance gates, **both `C3_Vol60D_k0.50` and `C7_Fixed_1.5pct` decline ML champion selection (`NO_USEFUL_ML_CHAMPION_DECLARED`).**

---

## 16. Prospective Holdout Plan

- **Stage 2 Halted Under Protocol:** Per [test_evaluation_plan.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/test_evaluation_plan.md), because neither target cleared Merit Gates `G1–G4`, **Stage 2 holdout evaluation (both legacy 2022–2023 `TEST` and prospective 2024+ holdout acquisition) is cancelled for Task 12.14 ML models.** Zero `TEST` metrics were computed.
- **Recommended Next Research Direction (Only After Explicit Review):** Do **not** deploy a 5-day ternary ML classifier from daily technicals alone; restrict the Technical Agent ML component either to **non-ML/regime risk filters (e.g., realized volatility sizing)** or redesign future research around **richer orthogonal signals (cross-sectional rank labels, sector-relative momentum, fundamental/sentiment fusion from sibling agents)** before collecting a fresh `2024+` prospective holdout.

`FINAL TRAINING COMPLETED — NO USEFUL ML CHAMPION`
