# Task 12.12 — Validation-Only Target Robustness & Research Design Report

**Date:** 2026-12-01  
**Output Directory:** `backend/ml/technical_agent/experiments/task12_12_target_robustness/`  
**Scope:** Strictly `TRAIN` and approved walk-forward validation periods (`Date <= 2022-06-24`, `20,790` rows). `TEST` (`2022-07-04`..`2023-12-29`) and `PURGE_2` were excluded prior to all computations.  
**Status:** **TARGET ROBUSTNESS ANALYSIS COMPLETED**

---

## 1. Executive Summary

Using strictly `TRAIN` (`17,120` rows, `2014-01-02`..`2020-12-31`) and approved walk-forward validation splits (`WF-Fold 1 [Val]` `4,250`, `WF-Fold 2 [Val]` `4,210`, `WF-Fold 3 / VAL` `3,620`), Task 12.12 audited the existing three-class target definition (`Target_3Class`) and tested eight alternative target threshold formulations as research candidates. No models were trained, no hyperparameters were tuned, and `TEST` was completely isolated.

### Key Findings
1. **Source Code Verification Discrepancy:** Inspection of `construct_panel_dataset.py:105` confirms the multi-stock panel defines `Threshold_5D = 0.5 * Vol_20D * sqrt(5)` using 20-day trailing return standard deviation (`Vol_20D`), rather than the unscaled `ATR_14 / Close` formula (`0.5 * ATR_14 / Close`) used in single-stock Task 12.5 (`prepare_targets.py:56`).
2. **Aggregate Split Stability Masks Strong Within-Period Volatility Bias:** Across `TRAIN`, `WF-Fold 1..3 [Val]`, the existing target (`C0_Existing_Vol20D_k0.50`) shows stable aggregate `NEUTRAL` prevalence (`41.80%` `TRAIN`, `42.24%` `WF1`, `41.95%` `WF2`, `39.81%` `VAL` — range `2.43 pp`). **However**, inside `VAL`, `NEUTRAL` prevalence varies by **`22.93 pp`** across `TRAIN`-defined `Vol_20D` quartiles (`29.02%` in `Q1 Low Vol` vs. **`51.95%`** in `Q4 High Vol`, with identical `29.02%` vs. `51.95%` pattern in `TRAIN`: `33.15%` vs. `51.82%`).
3. **Why Short-Window `Vol_20D` Causes Regime-Conditional Target Bias:** Because `Vol_20D` responds rapidly to short spikes that subsequently mean-revert over the next 5 sessions, `Threshold_5D` overshoots actual forward movement during high-volatility spikes (`|Forward_Return_5D| / Threshold_5D` drops from `2.289` in `VAL Q1` to `1.182` in `VAL Q4`) and undershoots during low-volatility stretches.
4. **Longer-Horizon Volatility Candidates Reduce Regime Bias:** Smoothing the volatility denominator to `60D` (`C3_Vol60D_k0.50`) or `126D` (`C4_Vol126D_k0.50`) reduces the `VAL` `Vol_20D`-quartile `NEUTRAL` spread from `22.93 pp` down to **`10.21 pp`** (`C3`) and **`5.91 pp`** (`C4`), while preserving balanced `~41–45%` `NEUTRAL` shares and only `6.27%–8.26%` label disagreement vs. `C0`. Fixed percentage thresholds (`C7_Fixed_1.5pct`) eliminate threshold variance (`CV = 0%`) and achieve `5.97 pp` `VAL` quartile spread, at the cost of wider period-to-period `NEUTRAL` swings (`7.64 pp` across `WF1..3` during the 2020 Covid crash).

---

## 2. Existing Target Formula Verification (`existing_target_definition_audit.md`)

Verified directly from `construct_panel_dataset.py` (`lines 58, 91, 98–122`):
- **Forward 5D Return:** $\text{Forward\_Return\_5D}_{i,t} = (\text{Adj\_Close}_{i,t+5} - \text{Adj\_Close}_{i,t}) / \text{Adj\_Close}_{i,t}$
- **Volatility Input:** $\text{Vol\_20D}_{i,t} = \text{std}(\text{Daily\_Return}_{i, t-19 \dots t})$ (`ddof=1`)
- **Classification Threshold:** $\text{Threshold\_5D}_{i,t} = 0.5 \cdot \text{Vol\_20D}_{i,t} \cdot \sqrt{5}$
- **Conditions:** `UP (2)` if $\text{ret} > \theta$; `DOWN (0)` if $\text{ret} < -\theta$; `NEUTRAL (1)` if $|\text{ret}| \le \theta$.

