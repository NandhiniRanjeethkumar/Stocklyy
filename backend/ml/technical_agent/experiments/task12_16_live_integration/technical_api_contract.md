# Technical Agent API Contract (`POST /api/technical/analyze`)

**Router Module:** [technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py) (mounted at `/api/technical` in [main.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/main.py))  
**Schemas:** [technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/technical.py)  
**Authentication:** Protected via `Depends(get_current_user)` Bearer JWT token (identical to `POST /api/fundamental/analyze`).

---

## 1. Request Schema (`TechnicalAnalysisRequest`)

```json
{
  "symbol": "RELIANCE.NS",
  "market": "NSE",
  "period": "2y"
}
```

| Field | Type | Required | Default | Constraints |
| :--- | :--- | :---: | :---: | :--- |
| `symbol` | `string` | **Yes** | — | Non-empty, max `25` chars, regex `^[A-Z0-9.\-_]{1,25}$` |
| `market` | `string \| null` | No | `null` | One of `NSE`, `BSE`, `NASDAQ`, `NYSE` (auto-inferred from `.NS`/`.BO`, otherwise defaults to `NSE`) |
| `period` | `string` | No | `"2y"` | One of `1y`, `2y`, `5y` (ensuring `SMA200` warm-up compatibility) |

---

## 2. Success Response Schema (`HTTP 200 OK`)

```json
{
  "success": true,
  "agent_name": "Technical Agent",
  "analysis_mode": "deterministic_measurement_non_ml",
  "disclaimer": "Descriptive historical indicator measurements only (non-ML). This endpoint does not predict future stock prices or provide buy/sell investment advice.",
  "metadata": {
    "symbol": "RELIANCE.NS",
    "company_name": "Reliance Industries Limited",
    "market": "NSE",
    "data_source": "Yahoo Finance (via yfinance)",
    "analysis_timestamp": "2026-12-01T07:00:00+00:00",
    "latest_data_timestamp": "2026-12-01T07:00:00+00:00",
    "latest_bar_date": "2026-11-30",
    "freshness_status": "fresh",
    "historical_date_range": {
      "start_date": "2024-12-02",
      "end_date": "2026-11-30"
    },
    "observation_count": 495,
    "data_quality_status": "valid",
    "validation_warnings": []
  },
  "latest_market_values": {
    "date": "2026-11-30",
    "open": 1290.0,
    "high": 1305.0,
    "low": 1285.0,
    "close": 1300.0,
    "volume": 6500000
  },
  "indicators": {
    "sma_20": 1280.5,
    "sma_50": 1270.0,
    "sma_200": 1250.2,
    "ema_12": 1292.1,
    "ema_26": 1282.4,
    "ema_50": 1274.8,
    "rsi_14": 58.3,
    "macd": 9.7,
    "macd_signal": 7.1,
    "macd_histogram": 2.6,
    "bollinger_middle": 1280.5,
    "bollinger_upper": 1310.5,
    "bollinger_lower": 1250.5,
    "atr_14": 21.4,
    "volatility_20": 0.0132,
    "daily_return": 0.0077,
    "return_5d": 0.0156,
    "return_20d": 0.0241
  },
  "indicator_availability": {
    "sma_200": {
      "available": true,
      "required_bars": 200,
      "observed_bars": 495,
      "reason": null
    }
  },
  "error_code": null,
  "error": null
}
```

*Unavailable indicators (when `observation_count` is smaller than `required_bars`) are returned explicitly as `null` in `indicators` with `"available": false` and explanatory `"reason"` inside `indicator_availability`. Zero ML prediction or buy/sell recommendation fields exist.*

---

## 3. HTTP Status & Error Mapping

| HTTP Status | Trigger Condition / Error Codes |
| :---: | :--- |
| `200 OK` | Validated OHLCV data, freshness passed, indicators computed (`valid`, `valid_with_warnings`, or `partial_warmup`) |
| `400 Bad Request` | `INVALID_SYMBOL`, `MISSING_COLUMNS`, `INVALID_DATES`, `NON_FINITE_VALUES`, `NON_POSITIVE_PRICE`, `NEGATIVE_VOLUME`, `INVALID_OHLC_ENVELOPE`, `INSUFFICIENT_HISTORY`, `STALE_DATA` |
| `401 Unauthorized` | Missing or invalid Bearer JWT token (`get_current_user`) |
| `404 Not Found` | `NOT_FOUND`, `EMPTY_DATASET` |
| `422 Unprocessable Entity` | Pydantic schema error (missing `symbol`, whitespace `symbol`, invalid chars, invalid `market` or `period`) |
| `502 Bad Gateway` | `TIMEOUT`, `PROVIDER_ERROR` |
| `500 Internal Server Error` | Unhandled internal exception / `CALCULATION_ERROR` (safe sanitized message; no raw tracebacks exposed) |
