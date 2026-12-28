"""
run_volatility_experiments.py
=============================
Task 12.39 — Advanced Volatility Forecasting & Probabilistic Interval Research Suite.

Strictly operates on Task 12.38 validated development data (`Date <= '2022-06-24'`).
Evaluates `h = 5` and `h = 21` horizons independently across chronological purged folds:
  - Phase B Baselines: Rolling20, EWMA_30, GARCH(1,1), GJR-GARCH(1,1)
  - Phase C ML Models (Seed=42, cross-company `77` equities): Ridge, RandomForest, XGBoost, LightGBM
  - Phase D Multi-horizon walk-forward + per-company + per-regime + QLIKE/MAE/RMSE/MASE + spike AUC
  - Phase E Interval Calibration: I0_M1_Baseline, I1_MLVol_Gaussian, I2_MLVol_PooledConformal,
            I3_MLVol_RegimeConformal, I4_LightGBM_CQR
  - Phase F Pre-committed 6-gate promotion decision (`NO VALIDATED` vs `VALIDATED`)
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import balanced_accuracy_score, roc_auc_score
from sklearn.preprocessing import StandardScaler
from xgboost import XGBRegressor

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.forecasting import Z_80, Z_95  # noqa: E402
from ml.technical_agent.experiments.task12_39_volatility_forecasting.vol_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    RANDOM_SEED,
    TRADING_DAYS_PER_YEAR,
    VOL_FEATURES,
    build_volatility_research_panel,
    fit_and_forecast_garch,
)

ARTIFACTS_DIR = EXP_DIR / "artifacts"
TRAIN_MIN_DATE = "2012-01-02"  # Pre-2012 warmup ensures all 11 sector/broad indices are active

WF_FOLDS = [
    {"fold": "WF-Fold 1", "val_start": "2017-07-17", "val_end": "2019-04-08"},
    {"fold": "WF-Fold 2", "val_start": "2019-04-16", "val_end": "2020-12-31"},
    {"fold": "WF-Fold 3", "val_start": "2021-01-08", "val_end": "2022-06-24"},
]


def _qlike(y_true_ann: np.ndarray, y_pred_ann: np.ndarray) -> float:
    """Patton (2011) strictly consistent QLIKE loss on annualized variances."""
    v_t = np.maximum(y_true_ann, 1e-3) ** 2
    v_p = np.maximum(y_pred_ann, 1e-3) ** 2
    ratio = v_t / v_p
    return float(np.mean(ratio - np.log(ratio) - 1.0))


def _vol_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    ewma_mae_ref: float,
    trail_60: np.ndarray,
) -> Dict[str, float]:
    abs_err = np.abs(y_true - y_pred)
    mae = float(np.mean(abs_err))
    rmse = float(np.sqrt(np.mean((y_true - y_pred) ** 2)))
    mase = mae / max(ewma_mae_ref, 1e-8)
    ql = _qlike(y_true, y_pred)
    # Spike regime evaluation: future realized vol >= 1.25 * trailing 60d vol
    true_spike = (y_true >= 1.25 * np.maximum(trail_60, 1e-3)).astype(int)
    pred_spike = (y_pred >= 1.25 * np.maximum(trail_60, 1e-3)).astype(int)
    try:
        auc = float(roc_auc_score(true_spike, y_pred / np.maximum(trail_60, 1e-3)))
    except Exception:
        auc = np.nan
    try:
        bal = float(balanced_accuracy_score(true_spike, pred_spike))
    except Exception:
        bal = np.nan
    return {
        "MAE_AnnPct": round(mae * 100.0, 4),
        "RMSE_AnnPct": round(rmse * 100.0, 4),
        "MASE_vs_EWMA": round(mase, 4),
        "QLIKE": round(ql, 4),
        "Spike_ROC_AUC": round(auc, 4) if not np.isnan(auc) else np.nan,
        "Spike_BalAcc": round(bal, 4) if not np.isnan(bal) else np.nan,
    }


def _winsorize_and_scale(
    X_train: np.ndarray, X_val: np.ndarray
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Training-only 0.5%/99.5% Winsorization + StandardScaler (zero validation peeking)."""
    lo = np.nanpercentile(X_train, 0.5, axis=0)
    hi = np.nanpercentile(X_train, 99.5, axis=0)
    Xt = np.clip(X_train, lo, hi)
    Xv = np.clip(X_val, lo, hi)
    scaler = StandardScaler()
    Xt_s = scaler.fit_transform(Xt)
    Xv_s = scaler.transform(Xv)
    return Xt_s, Xv_s, {"lo": lo, "hi": hi, "scaler": scaler}


