"""
live_risk_inference.py
======================
Task 15.4 — Production Inference & Deterministic Risk Estimator Engine for Risk Agent.

Strictly loads ONLY the two Task 15.3 promoted artifacts:
  1. `risk_vol_m3_gjr_lgbm_ensemble_h21.joblib`  (21-session volatility forecast)
  2. `risk_tail_h5_alpha5_m1_gjr_garch_t_evt.joblib` (5-session 5% VaR/CVaR tail risk)

Governance & Safety Guarantees:
  - Rejects loading any unpromoted artifact (`NO USEFUL ML CHAMPION` targets use
    explicitly attributed deterministic calculations or return `unavailable`).
  - Verifies exact SHA256 hash prior to deserializing any artifact.
  - Thread-safe singleton model cache (`_BUNDLE_LOCK`) and macOS-safe single-threaded
    OpenMP/LightGBM (`OMP_NUM_THREADS=1`, `n_jobs=1`).
  - Strictly validates required live input features and history depth (`>= 260` bars).
  - Never substitutes offline 2022 training CSVs as live market/macro observations.
"""

from __future__ import annotations

import os

# Enforce single-threaded native BLAS/OpenMP execution before LightGBM/NumPy usage (macOS safety)
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")

from datetime import datetime, timedelta
import hashlib
import math
from pathlib import Path
import threading
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize as _scipy_minimize
from scipy.stats import norm

try:
    from ml.risk_agent.config import (
        MAX_ALLOWED_DEV_DATE,
        RISK_AGENT_DIR,
        SECTOR_INDEX_MAP,
        SYMBOL_FALLBACK_SECTOR,
        TRADING_DAYS_PER_YEAR,
    )
    from ml.risk_agent.garch_and_tail_estimators import compute_rolling_histsim_and_cf
    from ml.risk_agent.historical_risk_features import (
        HISTORICAL_RISK_FEATURE_COLUMNS,
        _rolling_beta_and_idio,
        compute_historical_risk_features,
    )
    from ml.technical_agent.experiments.task12_41_tail_risk_calibration.tail_risk_models import (
        _gjr_multi_step_forecast,
        _gjr_recursion,
        _nll_studentt,
        fit_and_forecast_garch_dist,
    )
except ImportError:
    from backend.ml.risk_agent.config import (
        MAX_ALLOWED_DEV_DATE,
        RISK_AGENT_DIR,
        SECTOR_INDEX_MAP,
        SYMBOL_FALLBACK_SECTOR,
        TRADING_DAYS_PER_YEAR,
    )
    from backend.ml.risk_agent.garch_and_tail_estimators import compute_rolling_histsim_and_cf
    from backend.ml.risk_agent.historical_risk_features import (
        HISTORICAL_RISK_FEATURE_COLUMNS,
        _rolling_beta_and_idio,
        compute_historical_risk_features,
    )
    from backend.ml.technical_agent.experiments.task12_41_tail_risk_calibration.tail_risk_models import (
        _gjr_multi_step_forecast,
        _gjr_recursion,
        _nll_studentt,
        fit_and_forecast_garch_dist,
    )


ARTIFACTS_DIR: Path = RISK_AGENT_DIR / "artifacts"
MIN_BARS_FOR_RISK_ANALYSIS: int = 60
MIN_BARS_FOR_PROMOTED_ML: int = 260
MIN_BARS_FOR_GARCH_FALLBACK: int = 120

PROMOTED_RISK_ARTIFACTS: Dict[str, Dict[str, Any]] = {
    "volatility_h21": {
        "artifact_name": "risk_vol_m3_gjr_lgbm_ensemble_h21.joblib",
        "artifact_path": ARTIFACTS_DIR / "risk_vol_m3_gjr_lgbm_ensemble_h21.joblib",
        "expected_sha256": "4b7c0f9a3c7f4247c2df2ecc781d82fe92c9c776b97f6248271ec4b62e97bcc6",
        "workstream": "volatility_h21",
        "method_id": "M3_GJR_LGBM_Ensemble",
        "method_name": "GJR-GARCH(1,1)-t + LightGBM Gamma Volatility Ensemble (21-Session)",
        "model_version": "task15_3-risk-vol-h21-v1.0",
        "horizon_sessions": 21,
        "training_cutoff": MAX_ALLOWED_DEV_DATE,
    },
    "tail_h5_alpha5": {
        "artifact_name": "risk_tail_h5_alpha5_m1_gjr_garch_t_evt.joblib",
        "artifact_path": ARTIFACTS_DIR / "risk_tail_h5_alpha5_m1_gjr_garch_t_evt.joblib",
        "expected_sha256": "ef0c4b438c96f0b49d8f9aa1c6bb2066ec47932b9c2053a9f2be36aa72e74d35",
        "workstream": "tail_h5_alpha5",
        "method_id": "M1_GJR_GARCH_t_EVT",
        "method_name": "GJR-GARCH(1,1)-t + EVT GPD Tail Risk Estimator (5-Session, 5% VaR/CVaR)",
        "model_version": "task15_3-risk-tail-h5-a5-v1.0",
        "horizon_sessions": 5,
        "alpha": 0.05,
        "training_cutoff": MAX_ALLOWED_DEV_DATE,
    },
}

# Core live features strictly required (non-NaN, finite) for NSE M3 21d volatility ML
REQUIRED_CORE_VOL_FEATURES: Tuple[str, ...] = (
    "rv_20d_ann",
    "rv_60d_ann",
    "rv_252d_ann",
    "ewma_30_ann",
    "downside_semivol_20d_ann",
    "downside_semivol_60d_ann",
    "vol_ratio_20_60",
    "hist_max_drawdown_to_date",
    "drawdown_52w_pct",
    "beta_mkt_60d",
    "downside_beta_60d",
    "idiosyncratic_vol_60d_ann",
    "nifty_rv_20d_ann",
    "vix_level",
    "_dev_log_gjr_vol_h21",
)

MACRO_FEATURE_COLUMNS: Tuple[str, ...] = (
    "rbi_repo_rate",
    "rbi_crr",
    "gsec_weighted_avg_yield_pct",
    "inr_usd_rate",
    "inr_usd_period_chg_pct",
)

_BUNDLE_LOCK = threading.Lock()
_INFERENCE_LOCK = threading.Lock()
_BUNDLE_CACHE: Dict[str, Dict[str, Any]] = {}