---

## 3. Historical Label Distribution (`target_distribution_by_period.csv`)

| Period | Date Range | Total $n$ | UP (%) | DOWN (%) | NEUTRAL (%) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| `TRAIN` (Official) | `2014-01-02`..`2020-12-31` | 17,120 | 5,582 (32.61%) | 4,381 (25.59%) | 7,157 (41.80%) |
| `WF-Fold 1 [Train]` | `2014-01-02`..`2017-07-07` | 8,560 | 2,858 (33.39%) | 2,139 (24.99%) | 3,563 (41.62%) |
| `WF-Fold 1 [Val]` | `2017-07-17`..`2019-04-08` | 4,250 | 1,382 (32.52%) | 1,073 (25.25%) | 1,795 (42.24%) |
| `WF-Fold 2 [Train]` | `2014-01-02`..`2019-04-08` | 12,860 | 4,266 (33.17%) | 3,220 (25.04%) | 5,374 (41.79%) |
| `WF-Fold 2 [Val]` | `2019-04-16`..`2020-12-31` | 4,210 | 1,293 (30.71%) | 1,151 (27.34%) | 1,766 (41.95%) |
| `VAL` (`WF-Fold 3`) | `2021-01-08`..`2022-06-24` | 3,620 | 1,185 (32.73%) | 994 (27.46%) | 1,441 (39.81%) |

---

## 4. Threshold & Return Stability (`threshold_statistics_by_period.csv`)

| Variable | Period | Mean | Std | Min | Q25 | Median | Q75 | Max |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `Threshold_5D` | `TRAIN` | 0.01809 | 0.00855 | 0.00502 | 0.01296 | 0.01614 | 0.02078 | 0.08909 |
| `Threshold_5D` | `WF-Fold 1 [Val]` | 0.01604 | 0.00611 | 0.00502 | 0.01168 | 0.01496 | 0.01891 | 0.04234 |
| `Threshold_5D` | `WF-Fold 2 [Val]` | **0.02228** | 0.01304 | 0.00580 | 0.01427 | 0.01857 | 0.02495 | 0.08909 |
| `Threshold_5D` | `VAL` (`WF-Fold 3`) | 0.01757 | 0.00548 | 0.00579 | 0.01358 | 0.01691 | 0.02092 | 0.04128 |
| `Vol_20D` | `TRAIN` / `WF1` / `WF2` / `VAL` | 0.01618 / 0.01435 / 0.01992 / 0.01571 | — | — | — | 0.01443 / 0.01338 / 0.01661 / 0.01513 | — | — |
| `Forward_Return_5D` | `TRAIN` / `WF1` / `WF2` / `VAL` | +0.00394 / +0.00352 / +0.00393 / +0.00274 | 0.0394 / 0.0339 / 0.0495 / 0.0367 | — | — | +0.00290 / +0.00246 / +0.00175 / +0.00133 | — | — |
| `|Ret| / Threshold_5D` | `TRAIN` / `WF1` / `WF2` / `VAL` | 1.705 / 1.689 / 1.733 / 1.710 | 1.644 / 1.561 / 1.742 / 1.597 | — | 0.565 / 0.538 / 0.564 / 0.601 | 1.247 / 1.232 / 1.236 / 1.289 | — | — |

---

## 5. Candidate Target Sensitivity (`candidate_target_sensitivity.csv`)

Nine target formulations (existing `C0` + eight alternatives `C1`..`C8`) were evaluated across `TRAIN`, `WF-Fold 1 [Val]`, `WF-Fold 2 [Val]`, and `WF-Fold 3 (VAL)`:
- **Multiplier Scaling (`C1 k=0.35`, `C2 k=0.75`):** Tightening `k` to `0.35` drops `NEUTRAL` to `30.81%` `TRAIN` / `28.92%` `VAL`; widening `k` to `0.75` raises `NEUTRAL` to `57.52%` `TRAIN` / `56.30%` `VAL` (approaching majority dominance).
- **Longer Volatility Windows (`C3 Vol_60D`, `C4 Vol_126D`):** Keep `NEUTRAL` balanced (`43.61%`/`41.38%` for `Vol_60D`; `44.94%`/`41.99%` for `Vol_126D`) with moderate threshold smoothing.
- **ATR Formulations (`C5` Task 12.5 unscaled `0.5*ATR_Pct_14`, `C6` `0.5*ATR_Pct_14*sqrt(5)`):** Because `ATR_Pct_14` (~`2.4%`) exceeds `Vol_20D` (~`1.6%`), unscaled `C5` yields tight `29.82%` `TRAIN` / `27.96%` `VAL` `NEUTRAL`, whereas $\sqrt{5}$-scaled `C6` inflates `NEUTRAL` to `58.76%` `TRAIN` / `56.63%` `VAL`.
- **Fixed Return Thresholds (`C7 ±1.5%`, `C8 ±2.0%`):** Constant thresholds (`0.015`, `0.020`) give `38.13%`/`36.19%` (`C7`) and `48.89%`/`46.60%` (`C8`) `NEUTRAL` shares in `TRAIN`/`VAL`, with zero threshold drift (`CV = 0.0%`).
- No candidate breached the `< 15%` or `> 60%` extreme-imbalance floor in `TRAIN`/`WF1..3`, though `C2` (`58.00%`) and `C6` (`59.86%`) sit near the `60%` upper boundary.