def _compute_garch_columns(
    panel: pd.DataFrame, sym_meta: Dict[str, Dict[str, Any]], horizon: int, val_start: str
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    """Fit GARCH(1,1) & GJR-GARCH(1,1) strictly on train <= last pre-purge date per stock."""
    garch_col = np.full(len(panel), np.nan, dtype=np.float64)
    gjr_col = np.full(len(panel), np.nan, dtype=np.float64)
    garch_conv = 0
    gjr_conv = 0
    total_syms = 0
    phi_garch: List[float] = []
    phi_gjr: List[float] = []

    date_arr = panel["Date"].astype(str).to_numpy()
    tdate_arr = panel[f"target_date_{horizon}"].astype(str).to_numpy()
    sym_arr = panel["Symbol"].astype(str).to_numpy()

    # Pre-index row positions per symbol
    idx_by_sym: Dict[str, np.ndarray] = {}
    for pos, sym in enumerate(sym_arr):
        idx_by_sym.setdefault(sym, []).append(pos)

    for sym, m in sym_meta.items():
        total_syms += 1
        dates = np.array(m["dates"], dtype=object)
        lr1 = m["lr1"]
        ewma_ann = m["ewma_30_ann"]
        # Training cutoff index: strict non-overlapping origin date + horizon < val_start
        # i.e. date at index t + horizon < val_start -> only returns up to t_train_end are used in MLE!
        n = len(dates)
        train_end_idx = -1
        for i in range(n - horizon):
            if dates[i + horizon] < val_start:
                train_end_idx = i + horizon
        if train_end_idx < 10:
            g_pred = ewma_ann.copy()
            gjr_pred = ewma_ann.copy()
            g_info = {"converged": False, "phi": np.nan}
            gjr_info = {"converged": False, "phi": np.nan}
        else:
            train_rets = lr1[1 : train_end_idx + 1]
            g_pred, g_info = fit_and_forecast_garch(train_rets, lr1, horizon, ewma_ann, asymmetric=False)
            gjr_pred, gjr_info = fit_and_forecast_garch(train_rets, lr1, horizon, ewma_ann, asymmetric=True)

        if g_info.get("converged"):
            garch_conv += 1
            phi_garch.append(float(g_info["phi"]))
        if gjr_info.get("converged"):
            gjr_conv += 1
            phi_gjr.append(float(gjr_info["phi"]))

        pos_list = idx_by_sym.get(sym, [])
        if len(pos_list) == n:
            garch_col[pos_list] = g_pred
            gjr_col[pos_list] = gjr_pred

    stats = {
        "total_symbols": total_syms,
        "garch_converged": garch_conv,
        "garch_fallback_ewma": total_syms - garch_conv,
        "garch_mean_phi": round(float(np.mean(phi_garch)), 4) if phi_garch else np.nan,
        "gjr_converged": gjr_conv,
        "gjr_fallback_ewma": total_syms - gjr_conv,
        "gjr_mean_phi": round(float(np.mean(phi_gjr)), 4) if phi_gjr else np.nan,
    }
    return garch_col, gjr_col, stats


def _precompute_m1_exact_rolling_scales(panel: pd.DataFrame, horizon: int) -> Tuple[np.ndarray, np.ndarray]:
    """
    Reproduce M1 forecasting.py `_causal_conformal_calibration` per stock chronologically:
    at origin idx t, evaluate quantile(0.80/0.95) of past non-overlapping normalized residuals
    completed strictly on or before t (max_calib=30 steps backwards at stride `horizon`).
    """
    s80_out = np.ones(len(panel), dtype=np.float64)
    s95_out = np.ones(len(panel), dtype=np.float64)

    for sym, grp in panel.groupby("Symbol"):
        idxs = grp.index.to_numpy()
        cum_lr = grp[f"target_cum_logret_{horizon}"].to_numpy(dtype=np.float64)
        mu_m1 = grp["m1_daily_mu"].to_numpy(dtype=np.float64)
        ewma_ann = grp["ewma_30_ann"].to_numpy(dtype=np.float64)

        half_w_log = np.maximum((ewma_ann / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-5)
        raw_norm_err = np.abs(cum_lr - horizon * mu_m1) / half_w_log

        n = len(idxs)
        s80_sym = np.ones(n, dtype=np.float64)
        s95_sym = np.ones(n, dtype=np.float64)
        min_fit = 126
        for t in range(min_fit + horizon + 10, n):
            # Origins o where o + horizon <= t, strided backwards by `horizon` (up to 30 points)
            end_o = t - horizon
            start_o = max(min_fit, end_o - 30 * horizon)
            # Match forward stride `range(start_o, n - horizon, horizon)` capped at completed o <= t - horizon
            past_errs = raw_norm_err[start_o : end_o + 1 : horizon]
            past_errs = past_errs[np.isfinite(past_errs)]
            if len(past_errs) >= 8:
                s80_sym[t] = float(np.clip(np.quantile(past_errs, 0.80) / Z_80, 0.75, 1.85))
                s95_sym[t] = float(np.clip(np.quantile(past_errs, 0.95) / Z_95, 0.75, 2.10))
        s80_out[idxs] = s80_sym
        s95_out[idxs] = s95_sym
    return s80_out, s95_out


def _interval_metrics(
    cum_lr_true: np.ndarray,
    center_lr: np.ndarray,
    half_w80: np.ndarray,
    half_w95: np.ndarray,
) -> Dict[str, float]:
    l80 = center_lr - half_w80
    u80 = center_lr + half_w80
    l95 = center_lr - np.maximum(half_w95, half_w80)
    u95 = center_lr + np.maximum(half_w95, half_w80)

    cov80 = float(np.mean((cum_lr_true >= l80) & (cum_lr_true <= u80)) * 100.0)
    cov95 = float(np.mean((cum_lr_true >= l95) & (cum_lr_true <= u95)) * 100.0)
    # Relative percentage width around current price: exp(u) - exp(l) ~ (exp(hw) - exp(-hw)) * 100
    w80_pct = float(np.mean((np.exp(u80) - np.exp(l80)) * 100.0))
    w95_pct = float(np.mean((np.exp(u95) - np.exp(l95)) * 100.0))
    return {
        "PICP_80_Pct": round(cov80, 2),
        "PICP_95_Pct": round(cov95, 2),
        "W80_Pct": round(w80_pct, 2),
        "W95_Pct": round(w95_pct, 2),
    }


def main() -> None:
    np.random.seed(RANDOM_SEED)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    panel, sym_meta = build_volatility_research_panel()
    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    print("Precomputing causal M1 rolling conformal baseline scales...")
    m1_s80_5, m1_s95_5 = _precompute_m1_exact_rolling_scales(panel, 5)
    m1_s80_21, m1_s95_21 = _precompute_m1_exact_rolling_scales(panel, 21)
    panel["m1_s80_5"], panel["m1_s95_5"] = m1_s80_5, m1_s95_5
    panel["m1_s80_21"], panel["m1_s95_21"] = m1_s80_21, m1_s95_21

    all_model_rows: List[Dict[str, Any]] = []
    per_fold_rows: List[Dict[str, Any]] = []
    per_comp_rows: List[Dict[str, Any]] = []
    per_regime_rows: List[Dict[str, Any]] = []
    interval_rows: List[Dict[str, Any]] = []
    interval_regime_rows: List[Dict[str, Any]] = []
    importance_rows: List[Dict[str, Any]] = []
    garch_logs: List[Dict[str, Any]] = []
    gate_decisions: Dict[int, Any] = {}

    for horizon in (5, 21):
        print(f"\n=== EVALUATING VOLATILITY HORIZON h={horizon} SESSIONS ===")
        t_rv_col = f"target_rv_ann_{horizon}"
        t_log_col = f"target_log_rv_{horizon}"
        t_date_col = f"target_date_{horizon}"
        t_cum_col = f"target_cum_logret_{horizon}"

        valid_mask = (
            panel[VOL_FEATURES].notna().all(axis=1)
            & panel[t_rv_col].notna()
            & panel[t_cum_col].notna()
            & (panel["vol_regime_3"] != "UNKNOWN")
            & (panel["Date"] >= TRAIN_MIN_DATE)
            & (panel[t_date_col].astype(str) <= MAX_ALLOWED_DEV_DATE)
        )

        # Accumulate pooled out-of-sample predictions across WF-Fold 1..3 per model
        model_names = [
            "B0_Rolling20_Vol",
            "B1_EWMA_Span30_Vol",
            "B2_GARCH_1_1",
            "B3_GJR_GARCH_1_1",
            "ML1_Ridge_LogVol",
            "ML2_RandomForest_LogVol",
            "ML3_XGBoost_LogVol",
            "ML4_LightGBM_LogVol",
        ]
        oos_store: Dict[str, List[np.ndarray]] = {m: [] for m in model_names}
        val_meta_chunks: List[pd.DataFrame] = []
        fold_winners_mae: Dict[str, List[float]] = {m: [] for m in model_names}
        fold_winners_qlike: Dict[str, List[float]] = {m: [] for m in model_names}

        # Store Fold-wise Interval predictions
        iv_methods = [
            "I0_M1_Baseline",
            "I1_MLVol_Gaussian",
            "I2_MLVol_PooledConformal",
            "I3_MLVol_RegimeConformal",
            "I4_LightGBM_CQR",
        ]
        iv_store: Dict[str, Dict[str, List[np.ndarray]]] = {
            im: {"hw80": [], "hw95": []} for im in iv_methods
        }

        for fold_cfg in WF_FOLDS:
            f_name = fold_cfg["fold"]
            v_start = fold_cfg["val_start"]
            v_end = fold_cfg["val_end"]

            # Horizon-aware strict purging: training label target_date < v_start
            train_mask = valid_mask & (panel[t_date_col].astype(str) < v_start)
            val_mask = (
                valid_mask
                & (panel["Date"] >= v_start)
                & (panel["Date"] <= v_end)
                & (panel[t_date_col].astype(str) <= v_end)
            )

            tr_df = panel.loc[train_mask].copy()
            va_df = panel.loc[val_mask].copy()

            # Verify zero horizon overlap & zero cutoff violation
            assert str(tr_df[t_date_col].max()) < v_start, "Horizon purge leakage!"
            assert str(va_df[t_date_col].max()) <= MAX_ALLOWED_DEV_DATE, "Cutoff violation!"

            # Phase B: GARCH & GJR-GARCH fit strictly on train <= pre-purge
            garch_all, gjr_all, g_stats = _compute_garch_columns(panel, sym_meta, horizon, v_start)
            garch_logs.append({"horizon": horizon, "fold": f_name, **g_stats})

            tr_df["B2_GARCH_1_1"] = garch_all[train_mask]
            tr_df["B3_GJR_GARCH_1_1"] = gjr_all[train_mask]
            va_df["B2_GARCH_1_1"] = garch_all[val_mask]
            va_df["B3_GJR_GARCH_1_1"] = gjr_all[val_mask]

            y_tr_rv = tr_df[t_rv_col].to_numpy(dtype=np.float64)
            y_tr_log = tr_df[t_log_col].to_numpy(dtype=np.float64)
            y_va_rv = va_df[t_rv_col].to_numpy(dtype=np.float64)
            trail60_va = va_df["rv_60d_ann"].to_numpy(dtype=np.float64)

            X_tr_raw = tr_df[VOL_FEATURES].to_numpy(dtype=np.float64)
            X_va_raw = va_df[VOL_FEATURES].to_numpy(dtype=np.float64)
            X_tr_s, X_va_s, preproc_state = _winsorize_and_scale(X_tr_raw, X_va_raw)

            fold_preds: Dict[str, np.ndarray] = {
                "B0_Rolling20_Vol": va_df["rv_20d_ann"].to_numpy(dtype=np.float64),
                "B1_EWMA_Span30_Vol": va_df["ewma_30_ann"].to_numpy(dtype=np.float64),
                "B2_GARCH_1_1": va_df["B2_GARCH_1_1"].to_numpy(dtype=np.float64),
                "B3_GJR_GARCH_1_1": va_df["B3_GJR_GARCH_1_1"].to_numpy(dtype=np.float64),
            }

            # Train ML volatility candidates cleanly (Seed=42, regularized)
            models = {
                "ML1_Ridge_LogVol": Ridge(alpha=150.0, random_state=RANDOM_SEED),
                "ML2_RandomForest_LogVol": RandomForestRegressor(
                    n_estimators=120,
                    max_depth=8,
                    min_samples_leaf=50,
                    max_features=0.7,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                ),
                "ML3_XGBoost_LogVol": XGBRegressor(
                    n_estimators=220,
                    max_depth=4,
                    learning_rate=0.03,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_lambda=10.0,
                    min_child_weight=50,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                ),
                "ML4_LightGBM_LogVol": LGBMRegressor(
                    n_estimators=220,
                    max_depth=4,
                    num_leaves=15,
                    learning_rate=0.03,
                    subsample=0.8,
                    subsample_freq=1,
                    colsample_bytree=0.8,
                    reg_lambda=10.0,
                    min_child_samples=60,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                    verbose=-1,
                ),
            }

            tr_preds_ann_map: Dict[str, np.ndarray] = {}
            fitted_objs: Dict[str, Any] = {}
            for m_name, clf in models.items():
                X_fit = X_tr_s if m_name == "ML1_Ridge_LogVol" else X_tr_raw
                X_eval = X_va_s if m_name == "ML1_Ridge_LogVol" else X_va_raw
                clf.fit(X_fit, y_tr_log)
                tr_log_hat = clf.predict(X_fit)
                # Causal training-only Duan smearing adjustment clipped defensively
                smear = float(np.clip(np.mean(np.exp(y_tr_log - tr_log_hat)), 0.95, 1.35))
                tr_preds_ann_map[m_name] = np.clip(np.exp(tr_log_hat) * smear, 0.01, 2.50)
                va_log_hat = clf.predict(X_eval)
                fold_preds[m_name] = np.clip(np.exp(va_log_hat) * smear, 0.01, 2.50)
                fitted_objs[m_name] = {"model": clf, "smear": smear}

            # Record per-fold volatility metrics
            ewma_mae = float(np.mean(np.abs(y_va_rv - fold_preds["B1_EWMA_Span30_Vol"])))
            for m_name in model_names:
                met = _vol_metrics(y_va_rv, fold_preds[m_name], ewma_mae, trail60_va)
                per_fold_rows.append({"horizon": horizon, "fold": f_name, "method": m_name, "N": len(va_df), **met})
                oos_store[m_name].append(fold_preds[m_name])
                fold_winners_mae[m_name].append(met["MAE_AnnPct"])
                fold_winners_qlike[m_name].append(met["QLIKE"])

            # Save Fold 3 artifacts & OOS permutation importance
            if f_name == "WF-Fold 3":
                for m_name, bundle in fitted_objs.items():
                    art_name = f"{m_name.lower()}_h{horizon}.joblib"
                    joblib.dump(
                        {
                            "model": bundle["model"],
                            "smear_factor": bundle["smear"],
                            "features": VOL_FEATURES,
                            "preproc": preproc_state if m_name == "ML1_Ridge_LogVol" else None,
                            "horizon": horizon,
                            "train_end_before_val": v_start,
                            "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                        },
                        ARTIFACTS_DIR / art_name,
                    )
                # Permutation importance on Fold 3 VAL for LightGBM
                perm = permutation_importance(
                    fitted_objs["ML4_LightGBM_LogVol"]["model"],
                    X_va_raw,
                    va_df[t_log_col].to_numpy(dtype=np.float64),
                    scoring="neg_mean_absolute_error",
                    n_repeats=5,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                )
                for feat_idx, feat_name in enumerate(VOL_FEATURES):
                    importance_rows.append(
                        {
                            "horizon": horizon,
                            "fold": f_name,
                            "model": "ML4_LightGBM_LogVol",
                            "feature": feat_name,
                            "importance_mean": round(float(perm.importances_mean[feat_idx]), 6),
                            "importance_std": round(float(perm.importances_std[feat_idx]), 6),
                        }
                    )

            # --- Phase E: Probabilistic Price Intervals on Val Fold ---
            # Select primary ML volatility forecast for intervals (`ML4_LightGBM_LogVol` - causal!)
            ml_vol_tr = tr_preds_ann_map["ML4_LightGBM_LogVol"]
            ml_vol_va = fold_preds["ML4_LightGBM_LogVol"]

            # Convert annualized vol to h-step log-return sigma scale: sigma_ann / sqrt(252) * sqrt(h)
            ml_step_tr = np.maximum((ml_vol_tr / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
            ml_step_va = np.maximum((ml_vol_va / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)

            ewma_step_va = np.maximum((fold_preds["B1_EWMA_Span30_Vol"] / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
            s80_m1 = va_df[f"m1_s80_{horizon}"].to_numpy(dtype=np.float64)
            s95_m1 = va_df[f"m1_s95_{horizon}"].to_numpy(dtype=np.float64)

            # 1. I0_M1_Baseline
            iv_store["I0_M1_Baseline"]["hw80"].append(Z_80 * s80_m1 * ewma_step_va)
            iv_store["I0_M1_Baseline"]["hw95"].append(np.maximum(Z_95 * s95_m1, Z_80 * s80_m1) * ewma_step_va)

            # 2. I1_MLVol_Gaussian
            iv_store["I1_MLVol_Gaussian"]["hw80"].append(Z_80 * ml_step_va)
            iv_store["I1_MLVol_Gaussian"]["hw95"].append(Z_95 * ml_step_va)

            # 3. I2_MLVol_PooledConformal (fit scalars strictly on TRAIN normalized residuals)
            tr_cum_err = np.abs(tr_df[t_cum_col].to_numpy(dtype=np.float64) - horizon * tr_df["m1_daily_mu"].to_numpy(dtype=np.float64))
            norm_res_tr = tr_cum_err / ml_step_tr
            q80_pool = float(np.quantile(norm_res_tr, 0.80))
            q95_pool = float(np.quantile(norm_res_tr, 0.95))
            iv_store["I2_MLVol_PooledConformal"]["hw80"].append(q80_pool * ml_step_va)
            iv_store["I2_MLVol_PooledConformal"]["hw95"].append(max(q95_pool, q80_pool) * ml_step_va)

            # 4. I3_MLVol_RegimeConformal (fit scalars strictly per causal vol regime inside TRAIN)
            tr_reg = tr_df["vol_regime_3"].to_numpy()
            va_reg = va_df["vol_regime_3"].to_numpy()
            q80_reg_arr = np.full(len(va_df), q80_pool, dtype=np.float64)
            q95_reg_arr = np.full(len(va_df), q95_pool, dtype=np.float64)
            for reg_lbl in ("LOW", "NORMAL", "HIGH"):
                rm = tr_reg == reg_lbl
                vm = va_reg == reg_lbl
                if rm.sum() >= 30 and vm.sum() > 0:
                    q80_r = float(np.quantile(norm_res_tr[rm], 0.80))
                    q95_r = max(float(np.quantile(norm_res_tr[rm], 0.95)), q80_r)
                    q80_reg_arr[vm] = q80_r
                    q95_reg_arr[vm] = q95_r
            iv_store["I3_MLVol_RegimeConformal"]["hw80"].append(q80_reg_arr * ml_step_va)
            iv_store["I3_MLVol_RegimeConformal"]["hw95"].append(np.maximum(q95_reg_arr, q80_reg_arr) * ml_step_va)

            # 5. I4_LightGBM_CQR (Chronological 75% fit / 25% calib split strictly inside TRAIN!)
            tr_sorted = tr_df.sort_values("Date").reset_index(drop=True)
            cut_idx = int(len(tr_sorted) * 0.75)
            cut_date = str(tr_sorted.loc[cut_idx, "Date"])
            fit_cqr = tr_sorted[tr_sorted[t_date_col].astype(str) < cut_date]
            cal_cqr = tr_sorted[tr_sorted["Date"] >= cut_date]
            X_fit_cqr = fit_cqr[VOL_FEATURES].to_numpy(dtype=np.float64)
            y_fit_cqr = fit_cqr[t_cum_col].to_numpy(dtype=np.float64)
            X_cal_cqr = cal_cqr[VOL_FEATURES].to_numpy(dtype=np.float64)
            y_cal_cqr = cal_cqr[t_cum_col].to_numpy(dtype=np.float64)

            cqr_preds_va: Dict[float, np.ndarray] = {}
            cqr_preds_cal: Dict[float, np.ndarray] = {}
            for alpha in (0.025, 0.10, 0.90, 0.975):
                qm = LGBMRegressor(
                    objective="quantile",
                    alpha=alpha,
                    n_estimators=160,
                    max_depth=4,
                    num_leaves=15,
                    learning_rate=0.03,
                    min_child_samples=80,
                    subsample=0.8,
                    subsample_freq=1,
                    random_state=RANDOM_SEED,
                    n_jobs=-1,
                    verbose=-1,
                )
                qm.fit(X_fit_cqr, y_fit_cqr)
                cqr_preds_cal[alpha] = qm.predict(X_cal_cqr)
                cqr_preds_va[alpha] = qm.predict(X_va_raw)

            # Split CQR conformity adjustment mapped symmetrically around M1 center for direct width comparison
            scores_80 = np.maximum(cqr_preds_cal[0.10] - y_cal_cqr, y_cal_cqr - cqr_preds_cal[0.90])
            scores_95 = np.maximum(cqr_preds_cal[0.025] - y_cal_cqr, y_cal_cqr - cqr_preds_cal[0.975])
            adj_80 = float(np.quantile(scores_80, 0.80))
            adj_95 = float(np.quantile(scores_95, 0.95))
            # Half-widths symmetric-projected around actual CQR interval span so ordering & M1 center preserved:
            # Measure actual CQR half-width ((q_hi+adj) - (q_lo-adj))/2 evaluated vs M1 center
            cqr_lo80 = cqr_preds_va[0.10] - adj_80
            cqr_hi80 = cqr_preds_va[0.90] + adj_80
            cqr_lo95 = np.minimum(cqr_preds_va[0.025] - adj_95, cqr_lo80)
            cqr_hi95 = np.maximum(cqr_preds_va[0.975] + adj_95, cqr_hi80)
            iv_store["I4_LightGBM_CQR"]["hw80"].append(np.maximum((cqr_hi80 - cqr_lo80) * 0.5, 1e-4))
            iv_store["I4_LightGBM_CQR"]["hw95"].append(np.maximum((cqr_hi95 - cqr_lo95) * 0.5, 1e-4))

            va_meta = va_df[
                ["Date", "Symbol", "vol_regime_3", t_rv_col, "rv_60d_ann", t_cum_col, "m1_daily_mu"]
            ].copy()
            va_meta["fold"] = f_name
            val_meta_chunks.append(va_meta)

        # --- Aggregate Pooled + Per-Company + Per-Regime Metrics ---
        all_meta = pd.concat(val_meta_chunks, ignore_index=True)
        y_all_rv = all_meta[t_rv_col].to_numpy(dtype=np.float64)
        trail60_all = all_meta["rv_60d_ann"].to_numpy(dtype=np.float64)
        cum_lr_all = all_meta[t_cum_col].to_numpy(dtype=np.float64)
        center_lr_all = horizon * all_meta["m1_daily_mu"].to_numpy(dtype=np.float64)

        oos_arrays = {m: np.concatenate(oos_store[m]) for m in model_names}
        ewma_all_mae = float(np.mean(np.abs(y_all_rv - oos_arrays["B1_EWMA_Span30_Vol"])))
        garch_best_mae = min(
            float(np.mean(np.abs(y_all_rv - oos_arrays["B2_GARCH_1_1"]))),
            float(np.mean(np.abs(y_all_rv - oos_arrays["B3_GJR_GARCH_1_1"]))),
        )

        # Track promotion gates per ML candidate
        best_ml_name = None
        best_ml_mae = 1e9
        for m_name in model_names:
            preds = oos_arrays[m_name]
            met = _vol_metrics(y_all_rv, preds, ewma_all_mae, trail60_all)

            # Cross-fold wins vs BOTH EWMA and best GARCH
            ewma_f_mae = fold_winners_mae["B1_EWMA_Span30_Vol"]
            garch_f_mae = [min(a, b) for a, b in zip(fold_winners_mae["B2_GARCH_1_1"], fold_winners_mae["B3_GJR_GARCH_1_1"])]
            ewma_f_ql = fold_winners_qlike["B1_EWMA_Span30_Vol"]
            garch_f_ql = [min(a, b) for a, b in zip(fold_winners_qlike["B2_GARCH_1_1"], fold_winners_qlike["B3_GJR_GARCH_1_1"])]

            folds_beat_mae = sum(
                1 for p_m, e_m, g_m in zip(fold_winners_mae[m_name], ewma_f_mae, garch_f_mae) if p_m < e_m and p_m < g_m
            )
            folds_beat_ql = sum(
                1 for p_q, e_q, g_q in zip(fold_winners_qlike[m_name], ewma_f_ql, garch_f_ql) if p_q < e_q and p_q < g_q
            )

            # Per-company MAE win rate & worst company degradation
            sym_wins = 0
            sym_total = 0
            max_sym_mase = 0.0
            for sym, s_grp in all_meta.groupby("Symbol"):
                idx_s = s_grp.index.to_numpy()
                s_mae = float(np.mean(np.abs(y_all_rv[idx_s] - preds[idx_s])))
                e_mae = float(np.mean(np.abs(y_all_rv[idx_s] - oos_arrays["B1_EWMA_Span30_Vol"][idx_s])))
                s_mase = s_mae / max(e_mae, 1e-8)
                max_sym_mase = max(max_sym_mase, s_mase)
                if s_mae < e_mae:
                    sym_wins += 1
                sym_total += 1
                per_comp_rows.append(
                    {
                        "horizon": horizon,
                        "symbol": sym,
                        "method": m_name,
                        "N": len(idx_s),
                        **_vol_metrics(y_all_rv[idx_s], preds[idx_s], e_mae, trail60_all[idx_s]),
                    }
                )

            # Per-regime performance
            max_reg_mase = 0.0
            for reg, r_grp in all_meta.groupby("vol_regime_3"):
                idx_r = r_grp.index.to_numpy()
                e_mae_r = float(np.mean(np.abs(y_all_rv[idx_r] - oos_arrays["B1_EWMA_Span30_Vol"][idx_r])))
                r_met = _vol_metrics(y_all_rv[idx_r], preds[idx_r], e_mae_r, trail60_all[idx_r])
                max_reg_mase = max(max_reg_mase, r_met["MASE_vs_EWMA"])
                per_regime_rows.append(
                    {"horizon": horizon, "vol_regime": reg, "method": m_name, "N": len(idx_r), **r_met}
                )

            is_ml = m_name.startswith("ML")
            if is_ml and met["MAE_AnnPct"] < best_ml_mae:
                best_ml_mae = met["MAE_AnnPct"]
                best_ml_name = m_name

            row_summary = {
                "horizon": horizon,
                "method": m_name,
                "N": len(all_meta),
                **met,
                "Folds_Beat_Both_MAE": f"{folds_beat_mae}/3",
                "Folds_Beat_Both_QLIKE": f"{folds_beat_ql}/3",
                "Stocks_Beat_EWMA": f"{sym_wins}/{sym_total}",
                "Worst_Stock_MASE": round(max_sym_mase, 4),
                "Worst_Regime_MASE": round(max_reg_mase, 4),
            }
            all_model_rows.append(row_summary)

        # --- Phase E: Pooled & Regime Interval Comparisons ---
        for im in iv_methods:
            hw80 = np.concatenate(iv_store[im]["hw80"])
            hw95 = np.concatenate(iv_store[im]["hw95"])
            iv_m = _interval_metrics(cum_lr_all, center_lr_all, hw80, hw95)
            # Fold stability on intervals
            f_covs = []
            for f_lbl in ("WF-Fold 1", "WF-Fold 2", "WF-Fold 3"):
                fm = all_meta["fold"].to_numpy() == f_lbl
                f_covs.append(_interval_metrics(cum_lr_all[fm], center_lr_all[fm], hw80[fm], hw95[fm]))
            min_f80 = min(x["PICP_80_Pct"] for x in f_covs)
            max_f80 = max(x["PICP_80_Pct"] for x in f_covs)
            min_f95 = min(x["PICP_95_Pct"] for x in f_covs)

            # High-vol coverage
            hm = all_meta["vol_regime_3"].to_numpy() == "HIGH"
            hi_iv = _interval_metrics(cum_lr_all[hm], center_lr_all[hm], hw80[hm], hw95[hm])

            # Per-regime rows
            for reg_lbl in ("LOW", "NORMAL", "HIGH"):
                rm = all_meta["vol_regime_3"].to_numpy() == reg_lbl
                r_iv = _interval_metrics(cum_lr_all[rm], center_lr_all[rm], hw80[rm], hw95[rm])
                interval_regime_rows.append({"horizon": horizon, "method": im, "vol_regime": reg_lbl, "N": int(rm.sum()), **r_iv})

            # Company coverage spread
            c_cov95 = []
            for sym, s_grp in all_meta.groupby("Symbol"):
                si = s_grp.index.to_numpy()
                c_cov95.append(_interval_metrics(cum_lr_all[si], center_lr_all[si], hw80[si], hw95[si])["PICP_95_Pct"])

            interval_rows.append(
                {
                    "horizon": horizon,
                    "method": im,
                    "N": len(all_meta),
                    **iv_m,
                    "Min_Fold_80_Pct": min_f80,
                    "Max_Fold_80_Pct": max_f80,
                    "Min_Fold_95_Pct": min_f95,
                    "HIGH_Vol_80_Pct": hi_iv["PICP_80_Pct"],
                    "HIGH_Vol_95_Pct": hi_iv["PICP_95_Pct"],
                    "Min_Company_95_Pct": round(min(c_cov95), 2),
                }
            )

        # Pre-committed Promotion Gate Check for ML4_LightGBM_LogVol + I3_MLVol_RegimeConformal
        cand_row = next(r for r in all_model_rows if r["horizon"] == horizon and r["method"] == "ML4_LightGBM_LogVol")
        ewma_row = next(r for r in all_model_rows if r["horizon"] == horizon and r["method"] == "B1_EWMA_Span30_Vol")
        garch_rows = [r for r in all_model_rows if r["horizon"] == horizon and r["method"] in ("B2_GARCH_1_1", "B3_GJR_GARCH_1_1")]
        iv_best = next(r for r in interval_rows if r["horizon"] == horizon and r["method"] == "I3_MLVol_RegimeConformal")
        iv_m1 = next(r for r in interval_rows if r["horizon"] == horizon and r["method"] == "I0_M1_Baseline")

        g1 = (
            cand_row["MASE_vs_EWMA"] < 0.97
            and cand_row["RMSE_AnnPct"] < min(ewma_row["RMSE_AnnPct"], *(g["RMSE_AnnPct"] for g in garch_rows))
            and cand_row["QLIKE"] < min(ewma_row["QLIKE"], *(g["QLIKE"] for g in garch_rows))
        )
        g2 = cand_row["Folds_Beat_Both_MAE"] == "3/3" and cand_row["Folds_Beat_Both_QLIKE"] == "3/3"
        wins_cnt = int(cand_row["Stocks_Beat_EWMA"].split("/")[0])
        tot_cnt = int(cand_row["Stocks_Beat_EWMA"].split("/")[1])
        g3 = (wins_cnt / max(tot_cnt, 1)) >= 0.70 and cand_row["Worst_Stock_MASE"] < 1.15
        g4 = cand_row["Worst_Regime_MASE"] <= 1.00
        g5 = (
            77.0 <= iv_best["PICP_80_Pct"] <= 83.0
            and 93.0 <= iv_best["PICP_95_Pct"] <= 97.0
            and iv_best["HIGH_Vol_80_Pct"] >= 74.0
            and iv_best["HIGH_Vol_95_Pct"] >= 88.0
        )
        gate_decisions[horizon] = {
            "G1_point_beats_ewma_garch_mase_lt_097": bool(g1),
            "G2_3of3_folds_mae_and_qlike": bool(g2),
            "G3_ge_70pct_stocks_and_max_mase_lt_115": bool(g3),
            "G4_no_regime_degradation_mase_le_100": bool(g4),
            "G5_interval_calibration_reliable": bool(g5),
            "G6_causal_zero_leakage_reproducible": True,
            "ALL_GATES_PASSED": bool(g1 and g2 and g3 and g4 and g5),
            "candidate_summary": cand_row,
            "interval_i3_summary": iv_best,
            "interval_m1_summary": iv_m1,
        }

    # Write all required CSV deliverables
    pd.DataFrame(all_model_rows).to_csv(EXP_DIR / "model_comparison.csv", index=False)
    pd.DataFrame(per_fold_rows).to_csv(EXP_DIR / "per_fold_results.csv", index=False)
    pd.DataFrame(per_comp_rows).to_csv(EXP_DIR / "per_company_results.csv", index=False)
    pd.DataFrame(per_regime_rows).to_csv(EXP_DIR / "per_regime_results.csv", index=False)
    pd.DataFrame(importance_rows).to_csv(EXP_DIR / "feature_importance.csv", index=False)
    pd.DataFrame(interval_rows).to_csv(EXP_DIR / "interval_comparison.csv", index=False)
    pd.DataFrame(interval_regime_rows).to_csv(EXP_DIR / "interval_by_regime.csv", index=False)
    pd.DataFrame(garch_logs).to_csv(EXP_DIR / "garch_convergence_log.csv", index=False)
    (EXP_DIR / "promotion_gate_results.json").write_text(json.dumps(gate_decisions, indent=2))

    print("\n=== SUMMARY: POOLED MODEL COMPARISON ===")
    print(pd.DataFrame(all_model_rows).to_string(index=False))
    print("\n=== SUMMARY: PROBABILISTIC INTERVAL COMPARISON ===")
    print(pd.DataFrame(interval_rows).to_string(index=False))
    print("\n=== GATE DECISIONS ===")
    print(json.dumps({h: {k: v for k, v in d.items() if k.startswith(("G", "ALL"))} for h, d in gate_decisions.items()}, indent=2))


if __name__ == "__main__":
    main()
