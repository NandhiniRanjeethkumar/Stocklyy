# Yahoo Finance Provider Connectivity & Reliability Diagnostics

**Latest Verified Probe Timestamp:** `2026-12-01T18:04:14Z` (`23:34 IST`)  
**Security Rule:** Zero TLS verification bypasses, zero cookie/auth/token logging.

---

## 1. Current Local Environment Connectivity Status (`VERIFIED HEALTHY`)

| Layer / Client | Target Host / URL | Result | Latency | Observed Certificate / Response Detail |
| :--- | :--- | :---: | :---: | :--- |
| **DNS Resolution** (`socket.getaddrinfo`) | `query1.finance.yahoo.com:443` | **PASS** | `15.41 ms` | Resolved 6 endpoints (`2406:8600:...`, `27.123.42.x`, `27.123.43.x`) |
| **DNS Resolution** (`socket.getaddrinfo`) | `query2.finance.yahoo.com:443` | **PASS** | `13.77 ms` | Resolved 6 endpoints (`2406:8600:...`, `27.123.42.x`, `27.123.43.x`) |
| **DNS Resolution** (`socket.getaddrinfo`) | `finance.yahoo.com:443` | **PASS** | `72.93 ms` | Resolved 6 endpoints |
| **TLS Handshake** (`ssl` + `certifi`) | `query2.finance.yahoo.com:443` | **PASS** | `80.61 ms` | `TLSv1.3` (`TLS_AES_128_GCM_SHA256`), CN `*.www.yahoo.com`, Issuer `DigiCert Inc` |
| **TLS Handshake** (`ssl` + `certifi`) | `query1.finance.yahoo.com:443` | **PASS** | `68.54 ms` | `TLSv1.3` (`TLS_AES_128_GCM_SHA256`), CN `*.www.yahoo.com`, Issuer `DigiCert Inc` |
| **Python `requests`** | `query2.../v8/finance/chart/RELIANCE.NS` | **PASS** | `147.93 ms` | `HTTP 200 OK` |
| **Python `curl_cffi` (`chrome`)** | `query2.../v8/finance/chart/RELIANCE.NS` | **PASS** | `165.69 ms` | `HTTP 200 OK` (`yfinance` transport) |
| **macOS System `curl`** | `query2.../v8/finance/chart/RELIANCE.NS` | **TLS OK (429)** | `116.67 ms` | `ssl_verify=0`, `http=429` (bare `curl` User-Agent rate-limited by Yahoo; `curl_cffi` browser impersonation returns `200 OK`) |

---

## 2. Historical Intermittency & Reliability Finding Retained for Governance

During an earlier probe (`12:45 IST` in this workspace), DNS routed `query1/query2.finance.yahoo.com` to `106.10.236.x` / `180.222.114.x`, where every client encountered transient TLS `ConnectionResetError: [Errno 54] Connection reset by peer`. Comparing both captures highlights two important production reliability observations:
1. Yahoo Finance edge routing can exhibit intermittent upstream TLS resets depending on local ISP/edge IP routing (`106.10.236.x` reset vs `27.123.42.x` healthy `TLSv1.3`).
2. **Error Classification Nuance (No Code Changed in Task 12.17):** Under `yfinance==1.8.0`, if an upstream crumb/chart `SSLError` occurs inside `Ticker.history()`, `yfinance` logs it internally and returns an empty `DataFrame`, causing callers checking `data.empty` to emit `HTTP 404` (`NOT_FOUND`) rather than `HTTP 502` (`PROVIDER_ERROR`). Noted cleanly for future refinement without modifying Task 12.16 code here.
