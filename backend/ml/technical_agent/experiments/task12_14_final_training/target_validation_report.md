# Task 12.14 — Target Construction & Verification Report

**Status:** `TARGETS VERIFIED AGAINST TASK 12.12 & TASK 12.13 SPECIFICATIONS (ZERO TEST ACCESS)`

## 1. Implementation Details
- `Forward_Return_5D`: Computed per `Symbol` chronologically on `adjusted_stock_data.csv` (`Date <= 2022-07-01`) prior to master-calendar alignment.
- `C3_Vol60D_k0.50`: $\theta^{(C3)}_{i,t} = 0.50 \times \text{Vol\_60D}_{i,t} \times \sqrt{5}$, where `Vol_60D` uses `rolling(60, min_periods=60).std(ddof=1)` seeded continuously from `2013-01-01`.
- `C7_Fixed_1.5pct`: $\theta^{(C7)}_{i,t} = 0.015$.
- Boundary equality rule: Exact inclusive `NEUTRAL(1)` whenever $-\theta \le R^{(5D)}_{i,t} \le +\theta$.
- `C4_Vol126D_k0.50` excluded from tournament per Task 12.13 lock.

## 2. Exact Class Balance Verification (TRAIN & Official VAL vs. Task 12.12)

| Target ID | Slice | Samples | DOWN (%) | NEUTRAL (%) | UP (%) | Task 12.12 Match |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| `C3_Vol60D_k0.50` | TRAIN | 17120 | 24.60% | 43.61% | 31.79% | EXACT |
| `C3_Vol60D_k0.50` | WF-Fold 1 [Val] | 4250 | 24.05% | 43.76% | 32.19% | EXACT |
| `C3_Vol60D_k0.50` | WF-Fold 2 [Val] | 4210 | 26.08% | 44.96% | 28.95% | EXACT |
| `C3_Vol60D_k0.50` | VAL | 3620 | 26.66% | 41.38% | 31.96% | EXACT |
| `C7_Fixed_1.5pct` | TRAIN | 17120 | 27.28% | 38.13% | 34.59% | EXACT |
| `C7_Fixed_1.5pct` | WF-Fold 1 [Val] | 4250 | 25.48% | 41.36% | 33.15% | EXACT |
| `C7_Fixed_1.5pct` | WF-Fold 2 [Val] | 4210 | 31.52% | 33.73% | 34.75% | EXACT |
| `C7_Fixed_1.5pct` | VAL | 3620 | 29.28% | 36.19% | 34.53% | EXACT |