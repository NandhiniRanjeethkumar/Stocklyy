"""
core.py
-------
Deterministic, pure in-memory Technical Analysis Indicator Engine.

Design Principles:
  - Strictly independent of FastAPI, HTTP, Yahoo Finance, SQL/DB, React, and ML models.
  - Zero network calls, zero file I/O, zero pickled model loading, zero predictions.
  - Validates OHLCV integrity strictly before computing indicators (never fabricates prices).
  - Returns explicit availability metadata (`None` / JSON `null`) whenever history is shorter
    than an indicator's canonical warm-up period rather than shrinking window parameters.

Canonical Formulas Implemented:
  - Trend:
      * SMA(20), SMA(50), SMA(200): arithmetic rolling mean over exact period N.
      * EMA(12), EMA(26), EMA(50): SMA-seeded exponential moving average with k = 2 / (N + 1)
        (matches TA-Lib & frontend Markets.jsx initialization).
  - Momentum:
      * RSI(14): Wilder's smoothing seeded with simple mean over bars 1..14,
        alpha = 1/14 (matches TA-Lib & Markets.jsx; flat series returns 50.0).
      * MACD(12, 26, 9): EMA(12) - EMA(26); Signal = SMA-seeded EMA(9) of MACD Line;
        Histogram = MACD Line - Signal Line.
  - Volatility:
      * Bollinger Bands(20, 2.0): Middle = SMA(20), Upper/Lower = Middle +/- 2 * sample std(ddof=1).
      * ATR(14): Wilder's smoothing seeded with simple mean of True Range over bars 1..14.
      * Volatility(20): Rolling 20-session sample standard deviation (ddof=1) of daily returns.
  - Returns:
      * Daily Return: Close[t] / Close[t-1] - 1
      * 5-Session Return: Close[t] / Close[t-5] - 1
      * 20-Session Return: Close[t] / Close[t-20] - 1
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union
import numpy as np
import pandas as pd


MIN_OBSERVATIONS_FOR_ANALYSIS = 20
MIN_BARS_FOR_TREND_CLASSIFICATION = 34
TRADING_SESSIONS_PER_YEAR = 252
ANNUALIZATION_FACTOR = math.sqrt(TRADING_SESSIONS_PER_YEAR)
VOLATILITY_ELEVATED_RATIO = 1.35
VOLATILITY_LOW_RATIO = 0.70

INDICATOR_WARMUP_REQUIREMENTS: Dict[str, int] = {
    "daily_return": 2,
    "return_5d": 6,
    "return_20d": 21,
    "sma_20": 20,
    "sma_50": 50,
    "sma_200": 200,
    "ema_12": 12,
    "ema_26": 26,
    "ema_50": 50,
    "rsi_14": 15,
    "macd": 26,
    "macd_signal": 34,
    "macd_histogram": 34,
    "bollinger_middle": 20,
    "bollinger_upper": 20,
    "bollinger_lower": 20,
    "atr_14": 15,
    "atr_pct_14": 15,
    "volatility_20": 21,
    "volatility_20_annualized": 21,
    "volatility_60": 61,
    "volatility_60_annualized": 61,
}


class OHLCVValidationError(ValueError):
    """Raised when input OHLCV data fails structural, mathematical, or sufficiency checks."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def _clean_float(val: Any) -> Optional[float]:
    """Return finite Python float or None if NaN/Inf/None."""
    if val is None:
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f):
        return None
    return f


# ---------------------------------------------------------------------------
# INPUT NORMALIZATION & VALIDATION
# ---------------------------------------------------------------------------

def validate_and_prepare_ohlcv(
    records_or_df: Union[pd.DataFrame, Sequence[Dict[str, Any]]],
    min_observations: int = MIN_OBSERVATIONS_FOR_ANALYSIS,
) -> Tuple[pd.DataFrame, List[str]]:
    """
    Validate raw OHLCV data and return a chronologically sorted DataFrame
    with canonical columns ['date', 'open', 'high', 'low', 'close', 'volume']
    plus non-fatal quality warnings (e.g., deduplicated dates, reordered rows).

    Raises OHLCVValidationError on missing columns, invalid dates, non-numeric or
    non-finite (NaN/Inf) entries, non-positive prices, negative volume, invalid
    High/Low envelopes, or fewer than `min_observations` valid rows.
    """
    if records_or_df is None:
        raise OHLCVValidationError("EMPTY_DATASET", "No OHLCV market data was provided.")

    if isinstance(records_or_df, pd.DataFrame):
        df = records_or_df.copy()
    elif isinstance(records_or_df, (list, tuple)):
        if len(records_or_df) == 0:
            raise OHLCVValidationError("EMPTY_DATASET", "OHLCV record list is empty.")
        df = pd.DataFrame(records_or_df)
    else:
        raise OHLCVValidationError("INVALID_INPUT_TYPE", "OHLCV input must be a DataFrame or sequence of dicts.")

    if df.empty:
        raise OHLCVValidationError("EMPTY_DATASET", "OHLCV dataset contains zero rows.")

    # Normalize column names cleanly (case-insensitive map)
    col_map: Dict[str, str] = {}
    for col in df.columns:
        lc = str(col).strip().lower()
        if lc in ("date", "timestamp"):
            col_map[col] = "date"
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
    df = df.rename(columns=col_map)

    required = ["date", "open", "high", "low", "close", "volume"]
    missing_cols = [c for c in required if c not in df.columns]
    if missing_cols:
        raise OHLCVValidationError(
            "MISSING_COLUMNS",
            f"Missing required OHLCV columns: {', '.join(missing_cols)}.",
        )

    # Reject duplicate column names caused by malformed input (e.g. both Date and Timestamp)
    if df.columns.duplicated().any():
        raise OHLCVValidationError(
            "AMBIGUOUS_COLUMNS",
            "Duplicate OHLCV column names detected after normalization.",
        )

    df = df[required].copy()

    # Validate dates without fabricating timestamps
    raw_dates = df["date"]
    if raw_dates.isnull().any():
        raise OHLCVValidationError("INVALID_DATES", "Null date values detected in OHLCV data.")

    parsed_dates = pd.to_datetime(raw_dates, errors="coerce")
    if parsed_dates.isnull().any():
        raise OHLCVValidationError("INVALID_DATES", "Unparseable date values detected in OHLCV data.")

    # Strip timezone safely for uniform YYYY-MM-DD session keys
    if getattr(parsed_dates.dt, "tz", None) is not None:
        parsed_dates = parsed_dates.dt.tz_convert("UTC").dt.tz_localize(None)
    df["_dt"] = parsed_dates
    df["date"] = parsed_dates.dt.strftime("%Y-%m-%d")

    warnings: List[str] = []

    # Check chronological order
    if not df["_dt"].is_monotonic_increasing:
        df = df.sort_values("_dt", kind="mergesort").reset_index(drop=True)
        warnings.append("Input rows were not monotonically ordered and were sorted chronologically.")

    # Handle duplicate dates: verify no conflicting values or keep latest deterministic bar
    dup_mask = df.duplicated(subset=["date"], keep=False)
    if dup_mask.any():
        dup_count = int(df.duplicated(subset=["date"], keep="last").sum())
        df = df.drop_duplicates(subset=["date"], keep="last").reset_index(drop=True)
        warnings.append(
            f"Detected and removed {dup_count} duplicate trading-date row(s), retaining the latest record per session."
        )

    # Validate numeric OHLCV fields without silent coercion or zero-filling
    numeric_cols = ["open", "high", "low", "close", "volume"]
    for col in numeric_cols:
        # Booleans must not silently coerce as 0/1
        if df[col].dtype == bool or df[col].apply(lambda v: isinstance(v, bool)).any():
            raise OHLCVValidationError("INVALID_NUMERIC", f"Boolean value detected in numeric column '{col}'.")
        try:
            series = pd.to_numeric(df[col], errors="raise").astype(np.float64)
        except (TypeError, ValueError) as exc:
            raise OHLCVValidationError("INVALID_NUMERIC", f"Non-numeric value detected in '{col}': {exc}") from exc

        arr = series.to_numpy()
        if np.isnan(arr).any() or np.isinf(arr).any():
            raise OHLCVValidationError(
                "NON_FINITE_VALUES",
                f"NaN or infinity values detected in OHLCV column '{col}'.",
            )
        df[col] = series

    # Domain validity assertions
    o = df["open"].to_numpy()
    h = df["high"].to_numpy()
    l = df["low"].to_numpy()
    c = df["close"].to_numpy()
    v = df["volume"].to_numpy()

    if (o <= 0).any() or (h <= 0).any() or (l <= 0).any() or (c <= 0).any():
        raise OHLCVValidationError("NON_POSITIVE_PRICE", "All OHLC prices must be strictly positive (> 0).")

    if (v < 0).any():
        raise OHLCVValidationError("NEGATIVE_VOLUME", "Trading volume must be non-negative (>= 0).")

    tol = 1e-6
    if (h < l - tol).any():
        raise OHLCVValidationError("INVALID_OHLC_ENVELOPE", "Detected bars where High < Low.")

    if (o > h + tol).any() or (o < l - tol).any() or (c > h + tol).any() or (c < l - tol).any():
        raise OHLCVValidationError(
            "INVALID_OHLC_ENVELOPE",
            "Detected bars where Open or Close falls outside [Low, High] boundaries.",
        )

    if len(df) < min_observations:
        raise OHLCVValidationError(
            "INSUFFICIENT_HISTORY",
            f"Insufficient observations: {len(df)} valid session(s) found, minimum {min_observations} required.",
        )

    return df[["date", "open", "high", "low", "close", "volume"]].reset_index(drop=True), warnings


