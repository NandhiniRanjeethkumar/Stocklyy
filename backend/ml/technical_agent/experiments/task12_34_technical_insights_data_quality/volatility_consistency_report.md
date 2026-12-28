# Task 12.34 — Volatility Status Consistency Report

**Single Source of Truth Function:** `deriveVolatilityInsight(vol, ind, avail)` in [technicalInsights.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/utils/technicalInsights.js)

---

## 1. Eliminated Contradiction

Previously, `RELIANCE.NS` (and every stock with valid 20D/60D volatility) received valid backend `volatility_regime` enums (`LOW_VS_60D`, `NORMAL_VS_60D`, `ELEVATED_VS_60D`, `FLAT_ZERO_VOLATILITY`), yet `TechnicalInsightsCards.jsx` checked only `"LOW"`, `"NORMAL"`, and `"ELEVATED"` / `"HIGH"`, causing every card to display `"Volatility history unavailable."` above valid `20-session` / `60-session` numbers.

## 2. Three-State Canonical Mapping Implemented

| Backend State (`volatility_summary` + `indicators`) | Card Status Pill | Card Headline | Displayed Values Strip | Unavailable Explanation |
| --- | --- | --- | --- | --- |
| `volatility_20` and `volatility_60` both valid | `Low vs 60D` / `Normal vs 60D` / `Elevated vs 60D` / `Flat (0.00%)` | Matches actual regime (`subdued` / `normal` / `elevated` / `flat`) | `20D: X% daily (Y% ann.) · 60D: A% daily (B% ann.) · Ratio: Rx` | None (`vol.explanation` verbatim) |
| `volatility_20` valid, `volatility_60` `null` (`21 <= N < 61`) | `20D Only` | `Short-term volatility available; 60D baseline unavailable.` | `20D: X% daily (Y% ann.) · 60D: Requires >= 61 sessions` | Exact 60D >= 61 session requirement |
| Both `volatility_20` and `volatility_60` `null` (`N < 21`) | `Unavailable` | `Volatility history unavailable.` | None (`null`, no stale or zero numbers) | Exact backend `avail.volatility_20.reason` / `vol.explanation` |

Verified across all four valid regimes and the missing-metrics case in [technicalInsights.test.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/utils/technicalInsights.test.js).
