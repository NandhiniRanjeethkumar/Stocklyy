# Final Target Specification (Task 12.13 Proposed Protocol Lock)

**Evidence Basis:** Strictly `TRAIN` (`2014-01-02`..`2020-12-31`, `17,120` rows) and approved walk-forward validation slices (`WF-Fold 1..3 [Val]`, `Date <= 2022-06-24`) from Task 12.12. Zero `TEST` evidence was used.

---

## 1. Proposed Target Roles

| Target ID | Role in Experiment | Formula | Threshold Source | Task 12.12 Validation Evidence |
| :--- | :--- | :--- | :--- | :--- |
| **`C3_Vol60D_k0.50`** | **Primary Target** | $\theta^{(C3)}_{i,t} = 0.50 \times \text{Vol\_60D}_{i,t} \times \sqrt{5}$ | Causal 60-session trailing std of daily returns (`ddof=1`) | Balanced `NEUTRAL` (`43.61%` `TRAIN`, `41.38%` `VAL`), tightest macro WF stability (`3.58 pp` range across `WF1..3`), cuts `VAL` volatility-quartile bias by `55%` vs. `C0` (`22.93 pp` $\rightarrow$ `10.21 pp`), only `6.27%` label disagreement vs. `C0`. |
| **`C7_Fixed_1.5pct`** | **Secondary Co-Registered Target (Fixed-Hurdle Comparison)** | $\theta^{(C7)}_{i,t} = 0.015$ ($\pm 1.5\%$) | Fixed economic return hurdle (constant) | Zero threshold drift (`CV = 0.0%`), lowest `VAL` volatility-quartile spread (`5.97 pp`), clear economic meaning above round-trip equity transaction costs; wider `WF1..3` macro range (`7.64 pp`) across the 2020 shock. |
| **`C4_Vol126D_k0.50`** | **Documented Sensitivity Candidate Only (Not in Main Tournament)** | $\theta^{(C4)}_{i,t} = 0.50 \times \text{Vol\_126D}_{i,t} \times \sqrt{5}$ | Causal 126-session (~6M) trailing std | Retained in documentation for reference (`5.91 pp` `VAL` quartile spread, `44.94%`/`41.99%` `NEUTRAL`); excluded from main tournament to avoid multiple-testing inflation. |

---

## 2. Exact Mathematical Specifications

### 2.1 Five-Day Forward Return (Shared Across `C3` and `C7`)
Computed per `Symbol` chronologically on `processed/adjusted_stock_data.csv` prior to master-calendar alignment (identical to `construct_panel_dataset.py:98–99`):
$$R^{(5D)}_{i,t} = \frac{\text{Adj\_Close}_{i,t+5} - \text{Adj\_Close}_{i,t}}{\text{Adj\_Close}_{i,t}}$$

### 2.2 `Vol_60D` Input for `C3_Vol60D_k0.50`
Computed per `Symbol` chronologically on `adjusted_stock_data.csv` (seeded continuously by 2013 pre-sample sessions back to `2013-01-01` so zero 2014 warmup nulls occur):
$$r_{i,t} = \frac{\text{Adj\_Close}_{i,t} - \text{Adj\_Close}_{i,t-1}}{\text{Adj\_Close}_{i,t-1}}$$
$$\text{Vol\_60D}_{i,t} = \sqrt{\frac{1}{59} \sum_{k=0}^{59} \left(r_{i,t-k} - \bar{r}_{i, t-59..t}\right)^2} \quad (\text{pandas } \texttt{rolling(60, min\_periods=60).std()})$$
$$\theta^{(C3)}_{i,t} = 0.50 \times \text{Vol\_60D}_{i,t} \times \sqrt{5}$$

### 2.3 Target Class Definitions, Encodings & Boundary Equality Rules
For both `C3` ($\theta = \theta^{(C3)}_{i,t}$) and `C7` ($\theta = 0.015$):
- **UP (`2`):** $R^{(5D)}_{i,t} > \theta$ (strictly greater than $+\theta$)
- **DOWN (`0`):** $R^{(5D)}_{i,t} < -\theta$ (strictly less than $-\theta$)
- **NEUTRAL (`1`):** $-\theta \le R^{(5D)}_{i,t} \le \theta$ (**inclusive boundary equality**: exact equality $R^{(5D)}_{i,t} = +\theta$ or $R^{(5D)}_{i,t} = -\theta$ maps to `NEUTRAL`)

---

## 3. Historical Data, Sample Exclusions & Purge Rules

- **Required Historical Data:** `processed/adjusted_stock_data.csv` (uses 2013 pre-sample for `Vol_60D` warmup) aligned onto the `2,453`-date `^NSEI` master calendar via `task12_8_2_remediation/metadata.csv`. Zero `NaN` values occur across all `20,790` pre-test rows (`TRAIN` `17,120` + `PURGE_1` `50` + `VAL` `3,620`).
- **Sample Exclusions:**
  - `PURGE_1` (`2021-01-01`..`2021-01-07`, `5` dates / `50` rows) is excluded between `TRAIN` and `VAL`.
  - Every expanding walk-forward fold excludes `5` master trading sessions between `train_end_date` and `val_start_date`.
  - `PURGE_2` (`2022-06-27`..`2022-07-01`, `50` rows) and `TEST` (`2022-07-04`..`2023-12-29`, `3,690` rows) are **strictly excluded** from target selection, model selection, and validation evaluation.
- **Label Overlap & Purge Adequacy:** Both `C3` and `C7` retain a 5-trading-session forward horizon ($t+5$). An exact `5`-session purge buffer (`last_train_idx + 5 < first_val_idx`) guarantees zero forward-return interval overlap across all fold and split boundaries.
