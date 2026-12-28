"""
run_risk_model_suite.py
=======================
Task 15.3 — Risk Analysis Agent Model Training, Comparison, Calibration & Validation.

Trains, calibrates, backtests, and promotion-gates multiple model families across:
  A. Future Volatility Forecasting (5d and 21d):
     EWMA_30 baseline, HAR_RV_Ridge, GJR-GARCH(1,1)-t, LightGBM Gamma, Inner-CV Ensemble
  B. Downside Probability Prediction (5d loss>=5%, 21d loss>=5%, 21d loss>=10%, 21d max_dd>=10%):
     Historical Base-Rate & EWMA Normal baselines, Logistic Regression, Random Forest,
     LightGBM Binary (+ validation-free inner-chronological Platt & Isotonic calibration)
  C. Tail-Risk Estimation (5% & 10% VaR and CVaR at 5d & 21d):
     Historical Simulation (252d), Cornish-Fisher, GJR-GARCH-t + EVT GPD,
     LightGBM Quantile Regression, Conformalized Quantile Regression (CQR)
  D. Future 21d Max Drawdown Severity:
     Historical Drawdown Simulation (252d), LightGBM Quantile Regression, CQR Drawdown

Strict Safeguards:
  - Seed 42 everywhere; single-threaded LightGBM/BLAS to avoid OpenMP conflicts.
  - Exact Task 15.2 WF-Fold 1..3 dates and horizon-aware purging (target_date < val_start).
  - Zero access to TEST or PURGE_2; Date <= 2022-06-24 verified on load.
  - All scalers, imputers, GARCH fits, calibrators, ensemble weights, and CQR offsets
    fitted strictly within training / pre-purge inner-calibration chronology.
"""

from __future__ import annotations

import os

os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from typing import Any, Dict, List, Tuple

import joblib
from lightgbm import LGBMClassifier, LGBMRegressor
import numpy as np
import pandas as pd
from scipy.stats import norm
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.isotonic import IsotonicRegression
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

RISK_DIR = Path(__file__).resolve().parent
BACKEND_DIR = RISK_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.risk_agent.config import (  # noqa: E402
    HORIZONS,
    MAX_ALLOWED_DEV_DATE,
    PROCESSED_DATA_DIR,
    RANDOM_SEED,
    REPORTS_DIR,
    TRADING_DAYS_PER_YEAR,
    WF_FOLDS,
)
from ml.risk_agent.data_loader import assert_dev_cutoff_and_partition  # noqa: E402
from ml.risk_agent.garch_and_tail_estimators import (  # noqa: E402
    compute_rolling_histsim_and_cf,
    fit_fold_gjr_t_and_evt,
)
from ml.risk_agent.historical_risk_features import HISTORICAL_RISK_FEATURE_COLUMNS  # noqa: E402
from ml.risk_agent.risk_models_metrics import (  # noqa: E402
    evaluate_probability_metrics,
    evaluate_tail_var_cvar,
    evaluate_volatility_metrics,
    pinball_loss,
)

ARTIFACTS_DIR = RISK_DIR / "artifacts"
MARCH_2020_START = "2020-02-20"
MARCH_2020_END = "2020-04-30"

BASE_CAUSAL_FEATURES: List[str] = HISTORICAL_RISK_FEATURE_COLUMNS + [
    "rbi_repo_rate",
    "rbi_crr",
    "gsec_weighted_avg_yield_pct",
    "inr_usd_rate",
    "inr_usd_period_chg_pct",
]

HAR_RV_COLS: List[str] = [
    "rv_20d_ann",
    "rv_60d_ann",
    "rv_252d_ann",
    "ewma_30_ann",
    "downside_semivol_20d_ann",
    "vix_level",
    "nifty_rv_20d_ann",
    "sector_rv_20d_ann",
]

