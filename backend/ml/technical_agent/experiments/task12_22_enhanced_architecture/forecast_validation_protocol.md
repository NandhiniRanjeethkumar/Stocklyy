# Forecast Validation Protocol (Update 2 — Phase E Research Design)

> [!CAUTION]
> **Permanent `TEST` Isolation:** In strict compliance with Task 12.10–12.14 governance, `PURGE_2` (`2022-06-27`..`2022-07-01`) and `TEST` (`2022-07-04`..`2023-12-29`) are **PERMANENTLY CLOSED**. Zero `TEST` rows or metrics may be inspected, scored, or cited during Phase E forecasting research or validation.

---

## 1. Approved Chronological Walk-Forward Design

All forecasting validation runs inside the approved Task 12.13 development & validation boundaries (`2014-01-02`..`2022-06-24`, documented in [final_walk_forward_protocol.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_13_final_protocol_lock/final_walk_forward_protocol.csv)):

| Validation Fold | Training Origin Span | Horizon Purge Rule | Validation Span (`<= 2022-06-24`) | Min Training Bars |
| :--- | :--- | :--- | :--- | :---: |
| **WF-Fold 1** | `2014-01-02`..`2017-07-07` (`856` dates) | Skip `h` sessions (`t_origin + h <= val_start` or causal expanding-window re-estimation strictly using `<= t_origin`) | `2017-07-17`..`2019-04-08` | `>= 252` |
| **WF-Fold 2** | `2014-01-02`..`2019-04-08` (`1,286` dates) | Strict causal expanding origin with `h`-session purge | `2019-04-16`..`2020-12-31` *(covers 2020 volatility shock)* | `>= 252` |
| **WF-Fold 3 (Official VAL)** | `2014-01-02`..`2020-12-31` (`1,712` dates) | Strict causal expanding origin with `h`-session purge | `2021-01-08`..`2022-06-24` | `>= 252` |

### Strict Leakage & Rolling-Origin Execution Rules
1. **Zero Random Shuffling:** Chronological ordering only; future dates never enter parameter fitting, normalization, or interval scaling.
2. **Independent Horizon Scoring:** Evaluate **`1w` ($h = 5$ sessions)** and **`1m` ($h = 21$ sessions)** **independently** (never interpolate 21-day errors from 5-day fits without scoring true 21-step targets $P_{t+21}$).
3. **Expanding-Origin Evaluation Within Each Validation Fold:**
   - For origin date $t$ inside a validation fold (evaluated on non-overlapping origins spaced every `5` sessions for `h=5` and every `21` sessions for `h=21`, plus sensitivity check across overlapping daily origins):
   - Model parameters ($\hat{\mu}$, $\hat{\sigma}$, ETS $\alpha, \beta, \phi$, conformal quantiles) are fit **strictly on adjusted closes $[t_0 \dots t]$**.
   - Target realized price $P_{t+h}$ must fall inside the fold (`t+h <= fold_end_date`), guaranteeing **zero cross-fold or `TEST` boundary contamination**.

---

## 2. Evaluation Metrics & Justification

Because stock price scales vary by orders of magnitude (`₹150` vs `₹3,500`), **scale-free relative metrics** and **interval calibration metrics** are mandatory alongside raw currency errors:

| Metric | Mathematical Formula (at horizon $h$) | Purpose & Why Appropriate |
| :--- | :--- | :--- |
| **MAE** | $\frac{1}{N}\sum_{i=1}^N |P_{i,t+h} - \hat{P}_{i,t+h}|$ | Interpretable average error in native currency (`INR`/`USD`) per stock; robust to single-session outlier spikes. |
| **RMSE** | $\sqrt{\frac{1}{N}\sum_{i=1}^N (P_{i,t+h} - \hat{P}_{i,t+h})^2}$ | Penalizes large forecast misses (critical during earnings gaps or high-volatility reversals). |
| **MASE** *(Primary Point Metric)* | $\frac{\text{MAE}_{\text{model}, h}}{\text{MAE}_{\text{Naive}(B0), h}}$ *(or standard in-sample naive denominator)* | **Scale-free cross-stock pooling:** `< 1.0` proves point accuracy beats Naive Persistence; `>= 1.0` exposes zero point-prediction edge honestly. |
| **PICP (`80%` / `95%` Coverage)** | $\frac{1}{N}\sum_{i=1}^N \mathbf{1}(L_{i,t+h} \le P_{i,t+h} \le U_{i,t+h})$ | **Primary Uncertainty Metric:** Verifies whether stated `80%` / `95%` intervals actually contain realized future prices near `0.80` / `0.95` across calm and volatile folds. |
| **Mean Winkler / Interval Width** | $\text{Mean}\!\left(\frac{U - L}{P_t}\right)$ & Winkler score | Prevents artificially trivial `100%` coverage via absurdly wide bands (`+/- 80%`). |
| **Directional Accuracy** *(Secondary)* | $\frac{1}{N}\sum \mathbf{1}(\text{sign}(\hat{P}_{t+h} - P_t) = \text{sign}(P_{t+h} - P_t))$ | Intuitive user indicator, **strictly secondary**: random-walk equity drifts often yield `~50–55%`, which does not prove actionable skill unless paired with `MASE < 1.0`. |

---

## 3. Method Qualification & Live-Data Constraints

To promote any candidate method from **Phase E** to **Phase F production**, it must report and pass:
1. **Minimum Evaluation Coverage:** Scored across all 10 approved development panel stocks (`RELIANCE.NS`, `TCS.NS`, `INFY.NS`, etc.) across `WF-Fold 1..3` (`N >= 250` non-overlapping origins for `1w`, `N >= 60` for `1m`).
2. **Interval Validity Gate:** `80%` prediction intervals must achieve empirical coverage between `72%` and `88%` across `WF-Fold 1..3` without exceeding a degenerate `>= 3x` width penalty vs `M1` Drift baseline.
3. **Stability Check Across Volatility Regimes:** Partition validation origins by `Vol_20D` / `Vol_60D` quartiles (specifically checking `WF-Fold 2` 2020 high-volatility vs `WF-Fold 3` calmer market) so intervals widen appropriately under stress instead of suffering regime collapse (Task 12.11).
4. **Live On-Demand Validation (Runtime Provenance):** Whenever live `/api/technical/forecast` runs on a user-requested ticker (`2y` lookback `~495` bars), compute **trailing in-window walk-forward evaluation metrics** strictly within the fetched history (with zero future leakage) alongside the offline Phase E benchmark summary so users see **real sample counts (`validation_sample_count`)**, **MAE/RMSE/MASE**, and **empirical coverage** for the exact ticker requested.

> [!NOTE]
> **If Valid Evaluation Cannot Run:** If a newly listed ticker has `< 126` trading sessions (for `1w`) or `< 252` sessions (for `1m`), return `forecast_status: "INSUFFICIENT_HISTORY"` cleanly and refuse to emit fabricated metrics or accuracy numbers.
