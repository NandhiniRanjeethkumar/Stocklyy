# Historical Volatility Formula & Regime Specification

**Implementation Location:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) (`TRADING_SESSIONS_PER_YEAR = 252`, `ANNUALIZATION_FACTOR = sqrt(252)`)

---

## 1. Consistent Return Definition & Formulas

All realized volatility metrics in `core.py` share one identical daily return definition:
$$r_t = \frac{\text{Close}_t}{\text{Close}_{t-1}} - 1.0$$

| Metric Key | Exact Formula | Min Required Bars | Flat Zero-Change Value | Warm-Up / NaN Handling |
| :--- | :--- | :---: | :---: | :--- |
| **`volatility_20`** | Sample standard deviation (`ddof=1`) of $r_t$ over trailing `20` sessions (`rolling(20).std(ddof=1)`) | `21` | `0.0` | Returns `None` (`available=False`) if `< 21` bars; rejects input `NaN`/`Inf` at OHLCV validation. |
| **`volatility_20_annualized`** | $\text{volatility\_20} \times \sqrt{252}$ | `21` | `0.0` | Returns `None` if `volatility_20` is `None` or non-finite (`annualize_volatility`). |
| **`volatility_60`** | Sample standard deviation (`ddof=1`) of $r_t$ over trailing `60` sessions (`rolling(60).std(ddof=1)`) | `61` | `0.0` | Returns `None` (`available=False`) when history `< 61` bars (e.g., 40–60 bar partial warm-up). |
| **`volatility_60_annualized`** | $\text{volatility\_60} \times \sqrt{252}$ | `61` | `0.0` | Returns `None` if `volatility_60` is `None` or non-finite. |
| **`atr_14`** *(existing)* | Wilder SMA-seeded smoothed True Range ($\alpha = 1/14$) | `15` | `0.0` | Returns `None` if `< 15` bars. |
| **`atr_pct_14`** | $\text{atr\_14} / \text{Close}_t$ | `15` | `0.0` | Returns `None` if `atr_14` is `None` or `close <= 0`. |

---

## 2. Documented Volatility Regime Rule (`build_volatility_summary`)

Rather than inventing arbitrary unvalidated absolute `%` cutoffs across different market caps and exchanges, `volatility_summary.volatility_regime` is computed **strictly by comparing trailing 20-session volatility against the stock's own trailing 60-session baseline** (requires `>= 61` bars and both finite):

- **`UNAVAILABLE`**: `observation_count < 61` or either `volatility_20` / `volatility_60` is `None`.
- **`FLAT_ZERO_VOLATILITY`**: `volatility_20 == 0.0` and `volatility_60 == 0.0`.
- Let $\text{ratio} = \frac{\text{volatility\_20}}{\text{volatility\_60}}$ (when `volatility_60 > 0`):
  - `ratio >= 1.35` -> **`ELEVATED_VS_60D`**
  - `ratio <= 0.70` -> **`LOW_VS_60D`**
  - `0.70 < ratio < 1.35` -> **`NORMAL_VS_60D`**

### Explicit Limitations
1. Backward-looking trailing relative dispersion does **not** forecast upcoming volatility spikes or earnings gaps.
2. Uses simple daily close-to-close percentage returns (consistent with existing `volatility_20` in `core.py`) and standard `252` trading days/year scaling; intraday range dispersion is captured separately via `atr_14` and `atr_pct_14`.
3. Does not establish causality against future returns.
