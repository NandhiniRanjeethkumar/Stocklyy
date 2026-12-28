"""
Task 12.12 — Validation-Only Target Robustness & Research Design
STRICTLY ISOLATES TEST: Only TRAIN and approved walk-forward validation periods (<= 2022-06-24) are loaded/analyzed.
No model training, tuning, selection, or TEST inspection occurs.
"""

import json
import os
import time
import numpy as np
import pandas as pd

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
PROTO_DIR = "backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation"
OUT_DIR = "backend/ml/technical_agent/experiments/task12_12_target_robustness"


def desc_stats(arr: np.ndarray) -> dict:
    q25, q50, q75 = np.percentile(arr, [25, 50, 75])
    return {
        "n": int(len(arr)),
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)),
        "min": float(np.min(arr)),
        "q25": float(q25),
        "median": float(q50),
        "q75": float(q75),
        "iqr": float(q75 - q25),
        "max": float(np.max(arr)),
    }


def assign_labels(f_ret: np.ndarray, thresh: np.ndarray) -> np.ndarray:
    """0=DOWN, 1=NEUTRAL, 2=UP"""
    return np.where(f_ret > thresh, 2, np.where(f_ret < -thresh, 0, 1))


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    log_lines = []

    def log(msg: str):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        log_lines.append(line)

    log("=" * 80)
    log("TASK 12.12 — VALIDATION-ONLY TARGET ROBUSTNESS & RESEARCH DESIGN")
    log("=" * 80)

    # Load existing audited datasets
    orig = pd.read_csv(os.path.join(PROCESSED_DIR, "multistock_panel_dataset.csv"))
    adj = pd.read_csv(os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv"))
    wf_df = pd.read_csv(os.path.join(PROTO_DIR, "walk_forward_fold_definitions.csv"))

    # Compute causal Vol_60D and Vol_126D from adjusted_stock_data (2013 warmup included!)
    adj["Date"] = pd.to_datetime(adj["Date"]).dt.strftime("%Y-%m-%d")
    adj = adj.sort_values(["Symbol", "Date"]).copy()
    adj["Daily_Ret_tmp"] = adj.groupby("Symbol")["Adj_Close"].pct_change()
    adj["Vol_60D"] = adj.groupby("Symbol")["Daily_Ret_tmp"].transform(lambda s: s.rolling(60, min_periods=60).std())
    adj["Vol_126D"] = adj.groupby("Symbol")["Daily_Ret_tmp"].transform(lambda s: s.rolling(126, min_periods=126).std())

    df = orig.merge(adj[["Date", "Symbol", "Vol_60D", "Vol_126D"]], on=["Date", "Symbol"], how="left")

    # STRICT TEST ISOLATION FILTER: Permanently exclude PURGE_2 and TEST!
    allowed_splits = {"TRAIN", "PURGE_1", "VAL"}
    df = df[df["Split"].isin(allowed_splits)].copy()
    assert "TEST" not in set(df["Split"].unique()), "STOP: TEST split leaked into analysis!"
    assert "PURGE_2" not in set(df["Split"].unique()), "STOP: PURGE_2 leaked into analysis!"
    assert df["Date"].max() <= "2022-06-24", f"STOP: Date exceeded VAL boundary: {df['Date'].max()}"
    log(f"TEST isolation verified: max Date = {df['Date'].max()}, splits present = {sorted(df['Split'].unique().tolist())}, rows = {len(df)}")
    assert df[["Vol_20D", "Vol_60D", "Vol_126D", "ATR_Pct_14", "Threshold_5D", "Forward_Return_5D"]].isnull().sum().sum() == 0

    df["Abs_Forward_Return_5D"] = df["Forward_Return_5D"].abs()
    df["Abs_Ret_to_Threshold_Ratio"] = df["Abs_Forward_Return_5D"] / df["Threshold_5D"]

    # Define historical periods (TRAIN, Official VAL, and WF Fold Train/Val slices)
    periods = [("Official Split", "TRAIN", df["Split"] == "TRAIN")]
    for _, frow in wf_df.iterrows():
        fname = frow["fold_name"]
        periods.append(("Walk-Forward Slice", f"{fname} [Train]", (df["Date"] >= frow["train_start_date"]) & (df["Date"] <= frow["train_end_date"])))
        periods.append(("Walk-Forward Slice", f"{fname} [Val]", (df["Date"] >= frow["val_start_date"]) & (df["Date"] <= frow["val_end_date"])))
    periods.append(("Official Split", "VAL", df["Split"] == "VAL"))

    # ---------------------------------------------------------
    # 1. TARGET DISTRIBUTION BY PERIOD & THRESHOLD STATS
    # ---------------------------------------------------------
    dist_rows = []
    thresh_rows = []

    for ptype, pname, mask in periods:
        sub = df[mask]
        vc = sub["Target_3Class"].value_counts()
        tot = len(sub)
        dn, ne, up = int(vc.get("DOWN", 0)), int(vc.get("NEUTRAL", 0)), int(vc.get("UP", 0))
        dist_rows.append({
            "period_type": ptype,
            "period_name": pname,
            "date_range": f"{sub['Date'].min()}..{sub['Date'].max()}",
            "total_samples": tot,
            "up_count": up,
            "up_pct": round(up / tot * 100, 2),
            "down_count": dn,
            "down_pct": round(dn / tot * 100, 2),
            "neutral_count": ne,
            "neutral_pct": round(ne / tot * 100, 2),
        })

        for vcol in ["Threshold_5D", "Vol_20D", "Forward_Return_5D", "Abs_Forward_Return_5D", "Abs_Ret_to_Threshold_Ratio"]:
            st = desc_stats(sub[vcol].to_numpy())
            thresh_rows.append({
                "period_type": ptype,
                "period_name": pname,
                "variable": vcol,
                **{k: (round(v, 6) if isinstance(v, float) else v) for k, v in st.items()},
            })

    pd.DataFrame(dist_rows).to_csv(os.path.join(OUT_DIR, "target_distribution_by_period.csv"), index=False)
    pd.DataFrame(thresh_rows).to_csv(os.path.join(OUT_DIR, "threshold_statistics_by_period.csv"), index=False)
    log("Saved target_distribution_by_period.csv and threshold_statistics_by_period.csv.")

    # ---------------------------------------------------------
    # 2. VOLATILITY REGIME TARGET ANALYSIS (TRAIN + VAL ONLY)
    # ---------------------------------------------------------
    # Fit regime cutoffs strictly on TRAIN
    train_sub = df[df["Split"] == "TRAIN"]
    vix_q33, vix_q67 = np.quantile(train_sub["IndiaVIX_Close"], [1/3, 2/3])
    vol_q25, vol_q50, vol_q75 = np.quantile(train_sub["Vol_20D"], [0.25, 0.50, 0.75])

    df["VIX_Regime"] = np.where(
        df["IndiaVIX_Close"] <= vix_q33, f"LOW_VIX (<= {vix_q33:.2f})",
        np.where(df["IndiaVIX_Close"] <= vix_q67, f"MEDIUM_VIX ({vix_q33:.2f}..{vix_q67:.2f})", f"HIGH_VIX (> {vix_q67:.2f})")
    )
    df["Vol20D_Quartile"] = np.where(
        df["Vol_20D"] <= vol_q25, f"Q1_Low (<= {vol_q25:.4f})",
        np.where(df["Vol_20D"] <= vol_q50, f"Q2 ({vol_q25:.4f}..{vol_q50:.4f})",
                 np.where(df["Vol_20D"] <= vol_q75, f"Q3 ({vol_q50:.4f}..{vol_q75:.4f})", f"Q4_High (> {vol_q75:.4f})"))
    )

    reg_rows = []
    for sp_name in ["TRAIN", "VAL"]:
        sp_df = df[df["Split"] == sp_name]
        for reg_type, reg_col in [("TRAIN_IndiaVIX_Tercile", "VIX_Regime"), ("TRAIN_Vol20D_Quartile", "Vol20D_Quartile")]:
            for rval, rgrp in sp_df.groupby(reg_col):
                tot = len(rgrp)
                vc = rgrp["Target_3Class"].value_counts()
                reg_rows.append({
                    "split": sp_name,
                    "regime_definition": reg_type,
                    "regime_bucket": rval,
                    "n_samples": tot,
                    "share_of_split_pct": round(tot / len(sp_df) * 100, 2),
                    "up_pct": round(vc.get("UP", 0) / tot * 100, 2),
                    "down_pct": round(vc.get("DOWN", 0) / tot * 100, 2),
                    "neutral_pct": round(vc.get("NEUTRAL", 0) / tot * 100, 2),
                    "threshold_5d_mean": round(float(rgrp["Threshold_5D"].mean()), 5),
                    "abs_ret_to_thresh_mean": round(float(rgrp["Abs_Ret_to_Threshold_Ratio"].mean()), 4),
                })

    pd.DataFrame(reg_rows).to_csv(os.path.join(OUT_DIR, "volatility_regime_target_analysis.csv"), index=False)
    log("Saved volatility_regime_target_analysis.csv.")

    # ---------------------------------------------------------
    # 3. CANDIDATE TARGET SENSITIVITY & DISAGREEMENT (TRAIN + WF VAL)
    # ---------------------------------------------------------
    f_ret = df["Forward_Return_5D"].to_numpy()
    existing_y = df["Target_3Class_Num"].astype(int).to_numpy()

    candidates = [
        ("C0_Existing_Vol20D_k0.50", "0.50 * Vol_20D * sqrt(5)", df["Threshold_5D"].to_numpy(), "Existing multi-stock target (baseline reference)"),
        ("C1_Vol20D_k0.35", "0.35 * Vol_20D * sqrt(5)", 0.35 * df["Vol_20D"].to_numpy() * np.sqrt(5), "Tighter Vol_20D multiplier (0.35x)"),
        ("C2_Vol20D_k0.75", "0.75 * Vol_20D * sqrt(5)", 0.75 * df["Vol_20D"].to_numpy() * np.sqrt(5), "Wider Vol_20D multiplier (0.75x)"),
        ("C3_Vol60D_k0.50", "0.50 * Vol_60D * sqrt(5)", 0.50 * df["Vol_60D"].to_numpy() * np.sqrt(5), "Medium-horizon 60D trailing std volatility"),
        ("C4_Vol126D_k0.50", "0.50 * Vol_126D * sqrt(5)", 0.50 * df["Vol_126D"].to_numpy() * np.sqrt(5), "Long-horizon 126D (~6M) trailing std volatility"),
        ("C5_ATR14_Task12_5", "0.50 * ATR_Pct_14", 0.50 * df["ATR_Pct_14"].to_numpy(), "Original Task 12.5 unscaled ATR formula"),
        ("C6_ATR14_ScaledSqrt5", "0.50 * ATR_Pct_14 * sqrt(5)", 0.50 * df["ATR_Pct_14"].to_numpy() * np.sqrt(5), "5-day sqrt(5)-scaled ATR range threshold"),
        ("C7_Fixed_1.5pct", "0.015 (fixed +-1.5%)", np.full(len(df), 0.015), "Fixed percentage diagnostic threshold (+-1.5%)"),
        ("C8_Fixed_2.0pct", "0.020 (fixed +-2.0%)", np.full(len(df), 0.020), "Fixed percentage diagnostic threshold (+-2.0%)"),
    ]

    # Periods to evaluate candidates: TRAIN, WF-Fold 1 [Val], WF-Fold 2 [Val], WF-Fold 3 / VAL
    eval_slices = [
        ("TRAIN", df["Split"] == "TRAIN"),
        ("WF-Fold 1 [Val]", (df["Date"] >= "2017-07-17") & (df["Date"] <= "2019-04-08")),
        ("WF-Fold 2 [Val]", (df["Date"] >= "2019-04-16") & (df["Date"] <= "2020-12-31")),
        ("WF-Fold 3 (VAL)", df["Split"] == "VAL"),
    ]

    sens_rows = []
    disagree_rows = []
    wf_stab_rows = []
    summary_rows = []

    for cid, formula, th_arr, desc in candidates:
        lbl = assign_labels(f_ret, th_arr)
        df[f"lbl_{cid}"] = lbl

        # Per-slice distribution & disagreement vs C0
        per_fold_ne = []
        per_fold_up = []
        per_fold_dn = []
        per_fold_th_mean = []
        extreme_imbalance_flag = False

        for sname, smask in eval_slices:
            sub_lbl = lbl[smask]
            sub_ex = existing_y[smask]
            sub_th = th_arr[smask]
            n_s = len(sub_lbl)
            dn_p = float((sub_lbl == 0).mean() * 100)
            ne_p = float((sub_lbl == 1).mean() * 100)
            up_p = float((sub_lbl == 2).mean() * 100)
            min_p = min(dn_p, ne_p, up_p)
            max_p = max(dn_p, ne_p, up_p)
            if min_p < 15.0 or max_p > 60.0:
                extreme_imbalance_flag = True

            agree_pct = float((sub_lbl == sub_ex).mean() * 100)
            disagree_pct = 100.0 - agree_pct

            sens_rows.append({
                "candidate_id": cid,
                "formula": formula,
                "period": sname,
                "n_samples": n_s,
                "threshold_mean": round(float(np.mean(sub_th)), 5),
                "threshold_std": round(float(np.std(sub_th, ddof=1)), 5),
                "down_pct": round(dn_p, 2),
                "neutral_pct": round(ne_p, 2),
                "up_pct": round(up_p, 2),
                "min_class_pct": round(min_p, 2),
                "max_class_pct": round(max_p, 2),
                "disagreement_vs_existing_pct": round(disagree_pct, 2),
            })

            # Transition matrix existing -> candidate
            ct = pd.crosstab(pd.Series(sub_ex, name="existing"), pd.Series(sub_lbl, name="candidate"))
            for ex_c, ex_name in [(0, "DOWN"), (1, "NEUTRAL"), (2, "UP")]:
                for ca_c, ca_name in [(0, "DOWN"), (1, "NEUTRAL"), (2, "UP")]:
                    cnt = int(ct.loc[ex_c, ca_c]) if (ex_c in ct.index and ca_c in ct.columns) else 0
                    if ex_c != ca_c and cnt > 0:
                        disagree_rows.append({
                            "candidate_id": cid,
                            "period": sname,
                            "existing_label": ex_name,
                            "candidate_label": ca_name,
                            "transition_count": cnt,
                            "pct_of_period": round(cnt / n_s * 100, 2),
                        })

            if sname.startswith("WF-Fold"):
                per_fold_dn.append(dn_p)
                per_fold_ne.append(ne_p)
                per_fold_up.append(up_p)
                per_fold_th_mean.append(float(np.mean(sub_th)))

        # Walk-forward stability across WF-Fold 1..3 [Val]
        ne_range = max(per_fold_ne) - min(per_fold_ne)
        up_range = max(per_fold_up) - min(per_fold_up)
        dn_range = max(per_fold_dn) - min(per_fold_dn)
        th_cv = float(np.std(per_fold_th_mean, ddof=1) / np.mean(per_fold_th_mean) * 100) if np.mean(per_fold_th_mean) > 0 else 0.0

        # Also check NEUTRAL range across TRAIN Vol20D quartiles on VAL
        val_mask = (df["Split"] == "VAL")
        val_ne_by_q = []
        for _, qgrp in df[val_mask].groupby("Vol20D_Quartile"):
            val_ne_by_q.append(float((qgrp[f"lbl_{cid}"] == 1).mean() * 100))
        val_regime_ne_spread = max(val_ne_by_q) - min(val_ne_by_q)

        wf_stab_rows.append({
            "candidate_id": cid,
            "formula": formula,
            "wf1_neutral_pct": round(per_fold_ne[0], 2),
            "wf2_neutral_pct": round(per_fold_ne[1], 2),
            "wf3_val_neutral_pct": round(per_fold_ne[2], 2),
            "wf_neutral_range_pp": round(ne_range, 2),
            "wf_neutral_std_pp": round(float(np.std(per_fold_ne, ddof=1)), 2),
            "wf_down_range_pp": round(dn_range, 2),
            "wf_up_range_pp": round(up_range, 2),
            "wf_threshold_mean_cv_pct": round(th_cv, 2),
            "val_vol_quartile_neutral_spread_pp": round(val_regime_ne_spread, 2),
            "extreme_imbalance_any_period": str(extreme_imbalance_flag).upper(),
        })

        # Candidate summary
        tr_ne = float((lbl[df["Split"] == "TRAIN"] == 1).mean() * 100)
        va_ne = float((lbl[df["Split"] == "VAL"] == 1).mean() * 100)
        va_dis = float((lbl[df["Split"] == "VAL"] != existing_y[df["Split"] == "VAL"]).mean() * 100)
        summary_rows.append({
            "candidate_id": cid,
            "description": desc,
            "formula": formula,
            "train_neutral_pct": round(tr_ne, 2),
            "val_neutral_pct": round(va_ne, 2),
            "val_disagreement_vs_existing_pct": round(va_dis, 2),
            "wf_neutral_range_pp": round(ne_range, 2),
            "wf_threshold_cv_pct": round(th_cv, 2),
            "val_vol_quartile_neutral_spread_pp": round(val_regime_ne_spread, 2),
            "extreme_imbalance": str(extreme_imbalance_flag).upper(),
        })

    pd.DataFrame(sens_rows).to_csv(os.path.join(OUT_DIR, "candidate_target_sensitivity.csv"), index=False)
    pd.DataFrame(disagree_rows).to_csv(os.path.join(OUT_DIR, "label_disagreement_analysis.csv"), index=False)
    pd.DataFrame(wf_stab_rows).to_csv(os.path.join(OUT_DIR, "walk_forward_target_stability.csv"), index=False)
    pd.DataFrame(summary_rows).to_csv(os.path.join(OUT_DIR, "research_candidate_summary.csv"), index=False)

    log("\n--- Target Distribution By Period ---")
    log(pd.DataFrame(dist_rows).to_string(index=False))
    log("\n--- Volatility Regime Target Analysis (TRAIN + VAL) ---")
    log(pd.DataFrame(reg_rows).to_string(index=False))
    log("\n--- Research Candidate Summary ---")
    log(pd.DataFrame(summary_rows).to_string(index=False))
    log("\n--- Walk-Forward Target Stability ---")
    log(pd.DataFrame(wf_stab_rows).to_string(index=False))

    with open(os.path.join(OUT_DIR, "diagnostic_log.txt"), "w") as f:
        f.write("\n".join(log_lines) + "\n")


if __name__ == "__main__":
    main()
