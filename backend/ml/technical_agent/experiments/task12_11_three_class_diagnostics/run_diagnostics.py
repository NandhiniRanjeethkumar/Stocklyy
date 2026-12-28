"""
Task 12.11 — Read-Only Three-Class Model Diagnostic Investigation
Analyzes:
1. Class distributions across TRAIN, VAL, TEST, and Walk-Forward folds + Chi-square independence tests.
2. Volatility (Vol_20D), BB_Width, ATR_Pct_14, Forward_Return_5D, and Threshold_5D descriptive statistics & shift tests.
3. Frozen RF_d7_l25_bal champion probability outputs, class-weight effects, tree split thresholds, and low-volatility leaf behavior.
4. Per-stock and VIX-regime breakdown of NEUTRAL recall drop (46.98% VAL -> 14.36% TEST).
Strictly read-only on upstream files; does NOT train, tune, or modify any model.
"""

import json
import os
import joblib
import numpy as np
import pandas as pd
from scipy import stats

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
REM_DIR = os.path.join(BASE_DIR, "task12_8_2_remediation")
PROTO_DIR = "backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation"
T10_DIR = "backend/ml/technical_agent/experiments/task12_10_multistock_training"
DIAG_DIR = "backend/ml/technical_agent/experiments/task12_11_three_class_diagnostics"


def desc_stats(arr: np.ndarray) -> dict:
    q10, q25, q50, q75, q90 = np.percentile(arr, [10, 25, 50, 75, 90])
    return {
        "n": int(len(arr)),
        "mean": float(np.mean(arr)),
        "std": float(np.std(arr, ddof=1)),
        "min": float(np.min(arr)),
        "q10": float(q10),
        "q25": float(q25),
        "median": float(q50),
        "q75": float(q75),
        "q90": float(q90),
        "iqr": float(q75 - q25),
        "max": float(np.max(arr)),
    }


