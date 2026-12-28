# Technical Analysis Backend & API Enhancements Plan (Phases A & B)

**Baseline Files:**
- Engine: [backend/ml/technical_agent/core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) `[EXISTING VERIFIED]`
- Service: [backend/app/services/technical_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/technical_agent_service.py) `[EXISTING VERIFIED]`
- Schemas: [backend/app/schemas/technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/technical.py) `[EXISTING VERIFIED]`
- Router: [backend/app/routers/technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py) `[EXISTING VERIFIED]`

**Compatibility Guarantee:** Every existing field (`success`, `agent_name`, `analysis_mode`, `disclaimer`, `metadata`, `latest_market_values`, `indicators` 18 keys, `indicator_availability`, `error_code`, `error`) remains intact and backward-compatible. All new structures below are **additive**.

---

## 1. Formula Consistency & Volatility Extensions (`REQ-02`..`REQ-06`)

| Indicator | Current State `[VERIFIED]` | Planned Addition / Parity Fix (`Phase A`) |
| :--- | :--- | :--- |
| **`SMA`** | `SMA(20)`, `SMA(50)`, `SMA(200)` via `compute_sma_series` (`core.py:239`) | Preserve exact backend math; add `series.sma_20`, `sma_50`, `sma_200` when `include_series=True`. Frontend stops clamping `<20` bars & removes unadjusted `/stocks/history` divergence on Technical page. |
| **`EMA`** | `EMA(12)`, `EMA(26)`, `EMA(50)` via `compute_ema_series` (`core.py:250`) | Keep canonical `12/26/50` (`SMA`-seeded, $k=2/(N+1)$) on backend + series arrays; update UI controls/legends cleanly from `EMA(20)` legacy shortcut on `TechnicalAnalysis.jsx`. |
| **`RSI(14)`** | Wilder `RSI(14)` (`core.py:272`, min `15` bars, `flat=50.0`) | Preserve canonical `core.py` formula; deprecate/fix client-side `Markets.jsx` flat-series `100` bug & `1mo` shrinking to `RSI(11)` so UI reflects honest warm-up. |
| **`MACD(12,26,9)`** | `EMA(12)-EMA(26)`, Signal `EMA(9)` (`min 34` bars, `core.py:309`) | Preserve canonical `core.py` formula and expose full series arrays cleanly; emit explicit `None` during warm-up rather than altering `(12,26,9)` parameters. |
| **Historical Volatility (`REQ-06`)** | `volatility_20` (daily 20d return std `ddof=1`, unannualized), `atr_14`, `bollinger_20_2` | Add:<br>1. `volatility_20_annualized = volatility_20 * sqrt(252)` (`252` trading days/yr convention, min `21` bars)<br>2. `volatility_60` & `volatility_60_annualized = volatility_60 * sqrt(252)` (min `61` bars)<br>3. `atr_pct_14 = atr_14 / close` (min `15` bars)<br>4. `bollinger_width = (upper - lower) / middle` & `bollinger_pct_b = (close - lower) / (upper - lower)`<br>5. Descriptive `volatility_assessment` (`Low` / `Normal` / `Elevated` / `High` relative to historical rolling quantile or 60d baseline, purely descriptive). |

---

## 2. Historical Trend Analysis Rule Specification (`REQ-01`)

Pure deterministic classifier added inside `core.py` (`classify_historical_trend(...)`) using **latest valid indicators + 5-bar / 20-bar slopes**, yielding strictly one of three labels:
- **`Upward trend`**
- **`Downward trend`**
- **`Mixed signals`**

### Deterministic Scoring Rules (Transparent & Reproducible)
Evaluate available non-null signals across 4 independent dimensions (`unavailable` indicators are excluded from voting and logged in `missing_signals[]`, never treated as zero):
1. **Medium-Term Price & SMA Structure (`sma_alignment`):**
   - Bullish (`+1`): `close > sma_20 > sma_50` (and `close > sma_200` if `sma_200` available, else `close > sma_50`).
   - Bearish (`-1`): `close < sma_20 < sma_50` (and `close < sma_200` if available).
   - Otherwise Mixed (`0`): price straddles SMAs or SMAs cross/diverge.