---

## 6. Label Disagreement Analysis (`label_disagreement_analysis.csv`)

On `WF-Fold 3 (VAL)`:
- **Lowest Disagreement vs. `C0`:** `C3_Vol60D_k0.50` (**`6.27%`** disagreement, split symmetrically between `NEUTRAL` $\leftrightarrow$ `DOWN/UP` boundary adjustments) and `C4_Vol126D_k0.50` (**`8.26%`**).
- **Moderate Disagreement:** `C7_Fixed_1.5pct` (`9.53%`), `C1_Vol20D_k0.35` (`10.88%`, exclusively `NEUTRAL -> UP/DOWN`), `C8_Fixed_2.0pct` (`11.16%`), `C5_ATR14_Task12_5` (`11.96%`).
- **Highest Disagreement:** `C2_Vol20D_k0.75` (`16.49%`, exclusively `UP/DOWN -> NEUTRAL`) and `C6_ATR14_ScaledSqrt5` (`16.99%`).

---

## 7. Walk-Forward Stability (`walk_forward_target_stability.csv`)

| Candidate | `WF1` NEUT % | `WF2` NEUT % | `WF3 (VAL)` NEUT % | WF NEUT Range (`pp`) | WF Thresh CV (%) | `VAL` Vol-Quartile NEUT Spread (`pp`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `C0_Existing_Vol20D_k0.50` | 42.24% | 41.95% | 39.81% | 2.43 | 17.45% | **22.93 pp** |
| `C1_Vol20D_k0.35` | 31.74% | 30.86% | 28.92% | 2.82 | 17.45% | 18.05 pp |
| `C2_Vol20D_k0.75` | 57.62% | 58.00% | 56.30% | **1.71** | 17.45% | **26.12 pp** |
| **`C3_Vol60D_k0.50`** | 43.76% | 44.96% | 41.38% | 3.58 | 18.45% | **10.21 pp** |
| **`C4_Vol126D_k0.50`** | 44.59% | 47.22% | 41.99% | 5.23 | 20.10% | **5.91 pp** |
| `C5_ATR14_Task12_5` | 31.20% | 29.62% | 27.96% | 3.24 | 15.32% | 9.06 pp |
| `C6_ATR14_ScaledSqrt5` | 59.86% | 58.72% | 56.63% | 3.23 | 15.32% | 10.92 pp |
| `C7_Fixed_1.5pct` | 41.36% | 33.73% | 36.19% | **7.64** | **0.00%** | 5.97 pp |
| `C8_Fixed_2.0pct` | 52.26% | 43.66% | 46.60% | **8.60** | **0.00%** | 8.88 pp |

---

## 8. Volatility Regime Analysis (`volatility_regime_target_analysis.csv`)

Evaluating `C0` across `TRAIN`-defined regimes in `TRAIN` and `VAL`:
- Across **`IndiaVIX_Close` terciles** (`<= 14.51`, `14.51..17.35`, `> 17.35`), `C0` `NEUTRAL` prevalence is relatively steady (`TRAIN`: `41.49%`, `41.59%`, `42.34%`; `VAL`: `38.33%`, `37.63%`, `40.86%`).
- Across **stock-level `Vol_20D` quartiles** (`<= 1.16%` to `> 1.86%`), however, `C0` exhibits severe monotonic dependence:
  - `TRAIN`: `Q1 = 33.15%` (`|Ret|/Thresh = 2.182`) $\rightarrow$ `Q4 = 51.82%` (`|Ret|/Thresh = 1.280`), a **`+18.67 pp`** spread.
  - `VAL`: `Q1 = 29.02%` (`|Ret|/Thresh = 2.289`) $\rightarrow$ `Q4 = 51.95%` (`|Ret|/Thresh = 1.182`), a **`+22.93 pp`** spread.
- This demonstrates that **stock-level 20-day realized volatility spikes overshoot subsequent 5-day return volatility**, causing `C0` to over-label `NEUTRAL` immediately after local spikes and under-label `NEUTRAL` in quiet markets.

---

## 9. Statistical Limitations

1. **Overlapping 5-Day Horizon Dependence:** Consecutive observations $(t, t+1, \dots, t+4)$ share overlapping 5-day return intervals, creating strong MA(4)-like positive autocorrelation in target labels and reducing true independent sample size by roughly $\sim 5\times$.
2. **Cross-Sectional Correlation Across 10 Stocks:** All 10 blue-chip NSE equities load simultaneously on macro NIFTY 50 shocks on date $t$, reducing effective cross-sectional degrees of freedom far below $10 \times N_{\text{dates}}$.
3. **Temporal Regime Dependence:** Volatility clusters over months/years (e.g., 2020 Covid shock inside `WF-Fold 2 [Val]`), so walk-forward fold means represent only 3 correlated macro blocks (`WF1`, `WF2`, `WF3`), not i.i.d. draws.
4. **Invalidity of Unadjusted i.i.d. Tests:** Naive parametric or $\chi^2$ $p$-values understate standard errors; all stability comparisons in this report rely on descriptive effect sizes (percentage-point spreads, CVs, ratios) rather than claiming statistical significance.

---

## 10. Research Candidate Comparison (`research_candidate_summary.csv`)

- **`C0_Existing_Vol20D_k0.50`:** Stable across aggregate periods (`2.43 pp`), **but severe `22.93 pp` bias across stock volatility quartiles** because `Vol_20D` spikes overshoot 5D returns.
- **`C3_Vol60D_k0.50` & `C4_Vol126D_k0.50`:** Best trade-off among volatility-scaled candidates — preserve `~41–45%` `NEUTRAL` share and low WF drift (`3.58–5.23 pp`), while reducing `VAL` volatility-quartile bias by **55%–74%** (`22.93 pp` $\rightarrow$ `10.21 pp` / `5.91 pp`).
- **`C7_Fixed_1.5pct`:** Cleanest economic interpretability (fixed return hurdle independent of trailing volatility) and low `VAL` quartile spread (`5.97 pp`), but vulnerable to macro volatility surges (`WF1..2` swing of `7.64 pp`).

---

## 11. Recommended Research Direction

Based strictly on `TRAIN` + `WF-Fold 1..3 [Val]` evidence:
1. **Primary Research Candidate for Future Target Formulation Study:** Evaluate **`C3_Vol60D_k0.50` (`0.50 * Vol_60D * sqrt(5)`)** alongside **`C7_Fixed_1.5pct`** (economic hurdle reference) in a new pre-registered validation-only experiment.
2. **Decouple Target Volatility From Feature Inputs:** Regardless of target choice, remove raw `Vol_20D`/`BB_Width`/`ATR_Pct_14` level coupling or test standardized volatility z-scores (relative to trailing 252D stock history) so models do not proxy-split on the target denominator.
3. **No Automatic Approval:** Neither `C3_Vol60D_k0.50` nor `C7_Fixed_1.5pct` is declared approved for final `TEST` evaluation merely from class balance; any future experiment must first prove out-of-sample directional skill on fresh validation periods before touching an isolated test window.

---

## 12. Limitations, Historical Context & Next Steps

- **Historical Context Only:** As previously observed in Task 12.10/12.11, the historical 2022–2023 `TEST` period is permanently closed for target/threshold/model selection and was **never accessed** in Task 12.12.
- **Next Steps:** Present `C3_Vol60D_k0.50` and `C7_Fixed_1.5pct` for protocol approval before designing any new walk-forward experiment, or evaluate a fresh forward holdout period (`2024+`) if expanding the research horizon.

---

## 13. Deliverables Produced (`task12_12_target_robustness/`)

1. `task12_12_target_robustness_report.md`
2. `existing_target_definition_audit.md`
3. `target_distribution_by_period.csv`
4. `threshold_statistics_by_period.csv`
5. `candidate_target_sensitivity.csv`
6. `label_disagreement_analysis.csv`
7. `volatility_regime_target_analysis.csv`
8. `walk_forward_target_stability.csv`
9. `research_candidate_summary.csv`
10. `diagnostic_log.txt`

---

```
TARGET ROBUSTNESS ANALYSIS COMPLETED
```
