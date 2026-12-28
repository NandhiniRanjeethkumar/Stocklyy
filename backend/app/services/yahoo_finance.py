
from datetime import datetime, timezone
import logging
import math
import threading
import time
from typing import Any, Dict, List, Optional, Tuple
import warnings
import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

DATA_SOURCE = "Yahoo Finance (via yfinance)"
MAX_INVALID_ROW_FRACTION = 0.10
OHLCV_TOLERANCE = 1e-6

_TECH_CACHE_LOCK = threading.Lock()
_TECH_OHLCV_CACHE: Dict[str, tuple[float, Dict[str, Any]]] = {}
_TECH_CACHE_TTL_SECONDS = 300.0
_TECH_CACHE_MAX_ENTRIES = 64


def clear_technical_ohlcv_cache() -> None:
    """Clear the in-memory technical OHLCV TTL cache (primarily for deterministic testing)."""
    with _TECH_CACHE_LOCK:
        _TECH_OHLCV_CACHE.clear()


def _classify_provider_error(exc: Exception) -> str:
    msg = str(exc).lower()
    cls_name = type(exc).__name__.lower()
    if "timeout" in msg or "timed out" in msg or "timeout" in cls_name:
        return "TIMEOUT"
    if any(
        tok in msg or tok in cls_name
        for tok in (
            "ssl",
            "curl",
            "connection reset",
            "connection aborted",
            "connectionerror",
            "dns",
            "proxy",
            "certificate",
            "429",
            "rate limit",
            "too many requests",
        )
    ):
        return "PROVIDER_ERROR"
    if (
        "404" in msg
        or "not found" in msg
        or "delisted" in msg
        or "no timezone found" in msg
        or "no data found" in msg
        or "pricesmissing" in cls_name
    ):
        return "NOT_FOUND"
    return "PROVIDER_ERROR"


def _flatten_ohlcv_columns(df: pd.DataFrame) -> pd.DataFrame:
    """Flatten MultiIndex columns returned by some yfinance versions without masking duplicates."""
    out = df.copy()
    if isinstance(out.columns, pd.MultiIndex):
        ohlcv_names = {"open", "high", "low", "close", "volume", "date", "datetime", "timestamp"}
        lvl0 = [str(c[0]).strip() if isinstance(c, tuple) else str(c).strip() for c in out.columns]
        lvl1 = [
            str(c[1]).strip() if isinstance(c, tuple) and len(c) > 1 else ""
            for c in out.columns
        ]
        lvl0_hits = sum(1 for name in lvl0 if name.lower() in ohlcv_names)
        lvl1_hits = sum(1 for name in lvl1 if name.lower() in ohlcv_names)
        chosen = lvl0 if lvl0_hits >= lvl1_hits else lvl1
        out.columns = chosen
    return out


def _extract_local_session_date(val: Any) -> Tuple[Optional[str], Optional[pd.Timestamp]]:
    """
    Parse a row timestamp without shifting exchange-local midnight dates across UTC day boundaries.
    Returns `(YYYY-MM-DD, naive_timestamp)` or `(None, None)` when unparseable.
    """
    if val is None or pd.isna(val):
        return None, None
    try:
        ts = pd.Timestamp(val)
    except Exception:
        return None, None
    if pd.isna(ts):
        return None, None
    try:
        naive = ts.tz_localize(None) if ts.tzinfo is not None else ts
    except Exception:
        naive = pd.Timestamp(ts.year, ts.month, ts.day, ts.hour, ts.minute, ts.second)
    return ts.strftime("%Y-%m-%d"), naive


