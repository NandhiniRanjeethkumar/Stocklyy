"""
run_advanced_ml_research.py
===========================
Task 12.36 comprehensive research suite across:
  - Phase B: Base (22) vs Expanded (38) causal technical + macro/cohort feature ablation + permutation importance
  - Phase C: Target design comparison (T1 Direct LogRet, T2 AbsPrice, T3 VolAdj, T4 Residual vs M1, T5 Direction Classification)
  - Phase D/E: Cross-Company vs Per-Company ML candidates on WF-Fold 1..3 (Date <= 2022-06-24, zero TEST)
  - Phase F: Prediction Interval calibration comparison (Gaussian EWMA vs Causal Conformal vs Regime-Stratified Conformal)

Outputs:
  - feature_importance.csv
  - target_design_comparison.csv
  - model_comparison.csv
  - interval_comparison.csv
  - walk_forward_by_fold_advanced.csv
  - per_company_advanced.csv
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Callable, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.inspection import permutation_importance
from sklearn.linear_model import ElasticNet, HuberRegressor, LogisticRegression, Ridge
from sklearn.metrics import balanced_accuracy_score, log_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from lightgbm import LGBMClassifier, LGBMRegressor
from xgboost import XGBRegressor

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.experiments.task12_36_advanced_ml_research.feature_pipeline import (  # noqa: E402
    BASE_22_FEATURES,
    EXPANDED_FEATURES,
    MAX_ALLOWED_DEV_DATE,
    RANDOM_SEED,
    WF_PROTOCOL_CSV,
    build_approved_research_panel,
)
from ml.technical_agent.experiments.task12_31_probabilistic_forecast_graph.run_walk_forward_validation import (  # noqa: E402
    forecast_moving_average,
    forecast_naive,
    forecast_shrunk_drift,
    _causal_conformal_scales,
)

Z_80 = 1.2815515655446004
Z_95 = 1.959963984540054


def _build_regression_candidates() -> Dict[str, Tuple[str, List[str], str, Callable[[], Any]]]:
    """
    Returns dict: name -> (scope: 'cross'|'per_company', feature_cols, target_mode, estimator_factory)
    target_mode in {'logret', 'vol_adj', 'resid_m1', 'abs_price'}
    """
    return {
        "Ridge_Base22_LogRet": (
            "cross",
            BASE_22_FEATURES,
            "logret",
            lambda: make_pipeline(StandardScaler(), Ridge(alpha=500.0, random_state=RANDOM_SEED)),
        ),
        "Ridge_Exp38_LogRet": (
            "cross",
            EXPANDED_FEATURES,
            "logret",
            lambda: make_pipeline(StandardScaler(), Ridge(alpha=500.0, random_state=RANDOM_SEED)),
        ),
        "ElasticNet_Exp38_LogRet": (
            "cross",
            EXPANDED_FEATURES,
            "logret",
            lambda: make_pipeline(StandardScaler(), ElasticNet(alpha=0.002, l1_ratio=0.3, max_iter=2000, random_state=RANDOM_SEED)),
        ),
        "Huber_Exp38_VolAdj": (
            "cross",
            EXPANDED_FEATURES,
            "vol_adj",
            lambda: make_pipeline(StandardScaler(), HuberRegressor(alpha=50.0, epsilon=1.35, max_iter=500)),
        ),
        "RandomForest_Exp38_Reg": (
            "cross",
            EXPANDED_FEATURES,
            "logret",
            lambda: RandomForestRegressor(
                n_estimators=120, max_depth=4, min_samples_leaf=80, max_features=0.4, random_state=RANDOM_SEED, n_jobs=-1
            ),
        ),
        "LightGBM_Exp38_Reg": (
            "cross",
            EXPANDED_FEATURES,
            "logret",
            lambda: LGBMRegressor(
                n_estimators=120, max_depth=3, num_leaves=7, learning_rate=0.02,
                min_child_samples=100, subsample=0.75, colsample_bytree=0.75,
                reg_alpha=5.0, reg_lambda=50.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1
            ),
        ),
        "XGBoost_Exp38_Reg": (
            "cross",
            EXPANDED_FEATURES,
            "logret",
            lambda: XGBRegressor(
                n_estimators=120, max_depth=2, learning_rate=0.02,
                min_child_weight=80, subsample=0.75, colsample_bytree=0.75,
                reg_alpha=5.0, reg_lambda=50.0, random_state=RANDOM_SEED, n_jobs=1, verbosity=0
            ),
        ),
        "LightGBM_Exp38_ResidVsM1": (
            "cross",
            EXPANDED_FEATURES,
            "resid_m1",
            lambda: LGBMRegressor(
                n_estimators=120, max_depth=3, num_leaves=7, learning_rate=0.02,
                min_child_samples=100, subsample=0.75, colsample_bytree=0.75,
                reg_alpha=5.0, reg_lambda=50.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1
            ),
        ),
        "Ridge_AbsPrice_Target": (
            "cross",
            EXPANDED_FEATURES,
            "abs_price",
            lambda: make_pipeline(StandardScaler(), Ridge(alpha=100.0, random_state=RANDOM_SEED)),
        ),
        "PerCompany_Ridge_Exp38": (
            "per_company",
            EXPANDED_FEATURES,
            "logret",
            lambda: make_pipeline(StandardScaler(), Ridge(alpha=500.0, random_state=RANDOM_SEED)),
        ),
        "PerCompany_LightGBM_Exp38": (
            "per_company",
            EXPANDED_FEATURES,
            "logret",
            lambda: LGBMRegressor(
                n_estimators=80, max_depth=3, num_leaves=7, learning_rate=0.02,
                min_child_samples=40, subsample=0.8, colsample_bytree=0.8,
                reg_alpha=2.0, reg_lambda=25.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1
            ),
        ),
    }


def _reconstruct_logret(pred_raw: float, spot: float, sig_h: float, m1_mu_daily: float, hz: int, mode: str) -> float:
    if mode == "logret":
        return float(pred_raw)
    if mode == "vol_adj":
        return float(pred_raw) * sig_h
    if mode == "resid_m1":
        # Predict residual over M1 shrunk drift cleanly
        return float(hz * m1_mu_daily + pred_raw)
    if mode == "abs_price":
        px = max(float(pred_raw), 1.0)
        return math.log(px / spot)
    raise ValueError(mode)


def _target_series(df: pd.DataFrame, hz: int, mode: str) -> np.ndarray:
    lr = df[f"target_logret_{hz}"].to_numpy(dtype=np.float64)
    if mode == "logret":
        return lr
    if mode == "vol_adj":
        sig = df["ewma_vol"].to_numpy(dtype=np.float64) * math.sqrt(hz)
        return np.clip(lr / np.maximum(sig, 1e-5), -4.0, 4.0)
    if mode == "resid_m1":
        drift_h = hz * df["m1_mu_daily"].to_numpy(dtype=np.float64)
        return lr - drift_h
    if mode == "abs_price":
        return df[f"target_close_{hz}"].to_numpy(dtype=np.float64)
    raise ValueError(mode)


def run_advanced_research() -> Dict[str, Any]:
    panel, close_lookup = build_approved_research_panel()
    folds_df = pd.read_csv(WF_PROTOCOL_CSV)
    symbols = sorted(panel["Symbol"].unique())
    candidates = _build_regression_candidates()

    all_reg_names = [
        "B0_Naive_Persistence",
        "B1_Moving_Avg_MeanRev",
        "M1_Shrunk_LogDrift_Conformal",
        *candidates.keys(),
    ]

    reg_records: List[Dict[str, Any]] = []
    dir_records: List[Dict[str, Any]] = []
    interval_records: List[Dict[str, Any]] = []
    perm_imp_rows: List[Dict[str, Any]] = []

    for _, frow in folds_df.iterrows():
        fold_name = str(frow["fold_name"])
        tr_s, tr_e = str(frow["train_start_date"]), str(frow["train_end_date"])
        va_s, va_e = str(frow["val_start_date"]), min(str(frow["val_end_date"]), MAX_ALLOWED_DEV_DATE)

        for hz in (5, 21):
            t_col = f"target_logret_{hz}"
            td_col = f"target_date_{hz}"

            # Strict horizon-aware purge ensuring zero train targets spill into validation
            base_train = panel[
                (panel["Date"] >= tr_s)
                & (panel["Date"] <= tr_e)
                & panel[td_col].notna()
                & (panel[td_col] < va_s)
                & panel[t_col].notna()
                & panel[EXPANDED_FEATURES].notna().all(axis=1)
            ].copy()
            assert base_train[td_col].max() < va_s, f"LEAKAGE DETECTED in {fold_name} h={hz}"

            u_dates = sorted(base_train["Date"].unique())
            cal_cutoff = u_dates[int(len(u_dates) * 0.78)]
            fit_sub = base_train[base_train["Date"] < cal_cutoff]
            cal_sub = base_train[(base_train["Date"] >= cal_cutoff) & (base_train[td_col] <= tr_e)]

            # Fit & calibrate every candidate model strictly on fold training split
            fitted_cross: Dict[str, Tuple[Any, List[str], str, float, float, Dict[str, Tuple[float, float]]]] = {}
            fitted_per_sym: Dict[str, Dict[str, Tuple[Any, List[str], str, float, float]]] = {}

            for cname, (scope, fcols, tmode, fn) in candidates.items():
                if scope == "cross":
                    X_fit = fit_sub[fcols].to_numpy(dtype=np.float64)
                    y_fit = _target_series(fit_sub, hz, tmode)
                    cal_mod = fn().fit(X_fit, y_fit)

                    pred_cal = cal_mod.predict(cal_sub[fcols].to_numpy(dtype=np.float64))
                    spot_cal = cal_sub["Adj_Close"].to_numpy(dtype=np.float64)
                    sig_cal = cal_sub["ewma_vol"].to_numpy(dtype=np.float64) * math.sqrt(hz)
                    mu_cal = cal_sub["m1_mu_daily"].to_numpy(dtype=np.float64)
                    act_lr_cal = cal_sub[t_col].to_numpy(dtype=np.float64)

                    pred_lr_cal = np.array([
                        _reconstruct_logret(pred_cal[i], spot_cal[i], sig_cal[i], mu_cal[i], hz, tmode)
                        for i in range(len(cal_sub))
                    ])
                    norm_res = np.abs(act_lr_cal - pred_lr_cal) / np.maximum(sig_cal, 1e-5)

                    # Pooled conformal scales
                    q80_pool = float(np.clip(np.quantile(norm_res, 0.80) / Z_80, 0.75, 1.85))
                    q95_pool = float(np.clip(np.quantile(norm_res, 0.95) / Z_95, 0.75, 2.15))

                    # Phase F: Regime-aware conformal scales (HIGH vs NORMAL vs LOW)
                    reg_scales: Dict[str, Tuple[float, float]] = {}
                    for rname in ("HIGH", "NORMAL", "LOW"):
                        rmask = (cal_sub["vol_regime_3"] == rname).to_numpy()
                        if int(rmask.sum()) >= 25:
                            r_res = norm_res[rmask]
                            r80 = float(np.clip(np.quantile(r_res, 0.80) / Z_80, 0.75, 2.00))
                            r95 = float(np.clip(np.quantile(r_res, 0.95) / Z_95, 0.75, 2.25))
                            reg_scales[rname] = (r80, r95)
                        else:
                            reg_scales[rname] = (q80_pool, q95_pool)

                    full_mod = fn().fit(
                        base_train[fcols].to_numpy(dtype=np.float64),
                        _target_series(base_train, hz, tmode),
                    )
                    fitted_cross[cname] = (full_mod, fcols, tmode, q80_pool, q95_pool, reg_scales)
                else:
                    fitted_per_sym[cname] = {}
                    for sym in symbols:
                        s_tr = base_train[base_train["Symbol"] == sym]
                        s_fit = fit_sub[fit_sub["Symbol"] == sym]
                        s_cal = cal_sub[cal_sub["Symbol"] == sym]
                        cmod = fn().fit(s_fit[fcols].to_numpy(float), _target_series(s_fit, hz, tmode))
                        pred_c = cmod.predict(s_cal[fcols].to_numpy(float))
                        sig_c = s_cal["ewma_vol"].to_numpy(float) * math.sqrt(hz)
                        norm_r = np.abs(s_cal[t_col].to_numpy(float) - pred_c) / np.maximum(sig_c, 1e-5)
                        q80_s = float(np.clip(np.quantile(norm_r, 0.80) / Z_80, 0.75, 1.85)) if len(norm_r) >= 10 else 1.0
                        q95_s = float(np.clip(np.quantile(norm_r, 0.95) / Z_95, 0.75, 2.15)) if len(norm_r) >= 10 else 1.0
                        fmod = fn().fit(s_tr[fcols].to_numpy(float), _target_series(s_tr, hz, tmode))
                        fitted_per_sym[cname][sym] = (fmod, fcols, tmode, q80_s, q95_s)

            # Separate Target T5: Direction Classification baselines & candidates (no price fabrication!)
            d_col = f"target_dir_{hz}"
            X_cls_tr = base_train[EXPANDED_FEATURES].to_numpy(float)
            y_cls_tr = base_train[d_col].to_numpy(int)
            cls_lr = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=500, random_state=RANDOM_SEED)).fit(X_cls_tr, y_cls_tr)
            cls_lgb = LGBMClassifier(
                n_estimators=100, max_depth=3, num_leaves=7, learning_rate=0.02,
                min_child_samples=100, reg_lambda=50.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1
            ).fit(X_cls_tr, y_cls_tr)

            # Collect validation origins
            val_rows_eval: List[pd.Series] = []
            for sym in symbols:
                ds, cs = close_lookup[sym]
                sp = panel[panel["Symbol"] == sym].set_index("Date")
                vi = [i for i, d in enumerate(ds) if va_s <= d <= va_e]
                if not vi:
                    continue
                for oi in range(vi[0], vi[-1] - hz + 1, hz):
                    if oi < 252 or ds[oi + hz] > va_e:
                        continue
                    od = ds[oi]
                    prow = sp.loc[od]
                    val_rows_eval.append(prow)
                    hc = cs[: oi + 1]
                    spot = float(cs[oi])
                    act = float(cs[oi + hz])
                    sig_h = float(prow["ewma_vol"]) * math.sqrt(hz)
                    m1_mu = float(prow["m1_mu_daily"])
                    vreg = str(prow["vol_regime_3"])
                    treg = str(prow["trend_regime_3"])

                    # Direction classification eval
                    x_exp = prow[EXPANDED_FEATURES].to_numpy(float).reshape(1, -1)
                    y_dir_act = int(prow[d_col])
                    dir_records.append({
                        "horizon": hz, "fold": fold_name, "symbol": sym, "actual": y_dir_act,
                        "prob_logistic": float(cls_lr.predict_proba(x_exp)[0, 1]),
                        "prob_lgbm": float(cls_lgb.predict_proba(x_exp)[0, 1]),
                        "prob_m1": 1.0 if m1_mu >= 0 else 0.0,
                    })

                    # Statistical baselines
                    b0_pts, b0_l80, b0_u80, b0_l95, b0_u95 = forecast_naive(hc, hz)
                    b1_pts, b1_l80, b1_u80, b1_l95, b1_u95 = forecast_moving_average(hc, hz)
                    s80, s95 = _causal_conformal_scales(hc, hz, lambda s, z: forecast_shrunk_drift(s, z, 0.25, 1.0, 1.0))
                    m1_pts, m1_l80, m1_u80, m1_l95, m1_u95 = forecast_shrunk_drift(hc, hz, 0.25, s80, s95)

                    for bname, pts, l80, u80, l95, u95 in (
                        ("B0_Naive_Persistence", b0_pts, b0_l80, b0_u80, b0_l95, b0_u95),
                        ("B1_Moving_Avg_MeanRev", b1_pts, b1_l80, b1_u80, b1_l95, b1_u95),
                        ("M1_Shrunk_LogDrift_Conformal", m1_pts, m1_l80, m1_u80, m1_l95, m1_u95),
                    ):
                        ph = float(pts[-1])
                        reg_records.append({
                            "horizon": hz, "fold": fold_name, "symbol": sym, "vol_regime": vreg, "trend_regime": treg,
                            "method": bname, "spot": spot, "pred": ph, "actual": act,
                            "ae": abs(act - ph), "se": (act - ph) ** 2,
                            "dir_ok": float((ph - spot) * (act - spot) > 0 or (ph == spot and act == spot)),
                            "in80": float(float(l80[-1]) <= act <= float(u80[-1])),
                            "in95": float(float(l95[-1]) <= act <= float(u95[-1])),
                            "w80_pct": (float(u80[-1]) - float(l80[-1])) / spot,
                            "w95_pct": (float(u95[-1]) - float(l95[-1])) / spot,
                        })

                    # Cross-company ML models (+ Phase F interval comparison on LightGBM_Exp38_Reg)
                    for cname, (mod, fcols, tmode, q80, q95, rscales) in fitted_cross.items():
                        xc = prow[fcols].to_numpy(float).reshape(1, -1)
                        plr = _reconstruct_logret(float(mod.predict(xc)[0]), spot, sig_h, m1_mu, hz, tmode)
                        c_log = math.log(spot) + plr
                        ph = math.exp(c_log)
                        l80 = math.exp(c_log - Z_80 * q80 * sig_h)
                        u80 = math.exp(c_log + Z_80 * q80 * sig_h)
                        eff95 = max(Z_95 * q95, Z_80 * q80)
                        l95 = math.exp(c_log - eff95 * sig_h)
                        u95 = math.exp(c_log + eff95 * sig_h)

                        reg_records.append({
                            "horizon": hz, "fold": fold_name, "symbol": sym, "vol_regime": vreg, "trend_regime": treg,
                            "method": cname, "spot": spot, "pred": ph, "actual": act,
                            "ae": abs(act - ph), "se": (act - ph) ** 2,
                            "dir_ok": float((ph - spot) * (act - spot) > 0),
                            "in80": float(l80 <= act <= u80),
                            "in95": float(l95 <= act <= u95),
                            "w80_pct": (u80 - l80) / spot,
                            "w95_pct": (u95 - l95) / spot,
                        })

                        if cname == "LightGBM_Exp38_Reg":
                            # Compare I1 Gaussian EWMA vs I2 Pooled Conformal vs I3 Regime-Aware Conformal
                            rq80, rq95 = rscales.get(vreg, (q80, q95))
                            for iname, m80, m95 in (
                                ("I1_Gaussian_EWMA", 1.0, 1.0),
                                ("I2_Pooled_Conformal", q80, q95),
                                ("I3_Regime_Conformal", rq80, rq95),
                            ):
                                il80 = math.exp(c_log - Z_80 * m80 * sig_h)
                                iu80 = math.exp(c_log + Z_80 * m80 * sig_h)
                                ieff95 = max(Z_95 * m95, Z_80 * m80)
                                il95 = math.exp(c_log - ieff95 * sig_h)
                                iu95 = math.exp(c_log + ieff95 * sig_h)
                                interval_records.append({
                                    "horizon": hz, "fold": fold_name, "symbol": sym, "vol_regime": vreg,
                                    "interval_method": iname,
                                    "in80": float(il80 <= act <= iu80),
                                    "in95": float(il95 <= act <= iu95),
                                    "w80_pct": (iu80 - il80) / spot,
                                    "w95_pct": (iu95 - il95) / spot,
                                })

                    # Per-Company ML models
                    for cname, sym_map in fitted_per_sym.items():
                        mod, fcols, tmode, q80, q95 = sym_map[sym]
                        xs = prow[fcols].to_numpy(float).reshape(1, -1)
                        plr = _reconstruct_logret(float(mod.predict(xs)[0]), spot, sig_h, m1_mu, hz, tmode)
                        c_log = math.log(spot) + plr
                        ph = math.exp(c_log)
                        l80 = math.exp(c_log - Z_80 * q80 * sig_h)
                        u80 = math.exp(c_log + Z_80 * q80 * sig_h)
                        eff95 = max(Z_95 * q95, Z_80 * q80)
                        l95 = math.exp(c_log - eff95 * sig_h)
                        u95 = math.exp(c_log + eff95 * sig_h)
                        reg_records.append({
                            "horizon": hz, "fold": fold_name, "symbol": sym, "vol_regime": vreg, "trend_regime": treg,
                            "method": cname, "spot": spot, "pred": ph, "actual": act,
                            "ae": abs(act - ph), "se": (act - ph) ** 2,
                            "dir_ok": float((ph - spot) * (act - spot) > 0),
                            "in80": float(l80 <= act <= u80),
                            "in95": float(l95 <= act <= u95),
                            "w80_pct": (u80 - l80) / spot,
                            "w95_pct": (u95 - l95) / spot,
                        })

            # Measure OOS Permutation Feature Importance on Official VAL (WF-Fold 3) & Fold 1-2 cleanly
            val_df = pd.DataFrame(val_rows_eval)
            lgb_mod = fitted_cross["LightGBM_Exp38_Reg"][0]
            X_perm = val_df[EXPANDED_FEATURES].to_numpy(float)
            y_perm = val_df[t_col].to_numpy(float)
            p_res = permutation_importance(lgb_mod, X_perm, y_perm, n_repeats=8, random_state=RANDOM_SEED, scoring="neg_mean_absolute_error")
            gain_imps = lgb_mod.feature_importances_
            for idx_f, fname in enumerate(EXPANDED_FEATURES):
                perm_imp_rows.append({
                    "horizon": hz, "fold": fold_name, "feature": fname,
                    "is_expanded": fname not in BASE_22_FEATURES,
                    "lgbm_split_gain_count": int(gain_imps[idx_f]),
                    "oos_perm_mae_delta": round(float(p_res.importances_mean[idx_f]), 6),
                    "oos_perm_std": round(float(p_res.importances_std[idx_f]), 6),
                })

    rdf = pd.DataFrame(reg_records)
    ddf = pd.DataFrame(dir_records)
    idf = pd.DataFrame(interval_records)
    fidf = pd.DataFrame(perm_imp_rows)

    # 1. Pooled Model Comparison + Promotion Gate Audit
    comp_rows = []
    for hz in (5, 21):
        sub_h = rdf[rdf["horizon"] == hz]
        b0_mae = float(sub_h[sub_h["method"] == "B0_Naive_Persistence"]["ae"].mean())
        m1_mae = float(sub_h[sub_h["method"] == "M1_Shrunk_LogDrift_Conformal"]["ae"].mean())
        m1_rmse = math.sqrt(float(sub_h[sub_h["method"] == "M1_Shrunk_LogDrift_Conformal"]["se"].mean()))
        b0_by_sym = sub_h[sub_h["method"] == "B0_Naive_Persistence"].groupby("symbol")["ae"].mean().to_dict()

        for mname in all_reg_names:
            sub = sub_h[sub_h["method"] == mname]
            mae = float(sub["ae"].mean())
            rmse = math.sqrt(float(sub["se"].mean()))
            mase = mae / b0_mae
            cov80 = float(sub["in80"].mean()) * 100.0
            cov95 = float(sub["in95"].mean()) * 100.0
            folds_ok = 0
            f3_mase = None
            for fn in sub["fold"].unique():
                fm = float(sub[sub["fold"] == fn]["ae"].mean())
                fb0 = float(sub_h[(sub_h["method"] == "B0_Naive_Persistence") & (sub_h["fold"] == fn)]["ae"].mean())
                if fm < fb0:
                    folds_ok += 1
                if "Fold 3" in fn:
                    f3_mase = fm / fb0
            msym = sub.groupby("symbol")["ae"].mean().to_dict()
            sym_wins = sum(1 for s in symbols if msym[s] < b0_by_sym[s])
            is_ml = mname in candidates
            passed = bool(
                is_ml and mae < min(b0_mae, m1_mae) and rmse <= m1_rmse * 1.005
                and folds_ok >= 2 and (f3_mase is not None and f3_mase < 1.0)
                and sym_wins >= 6 and 72.0 <= cov80 <= 88.0 and cov95 >= 90.0
            )
            comp_rows.append({
                "horizon": hz, "method": mname, "N": len(sub),
                "MAE": round(mae, 4), "RMSE": round(rmse, 4), "MASE": round(mase, 4),
                "DirAcc_Pct": round(float(sub["dir_ok"].mean()) * 100.0, 2),
                "PICP_80_Pct": round(cov80, 2), "PICP_95_Pct": round(cov95, 2),
                "W80_Pct": round(float(sub["w80_pct"].mean()) * 100.0, 2),
                "W95_Pct": round(float(sub["w95_pct"].mean()) * 100.0, 2),
                "Folds_Beat_B0": f"{folds_ok}/3", "Fold3_MASE": round(f3_mase, 4) if f3_mase else None,
                "Stocks_Beat_B0": f"{sym_wins}/10", "Gate_Passed": passed,
            })
    comp_df = pd.DataFrame(comp_rows)
    comp_df.to_csv(EXP_DIR / "model_comparison.csv", index=False)

    # 2. Target Design Comparison CSV (including separate Direction Classifier evaluation)
    t_rows = []
    for hz in (5, 21):
        sub_d = ddf[ddf["horizon"] == hz]
        for cname, pcol in (("M1_DriftSign", "prob_m1"), ("DirClass_Logistic", "prob_logistic"), ("DirClass_LightGBM", "prob_lgbm")):
            y_true = sub_d["actual"].to_numpy(int)
            y_prob = np.clip(sub_d[pcol].to_numpy(float), 1e-6, 1.0 - 1e-6)
            y_hat = (y_prob >= 0.5).astype(int)
            t_rows.append({
                "horizon": hz, "task_type": "Direction_Classification", "model": cname,
                "Balanced_Acc": round(float(balanced_accuracy_score(y_true, y_hat)), 4),
                "ROC_AUC": round(float(roc_auc_score(y_true, y_prob)), 4),
                "LogLoss": round(float(log_loss(y_true, y_prob)), 4),
            })
    t_dir_df = pd.DataFrame(t_rows)
    t_dir_df.to_csv(EXP_DIR / "direction_classification_metrics.csv", index=False)

    # 3. Phase F Interval Calibration Summary
    int_sum = (
        idf.groupby(["horizon", "interval_method", "vol_regime"])[["in80", "in95", "w80_pct", "w95_pct"]]
        .mean()
        .reset_index()
    )
    int_sum["PICP_80_Pct"] = (int_sum["in80"] * 100.0).round(2)
    int_sum["PICP_95_Pct"] = (int_sum["in95"] * 100.0).round(2)
    int_sum["W80_Pct"] = (int_sum["w80_pct"] * 100.0).round(2)
    int_sum["W95_Pct"] = (int_sum["w95_pct"] * 100.0).round(2)
    int_sum.drop(columns=["in80", "in95", "w80_pct", "w95_pct"]).to_csv(EXP_DIR / "interval_comparison.csv", index=False)

    # 4. Feature Importance Summary (averaged across 3 folds)
    fi_sum = (
        fidf.groupby(["horizon", "feature", "is_expanded"])[["lgbm_split_gain_count", "oos_perm_mae_delta"]]
        .mean()
        .reset_index()
        .sort_values(["horizon", "oos_perm_mae_delta"], ascending=[True, False])
    )
    fi_sum.to_csv(EXP_DIR / "feature_importance.csv", index=False)

    # 5. Fold-by-fold & Per-Company CSVs
    fold_rows = []
    for hz in (5, 21):
        for fn in folds_df["fold_name"].astype(str).tolist():
            sb0 = rdf[(rdf["horizon"] == hz) & (rdf["fold"] == fn) & (rdf["method"] == "B0_Naive_Persistence")]["ae"].mean()
            for mn in all_reg_names:
                sub = rdf[(rdf["horizon"] == hz) & (rdf["fold"] == fn) & (rdf["method"] == mn)]
                fold_rows.append({
                    "horizon": hz, "fold": fn, "method": mn, "N": len(sub),
                    "MAE": round(float(sub["ae"].mean()), 4),
                    "RMSE": round(math.sqrt(float(sub["se"].mean())), 4),
                    "MASE": round(float(sub["ae"].mean() / sb0), 4),
                })
    pd.DataFrame(fold_rows).to_csv(EXP_DIR / "walk_forward_by_fold_advanced.csv", index=False)

    pcomp_rows = []
    for hz in (5, 21):
        for sym in symbols:
            sb0 = rdf[(rdf["horizon"] == hz) & (rdf["symbol"] == sym) & (rdf["method"] == "B0_Naive_Persistence")]["ae"].mean()
            for mn in all_reg_names:
                sub = rdf[(rdf["horizon"] == hz) & (rdf["symbol"] == sym) & (rdf["method"] == mn)]
                pcomp_rows.append({
                    "horizon": hz, "symbol": sym, "method": mn,
                    "MAE": round(float(sub["ae"].mean()), 4),
                    "MASE": round(float(sub["ae"].mean() / sb0), 4),
                })
    pd.DataFrame(pcomp_rows).to_csv(EXP_DIR / "per_company_advanced.csv", index=False)

    print("=== TASK 12.36 ADVANCED ML COMPARISON (Date <= 2022-06-24) ===")
    print(comp_df.to_string(index=False))
    print("\n=== SEPARATE DIRECTION CLASSIFICATION BENCHMARK ===")
    print(t_dir_df.to_string(index=False))
    print("\n=== INTERVAL CALIBRATION COMPARISON (POOLED ACROSS VOL REGIMES) ===")
    print(idf.groupby(["horizon", "interval_method"])[["in80", "in95", "w80_pct", "w95_pct"]].mean().round(4).to_string())
    return {"comparison": comp_df, "direction": t_dir_df, "intervals": int_sum, "feature_importance": fi_sum}


if __name__ == "__main__":
    run_advanced_research()
