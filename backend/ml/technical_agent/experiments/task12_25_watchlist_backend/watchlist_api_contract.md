# Watchlists Backend API Contract (`/api/watchlists`)

**Router:** [backend/app/routers/watchlists.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlists.py) (registered in [main.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/main.py#L51-L55))  
**Schemas:** [backend/app/schemas/watchlists.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/schemas/watchlists.py)  
**Authentication:** All 7 endpoints require `Authorization: Bearer <JWT>` (`Depends(get_current_user)`).

---

## 1. Endpoint Summary

| Method & URL | Status | Request Body | Response Schema | Error Statuses |
| :--- | :---: | :--- | :--- | :--- |
| `POST /api/watchlists` | `201` | `{ "name": "Core India Tech" }` | `WatchlistResponse` | `400` (max `25` lists), `401`, `409` (duplicate case-insensitive name), `422` |
| `GET /api/watchlists` | `200` | None | `List[WatchlistResponse]` | `401` |
| `GET /api/watchlists/{watchlist_id}` | `200` | None (`UUID` path) | `WatchlistResponse` | `401`, `404` (missing or unowned), `422` (bad UUID) |
| `PATCH /api/watchlists/{watchlist_id}` | `200` | `{ "name": "Renamed List" }` | `WatchlistResponse` | `401`, `404`, `409` (duplicate name), `422` |
| `DELETE /api/watchlists/{watchlist_id}` | `200` | None | `{"message", "watchlist_id"}` | `401`, `404`, `422` |
| `POST /api/watchlists/{watchlist_id}/items` | `201` | `{ "ticker": "TCS.NS", "market": "NSE", "company_name": "Tata Consultancy Services" }` | `WatchlistItemResponse` | `400` (max `50` items), `401`, `404`, `409` (duplicate ticker+market), `422` |
| `DELETE /api/watchlists/{watchlist_id}/items/{item_id}` | `200` | None (`UUID` paths) | `{"message", "watchlist_id", "item_id"}` | `401`, `404`, `422` |

---

## 2. Example `WatchlistResponse` Shape

```json
{
  "watchlist_id": "2c8d8b74-6c10-4b40-9e77-92831a5880b2",
  "name": "Tier-1 Indian Tech",
  "item_count": 2,
  "supports_comparison": true,
  "created_at": "2026-12-02T17:58:00+00:00",
  "updated_at": "2026-12-02T17:59:10+00:00",
  "items": [
    {
      "item_id": "a903923e-9a8d-410c-8df4-e0de585e8bf8",
      "watchlist_id": "2c8d8b74-6c10-4b40-9e77-92831a5880b2",
      "ticker": "TCS.NS",
      "market": "NSE",
      "company_name": "Tata Consultancy Services",
      "added_at": "2026-12-02T17:58:30+00:00"
    }
  ]
}
```
- `supports_comparison` automatically evaluates to `item_count >= 2` to signal multi-company comparison readiness cleanly to Phase D UI components.
- Note: `DELETE /api/watchlists` returns `200` with explicit JSON confirmation rather than `204` empty body, matching legacy `DELETE /watchlist/{watchlist_id}` conventions.
