# Phase 3 & Phase 5 — Indicator Time-Series Consistency Verification

**Audit Goal:** Confirm zero duplicate indicator formulas, exact warm-up alignment, identical `auto_adjust=True` input source, and bit-for-bit equality between scalar `indicators` / `latest_market_values` and `chart_series[-1]`.

---

## 1. Formula Reuse Verification in [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py)

| Metric Family | Exact Array Computed Once in `run_technical_analysis` | Scalar Source (`indicators`) | Series Source (`chart_series`) | Divergence Possible? |
| :--- | :--- | :--- | :--- | :---: |
| **OHLCV** | `o, h, l, c, v` after `validate_and_prepare_ohlcv` | Latest element `[-1]` | `_finite` / float values per bar `t` | **None** |
| **SMA 20/50/200** | `compute_sma_series(c, N)` | `_clean_float(smaN[-1])` | `_finite_series_list(smaN)` | **None** |
| **EMA 12/26/50** | `compute_ema_series(c, N)` | `_clean_float(emaN[-1])` | `_finite_series_list(emaN)` | **None** |
| **RSI 14** | `compute_rsi_series(c, 14)` | `_clean_float(rsi14[-1])` | `_finite_series_list(rsi14)` | **None** |
| **MACD (12,26,9)** | `compute_macd_series(c, 12, 26, 9)` | `_clean_float(macd*[-1])` | `_finite_series_list(macd*)` | **None** |
| **Bollinger (20,2) & ATR 14** | `compute_bollinger_series`, `compute_atr_series` | `_clean_float(*[-1])` | `_finite_series_list(*)` | **None** |
| **Vol 20/60 & Ann.** | `compute_volatility_series(c, 20/60)` + `* ANNUALIZATION_FACTOR` | `annualize_volatility(clean_vol)` | `vol * ANNUALIZATION_FACTOR` (`sqrt(252)`) | **None** |
| **Returns (1D/5D/20D)** | `compute_trailing_return_series(c, h)` *(when `include_series=True`)* | `_clean_float(ret_arr[-1])` | `_finite_series_list(ret_arr)` | **None** |

---

## 2. Verified Warm-Up Null Boundaries (`test_core.py`)

Verified deterministically across `260` bars in `test_chart_series_generation_warmup_order_and_consistency`:
- `daily_return`: `index 0` is `null`, `index 1` finite.
- `return_5d`: `index 4` is `null`, `index 5` finite.
- `return_20d` & `volatility_20*`: `index 19` is `null`, `index 20` finite.
- `sma_20` & `bollinger_*`: `index 18` is `null`, `index 19` finite.
- `rsi_14` & `atr_14`: `index 13` is `null`, `index 14` finite.
- `macd`: `index 24` is `null`, `index 25` finite; `macd_signal` & `macd_histogram`: `index 32` is `null`, `index 33` finite.
- `sma_50` & `ema_50`: `index 48` is `null`, `index 49` finite.
- `volatility_60` & `volatility_60_annualized`: `index 59` is `null`, `index 60` finite.
- `sma_200`: `index 198` is `null`, `index 199` finite.

Every `chart_series[-1]` field matched `indicators` & `latest_market_values` with **exact equality** in both unit (`test_core.py`) and service (`test_technical_agent_service.py`) suites.