def clean_yahoo_ohlcv_dataframe(
    data: Optional[pd.DataFrame],
    ticker: str,
    period: str,
    max_invalid_fraction: float = MAX_INVALID_ROW_FRACTION,
) -> Dict[str, Any]:
    """
    Clean and validate raw provider OHLCV DataFrame at the ingestion boundary:
      - Safely flattens MultiIndex headers if present.
      - Normalizes required Date and Open/High/Low/Close/Volume columns without fabricating values.
      - Converts OHLCV columns numerically, detecting NaN, +/-Inf, booleans, and non-numeric strings.
      - Removes incomplete/invalid rows (never zero-fills, forward-fills, or interpolates prices).
      - Validates OHLC domain rules (positive prices, non-negative volume, High >= Low, [Low, High] envelope).
      - Sorts chronologically ascending and deduplicates dates deterministically (keep="last").
      - Enforces an explicit data-quality threshold so excessive corruption fails loudly.
    """
    if data is None or data.empty:
        return {
            "success": False,
            "error_type": "NOT_FOUND",
            "message": f"No historical market data found for '{ticker}'.",
            "data": [],
        }

    df = _flatten_ohlcv_columns(data)
    raw_cols_lower = {str(c).strip().lower() for c in df.columns}
    if not any(c in raw_cols_lower for c in ("date", "datetime", "timestamp")):
        df = df.reset_index()

    # Map canonical names case-insensitively
    col_map: Dict[Any, str] = {}
    date_candidates: List[Any] = []
    for col in df.columns:
        lc = str(col).strip().lower()
        if lc in ("date", "datetime", "timestamp"):
            date_candidates.append(col)
        elif lc == "open":
            col_map[col] = "open"
        elif lc == "high":
            col_map[col] = "high"
        elif lc == "low":
            col_map[col] = "low"
        elif lc == "close":
            col_map[col] = "close"
        elif lc == "volume":
            col_map[col] = "volume"
        elif lc == "index" and not date_candidates:
            date_candidates.append(col)

    if not date_candidates and len(df.columns) > 0 and df.columns[0] not in col_map:
        date_candidates.append(df.columns[0])

    if date_candidates:
        col_map[date_candidates[0]] = "date"

    df = df.rename(columns=col_map)
    required = ["date", "open", "high", "low", "close", "volume"]
    missing_cols = [c for c in required if c not in df.columns]
    if missing_cols:
        return {
            "success": False,
            "error_type": "MISSING_COLUMNS",
            "message": (
                f"Provider data for '{ticker}' ({period}) is missing required OHLCV columns: "
                f"{', '.join(missing_cols)}."
            ),
            "data": [],
        }

    if df[required].columns.duplicated().any():
        return {
            "success": False,
            "error_type": "AMBIGUOUS_COLUMNS",
            "message": f"Provider data for '{ticker}' ({period}) contains ambiguous duplicate OHLCV columns.",
            "data": [],
        }

    work = df[required].copy()
    total_raw_rows = int(len(work))
    if total_raw_rows == 0:
        return {
            "success": False,
            "error_type": "NOT_FOUND",
            "message": f"No historical market data found for '{ticker}'.",
            "data": [],
        }

    # Parse dates cleanly preserving exchange-local calendar day
    parsed_pairs = [_extract_local_session_date(v) for v in work["date"].tolist()]
    work["date"] = [p[0] for p in parsed_pairs]
    work["_sort_ts"] = [p[1] for p in parsed_pairs]

    invalid_date_mask = work["date"].isna() | work["_sort_ts"].isna()
    invalid_dates_removed = int(invalid_date_mask.sum())

    # Convert OHLCV numerically without replacing NaN/Inf with zeros or interpolating
    numeric_cols = ["open", "high", "low", "close", "volume"]
    bool_bad_mask = pd.Series(False, index=work.index)
    non_finite_mask = pd.Series(False, index=work.index)
    non_finite_by_col: Dict[str, int] = {}

    for col in numeric_cols:
        is_bool = work[col].apply(lambda v: isinstance(v, (bool, np.bool_)))
        bool_bad_mask = bool_bad_mask | is_bool
        safe_col = work[col].where(~is_bool, np.nan)
        num_series = pd.to_numeric(safe_col, errors="coerce").astype(np.float64)
        arr = num_series.to_numpy()
        col_bad = np.isnan(arr) | np.isinf(arr)
        non_finite_by_col[col] = int(col_bad.sum())
        non_finite_mask = non_finite_mask | pd.Series(col_bad, index=work.index)
        work[col] = num_series

    # Domain validity checks only on rows that passed date & finite checks
    finite_valid = (~invalid_date_mask) & (~bool_bad_mask) & (~non_finite_mask)
    non_pos_mask = pd.Series(False, index=work.index)
    neg_vol_mask = pd.Series(False, index=work.index)
    envelope_bad_mask = pd.Series(False, index=work.index)

    if finite_valid.any():
        fv = work.loc[finite_valid]
        non_pos = (fv["open"] <= 0) | (fv["high"] <= 0) | (fv["low"] <= 0) | (fv["close"] <= 0)
        neg_vol = fv["volume"] < 0
        bad_env = (
            (fv["high"] < fv["low"] - OHLCV_TOLERANCE)
            | (fv["open"] > fv["high"] + OHLCV_TOLERANCE)
            | (fv["open"] < fv["low"] - OHLCV_TOLERANCE)
            | (fv["close"] > fv["high"] + OHLCV_TOLERANCE)
            | (fv["close"] < fv["low"] - OHLCV_TOLERANCE)
        )
        non_pos_mask.loc[fv.index] = non_pos
        neg_vol_mask.loc[fv.index] = neg_vol
        envelope_bad_mask.loc[fv.index] = bad_env

    invalid_mask = (
        invalid_date_mask
        | bool_bad_mask
        | non_finite_mask
        | non_pos_mask
        | neg_vol_mask
        | envelope_bad_mask
    )

    invalid_rows_removed = int(invalid_mask.sum())
    invalid_dates_sample = [
        str(d or "INVALID_DATE")
        for d in work.loc[invalid_mask, "date"].head(5).tolist()
    ]

    clean = work.loc[~invalid_mask].copy()
    valid_after_filter = int(len(clean))
    invalid_fraction = invalid_rows_removed / max(1, total_raw_rows)
    max_allowed_bad = max(2, int(math.floor(total_raw_rows * max_invalid_fraction)))

    warnings: List[str] = []
    if valid_after_filter == 0:
        return {
            "success": False,
            "error_type": "NON_FINITE_VALUES" if int(non_finite_mask.sum()) > 0 else "CORRUPTED_DATASET",
            "message": (
                f"All {total_raw_rows} OHLCV row(s) returned for '{ticker}' ({period}) "
                "contained invalid dates, non-finite values, or inconsistent OHLC prices; zero valid bars remain."
            ),
            "data": [],
            "cleaning_summary": {
                "raw_rows": total_raw_rows,
                "valid_rows": 0,
                "invalid_rows_removed": invalid_rows_removed,
                "duplicate_dates_removed": 0,
                "invalid_fraction": round(invalid_fraction, 6),
                "max_allowed_invalid_fraction": max_invalid_fraction,
                "non_finite_by_column": non_finite_by_col,
                "invalid_dates_removed": invalid_dates_removed,
                "non_positive_price_rows": int(non_pos_mask.sum()),
                "negative_volume_rows": int(neg_vol_mask.sum()),
                "envelope_violation_rows": int(envelope_bad_mask.sum()),
                "removed_dates_sample": invalid_dates_sample,
            },
        }

    if invalid_rows_removed > max_allowed_bad:
        return {
            "success": False,
            "error_type": "DATA_QUALITY_THRESHOLD_EXCEEDED",
            "message": (
                f"Data quality threshold exceeded for '{ticker}' ({period}): "
                f"{invalid_rows_removed} of {total_raw_rows} rows ({invalid_fraction:.1%}) were invalid "
                f"(maximum allowed invalid fraction: {max_invalid_fraction:.0%})."
            ),
            "data": [],
            "cleaning_summary": {
                "raw_rows": total_raw_rows,
                "valid_rows": valid_after_filter,
                "invalid_rows_removed": invalid_rows_removed,
                "duplicate_dates_removed": 0,
                "invalid_fraction": round(invalid_fraction, 6),
                "max_allowed_invalid_fraction": max_invalid_fraction,
                "non_finite_by_column": non_finite_by_col,
                "invalid_dates_removed": invalid_dates_removed,
                "non_positive_price_rows": int(non_pos_mask.sum()),
                "negative_volume_rows": int(neg_vol_mask.sum()),
                "envelope_violation_rows": int(envelope_bad_mask.sum()),
                "removed_dates_sample": invalid_dates_sample,
            },
        }

    # Ensure chronological ascending ordering
    if not clean["_sort_ts"].is_monotonic_increasing:
        clean = clean.sort_values("_sort_ts", kind="mergesort").reset_index(drop=True)
        warnings.append(
            f"Provider rows for '{ticker}' ({period}) were out of chronological order and were sorted ascending."
        )

    # Deduplicate identical calendar dates deterministically cleanly keeping latest bar
    dup_count = int(clean.duplicated(subset=["date"], keep="last").sum())
    if dup_count > 0:
        clean = clean.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
        warnings.append(
            f"Removed {dup_count} duplicate trading-date row(s) for '{ticker}' ({period}), retaining latest bar per date."
        )

    if invalid_rows_removed > 0:
        affected_cols = [c for c, cnt in non_finite_by_col.items() if cnt > 0]
        reasons: List[str] = []
        if affected_cols:
            reasons.append(f"non-finite({'/'.join(affected_cols)})")
        if invalid_dates_removed:
            reasons.append(f"invalid_dates={invalid_dates_removed}")
        if int(non_pos_mask.sum()):
            reasons.append(f"non_positive_ohlc={int(non_pos_mask.sum())}")
        if int(neg_vol_mask.sum()):
            reasons.append(f"negative_volume={int(neg_vol_mask.sum())}")
        if int(envelope_bad_mask.sum()):
            reasons.append(f"invalid_envelope={int(envelope_bad_mask.sum())}")
        reason_text = "; ".join(reasons) if reasons else "invalid_ohlcv"
        sample_txt = ", ".join(invalid_dates_sample)
        warn_msg = (
            f"Removed {invalid_rows_removed} invalid/incomplete provider OHLCV row(s) "
            f"for '{ticker}' ({period}) [{reason_text}; date(s): {sample_txt}]; "
            f"{len(clean)} valid observations retained."
        )
        warnings.append(warn_msg)
        logger.warning(warn_msg)

    records = [
        {
            "date": str(row.date),
            "open": float(row.open),
            "high": float(row.high),
            "low": float(row.low),
            "close": float(row.close),
            "volume": float(row.volume),
        }
        for row in clean.itertuples(index=False)
    ]

    cleaning_summary = {
        "raw_rows": total_raw_rows,
        "valid_rows": len(records),
        "invalid_rows_removed": invalid_rows_removed,
        "duplicate_dates_removed": dup_count,
        "invalid_fraction": round(invalid_fraction, 6),
        "max_allowed_invalid_fraction": max_invalid_fraction,
        "non_finite_by_column": non_finite_by_col,
        "invalid_dates_removed": invalid_dates_removed,
        "non_positive_price_rows": int(non_pos_mask.sum()),
        "negative_volume_rows": int(neg_vol_mask.sum()),
        "envelope_violation_rows": int(envelope_bad_mask.sum()),
        "removed_dates_sample": invalid_dates_sample,
    }

    return {
        "success": True,
        "data": records,
        "warnings": warnings,
        "cleaning_summary": cleaning_summary,
    }


