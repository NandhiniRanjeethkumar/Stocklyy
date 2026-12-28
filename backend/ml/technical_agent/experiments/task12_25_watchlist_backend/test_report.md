# Task 12.25 — Phase C Watchlists Backend Test Report

**Test Runner:** `./backend/venv/bin/python` (`Python 3.13.5`)  
**Isolation Guarantee:** Isolated SQLite `:memory:` DB (`PRAGMA foreign_keys=ON`) + rolled-back live PostgreSQL verification (`users=6`, `watchlist=2`, `user_watchlists=0`, `watchlist_items=0` preserved unchanged).

---

## 1. Exact Regression Suite Counts

| Suite | Scope | Run | Passed | Failed | Skipped | Duration | Status |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **`backend/ml/technical_agent/tests`** | [test_core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/tests/test_core.py) | `11` | **`11`** | `0` | `0` | `0.090s` | **PASS** |
| **`backend/tests`** (Watchlists v2 + Legacy) | [test_watchlists_api.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/tests/test_watchlists_api.py) | `5` | **`5`** | `0` | `0` | *(part of 0.409s)* | **PASS** |
| **`backend/tests`** (Technical Service & API) | `test_technical_agent_service.py` (`6`), `test_technical_api.py` (`6`) | `12` | **`12`** | `0` | `0` | *(part of 0.409s)* | **PASS** |
| **`backend/tests`** (Fundamental & Peers Regression) | `test_fundamental_agent_service.py` (`10`), `test_fundamental_api.py` (`14`), `test_peer_discovery.py` (`13`) | `37` | **`37`** | `0` | `0` | *(part of 0.409s)* | **PASS** |
| **Combined Automated Regression Total** | All Python test suites | **`65`** | **`65`** | **`0`** | **`0`** | **`0.499s`** | **100% PASS** |

---

## 2. Phase 6 Checklist Verification

- **Multiple watchlists, empty watchlists, rename & delete:** Verified in `test_create_list_rename_delete_multiple_and_empty_watchlists`.
- **Multiple companies (`>= 2`, multi-market `NSE`/`NASDAQ`), ticker normalization, same stock across separate lists, remove item:** Verified in `test_add_remove_multiple_companies_duplicates_validation_no_price_fetches`.
- **Duplicate company & duplicate case-insensitive watchlist name (`409`):** Verified both in SQLite test suite and live PostgreSQL `SAVEPOINT` constraint check.
- **Invalid ticker / market / blank `company_name` (`422`):** Verified (`BAD;DROP`, blank ticker, `LSE`, blank company name).
- **Missing auth, expired JWT, invalid signature (`401`):** Verified across all 7 endpoints using real HS256 JWT verification (`test_auth_missing_invalid_and_expired_jwt_rejected_401`).
- **Cross-user access prevention (`404`) & spoofed body `user_id` immunity:** Verified.
- **Foreign keys, `ON DELETE CASCADE`, and transaction rollback:** Verified both in SQLite (`PRAGMA foreign_keys=ON`, `IntegrityError` rollback) and live PostgreSQL (`PG_LIVE_CONSTRAINTS_OK`, `0` committed rows).
- **Legacy `/watchlist/` coexistence:** Verified in `test_legacy_watchlist_endpoints_remain_compatible`.
