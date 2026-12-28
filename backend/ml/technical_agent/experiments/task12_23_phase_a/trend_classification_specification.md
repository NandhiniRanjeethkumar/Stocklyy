# Historical Trend Classification Specification (`classify_historical_trend`)

**Implementation Location:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) (`MIN_BARS_FOR_TREND_CLASSIFICATION = 34`)

---

## 1. Classification Vocabulary & Sufficiency Rule

Allowed outputs for `trend_analysis.classification`:
- `UPWARD`
- `DOWNWARD`
- `MIXED`
- `INSUFFICIENT_DATA` *(never forces a trend classification when history `< 34` sessions or `< 3` indicator groups are evaluable)*

---

## 2. Four Evaluated Signal Groups

| Group Key | Indicators Required | `UPWARD` Rule | `DOWNWARD` Rule | `MIXED` Rule | `UNAVAILABLE` Condition |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`price_vs_sma`** | `close` (`>0`) + available SMAs among `sma_20`, `sma_50`, `sma_200` | `close > sma_k` for all available SMAs **and** monotonic upward stacking (`sma_20 > sma_50 > sma_200` across available pairs) | `close < sma_k` for all available SMAs **and** monotonic downward stacking (`sma_20 < sma_50 < sma_200` across available pairs) | Price straddles SMAs or SMAs cross/diverge | `close` invalid or `sma_20` is `None` |
| **`ema_structure`** | `ema_12`, `ema_26` *(uses `ema_50` when available)* | `ema_12 > ema_26` and (`ema_50 is None` or `ema_26 > ema_50`) | `ema_12 < ema_26` and (`ema_50 is None` or `ema_26 < ema_50`) | Partial EMA divergence or equality | `ema_12 is None` or `ema_26 is None` |
| **`macd_momentum`** | `macd`, `macd_signal` | `macd > macd_signal` and `macd > 0.0` | `macd < macd_signal` and `macd < 0.0` | Opposing zero-line sign vs signal-line position | `macd is None` or `macd_signal is None` |
| **`rsi_and_returns`** | `rsi_14`, `return_20d` | `rsi_14 >= 55.0` and `return_20d > 0.0` | `rsi_14 <= 45.0` and `return_20d < 0.0` | Neutral `RSI` (`45 < rsi_14 < 55`), zero return, or RSI vs 20d return divergence | `rsi_14 is None` or `return_20d is None` |

---

## 3. Aggregation & Explanation Rules

Let `valid_votes` be the list of non-`UNAVAILABLE` groups (`0..4` items), `up_votes = count("UPWARD")`, `down_votes = count("DOWNWARD")`:

1. **Insufficient Data Guard:** If `observation_count < 34` OR `len(valid_votes) < 3`, return **`INSUFFICIENT_DATA`** without forcing a directional trend.
2. **`UPWARD`:** `up_votes >= 3` **AND** `down_votes == 0` (allows at most `1` neutral/mixed group provided zero groups show downward alignment).
3. **`DOWNWARD`:** `down_votes >= 3` **AND** `up_votes == 0`.
4. **`MIXED`:** All remaining cases (any opposing upward/downward groups, neutral majority, or `< 3` aligned groups). If both `up_votes > 0` and `down_votes > 0`, conflicting observations are surfaced explicitly in `conflicting_signals[]`.

Every explanation appends explicit non-predictive framing (*"This describes historical market alignment only and is not a future price prediction"*).
