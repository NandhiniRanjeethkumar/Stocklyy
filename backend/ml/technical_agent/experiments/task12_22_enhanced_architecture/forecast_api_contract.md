# Forecast API Contract & Mandatory Disclaimer Specification (Updates 2 & 3)

**Verification Status:** Every endpoint and field in this file is **`[PROPOSED NEW]`** unless explicitly marked **`[EXISTING VERIFIED PATTERN]`**. Zero source files or schemas were altered during Task 12.22.

---

## 1. Proposed Endpoint Inventory

| Method & URL | Status | Auth | Purpose |
| :--- | :--- | :--- | :--- |
| `POST /api/technical/forecast` | `[PROPOSED NEW]` | `Depends(get_current_user)` `[EXISTING]` | Validate ticker/market/horizon (`1w` / `1m`), fetch `auto_adjust=True` history (`yahoo_finance.py`), run Phase-E-approved forecaster, return historical series + forecast trajectory + uncertainty bands + evaluation metrics + mandatory disclaimer. |
| `GET /api/technical/forecast/{forecast_id}` | `[PROPOSED NEW]` *(Phase F optional)* | `Depends(get_current_user)` + ownership check | Retrieve a previously generated persisted forecast snapshot owned by `current_user` (for Research Report referencing & History replay). |
| `GET /api/technical/forecast/evaluation` | `[PROPOSED NEW]` | `Depends(get_current_user)` | Return documented Phase E offline walk-forward benchmark metadata (approved methods, horizon session counts, error metric definitions, known limitations). |

---

## 2. Request & Response Schemas (`backend/app/schemas/forecast.py`)

