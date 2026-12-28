"""
ml_forecasting.py
=================
Production inference loader and trajectory generator for the validated Task 12.43
ML Stock Price Forecasting artifacts:
  - 1w (5 sessions):  `ml10_histgb_l1_all75_h5.joblib` (`HistGradientBoostingRegressor` L1, All 76 features)
  - 1m (21 sessions): `ml7_lightgbm_huber_stat_h21.joblib` (`LGBMRegressor` Huber, Stationary 49 features)

Design & Safety Guarantees:
  - Strictly read-only artifact consumption with SHA256 verification (never retrains or mutates weights).
  - Exact feature order, preprocessing (`tr_pred_mean`, `shrink_c`, optional scaler/clip), and
    calibrated conformal multipliers (`q80_scale`, `q95_scale`) loaded directly from the validated bundles.
  - Anchor interpolation for 1m (`[0, 1, 5, 10, 15, 21]`) via PCHIP (`scipy.interpolate.PchipInterpolator`,
    deterministic piecewise-linear `np.interp` fallback if SciPy unavailable) in log-return space.
  - Raises `MLFallbackError(reason_code, message)` whenever dependencies, artifacts, hashes,
    features, or external market context are missing/invalid so `forecasting.py` falls back atomically to M1.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

try:
    from ml.technical_agent.price_features import (
        MIN_BARS_FOR_ML_ALL75,
        MIN_BARS_FOR_ML_STAT49,
        PRICE_FEATURES,
        STATIONARY_FEATURES,
        compute_single_stock_price_features,
    )
except ImportError:
    from backend.ml.technical_agent.price_features import (
        MIN_BARS_FOR_ML_ALL75,
        MIN_BARS_FOR_ML_STAT49,
        PRICE_FEATURES,
        STATIONARY_FEATURES,
        compute_single_stock_price_features,
    )

Z_80 = 1.2815515655446004
Z_95 = 1.959963984540054
EWMA_VOL_SPAN = 30
FIT_WINDOW_BARS = 253
MAX_ABS_CUM_LOGRET = 0.35

_ARTIFACTS_ROOT = (
    Path(__file__).resolve().parent
    / "experiments"
    / "task12_43_price_forecasting"
    / "artifacts"
)

ML_MODEL_REGISTRY: Dict[str, Dict[str, Any]] = {
    "1w": {
        "artifact_path": _ARTIFACTS_ROOT / "ml10_histgb_l1_all75_h5.joblib",
        "expected_sha256": "58bdcab6bb5dad30ca63fccd66d2d91e7556558179522b7e5090dfa0560d0e55",
        "method_id": "ML10_HistGB_L1_All75",
        "method_name": "HistGradientBoosting L1 Multi-Step Log-Return Model (76 Causal Features)",
        "model_version": "task12_43-hgb-l1-1w-v1.0",
        "prediction_method": "direct_multistep_log_return_ml",
        "required_features": PRICE_FEATURES,
        "min_bars": MIN_BARS_FOR_ML_ALL75,
        "horizon_sessions": 5,
        "anchor_steps": [1, 2, 3, 4, 5],
        "offline_benchmark": {
            "sessions": 5,
            "origins_evaluated": 18398,
            "stocks_evaluated": 77,
            "mae": 40.5133,
            "rmse": 138.6845,
            "mase_vs_naive": 0.99698,
            "path_mase_vs_naive": 0.99745,
            "oos_corr": 0.06415,
            "directional_accuracy_pct": 51.98,
            "picp_80": 0.7880,
            "picp_95": 0.9456,
            "folds_beat_b0": "3/3",
            "folds_beat_m1": "3/3",
            "fold3_mase": 0.99660,
            "stocks_beat_b0": "67/77",
            "orig10_beat_b0": "10/10",
            "gates_passed": "6/6",
        },
    },
    "1m": {
        "artifact_path": _ARTIFACTS_ROOT / "ml7_lightgbm_huber_stat_h21.joblib",
        "expected_sha256": "58821eee1175fff50c6d68c331c179d969b9e28827a0a49f952c908bd633706d",
        "method_id": "ML7_LightGBM_Huber_Stat",
        "method_name": "LightGBM Huber Anchor-Interpolated Log-Return Model (49 Stationary Features)",
        "model_version": "task12_43-lgbm-huber-1m-v1.0",
        "prediction_method": "anchor_pchip_interpolated_log_return_ml",
        "required_features": STATIONARY_FEATURES,
        "min_bars": MIN_BARS_FOR_ML_STAT49,
        "horizon_sessions": 21,
        "anchor_steps": [1, 5, 10, 15, 21],
        "offline_benchmark": {
            "sessions": 21,
            "origins_evaluated": 4350,
            "stocks_evaluated": 77,
            "mae": 84.4042,
            "rmse": 278.0031,
            "mase_vs_naive": 0.99012,
            "path_mase_vs_naive": 0.99564,
            "oos_corr": 0.14763,
            "directional_accuracy_pct": 55.01,
            "picp_80": 0.7940,
            "picp_95": 0.9402,
            "folds_beat_b0": "3/3",
            "folds_beat_m1": "3/3",
            "fold3_mase": 0.99648,
            "stocks_beat_b0": "62/77",
            "orig10_beat_b0": "9/10",
            "gates_passed": "6/6",
        },
    },
}

_BUNDLE_CACHE_LOCK = threading.Lock()
_BUNDLE_CACHE: Dict[str, Dict[str, Any]] = {}


class MLFallbackError(RuntimeError):
    """Structured exception indicating ML inference could not run and M1 fallback must execute."""

    def __init__(self, reason_code: str, message: str):
        self.reason_code = reason_code
        self.full_reason = f"{reason_code}: {message}"
        super().__init__(self.full_reason)


def clear_ml_bundle_cache() -> None:
    """Clear in-process cached artifact bundles (primarily for unit testing)."""
    with _BUNDLE_CACHE_LOCK:
        _BUNDLE_CACHE.clear()


def _load_validated_bundle(horizon_code: str) -> Dict[str, Any]:
    if horizon_code not in ML_MODEL_REGISTRY:
        raise MLFallbackError("UNSUPPORTED_HORIZON", f"No ML artifact configured for horizon '{horizon_code}'.")

    with _BUNDLE_CACHE_LOCK:
        if horizon_code in _BUNDLE_CACHE:
            return _BUNDLE_CACHE[horizon_code]

        cfg = ML_MODEL_REGISTRY[horizon_code]
        path: Path = cfg["artifact_path"]
        if not path.exists():
            raise MLFallbackError("ARTIFACT_NOT_FOUND", f"Validated model artifact not found at '{path}'.")

        try:
            sha = hashlib.sha256(path.read_bytes()).hexdigest()
        except OSError as exc:
            raise MLFallbackError("ARTIFACT_READ_ERROR", f"Unable to read model artifact '{path.name}': {exc}") from exc

        if sha != cfg["expected_sha256"]:
            raise MLFallbackError(
                "ARTIFACT_CHECKSUM_MISMATCH",
                f"SHA256 mismatch for '{path.name}' (expected {cfg['expected_sha256'][:12]}, got {sha[:12]}).",
            )

        try:
            import joblib  # noqa: PLC0415
        except Exception as exc:
            raise MLFallbackError("DEPENDENCY_MISSING", f"joblib unavailable: {exc}") from exc

        try:
            bundle = joblib.load(path)
        except Exception as exc:
            raise MLFallbackError("ARTIFACT_DESERIALIZATION_FAILED", f"Failed to load '{path.name}': {exc}") from exc

        if not isinstance(bundle, dict) or "step_bundles" not in bundle:
            raise MLFallbackError("INVALID_ARTIFACT_SCHEMA", f"Artifact '{path.name}' missing 'step_bundles'.")

        for step_k in cfg["anchor_steps"]:
            if step_k not in bundle["step_bundles"]:
                raise MLFallbackError("INVALID_ARTIFACT_SCHEMA", f"Artifact '{path.name}' missing anchor step {step_k}.")
            sb = bundle["step_bundles"][step_k]
            if list(sb.get("features", [])) != list(cfg["required_features"]):
                raise MLFallbackError(
                    "FEATURE_SCHEMA_MISMATCH",
                    f"Feature schema mismatch on step {step_k} of '{path.name}'.",
                )

        _BUNDLE_CACHE[horizon_code] = bundle
        return bundle


def _predict_step_batch(step_bundle: Dict[str, Any], feat_df: pd.DataFrame) -> np.ndarray:
    req_cols = list(step_bundle["features"])
    X_raw = feat_df[req_cols].to_numpy(dtype=np.float64)
    if not np.isfinite(X_raw).all():
        raise MLFallbackError("NON_FINITE_FEATURES", "Input feature matrix contains NaN or Inf values.")

    if step_bundle.get("scaled") and step_bundle.get("scaler") is not None:
        X = step_bundle["scaler"].transform(np.clip(X_raw, step_bundle["lo"], step_bundle["hi"]))
    else:
        X = X_raw

    raw_pred = np.asarray(step_bundle["model"].predict(X), dtype=np.float64)
    centered = raw_pred - float(step_bundle["tr_pred_mean"])
    y_hat = np.clip(float(step_bundle["shrink_c"]) * centered, -MAX_ABS_CUM_LOGRET, MAX_ABS_CUM_LOGRET)
    if not np.isfinite(y_hat).all():
        raise MLFallbackError("INVALID_MODEL_OUTPUT", "ML model produced non-finite return predictions.")
    return y_hat


def _interpolate_anchor_curve(
    anchor_steps: List[int],
    anchor_y: np.ndarray,
    anchor_q80: np.ndarray,
    anchor_q95: np.ndarray,
    total_sessions: int,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, str]:
    """
    Map trained anchor log-returns onto daily steps 1..total_sessions:
      - Exact direct values when anchor_steps == [1..total_sessions] (1w).
      - Monotone shape-preserving PCHIP interpolation over [0, 1, 5, 10, 15, 21] -> [1..21] for 1m,
        preserving exact ML predictions at every trained anchor day (1, 5, 10, 15, 21).
    """
    if anchor_steps == list(range(1, total_sessions + 1)):
        return anchor_y.copy(), anchor_q80.copy(), anchor_q95.copy(), "direct_multistep"

    x_nodes = np.array([0.0] + [float(k) for k in anchor_steps], dtype=np.float64)
    y_nodes = np.concatenate([[0.0], anchor_y.astype(np.float64)])
    target_x = np.arange(1, total_sessions + 1, dtype=np.float64)

    interp_kind = "pchip_log_return"
    try:
        from scipy.interpolate import PchipInterpolator  # noqa: PLC0415

        pchip = PchipInterpolator(x_nodes, y_nodes, extrapolate=False)
        y_daily = np.asarray(pchip(target_x), dtype=np.float64)
    except Exception:
        interp_kind = "piecewise_linear_log_return"
        y_daily = np.interp(target_x, x_nodes, y_nodes)

    y_daily = np.clip(y_daily, -MAX_ABS_CUM_LOGRET, MAX_ABS_CUM_LOGRET)

    # Interpolate calibrated conformal interval scales smoothly across trained anchors
    anc_x = np.array([float(k) for k in anchor_steps], dtype=np.float64)
    q80_daily = np.interp(target_x, anc_x, anchor_q80)
    q95_daily = np.interp(target_x, anc_x, anchor_q95)
    return y_daily, q80_daily, q95_daily, interp_kind


def _evaluate_ml_in_window(
    feat_df: pd.DataFrame,
    closes: np.ndarray,
    horizon_sessions: int,
    endpoint_bundle: Dict[str, Any],
    req_features: List[str],
    offline_ref: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Evaluate the already-loaded ML endpoint bundle causally across valid trailing
    in-window origins (zero refitting, zero future leakage). Falls back gracefully
    to offline Task 12.43 benchmark summary if fewer than 5 valid origins exist.
    """
    n = len(closes)
    ewma_daily_arr = feat_df["ewma_daily_sig"].to_numpy(dtype=np.float64)
    finite_mask = np.isfinite(feat_df[req_features].to_numpy(dtype=np.float64)).all(axis=1)
    q80 = float(endpoint_bundle["q80_scale"])
    q95 = float(endpoint_bundle["q95_scale"])

    candidate_origins: List[int] = []
    idx = n - 1 - horizon_sessions
    while idx >= 0 and len(candidate_origins) < 30:
        if finite_mask[idx] and np.isfinite(ewma_daily_arr[idx]):
            candidate_origins.append(idx)
        idx -= horizon_sessions
    candidate_origins.reverse()

    if len(candidate_origins) < 5:
        return {
            "evaluation_scope": f"Task 12.43 Walk-Forward Benchmark ({offline_ref['stocks_evaluated']} NSE Equities, Date<=2022-06-24)",
            "validation_sample_count": int(offline_ref["origins_evaluated"]),
            "mae": offline_ref["mae"],
            "rmse": offline_ref["rmse"],
            "mase": offline_ref["mase_vs_naive"],
            "directional_accuracy": offline_ref["directional_accuracy_pct"],
            "coverage_80_pct": round(offline_ref["picp_80"] * 100.0, 1),
            "coverage_95_pct": round(offline_ref["picp_95"] * 100.0, 1),
            "baseline_comparison_note": (
                f"Insufficient in-window ML origins ({len(candidate_origins)}); reporting verified "
                f"Task 12.43 walk-forward metrics (MASE={offline_ref['mase_vs_naive']:.5f} vs naive=1.0000, "
                f"folds_beat_b0={offline_ref['folds_beat_b0']}, stocks_beat_b0={offline_ref['stocks_beat_b0']})."
            ),
        }

    eval_slice = feat_df.iloc[candidate_origins]
    y_hat = _predict_step_batch(endpoint_bundle, eval_slice)

    abs_errs: List[float] = []
    sq_errs: List[float] = []
    naive_abs_errs: List[float] = []
    dir_hits: List[float] = []
    in80_hits: List[float] = []
    in95_hits: List[float] = []

    sqrt_h = math.sqrt(horizon_sessions)
    for pos, orig_idx in enumerate(candidate_origins):
        spot = float(closes[orig_idx])
        actual = float(closes[orig_idx + horizon_sessions])
        pred = spot * math.exp(float(y_hat[pos]))
        sig_h = max(float(ewma_daily_arr[orig_idx]), 1e-4) * sqrt_h
        l80 = pred * math.exp(-Z_80 * q80 * sig_h)
        u80 = pred * math.exp(Z_80 * q80 * sig_h)
        hw95 = max(Z_95 * q95, Z_80 * q80) * sig_h
        l95 = pred * math.exp(-hw95)
        u95 = pred * math.exp(hw95)

        abs_errs.append(abs(actual - pred))
        sq_errs.append((actual - pred) ** 2)
        naive_abs_errs.append(abs(actual - spot))
        dir_hits.append(1.0 if ((pred - spot) * (actual - spot) > 0) else 0.0)
        in80_hits.append(1.0 if (l80 <= actual <= u80) else 0.0)
        in95_hits.append(1.0 if (l95 <= actual <= u95) else 0.0)

    mae = float(np.mean(abs_errs))
    rmse = float(np.sqrt(np.mean(sq_errs)))
    naive_mae = float(np.mean(naive_abs_errs))
    mase = mae / naive_mae if naive_mae > 1e-8 else None
    dir_acc = float(np.mean(dir_hits) * 100.0)
    cov80 = float(np.mean(in80_hits) * 100.0)
    cov95 = float(np.mean(in95_hits) * 100.0)

    return {
        "evaluation_scope": (
            f"Current Stock Trailing In-Window Backtest ({len(candidate_origins)} Non-Overlapping Origins; Fixed Artifact Weights)"
        ),
        "validation_sample_count": int(len(candidate_origins)),
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "mase": round(mase, 4) if mase is not None else None,
        "directional_accuracy": round(dir_acc, 1),
        "coverage_80_pct": round(cov80, 1),
        "coverage_95_pct": round(cov95, 1),
        "baseline_comparison_note": (
            f"ML in-window MAE={mae:.2f} vs Naive={naive_mae:.2f} "
            f"(offline Task 12.43 benchmark MASE={offline_ref['mase_vs_naive']:.5f}, "
            f"folds={offline_ref['folds_beat_b0']}, stocks={offline_ref['stocks_beat_b0']})."
        ),
    }


