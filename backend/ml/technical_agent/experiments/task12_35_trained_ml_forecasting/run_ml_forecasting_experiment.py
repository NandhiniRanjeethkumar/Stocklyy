"""
run_ml_forecasting_experiment.py
================================
Task 12.35 causal multi-stock training and chronological walk-forward validation
for 5-session (1w) and 21-session (1m) equity price forecasting.

Governance & Leakage Guardrails:
  - Reads ONLY approved adjusted OHLCV data strictly <= MAX_ALLOWED_DEV_DATE ('2022-06-24').
  - Zero access to PURGE_2 (2022-06-27..2022-07-01) or permanently closed TEST data.
  - All technical features use strictly causal windows (<= t) computed from Adj OHLCV.
  - All fold training rows satisfy `target_date < val_start_date` (exact horizon-aware purge).
  - StandardScaler & ML weights fit strictly on fold training partitions only (seed=42).
  - Benchmarks every ML candidate against B0_Naive_Persistence, B1_Moving_Avg_MeanRev,
    and production M1_Shrunk_LogDrift_Conformal across folds, stocks, and volatility regimes.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from lightgbm import LGBMRegressor
from xgboost import XGBRegressor

RANDOM_SEED = 42
MAX_ALLOWED_DEV_DATE = "2022-06-24"
WARMUP_BARS = 200
Z_80 = 1.2815515655446004
Z_95 = 1.959963984540054

EXP_DIR = Path(__file__).resolve().parent
REPO_ROOT = EXP_DIR.parents[4]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.core import (  # noqa: E402
    compute_atr_series,
    compute_bollinger_series,
    compute_ema_series,
    compute_macd_series,
    compute_rsi_series,
    compute_sma_series,
    compute_volatility_series,
)
from ml.technical_agent.experiments.task12_31_probabilistic_forecast_graph.run_walk_forward_validation import (  # noqa: E402
    forecast_moving_average,
    forecast_naive,
    forecast_shrunk_drift,
    _causal_conformal_scales,
)

ADJUSTED_CSV = (
    BACKEND_DIR
    / "ml"
    / "technical_agent"
    / "experiments"
    / "task12_8_multistock_acquisition"
    / "processed"
    / "adjusted_stock_data.csv"
)
WF_PROTOCOL_CSV = (
    BACKEND_DIR
    / "ml"
    / "technical_agent"
    / "experiments"
    / "task12_13_final_protocol_lock"
    / "final_walk_forward_protocol.csv"
)

FEATURE_NAMES = [
    "ret_1d",
    "ret_5d",
    "ret_10d",
    "ret_20d",
    "ret_60d",
    "vol_5d",
    "vol_20d",
    "vol_60d",
    "vol_ratio_20_60",
    "atr_pct_14",
    "close_to_sma20",
    "close_to_sma50",
    "close_to_sma200",
    "ema12_to_ema26",
    "ema26_to_ema50",
    "bb_pct_b",
    "bb_width",
    "rsi_14_norm",
    "macd_hist_pct",
    "vol_rel_20d",
    "intraday_range_pct",
    "close_loc_in_range",
]


def _ewma_vol_series(log_rets: np.ndarray, span: int = 30) -> np.ndarray:
    """Strictly causal EWMA volatility series indexed per bar t using rets <= t."""
    alpha = 2.0 / (span + 1.0)
    out = np.full(len(log_rets), 0.015, dtype=np.float64)
    if len(log_rets) == 0:
        return out
    ewma_var = float(log_rets[0] ** 2)
    out[0] = max(math.sqrt(ewma_var), 1e-4)
    for t in range(1, len(log_rets)):
        ewma_var = (1.0 - alpha) * ewma_var + alpha * float(log_rets[t] ** 2)
        out[t] = max(math.sqrt(ewma_var), 1e-4)
    return out


def compute_causal_feature_frame(sdf: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly backward-looking technical features (<= t) for one symbol."""
    o = sdf["Adj_Open"].to_numpy(dtype=np.float64)
    h = sdf["Adj_High"].to_numpy(dtype=np.float64)
    l = sdf["Adj_Low"].to_numpy(dtype=np.float64)
    c = sdf["Adj_Close"].to_numpy(dtype=np.float64)
    v = np.maximum(sdf["Adj_Volume"].to_numpy(dtype=np.float64), 0.0)

    log_c = np.log(np.maximum(c, 1e-8))
    log_rets_1 = np.diff(log_c, prepend=log_c[0])
    log_v = np.log1p(v)

    def _lag_log_ret(k: int) -> np.ndarray:
        arr = np.full(len(c), np.nan, dtype=np.float64)
        arr[k:] = log_c[k:] - log_c[:-k]
        return arr

    sma20 = compute_sma_series(c, 20)
    sma50 = compute_sma_series(c, 50)
    sma200 = compute_sma_series(c, 200)
    ema12 = compute_ema_series(c, 12)
    ema26 = compute_ema_series(c, 26)
    ema50 = compute_ema_series(c, 50)
    rsi14 = compute_rsi_series(c, 14)
    _, _, macd_hist = compute_macd_series(c, 12, 26, 9)
    bb_mid, bb_up, bb_lo = compute_bollinger_series(c, 20, 2.0)
    atr14 = compute_atr_series(h, l, c, 14)
    vol5 = compute_volatility_series(c, 5)
    vol20 = compute_volatility_series(c, 20)
    vol60 = compute_volatility_series(c, 60)

    vol_sma20 = compute_sma_series(log_v, 20)
    bb_span = np.where((bb_up - bb_lo) > 1e-8, bb_up - bb_lo, np.nan)
    hl_span = np.where((h - l) > 1e-8, h - l, np.nan)

    feat_df = pd.DataFrame(
        {
            "Date": sdf["Date"].astype(str).to_numpy(),
            "Symbol": sdf["Symbol"].astype(str).to_numpy(),
            "Adj_Close": c,
            "ewma_vol": _ewma_vol_series(log_rets_1, span=30),
            "ret_1d": _lag_log_ret(1),
            "ret_5d": _lag_log_ret(5),
            "ret_10d": _lag_log_ret(10),
            "ret_20d": _lag_log_ret(20),
            "ret_60d": _lag_log_ret(60),
            "vol_5d": vol5,
            "vol_20d": vol20,
            "vol_60d": vol60,
            "vol_ratio_20_60": np.where(vol60 > 1e-8, vol20 / vol60, 1.0),
            "atr_pct_14": atr14 / np.maximum(c, 1e-8),
            "close_to_sma20": (c / np.where(sma20 > 1e-8, sma20, np.nan)) - 1.0,
            "close_to_sma50": (c / np.where(sma50 > 1e-8, sma50, np.nan)) - 1.0,
            "close_to_sma200": (c / np.where(sma200 > 1e-8, sma200, np.nan)) - 1.0,
            "ema12_to_ema26": (ema12 / np.where(ema26 > 1e-8, ema26, np.nan)) - 1.0,
            "ema26_to_ema50": (ema26 / np.where(ema50 > 1e-8, ema50, np.nan)) - 1.0,
            "bb_pct_b": (c - bb_lo) / bb_span,
            "bb_width": (bb_up - bb_lo) / np.where(bb_mid > 1e-8, bb_mid, np.nan),
            "rsi_14_norm": (rsi14 - 50.0) / 50.0,
            "macd_hist_pct": macd_hist / np.maximum(c, 1e-8),
            "vol_rel_20d": log_v - vol_sma20,
            "intraday_range_pct": (h - l) / np.maximum(c, 1e-8),
            "close_loc_in_range": np.where(np.isnan(hl_span), 0.5, (c - l) / hl_span),
        }
    )

    for h_step in (5, 21):
        target_close = sdf["Adj_Close"].shift(-h_step)
        target_date = sdf["Date"].astype(str).shift(-h_step)
        feat_df[f"target_logret_{h_step}"] = np.log(target_close / sdf["Adj_Close"])
        feat_df[f"target_close_{h_step}"] = target_close
        feat_df[f"target_date_{h_step}"] = target_date

    # Assign strict volatility regime identical to run_walk_forward_validation.py
    feat_df["regime"] = np.where(
        (feat_df["vol_60d"] > 0) & (feat_df["vol_ratio_20_60"] >= 1.25),
        "HIGH",
        "NORMAL_LOW",
    )
    return feat_df