### 2.1 `TechnicalForecastRequest` `[PROPOSED NEW]`
- `symbol: str` (`min_length=1, max_length=25`, validated matching [TechnicalAnalysisRequest](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/technical.py#L16-L48)) `[EXISTING PATTERN]`
- `market: Optional[str]` (`NSE | BSE | NASDAQ | NYSE` or inferred from `.NS`/`.BO`) `[EXISTING PATTERN]`
- `horizon: Literal["1w", "1m"] = "1w"` (`1w` = `5` trading sessions, `1m` = `21` trading sessions; extensible only after Phase E validation)
- `history_window: Literal["6mo", "1y", "2y"] = "1y"` (controls how many trailing historical actual bars accompany the chart alongside the required `>= 126`/`252`-bar fit buffer)
- `confidence_level: Literal["80_95"] = "80_95"` (returns both `80%` inner and `95%` outer uncertainty intervals when supported by the approved method)

### 2.2 `TechnicalForecastResponse` `[PROPOSED NEW]`
Reuses existing metadata patterns (`TechnicalMetadata`, `sanitize_for_strict_json` strict `allow_nan=False`), while explicitly separating forecasting from deterministic technical measurement:

```json
{
  "success": true,
  "agent_name": "Technical Agent Forecasting Module",
  "analysis_mode": "statistical_forecasting_probabilistic",
  "forecast_status": "AVAILABLE",
  "mandatory_disclaimer": "Important: This forecast is based on historical stock market data and technical indicators. It is an estimate, not a guarantee of future performance. Actual market prices may differ significantly due to market conditions and other factors. Do not make investment decisions based solely on this forecast.",
  "metadata": {
    "symbol": "RELIANCE.NS",
    "company_name": "Reliance Industries Limited",
    "market": "NSE",
    "currency": "INR",
    "data_source": "Yahoo Finance (via yfinance)",
    "forecast_generated_at": "2026-12-02T13:30:00+00:00",
    "historical_data_cutoff": "2026-12-02",
    "freshness_status": "fresh",
    "observation_count": 495,
    "horizon_code": "1w",
    "horizon_trading_sessions": 5,
    "forecast_target_dates": ["2026-12-03", "2026-12-04", "2026-12-07", "2026-12-08", "2026-12-09"]
  },
  "method": {
    "method_id": "<PHASE_E_APPROVED_METHOD_ID>",
    "method_name": "<Human-readable name e.g. Shrunk Log-Return Drift + Conformal Fan>",
    "method_explanation": "<Deterministic summary of inputs, lookback, and interval construction>"
  },
  "historical_actuals": [
    {"date": "2026-11-26", "close": 1352.40}
  ],
  "forecast_points": [
    {
      "step": 1,
      "date": "2026-12-03",
      "point_estimate": 1371.15,
      "lower_80": 1338.20,
      "upper_80": 1404.90,
      "lower_95": 1320.85,
      "upper_95": 1423.40
    }
  ],
  "summary_projection": {
    "cutoff_close": 1369.10,
    "horizon_end_estimate": 1378.40,
    "expected_pct_change": 0.68,
    "interval_95_pct_range": [-3.52, 4.98]
  },
  "evaluation": {
    "evaluation_scope": "strict_chronological_rolling_origin_on_ticker_history",
    "validation_sample_count": 40,
    "mae": null,
    "rmse": null,
    "mase": null,
    "directional_accuracy": null,
    "coverage_80_pct": null,
    "coverage_95_pct": null,
    "baseline_comparison_note": "Populated from Phase E / live rolling-origin evaluation only — never fabricated."
  },
  "limitations": [
    "Unpredictable earnings announcements, macro shocks, and regulatory events are not captured by historical price series.",
    "Target dates exclude weekends but cannot account for unannounced exchange holiday changes."
  ],
  "error_code": null,
  "error": null
}
```

### 2.3 Validation & HTTP Error Contract
- `401 UNAUTHORIZED`: Missing/invalid JWT (`get_current_user` `[EXISTING]`).
- `422 UNPROCESSABLE ENTITY`: Malformed symbol, unsupported market, or unapproved horizon (`!= 1w, 1m`).
- `404 NOT_FOUND`: Ticker absent in Yahoo Finance (`EMPTY_DATASET` / `NOT_FOUND`).
- `400 INSUFFICIENT_HISTORY` / `STALE_DATA` / `INVALID_OHLC_ENVELOPE`: Less than `126` (`1w`) or `252` (`1m`) valid adjusted sessions, or `>= 5` missed weekdays. Returns `"forecast_status": "UNAVAILABLE"` with explicit explanation—**never returns guessed/flat fallback numbers as valid forecasts**.
- `502 PROVIDER_ERROR` / `TIMEOUT`: Yahoo Finance outage or TLS reset.
- `429 RATE_LIMITED`: Per-user burst guard exceeded (recommended `20` forecast calls / minute / user).

---

## 3. Update 3 — Mandatory Forecast Disclaimer Enforcement Contract

### Canonical Verbatim String (Backend Constant `MANDATORY_FORECAST_DISCLAIMER`)
> `"Important: This forecast is based on historical stock market data and technical indicators. It is an estimate, not a guarantee of future performance. Actual market prices may differ significantly due to market conditions and other factors. Do not make investment decisions based solely on this forecast."`

### Non-Negotiable Display & Report Placement Rules
1. **API Structural Guarantee:** `TechnicalForecastResponse.mandatory_disclaimer` is non-optional (`Field(...)` string matching the exact constant) even on serialized forecast snapshots.
2. **Chart Card Overlay / Caption (`ForecastChart.jsx`):** Rendered persistently inside the bottom frame of the forecast chart container (`>= 12px`, accessible contrast, zero collapse/accordion/tooltip hiding).
3. **Result Details Section (`ForecastPanel.jsx`):** Rendered prominently as a warning banner adjacent to Expected `% Change`, Interval Bounds, and Evaluation Metrics.
4. **Exported Files (Markdown / PDF / Print View / CSV):** Any export utility (`exportForecastReport` / future `/research/` PDF/Markdown compiler) MUST embed the disclaimer block verbatim immediately below the forecast table/chart summary before saving or printing.
5. **Multi-Agent Research Reports (`ResearchReport` integration):** Any orchestrator prompt or report builder incorporating forecast payloads (`ResearchReport.report_content` / `limitations`) must include `MANDATORY_FORECAST_DISCLAIMER` whenever `forecast_points` are referenced.
