"""
phase_a_diagnose_qlike.py
=========================
Phase A quantitative diagnosis of why Task 12.39 log-volatility ML models achieved
13%-16% lower MAE than EWMA yet trailed B3_GJR_GARCH_1_1 on QLIKE.

Strictly bounded to Date <= '2022-06-24'. Zero access to TEST or PURGE_2.
Outputs: variance_error_analysis.csv + phase_a_diagnosis_summary.json.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys
from typing import Any, Dict, List

import joblib
import numpy as np
import pandas as pd

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.experiments.task12_39_volatility_forecasting.vol_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    VOL_FEATURES,
    build_volatility_research_panel,
    fit_and_forecast_garch,
)

T39_DIR = BACKEND_DIR / "ml" / "technical_agent" / "experiments" / "task12_39_volatility_forecasting"
WF_FOLDS = [
    {"fold": "WF-Fold 1", "val_start": "2017-07-17", "val_end": "2019-04-08"},
    {"fold": "WF-Fold 2", "val_start": "2019-04-16", "val_end": "2020-12-31"},
    {"fold": "WF-Fold 3", "val_start": "2021-01-08", "val_end": "2022-06-24"},
]
TRAIN_MIN_DATE = "2012-01-02"


def _decompose_qlike(v_true: np.ndarray, v_pred: np.ndarray) -> Dict[str, float]:
    r = v_true / np.maximum(v_pred, 1e-10)
    ql = r - np.log(r) - 1.0
    under_mask = r > 1.0          # variance underestimated (true > pred)
    extreme_under = r > 4.0       # >2x volatility shock underestimated
    over_mask = r < 1.0           # variance overestimated
    return {
        "N": int(len(v_true)),
        "mean_var_ratio_true_over_pred": round(float(np.mean(r)), 4),
        "median_var_ratio_true_over_pred": round(float(np.median(r)), 4),
        "p95_var_ratio": round(float(np.quantile(r, 0.95)), 4),
        "p99_var_ratio": round(float(np.quantile(r, 0.99)), 4),
        "mean_QLIKE": round(float(np.mean(ql)), 4),
        "pct_rows_underestimated": round(float(np.mean(under_mask) * 100.0), 2),
        "pct_QLIKE_from_underestimation": round(float(np.sum(ql[under_mask]) / max(np.sum(ql), 1e-12) * 100.0), 2),
        "pct_rows_extreme_under_gt4x": round(float(np.mean(extreme_under) * 100.0), 2),
        "pct_QLIKE_from_extreme_under_gt4x": round(float(np.sum(ql[extreme_under]) / max(np.sum(ql), 1e-12) * 100.0), 2),
        "pct_QLIKE_from_overestimation": round(float(np.sum(ql[over_mask]) / max(np.sum(ql), 1e-12) * 100.0), 2),
    }


def main() -> None:
    panel, sym_meta = build_volatility_research_panel()
    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    rows: List[Dict[str, Any]] = []
    from lightgbm import LGBMRegressor
    from sklearn.ensemble import RandomForestRegressor

    for horizon in (5, 21):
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

        # Recompute out-of-sample Task 12.39 B3_GJR_GARCH & best ML (RF/LGBM) chronologically
        idx_by_sym: Dict[str, List[int]] = {}
        for pos, sym in enumerate(panel["Symbol"].astype(str)):
            idx_by_sym.setdefault(sym, []).append(pos)

        val_chunks: List[pd.DataFrame] = []
        for fcfg in WF_FOLDS:
            v_start, v_end = fcfg["val_start"], fcfg["val_end"]
            tr_mask = valid_mask & (panel[t_date_col].astype(str) < v_start)
            va_mask = valid_mask & (panel["Date"] >= v_start) & (panel["Date"] <= v_end) & (panel[t_date_col].astype(str) <= v_end)

            tr_df = panel.loc[tr_mask].copy()
            va_df = panel.loc[va_mask].copy()

            # Causal GJR-GARCH
            gjr_all = np.full(len(panel), np.nan, dtype=np.float64)
            for sym, m in sym_meta.items():
                dates = np.array(m["dates"], dtype=object)
                lr1 = m["lr1"]
                ewma_ann = m["ewma_30_ann"]
                end_idx = -1
                for i in range(len(dates) - horizon):
                    if dates[i + horizon] < v_start:
                        end_idx = i + horizon
                g_pred, _ = (
                    fit_and_forecast_garch(lr1[1 : end_idx + 1], lr1, horizon, ewma_ann, asymmetric=True)
                    if end_idx >= 10
                    else (ewma_ann.copy(), {})
                )
                gjr_all[idx_by_sym[sym]] = g_pred

            X_tr = tr_df[VOL_FEATURES].to_numpy(dtype=np.float64)
            y_tr_log = tr_df[t_log_col].to_numpy(dtype=np.float64)
            X_va = va_df[VOL_FEATURES].to_numpy(dtype=np.float64)

            if horizon == 5:
                model = RandomForestRegressor(n_estimators=120, max_depth=8, min_samples_leaf=50, max_features=0.7, random_state=42, n_jobs=-1)
                ml_label = "T39_RandomForest_LogVol"
            else:
                model = LGBMRegressor(n_estimators=220, max_depth=4, num_leaves=15, learning_rate=0.03, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, reg_lambda=10.0, min_child_samples=60, random_state=42, n_jobs=-1, verbose=-1)
                ml_label = "T39_LightGBM_LogVol"

            model.fit(X_tr, y_tr_log)
            tr_log_hat = model.predict(X_tr)
            smear_1 = float(np.clip(np.mean(np.exp(y_tr_log - tr_log_hat)), 0.95, 1.35))
            # Check what second-moment variance smearing would give directly!
            smear_2_var = float(np.clip(np.mean(np.exp(2.0 * (y_tr_log - tr_log_hat))), 1.0, 2.5))

            ml_vol_va = np.clip(np.exp(model.predict(X_va)) * smear_1, 0.01, 2.50)
            ml_vol_smear2_va = np.clip(np.sqrt(np.exp(2.0 * model.predict(X_va)) * smear_2_var), 0.01, 2.50)

            va_chunk = va_df[["Date", "Symbol", "vol_regime_3", t_rv_col, "ewma_30_ann"]].copy()
            va_chunk["fold"] = fcfg["fold"]
            va_chunk["B1_EWMA_Span30"] = va_df["ewma_30_ann"].to_numpy(dtype=np.float64)
            va_chunk["B3_GJR_GARCH_1_1"] = gjr_all[va_mask]
            va_chunk[ml_label] = ml_vol_va
            va_chunk[f"{ml_label}_VarMoment2"] = ml_vol_smear2_va
            val_chunks.append(va_chunk)

        va_all = pd.concat(val_chunks, ignore_index=True)
        v_true = va_all[t_rv_col].to_numpy(dtype=np.float64) ** 2
        candidates = ["B1_EWMA_Span30", "B3_GJR_GARCH_1_1", ml_label, f"{ml_label}_VarMoment2"]

        # Slice definitions: ALL, Fold 1, Fold 2, Fold 3, March 2020 COVID (2020-02-24..2020-05-29), Regimes
        slices = [
            ("ALL", np.ones(len(va_all), dtype=bool)),
            ("WF-Fold 1", (va_all["fold"] == "WF-Fold 1").to_numpy()),
            ("WF-Fold 2", (va_all["fold"] == "WF-Fold 2").to_numpy()),
            ("WF-Fold 3", (va_all["fold"] == "WF-Fold 3").to_numpy()),
            ("MARCH_2020_SHOCK", ((va_all["Date"] >= "2020-02-24") & (va_all["Date"] <= "2020-05-29")).to_numpy()),
            ("REGIME_HIGH", (va_all["vol_regime_3"] == "HIGH").to_numpy()),
            ("REGIME_NORMAL", (va_all["vol_regime_3"] == "NORMAL").to_numpy()),
            ("REGIME_LOW", (va_all["vol_regime_3"] == "LOW").to_numpy()),
        ]
        for s_name, mask in slices:
            for c_name in candidates:
                v_pred = va_all[c_name].to_numpy(dtype=np.float64)[mask] ** 2
                dec = _decompose_qlike(v_true[mask], v_pred)
                rows.append({"horizon": horizon, "slice": s_name, "method": c_name, **dec})

        # Top 5 worst-QLIKE companies for ML vs GJR-GARCH on pooled data
        per_sym = []
        for sym, grp in va_all.groupby("Symbol"):
            vt_s = grp[t_rv_col].to_numpy(dtype=np.float64) ** 2
            d_ml = _decompose_qlike(vt_s, grp[ml_label].to_numpy(dtype=np.float64) ** 2)
            d_gj = _decompose_qlike(vt_s, grp["B3_GJR_GARCH_1_1"].to_numpy(dtype=np.float64) ** 2)
            per_sym.append(
                {
                    "horizon": horizon,
                    "symbol": sym,
                    "ml_qlike": d_ml["mean_QLIKE"],
                    "gjr_qlike": d_gj["mean_QLIKE"],
                    "qlike_gap": round(d_ml["mean_QLIKE"] - d_gj["mean_QLIKE"], 4),
                    "ml_var_ratio": d_ml["mean_var_ratio_true_over_pred"],
                    "ml_pct_extreme_under": d_ml["pct_QLIKE_from_extreme_under_gt4x"],
                }
            )
        per_sym.sort(key=lambda x: x["qlike_gap"], reverse=True)
        for item in per_sym[:5]:
            rows.append(
                {
                    "horizon": horizon,
                    "slice": f"WORST_GAP_STOCK:{item['symbol']}",
                    "method": ml_label,
                    "N": -1,
                    "mean_var_ratio_true_over_pred": item["ml_var_ratio"],
                    "median_var_ratio_true_over_pred": np.nan,
                    "p95_var_ratio": np.nan,
                    "p99_var_ratio": np.nan,
                    "mean_QLIKE": item["ml_qlike"],
                    "pct_rows_underestimated": np.nan,
                    "pct_QLIKE_from_underestimation": np.nan,
                    "pct_rows_extreme_under_gt4x": np.nan,
                    "pct_QLIKE_from_extreme_under_gt4x": item["ml_pct_extreme_under"],
                    "pct_QLIKE_from_overestimation": np.nan,
                }
            )

    out_df = pd.DataFrame(rows)
    out_df.to_csv(EXP_DIR / "variance_error_analysis.csv", index=False)
    print(out_df[out_df["slice"].isin(["ALL", "MARCH_2020_SHOCK", "REGIME_HIGH", "REGIME_LOW"])].to_string(index=False))


if __name__ == "__main__":
    main()