def main():
    os.makedirs(DIAG_DIR, exist_ok=True)

    # Load existing read-only data and frozen champion
    orig = pd.read_csv(os.path.join(PROCESSED_DIR, "multistock_panel_dataset.csv"))
    X_all = pd.read_csv(os.path.join(REM_DIR, "model_features_X.csv"))
    y_all = pd.read_csv(os.path.join(REM_DIR, "targets_y.csv"))
    meta = pd.read_csv(os.path.join(REM_DIR, "metadata.csv"))
    wf_df = pd.read_csv(os.path.join(PROTO_DIR, "walk_forward_fold_definitions.csv"))
    ga = json.load(open(os.path.join(PROTO_DIR, "primary_feature_set.json")))["features"]
    champ3 = joblib.load(os.path.join(T10_DIR, "champion_3c_group_a.joblib"))

    # Verify exact row alignment before using Threshold_5D & Forward_Return_5D from orig
    assert meta.equals(orig[["Date", "Symbol", "Split"]])
    assert y_all.equals(orig[["Target_5D", "Target_3Class", "Target_3Class_Num"]])

    df = pd.concat([meta, X_all, y_all, orig[["Threshold_5D", "Forward_Return_5D"]]], axis=1)

    # ---------------------------------------------------------
    # 1. CLASS DISTRIBUTION ANALYSIS (TRAIN, VAL, TEST, WF FOLDS)
    # ---------------------------------------------------------
    dist_rows = []
    # Official splits
    for sp in ["TRAIN", "VAL", "TEST"]:
        sub = df[df["Split"] == sp]
        vc = sub["Target_3Class"].value_counts()
        tot = len(sub)
        dn, ne, up = int(vc.get("DOWN", 0)), int(vc.get("NEUTRAL", 0)), int(vc.get("UP", 0))
        dist_rows.append({
            "partition_type": "Official Split",
            "partition_name": sp,
            "date_range": f"{sub['Date'].min()}..{sub['Date'].max()}",
            "total_samples": tot,
            "down_count": dn,
            "down_pct": round(dn / tot * 100, 2),
            "neutral_count": ne,
            "neutral_pct": round(ne / tot * 100, 2),
            "up_count": up,
            "up_pct": round(up / tot * 100, 2),
        })

    # Walk-Forward Folds (Train & Val slices)
    for _, frow in wf_df.iterrows():
        fname = frow["fold_name"]
        for role, s_d, e_d in [
            (f"{fname} [Train]", frow["train_start_date"], frow["train_end_date"]),
            (f"{fname} [Val]", frow["val_start_date"], frow["val_end_date"]),
        ]:
            sub = df[(df["Date"] >= s_d) & (df["Date"] <= e_d)]
            vc = sub["Target_3Class"].value_counts()
            tot = len(sub)
            dn, ne, up = int(vc.get("DOWN", 0)), int(vc.get("NEUTRAL", 0)), int(vc.get("UP", 0))
            dist_rows.append({
                "partition_type": "Walk-Forward Slice",
                "partition_name": role,
                "date_range": f"{s_d}..{e_d}",
                "total_samples": tot,
                "down_count": dn,
                "down_pct": round(dn / tot * 100, 2),
                "neutral_count": ne,
                "neutral_pct": round(ne / tot * 100, 2),
                "up_count": up,
                "up_pct": round(up / tot * 100, 2),
            })

    dist_df = pd.DataFrame(dist_rows)
    dist_df.to_csv(os.path.join(DIAG_DIR, "class_distribution_by_period.csv"), index=False)

    # Statistical Tests (Chi-square on contingency tables)
    def run_chi2(splits_list: list[str], label: str) -> dict:
        ct = pd.crosstab(df[df["Split"].isin(splits_list)]["Split"], df[df["Split"].isin(splits_list)]["Target_3Class_Num"])
        chi2, pval, dof, _ = stats.chi2_contingency(ct)
        n = ct.to_numpy().sum()
        k = min(ct.shape) - 1
        cramers_v = float(np.sqrt(chi2 / (n * k)))
        return {"comparison": label, "chi2_stat": float(chi2), "dof": int(dof), "p_value": float(pval), "cramers_v": cramers_v}

    chi2_tests = [
        run_chi2(["TRAIN", "VAL", "TEST"], "All Splits (TRAIN vs VAL vs TEST)"),
        run_chi2(["TRAIN", "VAL"], "TRAIN vs VAL"),
        run_chi2(["VAL", "TEST"], "VAL vs TEST"),
        run_chi2(["TRAIN", "TEST"], "TRAIN vs TEST"),
    ]
    chi2_df = pd.DataFrame(chi2_tests)
    chi2_df.to_csv(os.path.join(DIAG_DIR, "class_distribution_chi2_tests.csv"), index=False)

    # ---------------------------------------------------------
    # 2. TARGET THRESHOLD & FEATURE DRIFT INVESTIGATION
    # ---------------------------------------------------------
    vars_to_inspect = ["Vol_20D", "Threshold_5D", "Forward_Return_5D", "BB_Width", "ATR_Pct_14", "IndiaVIX_Close"]
    stat_rows = []
    shift_rows = []

    for col in vars_to_inspect:
        slices = {
            "TRAIN": df[df["Split"] == "TRAIN"][col].to_numpy(),
            "VAL": df[df["Split"] == "VAL"][col].to_numpy(),
            "TEST": df[df["Split"] == "TEST"][col].to_numpy(),
        }
        for _, frow in wf_df.iterrows():
            fname = frow["fold_name"]
            if "Fold 3" not in fname:
                slices[f"{fname} [Val]"] = df[(df["Date"] >= frow["val_start_date"]) & (df["Date"] <= frow["val_end_date"])][col].to_numpy()

        for sname, arr in slices.items():
            st = desc_stats(arr)
            stat_rows.append({"variable": col, "partition": sname, **st})

        # Shift tests: TRAIN vs VAL, TRAIN vs TEST, VAL vs TEST
        for a_name, b_name in [("TRAIN", "VAL"), ("VAL", "TEST"), ("TRAIN", "TEST")]:
            ks_stat, ks_p = stats.ks_2samp(slices[a_name], slices[b_name])
            mw_stat, mw_p = stats.mannwhitneyu(slices[a_name], slices[b_name], alternative="two-sided")
            shift_rows.append({
                "variable": col,
                "comparison": f"{a_name} vs {b_name}",
                "mean_a": float(np.mean(slices[a_name])),
                "mean_b": float(np.mean(slices[b_name])),
                "median_a": float(np.median(slices[a_name])),
                "median_b": float(np.median(slices[b_name])),
                "ks_stat": float(ks_stat),
                "ks_p_value": float(ks_p),
                "mw_u_stat": float(mw_stat),
                "mw_p_value": float(mw_p),
            })

    # Also inspect abs(Forward_Return_5D) relative to Threshold_5D
    df["Abs_Forward_Return_5D"] = df["Forward_Return_5D"].abs()
    df["Abs_Ret_to_Threshold_Ratio"] = df["Abs_Forward_Return_5D"] / df["Threshold_5D"]
    for sp in ["TRAIN", "VAL", "TEST"]:
        for col in ["Abs_Forward_Return_5D", "Abs_Ret_to_Threshold_Ratio"]:
            st = desc_stats(df[df["Split"] == sp][col].to_numpy())
            stat_rows.append({"variable": col, "partition": sp, **st})

    pd.DataFrame(stat_rows).to_csv(os.path.join(DIAG_DIR, "threshold_and_volatility_stats.csv"), index=False)
    pd.DataFrame(shift_rows).to_csv(os.path.join(DIAG_DIR, "distribution_shift_tests.csv"), index=False)

    # ---------------------------------------------------------
    # 3. FROZEN RF CHAMPION INTERNAL PROBABILITY & TREE ANALYSIS
    # ---------------------------------------------------------
    # Read-only inference using the ALREADY frozen champion_3c_group_a.joblib
    X_ga = df[ga].to_numpy()
    probs = champ3.predict_proba(X_ga)
    preds = champ3.predict(X_ga)

    df["p_DOWN"] = probs[:, 0]
    df["p_NEUTRAL"] = probs[:, 1]
    df["p_UP"] = probs[:, 2]
    df["pred_3c"] = preds

    # Compute class_weight="balanced" weights used on TRAIN
    y3_tr = df[df["Split"] == "TRAIN"]["Target_3Class_Num"].astype(int).to_numpy()
    n_tr = len(y3_tr)
    counts_tr = np.bincount(y3_tr)
    balanced_weights = {c: float(n_tr / (3.0 * counts_tr[c])) for c in [0, 1, 2]}

    prob_rows = []
    for sp in ["TRAIN", "VAL", "TEST"]:
        sub = df[df["Split"] == sp]
        for true_c_label, true_c_num in [("ALL", None), ("DOWN(0)", 0), ("NEUTRAL(1)", 1), ("UP(2)", 2)]:
            s2 = sub if true_c_num is None else sub[sub["Target_3Class_Num"] == true_c_num]
            prob_rows.append({
                "split": sp,
                "true_class_subset": true_c_label,
                "n": int(len(s2)),
                "mean_p_DOWN": float(s2["p_DOWN"].mean()),
                "mean_p_NEUTRAL": float(s2["p_NEUTRAL"].mean()),
                "mean_p_UP": float(s2["p_UP"].mean()),
                "pct_pred_DOWN": float((s2["pred_3c"] == 0).mean() * 100),
                "pct_pred_NEUTRAL": float((s2["pred_3c"] == 1).mean() * 100),
                "pct_pred_UP": float((s2["pred_3c"] == 2).mean() * 100),
            })

    pd.DataFrame(prob_rows).to_csv(os.path.join(DIAG_DIR, "champion_probability_shift.csv"), index=False)

    # Inspect tree split thresholds on Vol_20D, BB_Width, ATR_Pct_14 across all 200 trees
    feat_idx = {f: i for i, f in enumerate(ga)}
    vol_thresh_root_or_top = {f: [] for f in ["Vol_20D", "BB_Width", "ATR_Pct_14"]}
    root_feature_counts = {}
    for est in champ3.estimators_:
        tree = est.tree_
        root_f = ga[tree.feature[0]]
        root_feature_counts[root_f] = root_feature_counts.get(root_f, 0) + 1
        # Collect thresholds at depth 0, 1, 2
        for node_id in range(min(7, tree.node_count)):
            f_i = tree.feature[node_id]
            if f_i >= 0:
                fname = ga[f_i]
                if fname in vol_thresh_root_or_top:
                    vol_thresh_root_or_top[fname].append(float(tree.threshold[node_id]))

    # Analyze model behavior stratified by TRAIN Vol_20D quartiles!
    vol_tr = df[df["Split"] == "TRAIN"]["Vol_20D"].to_numpy()
    vq25, vq50, vq75 = np.percentile(vol_tr, [25, 50, 75])

    def vol_bin(v):
        return np.where(
            v <= vq25, f"Q1_Lowest (<= {vq25:.4f})",
            np.where(v <= vq50, f"Q2 ({vq25:.4f}..{vq50:.4f})",
                     np.where(v <= vq75, f"Q3 ({vq50:.4f}..{vq75:.4f})", f"Q4_Highest (> {vq75:.4f})"))
        )

    df["train_vol_quartile"] = vol_bin(df["Vol_20D"].to_numpy())
    q_rows = []
    for sp in ["TRAIN", "VAL", "TEST"]:
        sub = df[df["Split"] == sp]
        for qlabel, qgrp in sub.groupby("train_vol_quartile"):
            true_ne = qgrp[qgrp["Target_3Class_Num"] == 1]
            ne_recall = float((true_ne["pred_3c"] == 1).mean() * 100) if len(true_ne) > 0 else np.nan
            q_rows.append({
                "split": sp,
                "train_vol_quartile": qlabel,
                "n": int(len(qgrp)),
                "share_of_split_pct": round(len(qgrp) / len(sub) * 100, 2),
                "true_neutral_pct": round((qgrp["Target_3Class_Num"] == 1).mean() * 100, 2),
                "pred_neutral_pct": round((qgrp["pred_3c"] == 1).mean() * 100, 2),
                "neutral_recall_pct": round(ne_recall, 2),
                "mean_p_DOWN": round(float(qgrp["p_DOWN"].mean()), 4),
                "mean_p_NEUTRAL": round(float(qgrp["p_NEUTRAL"].mean()), 4),
                "mean_p_UP": round(float(qgrp["p_UP"].mean()), 4),
            })

    pd.DataFrame(q_rows).to_csv(os.path.join(DIAG_DIR, "vol_quartile_behavior.csv"), index=False)

    # Per-stock NEUTRAL recall & prediction shift (VAL vs TEST)
    stock_diag = []
    for sym in sorted(df["Symbol"].unique()):
        row = {"Symbol": sym}
        for sp in ["VAL", "TEST"]:
            sub = df[(df["Split"] == sp) & (df["Symbol"] == sym)]
            true_ne = sub[sub["Target_3Class_Num"] == 1]
            row[f"{sp}_vol20d_mean"] = round(float(sub["Vol_20D"].mean()), 5)
            row[f"{sp}_thresh5d_mean"] = round(float(sub["Threshold_5D"].mean()), 5)
            row[f"{sp}_true_neutral_pct"] = round(float((sub["Target_3Class_Num"] == 1).mean() * 100), 2)
            row[f"{sp}_pred_neutral_pct"] = round(float((sub["pred_3c"] == 1).mean() * 100), 2)
            row[f"{sp}_neutral_recall_pct"] = round(float((true_ne["pred_3c"] == 1).mean() * 100), 2)
            row[f"{sp}_mean_p_NEUTRAL"] = round(float(sub["p_NEUTRAL"].mean()), 4)
        row["neutral_recall_drop_pp"] = round(row["TEST_neutral_recall_pct"] - row["VAL_neutral_recall_pct"], 2)
        stock_diag.append(row)

    pd.DataFrame(stock_diag).to_csv(os.path.join(DIAG_DIR, "per_stock_neutral_collapse.csv"), index=False)

    # Save summary JSON for quick reference
    summary = {
        "balanced_class_weights_on_TRAIN": balanced_weights,
        "train_vol_quartiles": {"q25": float(vq25), "q50": float(vq50), "q75": float(vq75)},
        "rf_root_split_counts": root_feature_counts,
        "rf_top_depth_median_thresholds": {k: (float(np.median(v)) if v else None) for k, v in vol_thresh_root_or_top.items()},
    }
    with open(os.path.join(DIAG_DIR, "diagnostic_summary.json"), "w") as f:
        json.dump(summary, f, indent=2)

    print("Diagnostic CSVs saved successfully!")
    print("\n--- Class Distributions ---")
    print(dist_df.to_string(index=False))
    print("\n--- Chi-Square Tests ---")
    print(chi2_df.to_string(index=False))
    print("\n--- Vol_20D & Threshold_5D Stats ---")
    print(pd.DataFrame(stat_rows)[pd.DataFrame(stat_rows)["variable"].isin(["Vol_20D", "Threshold_5D", "Abs_Forward_Return_5D", "Abs_Ret_to_Threshold_Ratio", "IndiaVIX_Close"])].to_string(index=False))
    print("\n--- RF Probabilities & Predictions by Split ---")
    print(pd.DataFrame(prob_rows)[pd.DataFrame(prob_rows)["true_class_subset"] == "ALL"].to_string(index=False))
    print("\n--- Behavior by TRAIN Vol_20D Quartile ---")
    print(pd.DataFrame(q_rows).to_string(index=False))
    print("\n--- Per-Stock NEUTRAL Collapse ---")
    print(pd.DataFrame(stock_diag).to_string(index=False))
    print("\n--- RF Root Split Counts & Top Thresholds ---")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