# ---------------------------------------------------------------------------
# CANONICAL MATHEMATICAL INDICATOR FUNCTIONS
# ---------------------------------------------------------------------------

def compute_sma_series(values: np.ndarray, period: int) -> np.ndarray:
    """Rolling Simple Moving Average over exact `period`; leading `period - 1` entries are NaN."""
    n = len(values)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period or period < 1:
        return out
    csum = np.cumsum(values, dtype=np.float64)
    out[period - 1 :] = (csum[period - 1 :] - np.concatenate(([0.0], csum[:-period]))) / float(period)
    return out


def compute_ema_series(values: np.ndarray, period: int) -> np.ndarray:
    """
    SMA-seeded Exponential Moving Average with multiplier k = 2 / (period + 1).
    Leading `period - 1` entries are NaN; EMA[period - 1] = mean(values[:period]).
    Aligns identically with frontend Markets.jsx calculateEMA (without clamping period).
    """
    n = len(values)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period or period < 1:
        return out

    seed = float(np.mean(values[:period]))
    out[period - 1] = seed
    k = 2.0 / (float(period) + 1.0)
    prev = seed
    for i in range(period, n):
        curr = float(values[i]) * k + prev * (1.0 - k)
        out[i] = curr
        prev = curr
    return out


def compute_rsi_series(close: np.ndarray, period: int = 14) -> np.ndarray:
    """
    Wilder's Relative Strength Index (0-100 scale), SMA-seeded over bars 1..period.
    Requires `len(close) >= period + 1`. Flat zero-change sequences return 50.0;
    zero-loss positive-gain sequences return 100.0.
    """
    n = len(close)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= period or period < 1:
        return out

    diffs = np.diff(close)
    gains = np.where(diffs > 0.0, diffs, 0.0)
    losses = np.where(diffs < 0.0, -diffs, 0.0)

    avg_gain = float(np.mean(gains[:period]))
    avg_loss = float(np.mean(losses[:period]))

    def _rsi_val(ag: float, al: float) -> float:
        if ag == 0.0 and al == 0.0:
            return 50.0
        if al == 0.0:
            return 100.0
        rs = ag / al
        return 100.0 - (100.0 / (1.0 + rs))

    out[period] = _rsi_val(avg_gain, avg_loss)
    p_minus_1 = float(period - 1)
    p_float = float(period)
    for i in range(period, len(diffs)):
        avg_gain = (avg_gain * p_minus_1 + float(gains[i])) / p_float
        avg_loss = (avg_loss * p_minus_1 + float(losses[i])) / p_float
        out[i + 1] = _rsi_val(avg_gain, avg_loss)

    return out


