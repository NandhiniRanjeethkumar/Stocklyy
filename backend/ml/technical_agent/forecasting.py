"""
forecasting.py
--------------
Deterministic statistical stock-price forecasting engine backed by the Task 12.31
Phase E chronological walk-forward evaluation (Method M1: Shrunk Log-Return Drift
with EWMA Volatility and Causal Conformal Interval Calibration).

Design Rules:
  - Consumes already-validated adjusted OHLCV DataFrames from core.validate_and_prepare_ohlcv.
  - Zero network calls, zero file I/O, zero closed TEST dataset access.
  - Zero future-data leakage: parameter fit, EWMA volatility, and conformal quantiles
    only examine historical closes strictly <= cutoff date.
  - Strictly enforces horizon session definitions (1w = 5 sessions, 1m = 21 sessions)
    and interval ordering invariant (0 < lower_95 <= lower_80 <= point <= upper_80 <= upper_95).
"""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
import math
from typing import Any, Dict, List, Optional, Tuple
import numpy as np
import pandas as pd

try:
    from ml.technical_agent.core import OHLCVValidationError
except ImportError:
    from backend.ml.technical_agent.core import OHLCVValidationError

logger = logging.getLogger(__name__)


MANDATORY_FORECAST_DISCLAIMER = (
    "IMPORTANT: AI-generated forecasts are estimates based on historical market data and volatility. "
    "They are not guaranteed outcomes. Actual stock prices may differ significantly. "
    "This information is for research purposes only and should not be the sole basis for investment decisions."
)

HORIZON_SESSION_MAP: Dict[str, int] = {
    "1w": 5,
    "1m": 21,
}

HORIZON_MIN_BARS: Dict[str, int] = {
    "1w": 126,
    "1m": 252,
}

DRIFT_SHRINKAGE = 0.25
FIT_WINDOW_BARS = 253
EWMA_VOL_SPAN = 30
Z_80 = 1.2815515655446004
Z_95 = 1.959963984540054

# Verified offline Phase E pooled benchmark provenance (Date <= 2022-06-24 across 10 NSE stocks)
PHASE_E_BENCHMARK_SUMMARY: Dict[str, Dict[str, Any]] = {
    "1w": {
        "sessions": 5,
        "origins_evaluated": 2410,
        "mase_vs_naive": 0.9998,
        "picp_80": 0.7739,
        "picp_95": 0.9212,
    },
    "1m": {
        "sessions": 21,
        "origins_evaluated": 570,
        "mase_vs_naive": 0.9986,
        "picp_80": 0.7860,
        "picp_95": 0.9246,
    },
}


def _ewma_daily_volatility(log_rets: np.ndarray, span: int = EWMA_VOL_SPAN) -> float:
    if len(log_rets) < 10:
        return float(np.std(log_rets, ddof=1)) if len(log_rets) > 1 else 0.015
    lam = 1.0 - 2.0 / (span + 1.0)
    w = np.array(
        [(1.0 - lam) * (lam ** i) for i in range(len(log_rets) - 1, -1, -1)],
        dtype=np.float64,
    )
    w /= w.sum()
    var = float(np.sum(w * (log_rets ** 2)))
    return max(math.sqrt(var), 1e-4)


def _raw_drift_trajectory(
    closes: np.ndarray,
    horizon_sessions: int,
    scale_80: float = 1.0,
    scale_95: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray, float, float]:
    last = float(closes[-1])
    win = closes[-min(len(closes), FIT_WINDOW_BARS):]
    log_rets = np.diff(np.log(win))
    mu = float(np.mean(log_rets)) * DRIFT_SHRINKAGE if len(log_rets) > 0 else 0.0
    sig = _ewma_daily_volatility(log_rets, span=EWMA_VOL_SPAN)

    steps = np.arange(1, horizon_sessions + 1, dtype=np.float64)
    center_log = math.log(last) + steps * mu
    pts = np.exp(center_log)
    s = sig * np.sqrt(steps)

    eff_80 = Z_80 * scale_80
    eff_95 = max(Z_95 * scale_95, eff_80)
    l80 = np.exp(center_log - eff_80 * s)
    u80 = np.exp(center_log + eff_80 * s)
    l95 = np.exp(center_log - eff_95 * s)
    u95 = np.exp(center_log + eff_95 * s)
    return pts, l80, u80, l95, u95, mu, sig