def get_technical_ohlcv_history(
    ticker: str,
    period: str = "2y",
    use_cache: bool = True,
    max_attempts: int = 2,
) -> Dict[str, Any]:
    """
    Fetch historical daily OHLCV data for technical analysis using sufficient
    lookback (default 2y ~ 500 sessions for SMA200 warm-up), short TTL caching,
    bounded retry on transient provider failures, and adjusted prices via auto_adjust=True.

    Cleans incomplete/non-finite provider rows safely via clean_yahoo_ohlcv_dataframe
    without fabricating prices or interpolating missing values, while enforcing a
    data-quality threshold and preserving audit metadata.
    """
    cache_key = f"{ticker.upper()}::{period}"
    now_mono = time.monotonic()

    if use_cache:
        with _TECH_CACHE_LOCK:
            cached = _TECH_OHLCV_CACHE.get(cache_key)
            if cached is not None:
                cached_at, payload = cached
                if (now_mono - cached_at) < _TECH_CACHE_TTL_SECONDS:
                    result_copy = dict(payload)
                    result_copy["cached"] = True
                    return result_copy

    last_exc: Optional[Exception] = None
    for attempt in range(1, max(1, max_attempts) + 1):
        try:
            stock = yf.Ticker(ticker)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                try:
                    data = stock.history(
                        period=period,
                        interval="1d",
                        auto_adjust=True,
                        raise_errors=True,
                    )
                except TypeError:
                    data = stock.history(period=period, interval="1d", auto_adjust=True)

            retrieved_at = datetime.now(timezone.utc).isoformat()
            cleaned = clean_yahoo_ohlcv_dataframe(data, ticker=ticker, period=period)
            if not cleaned.get("success"):
                return {
                    "success": False,
                    "error_type": cleaned.get("error_type", "PROVIDER_ERROR"),
                    "message": cleaned.get("message", f"Failed to validate market data for '{ticker}'."),
                    "ticker": ticker,
                    "period": period,
                    "data": [],
                    "data_source": DATA_SOURCE,
                    "cleaning_summary": cleaned.get("cleaning_summary"),
                }

            records = cleaned["data"]

            # Optional best-effort company name & sector from existing Ticker object without extra standalone calls failing fetch
            company_name: Optional[str] = None
            company_sector: Optional[str] = None
            try:
                info = getattr(stock, "info", None)
                if isinstance(info, dict):
                    company_name = info.get("longName") or info.get("shortName")
                    company_sector = info.get("sector") or info.get("industry")
            except Exception:
                company_name = None
                company_sector = None

            payload = {
                "success": True,
                "ticker": ticker,
                "company_name": company_name,
                "sector": company_sector,
                "period": period,
                "total_records": len(records),
                "data": records,
                "retrieved_at": retrieved_at,
                "data_source": DATA_SOURCE,
                "warnings": cleaned.get("warnings", []),
                "cleaning_summary": cleaned.get("cleaning_summary"),
                "cached": False,
            }

            if use_cache:
                with _TECH_CACHE_LOCK:
                    if len(_TECH_OHLCV_CACHE) >= _TECH_CACHE_MAX_ENTRIES:
                        oldest_key = min(_TECH_OHLCV_CACHE, key=lambda k: _TECH_OHLCV_CACHE[k][0])
                        _TECH_OHLCV_CACHE.pop(oldest_key, None)
                    _TECH_OHLCV_CACHE[cache_key] = (time.monotonic(), payload)

            return payload

        except Exception as exc:
            last_exc = exc
            err_type = _classify_provider_error(exc)
            if err_type == "NOT_FOUND" or attempt >= max_attempts:
                if err_type == "NOT_FOUND":
                    err_msg = f"No historical market data found for '{ticker}'."
                elif err_type == "TIMEOUT":
                    err_msg = f"Market data provider timed out while retrieving '{ticker}': {exc}"
                else:
                    err_msg = (
                        f"Unable to reach market data provider for '{ticker}' "
                        f"({type(exc).__name__}): {exc}"
                    )
                return {
                    "success": False,
                    "error_type": err_type,
                    "message": err_msg,
                    "ticker": ticker,
                    "period": period,
                    "data": [],
                    "data_source": DATA_SOURCE,
                }
            time.sleep(0.4)

    return {
        "success": False,
        "error_type": "PROVIDER_ERROR",
        "message": f"Market data provider error for '{ticker}': {last_exc}",
        "ticker": ticker,
        "period": period,
        "data": [],
        "data_source": DATA_SOURCE,
    }


