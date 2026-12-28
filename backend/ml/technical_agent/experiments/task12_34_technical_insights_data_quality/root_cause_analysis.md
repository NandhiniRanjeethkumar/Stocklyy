# Task 12.34 — Root Cause Analysis: Contradictory & Unavailable Technical Insights

**Git Branch:** `Nandhini_R`  
**Selected Final Status:** `TASK 12.34 COMPLETED — TECHNICAL INSIGHTS VERIFIED` *(Live Chrome DevTools window blocked by missing host `DevToolsActivePort`; live API payloads + React component markup verified end-to-end.)*

---

## 1. Summary of Root Causes

End-to-end tracing of `RELIANCE.NS`, `TCS.NS`, and `INFY.NS` proved that **no historical data truncation occurred in the backend**. All three stocks fetched `496` valid bars (`period="2y"`) with `100%` of Technical Agent scalar indicators and conditions populated (`sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50`, `rsi_14`, `macd`, `macd_signal`, `macd_histogram`, `volatility_20`, `volatility_60`).

All three reported UI defects were caused by **exact contract key and enum mismatches** in [TechnicalInsightsCards.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/technical/TechnicalInsightsCards.jsx) relative to [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py):

1. **Volatility Status Contradiction (`deriveVolatilityInsight`):**
   - [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) sets `volatility_summary.volatility_regime` to `"LOW_VS_60D"`, `"NORMAL_VS_60D"`, `"ELEVATED_VS_60D"`, `"FLAT_ZERO_VOLATILITY"`, or `"UNAVAILABLE"`.
   - `TechnicalInsightsCards.jsx` previously checked only `"LOW"`, `"ELEVATED"` / `"HIGH"`, and `"NORMAL"`, causing every valid response to fall through to `"Volatility history unavailable."` while rendering the valid `vol.explanation` underneath.
2. **Moving Averages Card Always Unavailable (`deriveMovingAverageInsight`):**
   - [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) emits `condition_id`s **`"PRICE_VS_SMA_20"`**, **`"PRICE_VS_SMA_50"`**, and **`"PRICE_VS_SMA_200"`** (with underscores).
   - `TechnicalInsightsCards.jsx` previously queried `condMap.PRICE_VS_SMA50` and `condMap.PRICE_VS_SMA200` (missing underscores), producing `undefined` and always displaying `"Moving-average comparison unavailable. Insufficient bars for SMA 50 / SMA 200 comparison."`
3. **MACD Card Always Mislabelled Unavailable (`deriveMacdInsight`):**
   - [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) emits **`"MACD_SIGNAL_CROSSOVER"`** and **`"MACD_ZERO_CROSSOVER"`**.
   - `TechnicalInsightsCards.jsx` previously queried `condMap.MACD_VS_SIGNAL`, which was always `undefined`, causing it to return `"No clear momentum signal. MACD requires 34 trading sessions."` regardless of observation count.
4. **Momentum / RSI Condition Lookup (`deriveMomentumInsight`):**
   - [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py) emits **`"RSI_MOMENTUM_ZONE"`**, whereas `TechnicalInsightsCards.jsx` previously queried `condMap.RSI_STATE`.