class RiskArtifactError(RuntimeError):
    """Raised when an unpromoted, missing, corrupted, or tampered artifact is requested."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


class RiskFallbackTrigger(RuntimeError):
    """Raised when ML preconditions/features fail so deterministic fallback runs."""

    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


def clear_risk_bundle_cache() -> None:
    """Clear singleton artifact cache (primarily for unit testing)."""
    with _BUNDLE_LOCK:
        _BUNDLE_CACHE.clear()


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def get_promoted_artifact_manifest_summary() -> Dict[str, Dict[str, Any]]:
    """Return read-only verification metadata for both promoted Risk artifacts."""
    out: Dict[str, Dict[str, Any]] = {}
    for key, cfg in PROMOTED_RISK_ARTIFACTS.items():
        path: Path = cfg["artifact_path"]
        exists = path.exists()
        actual_sha = _sha256_file(path) if exists else None
        out[key] = {
            "artifact_name": cfg["artifact_name"],
            "workstream": cfg["workstream"],
            "method_id": cfg["method_id"],
            "model_version": cfg["model_version"],
            "expected_sha256": cfg["expected_sha256"],
            "actual_sha256": actual_sha,
            "sha256_verified": bool(exists and actual_sha == cfg["expected_sha256"]),
            "training_cutoff": cfg["training_cutoff"],
        }
    return out


def load_promoted_risk_artifact(artifact_key: str) -> Dict[str, Any]:
    """
    Safely verify SHA256 and singleton-load ONLY approved Task 15.3 Risk artifacts.
    Unpromoted model keys are unconditionally rejected.
    """
    if artifact_key not in PROMOTED_RISK_ARTIFACTS:
        raise RiskArtifactError(
            "UNPROMOTED_MODEL_REJECTED",
            f"Model '{artifact_key}' was NOT promoted in Task 15.3 (NO USEFUL ML CHAMPION) and cannot be loaded.",
        )

    with _BUNDLE_LOCK:
        if artifact_key in _BUNDLE_CACHE:
            return _BUNDLE_CACHE[artifact_key]

        cfg = PROMOTED_RISK_ARTIFACTS[artifact_key]
        path: Path = cfg["artifact_path"]
        if not path.exists():
            raise RiskArtifactError(
                "ARTIFACT_NOT_FOUND",
                f"Promoted Risk artifact '{cfg['artifact_name']}' is missing at '{path}'.",
            )

        try:
            actual_sha = _sha256_file(path)
        except OSError as exc:
            raise RiskArtifactError(
                "ARTIFACT_READ_ERROR",
                f"Failed hashing promoted artifact '{cfg['artifact_name']}': {exc}",
            ) from exc

        if actual_sha != cfg["expected_sha256"]:
            raise RiskArtifactError(
                "ARTIFACT_CHECKSUM_MISMATCH",
                f"SHA256 verification failed for '{cfg['artifact_name']}'.",
            )

        try:
            import joblib  # noqa: PLC0415

            bundle = joblib.load(path)
        except Exception as exc:
            raise RiskArtifactError(
                "ARTIFACT_DESERIALIZATION_FAILED",
                f"Failed deserializing '{cfg['artifact_name']}': {exc}",
            ) from exc

        if not isinstance(bundle, dict):
            raise RiskArtifactError(
                "INVALID_ARTIFACT_SCHEMA",
                f"Promoted artifact '{cfg['artifact_name']}' has invalid container type.",
            )

        if artifact_key == "volatility_h21":
            for req in ("features", "imputer", "lgbm_gamma_model", "ensemble_lgbm_weight"):
                if req not in bundle:
                    raise RiskArtifactError(
                        "INVALID_ARTIFACT_SCHEMA",
                        f"Promoted artifact '{cfg['artifact_name']}' missing required key '{req}'.",
                    )
            model = bundle["lgbm_gamma_model"]
            if hasattr(model, "set_params"):
                try:
                    model.set_params(n_jobs=1)
                except Exception:
                    pass
        elif artifact_key == "tail_h5_alpha5":
            for req in ("z_var_evt", "z_es_evt", "horizon", "alpha"):
                if req not in bundle:
                    raise RiskArtifactError(
                        "INVALID_ARTIFACT_SCHEMA",
                        f"Promoted artifact '{cfg['artifact_name']}' missing required key '{req}'.",
                    )

        _BUNDLE_CACHE[artifact_key] = bundle
        return bundle


def resolve_sector_index_for_live_symbol(symbol: str, yahoo_sector: Optional[str] = None) -> str:
    """Resolve NSE causal sector index for live symbol without mutating offline config."""
    sym = symbol.strip().upper()
    if sym in SYMBOL_FALLBACK_SECTOR:
        return SYMBOL_FALLBACK_SECTOR[sym]
    if yahoo_sector:
        sec_clean = str(yahoo_sector).strip()
        if sec_clean in SECTOR_INDEX_MAP:
            return SECTOR_INDEX_MAP[sec_clean]
        lower = sec_clean.lower()
        if "bank" in lower or "financ" in lower:
            return "^NSEBANK"
        if "tech" in lower or "software" in lower:
            return "^CNXIT"
        if "pharma" in lower or "health" in lower:
            return "^CNXPHARMA"
        if "auto" in lower:
            return "^CNXAUTO"
        if "consumer" in lower or "fmcg" in lower:
            return "^CNXFMCG"
        if "energy" in lower or "oil" in lower or "gas" in lower:
            return "^CNXENERGY"
        if "metal" in lower or "mining" in lower:
            return "^CNXMETAL"
        if "real" in lower:
            return "^CNXREALTY"
        if "infra" in lower or "utility" in lower or "power" in lower or "construct" in lower:
            return "^CNXINFRA"
    return "^NSEI"


def _ohlcv_df_to_risk_panel(symbol_label: str, df: pd.DataFrame) -> pd.DataFrame:
    """
    Convert validated OHLCV DataFrame (from `validate_and_prepare_ohlcv`, auto_adjust=True)
    into the exact panel schema consumed by `compute_historical_risk_features`.
    """
    out = pd.DataFrame({
        "Symbol": symbol_label,
        "Date": pd.to_datetime(df["date"]),
        "Open": df["open"].to_numpy(dtype=np.float64),
        "High": df["high"].to_numpy(dtype=np.float64),
        "Low": df["low"].to_numpy(dtype=np.float64),
        "Close": df["close"].to_numpy(dtype=np.float64),
        "Adj Close": df["close"].to_numpy(dtype=np.float64),
        "Volume": df["volume"].to_numpy(dtype=np.float64),
    }).sort_values("Date").drop_duplicates(subset=["Date"], keep="last").reset_index(drop=True)

    prev_c = out["Adj Close"].shift(1)
    valid = (out["Adj Close"] > 0) & (prev_c > 0)
    out["log_ret_1d"] = np.where(valid, np.log(out["Adj Close"] / prev_c), np.nan)
    out["simple_ret_1d"] = np.where(valid, (out["Adj Close"] / prev_c) - 1.0, np.nan)
    # `auto_adjust=True` already split-adjusts open and close consistently
    valid_gap = (out["Open"] > 0) & (prev_c > 0)
    out["overnight_gap_1d"] = np.where(valid_gap, np.log(out["Open"] / prev_c), np.nan)
    return out


def compute_live_historical_risk_dataframe(
    *,
    symbol: str,
    market: str,
    stock_df: pd.DataFrame,
    nifty_df: Optional[pd.DataFrame] = None,
    vix_df: Optional[pd.DataFrame] = None,
    sector_df: Optional[pd.DataFrame] = None,
    sector_symbol: str = "^NSEI",
    broad_us_df: Optional[pd.DataFrame] = None,
    us_vix_df: Optional[pd.DataFrame] = None,
    fx_df: Optional[pd.DataFrame] = None,
) -> Dict[str, Any]:
    """
    Reuse Task 15.2 `compute_historical_risk_features` on live adjusted OHLCV data.
    For non-NSE markets (e.g. NASDAQ/NYSE), broad market beta/VIX use `^GSPC`/`^VIX`
    without feeding non-NSE stocks into NSE ML artifacts.
    """
    stock_panel = _ohlcv_df_to_risk_panel(symbol, stock_df)

    idx_frames: List[pd.DataFrame] = []
    if market == "NSE":
        if nifty_df is not None and not nifty_df.empty:
            idx_frames.append(_ohlcv_df_to_risk_panel("^NSEI", nifty_df))
        if vix_df is not None and not vix_df.empty:
            idx_frames.append(_ohlcv_df_to_risk_panel("^INDIAVIX", vix_df))
        if sector_df is not None and not sector_df.empty and sector_symbol != "^NSEI":
            idx_frames.append(_ohlcv_df_to_risk_panel(sector_symbol, sector_df))
        indices_panel = (
            pd.concat(idx_frames, ignore_index=True)
            if idx_frames
            else pd.DataFrame(columns=["Symbol", "Date", "Open", "High", "Low", "Close", "Adj Close", "Volume", "log_ret_1d"])
        )
        feat_df = compute_historical_risk_features(
            panel_df=stock_panel,
            indices_df=indices_panel,
            sector_map={symbol: sector_symbol},
        )
        benchmark_symbol = "^NSEI" if nifty_df is not None and not nifty_df.empty else None
        vix_symbol = "^INDIAVIX" if vix_df is not None and not vix_df.empty else None
    else:
        # Non-NSE: compute core single-stock features via Task 15.2 pipeline cleanly without NSE indexes
        empty_indices = pd.DataFrame(
            columns=["Symbol", "Date", "Open", "High", "Low", "Close", "Adj Close", "Volume", "log_ret_1d"]
        )
        feat_df = compute_historical_risk_features(
            panel_df=stock_panel,
            indices_df=empty_indices,
            sector_map={},
        )
        dates = pd.DatetimeIndex(feat_df["Date"])
        r_stock = feat_df["log_ret_1d"].to_numpy(dtype=np.float64)
        benchmark_symbol = None
        vix_symbol = None

        if broad_us_df is not None and not broad_us_df.empty:
            us_panel = _ohlcv_df_to_risk_panel("^GSPC", broad_us_df).set_index("Date")
            r_mkt = us_panel["log_ret_1d"].reindex(dates).to_numpy(dtype=np.float64)
            mkt_rv20 = np.sqrt((us_panel["log_ret_1d"] ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR)
            feat_df["nifty_rv_20d_ann"] = mkt_rv20.reindex(dates).to_numpy(dtype=np.float64)
            b60 = _rolling_beta_and_idio(r_stock, r_mkt, window=60, min_periods=60, min_neg_obs=15)
            b252 = _rolling_beta_and_idio(r_stock, r_mkt, window=252, min_periods=252, min_neg_obs=60)
            feat_df["beta_mkt_60d"] = b60["beta"]
            feat_df["beta_mkt_252d"] = b252["beta"]
            feat_df["downside_beta_60d"] = b60["downside_beta"]
            feat_df["downside_beta_252d"] = b252["downside_beta"]
            feat_df["idiosyncratic_vol_60d_ann"] = b60["idio_vol"]
            feat_df["idiosyncratic_var_share_60d"] = b60["idio_share"]
            benchmark_symbol = "^GSPC"

        if us_vix_df is not None and not us_vix_df.empty:
            vix_panel = _ohlcv_df_to_risk_panel("^VIX", us_vix_df).set_index("Date")
            v_close = vix_panel["Close"].reindex(dates)
            feat_df["vix_level"] = v_close.to_numpy(dtype=np.float64)
            feat_df["vix_chg_5d"] = (v_close / v_close.shift(5) - 1.0).to_numpy(dtype=np.float64)
            feat_df["vrp_20d"] = np.where(
                np.isfinite(feat_df["vix_level"]) & np.isfinite(feat_df["rv_20d_ann"]),
                (feat_df["vix_level"] / 100.0) - feat_df["rv_20d_ann"],
                np.nan,
            )
            vix_symbol = "^VIX"

    # Live INR/USD FX alignment (strictly live Yahoo INR=X if available; never 2022 training data!)
    fx_available = False
    if market == "NSE" and fx_df is not None and not fx_df.empty:
        fx_panel = _ohlcv_df_to_risk_panel("INR=X", fx_df).sort_values("Date")[["Date", "Close"]].copy()
        fx_panel = fx_panel.rename(columns={"Close": "inr_usd_rate"})
        fx_panel["inr_usd_period_chg_pct"] = fx_panel["inr_usd_rate"].pct_change(252)
        feat_df = pd.merge_asof(
            feat_df.sort_values("Date"),
            fx_panel.sort_values("Date"),
            on="Date",
            direction="backward",
        ).reset_index(drop=True)
        fx_available = bool(pd.notna(feat_df["inr_usd_rate"].iloc[-1]))
    else:
        feat_df["inr_usd_rate"] = np.nan
        feat_df["inr_usd_period_chg_pct"] = np.nan

    # Live RBI policy/CRR/G-Sec endpoints are unavailable; explicitly leave NaN (zero stale 2022 leakage)
    feat_df["rbi_repo_rate"] = np.nan
    feat_df["rbi_crr"] = np.nan
    feat_df["gsec_weighted_avg_yield_pct"] = np.nan

    return {
        "feature_df": feat_df,
        "benchmark_symbol": benchmark_symbol,
        "vix_symbol": vix_symbol,
        "fx_available": fx_available,
    }


def _fit_live_gjr_garch(log_rets: np.ndarray, ewma_ann: np.ndarray, horizon: int) -> Tuple[float, Dict[str, Any]]:
    """
    Run causal GJR-GARCH(1,1)-t filtering up to latest live bar `t`.
    First attempts Task 12.41 L-BFGS-B MLE; if unconstrained box optimization hits
    `non_stationary_or_degenerate` (`phi >= 0.995`) on `>= 252` returns, re-solves
    with constrained stationary SLSQP (`alpha + beta + 0.5*gamma <= 0.990`).
    """
    valid_rets = log_rets[np.isfinite(log_rets)]
    valid_n = int(len(valid_rets))
    ewma_safe = np.where(np.isfinite(ewma_ann) & (ewma_ann > 0), ewma_ann, 0.28)
    if valid_n < 252:
        return float("nan"), {"converged": False, "reason": f"insufficient_train_bars ({valid_n} < 252)"}

    clean_rets = np.where(np.isfinite(log_rets), log_rets, 0.0)
    full_vol, info = fit_and_forecast_garch_dist(
        train_rets=log_rets,
        full_rets=clean_rets,
        horizon=horizon,
        ewma_ann_fallback=ewma_safe,
        distribution="studentt",
        asymmetric=True,
    )
    if not info.get("converged") and valid_n >= 252:
        var0 = max(float(np.var(valid_rets)), 1e-7)
        r_sq = valid_rets ** 2
        neg_ind = (valid_rets < 0.0).astype(np.float64)
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98), (0.0, 0.35), (2.2, 60.0)]

        def _nll_stationary(p: np.ndarray) -> float:
            phi_p = float(p[1] + p[2] + 0.5 * p[3])
            if phi_p >= 0.992:
                return 1e12 + 1e8 * (phi_p - 0.992)
            return _nll_studentt(p, valid_rets, r_sq, neg_ind, var0, True)

        best_res = None
        for x0 in (
            np.array([0.04 * var0, 0.05, 0.87, 0.06, 6.0], dtype=np.float64),
            np.array([0.06 * var0, 0.05, 0.85, 0.05, 10.0], dtype=np.float64),
            np.array([0.10 * var0, 0.07, 0.78, 0.06, 12.0], dtype=np.float64),
        ):
            try:
                res = _scipy_minimize(
                    _nll_stationary,
                    x0=x0,
                    method="SLSQP",
                    bounds=bounds,
                    constraints={"type": "ineq", "fun": lambda p: 0.990 - (p[1] + p[2] + 0.5 * p[3])},
                    options={"maxiter": 250},
                )
                phi_c = float(res.x[1] + res.x[2] + 0.5 * res.x[3])
                if res.success and np.isfinite(phi_c) and phi_c < 0.992 and res.x[0] > 1e-9:
                    if best_res is None or float(res.fun) < float(best_res.fun):
                        best_res = res
            except Exception:
                continue

        if best_res is not None:
            p = np.asarray(best_res.x, dtype=np.float64)
            full_vol = _gjr_multi_step_forecast(p, clean_rets, horizon, var0, True)
            info = {
                "distribution": "studentt",
                "asymmetric": True,
                "converged": True,
                "reason": "slsqp_stationary_constraint",
                "omega": float(p[0]),
                "alpha": float(p[1]),
                "beta": float(p[2]),
                "gamma": float(p[3]),
                "phi": float(p[1] + p[2] + 0.5 * p[3]),
                "shape": float(p[4]),
                "nll": float(best_res.fun),
            }

    latest = float(full_vol[-1]) if len(full_vol) > 0 and np.isfinite(full_vol[-1]) else float("nan")
    if not info.get("converged") or not np.isfinite(latest) or latest <= 0:
        return float("nan"), info
    return float(np.clip(latest, 0.03, 2.50)), info


def predict_promoted_volatility_21d(
    *,
    feat_df: pd.DataFrame,
    market: str,
    gjr_vol_h21: float,
    gjr_info_h21: Dict[str, Any],
    data_timestamp: str,
) -> Dict[str, Any]:
    """
    Predict 21-session future annualised volatility using the promoted Task 15.3
    `M3_GJR_LGBM_Ensemble` artifact when all market, history, and feature checks pass;
    otherwise return an explicit deterministic EWMA fallback with exact fallback reason.
    """
    cfg = PROMOTED_RISK_ARTIFACTS["volatility_h21"]
    latest = feat_df.iloc[-1]
    ewma_ann = float(latest["ewma_30_ann"]) if np.isfinite(latest.get("ewma_30_ann", np.nan)) else float("nan")
    n_obs = len(feat_df)

    def _fallback(reason_code: str, reason_msg: str) -> Dict[str, Any]:
        det_val = round(ewma_ann * 100.0, 2) if np.isfinite(ewma_ann) else None
        return {
            "available": det_val is not None,
            "horizon_sessions": 21,
            "forecast_vol_ann_pct": det_val,
            "forecast_vol_21d_std_pct": (
                round((ewma_ann / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(21.0) * 100.0, 2)
                if np.isfinite(ewma_ann)
                else None
            ),
            "estimation_type": "deterministic_fallback" if det_val is not None else "unavailable",
            "method_id": "B0_EWMA_30_Fallback",
            "method_name": "EWMA (span=30) Deterministic Volatility Fallback",
            "model_version": cfg["model_version"],
            "ml_eligible": False,
            "fallback_reason": f"{reason_code}: {reason_msg}",
            "data_timestamp": data_timestamp,
            "artifact_sha256_verified": False,
            "imputed_macro_columns": [],
            "limitations": [
                f"ML volatility ensemble bypassed ({reason_code}); deterministic 30d EWMA reported instead."
            ],
        }

    if market != "NSE":
        return _fallback(
            "NON_NSE_MARKET",
            f"Market '{market}' is outside the Task 15.3 NSE training universe (US calibration data NOT_AVAILABLE).",
        )
    if n_obs < MIN_BARS_FOR_PROMOTED_ML:
        return _fallback(
            "INSUFFICIENT_HISTORY",
            f"Observed {n_obs} bars; promoted 21d ML volatility requires >= {MIN_BARS_FOR_PROMOTED_ML} bars.",
        )
    if not gjr_info_h21.get("converged") or not np.isfinite(gjr_vol_h21):
        return _fallback(
            "GARCH_NON_CONVERGENCE",
            f"GJR-GARCH(1,1)-t component failed convergence ({gjr_info_h21.get('reason', 'unknown')}).",
        )

    work_row = latest.copy()
    work_row["_dev_log_gjr_vol_h21"] = math.log(max(gjr_vol_h21, 1e-4))

    missing_core = [
        col for col in REQUIRED_CORE_VOL_FEATURES if not np.isfinite(pd.to_numeric(work_row.get(col, np.nan), errors="coerce"))
    ]
    if missing_core:
        return _fallback(
            "MISSING_REQUIRED_FEATURES",
            f"Missing or non-finite required live risk/context features: {', '.join(missing_core)}.",
        )

    try:
        bundle = load_promoted_risk_artifact("volatility_h21")
    except RiskArtifactError as exc:
        return _fallback(exc.code, str(exc))

    req_features: List[str] = list(bundle["features"])
    row_dict = {col: pd.to_numeric(work_row.get(col, np.nan), errors="coerce") for col in req_features}
    X_df = pd.DataFrame([row_dict], columns=req_features)

    # Strictly enforce that every required core feature in the schema is finite (never silently impute core inputs)
    missing_schema_core = [
        col for col in REQUIRED_CORE_VOL_FEATURES if col in req_features and not np.isfinite(X_df[col].iloc[0])
    ]
    if missing_schema_core:
        return _fallback(
            "INVALID_FEATURE_INPUTS",
            f"Non-finite core feature(s) in artifact schema: {', '.join(missing_schema_core)}.",
        )

    imputed_macro = [col for col in MACRO_FEATURE_COLUMNS if col in req_features and not np.isfinite(X_df[col].iloc[0])]
    imputed_optional = [
        col
        for col in req_features
        if col not in MACRO_FEATURE_COLUMNS and col not in REQUIRED_CORE_VOL_FEATURES and not np.isfinite(X_df[col].iloc[0])
    ]

    try:
        with _INFERENCE_LOCK:
            X_imp = bundle["imputer"].transform(X_df)
            raw_var = float(bundle["lgbm_gamma_model"].predict(X_imp)[0])
        if not np.isfinite(raw_var) or raw_var <= 0:
            raise RiskFallbackTrigger("INVALID_MODEL_OUTPUT", f"LightGBM predicted invalid variance {raw_var}.")
        lgbm_rv = math.sqrt(float(np.clip(raw_var, 1e-5, 6.25)))
        w = float(bundle["ensemble_lgbm_weight"])
        ens_rv = math.sqrt(max(w * (lgbm_rv**2) + (1.0 - w) * (gjr_vol_h21**2), 1e-8))
        if not np.isfinite(ens_rv):
            raise RiskFallbackTrigger("INVALID_MODEL_OUTPUT", "Ensemble volatility is non-finite.")
    except RiskFallbackTrigger as exc:
        return _fallback(exc.code, str(exc))
    except Exception as exc:
        return _fallback("INFERENCE_ERROR", f"Promoted ML volatility inference failed cleanly: {exc}")

    lims = [
        "Trained on NSE dev universe <= 2022-06-24; shock regimes beyond historical calibration remain uncertain."
    ]
    if imputed_macro:
        lims.append(
            f"Live macro series unavailable without external RBI feed ({', '.join(imputed_macro)}); "
            "artifact training-median imputer applied without substituting stale 2022 values."
        )
    if imputed_optional:
        lims.append(
            f"Optional/sparse secondary features ({', '.join(imputed_optional)}) were unavailable in the trailing window "
            "and filled via the artifact's training-median imputer."
        )

    return {
        "available": True,
        "horizon_sessions": 21,
        "forecast_vol_ann_pct": round(ens_rv * 100.0, 2),
        "forecast_vol_21d_std_pct": round((ens_rv / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(21.0) * 100.0, 2),
        "components": {
            "gjr_garch_t_ann_pct": round(gjr_vol_h21 * 100.0, 2),
            "lgbm_gamma_ann_pct": round(lgbm_rv * 100.0, 2),
            "ensemble_lgbm_weight": round(w, 4),
        },
        "estimation_type": "trained_ml",
        "method_id": cfg["method_id"],
        "method_name": cfg["method_name"],
        "model_version": cfg["model_version"],
        "ml_eligible": True,
        "fallback_reason": None,
        "data_timestamp": data_timestamp,
        "artifact_sha256_verified": True,
        "imputed_macro_columns": imputed_macro,
        "imputed_optional_columns": imputed_optional,
        "limitations": lims,
    }


def predict_promoted_tail_5d_5pct(
    *,
    feat_df: pd.DataFrame,
    market: str,
    gjr_vol_h5: float,
    gjr_info_h5: Dict[str, Any],
    cf_var_5d_5pct: float,
    cf_cvar_5d_5pct: float,
    data_timestamp: str,
) -> Dict[str, Any]:
    """
    Estimate 5-session 5% VaR and CVaR using the promoted Task 15.3 `M1_GJR_GARCH_t_EVT`
    artifact when NSE & >= 260 bars & GARCH convergence hold; otherwise return deterministic
    Cornish-Fisher 252d fallback with exact attribution.
    """
    cfg = PROMOTED_RISK_ARTIFACTS["tail_h5_alpha5"]
    n_obs = len(feat_df)

    def _fallback(reason_code: str, reason_msg: str) -> Dict[str, Any]:
        has_cf = np.isfinite(cf_var_5d_5pct) and np.isfinite(cf_cvar_5d_5pct)
        return {
            "available": bool(has_cf),
            "horizon_sessions": 5,
            "alpha": 0.05,
            "var_5pct_pct": round(math.expm1(cf_var_5d_5pct) * 100.0, 2) if has_cf else None,
            "cvar_5pct_pct": round(math.expm1(cf_cvar_5d_5pct) * 100.0, 2) if has_cf else None,
            "var_5pct_logret_pct": round(cf_var_5d_5pct * 100.0, 2) if has_cf else None,
            "cvar_5pct_logret_pct": round(cf_cvar_5d_5pct * 100.0, 2) if has_cf else None,
            "estimation_type": "deterministic_fallback" if has_cf else "unavailable",
            "method_id": "B1_CornishFisher_252d_Fallback",
            "method_name": "Cornish-Fisher (252d EWMA + Higher Moments) Tail Risk Fallback",
            "model_version": cfg["model_version"],
            "ml_eligible": False,
            "fallback_reason": f"{reason_code}: {reason_msg}",
            "data_timestamp": data_timestamp,
            "artifact_sha256_verified": False,
            "limitations": [
                f"Promoted GJR-GARCH-t + EVT bypassed ({reason_code}); deterministic Cornish-Fisher reported instead."
            ],
        }

    if market != "NSE":
        return _fallback(
            "NON_NSE_MARKET",
            f"Market '{market}' is outside the Task 15.3 NSE EVT calibration universe.",
        )
    if n_obs < MIN_BARS_FOR_PROMOTED_ML:
        return _fallback(
            "INSUFFICIENT_HISTORY",
            f"Observed {n_obs} bars; promoted 5d GJR-GARCH-t EVT requires >= {MIN_BARS_FOR_PROMOTED_ML} bars.",
        )
    if not gjr_info_h5.get("converged") or not np.isfinite(gjr_vol_h5):
        return _fallback(
            "GARCH_NON_CONVERGENCE",
            f"GJR-GARCH(1,1)-t 5d fit failed convergence ({gjr_info_h5.get('reason', 'unknown')}).",
        )

    try:
        bundle = load_promoted_risk_artifact("tail_h5_alpha5")
        z_var = float(bundle["z_var_evt"])
        z_es = float(bundle["z_es_evt"])
        if not np.isfinite(z_var) or not np.isfinite(z_es) or z_es < z_var:
            raise RiskArtifactError("INVALID_ARTIFACT_SCHEMA", "Invalid EVT tail multipliers in bundle.")
    except RiskArtifactError as exc:
        return _fallback(exc.code, str(exc))

    sig_h5 = (gjr_vol_h5 / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(5.0)
    var_lr = -z_var * sig_h5
    cvar_lr = -z_es * sig_h5

    return {
        "available": True,
        "horizon_sessions": 5,
        "alpha": 0.05,
        "var_5pct_pct": round(math.expm1(var_lr) * 100.0, 2),
        "cvar_5pct_pct": round(math.expm1(cvar_lr) * 100.0, 2),
        "var_5pct_logret_pct": round(var_lr * 100.0, 2),
        "cvar_5pct_logret_pct": round(cvar_lr * 100.0, 2),
        "gjr_garch_5d_vol_ann_pct": round(gjr_vol_h5 * 100.0, 2),
        "evt_multipliers": {"z_var_evt": round(z_var, 4), "z_es_evt": round(z_es, 4)},
        "estimation_type": "trained_ml",
        "method_id": cfg["method_id"],
        "method_name": cfg["method_name"],
        "model_version": cfg["model_version"],
        "ml_eligible": True,
        "fallback_reason": None,
        "data_timestamp": data_timestamp,
        "artifact_sha256_verified": True,
        "limitations": [
            "EVT GPD tail shape calibrated on NSE dev losses <= 2022-06-24; March-2020-scale shocks can cluster exceedances."
        ],
    }


def _trailing_window_drawdown_distribution(adj_close: np.ndarray, horizon: int = 21, lookback: int = 252) -> Dict[str, Any]:
    """
    Compute purely causal empirical trailing rolling h-session forward drawdown & loss
    frequencies strictly from COMPLETED past windows ending <= latest bar `t`.
    """
    n = len(adj_close)
    dds: List[float] = []
    cum_rets: List[float] = []
    start_t = max(0, n - lookback - horizon)
    for t in range(start_t, n - horizon):
        p0 = float(adj_close[t])
        if not np.isfinite(p0) or p0 <= 0:
            continue
        win = adj_close[t + 1 : t + horizon + 1]
        if not np.all(np.isfinite(win)) or np.any(win <= 0):
            continue
        run_peak = np.maximum.accumulate(np.concatenate(([p0], win)))[1:]
        dd = float(np.min((win / run_peak) - 1.0))
        ret_h = float((win[-1] / p0) - 1.0)
        dds.append(dd)
        cum_rets.append(ret_h)

    if len(dds) < 30:
        return {"available": False, "window_count": len(dds)}

    dd_arr = np.asarray(dds, dtype=np.float64)
    ret_arr = np.asarray(cum_rets, dtype=np.float64)
    return {
        "available": True,
        "window_count": int(len(dd_arr)),
        "p05_drawdown_pct": round(float(np.quantile(dd_arr, 0.05) * 100.0), 2),
        "p10_drawdown_pct": round(float(np.quantile(dd_arr, 0.10) * 100.0), 2),
        "median_drawdown_pct": round(float(np.quantile(dd_arr, 0.50) * 100.0), 2),
        "worst_observed_21d_drawdown_pct": round(float(np.min(dd_arr) * 100.0), 2),
        "empirical_loss_ge_5pct_freq_pct": round(float(np.mean(ret_arr <= -0.05) * 100.0), 2),
        "empirical_loss_ge_10pct_freq_pct": round(float(np.mean(ret_arr <= -0.10) * 100.0), 2),
        "empirical_dd_ge_10pct_freq_pct": round(float(np.mean(dd_arr <= -0.10) * 100.0), 2),
    }


def compute_deterministic_fallbacks_and_scenarios(
    *,
    feat_df: pd.DataFrame,
    gjr_vol_h5: float,
    gjr_info_h5: Dict[str, Any],
    gjr_vol_h21: float,
    gjr_info_h21: Dict[str, Any],
    data_timestamp: str,
) -> Dict[str, Any]:
    """
    Compute all deterministic risk estimators for workstreams that yielded
    `NO USEFUL ML CHAMPION` in Task 15.3, plus stress scenarios without inventing ML probs.
    """
    log_rets = feat_df["log_ret_1d"].to_numpy(dtype=np.float64)
    adj_close = feat_df["Adj Close"].to_numpy(dtype=np.float64)
    ewma_arr = feat_df["ewma_30_ann"].to_numpy(dtype=np.float64)
    latest = feat_df.iloc[-1]
    latest_ewma = float(latest["ewma_30_ann"]) if np.isfinite(latest.get("ewma_30_ann", np.nan)) else float("nan")

    # 1. 5-day volatility deterministic estimate (GJR-GARCH-t if converged else EWMA)
    if gjr_info_h5.get("converged") and np.isfinite(gjr_vol_h5):
        vol5_val = gjr_vol_h5
        vol5_method = "GJR-GARCH(1,1)-t (Deterministic Econometric Estimator)"
        vol5_id = "M1_GJR_GARCH_t_Det"
    else:
        vol5_val = latest_ewma
        vol5_method = "EWMA (span=30) Deterministic Volatility Estimator"
        vol5_id = "B0_EWMA_30"

    volatility_5d = {
        "available": bool(np.isfinite(vol5_val)),
        "horizon_sessions": 5,
        "forecast_vol_ann_pct": round(vol5_val * 100.0, 2) if np.isfinite(vol5_val) else None,
        "forecast_vol_5d_std_pct": (
            round((vol5_val / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(5.0) * 100.0, 2)
            if np.isfinite(vol5_val)
            else None
        ),
        "estimation_type": "deterministic_calculation" if np.isfinite(vol5_val) else "unavailable",
        "method_id": vol5_id,
        "method_name": vol5_method,
        "data_timestamp": data_timestamp,
        "limitations": [
            "Task 15.3 rejected 5d ML volatility (NO USEFUL ML CHAMPION: failed Fold-2 QLIKE gate); deterministic estimator used."
        ],
    }

    # 2. Tail VaR / CVaR via causal Historical Simulation (252d) & Cornish-Fisher (252d)
    tail_outputs: Dict[str, Any] = {}
    cf_5_05 = (float("nan"), float("nan"))
    cf_21_05 = (float("nan"), float("nan"))
    for horizon in (5, 21):
        # Completed h-day cumulative log-returns starting at t -> shift(-(horizon)) matches compute_rolling_histsim_and_cf
        s_lr = pd.Series(log_rets, dtype=np.float64)
        cum_lr = s_lr.rolling(horizon).sum().shift(-horizon).to_numpy()
        for alpha_tag, alpha_val in (("5pct", 0.05), ("10pct", 0.10)):
            res_tail = compute_rolling_histsim_and_cf(
                returns_cum=cum_lr,
                ewma_ann=ewma_arr,
                daily_rets=log_rets,
                horizon=horizon,
                alpha=alpha_val,
                lookback=252,
            )
            hs_v = float(res_tail["hs_var"][-1]) if np.isfinite(res_tail["hs_var"][-1]) else float("nan")
            hs_es = float(res_tail["hs_cvar"][-1]) if np.isfinite(res_tail["hs_cvar"][-1]) else float("nan")
            cf_v = float(res_tail["cf_var"][-1]) if np.isfinite(res_tail["cf_var"][-1]) else float("nan")
            cf_es = float(res_tail["cf_cvar"][-1]) if np.isfinite(res_tail["cf_cvar"][-1]) else float("nan")

            if horizon == 5 and alpha_val == 0.05:
                cf_5_05 = (cf_v, cf_es)
            if horizon == 21 and alpha_val == 0.05:
                cf_21_05 = (cf_v, cf_es)

            # Prefer Cornish-Fisher when available (passed Task 15.3 CC benchmark cleanly vs HistSim), report HistSim alongside
            primary_v = cf_v if np.isfinite(cf_v) else hs_v
            primary_es = cf_es if np.isfinite(cf_es) else hs_es
            primary_method = (
                "Cornish-Fisher (252d EWMA + Higher Moments)"
                if np.isfinite(cf_v)
                else "Historical Simulation (Rolling 252d)"
            )
            key = f"h{horizon}_{alpha_tag}"
            tail_outputs[key] = {
                "available": bool(np.isfinite(primary_v)),
                "horizon_sessions": horizon,
                "alpha": alpha_val,
                "var_pct": round(math.expm1(primary_v) * 100.0, 2) if np.isfinite(primary_v) else None,
                "cvar_pct": round(math.expm1(primary_es) * 100.0, 2) if np.isfinite(primary_es) else None,
                "historical_sim_var_pct": round(math.expm1(hs_v) * 100.0, 2) if np.isfinite(hs_v) else None,
                "historical_sim_cvar_pct": round(math.expm1(hs_es) * 100.0, 2) if np.isfinite(hs_es) else None,
                "estimation_type": "deterministic_calculation" if np.isfinite(primary_v) else "unavailable",
                "method_name": primary_method,
                "data_timestamp": data_timestamp,
                "limitations": [
                    "Task 15.3 returned NO USEFUL ML CHAMPION for this horizon/alpha; deterministic tail estimation reported."
                ],
            }

    # 3. Trailing 21d Max Drawdown empirical quantiles & frequencies (NO unpromoted ML classifier probabilities!)
    dd21_hist = _trailing_window_drawdown_distribution(adj_close, horizon=21, lookback=252)
    dd5_hist = _trailing_window_drawdown_distribution(adj_close, horizon=5, lookback=252)
    drawdown_21d_deterministic = {
        "available": bool(dd21_hist.get("available")),
        "horizon_sessions": 21,
        "estimation_type": "deterministic_calculation" if dd21_hist.get("available") else "unavailable",
        "method_name": "Trailing 252-Session Empirical 21d Forward Drawdown Distribution",
        "data_timestamp": data_timestamp,
        "historical_p05_drawdown_pct": dd21_hist.get("p05_drawdown_pct"),
        "historical_p10_drawdown_pct": dd21_hist.get("p10_drawdown_pct"),
        "historical_median_drawdown_pct": dd21_hist.get("median_drawdown_pct"),
        "worst_observed_21d_drawdown_pct": dd21_hist.get("worst_observed_21d_drawdown_pct"),
        "window_count": dd21_hist.get("window_count", 0),
        "limitations": [
            "Task 15.3 rejected 21d ML drawdown quantiles (NO USEFUL ML CHAMPION due to March-2020 shock miss rate); "
            "trailing empirical drawdown distribution shown strictly as historical reference."
        ],
    }

    # 4. Downside probabilities MUST remain unavailable (no invented/unpromoted ML classifier output)
    downside_probabilities = {
        "status": "unavailable",
        "estimation_type": "unavailable",
        "reason": "NO USEFUL ML CHAMPION in Task 15.3 validation (classification ROC-AUC / PR-AUC / ECE gates failed).",
        "ml_prob_loss_ge_5pct_5d": None,
        "ml_prob_loss_ge_5pct_21d": None,
        "ml_prob_loss_ge_10pct_21d": None,
        "ml_prob_dd_ge_10pct_21d": None,
        "descriptive_historical_frequencies": {
            "estimation_type": "descriptive_historical_frequency",
            "note": "Observed past 252-session rolling empirical rates only — NOT forward ML probabilities.",
            "empirical_5d_loss_ge_5pct_freq_pct": dd5_hist.get("empirical_loss_ge_5pct_freq_pct") if dd5_hist.get("available") else None,
            "empirical_21d_loss_ge_5pct_freq_pct": dd21_hist.get("empirical_loss_ge_5pct_freq_pct") if dd21_hist.get("available") else None,
            "empirical_21d_loss_ge_10pct_freq_pct": dd21_hist.get("empirical_loss_ge_10pct_freq_pct") if dd21_hist.get("available") else None,
            "empirical_21d_dd_ge_10pct_freq_pct": dd21_hist.get("empirical_dd_ge_10pct_freq_pct") if dd21_hist.get("available") else None,
        },
        "data_timestamp": data_timestamp,
    }

    # 5. Plausible deterministic downside stress scenarios
    scenarios: List[Dict[str, Any]] = []
    downside_beta = float(latest["downside_beta_60d"]) if np.isfinite(latest.get("downside_beta_60d", np.nan)) else None
    beta_60 = float(latest["beta_mkt_60d"]) if np.isfinite(latest.get("beta_mkt_60d", np.nan)) else None
    effective_beta = downside_beta if downside_beta is not None else beta_60

    if effective_beta is not None:
        shock_pct = round(max(-95.0, min(0.0, -10.0 * max(effective_beta, 0.2))), 2)
        scenarios.append({
            "scenario_id": "SCEN_MKT_SELLOFF_10PCT",
            "title": "Broad Market -10% Selloff Beta Shock",
            "horizon_sessions": 21,
            "estimated_impact_pct": shock_pct,
            "estimation_type": "deterministic_calculation",
            "basis": (
                f"Uses trailing 60d {'downside beta' if downside_beta is not None else 'market beta'} "
                f"= {effective_beta:.2f} under a hypothetical -10% index shock."
            ),
        })

    if np.isfinite(latest_ewma):
        z_95 = float(norm.ppf(0.05))
        stress_vol_2x = latest_ewma * 2.0
        sig_21_stress = (stress_vol_2x / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(21.0)
        stress_ret = round(math.expm1(z_95 * sig_21_stress) * 100.0, 2)
        scenarios.append({
            "scenario_id": "SCEN_VOL_SPIKE_2X_21D",
            "title": "Volatility Regime Doubling (2x EWMA, 21d 5%-Tail)",
            "horizon_sessions": 21,
            "estimated_impact_pct": stress_ret,
            "estimation_type": "deterministic_calculation",
            "basis": f"Applies 2.0x trailing EWMA vol ({latest_ewma * 100:.1f}% -> {stress_vol_2x * 100:.1f}% ann) over 21 sessions.",
        })

    if dd21_hist.get("available") and dd21_hist.get("worst_observed_21d_drawdown_pct") is not None:
        scenarios.append({
            "scenario_id": "SCEN_HIST_WORST_21D_DRAWDOWN",
            "title": "Trailing 1-Year Worst 21-Session Drawdown Repeat",
            "horizon_sessions": 21,
            "estimated_impact_pct": dd21_hist["worst_observed_21d_drawdown_pct"],
            "estimation_type": "deterministic_calculation",
            "basis": f"Observed worst rolling 21-session peak-to-trough drop across trailing {dd21_hist['window_count']} windows.",
        })

    return {
        "volatility_5d": volatility_5d,
        "tail_estimates": tail_outputs,
        "cf_5d_5pct_tuple": cf_5_05,
        "cf_21d_5pct_tuple": cf_21_05,
        "drawdown_21d": drawdown_21d_deterministic,
        "downside_probabilities": downside_probabilities,
        "downside_scenarios": scenarios,
    }


def _next_weekdays_within_calendar_days(base_date_str: str, calendar_days: int = 90) -> List[str]:
    """Generate Mon-Fri trading session dates strictly within `(base_date, base_date + calendar_days]`."""
    base_dt = datetime.strptime(base_date_str, "%Y-%m-%d").date()
    end_dt = base_dt + timedelta(days=int(calendar_days))
    dates: List[str] = []
    cur = base_dt + timedelta(days=1)
    while cur <= end_dt:
        if cur.weekday() < 5:
            dates.append(cur.strftime("%Y-%m-%d"))
        cur += timedelta(days=1)
    return dates


def _gjr_forward_daily_std_path(
    *,
    log_rets: np.ndarray,
    gjr_info: Dict[str, Any],
    ewma_ann: float,
    horizon_sessions: int,
) -> Tuple[np.ndarray, str]:
    """
    Return per-step daily return standard deviations (length `horizon_sessions`)
    using converged GJR-GARCH(1,1)-t parameters, falling back cleanly to trailing EWMA.
    """
    if gjr_info.get("converged"):
        omega = float(gjr_info.get("omega", float("nan")))
        alpha = float(gjr_info.get("alpha", float("nan")))
        beta = float(gjr_info.get("beta", float("nan")))
        gamma = float(gjr_info.get("gamma", 0.0))
        phi = float(gjr_info.get("phi", float("nan")))
        valid_rets = log_rets[np.isfinite(log_rets)]
        if (
            len(valid_rets) >= 30
            and all(np.isfinite(v) for v in (omega, alpha, beta, gamma, phi))
            and omega > 1e-10
            and phi < 0.995
        ):
            clean_rets = np.where(np.isfinite(log_rets), log_rets, 0.0)
            var0 = max(float(np.var(valid_rets)), 1e-7)
            r_sq = clean_rets ** 2
            neg = (clean_rets < 0.0).astype(np.float64)
            h_hist = _gjr_recursion(
                np.array([omega, alpha, beta, gamma], dtype=np.float64),
                r_sq,
                neg,
                var0,
                asymmetric=True,
            )
            h_1 = float(
                np.clip(
                    omega + (alpha + gamma * float(neg[-1])) * float(r_sq[-1]) + beta * float(h_hist[-1]),
                    1e-8,
                    0.25,
                )
            )
            uncond_var = omega / max(1.0 - phi, 1e-4)
            ks = np.arange(horizon_sessions, dtype=np.float64)
            var_path = np.clip(uncond_var + (phi ** ks) * (h_1 - uncond_var), 1e-8, 0.25)
            return np.sqrt(var_path), "GJR-GARCH(1,1)-t"

    flat_daily = float(ewma_ann) / math.sqrt(TRADING_DAYS_PER_YEAR)
    return np.full(horizon_sessions, flat_daily, dtype=np.float64), "EWMA(30)"


def compute_90d_scenario_stress_paths(
    *,
    feat_df: pd.DataFrame,
    gjr_info: Dict[str, Any],
    data_timestamp: str,
    currency: str = "INR",
    calendar_days: int = 90,
) -> Dict[str, Any]:
    """
    Construct 90-calendar-day Illustrative Parametric Stress trajectories (Non-ML):
      - Base Case: M1 shrunk trailing daily log-return drift (`0.25 * mean(log_ret)` over <=252 sessions)
      - Bull Case: Base Case + 1.0x conditional GJR-GARCH (or EWMA fallback) cumulative volatility envelope
      - Bear Case: Base Case + measured downside/market-beta -10% market shock + 1.5x stressed vol envelope
                   (or 2.0x stressed volatility envelope if market beta is unavailable; never fabricates beta)

    Never claims trained/validated 90-day ML forecasting; preserves unavailable values transparently.
    """
    base_disclaimer = (
        "Illustrative Parametric Stress paths only (Non-ML). Stockly does NOT have a trained or validated "
        "90-day ML price model. Projections illustrate potential dispersion under historical drift and "
        "conditional volatility assumptions and do NOT guarantee future performance."
    )
    if feat_df is None or feat_df.empty or len(feat_df) < MIN_BARS_FOR_RISK_ANALYSIS:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": f"Insufficient history (< {MIN_BARS_FOR_RISK_ANALYSIS} observations) for 90-day scenario stress.",
            "disclaimer": base_disclaimer,
        }

    latest = feat_df.iloc[-1]
    base_price = float(latest.get("Close", float("nan")))
    latest_ewma = float(latest.get("ewma_30_ann", float("nan")))
    if not np.isfinite(base_price) or base_price <= 0:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": "Latest adjusted closing price is missing or non-positive.",
            "disclaimer": base_disclaimer,
        }
    if not np.isfinite(latest_ewma) or latest_ewma <= 0:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": "Trailing EWMA volatility is unavailable for conditional stress scaling.",
            "disclaimer": base_disclaimer,
        }

    adj_close = feat_df["Adj Close"].to_numpy(dtype=np.float64)
    fit_win = adj_close[-min(len(adj_close), 253) :]
    valid_fit = fit_win[np.isfinite(fit_win) & (fit_win > 0)]
    if len(valid_fit) < 20:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": "Insufficient valid historical closes (< 20) to estimate M1 shrunk drift.",
            "disclaimer": base_disclaimer,
        }

    try:
        future_dates = _next_weekdays_within_calendar_days(data_timestamp, calendar_days=calendar_days)
    except ValueError:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": f"Invalid latest bar date '{data_timestamp}' for prospective calendar alignment.",
            "disclaimer": base_disclaimer,
        }

    n_sessions = len(future_dates)
    if n_sessions <= 0:
        return {
            "available": False,
            "estimation_type": "unavailable",
            "ml_model_backed": False,
            "label": "Illustrative Parametric Stress – Non-ML",
            "horizon_calendar_days": int(calendar_days),
            "reason": "Unable to generate prospective trading dates.",
            "disclaimer": base_disclaimer,
        }

    win_log_rets = np.diff(np.log(valid_fit))
    mu_raw_daily = float(np.mean(win_log_rets))
    drift_shrinkage = 0.25
    mu_base_daily = mu_raw_daily * drift_shrinkage

    log_rets = feat_df["log_ret_1d"].to_numpy(dtype=np.float64)
    daily_stds, vol_basis = _gjr_forward_daily_std_path(
        log_rets=log_rets,
        gjr_info=gjr_info or {},
        ewma_ann=latest_ewma,
        horizon_sessions=n_sessions,
    )
    cum_var = np.cumsum(daily_stds ** 2)
    cum_std = np.sqrt(np.maximum(cum_var, 1e-12))

    # Downside-beta market shock if trailing beta is available; else stressed vol fallback
    downside_beta = float(latest["downside_beta_60d"]) if np.isfinite(latest.get("downside_beta_60d", np.nan)) else None
    beta_60 = float(latest["beta_mkt_60d"]) if np.isfinite(latest.get("beta_mkt_60d", np.nan)) else None
    effective_beta = downside_beta if downside_beta is not None else beta_60
    beta_label = "downside_beta_60d" if downside_beta is not None else ("beta_mkt_60d" if beta_60 is not None else None)

    if effective_beta is not None:
        mkt_shock_pct = max(-95.0, min(0.0, -10.0 * max(effective_beta, 0.2)))
        delta_mkt_log = math.log1p(mkt_shock_pct / 100.0)
        bear_vol_mult = 1.5
        bear_basis_note = (
            f"Combines {beta_label}={effective_beta:.2f} under a -10% broad market shock "
            f"plus {bear_vol_mult:.1f}x {vol_basis} conditional volatility."
        )
    else:
        mkt_shock_pct = None
        delta_mkt_log = 0.0
        bear_vol_mult = 2.0
        bear_basis_note = (
            f"Market beta unavailable (no benchmark overlap); applies {bear_vol_mult:.1f}x {vol_basis} "
            "stressed conditional volatility without inventing a beta."
        )

    log_p0 = math.log(base_price)
    min_log_floor = math.log(max(base_price * 0.05, 1e-6))
    bull_z = 1.0

    series: List[Dict[str, Any]] = [
        {
            "session_index": 0,
            "date": data_timestamp,
            "bull_price": round(base_price, 2),
            "base_price": round(base_price, 2),
            "bear_price": round(base_price, 2),
        }
    ]

    for idx, dt_str in enumerate(future_dates, start=1):
        frac = idx / float(n_sessions)
        log_base_t = log_p0 + idx * mu_base_daily
        log_bull_t = log_base_t + bull_z * float(cum_std[idx - 1])
        log_bear_t = max(
            min_log_floor,
            log_base_t + frac * delta_mkt_log - (bear_vol_mult * float(cum_std[idx - 1])),
        )
        series.append({
            "session_index": idx,
            "date": dt_str,
            "bull_price": round(math.exp(log_bull_t), 2),
            "base_price": round(math.exp(log_base_t), 2),
            "bear_price": round(math.exp(log_bear_t), 2),
        })

    end_pt = series[-1]
    base_p_rounded = round(base_price, 2)

    def _pct_from_base(end_val: float) -> float:
        return round(((end_val / base_p_rounded) - 1.0) * 100.0, 2)

    ann_vol_end = round(float(daily_stds[-1]) * math.sqrt(TRADING_DAYS_PER_YEAR) * 100.0, 2)
    ann_drift_pct = round(mu_base_daily * TRADING_DAYS_PER_YEAR * 100.0, 2)

    return {
        "available": True,
        "estimation_type": "illustrative_parametric_stress",
        "ml_model_backed": False,
        "label": "Illustrative Parametric Stress – Non-ML",
        "horizon_calendar_days": int(calendar_days),
        "horizon_trading_sessions": int(n_sessions),
        "currency": currency,
        "base_date": data_timestamp,
        "base_price": base_p_rounded,
        "volatility_basis": vol_basis,
        "drift_basis": f"M1 Shrunk Drift (0.25x trailing {len(win_log_rets)}d log returns)",
        "scenarios": {
            "bull": {
                "id": "bull_case",
                "label": "Bull Case (Upside)",
                "subtitle": "+1σ Conditional Volatility Envelope",
                "ending_price": end_pt["bull_price"],
                "pct_change": _pct_from_base(end_pt["bull_price"]),
                "methodology_note": (
                    f"Base M1 shrunk drift plus +1.0σ {vol_basis} conditional cumulative dispersion over {n_sessions} sessions."
                ),
            },
            "base": {
                "id": "base_case",
                "label": "Base Case (Expected Drift)",
                "subtitle": "M1 Shrunk Historical Drift",
                "ending_price": end_pt["base_price"],
                "pct_change": _pct_from_base(end_pt["base_price"]),
                "methodology_note": (
                    f"Uses 0.25x shrunk trailing mean daily log return ({ann_drift_pct:+.2f}% annualized equivalent) with no shock."
                ),
            },
            "bear": {
                "id": "bear_case",
                "label": "Bear Case (Downside Stress Shock)",
                "subtitle": (
                    f"Downside Beta Shock + {bear_vol_mult:.1f}x Stress Vol"
                    if effective_beta is not None
                    else f"{bear_vol_mult:.1f}x Stressed Volatility Shock"
                ),
                "ending_price": end_pt["bear_price"],
                "pct_change": _pct_from_base(end_pt["bear_price"]),
                "methodology_note": bear_basis_note,
            },
        },
        "series": series,
        "assumptions": {
            "drift_shrinkage_factor": drift_shrinkage,
            "base_daily_drift_pct": round(mu_base_daily * 100.0, 4),
            "base_annualized_drift_pct": ann_drift_pct,
            "volatility_model": vol_basis,
            "trailing_ewma_ann_pct": round(latest_ewma * 100.0, 2),
            "horizon_end_cond_vol_ann_pct": ann_vol_end,
            "bull_sigma_multiplier": bull_z,
            "bear_vol_multiplier": bear_vol_mult,
            "beta_metric_used": beta_label,
            "beta_value_used": round(effective_beta, 3) if effective_beta is not None else None,
            "broad_market_shock_applied_pct": -10.0 if effective_beta is not None else None,
        },
        "disclaimer": base_disclaimer,
    }