2. **Short/Medium EMA Alignment (`ema_alignment`):**
   - Bullish (`+1`): `ema_12 > ema_26` and (`ema_50 is None` or `ema_26 >= ema_50`).
   - Bearish (`-1`): `ema_12 < ema_26` and (`ema_50 is None` or `ema_26 <= ema_50`).
   - Otherwise Mixed (`0`).
3. **MACD Momentum State (`macd_state`):**
   - Bullish (`+1`): `macd > macd_signal` AND (`macd > 0` or `macd_histogram > 0`).
   - Bearish (`-1`): `macd < macd_signal` AND (`macd < 0` or `macd_histogram < 0`).
   - Otherwise Mixed (`0`): cross/zero-line divergence (e.g., `macd < 0` while `macd_histogram > 0`).
4. **RSI Regime & Recent Trend (`rsi_and_return_20d`):**
   - Bullish (`+1`): `rsi_14 >= 55.0` and (`return_20d is None` or `return_20d > 0`).
   - Bearish (`-1`): `rsi_14 <= 45.0` and (`return_20d is None` or `return_20d < 0`).
   - Otherwise Mixed (`0`): neutral band (`45 < rsi_14 < 55`) or conflicting momentum/return.

**Classification Decision Table:**
- If `available_votes >= 3` AND **zero** bearish votes AND `>= 3` bullish votes (i.e., strong multi-indicator alignment with no opposing signal) -> **`Upward trend`**.
- If `available_votes >= 3` AND **zero** bullish votes AND `>= 3` bearish votes -> **`Downward trend`**.
- In **every other case** (including opposing bullish & bearish votes, neutral band `0` majority, or `< 3` available votes) -> **`Mixed signals`**.

**Generated Explanation Output (`trend_analysis`):**
- `classification`: `"Upward trend"` | `"Downward trend"` | `"Mixed signals"`
- `summary_explanation`: Plain-English descriptive sentence summarizing exact values observed (e.g., *"Historical indicators reflect an upward trend: Close (₹1,369.10) stands above SMA-20 (₹1,348.78), SMA-50 (₹1,258.44), and SMA-200 (₹1,318.97), while EMA-12 exceeds EMA-26 and RSI-14 (62.65) reflects positive momentum. These measurements describe past price behavior and are not a guarantee of future returns."*)
- `supporting_signals[]`, `conflicting_signals[]`, `unavailable_signals[]`

---

## 3. Predefined Technical Conditions Catalog (`REQ-08`)

Every condition is evaluated deterministically by `evaluate_technical_conditions(...)` in `core.py` and returned as `technical_conditions: List[TechnicalConditionItem]` with `condition_id`, `name`, `category`, `status` (`TRIGGERED` | `NOT_TRIGGERED` | `UNAVAILABLE`), `signal_state` (e.g. `ABOVE_SMA_200`, `GOLDEN_CROSS`, `OVERBOUGHT`), `observed_values`, `rule_expression`, `explanation`, and `detected_at` (latest bar date + analysis UTC timestamp):

