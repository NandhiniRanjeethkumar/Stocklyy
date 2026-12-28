# Predefined Technical Conditions Specification (`evaluate_predefined_conditions`)

**Implementation Location:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) (`10` deterministic non-ML conditions).

Every condition object returns: `condition_id`, `condition_name`, `detected` (`bool`), `state` (`str`), `relationship_type`, `relevant_values` (`dict`), `explanation` (`str`), `data_available` (`bool`), `required_bars` (`int`), `observed_bars` (`int`), and `availability_reason` (`Optional[str]`).

---

## Predefined Condition Catalog

| # | Condition ID | Relationship Type | Required Bars | `detected = True` Exact Condition | State Discrimination & Missing-Data Handling |
| :---: | :--- | :--- | :---: | :--- | :--- |
| **1** | `PRICE_VS_SMA_20` | `STATE_RELATIONSHIP` | `20` | `close != sma_20` (`ABOVE_SMA_20` or `BELOW_SMA_20`) | `AT_SMA_20` -> `detected=False`; `< 20` bars -> `UNAVAILABLE` (`data_available=False`) |
| **2** | `PRICE_VS_SMA_50` | `STATE_RELATIONSHIP` | `50` | `close != sma_50` (`ABOVE_SMA_50` or `BELOW_SMA_50`) | `AT_SMA_50` -> `detected=False`; `< 50` bars -> `UNAVAILABLE` |
| **3** | `PRICE_VS_SMA_200` | `STATE_RELATIONSHIP` | `200` | `close != sma_200` (`ABOVE_SMA_200` or `BELOW_SMA_200`) | `AT_SMA_200` -> `detected=False`; `< 200` bars -> `UNAVAILABLE` |
| **4** | `GOLDEN_CROSS` | `CROSSOVER_EVENT` | `201` | Consecutive-bar crossover: `sma_50[-2] <= sma_200[-2]` AND `sma_50[-1] > sma_200[-1]` (`GOLDEN_CROSS_EVENT`) | Explicitly distinguishes ongoing state (`STATE_SMA50_ABOVE_SMA200` / `STATE_SMA50_BELOW_SMA200` with `detected=False`) from an actual bar-to-bar crossover event; `< 201` -> `UNAVAILABLE` |
| **5** | `DEATH_CROSS` | `CROSSOVER_EVENT` | `201` | Consecutive-bar crossover: `sma_50[-2] >= sma_200[-2]` AND `sma_50[-1] < sma_200[-1]` (`DEATH_CROSS_EVENT`) | Explicitly distinguishes ongoing state (`STATE_SMA50_BELOW_SMA200` with `detected=False`) from crossover event; `< 201` -> `UNAVAILABLE` |
| **6** | `MACD_SIGNAL_CROSSOVER` | `CROSSOVER_EVENT` | `35` | `macd[-2] <= signal[-2] and macd[-1] > signal[-1]` (`BULLISH_SIGNAL_CROSSOVER_EVENT`) **OR** reverse (`BEARISH_SIGNAL_CROSSOVER_EVENT`) | Ongoing state (`STATE_MACD_ABOVE_SIGNAL` / `STATE_MACD_BELOW_SIGNAL`) keeps `detected=False`; `< 35` bars -> `UNAVAILABLE` |
| **7** | `MACD_ZERO_CROSSOVER` | `CROSSOVER_EVENT` | `27` | `macd[-2] <= 0 and macd[-1] > 0` (`POSITIVE_ZERO_CROSSOVER_EVENT`) **OR** reverse (`NEGATIVE_ZERO_CROSSOVER_EVENT`) | Ongoing state (`STATE_MACD_POSITIVE` / `STATE_MACD_NEGATIVE`) keeps `detected=False`; `< 27` bars -> `UNAVAILABLE` |
| **8** | `RSI_MOMENTUM_ZONE` | `THRESHOLD_ZONE` | `15` | `rsi_14 >= 70.0` (`OVERBOUGHT`) or `rsi_14 <= 30.0` (`OVERSOLD`) | Neutral `30.0 < rsi_14 < 70.0` (including flat `50.0`) reports `state="NEUTRAL"`, `detected=False`; `< 15` bars -> `UNAVAILABLE` |
| **9** | `BOLLINGER_BAND_POSITION` | `THRESHOLD_ZONE` | `20` | `close > bollinger_upper` (`ABOVE_UPPER_BAND`) or `close < bollinger_lower` (`BELOW_LOWER_BAND`) | Inside bands reports `WITHIN_BANDS`, `detected=False` alongside `pct_b`; `< 20` bars -> `UNAVAILABLE` |
| **10** | `VOLATILITY_REGIME_20D_VS_60D` | `REGIME_CONDITION` | `61` | Validated relative ratio rule: `vol_20 / vol_60 >= 1.35` (`ELEVATED_VS_60D`) or `<= 0.70` (`LOW_VS_60D`) | `NORMAL_VS_60D` & `FLAT_ZERO_VOLATILITY` report `detected=False`; `< 61` bars -> `UNAVAILABLE` |

*(Zero buy/sell recommendations or outcome guarantees appear in any rule or explanation.)*
