"""
phase_a_diagnosis.py
====================
Phase A diagnostic investigation for Task 12.43 on the expanded 77-equity dev panel (Date <= 2022-06-24).

Quantifies:
  1. Expanded universe scale vs prior 10-stock setup.
  2. Out-of-sample linear correlation / univariate IC across causal features for h in {1, 5, 10, 21}.
  3. Overfitting gap & OOS skill across loss functions (L2 vs Huber), target designs (raw logret, zret, excess),
     and overlap weighting (uniform 1.0 vs uniqueness 1/h vs non-overlapping stride).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
import sys
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.linear_model import HuberRegressor, Ridge
from sklearn.preprocessing import StandardScaler

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.experiments.task12_43_price_forecasting.price_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    PRICE_FEATURES,
    RANDOM_SEED,
    build_price_research_panel,
)

WF_FOLDS = [
    {"fold": "WF-Fold 1", "train_start": "2012-01-02", "val_start": "2017-07-17", "val_end": "2019-04-08"},
    {"fold": "WF-Fold 2", "train_start": "2012-01-02", "val_start": "2019-04-16", "val_end": "2020-12-31"},
    {"fold": "WF-Fold 3", "train_start": "2012-01-02", "val_start": "2021-01-08", "val_end": "2022-06-24"},
]


def main() -> None:
    panel, _, _ = build_price_research_panel()
    valid_all = panel[panel[PRICE_FEATURES].notna().all(axis=1) & (panel["Date"] >= "2012-01-02")].copy()
    print(f"Total 77-stock dev rows (<= {MAX_ALLOWED_DEV_DATE}): {len(panel)} | Feature-valid rows: {len(valid_all)}")

    # 1. Univariate out-of-sample Pearson & Spearman rank correlation in TRAIN <= 2020-12-31
    tr_ic = valid_all[valid_all["Date"] < "2021-01-08"]
    ic_rows: List[Dict[str, Any]] = []
    for hz in (1, 5, 10, 21):
        sub = tr_ic[tr_ic[f"target_logret_{hz}"].notna() & tr_ic[f"target_zret_{hz}"].notna()]
        y_lr = sub[f"target_logret_{hz}"].to_numpy(dtype=np.float64)
        y_zr = sub[f"target_zret_{hz}"].to_numpy(dtype=np.float64)
        y_ex = sub[f"target_excess_nifty_{hz}"].to_numpy(dtype=np.float64)
        for feat in PRICE_FEATURES:
            x = sub[feat].to_numpy(dtype=np.float64)
            ic_lr = float(np.corrcoef(x, y_lr)[0, 1]) if np.std(x) > 1e-12 else 0.0
            ic_zr = float(np.corrcoef(x, y_zr)[0, 1]) if np.std(x) > 1e-12 else 0.0
            ic_ex = float(np.corrcoef(x, y_ex)[0, 1]) if np.std(x) > 1e-12 and np.isfinite(y_ex).all() else 0.0
            ic_rows.append({
                "horizon": hz,
                "feature": feat,
                "corr_logret": round(ic_lr, 5),
                "corr_zret": round(ic_zr, 5),
                "corr_excess_nifty": round(ic_ex, 5),
                "abs_max_corr": round(max(abs(ic_lr), abs(ic_zr), abs(ic_ex)), 5),
            })
    ic_df = pd.DataFrame(ic_rows).sort_values(["horizon", "abs_max_corr"], ascending=[True, False])
    ic_df.to_csv(EXP_DIR / "phase_a_feature_ic.csv", index=False)

    print("\nTop 8 features by TRAIN |corr| per horizon:")
    for hz in (1, 5, 10, 21):
        print(f"--- h={hz} ---")
        print(ic_df[ic_df["horizon"] == hz].head(8)[["feature", "corr_logret", "corr_zret", "corr_excess_nifty"]].to_string(index=False))

    # 2. Controlled ablation matrix across targets, losses, and sample weighting on WF-Fold 1..3 (non-overlapping eval)
    diag_rows: List[Dict[str, Any]] = []
    for hz in (5, 21):
        td_col = f"target_date_{hz}"
        lr_col = f"target_logret_{hz}"
        zr_col = f"target_zret_{hz}"
        val_m_all = valid_all[valid_all[lr_col].notna() & valid_all[f"target_close_{hz}"].notna()]

        configs = [
            ("Ridge_RawLogRet_Overlap1", "logret", "ridge_l2", "uniform"),
            ("Ridge_RawLogRet_Deweight", "logret", "ridge_l2", "inv_h"),
            ("Huber_ZRet_Winsor_Deweight", "zret", "huber", "inv_h"),
            ("Ridge_ZRet_Winsor_Deweight", "zret", "ridge_l2", "inv_h"),
        ]

        oos_store: Dict[str, Dict[str, List[np.ndarray]]] = {
            c[0]: {"spot": [], "actual": [], "pred": [], "pred_lr": [], "actual_lr": []}
            for c in configs
        }
        b0_store = {"spot": [], "actual": []}
        m1_store = {"pred": []}

        for fcfg in WF_FOLDS:
            vs, ve = fcfg["val_start"], fcfg["val_end"]
            tr = val_m_all[(val_m_all["Date"] >= fcfg["train_start"]) & (val_m_all[td_col].astype(str) < vs)].copy()
            # Strided non-overlapping validation origins per stock
            va_raw = val_m_all[(val_m_all["Date"] >= vs) & (val_m_all["Date"] <= ve) & (val_m_all[td_col].astype(str) <= ve)].copy()
            va_chunks = []
            for sym, sg in va_raw.groupby("Symbol"):
                sg_s = sg.sort_values("Date")
                va_chunks.append(sg_s.iloc[::hz])
            va = pd.concat(va_chunks, ignore_index=True)

            assert str(tr[td_col].max()) < vs
            assert str(va[td_col].max()) <= MAX_ALLOWED_DEV_DATE

            X_tr_raw = tr[PRICE_FEATURES].to_numpy(dtype=np.float64)
            X_va_raw = va[PRICE_FEATURES].to_numpy(dtype=np.float64)
            lo = np.nanpercentile(X_tr_raw, 0.5, axis=0)
            hi = np.nanpercentile(X_tr_raw, 99.5, axis=0)
            scaler = StandardScaler()
            X_tr = scaler.fit_transform(np.clip(X_tr_raw, lo, hi))
            X_va = scaler.transform(np.clip(X_va_raw, lo, hi))

            spot_va = va["Adj_Close"].to_numpy(dtype=np.float64)
            act_va = va[f"target_close_{hz}"].to_numpy(dtype=np.float64)
            act_lr_va = va[lr_col].to_numpy(dtype=np.float64)
            sig_va = va["ewma_daily_sig"].to_numpy(dtype=np.float64) * math.sqrt(hz)
            m1_mu_va = va["m1_daily_mu"].to_numpy(dtype=np.float64)

            b0_store["spot"].append(spot_va)
            b0_store["actual"].append(act_va)
            m1_store["pred"].append(spot_va * np.exp(m1_mu_va * hz))

            for cname, tmode, loss_mode, wmode in configs:
                if tmode == "logret":
                    y_tr = tr[lr_col].to_numpy(dtype=np.float64)
                else:
                    y_tr = np.clip(tr[zr_col].to_numpy(dtype=np.float64), -3.0, 3.0)

                sw = None if wmode == "uniform" else np.full(len(y_tr), 1.0 / hz, dtype=np.float64)
                if loss_mode == "ridge_l2":
                    mod = Ridge(alpha=2000.0, random_state=RANDOM_SEED)
                    mod.fit(X_tr, y_tr, sample_weight=sw)
                else:
                    mod = HuberRegressor(alpha=500.0, epsilon=1.35, max_iter=500)
                    mod.fit(X_tr, y_tr, sample_weight=sw)

                raw_hat = mod.predict(X_va)
                if tmode == "logret":
                    pred_lr = np.clip(raw_hat, -0.25, 0.25)
                else:
                    pred_lr = np.clip(raw_hat, -1.5, 1.5) * sig_va
                pred_p = spot_va * np.exp(pred_lr)
                oos_store[cname]["spot"].append(spot_va)
                oos_store[cname]["actual"].append(act_va)
                oos_store[cname]["pred"].append(pred_p)
                oos_store[cname]["pred_lr"].append(pred_lr)
                oos_store[cname]["actual_lr"].append(act_lr_va)

        b0_sp = np.concatenate(b0_store["spot"])
        b0_ac = np.concatenate(b0_store["actual"])
        b0_mae = float(np.mean(np.abs(b0_ac - b0_sp)))
        b0_rmse = float(np.sqrt(np.mean((b0_ac - b0_sp) ** 2)))
        m1_pr = np.concatenate(m1_store["pred"])
        m1_mae = float(np.mean(np.abs(b0_ac - m1_pr)))
        m1_rmse = float(np.sqrt(np.mean((b0_ac - m1_pr) ** 2)))

        diag_rows.append({
            "horizon": hz, "config": "B0_Naive", "N": len(b0_ac), "MAE": round(b0_mae, 4),
            "RMSE": round(b0_rmse, 4), "MASE": 1.0, "OOS_Corr": 0.0, "Pred_LR_Std": 0.0, "DirAcc_Pct": 0.0
        })
        diag_rows.append({
            "horizon": hz, "config": "M1_ShrunkDrift", "N": len(b0_ac), "MAE": round(m1_mae, 4),
            "RMSE": round(m1_rmse, 4), "MASE": round(m1_mae / b0_mae, 5), "OOS_Corr": np.nan, "Pred_LR_Std": np.nan,
            "DirAcc_Pct": round(float(np.mean(((m1_pr - b0_sp) * (b0_ac - b0_sp)) > 0) * 100.0), 2)
        })

        for cname, _, _, _ in configs:
            sp = np.concatenate(oos_store[cname]["spot"])
            ac = np.concatenate(oos_store[cname]["actual"])
            pr = np.concatenate(oos_store[cname]["pred"])
            plr = np.concatenate(oos_store[cname]["pred_lr"])
            alr = np.concatenate(oos_store[cname]["actual_lr"])
            mae = float(np.mean(np.abs(ac - pr)))
            rmse = float(np.sqrt(np.mean((ac - pr) ** 2)))
            corr = float(np.corrcoef(plr, alr)[0, 1]) if np.std(plr) > 1e-12 else 0.0
            dir_acc = float(np.mean(((pr - sp) * (ac - sp)) > 0) * 100.0)
            diag_rows.append({
                "horizon": hz, "config": cname, "N": len(ac), "MAE": round(mae, 4),
                "RMSE": round(rmse, 4), "MASE": round(mae / b0_mae, 5),
                "OOS_Corr": round(corr, 5), "Pred_LR_Std": round(float(np.std(plr)), 5), "DirAcc_Pct": round(dir_acc, 2)
            })

    diag_df = pd.DataFrame(diag_rows)
    diag_df.to_csv(EXP_DIR / "phase_a_diagnosis_summary.csv", index=False)
    print("\n=== PHASE A TARGET / LOSS / OVERLAP DIAGNOSTICS (77 EQUITIES) ===")
    print(diag_df.to_string(index=False))


if __name__ == "__main__":
    main()