def _causal_conformal_calibration(
    closes: np.ndarray,
    horizon_sessions: int,
    max_calib: int = 30,
) -> Tuple[float, float]:
    """
    Causal rolling-origin conformal interval scaling using strictly completed past horizons
    within `closes` (zero future leakage).
    """
    n = len(closes)
    min_fit = 126
    if n < min_fit + horizon_sessions + 10:
        return 1.0, 1.0

    start_o = max(min_fit, n - horizon_sessions - max_calib * horizon_sessions)
    norm_errs: List[float] = []
    for o in range(start_o, n - horizon_sessions, max(1, horizon_sessions)):
        sub = closes[: o + 1]
        pts, l80, u80, _, _, _, _ = _raw_drift_trajectory(sub, horizon_sessions, 1.0, 1.0)
        pred_h = float(pts[-1])
        half_w = max(
            math.log(max(float(u80[-1]), 1e-6) / max(float(l80[-1]), 1e-6)) / (2.0 * Z_80),
            1e-5,
        )
        actual_h = float(closes[o + horizon_sessions])
        norm_errs.append(abs(math.log(actual_h / pred_h)) / half_w)

    if len(norm_errs) < 8:
        return 1.0, 1.0

    s80 = float(np.clip(np.quantile(norm_errs, 0.80) / Z_80, 0.75, 1.85))
    s95 = float(np.clip(np.quantile(norm_errs, 0.95) / Z_95, 0.75, 2.10))
    return s80, s95


def _next_trading_weekdays(cutoff_date_str: str, count: int) -> List[str]:
    """Project `count` prospective Mon-Fri trading session dates strictly after `cutoff_date_str`."""
    cur = datetime.strptime(cutoff_date_str, "%Y-%m-%d").date()
    dates: List[str] = []
    while len(dates) < count:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            dates.append(cur.strftime("%Y-%m-%d"))
    return dates


def _evaluate_in_window_rolling_origin(
    closes: np.ndarray,
    horizon_sessions: int,
    scale_80: float,
    scale_95: float,
    max_origins: int = 40,
) -> Dict[str, Any]:
    """
    Run causal in-window walk-forward evaluation across trailing non-overlapping
    origins within the supplied ticker history to compute live MAE, RMSE, MASE,
    directional accuracy, and empirical coverage without fabricating numbers.
    """
    n = len(closes)
    min_fit = 63
    if n < min_fit + horizon_sessions + 3:
        return {
            "evaluation_scope": "strict_chronological_rolling_origin_on_ticker_history",
            "validation_sample_count": 0,
            "mae": None,
            "rmse": None,
            "mase": None,
            "directional_accuracy": None,
            "coverage_80_pct": None,
            "coverage_95_pct": None,
            "baseline_comparison_note": "Insufficient sample origins for on-demand backtest; refer to Phase E offline validation metrics.",
        }

    start_o = max(min_fit, n - horizon_sessions - max_origins * horizon_sessions)
    aes: List[float] = []
    ses: List[float] = []
    naive_aes: List[float] = []
    dirs: List[float] = []
    in80s: List[float] = []
    in95s: List[float] = []

    for o in range(start_o, n - horizon_sessions, horizon_sessions):
        sub = closes[: o + 1]
        pts, l80, u80, l95, u95, _, _ = _raw_drift_trajectory(
            sub, horizon_sessions, scale_80, scale_95
        )
        pred_h = float(pts[-1])
        actual_h = float(closes[o + horizon_sessions])
        spot = float(sub[-1])

        aes.append(abs(actual_h - pred_h))
        ses.append((actual_h - pred_h) ** 2)
        naive_aes.append(abs(actual_h - spot))
        dirs.append(float((pred_h - spot) * (actual_h - spot) > 0 or (pred_h == spot and actual_h == spot)))
        in80s.append(float(float(l80[-1]) <= actual_h <= float(u80[-1])))
        in95s.append(float(float(l95[-1]) <= actual_h <= float(u95[-1])))

    if not aes:
        return {
            "evaluation_scope": "strict_chronological_rolling_origin_on_ticker_history",
            "validation_sample_count": 0,
            "mae": None,
            "rmse": None,
            "mase": None,
            "directional_accuracy": None,
            "coverage_80_pct": None,
            "coverage_95_pct": None,
            "baseline_comparison_note": "No non-overlapping backtest origins available.",
        }

    mae = float(np.mean(aes))
    rmse = math.sqrt(float(np.mean(ses)))
    naive_mae = float(np.mean(naive_aes))
    mase = mae / naive_mae if naive_mae > 0 else None

    return {
        "evaluation_scope": "strict_chronological_rolling_origin_on_ticker_history",
        "validation_sample_count": len(aes),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mase": round(mase, 4) if mase is not None else None,
        "directional_accuracy": round(float(np.mean(dirs)) * 100.0, 2),
        "coverage_80_pct": round(float(np.mean(in80s)) * 100.0, 2),
        "coverage_95_pct": round(float(np.mean(in95s)) * 100.0, 2),
        "baseline_comparison_note": (
            f"Compared against Naive Persistence (P_t) over {len(aes)} non-overlapping "
            f"{horizon_sessions}-session ticker origins. MASE < 1.0 indicates lower MAE than naive persistence; "
            f"MASE >= 1.0 indicates random-walk parity."
        ),
    }


