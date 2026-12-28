# API Compatibility & Non-Regression Report (Task 12.24 Phase B)

| Verification Dimension | Observed Result | Proof Location |
| :--- | :--- | :--- |
| **Omitted `include_series` (`default=False`)** | Identical response keys & values to Task 12.23; `chart_series` and `chart_series_metadata` keys **omitted** from serialized JSON (`~11.1 KB`). | `test_technical_agent_service.py`, `test_technical_api.py` |
| **Explicit `include_series=false`** | Skips time-series array formatting & JSON serialization cleanly; produces byte-identical output to default request. | `test_include_series_true_false_parity_and_preservation` |
| **Explicit `include_series=true`** | Appends `chart_series[]` + `chart_series_metadata` while keeping all scalars, `trend_analysis`, `volatility_summary`, and `technical_conditions` identical. | `test_include_series_true_and_explicit_false_endpoint_contracts` |
| **Error Status Preservation** | Auth (`401`), Invalid payload / invalid `series_limit` (`422`), `NOT_FOUND`/`EMPTY_DATASET` (`404`), `STALE_DATA`/`INSUFFICIENT_HISTORY` (`400`), `TIMEOUT`/`PROVIDER_ERROR` (`502`), `INTERNAL_ERROR` (`500`) preserved verbatim. | `test_technical_api.py` |
| **Zero Forbidden Scope Leaks** | Zero edits in `frontend/`, `backend/app/models/`, `watchlist*`, `requirements.txt`, `yahoo_finance.py`, Fundamental Agent, Forecasting, or closed `TEST` data. | Verified via `git status --short` & `27/27` SHA-256 hashes |
