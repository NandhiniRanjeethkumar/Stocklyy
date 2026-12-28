# Task 12.40 — Phase E: Probabilistic Interval Calibration Report

**Summary CSV:** [interval_comparison.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_40_qlike_volatility_improvement/interval_comparison.csv)

All interval evaluations hold `M1`'s causal shrunk drift central forecast untouched (`horizon * m1_daily_mu`) and drive interval half-widths strictly with QLIKE-optimised `M_LGBM_Gamma_Deviance` conditional volatility (or split-CQR with `T40` causal features) across `WF-Fold 1..3`.

---

## 1. Comprehensive Coverage, Width & Company Tail Results

| Horizon | Calibration Method | `PICP_80%` | `PICP_95%` | `W80%` | `W95%` | `Min_Fold_95%` | `HIGH_Vol 80% / 95%` | `Min_Comp_95%` | `Max_Comp_95%` |
| :---: | --- | ---: | ---: | ---: | ---: | ---: | :---: | ---: | ---: |
| `5` | `I0_M1_Baseline` *(production)* | 78.38% | 92.61% | 12.06% | 21.12% | 92.47% | `85.16% / 95.88%` | 91.14% | 93.65% |
| `5` | `I1_QVol_PooledConformal` | 78.90% | 93.81% | **11.10%** | **18.44%** | 92.41% | `77.94% / 93.03%` | 87.55% | 96.74% |
| `5` | `I2_QVol_RegimeConformal` | 78.89% | 93.78% | 11.09% | 18.42% | 92.34% | `76.83% / 92.34%` | 87.30% | 96.99% |
| **`5`** | **`I3_QVol_HierShrink_Conformal`** | 78.55% | **93.41%** | 11.31% | **18.95%** | **92.85%** | `77.62% / 92.83%` | **91.98%** | **94.57%** |
| **`5`** | **`I4_QVol_Adaptive_ACI`** | 78.66% | **93.38%** | 11.64% | **19.50%** | **93.13%** | `78.01% / 92.92%` | 90.23% | 95.41% |
| `5` | `I5_TailAware_CQR` | 78.97% | **94.14%** | 11.10% | 18.84% | 92.32% | `78.35% / 93.30%` | 85.80% | 97.33% |
| `21` | `I0_M1_Baseline` *(production)* | **77.62%** | 92.16% | 26.43% | 46.26% | **89.89%** | `86.05% / 94.10%` | **88.86%** | 94.78% |
| `21` | `I1_QVol_PooledConformal` | 77.11% | **92.28%** | 22.95% | **36.53%** | 88.19% | `78.18% / 91.20%` | 80.24% | 96.78% |
| `21` | `I2_QVol_RegimeConformal` | 77.12% | 92.27% | **22.91%** | **36.40%** | 88.16% | `75.92% / 90.20%` | 79.98% | 96.78% |
| `21` | `I3_QVol_HierShrink_Conformal` | 76.40% | 91.71% | 22.98% | 36.74% | 88.00% | `77.07% / 90.58%` | **86.07%** | **94.87%** |
| `21` | `I4_QVol_Adaptive_ACI` | 76.72% | 91.93% | 23.50% | 37.60% | 88.51% | `77.05% / 90.75%` | 85.81% | 95.47% |
| `21` | `I5_TailAware_CQR` | 76.09% | **92.52%** | 22.33% | 38.69% | 87.57% | `74.84% / 91.03%` | 76.94% | 98.52% |

---

## 2. Diagnostic Insights on Interval Calibration Gaps (`Why G4 Failed Pre-Committed Bounds`)

1. **Hierarchical Shrinkage (`I3_QVol_HierShrink_Conformal`) Fixed Company Dispersion cleanly at `5d`:**
   - Blending each equity's strictly causal trailing non-overlapping residuals (`n / (n + 15)`) into the regime prior lifted `Min_Company_95%` at `5d` from `87.30%` -> **`91.98%` (beating `M1`'s `91.14%`!)** and tightened `Max_Company_95%` (`94.57%`), while shrinking `W95` by `10.3%` (`18.95%` vs `M1 21.12%`).
   - However, it hit `PICP_95 = 93.41%` — missing `G4`'s pre-committed `[93.50%, 96.50%]` tolerance by `0.09%` (`I4_ACI` hit `93.38%`), whereas un-shrunk `I1`/`I5` reached `93.81%–94.14%` yet left tail companies at `85.80%–87.55%` (`< 88.0%`).
2. **Honest `21d` Under-Coverage Above `93%`:**
   - None of the 6 methods (including production `I0_M1_Baseline` at `92.16%`) reached `93.5%` empirical `21d` coverage across `2017–2022` (`Min_Fold_95 = 87.57%–89.89%` during March 2020 COVID gap jumps). Notice **`I1_QVol_PooledConformal` beat `M1` on coverage (`92.28%` vs `92.16%`) at `21.0%` narrower average width (`36.53%` vs `46.26%`)**, demonstrating cleaner uncertainty scaling despite multi-week jump tails.
