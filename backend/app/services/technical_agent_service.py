"""
technical_agent_service.py
==========================
Service layer coordinating Technical Agent execution:
  1. Symbol normalization and exchange inference (reusing company_data helpers)
  2. Live OHLCV acquisition with SMA200 warm-up depth (via yahoo_finance service)
  3. Exchange-calendar, holiday, weekend, and stale-data freshness validation
  4. Deterministic validation & indicator computation (via ml.technical_agent.core)
  5. Strict JSON-safe structured analytical response (zero ML predictions or buy/sell advice)
"""

from __future__ import annotations

from datetime import datetime, time as dt_time, timedelta, timezone
import re
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo
import numpy as np

try:
    from app.services.company_data import _build_yf_ticker
    from app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from app.services.fundamental_agent_service import sanitize_for_strict_json
    from ml.technical_agent.core import (
        MIN_OBSERVATIONS_FOR_ANALYSIS,
        OHLCVValidationError,
        run_technical_analysis,
    )
except ImportError:
    from backend.app.services.company_data import _build_yf_ticker
    from backend.app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from backend.app.services.fundamental_agent_service import sanitize_for_strict_json
    from backend.ml.technical_agent.core import (
        MIN_OBSERVATIONS_FOR_ANALYSIS,
        OHLCVValidationError,
        run_technical_analysis,
    )


DEFAULT_LOOKBACK_PERIOD = "2y"
MAX_STALE_WEEKDAYS = 5

MARKET_CLOSES: Dict[str, Tuple[str, dt_time]] = {
    "NSE": ("Asia/Kolkata", dt_time(15, 30)),
    "BSE": ("Asia/Kolkata", dt_time(15, 30)),
    "NASDAQ": ("America/New_York", dt_time(16, 0)),
    "NYSE": ("America/New_York", dt_time(16, 0)),
}

MEASUREMENT_DISCLAIMER = (
    "Descriptive historical indicator measurements only (non-ML). "
    "This endpoint does not predict future stock prices or provide buy/sell investment advice."
)


def resolve_symbol_and_market(symbol: str, market: Optional[str] = None) -> Tuple[str, str]:
    """
    Validate and normalize a ticker symbol and target exchange without duplicating
    exchange suffix logic.

    Rules:
      - If symbol ends with '.NS' and no conflicting US market is specified, resolves to NSE.
      - If symbol ends with '.BO' and no conflicting US market is specified, resolves to BSE.
      - Otherwise defaults market to NSE (matching existing project endpoints).
    """
    cleaned = (symbol or "").strip().upper()
    if not cleaned:
        raise ValueError("Stock symbol must be provided.")
    if not re.match(r"^[A-Z0-9.\-_]{1,25}$", cleaned):
        raise ValueError(f"Invalid symbol format '{cleaned}'.")

    if market and market.strip():
        resolved_market = market.strip().upper()
        if resolved_market not in MARKET_CLOSES:
            raise ValueError(
                f"Unsupported market '{resolved_market}'. Allowed markets: NSE, BSE, NASDAQ, NYSE."
            )
    elif cleaned.endswith(".BO"):
        resolved_market = "BSE"
    elif cleaned.endswith(".NS"):
        resolved_market = "NSE"
    else:
        resolved_market = "NSE"

    normalized_symbol = _build_yf_ticker(cleaned, resolved_market)
    return normalized_symbol, resolved_market