def get_stock_history(ticker: str, period: str = "1y"):
    """
    Fetch historical stock data from Yahoo Finance.
    """

    try:
        stock = yf.Ticker(ticker)

        data = stock.history(
            period=period,
            auto_adjust=False
        )

        if data.empty:
            return {
                "success": False,
                "message": f"No stock data found for {ticker}",
                "data": []
            }

        # Capture retrieval timestamp right after a successful fetch
        retrieved_at = datetime.now(timezone.utc).isoformat()

        # Validate missing values
        data = data.dropna(
            subset=["Open", "High", "Low", "Close", "Volume"]
        )

        if data.empty:
            return {
                "success": False,
                "message": "No valid stock records available",
                "data": []
            }

        # Convert DataFrame into JSON-friendly records
        data = data.reset_index()

        records = []

        for _, row in data.iterrows():
            records.append({
                "date": row["Date"].strftime("%Y-%m-%d"),
                "open": float(row["Open"]),
                "high": float(row["High"]),
                "low": float(row["Low"]),
                "close": float(row["Close"]),
                "volume": int(row["Volume"])
            })

        return {
            "success": True,
            "ticker": ticker,
            "period": period,
            "total_records": len(records),
            "data": records,
            "retrieved_at": retrieved_at,
            "data_source": DATA_SOURCE
        }

    except Exception as e:
        return {
            "success": False,
            "message": str(e),
            "data": []
        }