def build_ml_candidates() -> Dict[str, Callable[[], Any]]:
    return {
        "Ridge_Alpha100": lambda: make_pipeline(
            StandardScaler(), Ridge(alpha=100.0, random_state=RANDOM_SEED)
        ),
        "Huber_Robust": lambda: make_pipeline(
            StandardScaler(), HuberRegressor(alpha=5.0, epsilon=1.35, max_iter=500)
        ),
        "RandomForest_d5": lambda: RandomForestRegressor(
            n_estimators=150,
            max_depth=5,
            min_samples_leaf=30,
            max_features=0.5,
            random_state=RANDOM_SEED,
            n_jobs=-1,
        ),
        "HistGB_d3": lambda: HistGradientBoostingRegressor(
            max_depth=3,
            learning_rate=0.03,
            max_iter=120,
            min_samples_leaf=60,
            l2_regularization=10.0,
            random_state=RANDOM_SEED,
        ),
        "LightGBM_d4": lambda: LGBMRegressor(
            n_estimators=150,
            max_depth=4,
            num_leaves=12,
            learning_rate=0.03,
            min_child_samples=60,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=10.0,
            random_state=RANDOM_SEED,
            n_jobs=1,
            verbose=-1,
        ),
        "XGBoost_d3": lambda: XGBRegressor(
            n_estimators=150,
            max_depth=3,
            learning_rate=0.03,
            min_child_weight=50,
            subsample=0.8,
            colsample_bytree=0.8,
            reg_alpha=1.0,
            reg_lambda=10.0,
            random_state=RANDOM_SEED,
            n_jobs=1,
            verbosity=0,
        ),
    }


