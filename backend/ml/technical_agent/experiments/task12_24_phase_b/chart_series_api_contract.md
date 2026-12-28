# Chart-Series API Data Contract (`POST /api/technical/analyze`)

**Sources:** [schemas/technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/technical.py), [routers/technical.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/technical.py)

---

## 1. Request Contract (`TechnicalAnalysisRequest`)

```json
{
  "symbol": "RELIANCE.NS",
  "market": "NSE",
  "period": "2y",
  "include_series": true,
  "series_limit": 252
}
```

| Field | Type | Default | Constraints | Purpose |
| :--- | :--- | :---: | :--- | :--- |
| `symbol` | `string` | Required | `1..25` `[A-Z0-9.\-_]` | Stock ticker |
| `market` | `string?` | `null` | `NSE \| BSE \| NASDAQ \| NYSE` | Optional exchange override |
| `period` | `string` | `"2y"` | `1y \| 2y \| 5y` | Full historical warm-up fetch window (`auto_adjust=True`) |
| `include_series` | `boolean` | **`false`** | Optional bool | Controls whether historical chart arrays are built & returned |
| `series_limit` | `integer?` | `null` | `1 <= N <= 2000` | Optional trailing bar count returned **after** full-period indicator warm-up |

---

## 2. Chart Series Fields & Units (`chart_series[]` / `TechnicalSeriesPoint`)

Every object in `chart_series` corresponds chronologically (`YYYY-MM-DD`, oldest -> newest) to one observed trading session (zero fabricated rows):

| Category | Field Keys | JSON Type | Unit / Convention | Warm-Up Handling |
| :--- | :--- | :--- | :--- | :--- |
| **Price (Adjusted)** | `date`, `open`, `high`, `low`, `close`, `volume` | `string`, `float`, `int` | `YYYY-MM-DD`, adjusted currency, shares | Always finite (`validate_and_prepare_ohlcv`) |
| **Moving Averages** | `sma_20`, `sma_50`, `sma_200`, `ema_12`, `ema_26`, `ema_50` | `float \| null` | Adjusted exchange currency | `null` prior to `N` bars (`19`, `49`, `199`, `11`, `25`, `49`) |
| **Momentum** | `rsi_14`, `macd`, `macd_signal`, `macd_histogram` | `float \| null` | RSI `0..100`; MACD currency diff | `null` prior to `15` (`RSI`), `26` (`MACD`), `34` (`Signal`/`Hist`) bars |
| **Volatility** | `bollinger_upper`, `bollinger_middle`, `bollinger_lower`, `atr_14`, `volatility_20`, `volatility_20_annualized`, `volatility_60`, `volatility_60_annualized` | `float \| null` | Bands/ATR currency; Vol daily/annualized (`sqrt(252)`) decimal std | `null` prior to `20`, `15`, `21`, `61` bars |
| **Returns** | `daily_return`, `return_5d`, `return_20d` | `float \| null` | Fractional simple return (e.g. `0.015` = `+1.5%`) | `null` prior to `2`, `6`, `21` bars |

### `chart_series_metadata` (`TechnicalSeriesMetadata`)
Included alongside `chart_series` when `include_series=true`:
- `returned_points` (`int`), `total_computed_points` (`int`), `truncated_to_limit` (`bool`)
- `date_format`: `"YYYY-MM-DD"`, `ordering`: `"chronological_ascending"`
- `units`: Explicit map explaining units per indicator family.