def generate_probabilistic_forecast(
    prepared_df: pd.DataFrame,
    horizon_code: str = "1w",
    history_window_bars: Optional[int] = 252,
    market_context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Generate probabilistic forecast (1w = 5 sessions, 1m = 21 sessions).

    Attempts the validated Task 12.43 ML price forecasting engine when `market_context`
    is eligible; reverts atomically to M1_Shrunk_LogDrift_Conformal whenever the ML model,
    dependencies, features, or external NSE context are unavailable or invalid.
    """
    code = (horizon_code or "1w").strip().lower()
    if code not in HORIZON_SESSION_MAP:
        raise OHLCVValidationError(
            "INVALID_HORIZON",
            f"Unsupported horizon '{horizon_code}'. Allowed: {', '.join(sorted(HORIZON_SESSION_MAP))}.",
        )

    horizon_sessions = HORIZON_SESSION_MAP[code]
    min_required = HORIZON_MIN_BARS[code]
    obs_count = int(len(prepared_df))
    if obs_count < min_required:
        raise OHLCVValidationError(
            "INSUFFICIENT_HISTORY",
            f"Forecasting '{code}' ({horizon_sessions} sessions) requires at least {min_required} valid trading bars; got {obs_count}.",
        )

    dates = prepared_df["date"].astype(str).tolist()
    closes = prepared_df["close"].to_numpy(dtype=np.float64)
    cutoff_date = dates[-1]
    cutoff_close = float(closes[-1])
    future_dates = _next_trading_weekdays(cutoff_date, horizon_sessions)

    fallback_reason: Optional[str] = None
    if market_context is not None:
        try:
            try:
                from ml.technical_agent.ml_forecasting import (  # noqa: PLC0415
                    MLFallbackError,
                    generate_ml_price_forecast,
                )
            except ImportError:
                from backend.ml.technical_agent.ml_forecasting import (  # noqa: PLC0415
                    MLFallbackError,
                    generate_ml_price_forecast,
                )
            return generate_ml_price_forecast(
                prepared_df,
                horizon_code=code,
                market_context=market_context,
                future_dates=future_dates,
                history_window_bars=history_window_bars,
                mandatory_disclaimer=MANDATORY_FORECAST_DISCLAIMER,
            )
        except MLFallbackError as exc:
            fallback_reason = exc.full_reason
            logger.info("ML forecast fallback to M1 (%s): %s", code, fallback_reason)
        except Exception as exc:
            fallback_reason = f"UNEXPECTED_ML_ERROR: {exc}"
            logger.warning("Unexpected ML forecast failure (%s); reverting to M1: %s", code, exc)
    else:
        fallback_reason = "NO_CONTEXT_PROVIDED: Live NSE market context was not supplied; executed M1 statistical fallback."

    s80, s95 = _causal_conformal_calibration(closes, horizon_sessions)
    pts, l80, u80, l95, u95, mu, sig = _raw_drift_trajectory(
        closes, horizon_sessions, scale_80=s80, scale_95=s95
    )
    forecast_points: List[Dict[str, Any]] = []
    for i in range(horizon_sessions):
        lo95 = round(float(l95[i]), 4)
        lo80 = round(float(l80[i]), 4)
        pt_est = round(float(pts[i]), 4)
        hi80 = round(float(u80[i]), 4)
        hi95 = round(float(u95[i]), 4)
        # Guarantee strict ordering invariants even after rounding
        lo80 = max(lo95, min(lo80, pt_est))
        hi80 = max(pt_est, min(hi80, hi95))
        forecast_points.append({
            "step": i + 1,
            "date": future_dates[i],
            "point_estimate": pt_est,
            "lower_80": lo80,
            "upper_80": hi80,
            "lower_95": lo95,
            "upper_95": hi95,
        })

    hist_slice = (
        prepared_df.iloc[-history_window_bars:]
        if history_window_bars and history_window_bars > 0 and obs_count > history_window_bars
        else prepared_df
    )
    historical_actuals = [
        {"date": str(r.date), "close": round(float(r.close), 4)}
        for r in hist_slice.itertuples(index=False)
    ]

    endpoint = forecast_points[-1]
    expected_pct = ((endpoint["point_estimate"] - cutoff_close) / cutoff_close) * 100.0
    low95_pct = ((endpoint["lower_95"] - cutoff_close) / cutoff_close) * 100.0
    high95_pct = ((endpoint["upper_95"] - cutoff_close) / cutoff_close) * 100.0

    eval_metrics = _evaluate_in_window_rolling_origin(
        closes, horizon_sessions, scale_80=s80, scale_95=s95
    )
    phase_e_ref = PHASE_E_BENCHMARK_SUMMARY[code]

    return {
        "analysis_mode": "statistical_forecasting_probabilistic",
        "forecast_status": "AVAILABLE",
        "mandatory_disclaimer": MANDATORY_FORECAST_DISCLAIMER,
        "horizon_code": code,
        "horizon_trading_sessions": horizon_sessions,
        "historical_data_cutoff": cutoff_date,
        "forecast_target_dates": future_dates,
        "method": {
            "method_id": "M1_Shrunk_LogDrift_Conformal",
            "method_name": "Shrunk Log-Return Drift + EWMA Conformal Intervals",
            "model_version": "m1-phase-e-v1.0",
            "model_kind": "statistical_fallback",
            "horizon": code,
            "prediction_method": "shrunk_log_drift_conformal",
            "fallback_reason": fallback_reason,
            "training_data_cutoff": "2022-06-24",
            "ml_gate_outcome": "NO VALIDATED ML CHAMPION",
            "prediction_intervals": ["80%", "95%"],
            "method_explanation": (
                f"Trailing log-return drift shrunk by {DRIFT_SHRINKAGE:.2f} (mu={mu:.6f}/day) paired with "
                f"EWMA daily volatility (sigma={sig*100:.2f}%/day, span={EWMA_VOL_SPAN}) and causal conformal "
                f"interval multipliers (80%={s80:.2f}x, 95%={s95:.2f}x). "
                f"Offline Phase E validation (Date<=2022-06-24, N={phase_e_ref['origins_evaluated']}): "
                f"MASE={phase_e_ref['mase_vs_naive']:.4f}, 80% coverage={phase_e_ref['picp_80']*100:.1f}%, "
                f"95% coverage={phase_e_ref['picp_95']*100:.1f}%."
            ),
            "phase_e_benchmark": phase_e_ref,
        },
        "historical_actuals": historical_actuals,
        "forecast_points": forecast_points,
        "summary_projection": {
            "cutoff_close": round(cutoff_close, 4),
            "horizon_end_estimate": endpoint["point_estimate"],
            "expected_pct_change": round(expected_pct, 2),
            "interval_95_pct_range": [round(low95_pct, 2), round(high95_pct, 2)],
        },
        "evaluation": eval_metrics,
        "limitations": [
            "Statistical estimates rely strictly on adjusted historical returns and volatility; sudden earnings, macro, or regulatory shocks are not predictable from past prices.",
            "Daily equity return predictability is low relative to random walk; pay primary attention to the widening 80% and 95% uncertainty bands rather than the central line.",
            "Target dates exclude weekends but cannot account for unannounced exchange holiday closures.",
        ],
    }