def validate_data_freshness(
    latest_bar_date: str,
    market: str,
    reference_utc: Optional[datetime] = None,
    max_stale_weekdays: int = MAX_STALE_WEEKDAYS,
) -> Dict[str, Any]:
    """
    Validate whether the latest bar date is acceptably fresh while respecting
    timezones, weekends, pre-close trading hours, and short holiday clusters.

    - 0 missed weekdays: "fresh"
    - 1..4 missed weekdays: "fresh_closed_or_holiday" (valid; accounts for market hours & holidays)
    - >= max_stale_weekdays (default 5): "stale" (flags genuinely stale feed)
    """
    tz_name, close_time = MARKET_CLOSES.get(market, ("Asia/Kolkata", dt_time(15, 30)))
    now_utc = reference_utc or datetime.now(timezone.utc)
    if now_utc.tzinfo is None:
        now_utc = now_utc.replace(tzinfo=timezone.utc)
    local_now = now_utc.astimezone(ZoneInfo(tz_name))

    # Determine most recent completed weekday market-close date
    expected_date = local_now.date()
    if local_now.weekday() == 5:  # Saturday
        expected_date -= timedelta(days=1)
    elif local_now.weekday() == 6:  # Sunday
        expected_date -= timedelta(days=2)
    elif local_now.time() < close_time:
        # Market not closed yet today; latest complete session is prior weekday
        expected_date -= timedelta(days=3 if local_now.weekday() == 0 else 1)

    latest_dt = datetime.strptime(latest_bar_date, "%Y-%m-%d").date()
    max_valid_session_date = local_now.date() if local_now.weekday() < 5 else expected_date
    if latest_dt > max(expected_date, max_valid_session_date) + timedelta(days=1):
        # Future-dated bar beyond active session and minor clock skew
        return {
            "freshness_status": "stale",
            "is_stale": True,
            "missed_weekdays": -1,
            "expected_latest_session": expected_date.isoformat(),
            "message": f"Latest market bar date ({latest_bar_date}) is anomalously ahead of expected session ({expected_date.isoformat()}).",
        }

    missed_weekdays = int(np.busday_count(latest_dt.isoformat(), expected_date.isoformat()))
    if missed_weekdays <= 0:
        return {
            "freshness_status": "fresh",
            "is_stale": False,
            "missed_weekdays": 0,
            "expected_latest_session": expected_date.isoformat(),
            "message": "Market data reflects the latest completed trading session.",
        }
    if missed_weekdays < max_stale_weekdays:
        return {
            "freshness_status": "fresh_closed_or_holiday",
            "is_stale": False,
            "missed_weekdays": missed_weekdays,
            "expected_latest_session": expected_date.isoformat(),
            "message": (
                f"Latest bar ({latest_bar_date}) trails expected weekday ({expected_date.isoformat()}) "
                f"by {missed_weekdays} weekday(s), consistent with market holiday or pre-close timing."
            ),
        }
    return {
        "freshness_status": "stale",
        "is_stale": True,
        "missed_weekdays": missed_weekdays,
        "expected_latest_session": expected_date.isoformat(),
        "message": (
            f"Market data appears stale: latest bar ({latest_bar_date}) lags expected session "
            f"({expected_date.isoformat()}) by {missed_weekdays} weekday sessions."
        ),
    }


