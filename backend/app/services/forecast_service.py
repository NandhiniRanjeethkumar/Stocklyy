"""
forecast_service.py
===================
Service layer orchestrating live adjusted OHLCV retrieval, validation, freshness check,
Phase-E-approved probabilistic forecasting, and mandatory disclaimer enforcement.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional

try:
    from app.services.fundamental_agent_service import sanitize_for_strict_json
    from app.services.technical_agent_service import (
        resolve_symbol_and_market,
        validate_data_freshness,
    )
    from app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from ml.technical_agent.core import OHLCVValidationError, validate_and_prepare_ohlcv
    from ml.technical_agent.forecasting import (
        MANDATORY_FORECAST_DISCLAIMER,
        generate_probabilistic_forecast,
    )
    from ml.technical_agent.price_features import (
        MIN_CONTEXT_BARS,
        resolve_nse_sector_index,
    )
except ImportError:
    from backend.app.services.fundamental_agent_service import sanitize_for_strict_json
    from backend.app.services.technical_agent_service import (
        resolve_symbol_and_market,
        validate_data_freshness,
    )
    from backend.app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from backend.ml.technical_agent.core import OHLCVValidationError, validate_and_prepare_ohlcv
    from backend.ml.technical_agent.forecasting import (
        MANDATORY_FORECAST_DISCLAIMER,
        generate_probabilistic_forecast,
    )
    from backend.ml.technical_agent.price_features import (
        MIN_CONTEXT_BARS,
        resolve_nse_sector_index,
    )


def _fetch_validated_index_frame(
    index_ticker: str,
    context_period: str,
    reference_utc: Optional[datetime],
) -> tuple[Optional[Any], Optional[str]]:
    """Fetch, clean, validate, and freshness-check an NSE index context feed."""
    try:
        res = get_technical_ohlcv_history(index_ticker, period=context_period)
    except Exception as exc:
        return None, f"MISSING_MARKET_CONTEXT: Failed fetching context index '{index_ticker}': {exc}"

    if not res or not res.get("success") or not res.get("data"):
        err_msg = (res or {}).get("message") or "Empty market data returned."
        return None, f"MISSING_MARKET_CONTEXT: Unavailable context index '{index_ticker}' ({err_msg})."

    try:
        idx_df, _ = validate_and_prepare_ohlcv(res["data"], min_observations=MIN_CONTEXT_BARS)
    except OHLCVValidationError as exc:
        return None, f"INSUFFICIENT_CONTEXT_HISTORY: Context index '{index_ticker}' failed validation ({exc})."

    latest_idx_date = str(idx_df["date"].iloc[-1])
    idx_fresh = validate_data_freshness(
        latest_bar_date=latest_idx_date,
        market="NSE",
        reference_utc=reference_utc,
    )
    if idx_fresh.get("is_stale"):
        return None, f"STALE_MARKET_CONTEXT: Context index '{index_ticker}' is stale ({idx_fresh.get('message')})."

    return idx_df, None


def _build_nse_market_context(
    *,
    normalized_symbol: str,
    resolved_market: str,
    yahoo_sector: Optional[str],
    stock_dates: set[str],
    latest_stock_date: str,
    period: str,
    reference_utc: Optional[datetime],
) -> Dict[str, Any]:
    """Assemble and validate NIFTY 50, India VIX, and mapped sector index context for NSE ML inference."""
    if resolved_market != "NSE":
        return {
            "eligible_for_ml": False,
            "fallback_reason": (
                f"NON_NSE_MARKET: Market '{resolved_market}' is outside the Task 12.43 NSE ML universe; "
                "using M1 statistical fallback."
            ),
        }

    # Ensure >= 2y history on context feeds so vix_z_252 / 60d beta / sma50 have full warm-up
    context_period = "2y" if (period or "2y").strip().lower() in ("1y", "6mo", "3mo") else period
    sector_symbol = resolve_nse_sector_index(normalized_symbol, yahoo_sector=yahoo_sector)

    nifty_df, nifty_err = _fetch_validated_index_frame("^NSEI", context_period, reference_utc)
    if nifty_err:
        return {"eligible_for_ml": False, "fallback_reason": nifty_err}

    vix_df, vix_err = _fetch_validated_index_frame("^INDIAVIX", context_period, reference_utc)
    if vix_err:
        return {"eligible_for_ml": False, "fallback_reason": vix_err}

    overlap_nifty = len(stock_dates & set(nifty_df["date"].astype(str)))
    overlap_vix = len(stock_dates & set(vix_df["date"].astype(str)))
    if overlap_nifty < MIN_CONTEXT_BARS or overlap_vix < MIN_CONTEXT_BARS:
        return {
            "eligible_for_ml": False,
            "fallback_reason": (
                f"INSUFFICIENT_CONTEXT_OVERLAP: Overlapping sessions with stock (NIFTY={overlap_nifty}, "
                f"INDIAVIX={overlap_vix}) below required {MIN_CONTEXT_BARS} bars; using M1 fallback."
            ),
        }

    # Optional sector index degrades gracefully to ^NSEI inside compute_single_stock_price_features
    sector_df = None
    if sector_symbol and sector_symbol != "^NSEI":
        sec_df, sec_err = _fetch_validated_index_frame(sector_symbol, context_period, reference_utc)
        if sec_df is not None and sec_err is None:
            sector_df = sec_df
        else:
            sector_symbol = "^NSEI"

    return {
        "eligible_for_ml": True,
        "nifty_df": nifty_df,
        "vix_df": vix_df,
        "sector_df": sector_df,
        "sector_index_symbol": sector_symbol,
        "latest_stock_date": latest_stock_date,
        "fallback_reason": None,
    }


def _forecast_error(error_code: str, error_message: str) -> Dict[str, Any]:
    return sanitize_for_strict_json({
        "success": False,
        "agent_name": "Technical Agent Forecasting Module",
        "analysis_mode": "statistical_forecasting_probabilistic",
        "forecast_status": "UNAVAILABLE",
        "mandatory_disclaimer": MANDATORY_FORECAST_DISCLAIMER,
        "historical_actuals": [],
        "forecast_points": [],
        "limitations": [],
        "error_code": error_code,
        "error": error_message,
    })


def generate_stock_forecast(
    symbol: str,
    market: Optional[str] = None,
    horizon: str = "1w",
    period: str = "2y",
    history_limit: Optional[int] = 252,
    reference_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    generated_at = (reference_utc or datetime.now(timezone.utc)).isoformat()

    try:
        normalized_symbol, resolved_market = resolve_symbol_and_market(symbol, market)
    except ValueError as exc:
        return _forecast_error("INVALID_SYMBOL", str(exc))

    try:
        fetch_res = get_technical_ohlcv_history(normalized_symbol, period=period)
    except Exception as exc:
        return _forecast_error(
            "PROVIDER_ERROR", f"Failed to retrieve market data from provider: {exc}"
        )

    if not fetch_res or not fetch_res.get("success"):
        return _forecast_error(
            (fetch_res or {}).get("error_type", "PROVIDER_ERROR"),
            (fetch_res or {}).get("message", "Unable to retrieve market data."),
        )

    raw_records = fetch_res.get("data") or []
    company_name = fetch_res.get("company_name")
    data_source = fetch_res.get("data_source") or DATA_SOURCE

    try:
        prepared_df, _ = validate_and_prepare_ohlcv(raw_records)
        latest_bar_date = str(prepared_df["date"].iloc[-1])
        freshness = validate_data_freshness(
            latest_bar_date=latest_bar_date,
            market=resolved_market,
            reference_utc=reference_utc,
        )
        if freshness["is_stale"]:
            return _forecast_error("STALE_DATA", freshness["message"])

        market_context = _build_nse_market_context(
            normalized_symbol=normalized_symbol,
            resolved_market=resolved_market,
            yahoo_sector=fetch_res.get("sector"),
            stock_dates=set(prepared_df["date"].astype(str)),
            latest_stock_date=latest_bar_date,
            period=period,
            reference_utc=reference_utc,
        )

        fc = generate_probabilistic_forecast(
            prepared_df,
            horizon_code=horizon,
            history_window_bars=history_limit,
            market_context=market_context,
        )
    except OHLCVValidationError as exc:
        return _forecast_error(exc.code, str(exc))
    except Exception as exc:
        return _forecast_error("CALCULATION_ERROR", f"Forecast computation error: {exc}")

    currency = "USD" if resolved_market in ("NASDAQ", "NYSE") else "INR"
    return sanitize_for_strict_json({
        "success": True,
        "agent_name": "Technical Agent Forecasting Module",
        "analysis_mode": fc.get("analysis_mode", "statistical_forecasting_probabilistic"),
        "forecast_status": fc["forecast_status"],
        "mandatory_disclaimer": MANDATORY_FORECAST_DISCLAIMER,
        "metadata": {
            "symbol": normalized_symbol,
            "company_name": company_name,
            "market": resolved_market,
            "currency": currency,
            "data_source": data_source,
            "forecast_generated_at": generated_at,
            "historical_data_cutoff": fc["historical_data_cutoff"],
            "freshness_status": freshness["freshness_status"],
            "observation_count": int(len(prepared_df)),
            "horizon_code": fc["horizon_code"],
            "horizon_trading_sessions": fc["horizon_trading_sessions"],
            "forecast_target_dates": fc["forecast_target_dates"],
        },
        "method": fc["method"],
        "historical_actuals": fc["historical_actuals"],
        "forecast_points": fc["forecast_points"],
        "summary_projection": fc["summary_projection"],
        "evaluation": fc["evaluation"],
        "limitations": fc["limitations"],
        "error_code": None,
        "error": None,
    })
