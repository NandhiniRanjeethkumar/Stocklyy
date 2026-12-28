# Technical Engine, Service, API & Live Verification Test Report

> [!IMPORTANT]
> **Final Task Status:** `TASK 12.16 COMPLETED — API VERIFIED, LIVE DATA UNVERIFIED`
> All **53** deterministic unit, service, and FastAPI integration tests passed (`7/7` core indicator/validation tests, `9/9` technical service/API tests, `37/37` existing Fundamental Agent & peer discovery regression tests). Live Yahoo Finance smoke checks hit upstream TLS/crumb connection failures (`SSLError` / `curl (35) Connection reset by peer`) and are truthfully reported as **`LIVE VERIFICATION NOT PERFORMED`**.

---

## 1. Automated Mocked & Deterministic Test Suite (`53 / 53 PASS`)

### 1.1 Core Technical Indicator Engine (`backend/ml/technical_agent/tests/test_core.py` — `7 / 7 PASS`)
- `test_sma_and_ema_exact_values`: Exact SMA-20 rolling means and SMA-seeded EMA-12 values verified against manual calculations.
- `test_rsi_wilder_flat_and_monotone`: Verified flat zero-change series = `50.0`, strictly rising series = `100.0`, and Wilder textbook gain/loss recursion accuracy.
- `test_macd_series_and_warmup`: Verified `MACD(12, 26, 9)` Line, Signal, Histogram exact subtraction and warm-up masking on `< 26` and `26..33` bars.
- `test_bollinger_atr_volatility_and_flat_series`: Verified Bollinger Bands `(20, 2.0, ddof=1)`, Wilder ATR-14, rolling 20-session return std (`ddof=1`), zero-volatility flat series, and exact daily/5D/20D returns.
- `test_full_250_bar_vs_partial_60_bar_warmup`: Verified all `18` indicators present on `250` bars vs `sma_200=None` with explicit `indicator_availability` metadata on `60` bars.
- `test_validation_error_cases`: Verified structured `OHLCVValidationError` rejections for empty datasets, missing columns, invalid dates, `NaN`/`Inf`, `<= 0` prices, `< 0` volume, `High < Low`, `Open`/`Close` outside `[Low, High]`, and `< 20` observations.
- `test_duplicate_dates_and_reordering_handled`: Verified deterministic chronological sorting and session deduplication warnings.

### 1.2 Technical Agent Service Layer (`backend/tests/test_technical_agent_service.py` — `5 / 5 PASS`, Mocked Provider)
- `test_symbol_normalization_and_market_inference`: Verified `.NS`, `.BO`, bare `NSE` default, `NASDAQ`, and invalid market/symbol rejections.
- `test_freshness_respects_weekends_holidays_and_detects_stale`: Verified weekend (`fresh`) and 2-weekday holiday lag (`fresh_closed_or_holiday`) tolerance vs genuine `>= 5` weekday lag (`STALE_DATA`).
- `test_valid_ticker_full_indicators_and_no_predictions`: Verified `RELIANCE.NS` `250`-bar full response, strict JSON (`allow_nan=False`), and absence of buy/sell/prediction keys.
- `test_provider_timeout_and_error`: Verified `TIMEOUT` and upstream exception handling (`PROVIDER_ERROR`).
- `test_empty_invalid_insufficient_and_stale_datasets`: Verified `EMPTY_DATASET`, `NON_FINITE_VALUES`, `INSUFFICIENT_HISTORY`, `partial_warmup`, and `STALE_DATA`.

### 1.3 FastAPI Endpoint Integration (`backend/tests/test_technical_api.py` — `4 / 4 PASS`, Mocked Service via ASGI)
- `test_unauthenticated_and_invalid_token_rejected_401`: Confirmed `get_current_user` enforces JWT auth (`401`).
- `test_successful_analysis_returns_200_and_strict_json`: Confirmed `POST /api/technical/analyze` returns `200 OK` matching Pydantic `TechnicalAnalysisResponse` and strict JSON (`allow_nan=False`).
- `test_invalid_payloads_rejected_422`: Confirmed Pydantic validation rejects missing, blank, malformed `symbol`, invalid `market`, and insufficient `period` (`1mo`).
- `test_error_status_mappings`: Confirmed exact `404` (`NOT_FOUND`), `502` (`TIMEOUT`), `400` (`INSUFFICIENT_HISTORY`/`INVALID_OHLC_ENVELOPE`/`STALE_DATA`), and sanitized `500` responses.

### 1.4 Existing Backend Regression Tests (`37 / 37 PASS`)
- `test_fundamental_agent_service.py` (`10/10`), `test_fundamental_api.py` (`14/14`), and `test_peer_discovery.py` (`13/13`) all passed unchanged after Task 12.16 additions.

---

## 2. Controlled Live Verification Attempt (`LIVE VERIFICATION NOT PERFORMED`)

When testing `POST /api/technical/analyze` against live Yahoo Finance (`RELIANCE.NS`, `TCS.NS`, `INVALID9999XYZ.NS`):
- Upstream TLS/cookie-crumb fetches encountered host network resets (`SSLError` / `curl: (35) Recv failure: Connection reset by peer`).
- Backend error handlers prevented any server crash (`INVALID9999XYZ.NS` -> `HTTP 502 PROVIDER_ERROR`; `RELIANCE.NS`/`TCS.NS` empty `yfinance` returns after crumb failure -> `HTTP 404 NOT_FOUND`), returning zero fabricated values.
- Because external Yahoo Finance OHLCV quotes could not be downloaded in this environment, live market verification is recorded strictly as **`LIVE VERIFICATION NOT PERFORMED`**.
