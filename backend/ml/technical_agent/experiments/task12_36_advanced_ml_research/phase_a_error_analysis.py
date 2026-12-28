"""
phase_a_error_analysis.py
=========================
Deep granular error decomposition of Task 12.35 baselines and ML models across:
  1. Company (10 NSE equities)
  2. Horizon (5 & 21 sessions)
  3. Walk-forward fold (WF-Fold 1..3)
  4. Volatility regime (HIGH, NORMAL, LOW)
  5. Historical trend regime (UPWARD, DOWNWARD, SIDEWAYS)
  6. Overfitting & Variance diagnostics (Train vs Val R2/MAE, std(pred) vs std(actual))

Outputs `per_company_error_analysis.csv` and `per_regime_error_analysis.csv` strictly
from Date <= 2022-06-24 data (ZERO TEST access).
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from lightgbm import LGBMRegressor
from xgboost import XGBRegressor

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.experiments.task12_36_advanced_ml_research.feature_pipeline import (  # noqa: E402
    BASE_22_FEATURES,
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


def run_phase_a_error_analysis() -> Dict[str, pd.DataFrame]:
    panel, close_lookup = build_approved_research_panel()
    folds_df = pd.read_csv(WF_PROTOCOL_CSV)
    symbols = sorted(panel["Symbol"].unique())

    factories = {
        "Ridge_Alpha100": lambda: make_pipeline(StandardScaler(), Ridge(alpha=100.0, random_state=RANDOM_SEED)),
        "Huber_Robust": lambda: make_pipeline(StandardScaler(), HuberRegressor(alpha=5.0, max_iter=500)),
        "RandomForest_d5": lambda: RandomForestRegressor(n_estimators=120, max_depth=5, min_samples_leaf=30, max_features=0.5, random_state=RANDOM_SEED, n_jobs=-1),
        "HistGB_d3": lambda: HistGradientBoostingRegressor(max_depth=3, learning_rate=0.03, max_iter=120, min_samples_leaf=60, l2_regularization=10.0, random_state=RANDOM_SEED),
        "LightGBM_d4": lambda: LGBMRegressor(n_estimators=150, max_depth=4, num_leaves=12, learning_rate=0.03, min_child_samples=60, subsample=0.8, colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=10.0, random_state=RANDOM_SEED, n_jobs=1, verbose=-1),
        "XGBoost_d3": lambda: XGBRegressor(n_estimators=150, max_depth=3, learning_rate=0.03, min_child_weight=50, subsample=0.8, colsample_bytree=0.8, reg_alpha=1.0, reg_lambda=10.0, random_state=RANDOM_SEED, n_jobs=1, verbosity=0),
    }

    origins: List[Dict[str, Any]] = []
    fit_gap_rows: List[Dict[str, Any]] = []

    for _, frow in folds_df.iterrows():
        fold_name = str(frow["fold_name"])
        tr_s, tr_e = str(frow["train_start_date"]), str(frow["train_end_date"])
        va_s, va_e = str(frow["val_start_date"]), min(str(frow["val_end_date"]), MAX_ALLOWED_DEV_DATE)

        for hz in (5, 21):
            t_col, td_col = f"target_logret_{hz}", f"target_date_{hz}"
            tr = panel[
                (panel["Date"] >= tr_s)
                & (panel["Date"] <= tr_e)
                & panel[td_col].notna()
                & (panel[td_col] < va_s)
                & panel[t_col].notna()
                & panel[BASE_22_FEATURES].notna().all(axis=1)
            ]
            X_tr = tr[BASE_22_FEATURES].to_numpy(float)
            y_tr = tr[t_col].to_numpy(float)

            fitted = {}
            for mname, fn in factories.items():
                mod = fn().fit(X_tr, y_tr)
                tr_pred = mod.predict(X_tr)
                tr_r2 = 1.0 - np.sum((y_tr - tr_pred) ** 2) / max(np.sum((y_tr - np.mean(y_tr)) ** 2), 1e-12)
                fitted[mname] = (mod, float(tr_r2), float(np.std(tr_pred)))

            val_mask_all = []
            for sym in symbols:
                ds, cs = close_lookup[sym]
                sp = panel[panel["Symbol"] == sym].set_index("Date")
                vi = [i for i, d in enumerate(ds) if va_s <= d <= va_e]
                for oi in range(vi[0], vi[-1] - hz + 1, hz):
                    if oi < 252 or ds[oi + hz] > va_e:
                        continue
                    od = ds[oi]
                    prow = sp.loc[od]
                    hc = cs[: oi + 1]
                    spot = float(cs[oi])
                    act = float(cs[oi + hz])
                    act_lr = math.log(act / spot)
                    xo = prow[BASE_22_FEATURES].to_numpy(float).reshape(1, -1)

                    b0_ae = abs(act - spot)
                    m1_s80, m1_s95 = _causal_conformal_scales(hc, hz, lambda s, z: forecast_shrunk_drift(s, z, 0.25, 1.0, 1.0))
                    m1_pts = forecast_shrunk_drift(hc, hz, 0.25, m1_s80, m1_s95)[0]
                    m1_lr = math.log(float(m1_pts[-1]) / spot)
                    m1_ae = abs(act - float(m1_pts[-1]))

                    base_meta = {
                        "horizon": hz,
                        "fold": fold_name,
                        "symbol": sym,
                        "date": od,
                        "vol_regime": str(prow["vol_regime_3"]),
                        "trend_regime": str(prow["trend_regime_3"]),
                        "spot": spot,
                        "actual_lr": act_lr,
                        "b0_ae": b0_ae,
                        "m1_ae": m1_ae,
                        "m1_lr": m1_lr,
                    }
                    origins.append({**base_meta, "method": "B0_Naive", "pred_lr": 0.0, "ae": b0_ae, "se": (act - spot) ** 2})
                    origins.append({**base_meta, "method": "M1_Stat", "pred_lr": m1_lr, "ae": m1_ae, "se": (act - float(m1_pts[-1])) ** 2})

                    for mname, (mod, _, _) in fitted.items():
                        plr = float(mod.predict(xo)[0])
                        pp = spot * math.exp(plr)
                        origins.append({**base_meta, "method": mname, "pred_lr": plr, "ae": abs(act - pp), "se": (act - pp) ** 2})
                        if mname == "LightGBM_d4":
                            val_mask_all.append((act_lr, plr))

            # Log train-vs-val R2 / dispersion gap per ML model on fold
            for mname, (mod, tr_r2, tr_pred_std) in fitted.items():
                sub_o = [r for r in origins if r["fold"] == fold_name and r["horizon"] == hz and r["method"] == mname]
                ya = np.array([r["actual_lr"] for r in sub_o])
                yp = np.array([r["pred_lr"] for r in sub_o])
                va_r2 = 1.0 - np.sum((ya - yp) ** 2) / max(np.sum((ya - np.mean(ya)) ** 2), 1e-12)
                fit_gap_rows.append({
                    "horizon": hz, "fold": fold_name, "method": mname,
                    "train_r2": round(tr_r2, 5), "val_oos_r2": round(float(va_r2), 5),
                    "overfit_gap_r2": round(float(tr_r2 - va_r2), 5),
                    "pred_lr_std": round(float(np.std(yp)), 5), "actual_lr_std": round(float(np.std(ya)), 5),
                    "pred_vs_actual_corr": round(float(np.corrcoef(yp, ya)[0, 1]) if np.std(yp) > 1e-9 else 0.0, 5),
                })

    odf = pd.DataFrame(origins)
    gdf = pd.DataFrame(fit_gap_rows)
    gdf.to_csv(EXP_DIR / "phase_a_overfit_diagnostics.csv", index=False)

    # 1. Per-Company Breakdown (MAE, RMSE, MASE vs B0, Excess MAE vs M1, Bias, Pred Std)
    comp_rows = []
    for hz in (5, 21):
        for sym in symbols:
            b0_mae = float(odf[(odf["horizon"] == hz) & (odf["symbol"] == sym) & (odf["method"] == "B0_Naive")]["ae"].mean())
            m1_mae = float(odf[(odf["horizon"] == hz) & (odf["symbol"] == sym) & (odf["method"] == "M1_Stat")]["ae"].mean())
            for mname in ["B0_Naive", "M1_Stat", *factories.keys()]:
                sub = odf[(odf["horizon"] == hz) & (odf["symbol"] == sym) & (odf["method"] == mname)]
                mae = float(sub["ae"].mean())
                rmse = math.sqrt(float(sub["se"].mean()))
                comp_rows.append({
                    "horizon": hz, "symbol": sym, "method": mname, "N": len(sub),
                    "MAE": round(mae, 4), "RMSE": round(rmse, 4),
                    "MASE_vs_B0": round(mae / b0_mae, 4),
                    "MAE_Diff_vs_M1": round(mae - m1_mae, 4),
                    "Mean_Pred_LogRet": round(float(sub["pred_lr"].mean()), 5),
                    "Mean_Actual_LogRet": round(float(sub["actual_lr"].mean()), 5),
                    "Pred_LogRet_Std": round(float(sub["pred_lr"].std()), 5),
                })
    per_company_df = pd.DataFrame(comp_rows)
    per_company_df.to_csv(EXP_DIR / "per_company_error_analysis.csv", index=False)

    # 2. Per-Regime Breakdown (Vol Regime: HIGH/NORMAL/LOW & Trend Regime: UPWARD/DOWNWARD/SIDEWAYS)
    reg_rows = []
    for hz in (5, 21):
        for rdim, col_name in (("Volatility_Regime", "vol_regime"), ("Trend_Regime", "trend_regime")):
            for rval in sorted(odf[col_name].unique()):
                if rval == "UNKNOWN":
                    continue
                b0_rmae = float(odf[(odf["horizon"] == hz) & (odf[col_name] == rval) & (odf["method"] == "B0_Naive")]["ae"].mean())
                m1_rmae = float(odf[(odf["horizon"] == hz) & (odf[col_name] == rval) & (odf["method"] == "M1_Stat")]["ae"].mean())
                for mname in ["B0_Naive", "M1_Stat", *factories.keys()]:
                    sub = odf[(odf["horizon"] == hz) & (odf[col_name] == rval) & (odf["method"] == mname)]
                    mae = float(sub["ae"].mean())
                    rmse = math.sqrt(float(sub["se"].mean()))
                    reg_rows.append({
                        "horizon": hz, "regime_axis": rdim, "regime_value": rval,
                        "method": mname, "N": len(sub),
                        "MAE": round(mae, 4), "RMSE": round(rmse, 4),
                        "MASE_vs_B0": round(mae / b0_rmae, 4),
                        "MAE_Diff_vs_M1": round(mae - m1_rmae, 4),
                        "Pred_Std": round(float(sub["pred_lr"].std()), 5),
                        "Actual_Std": round(float(sub["actual_lr"].std()), 5),
                    })
    per_regime_df = pd.DataFrame(reg_rows)
    per_regime_df.to_csv(EXP_DIR / "per_regime_error_analysis.csv", index=False)

    print("=== PHASE A OVERFIT / R2 DIAGNOSTICS (Mean across Folds) ===")
    print(gdf.groupby(["horizon", "method"])[["train_r2", "val_oos_r2", "overfit_gap_r2", "pred_lr_std", "actual_lr_std", "pred_vs_actual_corr"]].mean().round(5).to_string())
    print("\n=== PHASE A BY VOLATILITY & TREND REGIME (Selected Methods) ===")
    sel = per_regime_df[per_regime_df["method"].isin(["B0_Naive", "M1_Stat", "Huber_Robust", "RandomForest_d5", "LightGBM_d4"])]
    print(sel.pivot_table(index=["horizon", "regime_axis", "regime_value"], columns="method", values="MASE_vs_B0").round(4).to_string())
    return {"overfit": gdf, "per_company": per_company_df, "per_regime": per_regime_df}


if __name__ == "__main__":
    run_phase_a_error_analysis()
