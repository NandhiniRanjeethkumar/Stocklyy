# Task 12.29 — Browser vs Direct API Request Diagnostic Report

*(Per security policy, zero JWT token strings or credentials appear in this report.)*

---

## 1. Frontend Request Contract Inspected

- **Axios Client ([authService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/authService.js)):**
  - `baseURL`: `"http://127.0.0.1:8000"`
  - Auth Interceptor: `Authorization: Bearer <sessionStorage access_token>`
- **Technical Service ([technicalService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/technicalService.js)):**
  - Method & Path: `POST /api/technical/analyze`
  - Payload constructed by `analyzeStockTechnicals`:
    ```json
    {
      "symbol": "RELIANCE.NS",
      "market": "NSE",
      "period": "2y",
      "include_series": true
    }
    ```
  - Error extractor (`extractApiError`): Reads `err.response.data.error` cleanly; displays it directly inside `TechnicalAnalysis.jsx`.
- **Vite Config ([vite.config.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/vite.config.js)):** Standard React plugin on `127.0.0.1:5173` (no custom `/api` proxy overriding direct `127.0.0.1:8000` Axios URL; CORS in `backend/app/main.py` allows `http://localhost:5173` and `http://127.0.0.1:5173`).

---

## 2. Backend Route & Response Contract Alignment Verified

| Check Item | Browser Request / Expectation | Backend Router (`backend/app/routers/technical.py`) & Schema | Aligned? |
| --- | --- | --- | --- |
| Endpoint URL | `POST http://127.0.0.1:8000/api/technical/analyze` | `POST /api/technical/analyze` | YES |
| Request Params Location | JSON Request Body | `request: TechnicalAnalysisRequest` (JSON Body) | YES |
| `period` Values Sent | `"1y"`, `"2y"`, `"5y"` (`LOOKBACK_PERIODS`) | `ALLOWED_LOOKBACK_PERIODS = {"1y", "2y", "5y"}` | YES |
| `include_series` Flag | `include_series: true` | `include_series: bool` -> returns `chart_series[]` | YES |
| Error Field Rendered | `err.response.data.error` | `{"success": false, "error_code": ..., "error": ...}` | YES |
| Response Fields Expected | `metadata`, `latest_market_values`, `indicators`, `trend_analysis`, `volatility_summary`, `technical_conditions`, `chart_series` | Identical top-level keys returned by `analyze_stock_technicals()` | YES |