| Condition ID | Name | Exact Rule / Calculation | Required Data | Test Coverage Target |
| :--- | :--- | :--- | :--- | :--- |
| `COND_PRICE_VS_MA` | Price Relative to Key Moving Averages | Compare `close` vs `sma_20`, `sma_50`, `sma_200` (reports count above/below and `%` distance from `sma_50`/`sma_200`). | `close`, `sma_20` (`20+`), `sma_50` (`50+`), `sma_200` (`200+`) | Assert all-above, all-below, and partial-warmup (`sma_200=None`). |
| `COND_GOLDEN_CROSS` | Golden Cross (`SMA 50` vs `SMA 200`) | Triggered if `sma_50[t] > sma_200[t]` and (`sma_50[t-1] <= sma_200[t-1]` **or** reports active `SMA50_ABOVE_SMA200` crossover recency within `5` sessions). | `>= 201` valid closes | Synthetic crossover test verifying exact bar detection & `< 201` -> `UNAVAILABLE`. |
| `COND_DEATH_CROSS` | Death Cross (`SMA 50` vs `SMA 200`) | Triggered if `sma_50[t] < sma_200[t]` and reports exact crossover date if crossed within lookback, else active `SMA50_BELOW_SMA200`. | `>= 201` valid closes | Synthetic downward cross test & unavailability below `201` bars. |
| `COND_MACD_SIGNAL_CROSS` | MACD Signal-Line Crossover | Checks `macd[t] > macd_signal[t]` vs `macd[t-1] <= macd_signal[t-1]` (Bullish Cross) or reverse (Bearish Cross), plus active spread direction. | `>= 35` valid closes | Synthetic cross test + `< 35` bars -> `UNAVAILABLE`. |
| `COND_MACD_ZERO_CROSS` | MACD Zero-Line Crossover | Checks `macd[t] > 0` vs `macd[t-1] <= 0` (Cross Above Zero) or reverse (Cross Below Zero), plus current positive/negative sign. | `>= 27` valid closes | Synthetic zero-line cross test. |
| `COND_RSI_ZONE` | RSI Momentum Zone | `rsi_14 >= 70.0` -> `OVERBOUGHT`; `rsi_14 <= 30.0` -> `OVERSOLD`; `30.0 < rsi_14 < 70.0` -> `NEUTRAL_RANGE` (flat series `50.0` -> `NEUTRAL_RANGE`). | `>= 15` valid closes | Boundary checks at `29.9`, `30.0`, `50.0`, `70.0`, `70.1`. |
| `COND_BOLLINGER_POSITION` | Bollinger Band Position & Squeeze | `close > bollinger_upper` (`ABOVE_UPPER_BAND`); `close < bollinger_lower` (`BELOW_LOWER_BAND`); else `WITHIN_BANDS`. Also flags narrow band squeeze if `bollinger_width` in bottom 15th percentile of trailing window (`>= 60` bars). | `>= 20` valid closes (band position); `>= 60` (squeeze quantile) | Assert breakout above upper, breakdown below lower, and flat-band `width=0`. |
| `COND_VOLATILITY_REGIME` | Historical Volatility Regime | Compares `volatility_20_annualized` against `volatility_60_annualized`: ratio `>= 1.35` (`ELEVATED_VOLATILITY`), `<= 0.70` (`LOW_VOLATILITY`), else `NORMAL_VOLATILITY` (or absolute threshold fallback if `21..60` bars). | `>= 21` valid closes (`61+` preferred) | High-shock synthetic series vs low-variance series. |

---

## 4. `POST /api/technical/analyze` Additive Contract Enhancements (`Phase B`)

- **Request (`TechnicalAnalysisRequest`):**
  - Keep existing fields: `symbol`, `market`, `period` (`"1y" | "2y" | "5y"` + optionally `"3mo" | "6mo"` if aligned carefully with warm-up warning metadata, OR keep `"1y" | "2y" | "5y"` default `"2y"` for guaranteed `SMA200` warm-up while allowing UI slice filters `1mo/3mo/6mo/1y/2y/5y`!).
  - **Key Insight:** Always fetching `period="2y"` (or `5y`) on backend and adding `display_window: Optional[str]` + `include_series: bool = False` guarantees **`SMA(200)`, `RSI(14)`, `MACD(12,26,9)`, and `Vol_60D` NEVER shrink parameters**, even when the user zooms the frontend chart to `1mo` or `3mo`!
- **Response (`TechnicalAnalysisResponse` additive optional fields):**
  - `indicators`: add `volatility_20_annualized`, `volatility_60`, `volatility_60_annualized`, `atr_pct_14`, `bollinger_width`, `bollinger_pct_b`.
  - `trend_analysis: Optional[TrendAnalysisResult]`
  - `volatility_summary: Optional[VolatilitySummary]`
  - `technical_conditions: List[TechnicalConditionItem]`
  - `chart_series: Optional[List[TechnicalSeriesPoint]]` (populated **only** when `include_series=True` so lightweight callers avoid large payloads; contains `date`, `open`, `high`, `low`, `close`, `volume`, `sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50`, `rsi_14`, `macd`, `macd_signal`, `macd_histogram`, `bollinger_upper`, `bollinger_middle`, `bollinger_lower`, `atr_14`, `volatility_20`, `volatility_20_annualized`).
