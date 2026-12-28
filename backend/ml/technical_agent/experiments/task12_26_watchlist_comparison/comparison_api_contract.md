# Watchlist Comparison API Contract

**Endpoint:** `GET /api/watchlists/{watchlist_id}/compare`  
**Router:** [backend/app/routers/watchlists.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlists.py)  
**Authentication:** Bearer JWT (`Depends(get_current_user)`); ownership verified strictly against `user_watchlists.user_id == current_user.user_id`. Legacy `watchlist` table is **never** queried.

---

## 1. Request Specification

- **Path Parameter:** `watchlist_id: uuid.UUID` (`422` if malformed UUID; `404` if missing or owned by another user).
- **Query Parameters:**
  - `period: str = "2y"` — Allowed: `1y | 2y | 5y` (`422` otherwise; `2y` default guarantees `SMA200` and `Vol60` warm-up).
  - `series_limit: Optional[int] = None` — Bounded `1 <= N <= 2000` (optional trailing slice returned after full-history warm-up).
  - `include_individual_series: bool = True` — Controls inclusion of full Technical Agent `chart_series` inside each company's `technical_analysis` block.

---

## 2. Structured Response (`WatchlistComparisonResponse`)

```json
{
  "success": true,
  "watchlist_id": "uuid",
  "watchlist_name": "Cross-Market Tech",
  "period": "2y",
  "series_limit": null,
  "comparison_status": "READY",
  "comparison_ready": true,
  "message": null,
  "total_items": 2,
  "succeeded_count": 2,
  "failed_count": 0,
  "normalisation_metadata": {
    "base_value": 100.0,
    "formula": "normalised_value = (current_adjusted_close / first_valid_adjusted_close) * 100.0",
    "price_basis": "auto_adjust=True (corporate-action adjusted daily closes)",
    "missing_date_policy": "no_price_fabrication_preserve_null",
    "scale_separation_note": "Normalised series use a common 100.0 starting index for relative comparison; raw prices and technical indicators are returned separately per company."
  },
  "comparison_dates": ["2025-12-01", "..."],
  "normalised_series": [
    {
      "item_id": "uuid",
      "ticker": "LOWPX.NS",
      "market": "NSE",
      "company_name": "Low Price Co",
      "first_valid_date": "2025-12-01",
      "latest_valid_date": "2026-12-02",
      "starting_adjusted_close": 100.0,
      "latest_adjusted_close": 125.0,
      "period_return_pct": 25.0,
      "observation_count": 240,
      "missing_timeline_dates_count": 0,
      "points": [{"date": "2025-12-01", "normalised_value": 100.0, "pct_change_from_start": 0.0}]
    }
  ],
  "aligned_timeline": [
    {"date": "2025-12-01", "values": {"LOWPX.NS": 100.0, "HIGHPX": 100.0}}
  ],
  "companies": [
    {
      "item_id": "uuid",
      "ticker": "LOWPX.NS",
      "stored_ticker": "LOWPX.NS",
      "market": "NSE",
      "company_name": "Low Price Co",
      "status": "OK",
      "error_code": null,
      "error": null,
      "technical_analysis": { "...": "Full Task 12.24 TechnicalAnalysisResponse envelope" }
    }
  ]
}
```

### Status Mapping
| Scenario | HTTP Status | `success` | `comparison_status` | `comparison_ready` |
| :--- | :---: | :---: | :--- | :---: |
| `>= 2` valid companies, `0` failed | `200` | `true` | `READY` | `true` |
| Mixed valid & failed companies | `200` | `true` | `PARTIAL_SUCCESS` | `succeeded_count >= 2` |
| `1` valid company, `0` failed | `200` | `true` | `INSUFFICIENT_COMPANIES` | `false` |
| Empty watchlist (`0` items) | `200` | `true` | `EMPTY_WATCHLIST` | `false` |
| All `>= 1` items failed (`PROVIDER_ERROR`/`TIMEOUT`) | `502` | `false` | `ALL_COMPANIES_FAILED` | `false` |
| All items failed (`NOT_FOUND`/`EMPTY_DATASET`) | `404` | `false` | `ALL_COMPANIES_FAILED` | `false` |
| All items failed (`INSUFFICIENT_HISTORY`/`STALE_DATA`/`INVALID_STORED_ITEM`) | `400` | `false` | `ALL_COMPANIES_FAILED` | `false` |
| Missing/invalid JWT | `401` | — | — | — |
| Missing or foreign-owned watchlist | `404` | — | — | — |
