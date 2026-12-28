# Task 12.31 — Chart Data Contract (`POST /api/technical/analyze` + `POST /api/technical/forecast`)

## 1. Historical Series Source (`POST /api/technical/analyze`, `include_series=true`)

Consumed strictly for the continuous historical line (`chart_series[]` objects with `{ date, close, high, low, open, volume, daily_return }`). Frontend ranges `3M` (`63`), `6M` (`126`), `1Y` (`252`), and `All` slice trailing visible bars without recalculating backend values.

---

## 2. Probabilistic Forecast Endpoint (`POST /api/technical/forecast`)

### Request Schema (`TechnicalForecastRequest`)
```json
{
  "symbol": "RELIANCE.NS",
  "market": "NSE",
  "horizon": "1w",
  "period": "2y",
  "history_limit": 252
}
```
- `horizon`: `"1w"` (`5` weekday sessions, `>= 126` valid bars) or `"1m"` (`21` weekday sessions, `>= 252` valid bars).
- Auth: `Authorization: Bearer <JWT>` (`Depends(get_current_user)`).

### Response Schema (`TechnicalForecastResponse`)
- `forecast_status`: `"AVAILABLE"` or `"UNAVAILABLE"`
- `mandatory_disclaimer`: Exact Task 12.30/12.31 `MANDATORY_FORECAST_DISCLAIMER` string
- `metadata`: `{ symbol, company_name, market, currency, data_source, forecast_generated_at, historical_data_cutoff, freshness_status, observation_count, horizon_code, horizon_trading_sessions, forecast_target_dates[] }`
- `method`: `{ method_id: "M1_Shrunk_LogDrift_Conformal", method_name, method_explanation, phase_e_benchmark }`
- `historical_actuals[]`: `[{ date, close }]`
- `forecast_points[]`: `[{ step, date, point_estimate, lower_80, upper_80, lower_95, upper_95 }]`
- `summary_projection`: `{ cutoff_close, horizon_end_estimate, expected_pct_change, interval_95_pct_range }`
- `evaluation`: `{ evaluation_scope, validation_sample_count, mae, rmse, mase, directional_accuracy, coverage_80_pct, coverage_95_pct, baseline_comparison_note }`
- `limitations[]`: Human-readable statistical assumptions & constraints
- `error_code` / `error`: Populated cleanly on `400`, `404`, `502`, leaving `forecast_points: []`.
