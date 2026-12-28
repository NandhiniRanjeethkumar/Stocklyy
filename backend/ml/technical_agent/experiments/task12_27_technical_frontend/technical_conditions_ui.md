# Task 12.27 — Technical Conditions & Volatility Regime UI Verification

**Component:** `frontend/src/components/technical/TechnicalConditionsTab.jsx`  
**Disclaimer Banner Enforcement:** Active across `Technical Overview`, `Technical Conditions`, and `Forecasting` tabs.

---

## 1. Historical Trend Classification Display

Consumes `analysis.trend_analysis`:
- Badge mapping via `getTrendBadgeClass(trend.classification)`:
  - `UPWARD` -> emerald badge (`upward`)
  - `DOWNWARD` -> crimson badge (`downward`)
  - `MIXED` -> amber badge (`mixed`)
  - `INSUFFICIENT_DATA` -> slate badge (`insufficient`)
- Displays verbatim backend `trend.explanation`, 3-column signal breakdown (`supporting_signals[]`, `conflicting_signals[]`, and `rules_evaluated` key/value pairs), `contributing_indicators[]`, and `unavailable_indicators[]`.

---

## 2. Historical Volatility & Dispersion Panel

Consumes `analysis.volatility_summary`:
- Displays `volatility_regime` badge + backend `explanation`.
- Renders a 6-card mini-metrics grid: `20D Daily Vol`, `20D Annualised`, `60D Daily Vol`, `60D Annualised`, `20D / 60D Ratio`, and `ATR (14) %`.
- Shows exact mathematical conventions supplied by backend (`return_definition`, `annualization_convention`, `regime_rule`).

---

## 3. Predefined Technical Conditions Matrix

Consumes `analysis.technical_conditions[]`:
- Header summary: `"Detected / Triggered: X of Y"`
- Each rule renders as an accessible `<article>` card displaying:
  - `relationship_type` tag, `condition_name`, semantic `state` badge (`getConditionStateClass`)
  - Non-predictive backend `explanation`
  - Detection flag (`Detected Event/State: Yes/No`) and warm-up bar coverage (`observed_bars / required_bars req`)
  - Formatted numeric `relevant_values` key/value pills (`ta-kv-chip`).

---

## 4. Historical-Only Language & Forecasting Guardrail

- Top banner explicitly states: `"Historical Measurement Only: All trend classifications, volatility regimes, and predefined technical conditions below are computed deterministically by the backend from historical market bars ... They describe observed market structure and are not future price predictions or buy/sell recommendations."`
- `ForecastingTab.jsx` displays `"PENDING WALK-FORWARD VALIDATION"` status Notice, explaining why Phase E/F evaluation is still pending and prohibiting any fabricated forecast values or legacy ML metrics.