def analyze_stock_technicals(
    symbol: str,
    market: Optional[str] = None,
    period: str = DEFAULT_LOOKBACK_PERIOD,
    min_observations: int = MIN_OBSERVATIONS_FOR_ANALYSIS,
    reference_utc: Optional[datetime] = None,
    include_series: bool = False,
    series_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Execute the complete non-ML Technical Agent pipeline for any supported symbol.
    Returns strict JSON-safe structured analytical measurements or error envelope.
    """
    analysis_timestamp = (reference_utc or datetime.now(timezone.utc)).isoformat()

    try:
        normalized_symbol, resolved_market = resolve_symbol_and_market(symbol, market)
    except ValueError as exc:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": (symbol or "").strip().upper(),
            "error_code": "INVALID_SYMBOL",
            "error": str(exc),
        })

    # 1. Fetch live OHLCV history with sufficient warm-up period
    try:
        fetch_res = get_technical_ohlcv_history(normalized_symbol, period=period)
    except Exception as exc:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": normalized_symbol,
            "market": resolved_market,
            "analysis_timestamp": analysis_timestamp,
            "data_source": DATA_SOURCE,
            "error_code": "PROVIDER_ERROR",
            "error": f"Failed to retrieve market data from provider: {exc}",
        })

    if not fetch_res or not fetch_res.get("success"):
        err_type = (fetch_res or {}).get("error_type", "PROVIDER_ERROR")
        err_msg = (fetch_res or {}).get("message", "Unable to retrieve market data.")
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": normalized_symbol,
            "market": resolved_market,
            "analysis_timestamp": analysis_timestamp,
            "data_source": (fetch_res or {}).get("data_source", DATA_SOURCE),
            "error_code": err_type,
            "error": err_msg,
        })

    raw_records = fetch_res.get("data") or []
    retrieved_at = fetch_res.get("retrieved_at") or analysis_timestamp
    data_source = fetch_res.get("data_source") or DATA_SOURCE
    company_name = fetch_res.get("company_name")

    # 2. Validate OHLCV data & calculate canonical indicators via pure core engine
    try:
        core_out = run_technical_analysis(
            raw_records,
            min_observations=min_observations,
            include_series=include_series,
            series_limit=series_limit,
        )
    except OHLCVValidationError as exc:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": normalized_symbol,
            "company_name": company_name,
            "market": resolved_market,
            "data_source": data_source,
            "analysis_timestamp": analysis_timestamp,
            "latest_data_timestamp": retrieved_at,
            "error_code": exc.code,
            "error": str(exc),
        })
    except Exception as exc:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": normalized_symbol,
            "market": resolved_market,
            "data_source": data_source,
            "analysis_timestamp": analysis_timestamp,
            "error_code": "CALCULATION_ERROR",
            "error": f"Technical calculation error: {exc}",
        })

    # 3. Validate data freshness (calendar, weekend, and holiday aware)
    latest_bar_date = core_out["latest_market_values"]["date"]
    freshness = validate_data_freshness(
        latest_bar_date=latest_bar_date,
        market=resolved_market,
        reference_utc=reference_utc,
    )
    if freshness["is_stale"]:
        return sanitize_for_strict_json({
            "success": False,
            "agent_name": "Technical Agent",
            "analysis_mode": "deterministic_measurement_non_ml",
            "disclaimer": MEASUREMENT_DISCLAIMER,
            "symbol": normalized_symbol,
            "company_name": company_name,
            "market": resolved_market,
            "data_source": data_source,
            "analysis_timestamp": analysis_timestamp,
            "latest_data_timestamp": retrieved_at,
            "historical_date_range": core_out["historical_date_range"],
            "observation_count": core_out["observation_count"],
            "data_quality_status": "stale",
            "error_code": "STALE_DATA",
            "error": freshness["message"],
        })

    ingestion_warnings: List[str] = list(fetch_res.get("warnings") or [])
    warnings: List[str] = ingestion_warnings + list(core_out["validation_warnings"])
    if freshness["missed_weekdays"] >= 2:
        warnings.append(freshness["message"])

    unavailable_count = sum(
        1 for v in core_out["indicator_availability"].values() if not v["available"]
    )
    if unavailable_count > 0:
        quality_status = "partial_warmup"
    elif warnings:
        quality_status = "valid_with_warnings"
    else:
        quality_status = "valid"

    response_payload: Dict[str, Any] = {
        "success": True,
        "agent_name": "Technical Agent",
        "analysis_mode": "deterministic_measurement_non_ml",
        "disclaimer": MEASUREMENT_DISCLAIMER,
        "metadata": {
            "symbol": normalized_symbol,
            "company_name": company_name,
            "market": resolved_market,
            "data_source": data_source,
            "analysis_timestamp": analysis_timestamp,
            "latest_data_timestamp": retrieved_at,
            "latest_bar_date": latest_bar_date,
            "freshness_status": freshness["freshness_status"],
            "historical_date_range": core_out["historical_date_range"],
            "observation_count": core_out["observation_count"],
            "data_quality_status": quality_status,
            "validation_warnings": warnings,
        },
        "latest_market_values": core_out["latest_market_values"],
        "indicators": core_out["indicators"],
        "indicator_availability": core_out["indicator_availability"],
        "trend_analysis": core_out["trend_analysis"],
        "volatility_summary": core_out["volatility_summary"],
        "technical_conditions": core_out["technical_conditions"],
        "error": None,
    }
    if include_series:
        response_payload["chart_series"] = core_out.get("chart_series", [])
        response_payload["chart_series_metadata"] = core_out.get("chart_series_metadata")

    return sanitize_for_strict_json(response_payload)