DOWNSIDE_PROB_SPECS = [
    {"target_id": "loss_ge_5pct_h5", "horizon": 5, "col": "target_loss_ge_5pct_h5", "thresh_ret": -0.05},
    {"target_id": "loss_ge_5pct_h21", "horizon": 21, "col": "target_loss_ge_5pct_h21", "thresh_ret": -0.05},
    {"target_id": "loss_ge_10pct_h21", "horizon": 21, "col": "target_loss_ge_10pct_h21", "thresh_ret": -0.10},
    {"target_id": "dd_ge_10pct_h21", "horizon": 21, "col": "target_dd_ge_10pct_h21", "thresh_ret": -0.10},
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _assign_vol_regime(rv20: np.ndarray, rv60: np.ndarray) -> np.ndarray:
    ratio = np.where(np.isfinite(rv20) & np.isfinite(rv60) & (rv60 > 1e-8), rv20 / rv60, np.nan)
    out = np.full(len(ratio), "NORMAL", dtype=object)
    out[ratio >= 1.25] = "HIGH"
    out[ratio <= 0.80] = "LOW"
    return out


def _inner_chronological_split(
    train_df: pd.DataFrame,
    target_date_col: str,
    inner_frac: float = 0.20,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Split a purged training DataFrame chronologically into (inner_fit_mask, inner_cal_mask)
    with target-date purging across the boundary so inner calibration never overlaps fitting.
    """
    uniq_dates = sorted(train_df["Date"].unique())
    split_idx = max(1, int(len(uniq_dates) * (1.0 - inner_frac)))
    cal_start = uniq_dates[split_idx]
    tdates = train_df[target_date_col].fillna("9999-99-99").astype(str).to_numpy()
    odates = train_df["Date"].fillna("9999-99-99").astype(str).to_numpy()
    fit_mask = (odates < cal_start) & (tdates < cal_start)
    cal_mask = odates >= cal_start
    return fit_mask, cal_mask


def _clip_probs(p: np.ndarray) -> np.ndarray:
    return np.clip(np.asarray(p, dtype=np.float64), 1e-5, 1.0 - 1e-5)


def _fit_platt_and_isotonic(
    p_cal: np.ndarray,
    y_cal: np.ndarray,
    p_eval: np.ndarray,
) -> Tuple[np.ndarray, np.ndarray, Dict[str, Any]]:
    eps = 1e-5
    pc = np.clip(p_cal, eps, 1.0 - eps)
    pe = np.clip(p_eval, eps, 1.0 - eps)
    logits_c = np.log(pc / (1.0 - pc)).reshape(-1, 1)
    logits_e = np.log(pe / (1.0 - pe)).reshape(-1, 1)

    if len(np.unique(y_cal)) < 2 or len(y_cal) < 50:
        return pe.copy(), pe.copy(), {"platt": None, "isotonic": None}

    platt = LogisticRegression(C=1.0, max_iter=500, random_state=RANDOM_SEED)
    platt.fit(logits_c, y_cal)
    p_platt = _clip_probs(platt.predict_proba(logits_e)[:, 1])

    iso = IsotonicRegression(out_of_bounds="clip", y_min=1e-4, y_max=1.0 - 1e-4)
    iso.fit(pc, y_cal)
    p_iso = _clip_probs(iso.transform(pe))
    return p_platt, p_iso, {"platt": platt, "isotonic": iso}


def _compute_hist_dd_baseline(
    dd_target: np.ndarray,
    horizon: int,
    alphas: Tuple[float, ...] = (0.05, 0.10, 0.50, 0.90),
    lookback: int = 252,
) -> Dict[str, np.ndarray]:
    """Strictly causal 252d rolling quantiles of completed historical h-day max drawdowns."""
    n = len(dd_target)
    out = {f"q_{int(round(a * 100)):02d}": np.full(n, np.nan, dtype=np.float64) for a in alphas}
    for t in range(horizon + 60, n):
        end_excl = t - horizon + 1
        start_incl = max(0, end_excl - lookback)
        hist_vals = dd_target[start_incl:end_excl]
        valid = hist_vals[np.isfinite(hist_vals)]
        if len(valid) >= 60:
            for a in alphas:
                out[f"q_{int(round(a * 100)):02d}"][t] = float(np.quantile(valid, a))
    return out


def _estimate_cvar_from_quantile_ensemble(
    q_alphas: Dict[float, np.ndarray],
    alpha: float,
    garch_cvar_fallback: np.ndarray,
) -> np.ndarray:
    """
    Estimate Expected Shortfall CVaR_alpha below predicted VaR_alpha using
    lower quantile average over sub-alpha levels (e.g. mean of q_01, q_025, q_05
    or weighted lower-tail integral), anchored smoothly with causal GJR-EVT tail ratio
    never exceeding VaR_alpha.
    """
    if alpha <= 0.051:
        sub = 0.5 * q_alphas[0.01] + 0.5 * q_alphas[0.025]
        return np.minimum(sub, q_alphas[0.05])
    # For 10% CVaR, average over q_01, q_025, q_05, q_10
    sub = 0.25 * q_alphas[0.01] + 0.25 * q_alphas[0.025] + 0.25 * q_alphas[0.05] + 0.25 * q_alphas[0.10]
    return np.minimum(np.minimum(sub, garch_cvar_fallback), q_alphas[0.10])


def main() -> None:
    t0_all = time.time()
    np.random.seed(RANDOM_SEED)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 76)
    print("TASK 15.3 — RISK ANALYSIS AGENT TRAINING, COMPARISON & VALIDATION SUITE")
    print("=" * 76)

    feat_path = PROCESSED_DATA_DIR / "nse_risk_features_dev.csv"
    targ_path = PROCESSED_DATA_DIR / "nse_risk_targets_dev.csv"
    folds_path = REPORTS_DIR / "chronological_fold_definitions.csv"

    feat_df = pd.read_csv(feat_path, low_memory=False)
    targ_df = pd.read_csv(targ_path, low_memory=False)
    _ = pd.read_csv(folds_path)

    assert_dev_cutoff_and_partition(feat_df, "nse_risk_features_dev.csv")
    assert_dev_cutoff_and_partition(targ_df, "nse_risk_targets_dev.csv")

    target_cols = [c for c in targ_df.columns if c not in ("Symbol", "Date", "split_partition")]
    df = feat_df.merge(targ_df[["Symbol", "Date"] + target_cols], on=["Symbol", "Date"], how="inner")
    df = df.sort_values(["Symbol", "Date"]).reset_index(drop=True)
    assert df["Date"].max() <= MAX_ALLOWED_DEV_DATE
    df["vol_regime"] = _assign_vol_regime(
        df["rv_20d_ann"].to_numpy(dtype=np.float64),
        df["rv_60d_ann"].to_numpy(dtype=np.float64),
    )

    print(f"[Load] Merged dev dataset shape={df.shape}, max_date={df['Date'].max()}")

    # Precompute causal rolling HistSim, Cornish-Fisher & DD baselines per symbol once
    print("[Prep] Precomputing causal Historical Simulation & Cornish-Fisher baselines...")
    for h in HORIZONS:
        for alpha_tag, alpha_val in (("05", 0.05), ("10", 0.10)):
            df[f"hs_var{alpha_tag}_h{h}"] = np.nan
            df[f"hs_cvar{alpha_tag}_h{h}"] = np.nan
            df[f"cf_var{alpha_tag}_h{h}"] = np.nan
            df[f"cf_cvar{alpha_tag}_h{h}"] = np.nan
            df[f"ewma_prob_loss{alpha_tag}_h{h}"] = np.nan
        if h == 21:
            for qtag in ("q_05", "q_10", "q_50", "q_90"):
                df[f"hs_dd_{qtag}_h21"] = np.nan

    for sym, grp in df.groupby("Symbol", sort=False):
        idx = grp.index.to_numpy()
        daily_r = grp["log_ret_1d"].to_numpy(dtype=np.float64)
        ewma_ann = grp["ewma_30_ann"].to_numpy(dtype=np.float64)
        for h in HORIZONS:
            t_cum = grp[f"target_cum_logret_h{h}"].to_numpy(dtype=np.float64)
            sig_h = (ewma_ann / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(h)
            for alpha_tag, alpha_val, thresh in (("05", 0.05, -0.05), ("10", 0.10, -0.10)):
                res = compute_rolling_histsim_and_cf(t_cum, ewma_ann, daily_r, horizon=h, alpha=alpha_val)
                df.loc[idx, f"hs_var{alpha_tag}_h{h}"] = res["hs_var"]
                df.loc[idx, f"hs_cvar{alpha_tag}_h{h}"] = res["hs_cvar"]
                df.loc[idx, f"cf_var{alpha_tag}_h{h}"] = res["cf_var"]
                df.loc[idx, f"cf_cvar{alpha_tag}_h{h}"] = res["cf_cvar"]
                # Analytical zero-drift EWMA normal tail probability P(cum_logret <= ln(1+thresh))
                log_thr = math.log(1.0 + thresh)
                df.loc[idx, f"ewma_prob_loss{alpha_tag}_h{h}"] = np.where(
                    np.isfinite(sig_h) & (sig_h > 1e-6),
                    norm.cdf(log_thr / sig_h),
                    np.nan,
                )
            if h == 21:
                t_dd = grp["target_max_drawdown_h21"].to_numpy(dtype=np.float64)
                dd_res = _compute_hist_dd_baseline(t_dd, horizon=21)
                for qtag, arr in dd_res.items():
                    df.loc[idx, f"hs_dd_{qtag}_h21"] = arr

    # Storage tables across all 4 workstreams
    vol_fold_rows: List[Dict[str, Any]] = []
    vol_regime_rows: List[Dict[str, Any]] = []
    prob_fold_rows: List[Dict[str, Any]] = []
    prob_regime_rows: List[Dict[str, Any]] = []
    tail_fold_rows: List[Dict[str, Any]] = []
    tail_regime_rows: List[Dict[str, Any]] = []
    dd_fold_rows: List[Dict[str, Any]] = []
    dd_regime_rows: List[Dict[str, Any]] = []

    # Out-of-fold predictions stored cleanly for pooled evaluation
    oof_vol: Dict[int, List[pd.DataFrame]] = {5: [], 21: []}
    oof_prob: Dict[str, List[pd.DataFrame]] = {s["target_id"]: [] for s in DOWNSIDE_PROB_SPECS}
    oof_tail: Dict[Tuple[int, float], List[pd.DataFrame]] = {(5, 0.05): [], (5, 0.10): [], (21, 0.05): [], (21, 0.10): []}
    oof_dd: List[pd.DataFrame] = []

    # =========================================================================
    # WALK-FORWARD LOOP (STRICTLY CHRONOLOGICAL + HORIZON PURGED)
    # =========================================================================
    for fold_spec in WF_FOLDS:
        fold_name = fold_spec["fold"]
        t_start = fold_spec["train_start"]
        v_start = fold_spec["val_start"]
        v_end = fold_spec["val_end"]
        print(f"\n--- Running {fold_name} (val: {v_start} .. {v_end}) ---")

        for h in HORIZONS:
            t_rv_col = f"target_rv_ann_h{h}"
            t_cum_col = f"target_cum_logret_h{h}"
            t_date_col = f"target_date_h{h}"

            # 1. Fit causal GJR-GARCH(1,1)-t & EVT GPD strictly on Date < v_start
            gjr_vol_ann, evt_bundle = fit_fold_gjr_t_and_evt(df, val_start_date_str=v_start, horizon=h)
            df[f"_fold_gjr_vol_h{h}"] = gjr_vol_ann
            df[f"_fold_log_gjr_vol_h{h}"] = np.log(np.maximum(gjr_vol_ann, 1e-4))
            evt_mult_fn = evt_bundle["multipliers"]

            feats_with_gjr = BASE_CAUSAL_FEATURES + [f"_fold_log_gjr_vol_h{h}"]

            valid_mask = (
                df[t_rv_col].notna()
                & df[t_cum_col].notna()
                & df[t_date_col].notna()
                & df["ewma_30_ann"].notna()
                & df["rv_60d_ann"].notna()
            )
            tr_mask = (
                valid_mask
                & (df["Date"] >= t_start)
                & (df["Date"] < v_start)
                & (df[t_date_col].fillna("9999-99-99").astype(str) < v_start)
            )
            va_mask = (
                valid_mask
                & (df["Date"] >= v_start)
                & (df["Date"] <= v_end)
                & (df[t_date_col].fillna("9999-99-99").astype(str) <= MAX_ALLOWED_DEV_DATE)
            )

            tr_df = df.loc[tr_mask].copy().reset_index(drop=True)
            va_df = df.loc[va_mask].copy().reset_index(drop=True)
            assert tr_df[t_date_col].astype(str).max() < v_start
            assert va_df[t_date_col].astype(str).max() <= MAX_ALLOWED_DEV_DATE

            fit_m, cal_m = _inner_chronological_split(tr_df, target_date_col=t_date_col, inner_frac=0.20)
            fit_df = tr_df.loc[fit_m].reset_index(drop=True)
            cal_df = tr_df.loc[cal_m].reset_index(drop=True)

            # -----------------------------------------------------------------
            # A. FUTURE VOLATILITY FORECASTING (5d & 21d)
            # -----------------------------------------------------------------
            y_tr_var = np.maximum(tr_df[t_rv_col].to_numpy(dtype=np.float64), 1e-4) ** 2
            y_fit_var = np.maximum(fit_df[t_rv_col].to_numpy(dtype=np.float64), 1e-4) ** 2
            y_cal_rv = cal_df[t_rv_col].to_numpy(dtype=np.float64)
            y_va_rv = va_df[t_rv_col].to_numpy(dtype=np.float64)

            ewma_va = va_df["ewma_30_ann"].to_numpy(dtype=np.float64)
            ewma_mae_va = float(np.mean(np.abs((y_va_rv - ewma_va) * 100.0)))
            t60_va = va_df["rv_60d_ann"].to_numpy(dtype=np.float64)
            gjr_va = va_df[f"_fold_gjr_vol_h{h}"].to_numpy(dtype=np.float64)

            # HAR-RV Ridge on log(RV) with training Duan bias correction
            y_tr_logvol = np.log(np.maximum(tr_df[t_rv_col].to_numpy(dtype=np.float64), 1e-4))
            har_pipe = Pipeline([
                ("imp", SimpleImputer(strategy="median")),
                ("sc", StandardScaler()),
                ("reg", Ridge(alpha=10.0, random_state=RANDOM_SEED)),
            ])
            har_pipe.fit(tr_df[HAR_RV_COLS], y_tr_logvol)
            duan_har = float(np.clip(np.mean(np.exp(y_tr_logvol - har_pipe.predict(tr_df[HAR_RV_COLS]))), 0.90, 1.35))
            har_va = np.clip(np.exp(har_pipe.predict(va_df[HAR_RV_COLS])) * duan_har, 0.03, 2.50)

            # LightGBM Gamma regression (fit on fit_df for inner-CV blend, AND on full tr_df for pure OOF)
            imp_vol = SimpleImputer(strategy="median")
            X_fit_vol = imp_vol.fit_transform(fit_df[feats_with_gjr])
            X_cal_vol = imp_vol.transform(cal_df[feats_with_gjr])
            lgbm_gamma_inner = LGBMRegressor(
                objective="gamma",
                n_estimators=220,
                learning_rate=0.04,
                num_leaves=31,
                max_depth=5,
                min_child_samples=60,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=5.0,
                random_state=RANDOM_SEED,
                n_jobs=1,
                verbose=-1,
            )
            lgbm_gamma_inner.fit(X_fit_vol, y_fit_var)
            lgbm_cal_rv = np.sqrt(np.clip(lgbm_gamma_inner.predict(X_cal_vol), 1e-5, 6.25))
            gjr_cal_rv = cal_df[f"_fold_gjr_vol_h{h}"].to_numpy(dtype=np.float64)

            # Select optimal inner-CV QLIKE convex blend between GJR-GARCH-t & LGBM Gamma
            best_w = 0.5
            best_ql = float("inf")
            for w_cand in np.linspace(0.0, 1.0, 21):
                mix = np.sqrt(np.maximum(w_cand * (lgbm_cal_rv**2) + (1.0 - w_cand) * (gjr_cal_rv**2), 1e-8))
                m_ql = evaluate_volatility_metrics(y_cal_rv, mix, 1.0, cal_df["rv_60d_ann"].to_numpy())["QLIKE"]
                if m_ql < best_ql:
                    best_ql = m_ql
                    best_w = float(w_cand)

            imp_vol_full = SimpleImputer(strategy="median")
            X_tr_vol = imp_vol_full.fit_transform(tr_df[feats_with_gjr])
            X_va_vol = imp_vol_full.transform(va_df[feats_with_gjr])
            lgbm_gamma = LGBMRegressor(
                objective="gamma",
                n_estimators=220,
                learning_rate=0.04,
                num_leaves=31,
                max_depth=5,
                min_child_samples=60,
                subsample=0.8,
                colsample_bytree=0.8,
                reg_lambda=5.0,
                random_state=RANDOM_SEED,
                n_jobs=1,
                verbose=-1,
            )
            lgbm_gamma.fit(X_tr_vol, y_tr_var)
            lgbm_va = np.sqrt(np.clip(lgbm_gamma.predict(X_va_vol), 1e-5, 6.25))
            ens_va = np.sqrt(np.maximum(best_w * (lgbm_va**2) + (1.0 - best_w) * (gjr_va**2), 1e-8))

            vol_preds = {
                "B0_EWMA_30": ewma_va,
                "B1_HAR_RV_Ridge": har_va,
                "M1_GJR_GARCH_t": gjr_va,
                "M2_LGBM_Gamma": lgbm_va,
                "M3_GJR_LGBM_Ensemble": ens_va,
            }
            for mname, yp in vol_preds.items():
                met = evaluate_volatility_metrics(y_va_rv, yp, ewma_mae_va, t60_va)
                vol_fold_rows.append({"horizon": h, "fold": fold_name, "method": mname, "ens_lgbm_weight": best_w if "Ensemble" in mname else np.nan, **met})

            oof_v_frame = pd.DataFrame({
                "Symbol": va_df["Symbol"],
                "Date": va_df["Date"],
                "fold": fold_name,
                "vol_regime": va_df["vol_regime"],
                "y_true_rv_ann": y_va_rv,
                "ewma_30_ann": ewma_va,
                "rv_60d_ann": t60_va,
                **{f"pred_{k}": v for k, v in vol_preds.items()},
            })
            oof_vol[h].append(oof_v_frame)

            # -----------------------------------------------------------------
            # B. DOWNSIDE PROBABILITY MODELS FOR HORIZON h
            # -----------------------------------------------------------------
            for spec in [s for s in DOWNSIDE_PROB_SPECS if s["horizon"] == h]:
                tid = spec["target_id"]
                ycol = spec["col"]
                y_fit_cls = fit_df[ycol].astype(int).to_numpy()
                y_cal_cls = cal_df[ycol].astype(int).to_numpy()
                y_tr_cls = tr_df[ycol].astype(int).to_numpy()
                y_va_cls = va_df[ycol].astype(int).to_numpy()

                base_rate = float(np.mean(y_tr_cls))
                p_base = np.full(len(va_df), base_rate, dtype=np.float64)
                ewma_prob_col = "ewma_prob_loss05_h" + str(h) if spec["thresh_ret"] == -0.05 else "ewma_prob_loss10_h" + str(h)
                p_ewma = np.clip(va_df[ewma_prob_col].to_numpy(dtype=np.float64), 1e-5, 1.0 - 1e-5)

                # Reuse fold-fitted imputer arrays (identical causal feature matrix per horizon)
                X_fit_c, X_cal_c, X_va_c = X_fit_vol, X_cal_vol, X_va_vol
                X_tr_c, X_va_full_c = X_tr_vol, X_va_vol

                clf_specs = {
                    "LogReg": (
                        Pipeline([("sc", StandardScaler()), ("clf", LogisticRegression(C=0.5, max_iter=500, random_state=RANDOM_SEED))]),
                        Pipeline([("sc", StandardScaler()), ("clf", LogisticRegression(C=0.5, max_iter=500, random_state=RANDOM_SEED))]),
                    ),
                    "RandomForest": (
                        RandomForestClassifier(n_estimators=80, max_depth=7, max_samples=0.6, min_samples_leaf=50, random_state=RANDOM_SEED, n_jobs=1),
                        RandomForestClassifier(n_estimators=80, max_depth=7, max_samples=0.6, min_samples_leaf=50, random_state=RANDOM_SEED, n_jobs=1),
                    ),
                    "LGBM": (
                        LGBMClassifier(n_estimators=160, learning_rate=0.04, num_leaves=31, max_depth=5, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1),
                        LGBMClassifier(n_estimators=160, learning_rate=0.04, num_leaves=31, max_depth=5, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1),
                    ),
                }

                prob_preds: Dict[str, np.ndarray] = {
                    "B0_HistBaseRate": p_base,
                    "B1_EWMA_Normal": p_ewma,
                }
                for cname, (m_fit, m_full) in clf_specs.items():
                    m_full.fit(X_tr_c, y_tr_cls)
                    p_uncal = _clip_probs(m_full.predict_proba(X_va_full_c)[:, 1])
                    m_fit.fit(X_fit_c, y_fit_cls)
                    p_cal_raw = _clip_probs(m_fit.predict_proba(X_cal_c)[:, 1])
                    p_va_from_fit = _clip_probs(m_fit.predict_proba(X_va_c)[:, 1])
                    p_platt, p_iso, _ = _fit_platt_and_isotonic(p_cal_raw, y_cal_cls, p_va_from_fit)
                    prob_preds[f"{cname}_Uncal"] = p_uncal
                    prob_preds[f"{cname}_Platt"] = p_platt
                    prob_preds[f"{cname}_Isotonic"] = p_iso

                for mname, yp in prob_preds.items():
                    met = evaluate_probability_metrics(y_va_cls, yp)
                    prob_fold_rows.append({"target_id": tid, "horizon": h, "fold": fold_name, "method": mname, **met})

                oof_prob[tid].append(pd.DataFrame({
                    "Symbol": va_df["Symbol"],
                    "Date": va_df["Date"],
                    "fold": fold_name,
                    "vol_regime": va_df["vol_regime"],
                    "y_true": y_va_cls,
                    **{f"pred_{k}": v for k, v in prob_preds.items()},
                }))

            # -----------------------------------------------------------------
            # C. TAIL-RISK VaR & CVaR ESTIMATION (5% & 10% for h=5, 21)
            # -----------------------------------------------------------------
            y_fit_ret = fit_df[t_cum_col].to_numpy(dtype=np.float64)
            y_cal_ret = cal_df[t_cum_col].to_numpy(dtype=np.float64)
            y_tr_ret = tr_df[t_cum_col].to_numpy(dtype=np.float64)
            y_va_ret = va_df[t_cum_col].to_numpy(dtype=np.float64)

            # Train LightGBM quantile models across tail levels {0.01, 0.025, 0.05, 0.10}
            q_levels = (0.01, 0.025, 0.05, 0.10)
            q_fit_preds_cal: Dict[float, np.ndarray] = {}
            q_fit_preds_va: Dict[float, np.ndarray] = {}
            q_full_preds_va: Dict[float, np.ndarray] = {}
            for ql in q_levels:
                # 1) Full-fold quantile regression
                q_full = LGBMRegressor(
                    objective="quantile",
                    alpha=ql,
                    n_estimators=160,
                    learning_rate=0.05,
                    num_leaves=31,
                    max_depth=5,
                    min_child_samples=60,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_lambda=5.0,
                    random_state=RANDOM_SEED,
                    n_jobs=1,
                    verbose=-1,
                )
                q_full.fit(X_tr_vol, y_tr_ret)
                q_full_preds_va[ql] = q_full.predict(X_va_vol)

                # 2) Inner-fit quantile regression for leak-free Conformalized Quantile Regression (CQR)
                q_in = LGBMRegressor(
                    objective="quantile",
                    alpha=ql,
                    n_estimators=160,
                    learning_rate=0.05,
                    num_leaves=31,
                    max_depth=5,
                    min_child_samples=60,
                    subsample=0.8,
                    colsample_bytree=0.8,
                    reg_lambda=5.0,
                    random_state=RANDOM_SEED,
                    n_jobs=1,
                    verbose=-1,
                )
                q_in.fit(X_fit_vol, y_fit_ret)
                q_fit_preds_cal[ql] = q_in.predict(X_cal_vol)
                q_fit_preds_va[ql] = q_in.predict(X_va_vol)

            # Enforce non-crossing quantiles cleanly via sort along quantile axis
            sorted_q_full = np.sort(np.vstack([q_full_preds_va[ql] for ql in q_levels]), axis=0)
            q_full_nc = {ql: sorted_q_full[i] for i, ql in enumerate(q_levels)}
            sorted_q_cal = np.sort(np.vstack([q_fit_preds_cal[ql] for ql in q_levels]), axis=0)
            sorted_q_fit_va = np.sort(np.vstack([q_fit_preds_va[ql] for ql in q_levels]), axis=0)

            # Fit one-sided CQR adjustments on inner calibration set for 1%, 2.5%, 5%, 10% lower tails:
            # score s_i = q_pred(alpha) - y_i; adjusted VaR = q_pred - Quantile_{1 - alpha}(s_i)
            cqr_va: Dict[float, np.ndarray] = {}
            n_cal = len(y_cal_ret)
            for i, ql in enumerate(q_levels):
                scores = sorted_q_cal[i] - y_cal_ret
                adj_q = float(np.quantile(scores, min(1.0 - ql + 1.0 / (n_cal + 1), 0.999)))
                cqr_va[ql] = sorted_q_fit_va[i] - adj_q
            # Ensure CQR non-crossing
            sorted_cqr = np.sort(np.vstack([cqr_va[ql] for ql in q_levels]), axis=0)
            cqr_nc = {ql: sorted_cqr[i] for i, ql in enumerate(q_levels)}

            sig_h_gjr_va = (gjr_va / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(h)
            for alpha_tag, alpha_val in (("05", 0.05), ("10", 0.10)):
                z_var_evt, z_es_evt = evt_mult_fn(alpha_val)
                evt_var = -z_var_evt * sig_h_gjr_va
                evt_cvar = -z_es_evt * sig_h_gjr_va

                hs_v = va_df[f"hs_var{alpha_tag}_h{h}"].to_numpy(dtype=np.float64)
                hs_es = va_df[f"hs_cvar{alpha_tag}_h{h}"].to_numpy(dtype=np.float64)
                cf_v = va_df[f"cf_var{alpha_tag}_h{h}"].to_numpy(dtype=np.float64)
                cf_es = va_df[f"cf_cvar{alpha_tag}_h{h}"].to_numpy(dtype=np.float64)

                # Handle early rows where 252d rolling HS/CF are unavailable cleanly on valid subset
                lgbm_v = q_full_nc[alpha_val]
                lgbm_es = _estimate_cvar_from_quantile_ensemble(q_full_nc, alpha_val, evt_cvar)
                cqr_v = cqr_nc[alpha_val]
                cqr_es = _estimate_cvar_from_quantile_ensemble(cqr_nc, alpha_val, evt_cvar)

                tail_models = {
                    "B0_HistSim_252d": (hs_v, hs_es),
                    "B1_CornishFisher_252d": (cf_v, cf_es),
                    "M1_GJR_GARCH_t_EVT": (evt_var, evt_cvar),
                    "M2_LGBM_Quantile": (lgbm_v, lgbm_es),
                    "M3_CQR_LGBM_Quantile": (cqr_v, cqr_es),
                }
                base_valid = np.isfinite(hs_v) & np.isfinite(cf_v)
                for mname, (vp, esp) in tail_models.items():
                    ok = base_valid & np.isfinite(vp) & np.isfinite(esp)
                    met = evaluate_tail_var_cvar(y_va_ret[ok], vp[ok], esp[ok], alpha=alpha_val)
                    tail_fold_rows.append({"horizon": h, "alpha": alpha_val, "fold": fold_name, "method": mname, **met})

                oof_tail[(h, alpha_val)].append(pd.DataFrame({
                    "Symbol": va_df["Symbol"],
                    "Date": va_df["Date"],
                    "fold": fold_name,
                    "vol_regime": va_df["vol_regime"],
                    "y_true_ret": y_va_ret,
                    "base_valid": base_valid,
                    "B0_HistSim_252d_var": hs_v,
                    "B0_HistSim_252d_cvar": hs_es,
                    "B1_CornishFisher_252d_var": cf_v,
                    "B1_CornishFisher_252d_cvar": cf_es,
                    "M1_GJR_GARCH_t_EVT_var": evt_var,
                    "M1_GJR_GARCH_t_EVT_cvar": evt_cvar,
                    "M2_LGBM_Quantile_var": lgbm_v,
                    "M2_LGBM_Quantile_cvar": lgbm_es,
                    "M3_CQR_LGBM_Quantile_var": cqr_v,
                    "M3_CQR_LGBM_Quantile_cvar": cqr_es,
                }))

            # -----------------------------------------------------------------
            # D. FUTURE 21-DAY MAX DRAWDOWN QUANTILES (h=21 ONLY)
            # -----------------------------------------------------------------
            if h == 21:
                y_fit_dd = fit_df["target_max_drawdown_h21"].to_numpy(dtype=np.float64)
                y_cal_dd = cal_df["target_max_drawdown_h21"].to_numpy(dtype=np.float64)
                y_tr_dd = tr_df["target_max_drawdown_h21"].to_numpy(dtype=np.float64)
                y_va_dd = va_df["target_max_drawdown_h21"].to_numpy(dtype=np.float64)

                dd_alphas = (0.05, 0.10, 0.50, 0.90)
                dd_full_va: Dict[float, np.ndarray] = {}
                dd_in_cal: Dict[float, np.ndarray] = {}
                dd_in_va: Dict[float, np.ndarray] = {}
                for qd in dd_alphas:
                    m_full_d = LGBMRegressor(
                        objective="quantile",
                        alpha=qd,
                        n_estimators=220,
                        learning_rate=0.04,
                        num_leaves=31,
                        max_depth=5,
                        min_child_samples=60,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        reg_lambda=5.0,
                        random_state=RANDOM_SEED,
                        n_jobs=1,
                        verbose=-1,
                    )
                    m_full_d.fit(X_tr_vol, y_tr_dd)
                    dd_full_va[qd] = np.clip(m_full_d.predict(X_va_vol), -0.95, 0.0)

                    m_in_d = LGBMRegressor(
                        objective="quantile",
                        alpha=qd,
                        n_estimators=220,
                        learning_rate=0.04,
                        num_leaves=31,
                        max_depth=5,
                        min_child_samples=60,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        reg_lambda=5.0,
                        random_state=RANDOM_SEED,
                        n_jobs=1,
                        verbose=-1,
                    )
                    m_in_d.fit(X_fit_vol, y_fit_dd)
                    dd_in_cal[qd] = np.clip(m_in_d.predict(X_cal_vol), -0.95, 0.0)
                    dd_in_va[qd] = np.clip(m_in_d.predict(X_va_vol), -0.95, 0.0)

                s_dd_full = np.sort(np.vstack([dd_full_va[qd] for qd in dd_alphas]), axis=0)
                dd_full_nc = {qd: s_dd_full[i] for i, qd in enumerate(dd_alphas)}

                # CQR calibration for lower drawdown tails (0.05, 0.10) & upper 0.90
                s_dd_cal = np.sort(np.vstack([dd_in_cal[qd] for qd in dd_alphas]), axis=0)
                s_dd_va = np.sort(np.vstack([dd_in_va[qd] for qd in dd_alphas]), axis=0)
                n_dc = len(y_cal_dd)
                dd_cqr: Dict[float, np.ndarray] = {
                    0.05: np.clip(s_dd_va[0] - float(np.quantile(s_dd_cal[0] - y_cal_dd, min(0.95 + 1.0 / (n_dc + 1), 0.999))), -0.95, 0.0),
                    0.10: np.clip(s_dd_va[1] - float(np.quantile(s_dd_cal[1] - y_cal_dd, min(0.90 + 1.0 / (n_dc + 1), 0.999))), -0.95, 0.0),
                    0.50: s_dd_va[2],
                    0.90: np.clip(s_dd_va[3] + float(np.quantile(y_cal_dd - s_dd_cal[3], min(0.90 + 1.0 / (n_dc + 1), 0.999))), -0.95, 0.0),
                }
                s_dd_cqr = np.sort(np.vstack([dd_cqr[qd] for qd in dd_alphas]), axis=0)
                dd_cqr_nc = {qd: s_dd_cqr[i] for i, qd in enumerate(dd_alphas)}

                hs_dd_05 = va_df["hs_dd_q_05_h21"].to_numpy(dtype=np.float64)
                hs_dd_10 = va_df["hs_dd_q_10_h21"].to_numpy(dtype=np.float64)
                hs_dd_50 = va_df["hs_dd_q_50_h21"].to_numpy(dtype=np.float64)
                hs_dd_90 = va_df["hs_dd_q_90_h21"].to_numpy(dtype=np.float64)
                base_dd_ok = np.isfinite(hs_dd_10) & np.isfinite(hs_dd_90)

                dd_methods = {
                    "B0_HistSim_DD_252d": (hs_dd_05, hs_dd_10, hs_dd_50, hs_dd_90),
                    "M1_LGBM_Quantile_DD": (dd_full_nc[0.05], dd_full_nc[0.10], dd_full_nc[0.50], dd_full_nc[0.90]),
                    "M2_CQR_LGBM_DD": (dd_cqr_nc[0.05], dd_cqr_nc[0.10], dd_cqr_nc[0.50], dd_cqr_nc[0.90]),
                }
                for mname, (q05, q10, q50, q90) in dd_methods.items():
                    ok = base_dd_ok & np.isfinite(q10) & np.isfinite(q90)
                    yt = y_va_dd[ok]
                    dd_fold_rows.append({
                        "fold": fold_name,
                        "method": mname,
                        "N": int(ok.sum()),
                        "Pinball_q05_Pct": round(pinball_loss(yt, q05[ok], 0.05) * 100.0, 4),
                        "Pinball_q10_Pct": round(pinball_loss(yt, q10[ok], 0.10) * 100.0, 4),
                        "Pinball_q50_Pct": round(pinball_loss(yt, q50[ok], 0.50) * 100.0, 4),
                        "PICP_80_q10_q90_Pct": round(float(np.mean((yt >= q10[ok]) & (yt <= q90[ok])) * 100.0), 3),
                        "Downside_Miss_q05_Pct": round(float(np.mean(yt < q05[ok]) * 100.0), 3),
                        "Downside_Miss_q10_Pct": round(float(np.mean(yt < q10[ok]) * 100.0), 3),
                    })

                oof_dd.append(pd.DataFrame({
                    "Symbol": va_df["Symbol"],
                    "Date": va_df["Date"],
                    "fold": fold_name,
                    "vol_regime": va_df["vol_regime"],
                    "y_true_dd": y_va_dd,
                    "base_valid": base_dd_ok,
                    "B0_HistSim_DD_252d_q05": hs_dd_05,
                    "B0_HistSim_DD_252d_q10": hs_dd_10,
                    "B0_HistSim_DD_252d_q50": hs_dd_50,
                    "B0_HistSim_DD_252d_q90": hs_dd_90,
                    "M1_LGBM_Quantile_DD_q05": dd_full_nc[0.05],
                    "M1_LGBM_Quantile_DD_q10": dd_full_nc[0.10],
                    "M1_LGBM_Quantile_DD_q50": dd_full_nc[0.50],
                    "M1_LGBM_Quantile_DD_q90": dd_full_nc[0.90],
                    "M2_CQR_LGBM_DD_q05": dd_cqr_nc[0.05],
                    "M2_CQR_LGBM_DD_q10": dd_cqr_nc[0.10],
                    "M2_CQR_LGBM_DD_q50": dd_cqr_nc[0.50],
                    "M2_CQR_LGBM_DD_q90": dd_cqr_nc[0.90],
                }))

    # =========================================================================
    # POOLED + REGIME + CRISIS AGGREGATION & PRE-COMMITTED PROMOTION GATES
    # =========================================================================
    print("\n[Agg] Computing pooled, regime-wise & March 2020 crisis evaluations...")
    promotion_gates: Dict[str, Any] = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "test_and_purge2_accessed": False,
        "volatility": {},
        "downside_probability": {},
        "tail_risk": {},
        "drawdown_21d": {},
    }

    # --- A. Volatility aggregation & gates ---
    vol_overall_rows: List[Dict[str, Any]] = []
    for h in HORIZONS:
        pool_v = pd.concat(oof_vol[h], ignore_index=True)
        ewma_all = pool_v["ewma_30_ann"].to_numpy()
        y_all = pool_v["y_true_rv_ann"].to_numpy()
        t60_all = pool_v["rv_60d_ann"].to_numpy()
        ewma_mae_all = float(np.mean(np.abs((y_all - ewma_all) * 100.0)))
        slice_defs = [
            ("ALL", np.ones(len(pool_v), dtype=bool)),
            ("REGIME_LOW", (pool_v["vol_regime"] == "LOW").to_numpy()),
            ("REGIME_NORMAL", (pool_v["vol_regime"] == "NORMAL").to_numpy()),
            ("REGIME_HIGH", (pool_v["vol_regime"] == "HIGH").to_numpy()),
            ("MARCH_2020_SHOCK", ((pool_v["Date"] >= MARCH_2020_START) & (pool_v["Date"] <= MARCH_2020_END)).to_numpy()),
        ]
        methods_v = ["B0_EWMA_30", "B1_HAR_RV_Ridge", "M1_GJR_GARCH_t", "M2_LGBM_Gamma", "M3_GJR_LGBM_Ensemble"]
        for sl_name, sl_mask in slice_defs:
            sub = pool_v.loc[sl_mask]
            yt = sub["y_true_rv_ann"].to_numpy()
            ew = sub["ewma_30_ann"].to_numpy()
            t60 = sub["rv_60d_ann"].to_numpy()
            ew_mae_sl = float(np.mean(np.abs((yt - ew) * 100.0)))
            for m in methods_v:
                met = evaluate_volatility_metrics(yt, sub[f"pred_{m}"].to_numpy(), ew_mae_sl, t60)
                row = {"horizon": h, "slice": sl_name, "method": m, **met}
                if sl_name == "ALL":
                    vol_overall_rows.append(row)
                else:
                    vol_regime_rows.append(row)

        # Gate check per volatility model vs EWMA
        ew_ov = next(r for r in vol_overall_rows if r["horizon"] == h and r["method"] == "B0_EWMA_30")
        h_gates: Dict[str, Any] = {}
        winner_v = None
        best_ql = float("inf")
        for m in methods_v:
            if m == "B0_EWMA_30":
                continue
            ov = next(r for r in vol_overall_rows if r["horizon"] == h and r["method"] == m)
            frows = [r for r in vol_fold_rows if r["horizon"] == h and r["method"] == m]
            ew_frows = {r["fold"]: r for r in vol_fold_rows if r["horizon"] == h and r["method"] == "B0_EWMA_30"}
            rrows = [r for r in vol_regime_rows if r["horizon"] == h and r["method"] == m]

            v1 = ov["QLIKE"] < ew_ov["QLIKE"] and ov["MASE_vs_EWMA"] <= 0.95 and ov["RMSE_AnnPct"] < ew_ov["RMSE_AnnPct"]
            v2 = sum(1 for fr in frows if fr["MAE_AnnPct"] < ew_frows[fr["fold"]]["MAE_AnnPct"] and fr["QLIKE"] < ew_frows[fr["fold"]]["QLIKE"]) == 3
            v3 = ov["Spike_ROC_AUC"] >= 0.65 and ov["Spike_ROC_AUC"] > ew_ov["Spike_ROC_AUC"]
            v4 = all(rr["MASE_vs_EWMA"] <= 1.00 for rr in rrows)
            passed = bool(v1 and v2 and v3 and v4)
            h_gates[m] = {
                "V1_beats_ewma_qlike_mase095_rmse": bool(v1),
                "V2_3of3_folds_mae_and_qlike": bool(v2),
                "V3_spike_roc_ge_065": bool(v3),
                "V4_no_regime_or_crisis_degrad": bool(v4),
                "ALL_GATES_PASSED": passed,
                "metrics": ov,
            }
            if passed and ov["QLIKE"] < best_ql:
                best_ql = ov["QLIKE"]
                winner_v = m
        h_gates["SELECTED_MODEL"] = winner_v or "NO USEFUL ML CHAMPION"
        promotion_gates["volatility"][f"h{h}"] = h_gates

    # --- B. Downside Probability aggregation & gates ---
    prob_overall_rows: List[Dict[str, Any]] = []
    for spec in DOWNSIDE_PROB_SPECS:
        tid = spec["target_id"]
        pool_p = pd.concat(oof_prob[tid], ignore_index=True)
        methods_p = [
            "B0_HistBaseRate", "B1_EWMA_Normal",
            "LogReg_Uncal", "LogReg_Platt", "LogReg_Isotonic",
            "RandomForest_Uncal", "RandomForest_Platt", "RandomForest_Isotonic",
            "LGBM_Uncal", "LGBM_Platt", "LGBM_Isotonic",
        ]
        slice_defs_p = [
            ("ALL", np.ones(len(pool_p), dtype=bool)),
            ("REGIME_LOW", (pool_p["vol_regime"] == "LOW").to_numpy()),
            ("REGIME_NORMAL", (pool_p["vol_regime"] == "NORMAL").to_numpy()),
            ("REGIME_HIGH", (pool_p["vol_regime"] == "HIGH").to_numpy()),
            ("MARCH_2020_SHOCK", ((pool_p["Date"] >= MARCH_2020_START) & (pool_p["Date"] <= MARCH_2020_END)).to_numpy()),
        ]
        for sl_name, sl_mask in slice_defs_p:
            sub = pool_p.loc[sl_mask]
            yt = sub["y_true"].to_numpy()
            for m in methods_p:
                met = evaluate_probability_metrics(yt, sub[f"pred_{m}"].to_numpy())
                row = {"target_id": tid, "horizon": spec["horizon"], "slice": sl_name, "method": m, **met}
                if sl_name == "ALL":
                    prob_overall_rows.append(row)
                else:
                    prob_regime_rows.append(row)

        b_base = next(r for r in prob_overall_rows if r["target_id"] == tid and r["method"] == "B0_HistBaseRate")
        b_ewma = next(r for r in prob_overall_rows if r["target_id"] == tid and r["method"] == "B1_EWMA_Normal")
        ew_folds = {r["fold"]: r for r in prob_fold_rows if r["target_id"] == tid and r["method"] == "B1_EWMA_Normal"}
        ew_regs = {r["slice"]: r for r in prob_regime_rows if r["target_id"] == tid and r["method"] == "B1_EWMA_Normal"}

        p_gates: Dict[str, Any] = {}
        winner_p = None
        best_ll = float("inf")
        for m in methods_p:
            if m.startswith("B"):
                continue
            ov = next(r for r in prob_overall_rows if r["target_id"] == tid and r["method"] == m)
            frows = [r for r in prob_fold_rows if r["target_id"] == tid and r["method"] == m]
            rrows = {r["slice"]: r for r in prob_regime_rows if r["target_id"] == tid and r["method"] == m}

            p1 = ov["Brier"] < min(b_base["Brier"], b_ewma["Brier"]) and ov["LogLoss"] < min(b_base["LogLoss"], b_ewma["LogLoss"])
            p2 = sum(1 for fr in frows if fr["Brier"] < ew_folds[fr["fold"]]["Brier"] and fr["LogLoss"] < ew_folds[fr["fold"]]["LogLoss"]) == 3
            p3 = ov["ROC_AUC"] >= 0.65 and ov["PR_AUC"] > max(b_base["PR_AUC"], b_ewma["PR_AUC"]) and ov["ECE"] <= 0.030
            p4 = (
                rrows["MARCH_2020_SHOCK"]["LogLoss"] <= ew_regs["MARCH_2020_SHOCK"]["LogLoss"]
                and rrows["REGIME_HIGH"]["Brier"] <= ew_regs["REGIME_HIGH"]["Brier"]
            )
            passed = bool(p1 and p2 and p3 and p4)
            p_gates[m] = {
                "P1_beats_baselines_brier_logloss": bool(p1),
                "P2_3of3_folds_beats_ewma": bool(p2),
                "P3_roc065_prauc_ece030": bool(p3),
                "P4_crisis_and_highvol_safe": bool(p4),
                "ALL_GATES_PASSED": passed,
                "metrics": ov,
            }
            if passed and ov["LogLoss"] < best_ll:
                best_ll = ov["LogLoss"]
                winner_p = m
        p_gates["SELECTED_MODEL"] = winner_p or "NO USEFUL ML CHAMPION"
        promotion_gates["downside_probability"][tid] = p_gates

    # --- C. Tail-Risk VaR & CVaR aggregation & gates ---
    tail_overall_rows: List[Dict[str, Any]] = []
    for h, alpha_val in ((5, 0.05), (5, 0.10), (21, 0.05), (21, 0.10)):
        pool_t = pd.concat(oof_tail[(h, alpha_val)], ignore_index=True)
        pool_t = pool_t[pool_t["base_valid"]].reset_index(drop=True)
        methods_t = [
            "B0_HistSim_252d",
            "B1_CornishFisher_252d",
            "M1_GJR_GARCH_t_EVT",
            "M2_LGBM_Quantile",
            "M3_CQR_LGBM_Quantile",
        ]
        slice_defs_t = [
            ("ALL", np.ones(len(pool_t), dtype=bool)),
            ("REGIME_LOW", (pool_t["vol_regime"] == "LOW").to_numpy()),
            ("REGIME_NORMAL", (pool_t["vol_regime"] == "NORMAL").to_numpy()),
            ("REGIME_HIGH", (pool_t["vol_regime"] == "HIGH").to_numpy()),
            ("MARCH_2020_SHOCK", ((pool_t["Date"] >= MARCH_2020_START) & (pool_t["Date"] <= MARCH_2020_END)).to_numpy()),
        ]
        for sl_name, sl_mask in slice_defs_t:
            sub = pool_t.loc[sl_mask]
            yt = sub["y_true_ret"].to_numpy()
            for m in methods_t:
                met = evaluate_tail_var_cvar(yt, sub[f"{m}_var"].to_numpy(), sub[f"{m}_cvar"].to_numpy(), alpha=alpha_val)
                row = {"horizon": h, "alpha": alpha_val, "slice": sl_name, "method": m, **met}
                if sl_name == "ALL":
                    tail_overall_rows.append(row)
                else:
                    tail_regime_rows.append(row)

        b_hs = next(r for r in tail_overall_rows if r["horizon"] == h and r["alpha"] == alpha_val and r["method"] == "B0_HistSim_252d")
        b_cf = next(r for r in tail_overall_rows if r["horizon"] == h and r["alpha"] == alpha_val and r["method"] == "B1_CornishFisher_252d")
        t_gates: Dict[str, Any] = {}
        winner_t = None
        best_pb = float("inf")
        lo_br, hi_br = (3.5, 6.5) if alpha_val == 0.05 else (7.5, 12.5)
        for m in ("M1_GJR_GARCH_t_EVT", "M2_LGBM_Quantile", "M3_CQR_LGBM_Quantile"):
            ov = next(r for r in tail_overall_rows if r["horizon"] == h and r["alpha"] == alpha_val and r["method"] == m)
            cr = next(r for r in tail_regime_rows if r["horizon"] == h and r["alpha"] == alpha_val and r["slice"] == "MARCH_2020_SHOCK" and r["method"] == m)
            t1 = ov["PinballLoss_Pct"] < min(b_hs["PinballLoss_Pct"], b_cf["PinballLoss_Pct"])
            t2 = (lo_br <= ov["VaR_BreachRate_Pct"] <= hi_br) and (cr["VaR_BreachRate_Pct"] <= 25.0)
            t3 = ov["Christoffersen_CC_LR"] < min(b_hs["Christoffersen_CC_LR"], b_cf["Christoffersen_CC_LR"])
            t4 = 0.85 <= ov["ES_Severity_Ratio"] <= 1.35
            passed = bool(t1 and t2 and t3 and t4)
            t_gates[m] = {
                "T1_beats_histsim_cf_pinball": bool(t1),
                "T2_breach_tolerance_and_crisis25": bool(t2),
                "T3_better_christoffersen_cc_than_baselines": bool(t3),
                "T4_es_severity_ratio_085_135": bool(t4),
                "ALL_GATES_PASSED": passed,
                "metrics": ov,
                "march2020_breach_pct": cr["VaR_BreachRate_Pct"],
            }
            if passed and ov["PinballLoss_Pct"] < best_pb:
                best_pb = ov["PinballLoss_Pct"]
                winner_t = m
        t_gates["SELECTED_MODEL"] = winner_t or "NO USEFUL ML CHAMPION"
        promotion_gates["tail_risk"][f"h{h}_alpha{int(alpha_val*100)}"] = t_gates

    # --- D. 21-Day Max Drawdown Severity aggregation & gates ---
    pool_dd = pd.concat(oof_dd, ignore_index=True)
    pool_dd = pool_dd[pool_dd["base_valid"]].reset_index(drop=True)
    dd_overall_rows: List[Dict[str, Any]] = []
    methods_dd = ["B0_HistSim_DD_252d", "M1_LGBM_Quantile_DD", "M2_CQR_LGBM_DD"]
    slice_defs_dd = [
        ("ALL", np.ones(len(pool_dd), dtype=bool)),
        ("REGIME_LOW", (pool_dd["vol_regime"] == "LOW").to_numpy()),
        ("REGIME_NORMAL", (pool_dd["vol_regime"] == "NORMAL").to_numpy()),
        ("REGIME_HIGH", (pool_dd["vol_regime"] == "HIGH").to_numpy()),
        ("MARCH_2020_SHOCK", ((pool_dd["Date"] >= MARCH_2020_START) & (pool_dd["Date"] <= MARCH_2020_END)).to_numpy()),
    ]
    for sl_name, sl_mask in slice_defs_dd:
        sub = pool_dd.loc[sl_mask]
        yt = sub["y_true_dd"].to_numpy()
        for m in methods_dd:
            q05 = sub[f"{m}_q05"].to_numpy()
            q10 = sub[f"{m}_q10"].to_numpy()
            q50 = sub[f"{m}_q50"].to_numpy()
            q90 = sub[f"{m}_q90"].to_numpy()
            row = {
                "slice": sl_name,
                "method": m,
                "N": int(len(yt)),
                "Pinball_q05_Pct": round(pinball_loss(yt, q05, 0.05) * 100.0, 4),
                "Pinball_q10_Pct": round(pinball_loss(yt, q10, 0.10) * 100.0, 4),
                "Pinball_q50_Pct": round(pinball_loss(yt, q50, 0.50) * 100.0, 4),
                "PICP_80_q10_q90_Pct": round(float(np.mean((yt >= q10) & (yt <= q90)) * 100.0), 3),
                "Downside_Miss_q05_Pct": round(float(np.mean(yt < q05) * 100.0), 3),
                "Downside_Miss_q10_Pct": round(float(np.mean(yt < q10) * 100.0), 3),
            }
            if sl_name == "ALL":
                dd_overall_rows.append(row)
            else:
                dd_regime_rows.append(row)

    b_dd_folds = {r["fold"]: r for r in dd_fold_rows if r["method"] == "B0_HistSim_DD_252d"}
    b_dd_regs = {r["slice"]: r for r in dd_regime_rows if r["method"] == "B0_HistSim_DD_252d"}
    winner_dd = None
    best_dd_pb = float("inf")
    for m in ("M1_LGBM_Quantile_DD", "M2_CQR_LGBM_DD"):
        ov = next(r for r in dd_overall_rows if r["method"] == m)
        frows = [r for r in dd_fold_rows if r["method"] == m]
        rrows = {r["slice"]: r for r in dd_regime_rows if r["method"] == m}
        d1 = sum(1 for fr in frows if fr["Pinball_q10_Pct"] < b_dd_folds[fr["fold"]]["Pinball_q10_Pct"] and fr["Pinball_q05_Pct"] < b_dd_folds[fr["fold"]]["Pinball_q05_Pct"]) == 3
        d2 = (7.5 <= ov["Downside_Miss_q10_Pct"] <= 12.5) and (3.5 <= ov["Downside_Miss_q05_Pct"] <= 6.5) and (rrows["MARCH_2020_SHOCK"]["Downside_Miss_q10_Pct"] <= 25.0)
        d3 = all(rrows[s]["Pinball_q10_Pct"] <= b_dd_regs[s]["Pinball_q10_Pct"] for s in ("REGIME_LOW", "REGIME_NORMAL", "REGIME_HIGH"))
        passed = bool(d1 and d2 and d3)
        promotion_gates["drawdown_21d"][m] = {
            "D1_3of3_folds_beats_histsim_q05_q10": bool(d1),
            "D2_miss_rate_and_crisis_tolerance": bool(d2),
            "D3_no_regime_pinball_degradation": bool(d3),
            "ALL_GATES_PASSED": passed,
            "metrics": ov,
            "march2020_miss_q10_pct": rrows["MARCH_2020_SHOCK"]["Downside_Miss_q10_Pct"],
        }
        if passed and ov["Pinball_q10_Pct"] < best_dd_pb:
            best_dd_pb = ov["Pinball_q10_Pct"]
            winner_dd = m
    promotion_gates["drawdown_21d"]["SELECTED_MODEL"] = winner_dd or "NO USEFUL ML CHAMPION"

    # =========================================================================
    # FIT & SAVE ONLY VALIDATED CHAMPION ARTIFACTS (DEV <= 2022-06-24 ONLY)
    # =========================================================================
    saved_artifacts: List[Dict[str, Any]] = []
    # 1) Save final dev-fitted winning Volatility & Downside & Tail & Drawdown models
    # strictly fit on approved dev period Date <= 2022-06-24 (zero TEST/PURGE_2!)
    for h in HORIZONS:
        sel_v = promotion_gates["volatility"][f"h{h}"]["SELECTED_MODEL"]
        if sel_v != "NO USEFUL ML CHAMPION":
            t_rv_col = f"target_rv_ann_h{h}"
            t_date_col = f"target_date_h{h}"
            gjr_full, _ = fit_fold_gjr_t_and_evt(df, val_start_date_str="2022-06-25", horizon=h)
            df[f"_dev_gjr_vol_h{h}"] = gjr_full
            df[f"_dev_log_gjr_vol_h{h}"] = np.log(np.maximum(gjr_full, 1e-4))
            feats_dev = BASE_CAUSAL_FEATURES + [f"_dev_log_gjr_vol_h{h}"]
            ok_dev = df[t_rv_col].notna() & df[t_date_col].notna() & (df[t_date_col].astype(str) <= MAX_ALLOWED_DEV_DATE)
            dev_df = df.loc[ok_dev].reset_index(drop=True)
            fit_m, cal_m = _inner_chronological_split(dev_df, target_date_col=t_date_col, inner_frac=0.20)
            imp_d = SimpleImputer(strategy="median")
            X_dev = imp_d.fit_transform(dev_df[feats_dev])
            y_dev_var = np.maximum(dev_df[t_rv_col].to_numpy(dtype=np.float64), 1e-4) ** 2
            mod = LGBMRegressor(
                objective="gamma", n_estimators=220, learning_rate=0.04, num_leaves=31, max_depth=5,
                min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0,
                random_state=RANDOM_SEED, n_jobs=1, verbose=-1,
            )
            mod.fit(X_dev, y_dev_var)
            # Get Fold-3 inner-CV blend weight cleanly
            f3_w = [r["ens_lgbm_weight"] for r in vol_fold_rows if r["horizon"] == h and r["fold"] == "WF-Fold 3" and r["method"] == "M3_GJR_LGBM_Ensemble"][0]
            art_path = ARTIFACTS_DIR / f"risk_vol_{sel_v.lower()}_h{h}.joblib"
            joblib.dump({
                "model_type": sel_v,
                "horizon": h,
                "features": feats_dev,
                "imputer": imp_d,
                "lgbm_gamma_model": mod,
                "ensemble_lgbm_weight": float(f3_w) if np.isfinite(f3_w) else 1.0,
                "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                "random_seed": RANDOM_SEED,
            }, art_path)
            saved_artifacts.append({"artifact": art_path.name, "workstream": f"volatility_h{h}", "method": sel_v, "path": str(art_path), "sha256": _sha256_file(art_path)})

    # Downside Probability validated winners
    for spec in DOWNSIDE_PROB_SPECS:
        tid = spec["target_id"]
        h = spec["horizon"]
        ycol = spec["col"]
        sel_p = promotion_gates["downside_probability"][tid]["SELECTED_MODEL"]
        if sel_p != "NO USEFUL ML CHAMPION":
            t_date_col = f"target_date_h{h}"
            if f"_dev_log_gjr_vol_h{h}" not in df.columns:
                gjr_full, _ = fit_fold_gjr_t_and_evt(df, val_start_date_str="2022-06-25", horizon=h)
                df[f"_dev_gjr_vol_h{h}"] = gjr_full
                df[f"_dev_log_gjr_vol_h{h}"] = np.log(np.maximum(gjr_full, 1e-4))
            feats_dev = BASE_CAUSAL_FEATURES + [f"_dev_log_gjr_vol_h{h}"]
            ok_dev = df[ycol].notna() & df[t_date_col].notna() & (df[t_date_col].astype(str) <= MAX_ALLOWED_DEV_DATE)
            dev_df = df.loc[ok_dev].reset_index(drop=True)
            fit_m, cal_m = _inner_chronological_split(dev_df, target_date_col=t_date_col, inner_frac=0.20)
            imp_p = SimpleImputer(strategy="median")
            X_fit = imp_p.fit_transform(dev_df.loc[fit_m, feats_dev])
            X_cal = imp_p.transform(dev_df.loc[cal_m, feats_dev])
            y_fit = dev_df.loc[fit_m, ycol].astype(int).to_numpy()
            y_cal = dev_df.loc[cal_m, ycol].astype(int).to_numpy()

            base_fam, cal_kind = sel_p.split("_", 1)
            if base_fam == "LGBM":
                clf = LGBMClassifier(n_estimators=200, learning_rate=0.04, num_leaves=31, max_depth=5, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1)
            elif base_fam == "RandomForest":
                clf = RandomForestClassifier(n_estimators=120, max_depth=7, min_samples_leaf=50, random_state=RANDOM_SEED, n_jobs=1)
            else:
                clf = Pipeline([("sc", StandardScaler()), ("clf", LogisticRegression(C=0.5, max_iter=1000, random_state=RANDOM_SEED))])
            clf.fit(X_fit, y_fit)
            cal_probs = _clip_probs(clf.predict_proba(X_cal)[:, 1])
            _, _, cal_objs = _fit_platt_and_isotonic(cal_probs, y_cal, cal_probs)
            calibrator = cal_objs["platt"] if cal_kind == "Platt" else (cal_objs["isotonic"] if cal_kind == "Isotonic" else None)

            art_path = ARTIFACTS_DIR / f"risk_prob_{tid}_{sel_p.lower()}.joblib"
            joblib.dump({
                "model_type": sel_p,
                "target_id": tid,
                "horizon": h,
                "features": feats_dev,
                "imputer": imp_p,
                "base_classifier": clf,
                "calibration_kind": cal_kind,
                "calibrator": calibrator,
                "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                "random_seed": RANDOM_SEED,
            }, art_path)
            saved_artifacts.append({"artifact": art_path.name, "workstream": f"prob_{tid}", "method": sel_p, "path": str(art_path), "sha256": _sha256_file(art_path)})

    # Tail-risk & Drawdown validated winners
    for key, tinfo in promotion_gates["tail_risk"].items():
        sel_t = tinfo["SELECTED_MODEL"]
        if sel_t == "M1_GJR_GARCH_t_EVT":
            h = 5 if key.startswith("h5") else 21
            alpha_val = 0.05 if key.endswith("5") else 0.10
            _, dev_evt = fit_fold_gjr_t_and_evt(df, val_start_date_str="2022-06-25", horizon=h)
            z_var_evt, z_es_evt = dev_evt["multipliers"](alpha_val)
            gpd_meta = {k: v for k, v in dev_evt["gpd_info"].items() if k != "tail_quantile"}
            art_path = ARTIFACTS_DIR / f"risk_tail_{key}_{sel_t.lower()}.joblib"
            joblib.dump({
                "model_type": sel_t,
                "horizon": h,
                "alpha": alpha_val,
                "z_var_evt": float(z_var_evt),
                "z_es_evt": float(z_es_evt),
                "gpd_info": gpd_meta,
                "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                "random_seed": RANDOM_SEED,
            }, art_path)
            saved_artifacts.append({"artifact": art_path.name, "workstream": f"tail_{key}", "method": sel_t, "path": str(art_path), "sha256": _sha256_file(art_path)})
        elif sel_t != "NO USEFUL ML CHAMPION":
            h = 5 if key.startswith("h5") else 21
            alpha_val = 0.05 if key.endswith("5") else 0.10
            t_cum_col = f"target_cum_logret_h{h}"
            t_date_col = f"target_date_h{h}"
            feats_dev = BASE_CAUSAL_FEATURES + [f"_dev_log_gjr_vol_h{h}"]
            ok_dev = df[t_cum_col].notna() & df[t_date_col].notna() & (df[t_date_col].astype(str) <= MAX_ALLOWED_DEV_DATE)
            dev_df = df.loc[ok_dev].reset_index(drop=True)
            fit_m, cal_m = _inner_chronological_split(dev_df, target_date_col=t_date_col, inner_frac=0.20)
            imp_t = SimpleImputer(strategy="median")
            X_fit = imp_t.fit_transform(dev_df.loc[fit_m, feats_dev])
            X_cal = imp_t.transform(dev_df.loc[cal_m, feats_dev])
            y_fit = dev_df.loc[fit_m, t_cum_col].to_numpy(dtype=np.float64)
            y_cal = dev_df.loc[cal_m, t_cum_col].to_numpy(dtype=np.float64)
            q_models = {}
            cqr_offsets = {}
            for ql in (0.01, 0.025, 0.05, 0.10):
                qm = LGBMRegressor(objective="quantile", alpha=ql, n_estimators=220, learning_rate=0.04, num_leaves=31, max_depth=5, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1)
                qm.fit(X_fit, y_fit)
                q_models[str(ql)] = qm
                p_cal = qm.predict(X_cal)
                cqr_offsets[str(ql)] = float(np.quantile(p_cal - y_cal, min(1.0 - ql + 1.0 / (len(y_cal) + 1), 0.999))) if "CQR" in sel_t else 0.0
            art_path = ARTIFACTS_DIR / f"risk_tail_{key}_{sel_t.lower()}.joblib"
            joblib.dump({
                "model_type": sel_t,
                "horizon": h,
                "alpha": alpha_val,
                "features": feats_dev,
                "imputer": imp_t,
                "quantile_models": q_models,
                "cqr_offsets": cqr_offsets,
                "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
                "random_seed": RANDOM_SEED,
            }, art_path)
            saved_artifacts.append({"artifact": art_path.name, "workstream": f"tail_{key}", "method": sel_t, "path": str(art_path), "sha256": _sha256_file(art_path)})

    sel_dd = promotion_gates["drawdown_21d"]["SELECTED_MODEL"]
    if sel_dd != "NO USEFUL ML CHAMPION":
        t_date_col = "target_date_h21"
        feats_dev = BASE_CAUSAL_FEATURES + ["_dev_log_gjr_vol_h21"]
        ok_dev = df["target_max_drawdown_h21"].notna() & df[t_date_col].notna() & (df[t_date_col].astype(str) <= MAX_ALLOWED_DEV_DATE)
        dev_df = df.loc[ok_dev].reset_index(drop=True)
        fit_m, cal_m = _inner_chronological_split(dev_df, target_date_col=t_date_col, inner_frac=0.20)
        imp_dd = SimpleImputer(strategy="median")
        X_fit = imp_dd.fit_transform(dev_df.loc[fit_m, feats_dev])
        X_cal = imp_dd.transform(dev_df.loc[cal_m, feats_dev])
        y_fit = dev_df.loc[fit_m, "target_max_drawdown_h21"].to_numpy(dtype=np.float64)
        y_cal = dev_df.loc[cal_m, "target_max_drawdown_h21"].to_numpy(dtype=np.float64)
        dd_models = {}
        dd_offsets = {}
        for qd in (0.05, 0.10, 0.50, 0.90):
            qm = LGBMRegressor(objective="quantile", alpha=qd, n_estimators=220, learning_rate=0.04, num_leaves=31, max_depth=5, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_lambda=5.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1)
            qm.fit(X_fit, y_fit)
            dd_models[str(qd)] = qm
            p_cal = np.clip(qm.predict(X_cal), -0.95, 0.0)
            if "CQR" in sel_dd and qd in (0.05, 0.10):
                dd_offsets[str(qd)] = float(np.quantile(p_cal - y_cal, min(1.0 - qd + 1.0 / (len(y_cal) + 1), 0.999)))
            elif "CQR" in sel_dd and qd == 0.90:
                dd_offsets[str(qd)] = -float(np.quantile(y_cal - p_cal, min(0.90 + 1.0 / (len(y_cal) + 1), 0.999)))
            else:
                dd_offsets[str(qd)] = 0.0
        art_path = ARTIFACTS_DIR / f"risk_drawdown_h21_{sel_dd.lower()}.joblib"
        joblib.dump({
            "model_type": sel_dd,
            "horizon": 21,
            "features": feats_dev,
            "imputer": imp_dd,
            "quantile_models": dd_models,
            "cqr_offsets": dd_offsets,
            "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
            "random_seed": RANDOM_SEED,
        }, art_path)
        saved_artifacts.append({"artifact": art_path.name, "workstream": "drawdown_21d", "method": sel_dd, "path": str(art_path), "sha256": _sha256_file(art_path)})

    # =========================================================================
    # WRITE REPORTS, GATES & ARTIFACT MANIFESTS
    # =========================================================================
    pd.DataFrame(vol_overall_rows).to_csv(REPORTS_DIR / "volatility_model_comparison.csv", index=False)
    pd.DataFrame(vol_fold_rows).to_csv(REPORTS_DIR / "volatility_by_fold.csv", index=False)
    pd.DataFrame(vol_regime_rows).to_csv(REPORTS_DIR / "volatility_crisis_and_regime.csv", index=False)

    pd.DataFrame(prob_overall_rows).to_csv(REPORTS_DIR / "downside_prob_model_comparison.csv", index=False)
    pd.DataFrame(prob_fold_rows).to_csv(REPORTS_DIR / "downside_prob_by_fold.csv", index=False)
    pd.DataFrame(prob_regime_rows).to_csv(REPORTS_DIR / "downside_prob_crisis_and_regime.csv", index=False)

    pd.DataFrame(tail_overall_rows).to_csv(REPORTS_DIR / "tail_risk_backtesting.csv", index=False)
    pd.DataFrame(tail_fold_rows).to_csv(REPORTS_DIR / "tail_risk_by_fold.csv", index=False)
    pd.DataFrame(tail_regime_rows).to_csv(REPORTS_DIR / "tail_risk_crisis_and_regime.csv", index=False)

    pd.DataFrame(dd_overall_rows).to_csv(REPORTS_DIR / "drawdown_model_comparison.csv", index=False)
    pd.DataFrame(dd_fold_rows).to_csv(REPORTS_DIR / "drawdown_by_fold.csv", index=False)
    pd.DataFrame(dd_regime_rows).to_csv(REPORTS_DIR / "drawdown_crisis_and_regime.csv", index=False)

    (REPORTS_DIR / "promotion_gate_results.json").write_text(json.dumps(promotion_gates, indent=2), encoding="utf-8")
    pd.DataFrame(saved_artifacts).to_csv(ARTIFACTS_DIR / "artifact_sha256_manifest.csv", index=False)

    # Generate concise factual model cards markdown from actual measured results
    cards_lines = [
        "# Stockly Risk Analysis Agent — Task 15.3 Model Cards & Promotion Decisions",
        "",
        f"- **Generated At (UTC):** {promotion_gates['generated_at_utc']}",
        f"- **Development Data Cutoff:** `<= {MAX_ALLOWED_DEV_DATE}` (zero access to `TEST` or `PURGE_2`)",
        f"- **Random Seed:** `{RANDOM_SEED}`",
        "",
        "## 1. Selected Models by Workstream",
        "",
        "| Workstream | Target | Selected Winner | Promotion Status |",
        "| --- | --- | --- | --- |",
    ]
    for hk, hv in promotion_gates["volatility"].items():
        cards_lines.append(f"| Volatility | `{hk}` Realised Ann Vol | `{hv['SELECTED_MODEL']}` | {'PROMOTED' if hv['SELECTED_MODEL'] != 'NO USEFUL ML CHAMPION' else 'UNPROMOTED'} |")
    for pk, pv in promotion_gates["downside_probability"].items():
        cards_lines.append(f"| Downside Probability | `{pk}` | `{pv['SELECTED_MODEL']}` | {'PROMOTED' if pv['SELECTED_MODEL'] != 'NO USEFUL ML CHAMPION' else 'UNPROMOTED'} |")
    for tk, tv in promotion_gates["tail_risk"].items():
        cards_lines.append(f"| Tail VaR / CVaR | `{tk}` | `{tv['SELECTED_MODEL']}` | {'PROMOTED' if tv['SELECTED_MODEL'] != 'NO USEFUL ML CHAMPION' else 'UNPROMOTED'} |")
    cards_lines.append(
        f"| Max Drawdown | `h21` Forward Max Drawdown | `{promotion_gates['drawdown_21d']['SELECTED_MODEL']}` | {'PROMOTED' if promotion_gates['drawdown_21d']['SELECTED_MODEL'] != 'NO USEFUL ML CHAMPION' else 'UNPROMOTED'} |"
    )
    cards_lines.extend([
        "",
        "## 2. Structural Limitations & Caveats",
        "- Trained on Task 12.38 NSE expanded panel (`<= 2022-06-24`, `79` symbols); not survivorship-bias-free (`7` delisted/merged symbols missing pre-cutoff Yahoo bars).",
        "- Research-only historical price inputs (`yfinance`); production commercialization requires licensed NSE vendor data.",
        "- US equity historical calibration dataset (`^GSPC`/`^VIX`) was `NOT_AVAILABLE` during Task 15.2 acquisition; non-NSE symbols at inference time must fall back to deterministic single-stock rolling volatility/EWMA/Historical Simulation estimators.",
        "- Standalone Devil's Advocate design (`devils_advocate_design.py`) is documented and unit-tested only; live orchestrator integration is deferred to Task 15.4.",
    ])
    (ARTIFACTS_DIR / "model_cards.md").write_text("\n".join(cards_lines), encoding="utf-8")

    print(f"\n[Done] Task 15.3 suite completed in {time.time() - t0_all:.1f}s")
    print("Selected Volatility:", {k: v["SELECTED_MODEL"] for k, v in promotion_gates["volatility"].items()})
    print("Selected Probability:", {k: v["SELECTED_MODEL"] for k, v in promotion_gates["downside_probability"].items()})
    print("Selected Tail Risk:", {k: v["SELECTED_MODEL"] for k, v in promotion_gates["tail_risk"].items()})
    print("Selected Drawdown 21d:", promotion_gates["drawdown_21d"]["SELECTED_MODEL"])


if __name__ == "__main__":
    main()
