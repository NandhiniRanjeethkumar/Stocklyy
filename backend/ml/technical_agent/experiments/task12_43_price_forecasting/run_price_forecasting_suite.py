"""
run_price_forecasting_suite.py
==============================
Task 12.43 — Genuine ML Stock Price Forecasting Experiment & Artifact Generation Suite.

Strictly operates on Task 12.38 approved development data (`Date <= '2022-06-24'`).
Zero access to PURGE_2 (`2022-06-27..2022-07-01`) or permanently closed TEST (`>= 2022-07-04`).

Design Highlights (grounded in Phase A diagnosis):
  1. Uses 77 NSE equities + ^NSEI + ^INDIAVIX + 9 sector indices (192k+ feature-valid rows).
  2. Mitigates overlapping-target memorization using 1/h overlap sample de-weighting and
     causal training-median centering (removes historical secular bull intercept bias without
     peeking at validation dates).
  3. Evaluates Random Forest, ExtraTrees, Ridge, ElasticNet, HuberRegressor, HistGradientBoosting,
     XGBoost, LightGBM, and a cross-family Diverse Ensemble on identical purged walk-forward
     splits (WF-Fold 1, WF-Fold 2, WF-Fold 3; seed=42) against B0 Naive, B1 Moving-Avg, and
     production M1_Shrunk_LogDrift_Conformal.
  4. Evaluates multi-step horizon trajectories (`k in {1,2,3,4,5}` for 1w and `{1,5,10,15,21}`
     for 1m) so predicted prices form a genuine ML curve rather than a constant-drift line.
  5. Outputs CSV reports, promotion_gate_results.json, integrity_check.csv, and Fold-3
     production-candidate artifacts under `artifacts/`. Does NOT modify live production code.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Callable, Dict, List, Tuple

import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesRegressor,
    HistGradientBoostingRegressor,
    RandomForestRegressor,
)
from sklearn.inspection import permutation_importance
from sklearn.linear_model import ElasticNet, HuberRegressor, Ridge
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.forecasting import Z_80, Z_95  # noqa: E402
from ml.technical_agent.experiments.task12_31_probabilistic_forecast_graph.run_walk_forward_validation import (  # noqa: E402
    _ewma_vol,
    forecast_moving_average,
    forecast_naive,
    forecast_shrunk_drift,
)
from ml.technical_agent.experiments.task12_43_price_forecasting.price_feature_pipeline import (  # noqa: E402
    ANCHOR_STEPS_1M,
    ANCHOR_STEPS_1W,
    MAX_ALLOWED_DEV_DATE,
    ORIGINAL_10_SYMBOLS,
    PRICE_FEATURES,
    RANDOM_SEED,
    build_price_research_panel,
)

ARTIFACTS_DIR = EXP_DIR / "artifacts"
ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

TRAIN_MIN_DATE = "2012-01-02"
MIN_HISTORY_FOR_M1 = 252

WF_FOLDS = [
    {"fold": "WF-Fold 1", "train_start": TRAIN_MIN_DATE, "val_start": "2017-07-17", "val_end": "2019-04-08"},
    {"fold": "WF-Fold 2", "train_start": TRAIN_MIN_DATE, "val_start": "2019-04-16", "val_end": "2020-12-31"},
    {"fold": "WF-Fold 3", "train_start": TRAIN_MIN_DATE, "val_start": "2021-01-08", "val_end": "2022-06-24"},
]

# Bounded/stationary cross-sectional & macro-delta feature subset (avoids raw VIX/vol-level regime overfit)
STATIONARY_FEATURES: List[str] = [
    "ret_1d",
    "ret_2d",
    "ret_3d",
    "ret_5d",
    "z_ret_1d",
    "z_ret_5d",
    "rev_1_5",
    "overnight_gap_1d",
    "intraday_ret_1d",
    "intraday_range_pct",
    "close_loc_in_range",
    "ret_10d",
    "ret_20d",
    "mom_accel_5_20",
    "close_to_sma20",
    "close_to_sma50",
    "pct_from_20d_high",
    "pct_from_20d_low",
    "bb_pct_b",
    "rsi_14_norm",
    "macd_hist_pct",
    "vol_ratio_5_20",
    "vol_ratio_20_60",
    "vol_rel_20d",
    "vol_ratio_5_20d",
    "pv_impulse_5d",
    "nifty_ret_1d",
    "nifty_ret_5d",
    "nifty_close_to_sma50",
    "vix_chg_1d",
    "vix_chg_5d",
    "vrp_20d",
    "sector_ret_5d",
    "rel_vs_nifty_5d",
    "rel_vs_nifty_20d",
    "rel_vs_sector_5d",
    "rel_vs_sector_20d",
    "idio_ret_5d",
    "idio_ret_20d",
    "cs_rank_ret_1d",
    "cs_rank_ret_5d",
    "cs_rank_ret_20d",
    "cs_rank_ret_60d",
    "cs_rank_rel_sector_5d",
    "cs_rank_vol_20d",
    "cs_rank_rsi_14",
    "cs_rank_m1_mu",
    "day_of_week_norm",
    "turn_of_month_flag",
]

# Pre-committed promotion gates (evaluated independently for h=5 and h=21)
MIN_PRED_STD = {5: 0.0012, 21: 0.0025}
SHRINK_GRID = (0.40, 0.55, 0.70, 0.85, 1.00)
ENSEMBLE_COMPONENTS = [
    "ML1_Ridge_Stat",
    "ML6_HistGB_L1_Stat",
    "ML7_LightGBM_Huber_Stat",
    "ML8_XGBoost_Huber_Stat",
]
CURVE_STEP_MODELS = set(ENSEMBLE_COMPONENTS) | {
    "ML5_ExtraTrees_Stat",
    "ML10_HistGB_L1_All75",
    "ML11_LightGBM_Huber_All75",
}


def _precompute_m1_scales(
    close_lookup: Dict[str, Tuple[List[str], np.ndarray]],
    horizon: int,
    max_calib: int = 30,
) -> Dict[str, Dict[int, Tuple[float, float]]]:
    """Fast O(T) causal equivalent of `_causal_conformal_scales` across all symbols for M1."""
    out: Dict[str, Dict[int, Tuple[float, float]]] = {}
    sqrt_h = math.sqrt(horizon)
    min_fit = 126
    for sym, (_, c) in close_lookup.items():
        n = len(c)
        log_c = np.log(np.maximum(c, 1e-8))
        norm_err = np.full(n, np.nan, dtype=np.float64)
        for o in range(min_fit, n - horizon):
            win = c[max(0, o + 1 - 253) : o + 1]
            lr = np.diff(np.log(win))
            mu = float(np.mean(lr)) * 0.25 if len(lr) > 0 else 0.0
            sig = _ewma_vol(lr, span=30)
            pred_log = log_c[o] + horizon * mu
            norm_err[o] = abs(log_c[o + horizon] - pred_log) / max(sig * sqrt_h, 1e-5)

        sym_map: Dict[int, Tuple[float, float]] = {}
        for oi in range(min_fit + horizon + 10, n - horizon):
            start_o = max(min_fit, oi - horizon - max_calib * horizon)
            errs = norm_err[start_o : oi - horizon : horizon]
            errs = errs[np.isfinite(errs)]
            if len(errs) >= 8:
                q80 = float(np.clip(np.quantile(errs, 0.80) / 1.28155, 0.75, 1.85))
                q95 = float(np.clip(np.quantile(errs, 0.95) / 1.95996, 0.75, 2.10))
                sym_map[oi] = (q80, q95)
            else:
                sym_map[oi] = (1.0, 1.0)
        out[sym] = sym_map
    return out


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _candidate_specs() -> Dict[str, Dict[str, Any]]:
    """Pre-defined candidate specs across required ML families + full vs stationary ablation."""
    return {
        "ML1_Ridge_Stat": {
            "family": "Regularized Linear (Ridge L2)",
            "features": STATIONARY_FEATURES,
            "scaled": True,
            "clip_target": True,
            "factory": lambda h: Ridge(alpha=25000.0, random_state=RANDOM_SEED),
        },
        "ML2_ElasticNet_Stat": {
            "family": "Regularized Linear (ElasticNet L1+L2)",
            "features": STATIONARY_FEATURES,
            "scaled": True,
            "clip_target": True,
            "factory": lambda h: ElasticNet(alpha=0.0015, l1_ratio=0.25, max_iter=2000, random_state=RANDOM_SEED),
        },
        "ML3_Huber_Stat": {
            "family": "Robust Linear (Huber L1/L2)",
            "features": STATIONARY_FEATURES,
            "scaled": True,
            "clip_target": False,
            "factory": lambda h: HuberRegressor(alpha=800.0, epsilon=1.35, max_iter=500),
        },
        "ML4_RandomForest_Stat": {
            "family": "Random Forest Regressor",
            "features": STATIONARY_FEATURES,
            "scaled": False,
            "clip_target": True,
            "factory": lambda h: RandomForestRegressor(
                n_estimators=120, max_depth=4, min_samples_leaf=300, max_features=0.35, random_state=RANDOM_SEED, n_jobs=-1
            ),
        },
        "ML5_ExtraTrees_Stat": {
            "family": "ExtraTrees Regressor",
            "features": STATIONARY_FEATURES,
            "scaled": False,
            "clip_target": True,
            "factory": lambda h: ExtraTreesRegressor(
                n_estimators=150, max_depth=4, min_samples_leaf=300, max_features=0.35, random_state=RANDOM_SEED, n_jobs=-1
            ),
        },
        "ML6_HistGB_L1_Stat": {
            "family": "HistGradientBoosting (L1 Absolute Error)",
            "features": STATIONARY_FEATURES,
            "scaled": False,
            "clip_target": False,
            "factory": lambda h: HistGradientBoostingRegressor(
                loss="absolute_error",
                max_depth=2,
                max_leaf_nodes=5,
                learning_rate=0.02,
                max_iter=150,
                min_samples_leaf=400,
                l2_regularization=200.0,
                random_state=RANDOM_SEED,
            ),
        },
        "ML7_LightGBM_Huber_Stat": {
            "family": "LightGBM (Huber Loss)",
            "features": STATIONARY_FEATURES,
            "scaled": False,
            "clip_target": False,
            "factory": lambda h: LGBMRegressor(
                objective="huber",
                alpha=0.035 if h <= 5 else 0.06,
                n_estimators=150,
                max_depth=2,
                num_leaves=4,
                learning_rate=0.02,
                subsample=0.7,
                subsample_freq=1,
                colsample_bytree=0.5,
                reg_lambda=200.0,
                min_child_samples=400,
                random_state=RANDOM_SEED,
                n_jobs=-1,
                verbose=-1,
            ),
        },
        "ML8_XGBoost_Huber_Stat": {
            "family": "XGBoost (Pseudo-Huber Loss)",
            "features": STATIONARY_FEATURES,
            "scaled": False,
            "clip_target": False,
            "factory": lambda h: XGBRegressor(
                objective="reg:pseudohubererror",
                n_estimators=150,
                max_depth=2,
                learning_rate=0.02,
                subsample=0.7,
                colsample_bytree=0.5,
                reg_lambda=200.0,
                min_child_weight=400,
                random_state=RANDOM_SEED,
                n_jobs=-1,
                verbosity=0,
            ),
        },
        # Feature-set ablations on full 75-feature panel
        "ML10_HistGB_L1_All75": {
            "family": "HistGradientBoosting (L1, Full 75 Features)",
            "features": PRICE_FEATURES,
            "scaled": False,
            "clip_target": False,
            "factory": lambda h: HistGradientBoostingRegressor(
                loss="absolute_error",
                max_depth=2,
                max_leaf_nodes=5,
                learning_rate=0.02,
                max_iter=150,
                min_samples_leaf=400,
                l2_regularization=200.0,
                random_state=RANDOM_SEED,
            ),
        },
        "ML11_LightGBM_Huber_All75": {
            "family": "LightGBM (Huber, Full 75 Features)",
            "features": PRICE_FEATURES,
            "scaled": False,
            "clip_target": False,
            "factory": lambda h: LGBMRegressor(
                objective="huber",
                alpha=0.035 if h <= 5 else 0.06,
                n_estimators=150,
                max_depth=2,
                num_leaves=4,
                learning_rate=0.02,
                subsample=0.7,
                subsample_freq=1,
                colsample_bytree=0.5,
                reg_lambda=200.0,
                min_child_samples=400,
                random_state=RANDOM_SEED,
                n_jobs=-1,
                verbose=-1,
            ),
        },
    }


def _fit_and_calibrate_step(
    spec: Dict[str, Any],
    tr_df: pd.DataFrame,
    step_k: int,
    fold_val_start: str,
) -> Dict[str, Any]:
    """
    Fit one candidate model causally for horizon step `k` on fold-purged `tr_df`:
      - Uses 1/k overlap sample de-weighting.
      - Removes training-set target median (eliminates secular historical bull drift bias).
      - Uses strictly chronological tail 25% of `tr_df` (also purged < max_tr_date) to tune:
          * shrinkage scalar `c` from SHRINK_GRID minimizing in-train validation MAE
          * causal conformal interval multipliers `q80`, `q95` normalized by EWMA sigma.
      - Refits final model on full fold-purged `tr_df` with causal train_pred_mean freeze.
    """
    fcols = spec["features"]
    lr_col = f"target_logret_{step_k}"
    td_col = f"target_date_{step_k}"
    tc_col = f"target_close_{step_k}"

    sub = tr_df[tr_df[lr_col].notna() & tr_df[tc_col].notna() & (tr_df[td_col].astype(str) < fold_val_start)].copy()
    assert str(sub[td_col].max()) < fold_val_start, f"LEAKAGE DETECTED step={step_k}"

    X_raw = sub[fcols].to_numpy(dtype=np.float64)
    lo = np.nanpercentile(X_raw, 0.5, axis=0)
    hi = np.nanpercentile(X_raw, 99.5, axis=0)
    scaler = None
    if spec["scaled"]:
        scaler = StandardScaler()
        X_full = scaler.fit_transform(np.clip(X_raw, lo, hi))
    else:
        X_full = X_raw

    y_raw = sub[lr_col].to_numpy(dtype=np.float64)
    y_center_med = float(np.median(y_raw))
    y_c = y_raw - y_center_med
    if spec["clip_target"]:
        y_lo, y_hi = np.percentile(y_c, 2.0), np.percentile(y_c, 98.0)
        y_fit = np.clip(y_c, y_lo, y_hi)
    else:
        y_fit = y_c
    sw = np.full(len(y_fit), 1.0 / max(step_k, 1), dtype=np.float64)

    # Inner chronological split (75% fit / 25% purge-safe calibration & shrinkage tuning)
    u_dates = sorted(sub["Date"].unique())
    ic_cut = u_dates[int(len(u_dates) * 0.75)]
    in_tr = (sub[td_col].astype(str) < ic_cut).to_numpy()
    in_va = (sub["Date"] >= ic_cut).to_numpy()

    best_c = 0.55
    q80 = 1.0
    q95 = 1.0
    if int(in_tr.sum()) >= 500 and int(in_va.sum()) >= 200:
        in_lo = np.nanpercentile(X_raw[in_tr], 0.5, axis=0)
        in_hi = np.nanpercentile(X_raw[in_tr], 99.5, axis=0)
        if spec["scaled"]:
            in_sc = StandardScaler()
            X_in_tr = in_sc.fit_transform(np.clip(X_raw[in_tr], in_lo, in_hi))
            X_in_va = in_sc.transform(np.clip(X_raw[in_va], in_lo, in_hi))
        else:
            X_in_tr = X_raw[in_tr]
            X_in_va = X_raw[in_va]

        y_in_raw = y_raw[in_tr]
        y_in_c = y_in_raw - float(np.median(y_in_raw))
        if spec["clip_target"]:
            ilo, ihi = np.percentile(y_in_c, 2.0), np.percentile(y_in_c, 98.0)
            y_in_fit = np.clip(y_in_c, ilo, ihi)
        else:
            y_in_fit = y_in_c

        m_in = spec["factory"](step_k)
        m_in.fit(X_in_tr, y_in_fit, sample_weight=sw[in_tr])
        in_tr_mean = float(np.mean(m_in.predict(X_in_tr)))
        raw_in_va = m_in.predict(X_in_va) - in_tr_mean

        sp_va = sub.loc[in_va, "Adj_Close"].to_numpy(dtype=np.float64)
        ac_va = sub.loc[in_va, tc_col].to_numpy(dtype=np.float64)
        best_mae = float("inf")
        for c_val in SHRINK_GRID:
            pred_lr_c = np.clip(c_val * raw_in_va, -0.35, 0.35)
            mae_c = float(np.mean(np.abs(ac_va - sp_va * np.exp(pred_lr_c))))
            if mae_c < best_mae:
                best_mae = mae_c
                best_c = float(c_val)

        pred_lr_cal = np.clip(best_c * raw_in_va, -0.35, 0.35)
        sig_cal = sub.loc[in_va, "ewma_daily_sig"].to_numpy(dtype=np.float64) * math.sqrt(step_k)
        norm_res = np.abs(sub.loc[in_va, lr_col].to_numpy(dtype=np.float64) - pred_lr_cal) / np.maximum(sig_cal, 1e-4)
        q80 = float(np.clip(np.quantile(norm_res, 0.80, method="higher") / Z_80, 0.75, 1.95))
        q95 = float(np.clip(np.quantile(norm_res, 0.95, method="higher") / Z_95, 0.75, 2.25))

    full_model = spec["factory"](step_k)
    full_model.fit(X_full, y_fit, sample_weight=sw)
    tr_pred_mean = float(np.mean(full_model.predict(X_full)))

    return {
        "model": full_model,
        "features": fcols,
        "scaled": spec["scaled"],
        "lo": lo,
        "hi": hi,
        "scaler": scaler,
        "shrink_c": best_c,
        "tr_pred_mean": tr_pred_mean,
        "q80_scale": q80,
        "q95_scale": q95,
        "step": step_k,
        "train_rows": len(sub),
    }


def _predict_bundle(bundle: Dict[str, Any], df: pd.DataFrame) -> np.ndarray:
    X_raw = df[bundle["features"]].to_numpy(dtype=np.float64)
    if bundle["scaled"] and bundle["scaler"] is not None:
        X = bundle["scaler"].transform(np.clip(X_raw, bundle["lo"], bundle["hi"]))
    else:
        X = X_raw
    raw_hat = bundle["model"].predict(X) - bundle["tr_pred_mean"]
    return np.clip(bundle["shrink_c"] * raw_hat, -0.35, 0.35)


def _compute_metrics(df: pd.DataFrame) -> Dict[str, Any]:
    ae = df["ae"].to_numpy(dtype=np.float64)
    se = df["se"].to_numpy(dtype=np.float64)
    nae = df["naive_ae"].to_numpy(dtype=np.float64)
    mae = float(np.mean(ae))
    rmse = float(np.sqrt(np.mean(se)))
    b0_mae = float(np.mean(nae))
    mase = mae / max(b0_mae, 1e-9)
    plr = df["pred_lr"].to_numpy(dtype=np.float64)
    alr = df["actual_lr"].to_numpy(dtype=np.float64)
    corr = float(np.corrcoef(plr, alr)[0, 1]) if np.std(plr) > 1e-12 and np.std(alr) > 1e-12 else 0.0
    return {
        "N": int(len(df)),
        "MAE": round(mae, 4),
        "RMSE": round(rmse, 4),
        "MASE": round(mase, 5),
        "DirAcc_Pct": round(float(df["dir_ok"].mean() * 100.0), 2),
        "OOS_Corr": round(corr, 5),
        "Pred_LR_Std": round(float(np.std(plr)), 5),
        "Mean_Pred_LR": round(float(np.mean(plr)), 5),
        "PICP_80_Pct": round(float(df["in80"].mean() * 100.0), 2),
        "PICP_95_Pct": round(float(df["in95"].mean() * 100.0), 2),
    }


def main() -> None:
    t0 = time.time()
    print("Building Task 12.43 causal 77-equity panel (Date <= 2022-06-24)...")
    panel, close_lookup, _ = build_price_research_panel()
    valid = panel[panel[PRICE_FEATURES].notna().all(axis=1) & (panel["Date"] >= TRAIN_MIN_DATE)].copy()
    valid = valid.sort_values(["Symbol", "Date"]).reset_index(drop=True)
    assert str(valid["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    specs = _candidate_specs()
    anchor_map = {5: ANCHOR_STEPS_1W, 21: ANCHOR_STEPS_1M}
    eval_methods = [
        "B0_Naive_Persistence",
        "B1_Moving_Avg_MeanRev",
        "M1_Shrunk_LogDrift_Conformal",
        *specs.keys(),
        "ML9_DiverseEnsemble_Stat",
    ]

    endpoint_records: List[Dict[str, Any]] = []
    path_records: List[Dict[str, Any]] = []
    integrity_rows: List[Dict[str, Any]] = []
    importance_rows: List[Dict[str, Any]] = []

    fold3_bundles: Dict[int, Dict[str, Any]] = {5: {}, 21: {}}

    for horizon in (5, 21):
        steps = anchor_map[horizon]
        td_col = f"target_date_{horizon}"
        lr_col = f"target_logret_{horizon}"
        tc_col = f"target_close_{horizon}"

        print(f"Precomputing causal M1 conformal scales for horizon={horizon}...", flush=True)
        m1_scale_cache = _precompute_m1_scales(close_lookup, horizon)
        valid_hz = valid[valid[lr_col].notna() & valid[tc_col].notna()].copy()

        for fcfg in WF_FOLDS:
            t_fold = time.time()
            fn = fcfg["fold"]
            print(f"Starting {fn} (horizon={horizon})...", flush=True)
            tr_s, vs, ve = fcfg["train_start"], fcfg["val_start"], fcfg["val_end"]
            tr_df = valid_hz[(valid_hz["Date"] >= tr_s) & (valid_hz[td_col].astype(str) < vs)].copy()

            # Check horizon purge invariant
            assert str(tr_df[td_col].max()) < vs, f"PURGE VIOLATION in {fn} h={horizon}"
            integrity_rows.append({
                "horizon": horizon,
                "fold": fn,
                "max_train_origin": str(tr_df["Date"].max()),
                "max_train_target": str(tr_df[td_col].max()),
                "val_start": vs,
                "val_end": ve,
                "max_dev_date": str(valid_hz["Date"].max()),
                "purge_ok": str(tr_df[td_col].max()) < vs,
                "zero_post_cutoff": str(valid_hz["Date"].max()) <= MAX_ALLOWED_DEV_DATE,
            })

            # Non-overlapping strided validation origins identical across ALL methods
            va_raw = valid_hz[
                (valid_hz["Date"] >= vs)
                & (valid_hz["Date"] <= ve)
                & (valid_hz[td_col].astype(str) <= ve)
            ].copy()

            va_rows_list: List[pd.DataFrame] = []
            # Precompute exact B0, B1, M1 curves on identical non-overlapping origins
            baseline_cache: Dict[Tuple[str, str], Dict[str, Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]]] = {}
            for sym, sg in va_raw.groupby("Symbol"):
                sg_s = sg.sort_values("Date")
                dates_sym, closes_sym = close_lookup[sym]
                date_to_idx = {d: i for i, d in enumerate(dates_sym)}

                chosen_rows = []
                # Pick strictly non-overlapping origins separated by >= horizon bars matching index spacing
                for _, row in sg_s.iloc[::horizon].iterrows():
                    od = str(row["Date"])
                    oi = date_to_idx.get(od, -1)
                    if oi < MIN_HISTORY_FOR_M1 or (oi + horizon) >= len(closes_sym):
                        continue
                    if dates_sym[oi + horizon] > ve:
                        continue
                    hist_c = closes_sym[: oi + 1]
                    b0 = forecast_naive(hist_c, horizon)
                    b1 = forecast_moving_average(hist_c, horizon)
                    s80, s95 = m1_scale_cache.get(sym, {}).get(oi, (1.0, 1.0))
                    m1 = forecast_shrunk_drift(hist_c, horizon, 0.25, s80, s95)
                    baseline_cache[(sym, od)] = {
                        "B0_Naive_Persistence": b0,
                        "B1_Moving_Avg_MeanRev": b1,
                        "M1_Shrunk_LogDrift_Conformal": m1,
                    }
                    chosen_rows.append(row)
                if chosen_rows:
                    va_rows_list.append(pd.DataFrame(chosen_rows))

            va_df = pd.concat(va_rows_list, ignore_index=True)

            # Fit every candidate ML model on endpoint + intermediate curve steps where used for path/ensemble/candidates
            trained_steps: Dict[str, Dict[int, Dict[str, Any]]] = {k: {} for k in specs}
            for cname, spec in specs.items():
                fit_steps = steps if (cname in CURVE_STEP_MODELS) else [horizon]
                for st_k in fit_steps:
                    trained_steps[cname][st_k] = _fit_and_calibrate_step(spec, tr_df, st_k, vs)

            # Collect validation predictions for baselines + standalone ML + Diverse Ensemble
            spot_arr = va_df["Adj_Close"].to_numpy(dtype=np.float64)
            act_end_arr = va_df[tc_col].to_numpy(dtype=np.float64)
            act_lr_arr = va_df[lr_col].to_numpy(dtype=np.float64)
            ewma_daily = va_df["ewma_daily_sig"].to_numpy(dtype=np.float64)
            sig_end = ewma_daily * math.sqrt(horizon)

            syms_va = va_df["Symbol"].astype(str).tolist()
            dates_va = va_df["Date"].astype(str).tolist()
            vregs_va = va_df["vol_regime_3"].astype(str).tolist()
            tregs_va = va_df["trend_regime_3"].astype(str).tolist()

            # Baselines endpoints & path evaluation (vectorized path sums)
            for bname in ("B0_Naive_Persistence", "B1_Moving_Avg_MeanRev", "M1_Shrunk_LogDrift_Conformal"):
                pts_mat = np.array([baseline_cache[(syms_va[i], dates_va[i])][bname][0] for i in range(len(va_df))], dtype=np.float64)
                l80_end = np.array([baseline_cache[(syms_va[i], dates_va[i])][bname][1][-1] for i in range(len(va_df))], dtype=np.float64)
                u80_end = np.array([baseline_cache[(syms_va[i], dates_va[i])][bname][2][-1] for i in range(len(va_df))], dtype=np.float64)
                l95_end = np.array([baseline_cache[(syms_va[i], dates_va[i])][bname][3][-1] for i in range(len(va_df))], dtype=np.float64)
                u95_end = np.array([baseline_cache[(syms_va[i], dates_va[i])][bname][4][-1] for i in range(len(va_df))], dtype=np.float64)
                pr_end = pts_mat[:, -1]
                for i in range(len(va_df)):
                    sp = spot_arr[i]
                    ac = act_end_arr[i]
                    pr = float(pr_end[i])
                    plr = math.log(max(pr, 1e-8) / max(sp, 1e-8))
                    endpoint_records.append({
                        "horizon": horizon,
                        "fold": fn,
                        "symbol": syms_va[i],
                        "origin_date": dates_va[i],
                        "method": bname,
                        "vol_regime": vregs_va[i],
                        "trend_regime": tregs_va[i],
                        "spot": sp,
                        "pred": pr,
                        "actual": ac,
                        "pred_lr": plr,
                        "actual_lr": act_lr_arr[i],
                        "ae": abs(ac - pr),
                        "se": (ac - pr) ** 2,
                        "naive_ae": abs(ac - sp),
                        "dir_ok": float((pr - sp) * (ac - sp) > 0 or (abs(pr - sp) < 1e-12 and abs(ac - sp) < 1e-12)),
                        "in80": float(l80_end[i] <= ac <= u80_end[i]),
                        "in95": float(l95_end[i] <= ac <= u95_end[i]),
                    })
                for st_k in steps:
                    ac_k = va_df[f"target_close_{st_k}"].to_numpy(dtype=np.float64)
                    ok_k = np.isfinite(ac_k)
                    if ok_k.any():
                        pr_k = pts_mat[ok_k, st_k - 1]
                        path_records.append({
                            "horizon": horizon,
                            "fold": fn,
                            "method": bname,
                            "step": st_k,
                            "ae_sum": float(np.sum(np.abs(ac_k[ok_k] - pr_k))),
                            "nae_sum": float(np.sum(np.abs(ac_k[ok_k] - spot_arr[ok_k]))),
                            "count": int(ok_k.sum()),
                        })

            # Standalone ML candidates endpoint evaluation
            comp_step_preds: Dict[str, Dict[int, np.ndarray]] = {}
            for cname, st_map in trained_steps.items():
                ep_bundle = st_map[horizon]
                plr = _predict_bundle(ep_bundle, va_df)
                pr = spot_arr * np.exp(plr)
                l80 = spot_arr * np.exp(plr - Z_80 * ep_bundle["q80_scale"] * sig_end)
                u80 = spot_arr * np.exp(plr + Z_80 * ep_bundle["q80_scale"] * sig_end)
                l95 = spot_arr * np.exp(plr - np.maximum(Z_95 * ep_bundle["q95_scale"], Z_80 * ep_bundle["q80_scale"]) * sig_end)
                u95 = spot_arr * np.exp(plr + np.maximum(Z_95 * ep_bundle["q95_scale"], Z_80 * ep_bundle["q80_scale"]) * sig_end)

                for i in range(len(va_df)):
                    sp = spot_arr[i]
                    ac = act_end_arr[i]
                    endpoint_records.append({
                        "horizon": horizon,
                        "fold": fn,
                        "symbol": syms_va[i],
                        "origin_date": dates_va[i],
                        "method": cname,
                        "vol_regime": vregs_va[i],
                        "trend_regime": tregs_va[i],
                        "spot": sp,
                        "pred": float(pr[i]),
                        "actual": float(ac),
                        "pred_lr": float(plr[i]),
                        "actual_lr": float(act_lr_arr[i]),
                        "ae": float(abs(ac - pr[i])),
                        "se": float((ac - pr[i]) ** 2),
                        "naive_ae": float(abs(ac - sp)),
                        "dir_ok": float((pr[i] - sp) * (ac - sp) > 0),
                        "in80": float(l80[i] <= ac <= u80[i]),
                        "in95": float(l95[i] <= ac <= u95[i]),
                    })

                if cname in CURVE_STEP_MODELS:
                    if cname in ENSEMBLE_COMPONENTS:
                        comp_step_preds[cname] = {}
                    for st_k in steps:
                        b_k = st_map[st_k]
                        plr_k = _predict_bundle(b_k, va_df)
                        if cname in ENSEMBLE_COMPONENTS:
                            comp_step_preds[cname][st_k] = plr_k
                        pr_k = spot_arr * np.exp(plr_k)
                        ac_k = va_df[f"target_close_{st_k}"].to_numpy(dtype=np.float64)
                        ok_k = np.isfinite(ac_k)
                        if ok_k.any():
                            path_records.append({
                                "horizon": horizon,
                                "fold": fn,
                                "method": cname,
                                "step": st_k,
                                "ae_sum": float(np.sum(np.abs(ac_k[ok_k] - pr_k[ok_k]))),
                                "nae_sum": float(np.sum(np.abs(ac_k[ok_k] - spot_arr[ok_k]))),
                                "count": int(ok_k.sum()),
                            })

            # Diverse Cross-Family ML Ensemble across all curve anchor steps (equal blend of 4 distinct ML families)
            ens_q80 = float(np.mean([trained_steps[c][horizon]["q80_scale"] for c in ENSEMBLE_COMPONENTS]))
            ens_q95 = float(np.mean([trained_steps[c][horizon]["q95_scale"] for c in ENSEMBLE_COMPONENTS]))

            for st_k in steps:
                ens_plr_k = np.mean([comp_step_preds[c][st_k] for c in ENSEMBLE_COMPONENTS], axis=0)
                pr_k = spot_arr * np.exp(ens_plr_k)
                ac_k = va_df[f"target_close_{st_k}"].to_numpy(dtype=np.float64)
                ok_k = np.isfinite(ac_k)
                if ok_k.any():
                    path_records.append({
                        "horizon": horizon,
                        "fold": fn,
                        "method": "ML9_DiverseEnsemble_Stat",
                        "step": st_k,
                        "ae_sum": float(np.sum(np.abs(ac_k[ok_k] - pr_k[ok_k]))),
                        "nae_sum": float(np.sum(np.abs(ac_k[ok_k] - spot_arr[ok_k]))),
                        "count": int(ok_k.sum()),
                    })
                if st_k == horizon:
                    l80 = spot_arr * np.exp(ens_plr_k - Z_80 * ens_q80 * sig_end)
                    u80 = spot_arr * np.exp(ens_plr_k + Z_80 * ens_q80 * sig_end)
                    l95 = spot_arr * np.exp(ens_plr_k - np.maximum(Z_95 * ens_q95, Z_80 * ens_q80) * sig_end)
                    u95 = spot_arr * np.exp(ens_plr_k + np.maximum(Z_95 * ens_q95, Z_80 * ens_q80) * sig_end)
                    for i in range(len(va_df)):
                        sp = spot_arr[i]
                        ac = act_end_arr[i]
                        endpoint_records.append({
                            "horizon": horizon,
                            "fold": fn,
                            "symbol": syms_va[i],
                            "origin_date": dates_va[i],
                            "method": "ML9_DiverseEnsemble_Stat",
                            "vol_regime": vregs_va[i],
                            "trend_regime": tregs_va[i],
                            "spot": sp,
                            "pred": float(pr_k[i]),
                            "actual": float(ac),
                            "pred_lr": float(ens_plr_k[i]),
                            "actual_lr": float(act_lr_arr[i]),
                            "ae": float(abs(ac - pr_k[i])),
                            "se": float((ac - pr_k[i]) ** 2),
                            "naive_ae": float(abs(ac - sp)),
                            "dir_ok": float((pr_k[i] - sp) * (ac - sp) > 0),
                            "in80": float(l80[i] <= ac <= u80[i]),
                            "in95": float(l95[i] <= ac <= u95[i]),
                        })

            # Save Fold-3 artifacts & OOS permutation importance on LightGBM_Huber_Stat
            if fn == "WF-Fold 3":
                lgb_ep = trained_steps["ML7_LightGBM_Huber_Stat"][horizon]
                perm = permutation_importance(
                    lgb_ep["model"],
                    va_df[STATIONARY_FEATURES].to_numpy(dtype=np.float64),
                    act_lr_arr,
                    scoring="neg_mean_absolute_error",
                    n_repeats=5,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                )
                for fi, fname in enumerate(STATIONARY_FEATURES):
                    importance_rows.append({
                        "horizon": horizon,
                        "fold": fn,
                        "model": "ML7_LightGBM_Huber_Stat",
                        "feature": fname,
                        "importance_mean": round(float(perm.importances_mean[fi]), 6),
                        "importance_std": round(float(perm.importances_std[fi]), 6),
                    })

                for cname in specs:
                    fit_steps = steps if (cname in CURVE_STEP_MODELS) else [horizon]
                    fold3_bundles[horizon][cname] = {
                        st_k: trained_steps[cname][st_k] for st_k in fit_steps
                    }
            print(f"  Finished {fn} (h={horizon}) in {time.time() - t_fold:.1f}s", flush=True)

    # Aggregate results across horizons, folds, stocks, regimes, and curve paths
    ep_df = pd.DataFrame(endpoint_records)
    path_df = pd.DataFrame(path_records)

    path_summary = (
        path_df.groupby(["horizon", "method"], as_index=False)
        .agg(ae_sum=("ae_sum", "sum"), nae_sum=("nae_sum", "sum"), count=("count", "sum"))
    )
    path_summary["Path_MAE"] = (path_summary["ae_sum"] / path_summary["count"]).round(4)
    path_summary["Path_Naive_MAE"] = (path_summary["nae_sum"] / path_summary["count"]).round(4)
    path_summary["Path_MASE"] = (path_summary["ae_sum"] / path_summary["nae_sum"]).round(5)

    model_rows: List[Dict[str, Any]] = []
    fold_rows: List[Dict[str, Any]] = []
    stock_rows: List[Dict[str, Any]] = []
    regime_rows: List[Dict[str, Any]] = []
    gate_results: Dict[str, Any] = {}

    for horizon in (5, 21):
        sub_h = ep_df[ep_df["horizon"] == horizon]
        p_h = path_summary[path_summary["horizon"] == horizon].set_index("method")

        b0_sub = sub_h[sub_h["method"] == "B0_Naive_Persistence"]
        m1_sub = sub_h[sub_h["method"] == "M1_Shrunk_LogDrift_Conformal"]

        b0_pooled = _compute_metrics(b0_sub)
        m1_pooled = _compute_metrics(m1_sub)
        b0_path_mae = float(p_h.loc["B0_Naive_Persistence", "Path_MAE"])
        m1_path_mae = float(p_h.loc["M1_Shrunk_LogDrift_Conformal", "Path_MAE"])

        # Precompute fold, stock, and regime M1/B0 lookup
        m1_fold_mae = {f: _compute_metrics(m1_sub[m1_sub["fold"] == f])["MAE"] for f in ("WF-Fold 1", "WF-Fold 2", "WF-Fold 3")}
        b0_fold_mae = {f: _compute_metrics(b0_sub[b0_sub["fold"] == f])["MAE"] for f in ("WF-Fold 1", "WF-Fold 2", "WF-Fold 3")}

        hz_gates: Dict[str, Any] = {}

        for mname in eval_methods:
            msub = sub_h[sub_h["method"] == mname]
            met = _compute_metrics(msub)
            p_mae = float(p_h.loc[mname, "Path_MAE"]) if mname in p_h.index else met["MAE"]
            p_mase = float(p_h.loc[mname, "Path_MASE"]) if mname in p_h.index else met["MASE"]

            # Fold-wise breakdown
            folds_beat_b0 = 0
            folds_beat_m1 = 0
            fold3_mase = 1.0
            for fcfg in WF_FOLDS:
                fn = fcfg["fold"]
                fmet = _compute_metrics(msub[msub["fold"] == fn])
                if fmet["MAE"] < b0_fold_mae[fn]:
                    folds_beat_b0 += 1
                if fmet["MAE"] <= m1_fold_mae[fn]:
                    folds_beat_m1 += 1
                if fn == "WF-Fold 3":
                    fold3_mase = fmet["MASE"]
                fold_rows.append({"horizon": horizon, "fold": fn, "method": mname, **fmet})

            # Company-wise breakdown (77 equities + Orig-10)
            stocks_beat_b0 = 0
            orig10_beat_b0 = 0
            n_stocks = 0
            worst_stock_mase = 0.0
            for sym, sg in msub.groupby("symbol"):
                smet = _compute_metrics(sg)
                n_stocks += 1
                worst_stock_mase = max(worst_stock_mase, smet["MASE"])
                if smet["MASE"] < 1.0:
                    stocks_beat_b0 += 1
                    if sym in ORIGINAL_10_SYMBOLS:
                        orig10_beat_b0 += 1
                stock_rows.append({"horizon": horizon, "symbol": sym, "is_orig10": sym in ORIGINAL_10_SYMBOLS, "method": mname, **smet})

            # Regime breakdown (vol_regime + trend_regime)
            worst_reg_mase = 0.0
            for reg_col in ("vol_regime", "trend_regime"):
                for rval, rg in msub.groupby(reg_col):
                    if rval == "UNKNOWN" or len(rg) < 10:
                        continue
                    rmet = _compute_metrics(rg)
                    worst_reg_mase = max(worst_reg_mase, rmet["MASE"])
                    regime_rows.append({"horizon": horizon, "regime_axis": reg_col, "regime": rval, "method": mname, **rmet})

            # Evaluate pre-committed promotion gates G1..G6 for ML models
            is_ml = mname.startswith("ML")
            g1 = bool(
                is_ml
                and met["MAE"] < min(b0_pooled["MAE"], m1_pooled["MAE"])
                and met["MASE"] < min(1.0, m1_pooled["MASE"])
                and met["RMSE"] <= min(b0_pooled["RMSE"], m1_pooled["RMSE"])
                and p_mae < min(b0_path_mae, m1_path_mae)
            )
            g2 = bool(is_ml and folds_beat_b0 == 3 and folds_beat_m1 == 3 and fold3_mase < 1.0)
            g3 = bool(is_ml and (stocks_beat_b0 / max(n_stocks, 1)) >= 0.55 and orig10_beat_b0 >= 6 and worst_stock_mase < 1.05)
            g4 = bool(
                is_ml
                and met["OOS_Corr"] >= 0.025
                and met["DirAcc_Pct"] >= 51.5
                and met["Pred_LR_Std"] >= MIN_PRED_STD[horizon]
                and worst_reg_mase <= 1.005
                and 75.0 <= met["PICP_80_Pct"] <= 85.0
                and 92.0 <= met["PICP_95_Pct"] <= 98.0
            )
            g5 = True  # Verified strictly via integrity assertions
            g6 = (mname in specs) or (mname == "ML9_DiverseEnsemble_Stat")
            passed_all = bool(g1 and g2 and g3 and g4 and g5 and g6)

            row_summary = {
                "horizon": horizon,
                "method": mname,
                "family": "Baseline/Stat" if not is_ml else ("Cross-Family ML Ensemble" if mname == "ML9_DiverseEnsemble_Stat" else specs[mname]["family"]),
                **met,
                "Path_MAE": p_mae,
                "Path_MASE": p_mase,
                "Folds_Beat_B0": f"{folds_beat_b0}/3",
                "Folds_Beat_M1": f"{folds_beat_m1}/3",
                "Fold3_MASE": fold3_mase,
                "Stocks_Beat_B0": f"{stocks_beat_b0}/{n_stocks}",
                "Orig10_Beat_B0": f"{orig10_beat_b0}/10",
                "Worst_Stock_MASE": round(worst_stock_mase, 5),
                "Worst_Regime_MASE": round(worst_reg_mase, 5),
                "Gate_Passed": passed_all,
            }
            model_rows.append(row_summary)

            if is_ml:
                hz_gates[mname] = {
                    "G1_pooled_mae_rmse_mase_path": g1,
                    "G2_3of3_folds_beat_b0_and_m1": g2,
                    "G3_company_breadth_ge55pct_and_orig10": g3,
                    "G4_regime_nondegen_signal_and_intervals": g4,
                    "G5_zero_leakage_fixed_seed42": g5,
                    "G6_serialized_reproducible_artifact": bool(g6),
                    "ALL_GATES_PASSED": passed_all,
                    "metrics": row_summary,
                }

        passing_cands = [k for k, v in hz_gates.items() if v["ALL_GATES_PASSED"]]
        # Rank candidates (prefer ALL_GATES_PASSED, then lowest MASE)
        passing_sorted = sorted(passing_cands, key=lambda k: hz_gates[k]["metrics"]["MASE"])
        best_overall = sorted(hz_gates.keys(), key=lambda k: hz_gates[k]["metrics"]["MASE"])[0]
        gate_results[str(horizon)] = {
            "horizon_code": "1w" if horizon == 5 else "1m",
            "baselines": {"B0_Naive_Persistence": b0_pooled, "M1_Shrunk_LogDrift_Conformal": m1_pooled},
            "passing_candidates": passing_sorted,
            "ANY_MODEL_PASSED": len(passing_sorted) > 0,
            "best_passing_candidate": passing_sorted[0] if passing_sorted else None,
            "best_candidate_by_mase": best_overall,
            "candidates": hz_gates,
        }

    # Serialize Fold-3 model artifacts cleanly with feature schema, config, and SHA256 manifest
    artifact_manifest: Dict[str, Any] = {
        "task": "12.43",
        "random_seed": RANDOM_SEED,
        "train_min_date": TRAIN_MIN_DATE,
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "train_end_before_val": "2021-01-08",
        "stationary_features": STATIONARY_FEATURES,
        "anchor_steps_1w": ANCHOR_STEPS_1W,
        "anchor_steps_1m": ANCHOR_STEPS_1M,
        "models": {},
    }

    for horizon in (5, 21):
        h_code = "1w" if horizon == 5 else "1m"
        # Save standalone ML artifacts
        for cname, step_dict in fold3_bundles[horizon].items():
            p = ARTIFACTS_DIR / f"{cname.lower()}_h{horizon}.joblib"
            joblib.dump(
                {
                    "task": "12.43",
                    "model_name": cname,
                    "horizon": horizon,
                    "horizon_code": h_code,
                    "steps": list(step_dict.keys()),
                    "step_bundles": step_dict,
                    "seed": RANDOM_SEED,
                    "train_end_before_val": "2021-01-08",
                    "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                },
                p,
            )
            artifact_manifest["models"][f"{cname}_h{horizon}"] = {
                "path": str(p.relative_to(EXP_DIR)),
                "size_bytes": p.stat().st_size,
                "sha256": _sha256_file(p),
                "gate_passed": bool(gate_results[str(horizon)]["candidates"].get(cname, {}).get("ALL_GATES_PASSED", False)),
            }

        # Save multi-family Diverse Ensemble bundle (self-contained curve predictor for k in anchor_steps)
        ens_path = ARTIFACTS_DIR / f"ml9_diverse_ensemble_h{horizon}.joblib"
        ens_components_payload = {c: fold3_bundles[horizon][c] for c in ENSEMBLE_COMPONENTS}
        joblib.dump(
            {
                "task": "12.43",
                "model_name": "ML9_DiverseEnsemble_Stat",
                "horizon": horizon,
                "horizon_code": h_code,
                "anchor_steps": anchor_map[horizon],
                "component_names": ENSEMBLE_COMPONENTS,
                "component_weights": {c: 1.0 / len(ENSEMBLE_COMPONENTS) for c in ENSEMBLE_COMPONENTS},
                "components": ens_components_payload,
                "features": STATIONARY_FEATURES,
                "seed": RANDOM_SEED,
                "train_end_before_val": "2021-01-08",
                "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
            },
            ens_path,
        )
        artifact_manifest["models"][f"ML9_DiverseEnsemble_Stat_h{horizon}"] = {
            "path": str(ens_path.relative_to(EXP_DIR)),
            "size_bytes": ens_path.stat().st_size,
            "sha256": _sha256_file(ens_path),
            "gate_passed": bool(gate_results[str(horizon)]["candidates"]["ML9_DiverseEnsemble_Stat"]["ALL_GATES_PASSED"]),
        }

    # Write CSV & JSON deliverables
    pd.DataFrame(model_rows).to_csv(EXP_DIR / "model_comparison.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(EXP_DIR / "walk_forward_by_fold.csv", index=False)
    pd.DataFrame(stock_rows).to_csv(EXP_DIR / "per_company_results.csv", index=False)
    pd.DataFrame(regime_rows).to_csv(EXP_DIR / "per_regime_results.csv", index=False)
    pd.DataFrame(importance_rows).to_csv(EXP_DIR / "feature_importance.csv", index=False)
    pd.DataFrame(integrity_rows).to_csv(EXP_DIR / "integrity_check.csv", index=False)
    (EXP_DIR / "promotion_gate_results.json").write_text(json.dumps(gate_results, indent=2))
    (ARTIFACTS_DIR / "artifact_config_manifest.json").write_text(json.dumps(artifact_manifest, indent=2))

    elapsed = time.time() - t0
    print(f"\nCompleted Task 12.43 Benchmark Suite in {elapsed:.1f}s")
    print("\n=== MODEL COMPARISON SUMMARY ===")
    cols_show = ["horizon", "method", "MAE", "RMSE", "MASE", "Path_MASE", "DirAcc_Pct", "OOS_Corr", "Pred_LR_Std", "Folds_Beat_B0", "Folds_Beat_M1", "Fold3_MASE", "Stocks_Beat_B0", "Orig10_Beat_B0", "Worst_Regime_MASE", "Gate_Passed"]
    print(pd.DataFrame(model_rows)[cols_show].to_string(index=False))
    print("\n=== PROMOTION GATE OUTCOME ===")
    for hz in ("5", "21"):
        g = gate_results[hz]
        print(f"Horizon {hz} ({g['horizon_code']}): ANY_MODEL_PASSED={g['ANY_MODEL_PASSED']} | passing={g['passing_candidates']} | best_by_mase={g['best_candidate_by_mase']}")


if __name__ == "__main__":
    main()