def compute_macd_series(
    close: np.ndarray,
    fast: int = 12,
    slow: int = 26,
    signal: int = 9,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    MACD(12, 26, 9):
      - MACD Line = EMA(fast) - EMA(slow), valid from index `slow - 1` (bar 26)
      - Signal Line = SMA-seeded EMA(signal) of valid MACD Line values, valid from `slow + signal - 2` (bar 34)
      - Histogram = MACD Line - Signal Line
    """
    n = len(close)
    nan_arr = np.full(n, np.nan, dtype=np.float64)
    if n < slow:
        return nan_arr.copy(), nan_arr.copy(), nan_arr.copy()

    ema_fast = compute_ema_series(close, fast)
    ema_slow = compute_ema_series(close, slow)
    macd_line = ema_fast - ema_slow  # NaN prior to slow - 1

    signal_line = np.full(n, np.nan, dtype=np.float64)
    hist_line = np.full(n, np.nan, dtype=np.float64)

    first_valid = slow - 1
    valid_macd = macd_line[first_valid:]
    if len(valid_macd) >= signal:
        sig_sub = compute_ema_series(valid_macd, signal)
        signal_line[first_valid:] = sig_sub
        hist_line[first_valid:] = valid_macd - sig_sub

    return macd_line, signal_line, hist_line


def compute_bollinger_series(
    close: np.ndarray,
    period: int = 20,
    num_std: float = 2.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Bollinger Bands: Middle = SMA(period), Upper/Lower = Middle +/- num_std * sample_std(ddof=1)."""
    n = len(close)
    middle = compute_sma_series(close, period)
    upper = np.full(n, np.nan, dtype=np.float64)
    lower = np.full(n, np.nan, dtype=np.float64)

    if n >= period:
        s = pd.Series(close)
        std = s.rolling(window=period, min_periods=period).std(ddof=1).to_numpy()
        upper = middle + num_std * std
        lower = middle - num_std * std

    return middle, upper, lower


def compute_atr_series(
    high: np.ndarray,
    low: np.ndarray,
    close: np.ndarray,
    period: int = 14,
) -> np.ndarray:
    """
    Wilder's Average True Range (ATR-14):
      TR[t] = max(High[t]-Low[t], |High[t]-Close[t-1]|, |Low[t]-Close[t-1]|) for t >= 1.
      Seeded with mean(TR[1:period+1]), then recursive Wilder smoothing with alpha = 1/period.
    """
    n = len(close)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= period or period < 1:
        return out

    prev_close = close[:-1]
    tr = np.maximum(
        high[1:] - low[1:],
        np.maximum(np.abs(high[1:] - prev_close), np.abs(low[1:] - prev_close)),
    )
    atr = float(np.mean(tr[:period]))
    out[period] = atr

    p_minus_1 = float(period - 1)
    p_float = float(period)
    for i in range(period, len(tr)):
        atr = (atr * p_minus_1 + float(tr[i])) / p_float
        out[i + 1] = atr

    return out


def compute_volatility_series(close: np.ndarray, period: int = 20) -> np.ndarray:
    """Rolling sample standard deviation (ddof=1) of daily percentage returns over `period` returns."""
    n = len(close)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < period + 1 or period < 2:
        return out

    daily_ret = pd.Series(close).pct_change()
    out = daily_ret.rolling(window=period, min_periods=period).std(ddof=1).to_numpy()
    return out


def annualize_volatility(
    daily_volatility: Optional[float],
    trading_sessions: int = TRADING_SESSIONS_PER_YEAR,
) -> Optional[float]:
    """Annualize daily return volatility via daily_volatility * sqrt(trading_sessions)."""
    clean_daily = _clean_float(daily_volatility)
    if clean_daily is None or trading_sessions < 1:
        return None
    return _clean_float(clean_daily * math.sqrt(float(trading_sessions)))


def compute_trailing_return_series(close: np.ndarray, horizon: int) -> np.ndarray:
    """Rolling simple fractional return Close[t] / Close[t - horizon] - 1.0; leading `horizon` entries NaN."""
    n = len(close)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= horizon or horizon < 1:
        return out
    prev = close[:-horizon]
    curr = close[horizon:]
    with np.errstate(divide="ignore", invalid="ignore"):
        out[horizon:] = np.where(prev > 0.0, (curr / prev) - 1.0, np.nan)
    return out


def compute_trailing_return(close: np.ndarray, horizon: int) -> Optional[float]:
    """Simple fractional return Close[-1] / Close[-1 - horizon] - 1.0, or None if insufficient bars."""
    if len(close) <= horizon or horizon < 1:
        return None
    base = float(close[-1 - horizon])
    if base <= 0.0:
        return None
    return _clean_float((float(close[-1]) / base) - 1.0)


def _finite_series_list(arr: np.ndarray) -> List[Optional[float]]:
    """Convert a 1D float ndarray to Python floats with NaN/Inf mapped strictly to None."""
    return [float(v) if math.isfinite(float(v)) else None for v in arr]


CHART_SERIES_UNITS: Dict[str, str] = {
    "date": "YYYY-MM-DD",
    "open": "exchange_currency_adjusted",
    "high": "exchange_currency_adjusted",
    "low": "exchange_currency_adjusted",
    "close": "exchange_currency_adjusted",
    "volume": "shares",
    "moving_averages": "exchange_currency_adjusted",
    "rsi_14": "0_to_100_index",
    "macd_family": "exchange_currency_difference",
    "bollinger_and_atr_14": "exchange_currency_adjusted",
    "volatility_20_60": "decimal_daily_return_std",
    "volatility_20_60_annualized": "decimal_annualized_std_sqrt252",
    "returns": "decimal_fraction",
}


def build_chart_series(
    *,
    dates: Sequence[str],
    o: np.ndarray,
    h: np.ndarray,
    l: np.ndarray,
    c: np.ndarray,
    v: np.ndarray,
    series_arrays: Dict[str, np.ndarray],
    series_limit: Optional[int] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Assemble chronological historical OHLCV + technical indicator series for UI charting.
    Warm-up observations remain explicit None/null; never fabricates values.
    """
    total_points = len(dates)
    start_idx = 0
    truncated = False
    if series_limit is not None and series_limit > 0 and total_points > series_limit:
        start_idx = total_points - series_limit
        truncated = True

    sliced_dates = list(dates[start_idx:])
    o_list = [float(x) for x in o[start_idx:]]
    h_list = [float(x) for x in h[start_idx:]]
    l_list = [float(x) for x in l[start_idx:]]
    c_list = [float(x) for x in c[start_idx:]]
    v_list = [int(round(float(x))) for x in v[start_idx:]]

    converted: Dict[str, List[Optional[float]]] = {
        key: _finite_series_list(arr[start_idx:])
        for key, arr in series_arrays.items()
    }

    points: List[Dict[str, Any]] = []
    for idx, dt_str in enumerate(sliced_dates):
        row: Dict[str, Any] = {
            "date": str(dt_str),
            "open": o_list[idx],
            "high": h_list[idx],
            "low": l_list[idx],
            "close": c_list[idx],
            "volume": v_list[idx],
        }
        for key, vals in converted.items():
            row[key] = vals[idx]
        points.append(row)

    series_meta = {
        "returned_points": len(points),
        "total_computed_points": total_points,
        "truncated_to_limit": truncated,
        "date_format": "YYYY-MM-DD",
        "ordering": "chronological_ascending",
        "units": dict(CHART_SERIES_UNITS),
    }
    return points, series_meta


# ---------------------------------------------------------------------------
# VOLATILITY SUMMARY, TREND CLASSIFICATION & PREDEFINED CONDITIONS (PHASE A)
# ---------------------------------------------------------------------------

def build_volatility_summary(
    indicators: Dict[str, Optional[float]],
    observation_count: int,
) -> Dict[str, Any]:
    """
    Build structured descriptive historical volatility summary from consistent
    daily simple-return standard deviation (ddof=1) and sqrt(252) annualization.
    """
    vol20 = _clean_float(indicators.get("volatility_20"))
    vol20_ann = _clean_float(indicators.get("volatility_20_annualized"))
    if vol20 is not None and vol20_ann is None:
        vol20_ann = annualize_volatility(vol20)

    vol60 = _clean_float(indicators.get("volatility_60"))
    vol60_ann = _clean_float(indicators.get("volatility_60_annualized"))
    if vol60 is not None and vol60_ann is None:
        vol60_ann = annualize_volatility(vol60)

    atr14 = _clean_float(indicators.get("atr_14"))
    atr_pct14 = _clean_float(indicators.get("atr_pct_14"))

    unavailable: List[str] = []
    for key, val in (
        ("volatility_20", vol20),
        ("volatility_20_annualized", vol20_ann),
        ("volatility_60", vol60),
        ("volatility_60_annualized", vol60_ann),
        ("atr_14", atr14),
        ("atr_pct_14", atr_pct14),
    ):
        if val is None:
            unavailable.append(key)

    regime_rule = (
        f"Defined only when >= 61 bars allow comparing 20-session vs 60-session daily return "
        f"volatility: ratio >= {VOLATILITY_ELEVATED_RATIO:.2f} -> ELEVATED_VS_60D; "
        f"ratio <= {VOLATILITY_LOW_RATIO:.2f} -> LOW_VS_60D; otherwise NORMAL_VS_60D. "
        "Backward-looking trailing comparison only; does not predict future volatility."
    )

    vol_ratio: Optional[float] = None
    if vol20 is None or vol60 is None or observation_count < 61:
        regime = "UNAVAILABLE"
        explanation = (
            f"20-session vs 60-session volatility regime requires >= 61 valid sessions "
            f"(observed {observation_count})."
        )
        if vol20 is not None and vol20_ann is not None:
            explanation = (
                f"20-session daily volatility is {vol20 * 100:.2f}% "
                f"({vol20_ann * 100:.2f}% annualised, 252-session basis). "
                + explanation
            )
    elif vol20 == 0.0 and vol60 == 0.0:
        regime = "FLAT_ZERO_VOLATILITY"
        vol_ratio = 1.0
        explanation = (
            "Both 20-session and 60-session historical daily return volatility are 0.00% "
            "(flat closing price series)."
        )
    elif vol60 == 0.0:
        regime = "ELEVATED_VS_60D"
        explanation = (
            f"Recent 20-session volatility ({vol20 * 100:.2f}% daily / {vol20_ann * 100:.2f}% annualised) "
            "exceeds zero trailing 60-session baseline dispersion."
        )
    else:
        vol_ratio = _clean_float(vol20 / vol60)
        if vol_ratio >= VOLATILITY_ELEVATED_RATIO:
            regime = "ELEVATED_VS_60D"
            desc = "elevated compared to"
        elif vol_ratio <= VOLATILITY_LOW_RATIO:
            regime = "LOW_VS_60D"
            desc = "subdued compared to"
        else:
            regime = "NORMAL_VS_60D"
            desc = "in line with"
        explanation = (
            f"20-session realized volatility is {vol20 * 100:.2f}% daily "
            f"({vol20_ann * 100:.2f}% annualised), which is {desc} the 60-session baseline of "
            f"{vol60 * 100:.2f}% daily ({vol60_ann * 100:.2f}% annualised; ratio {vol_ratio:.2f}x)."
        )

    return {
        "return_definition": "daily_simple_return",
        "annualization_convention": "daily_volatility * sqrt(252)",
        "volatility_20": vol20,
        "volatility_20_annualized": vol20_ann,
        "volatility_60": vol60,
        "volatility_60_annualized": vol60_ann,
        "volatility_ratio_20_to_60": vol_ratio,
        "atr_14": atr14,
        "atr_pct_14": atr_pct14,
        "volatility_regime": regime,
        "regime_rule": regime_rule,
        "explanation": explanation,
        "unavailable_metrics": unavailable,
    }


def classify_historical_trend(
    indicators: Dict[str, Optional[float]],
    latest_close: Optional[float],
    observation_count: int,
) -> Dict[str, Any]:
    """
    Deterministically classify historical trend into UPWARD, DOWNWARD, MIXED, or
    INSUFFICIENT_DATA using transparent moving-average, momentum, and return rules.

    Never interprets historical alignment as a future price prediction.
    """
    close = _clean_float(latest_close)
    sma20 = _clean_float(indicators.get("sma_20"))
    sma50 = _clean_float(indicators.get("sma_50"))
    sma200 = _clean_float(indicators.get("sma_200"))
    ema12 = _clean_float(indicators.get("ema_12"))
    ema26 = _clean_float(indicators.get("ema_26"))
    ema50 = _clean_float(indicators.get("ema_50"))
    rsi14 = _clean_float(indicators.get("rsi_14"))
    macd = _clean_float(indicators.get("macd"))
    macd_sig = _clean_float(indicators.get("macd_signal"))
    ret20 = _clean_float(indicators.get("return_20d"))

    track_keys = [
        ("sma_20", sma20), ("sma_50", sma50), ("sma_200", sma200),
        ("ema_12", ema12), ("ema_26", ema26), ("ema_50", ema50),
        ("rsi_14", rsi14), ("macd", macd), ("macd_signal", macd_sig),
        ("return_20d", ret20),
    ]
    unavailable = [k for k, v in track_keys if v is None]

    rules_evaluated: Dict[str, str] = {}
    supporting: List[str] = []
    conflicting: List[str] = []
    contributing: List[str] = []

    # 1. Price vs SMA structure
    avail_smas = [(name, val) for name, val in (("SMA-20", sma20), ("SMA-50", sma50), ("SMA-200", sma200)) if val is not None]
    if close is None or close <= 0.0 or not avail_smas:
        rules_evaluated["price_vs_sma"] = "UNAVAILABLE"
    else:
        contributing.extend(name.lower().replace("-", "_") for name, _ in avail_smas)
        above_all = all(close > v for _, v in avail_smas)
        below_all = all(close < v for _, v in avail_smas)
        ma_vals = [v for _, v in avail_smas]
        stacked_up = all(ma_vals[i] > ma_vals[i + 1] for i in range(len(ma_vals) - 1))
        stacked_dn = all(ma_vals[i] < ma_vals[i + 1] for i in range(len(ma_vals) - 1))
        if above_all and stacked_up:
            rules_evaluated["price_vs_sma"] = "UPWARD"
            supporting.append(
                f"Close ({close:.2f}) trades above all available SMAs in upward order ({', '.join(f'{n}={v:.2f}' for n, v in avail_smas)})."
            )
        elif below_all and stacked_dn:
            rules_evaluated["price_vs_sma"] = "DOWNWARD"
            supporting.append(
                f"Close ({close:.2f}) trades below all available SMAs in downward order ({', '.join(f'{n}={v:.2f}' for n, v in avail_smas)})."
            )
        else:
            rules_evaluated["price_vs_sma"] = "MIXED"
            conflicting.append(
                f"Price ({close:.2f}) and available SMAs ({', '.join(f'{n}={v:.2f}' for n, v in avail_smas)}) are not uniformly aligned."
            )

    # 2. EMA alignment (12, 26, optional 50)
    if ema12 is None or ema26 is None:
        rules_evaluated["ema_structure"] = "UNAVAILABLE"
    else:
        contributing.extend(["ema_12", "ema_26"] + (["ema_50"] if ema50 is not None else []))
        if ema12 > ema26 and (ema50 is None or ema26 > ema50):
            rules_evaluated["ema_structure"] = "UPWARD"
            msg = f"EMA-12 ({ema12:.2f}) exceeds EMA-26 ({ema26:.2f})"
            if ema50 is not None:
                msg += f" above EMA-50 ({ema50:.2f})"
            supporting.append(msg + ".")
        elif ema12 < ema26 and (ema50 is None or ema26 < ema50):
            rules_evaluated["ema_structure"] = "DOWNWARD"
            msg = f"EMA-12 ({ema12:.2f}) is below EMA-26 ({ema26:.2f})"
            if ema50 is not None:
                msg += f" below EMA-50 ({ema50:.2f})"
            supporting.append(msg + ".")
        else:
            rules_evaluated["ema_structure"] = "MIXED"
            conflicting.append(
                f"EMA structure shows partial divergence (EMA-12={ema12:.2f}, EMA-26={ema26:.2f}"
                + (f", EMA-50={ema50:.2f}" if ema50 is not None else "")
                + ")."
            )

    # 3. MACD momentum
    if macd is None or macd_sig is None:
        rules_evaluated["macd_momentum"] = "UNAVAILABLE"
    else:
        contributing.extend(["macd", "macd_signal"])
        if macd > macd_sig and macd > 0.0:
            rules_evaluated["macd_momentum"] = "UPWARD"
            supporting.append(f"MACD ({macd:.2f}) is positive and above Signal ({macd_sig:.2f}).")
        elif macd < macd_sig and macd < 0.0:
            rules_evaluated["macd_momentum"] = "DOWNWARD"
            supporting.append(f"MACD ({macd:.2f}) is negative and below Signal ({macd_sig:.2f}).")
        else:
            rules_evaluated["macd_momentum"] = "MIXED"
            conflicting.append(
                f"MACD ({macd:.2f}) vs Signal ({macd_sig:.2f}) shows mixed momentum/zero-line alignment."
            )

    # 4. RSI & 20-session return confirmation
    if rsi14 is None or ret20 is None:
        rules_evaluated["rsi_and_returns"] = "UNAVAILABLE"
    else:
        contributing.extend(["rsi_14", "return_20d"])
        if rsi14 >= 55.0 and ret20 > 0.0:
            rules_evaluated["rsi_and_returns"] = "UPWARD"
            supporting.append(f"RSI-14 ({rsi14:.2f}) and 20-session return ({ret20 * 100:+.2f}%) reflect upward momentum.")
        elif rsi14 <= 45.0 and ret20 < 0.0:
            rules_evaluated["rsi_and_returns"] = "DOWNWARD"
            supporting.append(f"RSI-14 ({rsi14:.2f}) and 20-session return ({ret20 * 100:+.2f}%) reflect downward pressure.")
        else:
            rules_evaluated["rsi_and_returns"] = "MIXED"
            conflicting.append(
                f"RSI-14 ({rsi14:.2f}) and 20-session return ({ret20 * 100:+.2f}%) are neutral or diverging."
            )

    # Deduplicate contributing list preserving order
    contributing = list(dict.fromkeys(contributing))
    valid_votes = [v for v in rules_evaluated.values() if v != "UNAVAILABLE"]

    if observation_count < MIN_BARS_FOR_TREND_CLASSIFICATION or len(valid_votes) < 3:
        classification = "INSUFFICIENT_DATA"
        explanation = (
            f"Historical trend cannot be classified reliably: requires >= {MIN_BARS_FOR_TREND_CLASSIFICATION} "
            f"sessions and at least 3/4 indicator groups available (observed {observation_count} sessions, "
            f"{len(valid_votes)}/4 groups available). No trend classification was forced."
        )
    else:
        up_votes = valid_votes.count("UPWARD")
        down_votes = valid_votes.count("DOWNWARD")
        if up_votes >= 3 and down_votes == 0:
            classification = "UPWARD"
            explanation = (
                f"Historical indicators show an UPWARD trend ({up_votes}/{len(valid_votes)} indicator groups "
                "aligned upward with zero opposing downward signals). "
                + (" ".join(conflicting) + " " if conflicting else "")
                + "This describes historical market alignment only and is not a future price prediction."
            )
        elif down_votes >= 3 and up_votes == 0:
            classification = "DOWNWARD"
            explanation = (
                f"Historical indicators show a DOWNWARD trend ({down_votes}/{len(valid_votes)} indicator groups "
                "aligned downward with zero opposing upward signals). "
                + (" ".join(conflicting) + " " if conflicting else "")
                + "This describes historical market alignment only and is not a future price prediction."
            )
        else:
            classification = "MIXED"
            # For MIXED trends, populate conflicting_signals cleanly when directional signals oppose
            if up_votes > 0 and down_votes > 0:
                conflicting = supporting + conflicting
                supporting = []
            explanation = (
                f"Historical indicators show MIXED signals ({up_votes} upward, {down_votes} downward, "
                f"{valid_votes.count('MIXED')} neutral/mixed across {len(valid_votes)} evaluated groups). "
                "This describes historical indicator divergence only and is not a future price prediction."
            )

    return {
        "classification": classification,
        "explanation": explanation,
        "contributing_indicators": contributing,
        "supporting_signals": supporting,
        "conflicting_signals": conflicting,
        "unavailable_indicators": unavailable,
        "rules_evaluated": rules_evaluated,
    }


def _condition_entry(
    condition_id: str,
    condition_name: str,
    relationship_type: str,
    required_bars: int,
    observed_bars: int,
    *,
    detected: bool = False,
    state: str = "UNAVAILABLE",
    data_available: bool = False,
    relevant_values: Optional[Dict[str, Any]] = None,
    explanation: str = "",
) -> Dict[str, Any]:
    """Construct a standardized predefined technical condition descriptor."""
    avail_reason = (
        None
        if data_available
        else f"Insufficient or unavailable inputs ({observed_bars} observed, requires >= {required_bars} valid bars)."
    )
    return {
        "condition_id": condition_id,
        "condition_name": condition_name,
        "detected": bool(detected),
        "state": state,
        "relationship_type": relationship_type,
        "relevant_values": relevant_values or {},
        "explanation": explanation or (avail_reason or ""),
        "data_available": bool(data_available),
        "required_bars": int(required_bars),
        "observed_bars": int(observed_bars),
        "availability_reason": avail_reason,
    }


def _eval_price_vs_sma(
    period: int,
    close_val: Optional[float],
    sma_val: Optional[float],
    observed_bars: int,
) -> Dict[str, Any]:
    cid = f"PRICE_VS_SMA_{period}"
    cname = f"Price Relative to SMA {period}"
    if close_val is None or sma_val is None or sma_val <= 0.0:
        return _condition_entry(
            cid, cname, "STATE_RELATIONSHIP", period, observed_bars,
            explanation=f"SMA-{period} requires >= {period} valid trading sessions (observed {observed_bars}).",
        )
    pct_diff = ((close_val / sma_val) - 1.0) * 100.0
    if close_val > sma_val:
        state = f"ABOVE_SMA_{period}"
        detected = True
        desc = f"Latest close ({close_val:.2f}) is above SMA-{period} ({sma_val:.2f}) by {pct_diff:+.2f}%."
    elif close_val < sma_val:
        state = f"BELOW_SMA_{period}"
        detected = True
        desc = f"Latest close ({close_val:.2f}) is below SMA-{period} ({sma_val:.2f}) by {pct_diff:+.2f}%."
    else:
        state = f"AT_SMA_{period}"
        detected = False
        desc = f"Latest close ({close_val:.2f}) equals SMA-{period} ({sma_val:.2f})."
    return _condition_entry(
        cid, cname, "STATE_RELATIONSHIP", period, observed_bars,
        detected=detected,
        state=state,
        data_available=True,
        relevant_values={"close": close_val, f"sma_{period}": sma_val, "pct_difference": _clean_float(pct_diff)},
        explanation=desc + " Historical state relationship only; not a forecast.",
    )


def _eval_sma_cross_condition(
    is_golden: bool,
    sma50: np.ndarray,
    sma200: np.ndarray,
    observed_bars: int,
) -> Dict[str, Any]:
    cid = "GOLDEN_CROSS" if is_golden else "DEATH_CROSS"
    cname = "Golden Cross (SMA 50 above SMA 200)" if is_golden else "Death Cross (SMA 50 below SMA 200)"
    req_bars = 201
    prev_50 = _clean_float(sma50[-2]) if len(sma50) >= 2 else None
    curr_50 = _clean_float(sma50[-1]) if len(sma50) >= 1 else None
    prev_200 = _clean_float(sma200[-2]) if len(sma200) >= 2 else None
    curr_200 = _clean_float(sma200[-1]) if len(sma200) >= 1 else None

    if None in (prev_50, curr_50, prev_200, curr_200):
        return _condition_entry(
            cid, cname, "CROSSOVER_EVENT", req_bars, observed_bars,
            explanation=f"{cname} evaluation requires >= {req_bars} valid bars to compare consecutive SMA-50/SMA-200 values (observed {observed_bars}).",
        )

    rel_vals = {
        "previous_sma_50": prev_50,
        "current_sma_50": curr_50,
        "previous_sma_200": prev_200,
        "current_sma_200": curr_200,
    }
    if is_golden:
        crossed = (prev_50 <= prev_200) and (curr_50 > curr_200)
        ongoing_state = "STATE_SMA50_ABOVE_SMA200" if curr_50 > curr_200 else ("STATE_SMA50_BELOW_SMA200" if curr_50 < curr_200 else "STATE_EQUAL")
        state = "GOLDEN_CROSS_EVENT" if crossed else ongoing_state
        explanation = (
            f"Golden Cross crossover event detected on the latest session: SMA-50 crossed from {prev_50:.2f} (<= SMA-200 {prev_200:.2f}) to {curr_50:.2f} (> SMA-200 {curr_200:.2f})."
            if crossed
            else f"No Golden Cross crossover occurred on the latest session; current state is {ongoing_state} (SMA-50={curr_50:.2f}, SMA-200={curr_200:.2f})."
        )
    else:
        crossed = (prev_50 >= prev_200) and (curr_50 < curr_200)
        ongoing_state = "STATE_SMA50_BELOW_SMA200" if curr_50 < curr_200 else ("STATE_SMA50_ABOVE_SMA200" if curr_50 > curr_200 else "STATE_EQUAL")
        state = "DEATH_CROSS_EVENT" if crossed else ongoing_state
        explanation = (
            f"Death Cross crossover event detected on the latest session: SMA-50 crossed from {prev_50:.2f} (>= SMA-200 {prev_200:.2f}) to {curr_50:.2f} (< SMA-200 {curr_200:.2f})."
            if crossed
            else f"No Death Cross crossover occurred on the latest session; current state is {ongoing_state} (SMA-50={curr_50:.2f}, SMA-200={curr_200:.2f})."
        )

    return _condition_entry(
        cid, cname, "CROSSOVER_EVENT", req_bars, observed_bars,
        detected=crossed,
        state=state,
        data_available=True,
        relevant_values=rel_vals,
        explanation=explanation + " Historical technical measurement only.",
    )


def evaluate_predefined_conditions(
    *,
    close: np.ndarray,
    sma20: np.ndarray,
    sma50: np.ndarray,
    sma200: np.ndarray,
    rsi14: np.ndarray,
    macd_line: np.ndarray,
    macd_signal: np.ndarray,
    bb_upper: np.ndarray,
    bb_middle: np.ndarray,
    bb_lower: np.ndarray,
    volatility_summary: Dict[str, Any],
    observed_bars: int,
) -> List[Dict[str, Any]]:
    """
    Evaluate all 10 predefined non-ML technical conditions deterministically,
    clearly separating consecutive-session crossover events from current-state
    relationships and unavailable warm-up states.
    """
    latest_close = _clean_float(close[-1]) if len(close) >= 1 else None
    latest_sma20 = _clean_float(sma20[-1]) if len(sma20) >= 1 else None
    latest_sma50 = _clean_float(sma50[-1]) if len(sma50) >= 1 else None
    latest_sma200 = _clean_float(sma200[-1]) if len(sma200) >= 1 else None

    conditions: List[Dict[str, Any]] = [
        _eval_price_vs_sma(20, latest_close, latest_sma20, observed_bars),
        _eval_price_vs_sma(50, latest_close, latest_sma50, observed_bars),
        _eval_price_vs_sma(200, latest_close, latest_sma200, observed_bars),
        _eval_sma_cross_condition(True, sma50, sma200, observed_bars),
        _eval_sma_cross_condition(False, sma50, sma200, observed_bars),
    ]

    # 6. MACD Signal-line Crossover
    prev_m = _clean_float(macd_line[-2]) if len(macd_line) >= 2 else None
    curr_m = _clean_float(macd_line[-1]) if len(macd_line) >= 1 else None
    prev_s = _clean_float(macd_signal[-2]) if len(macd_signal) >= 2 else None
    curr_s = _clean_float(macd_signal[-1]) if len(macd_signal) >= 1 else None
    if None in (prev_m, curr_m, prev_s, curr_s):
        conditions.append(_condition_entry(
            "MACD_SIGNAL_CROSSOVER", "MACD Signal-Line Crossover", "CROSSOVER_EVENT", 35, observed_bars,
            explanation=f"MACD Signal-line crossover check requires >= 35 valid sessions (observed {observed_bars}).",
        ))
    else:
        bull_cross = (prev_m <= prev_s) and (curr_m > curr_s)
        bear_cross = (prev_m >= prev_s) and (curr_m < curr_s)
        if bull_cross:
            m_state = "BULLISH_SIGNAL_CROSSOVER_EVENT"
            m_det = True
            m_exp = f"Bullish MACD signal-line crossover occurred on the latest session (MACD moved from {prev_m:.3f} vs Signal {prev_s:.3f} to {curr_m:.3f} > {curr_s:.3f})."
        elif bear_cross:
            m_state = "BEARISH_SIGNAL_CROSSOVER_EVENT"
            m_det = True
            m_exp = f"Bearish MACD signal-line crossover occurred on the latest session (MACD moved from {prev_m:.3f} vs Signal {prev_s:.3f} to {curr_m:.3f} < {curr_s:.3f})."
        else:
            m_det = False
            m_state = "STATE_MACD_ABOVE_SIGNAL" if curr_m > curr_s else ("STATE_MACD_BELOW_SIGNAL" if curr_m < curr_s else "STATE_MACD_EQUAL_SIGNAL")
            m_exp = f"No MACD signal-line crossover occurred on the latest session; ongoing state is {m_state} (MACD={curr_m:.3f}, Signal={curr_s:.3f})."
        conditions.append(_condition_entry(
            "MACD_SIGNAL_CROSSOVER", "MACD Signal-Line Crossover", "CROSSOVER_EVENT", 35, observed_bars,
            detected=m_det,
            state=m_state,
            data_available=True,
            relevant_values={"previous_macd": prev_m, "current_macd": curr_m, "previous_signal": prev_s, "current_signal": curr_s},
            explanation=m_exp,
        ))

    # 7. MACD Zero-line Crossover
    if prev_m is None or curr_m is None:
        conditions.append(_condition_entry(
            "MACD_ZERO_CROSSOVER", "MACD Zero-Line Crossover", "CROSSOVER_EVENT", 27, observed_bars,
            explanation=f"MACD zero-line crossover check requires >= 27 valid sessions (observed {observed_bars}).",
        ))
    else:
        pos_zero = (prev_m <= 0.0) and (curr_m > 0.0)
        neg_zero = (prev_m >= 0.0) and (curr_m < 0.0)
        if pos_zero:
            z_state = "POSITIVE_ZERO_CROSSOVER_EVENT"
            z_det = True
            z_exp = f"Positive MACD zero-line crossover detected on the latest session (MACD moved from {prev_m:.3f} to {curr_m:.3f} > 0)."
        elif neg_zero:
            z_state = "NEGATIVE_ZERO_CROSSOVER_EVENT"
            z_det = True
            z_exp = f"Negative MACD zero-line crossover detected on the latest session (MACD moved from {prev_m:.3f} to {curr_m:.3f} < 0)."
        else:
            z_det = False
            z_state = "STATE_MACD_POSITIVE" if curr_m > 0.0 else ("STATE_MACD_NEGATIVE" if curr_m < 0.0 else "STATE_MACD_ZERO")
            z_exp = f"No MACD zero-line crossover occurred on the latest session; ongoing state is {z_state} (MACD={curr_m:.3f})."
        conditions.append(_condition_entry(
            "MACD_ZERO_CROSSOVER", "MACD Zero-Line Crossover", "CROSSOVER_EVENT", 27, observed_bars,
            detected=z_det,
            state=z_state,
            data_available=True,
            relevant_values={"previous_macd": prev_m, "current_macd": curr_m},
            explanation=z_exp,
        ))

    # 8. RSI Zones (14)
    latest_rsi = _clean_float(rsi14[-1]) if len(rsi14) >= 1 else None
    if latest_rsi is None:
        conditions.append(_condition_entry(
            "RSI_MOMENTUM_ZONE", "RSI Overbought / Oversold / Neutral Zone", "THRESHOLD_ZONE", 15, observed_bars,
            explanation=f"RSI(14) zone classification requires >= 15 valid sessions (observed {observed_bars}).",
        ))
    else:
        if latest_rsi >= 70.0:
            r_state = "OVERBOUGHT"
            r_det = True
            r_exp = f"RSI-14 ({latest_rsi:.2f}) is in the OVERBOUGHT zone (>= 70.0)."
        elif latest_rsi <= 30.0:
            r_state = "OVERSOLD"
            r_det = True
            r_exp = f"RSI-14 ({latest_rsi:.2f}) is in the OVERSOLD zone (<= 30.0)."
        else:
            r_state = "NEUTRAL"
            r_det = False
            r_exp = f"RSI-14 ({latest_rsi:.2f}) is in the NEUTRAL zone (between 30.0 and 70.0)."
        conditions.append(_condition_entry(
            "RSI_MOMENTUM_ZONE", "RSI Overbought / Oversold / Neutral Zone", "THRESHOLD_ZONE", 15, observed_bars,
            detected=r_det,
            state=r_state,
            data_available=True,
            relevant_values={"rsi_14": latest_rsi, "overbought_threshold": 70.0, "oversold_threshold": 30.0},
            explanation=r_exp + " Descriptive momentum measurement only; not a trade signal.",
        ))

    # 9. Bollinger Band Position
    up = _clean_float(bb_upper[-1]) if len(bb_upper) >= 1 else None
    mid = _clean_float(bb_middle[-1]) if len(bb_middle) >= 1 else None
    lo = _clean_float(bb_lower[-1]) if len(bb_lower) >= 1 else None
    if None in (latest_close, up, mid, lo):
        conditions.append(_condition_entry(
            "BOLLINGER_BAND_POSITION", "Bollinger Band Position (20, 2.0)", "THRESHOLD_ZONE", 20, observed_bars,
            explanation=f"Bollinger Band evaluation requires >= 20 valid sessions (observed {observed_bars}).",
        ))
    else:
        band_span = up - lo
        pct_b = _clean_float((latest_close - lo) / band_span) if band_span > 0.0 else None
        if latest_close > up:
            b_state = "ABOVE_UPPER_BAND"
            b_det = True
            b_exp = f"Close ({latest_close:.2f}) is above the upper Bollinger Band ({up:.2f})."
        elif latest_close < lo:
            b_state = "BELOW_LOWER_BAND"
            b_det = True
            b_exp = f"Close ({latest_close:.2f}) is below the lower Bollinger Band ({lo:.2f})."
        else:
            b_state = "WITHIN_BANDS"
            b_det = False
            b_exp = f"Close ({latest_close:.2f}) sits within Bollinger Bands ([{lo:.2f}, {up:.2f}], middle={mid:.2f})."
        conditions.append(_condition_entry(
            "BOLLINGER_BAND_POSITION", "Bollinger Band Position (20, 2.0)", "THRESHOLD_ZONE", 20, observed_bars,
            detected=b_det,
            state=b_state,
            data_available=True,
            relevant_values={"close": latest_close, "bollinger_upper": up, "bollinger_middle": mid, "bollinger_lower": lo, "pct_b": pct_b},
            explanation=b_exp + " Descriptive statistical envelope only.",
        ))

    # 10. Volatility Regime Condition (validated 20D vs 60D ratio rule)
    v_regime = volatility_summary.get("volatility_regime", "UNAVAILABLE")
    v_avail = v_regime != "UNAVAILABLE"
    v_det = v_regime in ("ELEVATED_VS_60D", "LOW_VS_60D")
    conditions.append(_condition_entry(
        "VOLATILITY_REGIME_20D_VS_60D",
        "Historical Volatility Regime (20D vs 60D)",
        "REGIME_CONDITION",
        61,
        observed_bars,
        detected=v_det,
        state=v_regime,
        data_available=v_avail,
        relevant_values={
            "volatility_20": volatility_summary.get("volatility_20"),
            "volatility_20_annualized": volatility_summary.get("volatility_20_annualized"),
            "volatility_60": volatility_summary.get("volatility_60"),
            "volatility_60_annualized": volatility_summary.get("volatility_60_annualized"),
            "volatility_ratio_20_to_60": volatility_summary.get("volatility_ratio_20_to_60"),
            "elevated_threshold": VOLATILITY_ELEVATED_RATIO,
            "low_threshold": VOLATILITY_LOW_RATIO,
        },
        explanation=volatility_summary.get("explanation", ""),
    ))

    return conditions


# ---------------------------------------------------------------------------
# MASTER CORE ENGINE
# ---------------------------------------------------------------------------

def run_technical_analysis(
    records_or_df: Union[pd.DataFrame, Sequence[Dict[str, Any]]],
    min_observations: int = MIN_OBSERVATIONS_FOR_ANALYSIS,
    include_series: bool = False,
    series_limit: Optional[int] = None,
) -> Dict[str, Any]:
    """
    Validate OHLCV series and compute deterministic technical indicators,
    historical trend classification, enhanced volatility measurements, and
    predefined technical conditions (strictly non-ML).

    When `include_series=True`, also returns chronological OHLCV and indicator
    time-series rows (`chart_series` and `chart_series_metadata`) computed from
    the exact same adjusted OHLCV arrays without duplicate formulas.
    """
    df, warnings = validate_and_prepare_ohlcv(records_or_df, min_observations=min_observations)
    n_obs = len(df)

    o = df["open"].to_numpy(dtype=np.float64)
    h = df["high"].to_numpy(dtype=np.float64)
    l = df["low"].to_numpy(dtype=np.float64)
    c = df["close"].to_numpy(dtype=np.float64)
    v = df["volume"].to_numpy(dtype=np.float64)

    sma20 = compute_sma_series(c, 20)
    sma50 = compute_sma_series(c, 50)
    sma200 = compute_sma_series(c, 200)
    ema12 = compute_ema_series(c, 12)
    ema26 = compute_ema_series(c, 26)
    ema50 = compute_ema_series(c, 50)
    rsi14 = compute_rsi_series(c, 14)
    macd_line, macd_sig, macd_hist = compute_macd_series(c, 12, 26, 9)
    bb_mid, bb_upper, bb_lower = compute_bollinger_series(c, 20, 2.0)
    atr14 = compute_atr_series(h, l, c, 14)
    vol20 = compute_volatility_series(c, 20)
    vol60 = compute_volatility_series(c, 60)

    clean_vol20 = _clean_float(vol20[-1])
    clean_vol60 = _clean_float(vol60[-1])
    clean_atr14 = _clean_float(atr14[-1])
    latest_close = float(c[-1])

    if include_series:
        vol20_ann_arr = vol20 * ANNUALIZATION_FACTOR
        vol60_ann_arr = vol60 * ANNUALIZATION_FACTOR
        ret1_arr = compute_trailing_return_series(c, 1)
        ret5_arr = compute_trailing_return_series(c, 5)
        ret20_arr = compute_trailing_return_series(c, 20)
        daily_ret_latest = _clean_float(ret1_arr[-1])
        ret_5d_latest = _clean_float(ret5_arr[-1])
        ret_20d_latest = _clean_float(ret20_arr[-1])
    else:
        daily_ret_latest = compute_trailing_return(c, 1)
        ret_5d_latest = compute_trailing_return(c, 5)
        ret_20d_latest = compute_trailing_return(c, 20)

    indicators: Dict[str, Optional[float]] = {
        "sma_20": _clean_float(sma20[-1]),
        "sma_50": _clean_float(sma50[-1]),
        "sma_200": _clean_float(sma200[-1]),
        "ema_12": _clean_float(ema12[-1]),
        "ema_26": _clean_float(ema26[-1]),
        "ema_50": _clean_float(ema50[-1]),
        "rsi_14": _clean_float(rsi14[-1]),
        "macd": _clean_float(macd_line[-1]),
        "macd_signal": _clean_float(macd_sig[-1]),
        "macd_histogram": _clean_float(macd_hist[-1]),
        "bollinger_middle": _clean_float(bb_mid[-1]),
        "bollinger_upper": _clean_float(bb_upper[-1]),
        "bollinger_lower": _clean_float(bb_lower[-1]),
        "atr_14": clean_atr14,
        "atr_pct_14": _clean_float(clean_atr14 / latest_close) if (clean_atr14 is not None and latest_close > 0.0) else None,
        "volatility_20": clean_vol20,
        "volatility_20_annualized": annualize_volatility(clean_vol20),
        "volatility_60": clean_vol60,
        "volatility_60_annualized": annualize_volatility(clean_vol60),
        "daily_return": daily_ret_latest,
        "return_5d": ret_5d_latest,
        "return_20d": ret_20d_latest,
    }

    availability: Dict[str, Dict[str, Any]] = {}
    unavailable_names: List[str] = []
    for ind_name, val in indicators.items():
        req_bars = INDICATOR_WARMUP_REQUIREMENTS[ind_name]
        is_avail = val is not None
        if not is_avail:
            unavailable_names.append(ind_name)
        availability[ind_name] = {
            "available": is_avail,
            "required_bars": req_bars,
            "observed_bars": n_obs,
            "reason": None if is_avail else f"Insufficient observations ({n_obs} < {req_bars} required)",
        }

    if unavailable_names:
        warnings.append(
            f"Some longer-horizon indicators were unavailable due to observation count ({n_obs}): "
            f"{', '.join(unavailable_names)}."
        )

    latest_vol = float(v[-1])
    if latest_vol == 0.0:
        warnings.append("Latest trading session reported zero volume.")

    latest_bar = {
        "date": str(df["date"].iloc[-1]),
        "open": float(o[-1]),
        "high": float(h[-1]),
        "low": float(l[-1]),
        "close": latest_close,
        "volume": int(round(latest_vol)),
    }

    volatility_summary = build_volatility_summary(indicators, n_obs)
    trend_analysis = classify_historical_trend(indicators, latest_close, n_obs)
    technical_conditions = evaluate_predefined_conditions(
        close=c,
        sma20=sma20,
        sma50=sma50,
        sma200=sma200,
        rsi14=rsi14,
        macd_line=macd_line,
        macd_signal=macd_sig,
        bb_upper=bb_upper,
        bb_middle=bb_mid,
        bb_lower=bb_lower,
        volatility_summary=volatility_summary,
        observed_bars=n_obs,
    )

    result: Dict[str, Any] = {
        "observation_count": n_obs,
        "historical_date_range": {
            "start_date": str(df["date"].iloc[0]),
            "end_date": str(df["date"].iloc[-1]),
        },
        "latest_market_values": latest_bar,
        "indicators": indicators,
        "indicator_availability": availability,
        "trend_analysis": trend_analysis,
        "volatility_summary": volatility_summary,
        "technical_conditions": technical_conditions,
        "validation_warnings": warnings,
    }

    if include_series:
        chart_series, chart_series_meta = build_chart_series(
            dates=df["date"].tolist(),
            o=o,
            h=h,
            l=l,
            c=c,
            v=v,
            series_arrays={
                "sma_20": sma20,
                "sma_50": sma50,
                "sma_200": sma200,
                "ema_12": ema12,
                "ema_26": ema26,
                "ema_50": ema50,
                "rsi_14": rsi14,
                "macd": macd_line,
                "macd_signal": macd_sig,
                "macd_histogram": macd_hist,
                "bollinger_upper": bb_upper,
                "bollinger_middle": bb_mid,
                "bollinger_lower": bb_lower,
                "atr_14": atr14,
                "volatility_20": vol20,
                "volatility_20_annualized": vol20_ann_arr,
                "volatility_60": vol60,
                "volatility_60_annualized": vol60_ann_arr,
                "daily_return": ret1_arr,
                "return_5d": ret5_arr,
                "return_20d": ret20_arr,
            },
            series_limit=series_limit,
        )
        result["chart_series"] = chart_series
        result["chart_series_metadata"] = chart_series_meta

    return result