def generate_ml_price_forecast(
    prepared_df: pd.DataFrame,
    *,
    horizon_code: str,
    market_context: Dict[str, Any],
    future_dates: List[str],
    history_window_bars: Optional[int],
    mandatory_disclaimer: str,
) -> Dict[str, Any]:
    """
    Generate live ML price trajectory and calibrated 80%/95% intervals using the
    validated Task 12.43 artifact for `horizon_code` ('1w' or '1m').
    Raises MLFallbackError cleanly on any validation/loading/dependency gap.
    """
    if horizon_code not in ML_MODEL_REGISTRY:
        raise MLFallbackError("UNSUPPORTED_HORIZON", f"Unsupported ML horizon '{horizon_code}'.")

    if not market_context or not market_context.get("eligible_for_ml"):
        reason = (market_context or {}).get("fallback_reason") or "MISSING_MARKET_CONTEXT: Required NSE market context unavailable."
        code = reason.split(":", 1)[0].strip() if ":" in reason else "MISSING_MARKET_CONTEXT"
        msg = reason.split(":", 1)[1].strip() if ":" in reason else reason
        raise MLFallbackError(code, msg)

    cfg = ML_MODEL_REGISTRY[horizon_code]
    obs_count = int(len(prepared_df))
    if obs_count < cfg["min_bars"]:
        raise MLFallbackError(
            "INSUFFICIENT_HISTORY_FOR_ML",
            f"ML model '{cfg['method_id']}' requires >= {cfg['min_bars']} bars; got {obs_count}.",
        )

    nifty_df = market_context.get("nifty_df")
    vix_df = market_context.get("vix_df")
    sector_df = market_context.get("sector_df")
    sector_symbol = str(market_context.get("sector_index_symbol") or "^NSEI")
    if nifty_df is None or vix_df is None or len(nifty_df) == 0 or len(vix_df) == 0:
        raise MLFallbackError("MISSING_MARKET_CONTEXT", "NIFTY 50 or India VIX dataframe is empty.")

    bundle = _load_validated_bundle(horizon_code)

    feat_df = compute_single_stock_price_features(
        prepared_df,
        nifty_df=nifty_df,
        vix_df=vix_df,
        sector_df=sector_df,
        already_adjusted=True,
    )

    latest_row = feat_df.iloc[-1:]
    req_features = list(cfg["required_features"])
    latest_vals = latest_row[req_features].to_numpy(dtype=np.float64)
    if not np.isfinite(latest_vals).all():
        missing_names = [req_features[i] for i, ok in enumerate(np.isfinite(latest_vals[0])) if not ok]
        raise MLFallbackError(
            "FEATURE_VALIDATION_FAILED",
            f"Latest bar contains non-finite ML feature(s): {', '.join(missing_names[:6])}.",
        )

    ewma_daily_sig = float(latest_row["ewma_daily_sig"].iloc[0])
    if not np.isfinite(ewma_daily_sig) or ewma_daily_sig <= 0.0:
        raise MLFallbackError("FEATURE_VALIDATION_FAILED", "Invalid EWMA daily volatility estimate.")

    anchor_steps: List[int] = list(cfg["anchor_steps"])
    anchor_y: List[float] = []
    anchor_q80: List[float] = []
    anchor_q95: List[float] = []
    for k in anchor_steps:
        sb = bundle["step_bundles"][k]
        y_k = float(_predict_step_batch(sb, latest_row)[0])
        anchor_y.append(y_k)
        anchor_q80.append(float(sb["q80_scale"]))
        anchor_q95.append(float(sb["q95_scale"]))

    horizon_sessions = int(cfg["horizon_sessions"])
    y_daily, q80_daily, q95_daily, interp_kind = _interpolate_anchor_curve(
        anchor_steps=anchor_steps,
        anchor_y=np.array(anchor_y, dtype=np.float64),
        anchor_q80=np.array(anchor_q80, dtype=np.float64),
        anchor_q95=np.array(anchor_q95, dtype=np.float64),
        total_sessions=horizon_sessions,
    )

    dates = prepared_df["date"].astype(str).tolist()
    closes = prepared_df["close"].to_numpy(dtype=np.float64)
    cutoff_date = dates[-1]
    cutoff_close = float(closes[-1])

    forecast_points: List[Dict[str, Any]] = []
    prev_w80 = 0.0
    prev_w95 = 0.0
    for i in range(horizon_sessions):
        step_num = i + 1
        y_k = float(y_daily[i])
        pt_raw = cutoff_close * math.exp(y_k)
        sig_k = ewma_daily_sig * math.sqrt(step_num)
        hw80 = Z_80 * float(q80_daily[i]) * sig_k
        hw95 = max(Z_95 * float(q95_daily[i]), Z_80 * float(q80_daily[i])) * sig_k

        lo80_raw = pt_raw * math.exp(-hw80)
        hi80_raw = pt_raw * math.exp(hw80)
        lo95_raw = pt_raw * math.exp(-hw95)
        hi95_raw = pt_raw * math.exp(hw95)

        # Guarantee monotone uncertainty expansion even under step-wise downward curve curvature
        if (hi80_raw - lo80_raw) <= prev_w80 * 1.0001 and pt_raw > 0:
            half80 = max(prev_w80 * 0.5005, (hi80_raw - lo80_raw) * 0.5)
            lo80_raw = max(1e-4, pt_raw - half80)
            hi80_raw = pt_raw + half80
        if (hi95_raw - lo95_raw) <= max(prev_w95 * 1.0001, (hi80_raw - lo80_raw) * 1.001) and pt_raw > 0:
            half95 = max(prev_w95 * 0.5005, (hi80_raw - lo80_raw) * 0.501, (hi95_raw - lo95_raw) * 0.5)
            lo95_raw = max(1e-4, pt_raw - half95)
            hi95_raw = pt_raw + half95

        lo95 = round(float(max(1e-4, lo95_raw)), 4)
        lo80 = round(float(max(lo95, min(lo80_raw, pt_raw))), 4)
        pt_est = round(float(pt_raw), 4)
        hi80 = round(float(max(pt_est, hi80_raw)), 4)
        hi95 = round(float(max(hi80, hi95_raw)), 4)

        prev_w80 = hi80 - lo80
        prev_w95 = hi95 - lo95

        forecast_points.append({
            "step": step_num,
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

    offline_ref = dict(cfg["offline_benchmark"])
    eval_metrics = _evaluate_ml_in_window(
        feat_df=feat_df,
        closes=closes,
        horizon_sessions=horizon_sessions,
        endpoint_bundle=bundle["step_bundles"][horizon_sessions],
        req_features=req_features,
        offline_ref=offline_ref,
    )

    interp_note = (
        "All 5 daily trading sessions predicted directly by per-step ML regressors."
        if horizon_code == "1w"
        else f"ML anchor log-returns predicted at sessions {anchor_steps} and interpolated across days 1..21 via {interp_kind}."
    )

    return {
        "analysis_mode": "ml_forecasting_probabilistic",
        "forecast_status": "AVAILABLE",
        "mandatory_disclaimer": mandatory_disclaimer,
        "horizon_code": horizon_code,
        "horizon_trading_sessions": horizon_sessions,
        "historical_data_cutoff": cutoff_date,
        "forecast_target_dates": future_dates,
        "method": {
            "method_id": cfg["method_id"],
            "method_name": cfg["method_name"],
            "model_version": cfg["model_version"],
            "model_kind": "trained_ml",
            "horizon": horizon_code,
            "prediction_method": cfg["prediction_method"],
            "fallback_reason": None,
            "training_data_cutoff": "2022-06-24",
            "ml_gate_outcome": "VALIDATED ML CHAMPION (TASK 12.43 G1-G6 PASSED)",
            "prediction_intervals": ["80%", "95%"],
            "method_explanation": (
                f"{cfg['method_name']} conditioned on stock OHLCV, NIFTY 50 (^NSEI), India VIX (^INDIAVIX), "
                f"and mapped sector index ({sector_symbol}). {interp_note} "
                f"Uncertainty bands apply EWMA daily volatility (sigma={ewma_daily_sig*100:.2f}%/day, span={EWMA_VOL_SPAN}) "
                f"scaled by inner-CV calibrated conformal quantiles (end 80%={q80_daily[-1]:.2f}x, 95%={q95_daily[-1]:.2f}x). "
                f"Offline Task 12.43 walk-forward validation (77 NSE equities, Date<=2022-06-24): "
                f"MASE={offline_ref['mase_vs_naive']:.5f}, Folds beat Naive={offline_ref['folds_beat_b0']}, "
                f"Stocks beat Naive={offline_ref['stocks_beat_b0']}, 95% coverage={offline_ref['picp_95']*100:.2f}%."
            ),
            "phase_e_benchmark": {
                **offline_ref,
                "interpolation_method": interp_kind,
                "anchor_steps": anchor_steps,
                "nse_context_symbols": ["^NSEI", "^INDIAVIX", sector_symbol],
                "cross_sectional_rank_mode": "single_stock_neutral_zero",
            },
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
            "Cross-sectional peer rank features (cs_rank_*) default to neutral median (0.0) during single-stock live inference.",
            "ML estimates rely strictly on historical adjusted market/index patterns up to cutoff date; unanticipated earnings, policy, or macro shocks cannot be predicted from historical prices.",
            "Target dates exclude weekends but cannot account for unannounced exchange holiday closures.",
        ],
    }
