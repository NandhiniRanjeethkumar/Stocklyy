# Task 12.29 — Live Verification Report (Port `8000` & Browser Environment)

## 1. Live Backend Verification on Standard Application Port (`127.0.0.1:8000`)

Executed authenticated requests against the live `uvicorn app.main:app --reload` server listening on `127.0.0.1:8000` (`include_series=true`, `market="NSE"`):

| Symbol | Period | Pre-Fix Port `8000` Result | Post-Fix Port `8000` Result (`08:30 IST`) | Interpretation |
| --- | --- | --- | --- | --- |
| `RELIANCE.NS` | `2y` | HTTP `404` (`NOT_FOUND`: `"No historical market data found for 'RELIANCE.NS'."`) | **HTTP `502` (`PROVIDER_ERROR`)**: `"Unable to reach market data provider for 'RELIANCE.NS' (SSLError): Failed to perform, curl: (35) Recv failure: Connection reset by peer..."` | Fixed error masking cleanly; failure is 100% due to external Yahoo Finance TLS reset on the active network, not ticker absence or API integration bugs. |
| `RELIANCE.NS` | `5y` | HTTP `404` (`NOT_FOUND`) | **HTTP `502` (`PROVIDER_ERROR`)** | Same root provider TLS connectivity reset. |
| `TCS.NS` | `2y` | HTTP `404` (`NOT_FOUND`) | **HTTP `502` (`PROVIDER_ERROR`)** | Same root provider TLS connectivity reset. |
| `INFY.NS` | `2y` | HTTP `404` (`NOT_FOUND`) | **HTTP `502` (`PROVIDER_ERROR`)** | Same root provider TLS connectivity reset. |

---

## 2. Live Frontend Browser Verification (`http://127.0.0.1:5173/dashboard/technical`)

- Vite server (`node .../vite`) verified running on `127.0.0.1:5173`.
- Automated Chrome DevTools check via `browser` subagent could not inspect `/dashboard/technical` interactively because Chrome remote debugging was not active on this host (`Could not find DevToolsActivePort for chrome at /Users/nandhini/Library/Application Support/Google/Chrome/DevToolsActivePort (ENOENT)`).
- Live stock chart rendering in the browser could not succeed during this session because `query1.finance.yahoo.com` and `query2.finance.yahoo.com` reset TLS connections (`Connection reset by peer`) on the active network/ISP path (`scutil --proxy` empty; `google.com` HTTP `200`, `fc.yahoo.com` HTTP `404`). Once the network allows TLS connections to `query1/query2.finance.yahoo.com` again, port `8000` will return HTTP `200` with `chart_series` just as observed during Task 12.28.