def _evaluate_prediction_record(
    *,
    sym: str,
    fold_name: str,
    origin_date: str,
    target_date: str,
    horizon: int,
    method: str,
    regime: str,
    spot: float,
    pred_h: float,
    actual_h: float,
    l80_h: float,
    u80_h: float,
    l95_h: float,
    u95_h: float,
) -> Dict[str, Any]:
    ae = abs(actual_h - pred_h)
    se = (actual_h - pred_h) ** 2
    naive_ae = abs(actual_h - spot)
    dir_ok = float((pred_h - spot) * (actual_h - spot) > 0 or (pred_h == spot and actual_h == spot))
    return {
        "symbol": sym,
        "fold": fold_name,
        "origin_date": origin_date,
        "target_date": target_date,
        "horizon": horizon,
        "method": method,
        "regime": regime,
        "ae": ae,
        "se": se,
        "naive_ae": naive_ae,
        "dir_ok": dir_ok,
        "in80": float(l80_h <= actual_h <= u80_h),
        "in95": float(l95_h <= actual_h <= u95_h),
        "w80_pct": (u80_h - l80_h) / spot,
        "w95_pct": (u95_h - l95_h) / spot,
    }


def run_experiment() -> Dict[str, Any]:
    raw = pd.read_csv(ADJUSTED_CSV)
    # Hard governance gate: NEVER touch rows > 2022-06-24 (PURGE_2 / TEST sealed)
    dev = raw[raw["Date"] <= MAX_ALLOWED_DEV_DATE].copy()
    assert dev["Date"].max() <= MAX_ALLOWED_DEV_DATE, "LEAKAGE VIOLATION: Post-cutoff rows detected!"
    dev = dev.sort_values(["Symbol", "Date"]).reset_index(drop=True)

    folds_df = pd.read_csv(WF_PROTOCOL_CSV)
    symbols = sorted(dev["Symbol"].unique())

    feature_frames: List[pd.DataFrame] = []
    close_lookup: Dict[str, Tuple[List[str], np.ndarray]] = {}
    for sym in symbols:
        sdf = dev[dev["Symbol"] == sym].reset_index(drop=True)
        close_lookup[sym] = (sdf["Date"].astype(str).tolist(), sdf["Adj_Close"].to_numpy(dtype=np.float64))
        feature_frames.append(compute_causal_feature_frame(sdf))
    panel = pd.concat(feature_frames, ignore_index=True)

    candidate_factories = build_ml_candidates()
    all_methods = [
        "B0_Naive_Persistence",
        "B1_Moving_Avg_MeanRev",
        "M1_Shrunk_LogDrift_Conformal",
        *candidate_factories.keys(),
    ]

    records: List[Dict[str, Any]] = []

    for _, frow in folds_df.iterrows():
        fold_name = str(frow["fold_name"])
        train_start = str(frow["train_start_date"])
        train_end = str(frow["train_end_date"])
        val_start = str(frow["val_start_date"])
        val_end = min(str(frow["val_end_date"]), MAX_ALLOWED_DEV_DATE)

        for horizon in (5, 21):
            t_col = f"target_logret_{horizon}"
            td_col = f"target_date_{horizon}"
            tc_col = f"target_close_{horizon}"

            # Strict horizon-aware purge: BOTH origin date <= train_end AND target_date < val_start!
            train_mask = (
                (panel["Date"] >= train_start)
                & (panel["Date"] <= train_end)
                & panel[td_col].notna()
                & (panel[td_col] < val_start)
                & panel[t_col].notna()
                & panel[FEATURE_NAMES].notna().all(axis=1)
            )
            train_df = panel.loc[train_mask].copy()
            # Clip extreme target winsorization ONLY computed on training split? Keep exact log-returns unbiased; verify clean finite.
            assert train_df[td_col].max() < val_start, f"LEAKAGE in {fold_name} h={horizon}"

            X_train = train_df[FEATURE_NAMES].to_numpy(dtype=np.float64)
            y_train = train_df[t_col].to_numpy(dtype=np.float64)

            # Use trailing 20% chronological train tail as strictly in-train conformal calibration window
            unique_train_dates = sorted(train_df["Date"].unique())
            cal_split_date = unique_train_dates[int(len(unique_train_dates) * 0.80)]
            fit_sub = train_df[train_df["Date"] < cal_split_date]
            cal_sub = train_df[(train_df["Date"] >= cal_split_date) & (train_df[td_col] <= train_end)]

            fitted_models: Dict[str, Tuple[Any, float, float]] = {}
            for mname, factory in candidate_factories.items():
                # 1. Calibrate conformal normalized interval scales on fit_sub -> cal_sub
                cal_model = factory()
                cal_model.fit(fit_sub[FEATURE_NAMES].to_numpy(dtype=np.float64), fit_sub[t_col].to_numpy(dtype=np.float64))
                pred_cal_lr = cal_model.predict(cal_sub[FEATURE_NAMES].to_numpy(dtype=np.float64))
                sig_cal = cal_sub["ewma_vol"].to_numpy(dtype=np.float64) * math.sqrt(horizon)
                norm_res = np.abs(cal_sub[t_col].to_numpy(dtype=np.float64) - pred_cal_lr) / np.maximum(sig_cal, 1e-5)
                q80 = float(np.clip(np.quantile(norm_res, 0.80) / Z_80, 0.75, 1.85))
                q95 = float(np.clip(np.quantile(norm_res, 0.95) / Z_95, 0.75, 2.10))

                # 2. Fit final fold model on full horizon-purged train_df
                full_model = factory()
                full_model.fit(X_train, y_train)
                fitted_models[mname] = (full_model, q80, q95)

            # Evaluate non-overlapping walk-forward origins identically to Task 12.31
            for sym in symbols:
                dates_sym, closes_sym = close_lookup[sym]
                val_indices = [i for i, d in enumerate(dates_sym) if val_start <= d <= val_end]
                if not val_indices:
                    continue
                sym_panel = panel[(panel["Symbol"] == sym)].set_index("Date")

                for o_idx in range(val_indices[0], val_indices[-1] - horizon + 1, horizon):
                    if o_idx < 252:
                        continue
                    t_idx = o_idx + horizon
                    o_date = dates_sym[o_idx]
                    t_date = dates_sym[t_idx]
                    if t_date > val_end:
                        continue

                    hist_closes = closes_sym[: o_idx + 1]
                    spot = float(hist_closes[-1])
                    actual_h = float(closes_sym[t_idx])
                    prow = sym_panel.loc[o_date]
                    regime = str(prow["regime"])
                    sig_h = float(prow["ewma_vol"]) * math.sqrt(horizon)

                    # Statistical baselines
                    b0_pts, b0_l80, b0_u80, b0_l95, b0_u95 = forecast_naive(hist_closes, horizon)
                    records.append(
                        _evaluate_prediction_record(
                            sym=sym, fold_name=fold_name, origin_date=o_date, target_date=t_date,
                            horizon=horizon, method="B0_Naive_Persistence", regime=regime,
                            spot=spot, pred_h=float(b0_pts[-1]), actual_h=actual_h,
                            l80_h=float(b0_l80[-1]), u80_h=float(b0_u80[-1]),
                            l95_h=float(b0_l95[-1]), u95_h=float(b0_u95[-1]),
                        )
                    )

                    b1_pts, b1_l80, b1_u80, b1_l95, b1_u95 = forecast_moving_average(hist_closes, horizon)
                    records.append(
                        _evaluate_prediction_record(
                            sym=sym, fold_name=fold_name, origin_date=o_date, target_date=t_date,
                            horizon=horizon, method="B1_Moving_Avg_MeanRev", regime=regime,
                            spot=spot, pred_h=float(b1_pts[-1]), actual_h=actual_h,
                            l80_h=float(b1_l80[-1]), u80_h=float(b1_u80[-1]),
                            l95_h=float(b1_l95[-1]), u95_h=float(b1_u95[-1]),
                        )
                    )

                    s80, s95 = _causal_conformal_scales(
                        hist_closes, horizon, lambda sub, hz: forecast_shrunk_drift(sub, hz, 0.25, 1.0, 1.0)
                    )
                    m1_pts, m1_l80, m1_u80, m1_l95, m1_u95 = forecast_shrunk_drift(hist_closes, horizon, 0.25, s80, s95)
                    records.append(
                        _evaluate_prediction_record(
                            sym=sym, fold_name=fold_name, origin_date=o_date, target_date=t_date,
                            horizon=horizon, method="M1_Shrunk_LogDrift_Conformal", regime=regime,
                            spot=spot, pred_h=float(m1_pts[-1]), actual_h=actual_h,
                            l80_h=float(m1_l80[-1]), u80_h=float(m1_u80[-1]),
                            l95_h=float(m1_l95[-1]), u95_h=float(m1_u95[-1]),
                        )
                    )

                    # Trained ML candidates
                    x_origin = prow[FEATURE_NAMES].to_numpy(dtype=np.float64).reshape(1, -1)
                    for mname, (model_obj, q80, q95) in fitted_models.items():
                        pred_lr = float(model_obj.predict(x_origin)[0])
                        pred_h = spot * math.exp(pred_lr)
                        c_log = math.log(spot) + pred_lr
                        l80_h = math.exp(c_log - Z_80 * q80 * sig_h)
                        u80_h = math.exp(c_log + Z_80 * q80 * sig_h)
                        l95_h = math.exp(c_log - max(Z_95 * q95, Z_80 * q80) * sig_h)
                        u95_h = math.exp(c_log + max(Z_95 * q95, Z_80 * q80) * sig_h)
                        records.append(
                            _evaluate_prediction_record(
                                sym=sym, fold_name=fold_name, origin_date=o_date, target_date=t_date,
                                horizon=horizon, method=mname, regime=regime,
                                spot=spot, pred_h=pred_h, actual_h=actual_h,
                                l80_h=l80_h, u80_h=u80_h, l95_h=l95_h, u95_h=u95_h,
                            )
                        )

    res_df = pd.DataFrame(records)

    # Pooled summary + gate evaluation
    summary_rows: List[Dict[str, Any]] = []
    for horizon in (5, 21):
        sub_h = res_df[res_df["horizon"] == horizon]
        b0_mae = float(sub_h[sub_h["method"] == "B0_Naive_Persistence"]["ae"].mean())
        m1_mae = float(sub_h[sub_h["method"] == "M1_Shrunk_LogDrift_Conformal"]["ae"].mean())
        m1_rmse = math.sqrt(float(sub_h[sub_h["method"] == "M1_Shrunk_LogDrift_Conformal"]["se"].mean()))

        # Per-stock B0 MAE map
        b0_by_sym = sub_h[sub_h["method"] == "B0_Naive_Persistence"].groupby("symbol")["ae"].mean().to_dict()

        for mname in all_methods:
            sub = sub_h[sub_h["method"] == mname]
            mae = float(sub["ae"].mean())
            rmse = math.sqrt(float(sub["se"].mean()))
            mase = mae / b0_mae
            dir_acc = float(sub["dir_ok"].mean()) * 100.0
            cov80 = float(sub["in80"].mean()) * 100.0
            cov95 = float(sub["in95"].mean()) * 100.0
            hi = sub[sub["regime"] == "HIGH"]
            lo = sub[sub["regime"] == "NORMAL_LOW"]

            # Fold MASE checks
            folds_beat_b0 = 0
            fold3_mase = None
            for fold_name in sub["fold"].unique():
                sf = sub[sub["fold"] == fold_name]
                sb0 = sub_h[(sub_h["method"] == "B0_Naive_Persistence") & (sub_h["fold"] == fold_name)]
                fmase = float(sf["ae"].mean()) / float(sb0["ae"].mean())
                if fmase < 1.0:
                    folds_beat_b0 += 1
                if "Fold 3" in fold_name:
                    fold3_mase = fmase

            # Stock wins vs B0
            m_by_sym = sub.groupby("symbol")["ae"].mean().to_dict()
            stocks_beat_b0 = sum(1 for s in symbols if m_by_sym[s] < b0_by_sym[s])

            is_ml = mname in candidate_factories
            passed_gate = bool(
                is_ml
                and mae < m1_mae
                and mae < b0_mae
                and rmse <= m1_rmse * 1.005
                and folds_beat_b0 >= 2
                and (fold3_mase is not None and fold3_mase < 1.0)
                and stocks_beat_b0 >= 6
                and 72.0 <= cov80 <= 88.0
                and cov95 >= 90.0
            )

            summary_rows.append(
                {
                    "horizon": horizon,
                    "method": mname,
                    "kind": "ML" if is_ml else "Baseline/Stat",
                    "N": len(sub),
                    "MAE": round(mae, 4),
                    "RMSE": round(rmse, 4),
                    "MASE": round(mase, 4),
                    "DirAcc_Pct": round(dir_acc, 2),
                    "PICP_80_Pct": round(cov80, 2),
                    "PICP_95_Pct": round(cov95, 2),
                    "HighVol_MAE": round(float(hi["ae"].mean()), 4) if len(hi) else None,
                    "NormVol_MAE": round(float(lo["ae"].mean()), 4) if len(lo) else None,
                    "Folds_Beat_B0": f"{folds_beat_b0}/3",
                    "Fold3_MASE": round(fold3_mase, 4) if fold3_mase is not None else None,
                    "Stocks_Beat_B0": f"{stocks_beat_b0}/10",
                    "Gate_Passed": passed_gate,
                }
            )

    summary_df = pd.DataFrame(summary_rows)
    fold_rows: List[Dict[str, Any]] = []
    for horizon in (5, 21):
        for fold_name in folds_df["fold_name"].astype(str).tolist():
            sb0 = res_df[(res_df["horizon"] == horizon) & (res_df["fold"] == fold_name) & (res_df["method"] == "B0_Naive_Persistence")]
            b0_fmae = float(sb0["ae"].mean())
            for mname in all_methods:
                sub = res_df[(res_df["horizon"] == horizon) & (res_df["fold"] == fold_name) & (res_df["method"] == mname)]
                mae = float(sub["ae"].mean())
                rmse = math.sqrt(float(sub["se"].mean()))
                fold_rows.append(
                    {
                        "horizon": horizon,
                        "fold": fold_name,
                        "method": mname,
                        "N": len(sub),
                        "MAE": round(mae, 4),
                        "RMSE": round(rmse, 4),
                        "MASE": round(mae / b0_fmae, 4),
                        "DirAcc_Pct": round(float(sub["dir_ok"].mean()) * 100.0, 2),
                        "PICP_80_Pct": round(float(sub["in80"].mean()) * 100.0, 2),
                        "PICP_95_Pct": round(float(sub["in95"].mean()) * 100.0, 2),
                    }
                )
    fold_df = pd.DataFrame(fold_rows)

    stock_rows: List[Dict[str, Any]] = []
    for horizon in (5, 21):
        for sym in symbols:
            b0_smae = float(res_df[(res_df["horizon"] == horizon) & (res_df["symbol"] == sym) & (res_df["method"] == "B0_Naive_Persistence")]["ae"].mean())
            for mname in all_methods:
                sub = res_df[(res_df["horizon"] == horizon) & (res_df["symbol"] == sym) & (res_df["method"] == mname)]
                mae = float(sub["ae"].mean())
                stock_rows.append(
                    {
                        "horizon": horizon,
                        "symbol": sym,
                        "method": mname,
                        "N": len(sub),
                        "MAE": round(mae, 4),
                        "MASE": round(mae / b0_smae, 4),
                        "DirAcc_Pct": round(float(sub["dir_ok"].mean()) * 100.0, 2),
                    }
                )
    stock_df = pd.DataFrame(stock_rows)

    summary_df.to_csv(EXP_DIR / "model_comparison.csv", index=False)
    fold_df.to_csv(EXP_DIR / "walk_forward_by_fold.csv", index=False)
    stock_df.to_csv(EXP_DIR / "stock_wise_metrics.csv", index=False)

    print("=== POOLED ML VS BASELINES (Date <= 2022-06-24, ZERO TEST DATA) ===")
    print(summary_df.to_string(index=False))
    return {
        "summary": summary_df,
        "by_fold": fold_df,
        "by_stock": stock_df,
        "approved_models": summary_df[summary_df["Gate_Passed"]].to_dict("records"),
    }


if __name__ == "__main__":
    run_experiment()
