# Automated Mocked Regression Test Report (Task 12.17)

**Test Interpreter:** `./backend/venv/bin/python` (`Python 3.13.5`)  
**Execution Mode:** Deterministic 100% mocked external dependencies (zero live network calls).  
**Re-Verified At:** `2026-12-01 23:32 IST`

---

## 1. Exact Test Suite Counts

| Suite Path | Tests Run | Passed | Failed | Skipped | Errored | Duration | Status |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `backend/ml/technical_agent/tests` (`test_core.py`) | `7` | **`7`** | `0` | `0` | `0` | `0.067s` | **PASS** |
| `backend/tests` (`test_technical_agent_service.py`) | `5` | **`5`** | `0` | `0` | `0` | *(part of 0.263s)* | **PASS** |
| `backend/tests` (`test_technical_api.py`) | `4` | **`4`** | `0` | `0` | `0` | *(part of 0.263s)* | **PASS** |
| `backend/tests` (`test_fundamental_agent_service.py`) | `10` | **`10`** | `0` | `0` | `0` | *(part of 0.263s)* | **PASS** |
| `backend/tests` (`test_fundamental_api.py`) | `14` | **`14`** | `0` | `0` | `0` | *(part of 0.263s)* | **PASS** |
| `backend/tests` (`test_peer_discovery.py`) | `13` | **`13`** | `0` | `0` | `0` | *(part of 0.263s)* | **PASS** |
| **Total Combined Regression** | **`53`** | **`53`** | **`0`** | **`0`** | **`0`** | **`0.330s`** | **100% PASS** |

---

## 2. Database & Live Runtime Confirmation

- **`PostgreSQL 18.6 (Postgres.app)`** on `127.0.0.1:5432` verified healthy in local environment (`SELECT version()` passed).
- Live `uvicorn` authentication flow (`POST /auth/signup` / `POST /auth/login`), `/health`, `/openapi.json`, `/stocks/history`, and `POST /api/technical/analyze` verified cleanly end-to-end.
