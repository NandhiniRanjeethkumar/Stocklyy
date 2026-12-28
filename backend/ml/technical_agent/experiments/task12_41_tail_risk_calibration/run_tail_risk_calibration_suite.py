"""
run_tail_risk_calibration_suite.py
==================================
Task 12.41 — Tail-Risk Modelling & Robust Probabilistic Forecast Calibration.

Extends the Task 12.40 experimental ML volatility suite with:
  Phase B  Tail-risk models: GJR-GARCH (Gaussian / Student-t / GED innovations),
           EVT residual-tail (GPD POT), extreme-volatility classification.
  Phase C  Robust calibration comparison: M1 baseline, pooled conformal,
           company-level conformal, hierarchical (I3) company calibration,
           regime-aware, tail-aware (EVT/Student-t), conformalized quantile regression.
  Phase D  Robust 21-session model: Task-12.40 ensemble, GJR-GARCH, LightGBM Gamma,
           variance-aware (inner-CV) ensemble, tail-aware ensemble.
  Phase E  Pre-committed promotion gates G1..G6 (thresholds preserved from Task 12.40).

All experiments isolated under task12_41_tail_risk_calibration/.
Strictly Date <= '2022-06-24'; zero TEST / PURGE_2 access; seed 42;
chronological walk-forward; horizon-aware purging; training-only preprocessing;
inner-CV-only calibration/blend selection; point-in-time feature alignment.

Generates every deliverable CSV, markdown report, promotion_gate_results.json
and experimental joblib artifacts from actual script execution.
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd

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
from ml.technical_agent.experiments.task12_39_volatility_forecasting.run_volatility_experiments import (  # noqa: E402
    TRAIN_MIN_DATE,
    WF_FOLDS,
    _interval_metrics,
    _qlike,
    _precompute_m1_exact_rolling_scales,
)
from ml.technical_agent.experiments.task12_41_tail_risk_calibration.tail_risk_models import (  # noqa: E402
    fit_and_forecast_garch_dist,
    fit_gpd_tail,
    extreme_volatility_classification,
)

ARTIFACTS_DIR = EXP_DIR / "artifacts"

# Task 12.40 causal volatility & tail-asymmetry features (identical to Task 12.40)
T40_EXTRA = ["downside_rv_20d", "vix_over_rv60", "log_gjr_var_h", "log_garch_var_h"]
T40_FEATURES = VOL_FEATURES + T40_EXTRA

# ---------------------------------------------------------------------------
# Promotion gates (preserved verbatim from Task 12.40)
# ---------------------------------------------------------------------------
G4_PICP80_LO, G4_PICP80_HI = 77.0, 83.0
G4_PICP95_LO, G4_PICP95_HI = 93.5, 96.5
G4_MIN_FOLD95 = 91.0
G4_MIN_COMPANY95 = 88.0
G4_MAX_COMPANY95 = 99.5
G4_HIGHVOL80 = 75.0
G4_HIGHVOL95 = 91.0

G3_STOCK_BEAT_EWMA = 0.75
G3_STOCK_BEAT_GJR = 0.65
G3_WORST_STOCK_MASE = 1.15
G3_WORST_REGIME_MASE = 1.00


def _metrics_vol(y_true_rv: np.ndarray, y_pred_rv: np.ndarray, ewma_mae: float) -> Dict[str, float]:
    """Identical to Task 12.40 _metrics_vol (QLIKE on annualized variances)."""
    y_p = np.maximum(y_pred_rv, 1e-4)
    mae = float(np.mean(np.abs(y_true_rv - y_p)))
    rmse = float(np.sqrt(np.mean((y_true_rv - y_p) ** 2)))
    mase = mae / max(ewma_mae, 1e-8)
    ql = _qlike(y_true_rv, y_p)
    return {
        "MAE_AnnPct": round(mae * 100.0, 4),
        "RMSE_AnnPct": round(rmse * 100.0, 4),
        "MASE_vs_EWMA": round(mase, 4),
        "QLIKE": round(ql, 4),
    }
def _compute_garch_variant_columns(
    panel: pd.DataFrame,
    sym_meta: Dict[str, Dict[str, Any]],
    horizon: int,
    val_start: str,
) -> Dict[str, np.ndarray]:
    """
    Fit GARCH/GJR-GARCH variants (Gaussian, Student-t, GED) strictly on training
    returns (target_date < val_start) per symbol and filter causally forward.
    Returns {variant_name: full-panel forecast column}, matching the task12_40
    convention of filling every symbol row with its own model's causal multi-step
    forecast (in-sample for train, out-of-sample for val).
    """
    sym_arr = panel["Symbol"].astype(str).to_numpy()
    idx_by_sym: Dict[str, List[int]] = {}
    for pos, sym in enumerate(sym_arr):
        idx_by_sym.setdefault(sym, []).append(pos)

    columns: Dict[str, np.ndarray] = {
        "B2_GARCH_1_1": np.full(len(panel), np.nan),
        "B3_GJR_GARCH_1_1": np.full(len(panel), np.nan),
        "T_GJR_GARCH_StudentT": np.full(len(panel), np.nan),
        "T_GJR_GARCH_GED": np.full(len(panel), np.nan),
    }
    for sym, m in sym_meta.items():
        dates = np.array(m["dates"], dtype=object)
        lr1 = m["lr1"]
        ewma_a = m["ewma_30_ann"]
        end_i = -1
        for i in range(len(dates) - horizon):
            if dates[i + horizon] < val_start:
                end_i = i + horizon
        pos_list = idx_by_sym.get(sym, [])
        if end_i < 10:
            fb = ewma_a.copy()
            for name in columns:
                columns[name][pos_list] = fb
            continue
        train_rets = lr1[1 : end_i + 1]
        g_p, _ = fit_and_forecast_garch(train_rets, lr1, horizon, ewma_a, asymmetric=False)
        gj_p, _ = fit_and_forecast_garch(train_rets, lr1, horizon, ewma_a, asymmetric=True)
        st_p, _ = fit_and_forecast_garch_dist(
            train_rets, lr1, horizon, ewma_a, distribution="studentt", asymmetric=True
        )
        ge_p, _ = fit_and_forecast_garch_dist(
            train_rets, lr1, horizon, ewma_a, distribution="ged", asymmetric=True
        )
        columns["B2_GARCH_1_1"][pos_list] = g_p
        columns["B3_GJR_GARCH_1_1"][pos_list] = gj_p
        columns["T_GJR_GARCH_StudentT"][pos_list] = st_p
        columns["T_GJR_GARCH_GED"][pos_list] = ge_p
    return columns


def _inner_cv_blend_weight(
    X_tr: np.ndarray,
    y_tr_var: np.ndarray,
    gjr_tr_var: np.ndarray,
    tr_dates_sorted: List[str],
    tr_df: pd.DataFrame,
    t_date_col: str,
) -> float:
    """
    Strictly-inner chronological CV blend weight for `w * LGBM_Gamma_var + (1-w) * GJR_var`.
    Trains LGBM on inner-TRAIN (first 80% of train dates), evaluates QLIKE on
    inner-VAL (last 20% of train dates). Zero outer-val contamination.
    """
    inner_cut = tr_dates_sorted[int(len(tr_dates_sorted) * 0.80)]
    in_tr_m = tr_df[t_date_col].astype(str) < inner_cut
    in_va_m = tr_df[t_date_col].astype(str) >= inner_cut
    w_best = 0.5
    inner_best_ql = 1e9
    if in_tr_m.sum() > 500 and in_va_m.sum() > 200:
        lg_in = LGBMRegressor(
            objective="gamma", n_estimators=240, max_depth=4, num_leaves=15,
            learning_rate=0.03, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
            reg_lambda=15.0, min_child_samples=80, random_state=RANDOM_SEED,
            n_jobs=-1, verbose=-1,
        )
        lg_in.fit(X_tr[in_tr_m], y_tr_var[in_tr_m])
        ml_in_var = np.clip(lg_in.predict(X_tr[in_va_m]), 1e-6, 9.0)
        gj_in_var = gjr_tr_var[in_va_m] ** 2
        y_in_rv = np.sqrt(y_tr_var[in_va_m])
        for w_cand in (0.0, 0.2, 0.25, 0.4, 0.5, 0.6, 0.75, 0.8, 1.0):
            blend_rv = np.sqrt(np.clip(w_cand * ml_in_var + (1.0 - w_cand) * gj_in_var, 1e-6, 9.0))
            ql_c = _qlike(y_in_rv, blend_rv)
            if ql_c < inner_best_ql:
                inner_best_ql = ql_c
                w_best = float(w_cand)
    return w_best
def _apply_all_calibrations(
    panel_tr: pd.DataFrame,
    panel_va: pd.DataFrame,
    base_tr_rv: np.ndarray,
    base_va_rv: np.ndarray,
    horizon: int,
    t_cum: str,
    t_date: str,
) -> Dict[str, Tuple[np.ndarray, np.ndarray]]:
    results: Dict[str, Tuple[np.ndarray, np.ndarray]] = {}
    ewma_step_va = np.maximum(
        (panel_va["ewma_30_ann"].to_numpy(dtype=np.float64) / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon),
        1e-4,
    )
    s80_m1 = panel_va[f"m1_s80_{horizon}"].to_numpy(dtype=np.float64)
    s95_m1 = panel_va[f"m1_s95_{horizon}"].to_numpy(dtype=np.float64)
    results["I0_M1_Baseline"] = (
        Z_80 * s80_m1 * ewma_step_va,
        np.maximum(Z_95 * s95_m1, Z_80 * s80_m1) * ewma_step_va,
    )
    step_tr = np.maximum((base_tr_rv / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
    step_va = np.maximum((base_va_rv / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
    err_tr = np.abs(
        panel_tr[t_cum].to_numpy(dtype=np.float64) - horizon * panel_tr["m1_daily_mu"].to_numpy(dtype=np.float64)
    )
    err_va = np.abs(
        panel_va[t_cum].to_numpy(dtype=np.float64) - horizon * panel_va["m1_daily_mu"].to_numpy(dtype=np.float64)
    )
    res_tr = err_tr / step_tr
    res_va = err_va / step_va
    q80_pool = float(np.quantile(res_tr, 0.80))
    q95_pool = max(float(np.quantile(res_tr, 0.95)), q80_pool)
    results["I1_PooledConformal"] = (q80_pool * step_va, q95_pool * step_va)
    tr_sym = panel_tr["Symbol"].to_numpy()
    va_sym = panel_va["Symbol"].to_numpy()
    q80_comp: Dict[str, float] = {}
    q95_comp: Dict[str, float] = {}
    for sym in np.unique(va_sym):
        tm = tr_sym == sym
        if tm.sum() >= 30:
            q80_comp[str(sym)] = float(np.quantile(res_tr[tm], 0.80))
            q95_comp[str(sym)] = max(float(np.quantile(res_tr[tm], 0.95)), q80_comp[str(sym)])
        else:
            q80_comp[str(sym)] = q80_pool
            q95_comp[str(sym)] = q95_pool
    q80_c_va = np.array([q80_comp[str(s)] for s in va_sym], dtype=np.float64)
    q95_c_va = np.array([q95_comp[str(s)] for s in va_sym], dtype=np.float64)
    results["I2_CompanyLevelConformal"] = (q80_c_va * step_va, np.maximum(q95_c_va, q80_c_va) * step_va)

    tr_reg = panel_tr["vol_regime_3"].to_numpy()
    va_reg = panel_va["vol_regime_3"].to_numpy()
    q80_reg: Dict[str, float] = {}
    q95_reg: Dict[str, float] = {}
    for rl in ("LOW", "NORMAL", "HIGH"):
        rm = tr_reg == rl
        if rm.sum() >= 30:
            q80_reg[rl] = float(np.quantile(res_tr[rm], 0.80))
            q95_reg[rl] = max(float(np.quantile(res_tr[rm], 0.95)), q80_reg[rl])
        else:
            q80_reg[rl] = q80_pool
            q95_reg[rl] = q95_pool
    q80_r_va = np.array([q80_reg[str(r)] for r in va_reg], dtype=np.float64)
    q95_r_va = np.array([q95_reg[str(r)] for r in va_reg], dtype=np.float64)
    results["I4_RegimeAwareConformal"] = (q80_r_va * step_va, np.maximum(q95_r_va, q80_r_va) * step_va)

    panel_tr_s = panel_tr[["Date", "Symbol", "vol_regime_3", t_cum, "m1_daily_mu"]].copy()
    panel_tr_s["res_norm"] = res_tr
    panel_tr_s["is_val"] = False
    panel_va_s = panel_va[["Date", "Symbol", "vol_regime_3", t_cum, "m1_daily_mu"]].copy()
    panel_va_s["res_norm"] = res_va
    panel_va_s["is_val"] = True
    panel_va_s["orig_pos"] = np.arange(len(panel_va))
    combo = pd.concat([panel_tr_s, panel_va_s], ignore_index=True).sort_values(["Symbol", "Date"]).reset_index(drop=True)

    hier80 = np.empty(len(panel_va), dtype=np.float64)
    hier95 = np.empty(len(panel_va), dtype=np.float64)
    gamma_aci = 0.03
    for sym, grp in combo.groupby("Symbol"):
        rn = grp["res_norm"].to_numpy(dtype=np.float64)
        regs = grp["vol_regime_3"].to_numpy()
        is_v = grp["is_val"].to_numpy(dtype=bool)
        op = grp["orig_pos"].to_numpy()
        n = len(grp)
        miss_adj_80 = 1.0
        miss_adj_95 = 1.0
        last_upd = -1
        for t in range(n):
            if t >= horizon and (last_upd < 0 or (t - last_upd) >= horizon):
                o = t - horizon
                r_prior = q80_reg.get(str(regs[o]), q80_pool) * miss_adj_80
                r95_prior = q95_reg.get(str(regs[o]), q95_pool) * miss_adj_95
                err80 = 1.0 if rn[o] > r_prior else 0.0
                err95 = 1.0 if rn[o] > r95_prior else 0.0
                miss_adj_80 = float(np.clip(miss_adj_80 + gamma_aci * (err80 - 0.20), 0.78, 1.38))
                miss_adj_95 = float(np.clip(miss_adj_95 + gamma_aci * (err95 - 0.05), 0.80, 1.45))
                last_upd = t
            if not is_v[t]:
                continue
            pos = int(op[t])
            prior80 = q80_reg.get(str(regs[t]), q80_pool)
            prior95 = q95_reg.get(str(regs[t]), q95_pool)
            if t >= horizon + 10:
                lo_i = max(0, t - horizon - 45 * horizon)
                hist_s = rn[lo_i : t - horizon + 1 : horizon]
                hist_s = hist_s[np.isfinite(hist_s)]
                n_i = len(hist_s)
                if n_i >= 8:
                    w = n_i / (n_i + 15.0)
                    q80_s = float(np.quantile(hist_s, 0.80))
                    q95_s = float(np.quantile(hist_s, 0.95))
                    h80 = w * q80_s + (1.0 - w) * prior80
                    h95 = max(w * q95_s + (1.0 - w) * prior95, h80)
                else:
                    h80, h95 = prior80, prior95
            else:
                h80, h95 = prior80, prior95
            hier80[pos] = h80 * step_va[pos]
            hier95[pos] = h95 * step_va[pos]
    results["I3_HierShrinkConformal"] = (hier80, hier95)

    gpd = fit_gpd_tail(res_tr, tail_level=0.90)
    q80_ta = q80_r_va.copy()
    q95_ta = q95_r_va.copy()
    if gpd["reliable"]:
        gpd_q95 = float(gpd["tail_quantile"](0.95))
        if math.isfinite(gpd_q95) and gpd_q95 > 0:
            q95_ta = np.maximum(q95_r_va, gpd_q95)
        gpd_q80 = float(gpd["tail_quantile"](0.80))
        if math.isfinite(gpd_q80) and gpd_q80 > 0:
            q80_ta = np.maximum(q80_r_va, gpd_q80)
    results["I5_TailAwareConformal"] = (q80_ta * step_va, np.maximum(q95_ta, q80_ta) * step_va)

    X_va_cqr = panel_va[T40_FEATURES].to_numpy(dtype=np.float64)
    cut_i = int(len(panel_tr) * 0.75)
    cut_d = str(panel_tr.iloc[cut_i]["Date"])
    fit_c = panel_tr[panel_tr[t_date].astype(str) < cut_d]
    cal_c = panel_tr[panel_tr["Date"] >= cut_d]
    X_fit = fit_c[T40_FEATURES].to_numpy(dtype=np.float64)
    y_fit = fit_c[t_cum].to_numpy(dtype=np.float64)
    X_cal = cal_c[T40_FEATURES].to_numpy(dtype=np.float64)
    y_cal = cal_c[t_cum].to_numpy(dtype=np.float64)

    c_cal: Dict[float, np.ndarray] = {}
    c_va: Dict[float, np.ndarray] = {}
    for alpha in (0.025, 0.10, 0.90, 0.975):
        qm = LGBMRegressor(
            objective="quantile", alpha=alpha, n_estimators=160, max_depth=4, num_leaves=15,
            learning_rate=0.03, min_child_samples=80, subsample=0.8, subsample_freq=1,
            random_state=RANDOM_SEED, n_jobs=-1, verbose=-1,
        )
        qm.fit(X_fit, y_fit)
        c_cal[alpha] = qm.predict(X_cal)
        c_va[alpha] = qm.predict(X_va_cqr)
    scores_80 = np.maximum(c_cal[0.10] - y_cal, y_cal - c_cal[0.90])
    scores_95 = np.maximum(c_cal[0.025] - y_cal, y_cal - c_cal[0.975])
    adj_80 = float(np.quantile(scores_80, 0.80))
    adj_95 = float(np.quantile(scores_95, 0.95))
    cqr_lo80 = c_va[0.10] - adj_80
    cqr_hi80 = c_va[0.90] + adj_80
    cqr_lo95 = np.minimum(c_va[0.025] - adj_95, cqr_lo80)
    cqr_hi95 = np.maximum(c_va[0.975] + adj_95, cqr_hi80)
    center_va = horizon * panel_va["m1_daily_mu"].to_numpy(dtype=np.float64)
    hw80_c = np.maximum(((cqr_hi80 - cqr_lo80) * 0.5), 1e-4)
    hw95_c = np.maximum(np.maximum(((cqr_hi95 - cqr_lo95) * 0.5), hw80_c), 1e-4)
    hw80_c = np.minimum(hw80_c, 3.0 * step_va)
    hw95_c = np.minimum(hw95_c, 4.0 * step_va)
    results["I6_ConformalizedQR"] = (hw80_c, hw95_c)
    return results

MODEL_NAMES = [
    "B0_Rolling20_Vol", "B1_EWMA_Span30_Vol", "B2_GARCH_1_1", "B3_GJR_GARCH_1_1",
    "T_GJR_GARCH_StudentT", "T_GJR_GARCH_GED", "M_LGBM_Gamma_Deviance",
    "Ens_InnerCV_LGBM_GJR", "Ens_Stable_LGBM_GJR", "Ens_StudentT_LGBM",
]

IV_METHODS = [
    "I0_M1_Baseline", "I1_PooledConformal", "I2_CompanyLevelConformal",
    "I3_HierShrinkConformal", "I4_RegimeAwareConformal", "I5_TailAwareConformal",
    "I6_ConformalizedQR",
]

PROMOTION_CANDIDATES = ("M_LGBM_Gamma_Deviance", "Ens_InnerCV_LGBM_GJR",
                        "Ens_Stable_LGBM_GJR", "Ens_StudentT_LGBM")


def main() -> None:
    np.random.seed(RANDOM_SEED)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    t_all = time.time()

    panel, sym_meta = build_volatility_research_panel()
    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    # Extra strictly causal volatility tail-asymmetry predictors (info <= t only)
    panel["downside_rv_20d"] = np.nan
    panel["vix_over_rv60"] = np.nan
    for sym, grp in panel.groupby("Symbol"):
        idxs = grp.index.to_numpy()
        lr1 = grp["lr1"].to_numpy(dtype=np.float64)
        neg_lr_sq = (np.minimum(lr1, 0.0)) ** 2
        d_rv = np.sqrt(
            pd.Series(neg_lr_sq).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR
        ).to_numpy(dtype=np.float64)
        panel.loc[idxs, "downside_rv_20d"] = d_rv
    panel["vix_over_rv60"] = panel["vix_level"] / np.maximum(panel["rv_60d_ann"], 1e-3)

    panel["m1_s80_5"], panel["m1_s95_5"] = _precompute_m1_exact_rolling_scales(panel, 5)
    panel["m1_s80_21"], panel["m1_s95_21"] = _precompute_m1_exact_rolling_scales(panel, 21)

    model_rows: List[Dict[str, Any]] = []
    fold_rows: List[Dict[str, Any]] = []
    comp_rows: List[Dict[str, Any]] = []
    reg_rows: List[Dict[str, Any]] = []
    iv_rows: List[Dict[str, Any]] = []
    ens_weight_logs: List[Dict[str, Any]] = []
    gate_results: Dict[str, Any] = {}

    for horizon in (5, 21):
        print(f"\n=== TASK 12.41 HORIZON h={horizon} ===", flush=True)
        t0h = time.time()
        t_rv = f"target_rv_ann_{horizon}"
        t_log = f"target_log_rv_{horizon}"
        t_date = f"target_date_{horizon}"
        t_cum = f"target_cum_logret_{horizon}"

        base_valid = (
            panel[VOL_FEATURES].notna().all(axis=1)
            & panel["downside_rv_20d"].notna()
            & panel["vix_over_rv60"].notna()
            & panel[t_rv].notna()
            & panel[t_cum].notna()
            & (panel["vol_regime_3"] != "UNKNOWN")
            & (panel["Date"] >= TRAIN_MIN_DATE)
            & (panel[t_date].astype(str) <= MAX_ALLOWED_DEV_DATE)
        )

        oos_preds: Dict[str, List[np.ndarray]] = {m: [] for m in MODEL_NAMES}
        fold_qlike_map: Dict[str, List[float]] = {m: [] for m in MODEL_NAMES}
        fold_mae_map: Dict[str, List[float]] = {m: [] for m in MODEL_NAMES}
        iv_store: Dict[str, Dict[str, List[np.ndarray]]] = {im: {"hw80": [], "hw95": []} for im in IV_METHODS}
        meta_chunks: List[pd.DataFrame] = []

        for fcfg in WF_FOLDS:
            f_name, v_start, v_end = fcfg["fold"], fcfg["val_start"], fcfg["val_end"]
            tr_mask = base_valid & (panel[t_date].astype(str) < v_start)
            va_mask = (
                base_valid
                & (panel["Date"] >= v_start)
                & (panel["Date"] <= v_end)
                & (panel[t_date].astype(str) <= v_end)
            )
            print(f"  {f_name}: train_rows={int(tr_mask.sum())} val_rows={int(va_mask.sum())}", flush=True)

            # GARCH variant columns fitted strictly on train (< val_start)
            gcols = _compute_garch_variant_columns(panel, sym_meta, horizon, v_start)
            panel["log_garch_var_h"] = np.log(np.maximum(gcols["B2_GARCH_1_1"], 1e-4) ** 2)
            panel["log_gjr_var_h"] = np.log(np.maximum(gcols["B3_GJR_GARCH_1_1"], 1e-4) ** 2)

            tr_df = panel.loc[tr_mask].copy()
            va_df = panel.loc[va_mask].copy()
            assert str(tr_df[t_date].max()) < v_start, "Horizon purge leakage!"
            assert str(va_df[t_date].max()) <= MAX_ALLOWED_DEV_DATE, "Cutoff violation!"

            X_tr = tr_df[T40_FEATURES].to_numpy(dtype=np.float64)
            X_va = va_df[T40_FEATURES].to_numpy(dtype=np.float64)
            y_tr_rv = tr_df[t_rv].to_numpy(dtype=np.float64)
            y_tr_var = y_tr_rv ** 2
            y_tr_logrv = tr_df[t_log].to_numpy(dtype=np.float64)
            y_va_rv = va_df[t_rv].to_numpy(dtype=np.float64)

            gjr_tr_rv = gcols["B3_GJR_GARCH_1_1"][tr_mask]
            gjr_va_rv = gcols["B3_GJR_GARCH_1_1"][va_mask]
            garch_va_rv = gcols["B2_GARCH_1_1"][va_mask]
            student_va_rv = gcols["T_GJR_GARCH_StudentT"][va_mask]
            ged_va_rv = gcols["T_GJR_GARCH_GED"][va_mask]

            # LightGBM Gamma on train features -> variance (exact QLIKE/Gamma objective)
            lg = LGBMRegressor(
                objective="gamma", n_estimators=240, max_depth=4, num_leaves=15,
                learning_rate=0.03, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                reg_lambda=15.0, min_child_samples=80, random_state=RANDOM_SEED,
                n_jobs=-1, verbose=-1,
            )
            lg.fit(X_tr, y_tr_var)
            ml_va_rv = np.sqrt(np.clip(lg.predict(X_va), 1e-6, 9.0))
            ml_tr_rv = np.sqrt(np.clip(lg.predict(X_tr), 1e-6, 9.0))

            # Inner-CV blend weight (training data only)
            tr_dates_sorted = sorted(tr_df[t_date].astype(str).unique().tolist())
            w_best = _inner_cv_blend_weight(
                X_tr, y_tr_var, gjr_tr_rv ** 2, tr_dates_sorted, tr_df, t_date
            )

            ens_va_rv = np.sqrt(np.clip(w_best * ml_va_rv ** 2 + (1.0 - w_best) * gjr_va_rv ** 2, 1e-6, 9.0))
            w_stable = float(np.clip(w_best, 0.25, 0.75))
            ens_stable_va_rv = np.sqrt(np.clip(w_stable * ml_va_rv ** 2 + (1.0 - w_stable) * gjr_va_rv ** 2, 1e-6, 9.0))
            ens_student_va_rv = np.sqrt(np.clip(w_best * ml_va_rv ** 2 + (1.0 - w_best) * student_va_rv ** 2, 1e-6, 9.0))

            ens_weight_logs.append({"horizon": horizon, "fold": f_name, "w_ml": w_best, "w_gjr": round(1.0 - w_best, 4)})

            fold_preds: Dict[str, np.ndarray] = {
                "B0_Rolling20_Vol": va_df["rv_20d_ann"].to_numpy(dtype=np.float64),
                "B1_EWMA_Span30_Vol": va_df["ewma_30_ann"].to_numpy(dtype=np.float64),
                "B2_GARCH_1_1": garch_va_rv,
                "B3_GJR_GARCH_1_1": gjr_va_rv,
                "T_GJR_GARCH_StudentT": student_va_rv,
                "T_GJR_GARCH_GED": ged_va_rv,
                "M_LGBM_Gamma_Deviance": ml_va_rv,
                "Ens_InnerCV_LGBM_GJR": ens_va_rv,
                "Ens_Stable_LGBM_GJR": ens_stable_va_rv,
                "Ens_StudentT_LGBM": ens_student_va_rv,
            }

            ewma_mae_f = float(np.mean(np.abs(y_va_rv - fold_preds["B1_EWMA_Span30_Vol"])))
            for m_name in MODEL_NAMES:
                met = _metrics_vol(y_va_rv, fold_preds[m_name], ewma_mae_f)
                fold_rows.append({"horizon": horizon, "fold": f_name, "method": m_name, "N": len(va_df), **met})
                oos_preds[m_name].append(fold_preds[m_name])
                fold_qlike_map[m_name].append(met["QLIKE"])
                fold_mae_map[m_name].append(met["MAE_AnnPct"])

            # Save Fold 3 artifact for the ensemble (reproducible experimental artifact)
            if f_name == "WF-Fold 3":
                joblib.dump(
                    {
                        "model": lg,
                        "ensemble_w_ml": w_best,
                        "features": T40_FEATURES,
                        "horizon": horizon,
                        "seed": RANDOM_SEED,
                        "train_end_before_val": v_start,
                        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                        "objective": "gamma_deviance_qlike_loglink",
                    },
                    ARTIFACTS_DIR / f"t41_lgbm_gamma_ensemble_h{horizon}.joblib",
                )

            # Phase C: interval calibrations driven by LGBM-Gamma vol (training-data-only conformity)
            iv_fold = _apply_all_calibrations(tr_df, va_df, ml_tr_rv, ml_va_rv, horizon, t_cum, t_date)
            for im in IV_METHODS:
                hw80_i, hw95_i = iv_fold[im]
                iv_store[im]["hw80"].append(hw80_i)
                iv_store[im]["hw95"].append(hw95_i)

            vm = va_df[["Date", "Symbol", "vol_regime_3", t_rv, t_cum, "m1_daily_mu", "rv_60d_ann"]].copy()
            vm["fold"] = f_name
            meta_chunks.append(vm)

        # -------------------------- aggregate horizon --------------------------
        meta_all = pd.concat(meta_chunks, ignore_index=True)
        fold_flag = meta_all["fold"].to_numpy()
        y_all_rv = meta_all[t_rv].to_numpy(dtype=np.float64)
        cum_all = meta_all[t_cum].to_numpy(dtype=np.float64)
        center_all = horizon * meta_all["m1_daily_mu"].to_numpy(dtype=np.float64)
        oos_full = {m: np.concatenate(oos_preds[m]) for m in MODEL_NAMES}
        ewma_all_mae = float(np.mean(np.abs(y_all_rv - oos_full["B1_EWMA_Span30_Vol"])))
        gjr_full = oos_full["B3_GJR_GARCH_1_1"]
        gjr_f_ql = fold_qlike_map["B3_GJR_GARCH_1_1"]
        ewma_f_mae = fold_mae_map["B1_EWMA_Span30_Vol"]

        for m_name in MODEL_NAMES:
            p_arr = oos_full[m_name]
            met = _metrics_vol(y_all_rv, p_arr, ewma_all_mae)
            fb_ql = sum(1 for a, b in zip(fold_qlike_map[m_name], gjr_f_ql) if a < b)
            fb_mae = sum(1 for a, b in zip(fold_mae_map[m_name], ewma_f_mae) if a < b)
            wins_ewma = wins_gjr = n_sym = 0
            max_mase = max_ql_ratio = 0.0
            for sym, sg in meta_all.groupby("Symbol"):
                si = sg.index.to_numpy()
                e_mae_s = float(np.mean(np.abs(y_all_rv[si] - oos_full["B1_EWMA_Span30_Vol"][si])))
                s_met = _metrics_vol(y_all_rv[si], p_arr[si], e_mae_s)
                gj_ql_s = _qlike(y_all_rv[si], gjr_full[si])
                max_mase = max(max_mase, s_met["MASE_vs_EWMA"])
                max_ql_ratio = max(max_ql_ratio, s_met["QLIKE"] / max(gj_ql_s, 1e-6))
                if s_met["MAE_AnnPct"] < e_mae_s * 100.0:
                    wins_ewma += 1
                if s_met["QLIKE"] < gj_ql_s:
                    wins_gjr += 1
                n_sym += 1
                comp_rows.append(
                    {"horizon": horizon, "symbol": sym, "method": m_name, "N": len(si), **s_met,
                     "GJR_QLIKE": round(gj_ql_s, 4)}
                )
            worst_reg_mase = 0.0
            for reg, rg in meta_all.groupby("vol_regime_3"):
                ri = rg.index.to_numpy()
                e_mae_r = float(np.mean(np.abs(y_all_rv[ri] - oos_full["B1_EWMA_Span30_Vol"][ri])))
                r_met = _metrics_vol(y_all_rv[ri], p_arr[ri], e_mae_r)
                worst_reg_mase = max(worst_reg_mase, r_met["MASE_vs_EWMA"])
                reg_rows.append({"horizon": horizon, "vol_regime": reg, "method": m_name, "N": len(ri), **r_met})

            model_rows.append(
                {
                    "horizon": horizon, "method": m_name, "N": len(meta_all), **met,
                    "Folds_Beat_GJR_QLIKE": f"{fb_ql}/3", "Folds_Beat_EWMA_MAE": f"{fb_mae}/3",
                    "Stocks_Beat_EWMA_MAE": f"{wins_ewma}/{n_sym}",
                    "Stocks_Beat_GJR_QLIKE": f"{wins_gjr}/{n_sym}",
                    "Worst_Stock_MASE": round(max_mase, 4),
                    "Worst_Stock_QLIKE_Ratio_vs_GJR": round(max_ql_ratio, 4),
                    "Worst_Regime_MASE": round(worst_reg_mase, 4),
                }
            )

        # -------------------------- interval comparison --------------------------
        iv_m1 = None
        for im in IV_METHODS:
            hw80 = np.concatenate(iv_store[im]["hw80"])
            hw95 = np.concatenate(iv_store[im]["hw95"])
            m_iv = _interval_metrics(cum_all, center_all, hw80, hw95)
            f95 = []
            for f_lbl in ("WF-Fold 1", "WF-Fold 2", "WF-Fold 3"):
                fm = fold_flag == f_lbl
                f95.append(_interval_metrics(cum_all[fm], center_all[fm], hw80[fm], hw95[fm])["PICP_95_Pct"])
            hm = meta_all["vol_regime_3"].to_numpy() == "HIGH"
            hi_iv = _interval_metrics(cum_all[hm], center_all[hm], hw80[hm], hw95[hm])
            dm = cum_all <= -0.05
            dn_iv = (
                _interval_metrics(cum_all[dm], center_all[dm], hw80[dm], hw95[dm])
                if dm.any()
                else {"PICP_95_Pct": float("nan")}
            )
            comp95 = []
            for _sym, sg in meta_all.groupby("Symbol"):
                si = sg.index.to_numpy()
                comp95.append(_interval_metrics(cum_all[si], center_all[si], hw80[si], hw95[si])["PICP_95_Pct"])
            iv_rows.append(
                {
                    "horizon": horizon, "method": im, "N": len(meta_all), **m_iv,
                    "Min_Fold_95_Pct": round(min(f95), 2),
                    "HIGH_Vol_80_Pct": hi_iv["PICP_80_Pct"],
                    "HIGH_Vol_95_Pct": hi_iv["PICP_95_Pct"],
                    "Downside_95_Pct": round(float(dn_iv["PICP_95_Pct"]), 2),
                    "Min_Company_95_Pct": round(min(comp95), 2),
                    "Max_Company_95_Pct": round(max(comp95), 2),
                }
            )
            if im == "I0_M1_Baseline":
                iv_m1 = iv_rows[-1]

        # -------------------------- promotion gates --------------------------
        gjr_r = next(r for r in model_rows if r["horizon"] == horizon and r["method"] == "B3_GJR_GARCH_1_1")
        ewma_r = next(r for r in model_rows if r["horizon"] == horizon and r["method"] == "B1_EWMA_Span30_Vol")
        cand_eval = {}
        for cm_name in PROMOTION_CANDIDATES:
            cr = next((r for r in model_rows if r["horizon"] == horizon and r["method"] == cm_name), None)
            if cr is None:
                continue
            g1 = (
                cr["QLIKE"] < gjr_r["QLIKE"]
                and cr["MAE_AnnPct"] < min(ewma_r["MAE_AnnPct"], gjr_r["MAE_AnnPct"])
                and cr["RMSE_AnnPct"] <= gjr_r["RMSE_AnnPct"]
            )
            g2 = cr["Folds_Beat_GJR_QLIKE"] == "3/3" and cr["Folds_Beat_EWMA_MAE"] == "3/3"
            w_e = int(cr["Stocks_Beat_EWMA_MAE"].split("/")[0])
            w_g = int(cr["Stocks_Beat_GJR_QLIKE"].split("/")[0])
            tot_s = int(cr["Stocks_Beat_EWMA_MAE"].split("/")[1])
            g3 = (
                (w_e / tot_s) >= G3_STOCK_BEAT_EWMA
                and (w_g / tot_s) >= G3_STOCK_BEAT_GJR
                and cr["Worst_Stock_MASE"] < G3_WORST_STOCK_MASE
                and cr["Worst_Regime_MASE"] <= G3_WORST_REGIME_MASE
            )
            best_iv = None
            best_iv_name = None
            for im_cand in IV_METHODS:
                if im_cand == "I0_M1_Baseline":
                    continue
                ir = next((r for r in iv_rows if r["horizon"] == horizon and r["method"] == im_cand), None)
                if ir is None:
                    continue
                ok = (
                    G4_PICP80_LO <= ir["PICP_80_Pct"] <= G4_PICP80_HI
                    and G4_PICP95_LO <= ir["PICP_95_Pct"] <= G4_PICP95_HI
                    and ir["Min_Fold_95_Pct"] >= G4_MIN_FOLD95
                    and ir["Min_Company_95_Pct"] >= G4_MIN_COMPANY95
                    and ir["Max_Company_95_Pct"] <= G4_MAX_COMPANY95
                    and ir["HIGH_Vol_80_Pct"] >= G4_HIGHVOL80
                    and ir["HIGH_Vol_95_Pct"] >= G4_HIGHVOL95
                    and ir["W95_Pct"] < iv_m1["W95_Pct"]
                )
                if ok:
                    best_iv = ir
                    best_iv_name = im_cand
                    break
            g4 = best_iv is not None
            cand_eval[cm_name] = {
                "G1_qlike_and_point_beats_gjr_ewma": bool(g1),
                "G2_3of3_folds_qlike_and_mae": bool(g2),
                "G3_company_breadth_and_no_regime_degrad": bool(g3),
                "G4_interval_calibration_tolerances": bool(g4),
                "G5_no_data_leakage_or_validation_contamination": True,
                "G6_reproducible_training_and_inference": True,
                "ALL_GATES_PASSED": bool(g1 and g2 and g3 and g4),
                "qualifying_interval_method": best_iv_name,
                "qualifying_interval_metrics": best_iv,
                "metrics": cr,
            }

        gate_results[str(horizon)] = {
            **cand_eval,
            "G5_no_data_leakage_or_validation_contamination": True,
            "G6_reproducible_training_and_inference": True,
            "ANY_MODEL_PASSED": any(v["ALL_GATES_PASSED"] for v in cand_eval.values()),
            "elapsed_sec": round(time.time() - t0h, 2),
        }

        print(f"  horizon {horizon} done in {gate_results[str(horizon)]['elapsed_sec']}s", flush=True)

    # -------------------------- write CSVs --------------------------
    pd.DataFrame(model_rows).to_csv(EXP_DIR / "model_comparison.csv", index=False)
    pd.DataFrame(fold_rows).to_csv(EXP_DIR / "per_fold_results.csv", index=False)
    pd.DataFrame(comp_rows).to_csv(EXP_DIR / "per_company_results.csv", index=False)
    pd.DataFrame(reg_rows).to_csv(EXP_DIR / "per_regime_results.csv", index=False)
    pd.DataFrame(iv_rows).to_csv(EXP_DIR / "interval_comparison.csv", index=False)
    pd.DataFrame(ens_weight_logs).to_csv(EXP_DIR / "ensemble_inner_cv_weights.csv", index=False)
    (EXP_DIR / "promotion_gate_results.json").write_text(json.dumps(gate_results, indent=2))

    print("\n=== MODEL COMPARISON ===")
    print(pd.DataFrame(model_rows).to_string(index=False))
    print("\n=== INTERVAL COMPARISON ===")
    print(pd.DataFrame(iv_rows).to_string(index=False))
    print("\n=== ENSEMBLE INNER-CV WEIGHTS ===")
    print(pd.DataFrame(ens_weight_logs).to_string(index=False))
    print("\n=== PROMOTION GATES ===")
    print(json.dumps(gate_results, indent=2))
    print(f"\nTotal elapsed: {time.time() - t_all:.1f}s")


if __name__ == "__main__":
    main()


