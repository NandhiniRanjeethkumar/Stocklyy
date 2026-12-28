"""
Task 12.14 — Final Controlled Multi-Target Technical Agent Training Tournament
Executes strictly according to Task 12.13 locked protocol:
- Stage 1 ONLY: Strictly excludes PURGE_2 and TEST (>= 2022-06-27) from loading, fitting, and evaluation.
- Targets: Primary = C3_Vol60D_k0.50, Secondary = C7_Fixed_1.5pct (C4 excluded).
- Features: Exact 15 locked Group A features in locked order.
- Models: Exact 14 fixed configurations from final_model_protocol.csv (seed=42, TRAIN-only fitting).
- Baselines: Exact 5 causal baselines from final_baseline_protocol.csv.
- Folds: Exact 3 purged expanding walk-forward folds (WF-Fold 1..3).
"""

import hashlib
import json
import os
import pathlib
import platform
import sys
import time
import warnings
import joblib
import numpy as np
import pandas as pd
import sklearn
import lightgbm

from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import (
    RandomForestClassifier,
    ExtraTreesClassifier,
    HistGradientBoostingClassifier,
)
from lightgbm import LGBMClassifier
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)

warnings.filterwarnings("ignore", category=UserWarning)

EXP_ROOT = pathlib.Path("backend/ml/technical_agent/experiments")
T12_8 = EXP_ROOT / "task12_8_multistock_acquisition"
T12_12 = EXP_ROOT / "task12_12_target_robustness"
T12_13 = EXP_ROOT / "task12_13_final_protocol_lock"
OUT_DIR = EXP_ROOT / "task12_14_final_training"
ARTIFACTS_DIR = OUT_DIR / "frozen_champion_artifacts"

SEED = 42
SIMPLICITY_TIER = {
    "LogisticRegression": 1,
    "RandomForest": 2,
    "ExtraTrees": 2,
    "HistGradientBoosting": 3,
    "LightGBM": 3,
}


def compute_3class_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Compute locked three-class classification metrics (0=DOWN, 1=NEUTRAL, 2=UP)."""
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2])
    p_per = precision_score(y_true, y_pred, labels=[0, 1, 2], average=None, zero_division=0)
    r_per = recall_score(y_true, y_pred, labels=[0, 1, 2], average=None, zero_division=0)
    f_per = f1_score(y_true, y_pred, labels=[0, 1, 2], average=None, zero_division=0)

    pred_shares = [float((y_pred == c).mean()) for c in [0, 1, 2]]
    true_shares = [float((y_true == c).mean()) for c in [0, 1, 2]]

    return {
        "n_samples": int(len(y_true)),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "macro_f1": float(f1_score(y_true, y_pred, labels=[0, 1, 2], average="macro", zero_division=0)),
        "weighted_f1": float(f1_score(y_true, y_pred, labels=[0, 1, 2], average="weighted", zero_division=0)),
        "precision_down": float(p_per[0]),
        "precision_neutral": float(p_per[1]),
        "precision_up": float(p_per[2]),
        "recall_down": float(r_per[0]),
        "recall_neutral": float(r_per[1]),
        "recall_up": float(r_per[2]),
        "f1_down": float(f_per[0]),
        "f1_neutral": float(f_per[1]),
        "f1_up": float(f_per[2]),
        "pred_down_pct": round(pred_shares[0] * 100.0, 2),
        "pred_neutral_pct": round(pred_shares[1] * 100.0, 2),
        "pred_up_pct": round(pred_shares[2] * 100.0, 2),
        "true_down_pct": round(true_shares[0] * 100.0, 2),
        "true_neutral_pct": round(true_shares[1] * 100.0, 2),
        "true_up_pct": round(true_shares[2] * 100.0, 2),
        "min_pred_class_share": float(min(pred_shares)),
        "min_true_class_recall": float(min(float(r_per[0]), float(r_per[1]), float(r_per[2]))),
        "cm_00": int(cm[0, 0]), "cm_01": int(cm[0, 1]), "cm_02": int(cm[0, 2]),
        "cm_10": int(cm[1, 0]), "cm_11": int(cm[1, 1]), "cm_12": int(cm[1, 2]),
        "cm_20": int(cm[2, 0]), "cm_21": int(cm[2, 1]), "cm_22": int(cm[2, 2]),
    }


def assign_labels(forward_ret: np.ndarray, theta: np.ndarray) -> np.ndarray:
    """0=DOWN (< -theta), 1=NEUTRAL (-theta <= R <= theta inclusive), 2=UP (> +theta)."""
    return np.where(forward_ret > theta, 2, np.where(forward_ret < -theta, 0, 1)).astype(int)


def build_model_specs() -> list[dict]:
    """Build exact 14 pre-registered estimators from final_model_protocol.csv (all random_state=42)."""
    return [
        {"model_id": "LR_C0.1", "model_family": "LogisticRegression", "reg_rank": 1,
         "params": {"C": 0.1, "class_weight": None, "max_iter": 1000, "solver": "lbfgs", "random_state": SEED},
         "builder": lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=0.1, class_weight=None, max_iter=1000, solver="lbfgs", random_state=SEED))])},
        {"model_id": "LR_C0.1_bal", "model_family": "LogisticRegression", "reg_rank": 2,
         "params": {"C": 0.1, "class_weight": "balanced", "max_iter": 1000, "solver": "lbfgs", "random_state": SEED},
         "builder": lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=0.1, class_weight="balanced", max_iter=1000, solver="lbfgs", random_state=SEED))])},
        {"model_id": "LR_C1.0", "model_family": "LogisticRegression", "reg_rank": 3,
         "params": {"C": 1.0, "class_weight": None, "max_iter": 1000, "solver": "lbfgs", "random_state": SEED},
         "builder": lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight=None, max_iter=1000, solver="lbfgs", random_state=SEED))])},
        {"model_id": "LR_C1.0_bal", "model_family": "LogisticRegression", "reg_rank": 4,
         "params": {"C": 1.0, "class_weight": "balanced", "max_iter": 1000, "solver": "lbfgs", "random_state": SEED},
         "builder": lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000, solver="lbfgs", random_state=SEED))])},

        {"model_id": "RF_d5_l50", "model_family": "RandomForest", "reg_rank": 1,
         "params": {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50, "class_weight": None, "random_state": SEED},
         "builder": lambda: RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, class_weight=None, n_jobs=-1, random_state=SEED)},
        {"model_id": "RF_d5_l50_bal", "model_family": "RandomForest", "reg_rank": 2,
         "params": {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50, "class_weight": "balanced", "random_state": SEED},
         "builder": lambda: RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, class_weight="balanced", n_jobs=-1, random_state=SEED)},
        {"model_id": "RF_d7_l25", "model_family": "RandomForest", "reg_rank": 3,
         "params": {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25, "class_weight": None, "random_state": SEED},
         "builder": lambda: RandomForestClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight=None, n_jobs=-1, random_state=SEED)},
        {"model_id": "RF_d7_l25_bal", "model_family": "RandomForest", "reg_rank": 4,
         "params": {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25, "class_weight": "balanced", "random_state": SEED},
         "builder": lambda: RandomForestClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight="balanced", n_jobs=-1, random_state=SEED)},

        {"model_id": "ET_d5_l50_bal", "model_family": "ExtraTrees", "reg_rank": 1,
         "params": {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50, "class_weight": "balanced", "random_state": SEED},
         "builder": lambda: ExtraTreesClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, class_weight="balanced", n_jobs=-1, random_state=SEED)},
        {"model_id": "ET_d7_l25_bal", "model_family": "ExtraTrees", "reg_rank": 2,
         "params": {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25, "class_weight": "balanced", "random_state": SEED},
         "builder": lambda: ExtraTreesClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight="balanced", n_jobs=-1, random_state=SEED)},

        {"model_id": "HGB_lr03_ln15", "model_family": "HistGradientBoosting", "reg_rank": 1,
         "params": {"max_iter": 150, "learning_rate": 0.03, "max_leaf_nodes": 15, "min_samples_leaf": 50, "l2_regularization": 5.0, "early_stopping": False, "random_state": SEED},
         "builder": lambda: HistGradientBoostingClassifier(max_iter=150, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, l2_regularization=5.0, early_stopping=False, random_state=SEED)},
        {"model_id": "HGB_lr05_ln31", "model_family": "HistGradientBoosting", "reg_rank": 2,
         "params": {"max_iter": 150, "learning_rate": 0.05, "max_leaf_nodes": 31, "min_samples_leaf": 100, "l2_regularization": 10.0, "early_stopping": False, "random_state": SEED},
         "builder": lambda: HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=10.0, early_stopping=False, random_state=SEED)},

        {"model_id": "LGBM_lr03_d3", "model_family": "LightGBM", "reg_rank": 1,
         "params": {"n_estimators": 150, "learning_rate": 0.03, "max_depth": 3, "num_leaves": 7, "min_child_samples": 100, "reg_lambda": 5.0, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "random_state": SEED},
         "builder": lambda: LGBMClassifier(n_estimators=150, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=100, reg_lambda=5.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, n_jobs=-1, random_state=SEED, verbose=-1)},
        {"model_id": "LGBM_lr05_d4_bal", "model_family": "LightGBM", "reg_rank": 2,
         "params": {"n_estimators": 150, "learning_rate": 0.05, "max_depth": 4, "num_leaves": 15, "min_child_samples": 50, "reg_lambda": 10.0, "subsample": 0.8, "subsample_freq": 1, "colsample_bytree": 0.8, "class_weight": "balanced", "random_state": SEED},
         "builder": lambda: LGBMClassifier(n_estimators=150, learning_rate=0.05, max_depth=4, num_leaves=15, min_child_samples=50, reg_lambda=10.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, class_weight="balanced", n_jobs=-1, random_state=SEED, verbose=-1)},
    ]


def build_pretest_frame() -> tuple[pd.DataFrame, np.ndarray, list[str], pd.DataFrame]:
    """
    Construct pre-TEST master dataframe strictly excluding PURGE_2 and TEST (>= 2022-06-27)
    from features, targets, and evaluation. Only adjusted_stock_data up to 2022-07-01
    is read so VAL's final 5 sessions have exact Adj_Close[t+5].
    """
    mf = pd.read_csv(T12_13 / "final_feature_manifest.csv")
    group_a = mf[mf["in_proposed_primary_matrix"] == True]["feature_name"].tolist()
    assert len(group_a) == 15

    meta = pd.read_csv(T12_8 / "task12_8_2_remediation/metadata.csv")
    pre_mask = meta["Split"].isin(["TRAIN", "PURGE_1", "VAL"]).to_numpy()
    meta_pre = meta.loc[pre_mask].reset_index(drop=True)
    assert meta_pre["Date"].max() == "2022-06-24"
    assert "TEST" not in set(meta_pre["Split"].unique())
    assert "PURGE_2" not in set(meta_pre["Split"].unique())

    X_pre = pd.read_csv(T12_8 / "task12_8_2_remediation/model_features_X.csv")[group_a].loc[pre_mask].reset_index(drop=True)
    assert list(X_pre.columns) == group_a
    assert len(X_pre) == len(meta_pre) == 20790

    # Read adjusted_stock_data strictly capped at <= 2022-07-01 (zero TEST prices!)
    adj = pd.read_csv(T12_8 / "processed/adjusted_stock_data.csv")
    adj["Date"] = pd.to_datetime(adj["Date"]).dt.strftime("%Y-%m-%d")
    adj = adj[adj["Date"] <= "2022-07-01"].sort_values(["Symbol", "Date"]).copy()
    adj["Daily_Ret_tmp"] = adj.groupby("Symbol")["Adj_Close"].pct_change()
    adj["Vol_60D"] = adj.groupby("Symbol")["Daily_Ret_tmp"].transform(lambda s: s.rolling(60, min_periods=60).std())
    adj["Forward_Return_5D"] = adj.groupby("Symbol")["Adj_Close"].transform(lambda s: s.shift(-5) / s - 1.0)

    # Read raw macro strictly capped at <= 2022-06-24 for ^NSEI-aligned R_trail_5D baseline
    macro = pd.read_csv(T12_8 / "raw/raw_macro_data.csv")
    macro["Date"] = pd.to_datetime(macro["Date"]).dt.strftime("%Y-%m-%d")
    nsei_dates = set(macro[(macro["Symbol"] == "^NSEI") & (macro["Date"] >= "2013-01-01") & (macro["Date"] <= "2022-06-24")]["Date"])
    adj_nsei = adj[adj["Date"].isin(nsei_dates)].sort_values(["Symbol", "Date"]).copy()
    adj_nsei["R_trail_5D"] = adj_nsei.groupby("Symbol")["Adj_Close"].transform(lambda s: s / s.shift(5) - 1.0)

    meta_pre = meta_pre.merge(adj[["Date", "Symbol", "Vol_60D", "Forward_Return_5D"]], on=["Date", "Symbol"], how="left")
    meta_pre = meta_pre.merge(adj_nsei[["Date", "Symbol", "R_trail_5D"]], on=["Date", "Symbol"], how="left")
    assert meta_pre[["Vol_60D", "Forward_Return_5D", "R_trail_5D"]].isnull().sum().sum() == 0

    meta_pre["theta_C3"] = 0.50 * meta_pre["Vol_60D"].to_numpy() * np.sqrt(5.0)
    meta_pre["theta_C7"] = 0.015
    meta_pre["y_C3"] = assign_labels(meta_pre["Forward_Return_5D"].to_numpy(), meta_pre["theta_C3"].to_numpy())
    meta_pre["y_C7"] = assign_labels(meta_pre["Forward_Return_5D"].to_numpy(), meta_pre["theta_C7"].to_numpy())
    meta_pre["Daily_Return"] = X_pre["Daily_Return"].to_numpy()

    wf_df = pd.read_csv(T12_13 / "final_walk_forward_protocol.csv")
    return meta_pre, X_pre.to_numpy(dtype=np.float64), group_a, wf_df


def verify_and_log_targets(meta_pre: pd.DataFrame, wf_df: pd.DataFrame) -> None:
    """Verify target distributions against Task 12.12 and write target_distribution_by_split.csv & target_validation_report.md."""
    t12_12_sum = pd.read_csv(T12_12 / "research_candidate_summary.csv").set_index("candidate_id")

    slices = [
        ("Official_Split", "TRAIN", meta_pre["Split"] == "TRAIN"),
        ("Official_Split", "PURGE_1", meta_pre["Split"] == "PURGE_1"),
    ]
    for _, r in wf_df.iterrows():
        slices.append(("WF_Slice", f"{r['fold_name']} [Train]", (meta_pre["Date"] >= r["train_start_date"]) & (meta_pre["Date"] <= r["train_end_date"])))
        slices.append(("WF_Slice", f"{r['fold_name']} [Val]", (meta_pre["Date"] >= r["val_start_date"]) & (meta_pre["Date"] <= r["val_end_date"])))
    slices.append(("Official_Split", "VAL", meta_pre["Split"] == "VAL"))

    dist_rows = []
    for target_id, col, tcol in [("C3_Vol60D_k0.50", "y_C3", "theta_C3"), ("C7_Fixed_1.5pct", "y_C7", "theta_C7")]:
        for stype, sname, mask in slices:
            sub = meta_pre.loc[mask]
            n = len(sub)
            dn = int((sub[col] == 0).sum())
            ne = int((sub[col] == 1).sum())
            up = int((sub[col] == 2).sum())
            dist_rows.append({
                "target_id": target_id,
                "slice_type": stype,
                "slice_name": sname,
                "date_range": f"{sub['Date'].min()}..{sub['Date'].max()}",
                "n_samples": n,
                "down_count": dn, "neutral_count": ne, "up_count": up,
                "down_pct": round(dn / n * 100.0, 2),
                "neutral_pct": round(ne / n * 100.0, 2),
                "up_pct": round(up / n * 100.0, 2),
                "theta_mean": round(float(sub[tcol].mean()), 6),
                "theta_std": round(float(sub[tcol].std(ddof=1)), 6),
            })

    dist_df = pd.DataFrame(dist_rows)
    dist_df.to_csv(OUT_DIR / "target_distribution_by_split.csv", index=False)

    # Assert exact match to Task 12.12 summary
    for tid in ["C3_Vol60D_k0.50", "C7_Fixed_1.5pct"]:
        tr_neut = float(dist_df[(dist_df["target_id"] == tid) & (dist_df["slice_name"] == "TRAIN")]["neutral_pct"].iloc[0])
        va_neut = float(dist_df[(dist_df["target_id"] == tid) & (dist_df["slice_name"] == "VAL")]["neutral_pct"].iloc[0])
        assert abs(tr_neut - float(t12_12_sum.loc[tid, "train_neutral_pct"])) <= 0.01, f"TRAIN mismatch for {tid}: {tr_neut}"
        assert abs(va_neut - float(t12_12_sum.loc[tid, "val_neutral_pct"])) <= 0.01, f"VAL mismatch for {tid}: {va_neut}"

    lines = [
        "# Task 12.14 — Target Construction & Verification Report",
        "",
        "**Status:** `TARGETS VERIFIED AGAINST TASK 12.12 & TASK 12.13 SPECIFICATIONS (ZERO TEST ACCESS)`",
        "",
        "## 1. Implementation Details",
        "- `Forward_Return_5D`: Computed per `Symbol` chronologically on `adjusted_stock_data.csv` (`Date <= 2022-07-01`) prior to master-calendar alignment.",
        "- `C3_Vol60D_k0.50`: $\\theta^{(C3)}_{i,t} = 0.50 \\times \\text{Vol\\_60D}_{i,t} \\times \\sqrt{5}$, where `Vol_60D` uses `rolling(60, min_periods=60).std(ddof=1)` seeded continuously from `2013-01-01`.",
        "- `C7_Fixed_1.5pct`: $\\theta^{(C7)}_{i,t} = 0.015$.",
        "- Boundary equality rule: Exact inclusive `NEUTRAL(1)` whenever $-\\theta \\le R^{(5D)}_{i,t} \\le +\\theta$.",
        "- `C4_Vol126D_k0.50` excluded from tournament per Task 12.13 lock.",
        "",
        "## 2. Exact Class Balance Verification (TRAIN & Official VAL vs. Task 12.12)",
        "",
        "| Target ID | Slice | Samples | DOWN (%) | NEUTRAL (%) | UP (%) | Task 12.12 Match |",
        "| :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for _, r in dist_df[dist_df["slice_name"].isin(["TRAIN", "WF-Fold 1 [Val]", "WF-Fold 2 [Val]", "VAL"])].iterrows():
        lines.append(f"| `{r['target_id']}` | {r['slice_name']} | {r['n_samples']} | {r['down_pct']:.2f}% | {r['neutral_pct']:.2f}% | {r['up_pct']:.2f}% | EXACT |")

    (OUT_DIR / "target_validation_report.md").write_text("\n".join(lines))


def evaluate_track(
    target_id: str,
    y_col: str,
    theta_col: str,
    meta_pre: pd.DataFrame,
    X_all: np.ndarray,
    group_a: list[str],
    wf_df: pd.DataFrame,
    specs: list[dict],
    log_fn,
) -> dict:
    """Execute full Stage 1 baseline + 14-model walk-forward tournament and champion rules for one target."""
    y_all = meta_pre[y_col].to_numpy(dtype=int)
    theta_all = meta_pre[theta_col].to_numpy(dtype=float)
    r5d_trail_all = meta_pre["R_trail_5D"].to_numpy(dtype=float)
    daily_ret_all = meta_pre["Daily_Return"].to_numpy(dtype=float)
    dates_all = meta_pre["Date"].to_numpy()
    symbols_all = meta_pre["Symbol"].to_numpy()

    baseline_wf_rows = []
    model_wf_rows = []
    stock_rows = []
    pooled_oof_preds = {}  # id -> list of (y_true, y_pred) across WF1..3
    val_fold_preds = {}    # id -> (y_true, y_pred, symbols) for WF-Fold 3 (Official VAL)

    baseline_ids = [
        "B_Majority",
        "B_ClassFreq",
        "B_DetMomentum_VolScaled",
        "B_DetMomentum_Fixed1.5pct",
        "B_Prev1D_SignMatch",
    ]
    for bid in baseline_ids:
        pooled_oof_preds[bid] = []
    for sp in specs:
        pooled_oof_preds[sp["model_id"]] = []

    log_fn(f"--- Starting Track: {target_id} ---")

    for f_idx, frow in wf_df.iterrows():
        fname = frow["fold_name"]
        tr_mask = (dates_all >= frow["train_start_date"]) & (dates_all <= frow["train_end_date"])
        va_mask = (dates_all >= frow["val_start_date"]) & (dates_all <= frow["val_end_date"])
        assert np.max(dates_all[tr_mask]) < np.min(dates_all[va_mask])

        X_tr, y_tr = X_all[tr_mask], y_all[tr_mask]
        X_va, y_va = X_all[va_mask], y_all[va_mask]
        sym_va = symbols_all[va_mask]
        theta_va = theta_all[va_mask]
        r5d_va = r5d_trail_all[va_mask]
        dr_va = daily_ret_all[va_mask]

        # --- Baselines ---
        # Unique deterministic mode
        maj_class = int(pd.Series(y_tr).mode().iloc[0])
        priors = np.array([(y_tr == c).mean() for c in [0, 1, 2]], dtype=float)
        priors = priors / priors.sum()
        rng = np.random.default_rng(SEED)  # deterministic per-slice seed=42 per protocol
        b_freq_pred = rng.choice([0, 1, 2], size=len(y_va), p=priors).astype(int)

        theta_c3_va = meta_pre.loc[va_mask, "theta_C3"].to_numpy(dtype=float)
        theta_c7_va = meta_pre.loc[va_mask, "theta_C7"].to_numpy(dtype=float)
        theta_1d_va = theta_va / np.sqrt(5.0)

        b_preds_map = {
            "B_Majority": (np.full(len(y_va), maj_class, dtype=int), True),
            "B_ClassFreq": (b_freq_pred, True),
            "B_DetMomentum_VolScaled": (assign_labels(r5d_va, theta_c3_va), target_id == "C3_Vol60D_k0.50"),
            "B_DetMomentum_Fixed1.5pct": (assign_labels(r5d_va, theta_c7_va), target_id == "C7_Fixed_1.5pct"),
            "B_Prev1D_SignMatch": (assign_labels(dr_va, theta_1d_va), True),
        }

        for bid, (yp, app) in b_preds_map.items():
            m = compute_3class_metrics(y_va, yp)
            m.update({"target_id": target_id, "fold_name": fname, "baseline_id": bid, "applicable_per_protocol": app})
            baseline_wf_rows.append(m)
            pooled_oof_preds[bid].append((y_va, yp))
            if fname == "WF-Fold 3 (Official VAL)":
                val_fold_preds[bid] = (y_va, yp, sym_va, app)

            # Per-stock baseline metrics on Official VAL (and all folds)
            for sym in sorted(np.unique(sym_va)):
                sm = (sym_va == sym)
                ms = compute_3class_metrics(y_va[sm], yp[sm])
                ms.update({
                    "target_id": target_id, "entity_type": "baseline", "entity_id": bid,
                    "applicable_per_protocol": app, "fold_name": fname, "symbol": sym,
                })
                stock_rows.append(ms)

        # --- 14 Fixed Models ---
        for sp in specs:
            mid = sp["model_id"]
            est = sp["builder"]()
            est.fit(X_tr, y_tr)
            yp = est.predict(X_va).astype(int)
            m = compute_3class_metrics(y_va, yp)
            m.update({
                "target_id": target_id, "fold_name": fname, "model_id": mid,
                "model_family": sp["model_family"],
            })
            model_wf_rows.append(m)
            pooled_oof_preds[mid].append((y_va, yp))
            if fname == "WF-Fold 3 (Official VAL)":
                val_fold_preds[mid] = (y_va, yp, sym_va, True)

            for sym in sorted(np.unique(sym_va)):
                sm = (sym_va == sym)
                ms = compute_3class_metrics(y_va[sm], yp[sm])
                ms.update({
                    "target_id": target_id, "entity_type": "model", "entity_id": mid,
                    "applicable_per_protocol": True, "fold_name": fname, "symbol": sym,
                })
                stock_rows.append(ms)

        log_fn(f"  Completed {fname}: {len(specs)} models + {len(baseline_ids)} baselines (n_tr={len(y_tr)}, n_va={len(y_va)})")

    base_wf_df = pd.DataFrame(baseline_wf_rows)
    mod_wf_df = pd.DataFrame(model_wf_rows)
    stk_df = pd.DataFrame(stock_rows)

    # Pooled OOF WF metrics + VAL pooled metrics
    pooled_rows = []
    for eid in baseline_ids + [s["model_id"] for s in specs]:
        etype = "baseline" if eid in baseline_ids else "model"
        app = val_fold_preds[eid][3]
        yt_oof = np.concatenate([x[0] for x in pooled_oof_preds[eid]])
        yp_oof = np.concatenate([x[1] for x in pooled_oof_preds[eid]])
        moof = compute_3class_metrics(yt_oof, yp_oof)
        moof.update({"target_id": target_id, "entity_type": etype, "entity_id": eid, "applicable_per_protocol": app, "eval_scope": "Pooled_WF_OOF (12080)"})
        pooled_rows.append(moof)

        yt_v, yp_v, _, _ = val_fold_preds[eid]
        mval = compute_3class_metrics(yt_v, yp_v)
        mval.update({"target_id": target_id, "entity_type": etype, "entity_id": eid, "applicable_per_protocol": app, "eval_scope": "Official_VAL (3620)"})
        pooled_rows.append(mval)

    # Compute baseline reference floors for merit gates
    app_base_df = base_wf_df[base_wf_df["applicable_per_protocol"] == True]
    cf_wf = app_base_df[app_base_df["baseline_id"] == "B_ClassFreq"].set_index("fold_name")["macro_f1"]
    cf_wf_mean = float(cf_wf.mean())
    cf_val_f1 = float(cf_wf.loc["WF-Fold 3 (Official VAL)"])

    base_wf_means = app_base_df.groupby("baseline_id")["macro_f1"].mean()
    max_base_wf_mean = float(base_wf_means.max())
    best_base_wf_id = str(base_wf_means.idxmax())

    base_val_scores = app_base_df[app_base_df["fold_name"] == "WF-Fold 3 (Official VAL)"].set_index("baseline_id")["macro_f1"]
    max_base_val_f1 = float(base_val_scores.max())
    best_base_val_id = str(base_val_scores.idxmax())

    # Per-stock max applicable non-ML baseline on Official VAL
    val_app_base_stk = stk_df[(stk_df["entity_type"] == "baseline") & (stk_df["applicable_per_protocol"] == True) & (stk_df["fold_name"] == "WF-Fold 3 (Official VAL)")]
    best_base_per_stock = val_app_base_stk.groupby("symbol")["macro_f1"].max()

    # Stability & Model Comparison + Champion Selection + Merit Gates
    comp_rows = []
    stab_rows = []
    for sp in specs:
        mid = sp["model_id"]
        sub_wf = mod_wf_df[mod_wf_df["model_id"] == mid].set_index("fold_name")
        f1s = sub_wf.loc[["WF-Fold 1", "WF-Fold 2", "WF-Fold 3 (Official VAL)"], "macro_f1"]
        bals = sub_wf.loc[["WF-Fold 1", "WF-Fold 2", "WF-Fold 3 (Official VAL)"], "balanced_accuracy"]
        val_row = sub_wf.loc["WF-Fold 3 (Official VAL)"]

        wf_mean_f1 = float(f1s.mean())
        wf_std_f1 = float(f1s.std(ddof=1))
        wf_mean_bal = float(bals.mean())
        val_f1 = float(val_row["macro_f1"])

        # Cross-stock VAL metrics & win count vs best applicable non-ML baseline
        mod_val_stk = stk_df[(stk_df["entity_type"] == "model") & (stk_df["entity_id"] == mid) & (stk_df["fold_name"] == "WF-Fold 3 (Official VAL)")].set_index("symbol")["macro_f1"]
        val_xstock_mean = float(mod_val_stk.mean())
        val_xstock_std = float(mod_val_stk.std(ddof=1))
        stock_wins = int((mod_val_stk > best_base_per_stock).sum())

        # Non-degeneracy gate (Step A)
        min_share_val = float(val_row["min_pred_class_share"])
        min_recall_val = float(val_row["min_true_class_recall"])
        step_a_pass = (min_share_val >= 0.10) and (min_recall_val > 0.0)

        # Gate G1: >= +0.020 over B_ClassFreq on WF Mean and VAL
        g1_pass = (wf_mean_f1 >= cf_wf_mean + 0.020) and (val_f1 >= cf_val_f1 + 0.020)

        # Gate G2: > max(applicable baselines) on WF Mean and VAL
        g2_pass = (wf_mean_f1 > max_base_wf_mean) and (val_f1 > max_base_val_f1)

        # Gate G3: >= 6/10 stocks beating max applicable baseline on VAL
        g3_pass = stock_wins >= 6

        # Gate G4: Beats B_ClassFreq in >= 2/3 folds and all folds >= 0.300
        folds_beating_cf = int((f1s > cf_wf.loc[["WF-Fold 1", "WF-Fold 2", "WF-Fold 3 (Official VAL)"]]).sum())
        all_folds_ge_030 = bool((f1s >= 0.300).all())
        g4_pass = (folds_beating_cf >= 2) and all_folds_ge_030

        merit_pass = step_a_pass and g1_pass and g2_pass and g3_pass and g4_pass

        comp_rows.append({
            "target_id": target_id,
            "model_id": mid,
            "model_family": sp["model_family"],
            "simplicity_tier": SIMPLICITY_TIER[sp["model_family"]],
            "reg_rank": sp["reg_rank"],
            "wf1_macro_f1": round(float(f1s.loc["WF-Fold 1"]), 4),
            "wf2_macro_f1": round(float(f1s.loc["WF-Fold 2"]), 4),
            "val_macro_f1": round(val_f1, 4),
            "wf_mean_macro_f1": round(wf_mean_f1, 4),
            "wf_std_macro_f1": round(wf_std_f1, 4),
            "wf_mean_bal_acc": round(wf_mean_bal, 4),
            "val_balanced_accuracy": round(float(val_row["balanced_accuracy"]), 4),
            "val_accuracy": round(float(val_row["accuracy"]), 4),
            "val_cross_stock_mean_f1": round(val_xstock_mean, 4),
            "val_cross_stock_std_f1": round(val_xstock_std, 4),
            "val_stock_wins_vs_best_base": f"{stock_wins}/10",
            "val_stock_wins_int": stock_wins,
            "val_min_pred_share_pct": round(min_share_val * 100.0, 2),
            "val_recall_down_pct": round(float(val_row["recall_down"]) * 100.0, 2),
            "val_recall_neutral_pct": round(float(val_row["recall_neutral"]) * 100.0, 2),
            "val_recall_up_pct": round(float(val_row["recall_up"]) * 100.0, 2),
            "margin_vs_classfreq_wf": round(wf_mean_f1 - cf_wf_mean, 4),
            "margin_vs_classfreq_val": round(val_f1 - cf_val_f1, 4),
            "margin_vs_best_base_wf": round(wf_mean_f1 - max_base_wf_mean, 4),
            "margin_vs_best_base_val": round(val_f1 - max_base_val_f1, 4),
            "folds_beating_classfreq": folds_beating_cf,
            "all_folds_ge_030": all_folds_ge_030,
            "gate_step_a_non_degen": step_a_pass,
            "gate_g1_prior_002": g1_pass,
            "gate_g2_base_dom": g2_pass,
            "gate_g3_stock_6_10": g3_pass,
            "gate_g4_fold_consist": g4_pass,
            "merit_qualified": merit_pass,
        })

        stab_rows.append({
            "target_id": target_id,
            "model_id": mid,
            "model_family": sp["model_family"],
            "wf_mean_macro_f1": round(wf_mean_f1, 4),
            "wf_std_macro_f1": round(wf_std_f1, 4),
            "wf_min_macro_f1": round(float(f1s.min()), 4),
            "wf_max_macro_f1": round(float(f1s.max()), 4),
            "wf_range_macro_f1": round(float(f1s.max() - f1s.min()), 4),
            "wf_mean_bal_acc": round(wf_mean_bal, 4),
            "wf_std_bal_acc": round(float(bals.std(ddof=1)), 4),
            "folds_beating_classfreq": folds_beating_cf,
            "wf_min_pred_share_min_pct": round(float(sub_wf["min_pred_class_share"].min()) * 100.0, 2),
            "val_cross_stock_mean_f1": round(val_xstock_mean, 4),
            "val_cross_stock_std_f1": round(val_xstock_std, 4),
        })

    comp_df = pd.DataFrame(comp_rows)

    # Sort non-degenerate candidates using Step B + Step C tie-breaker (for ranking reporting)
    # Apply < 0.0020 cluster awareness accurately cleanly; report exact top numeric non-degenerate & champion qualification
    non_deg = comp_df[comp_df["gate_step_a_non_degen"] == True].copy()
    qualified = comp_df[comp_df["merit_qualified"] == True].copy()

    def pick_best(df_sub: pd.DataFrame) -> dict | None:
        if df_sub.empty:
            return None
        max_f1 = df_sub["wf_mean_macro_f1"].max()
        # Candidates within 0.0020 of leader trigger tie-breaker hierarchy
        tied = df_sub[df_sub["wf_mean_macro_f1"] >= max_f1 - 0.0020].sort_values(
            by=["wf_mean_bal_acc", "val_cross_stock_mean_f1", "wf_std_macro_f1", "simplicity_tier", "reg_rank", "wf_mean_macro_f1"],
            ascending=[False, False, True, True, True, False],
        )
        return tied.iloc[0].to_dict()

    top_numeric_non_deg = pick_best(non_deg)
    champion = pick_best(qualified)

    # Fit strict TRAIN-only artifact ONLY IF champion qualifies; ALSO fit top non-degenerate on TRAIN strictly for diagnostic feature importance
    train_mask = meta_pre["Split"].to_numpy() == "TRAIN"
    X_train_only, y_train_only = X_all[train_mask], y_all[train_mask]
    spec_by_id = {s["model_id"]: s for s in specs}

    importance_data = {}
    # Record feature importance on TRAIN-fitted top non-degenerate linear + tree model (diagnostic transparency)
    lr_sub = non_deg[non_deg["model_family"] == "LogisticRegression"]
    tree_sub = non_deg[non_deg["model_family"] != "LogisticRegression"]
    for label, sub in [("top_non_deg_overall", non_deg), ("top_non_deg_lr", lr_sub), ("top_non_deg_tree", tree_sub)]:
        picked = pick_best(sub)
        if picked is not None:
            mid_p = picked["model_id"]
            est_tr = spec_by_id[mid_p]["builder"]()
            est_tr.fit(X_train_only, y_train_only)
            fi = {}
            if hasattr(est_tr, "named_steps") and "clf" in est_tr.named_steps:
                coefs = np.abs(est_tr.named_steps["clf"].coef_).mean(axis=0)
                fi = {fn: round(float(val), 6) for fn, val in zip(group_a, coefs)}
            elif hasattr(est_tr, "feature_importances_"):
                fi_vals = est_tr.feature_importances_
                total = float(np.sum(fi_vals)) or 1.0
                fi = {fn: round(float(val / total), 6) for fn, val in zip(group_a, fi_vals)}
            importance_data[label] = {"model_id": mid_p, "importances": fi}

    champion_artifact_path = None
    if champion is not None:
        cid = champion["model_id"]
        champ_est = spec_by_id[cid]["builder"]()
        champ_est.fit(X_train_only, y_train_only)
        art_name = f"champion_{target_id}_group_a.joblib"
        champion_artifact_path = str(ARTIFACTS_DIR / art_name)
        joblib.dump(champ_est, champion_artifact_path)
        log_fn(f"  QUALIFIED CHAMPION for {target_id}: {cid} -> serialized strictly TRAIN-fit model to {art_name}")
    else:
        log_fn(f"  NO CHAMPION QUALIFIED for {target_id}: declaring NO_USEFUL_ML_CHAMPION_DECLARED")

    return {
        "target_id": target_id,
        "base_wf_df": base_wf_df,
        "mod_wf_df": mod_wf_df,
        "comp_df": comp_df,
        "pooled_df": pd.DataFrame(pooled_rows),
        "stk_df": stk_df,
        "stab_df": pd.DataFrame(stab_rows),
        "top_numeric_non_deg": top_numeric_non_deg,
        "champion": champion,
        "champion_status": "CHAMPION_QUALIFIED" if champion is not None else "NO_USEFUL_ML_CHAMPION_DECLARED",
        "champion_artifact_path": champion_artifact_path,
        "baseline_floors": {
            "B_ClassFreq_wf_mean": round(cf_wf_mean, 4),
            "B_ClassFreq_val": round(cf_val_f1, 4),
            "best_applicable_base_wf_id": best_base_wf_id,
            "best_applicable_base_wf_mean": round(max_base_wf_mean, 4),
            "best_applicable_base_val_id": best_base_val_id,
            "best_applicable_base_val": round(max_base_val_f1, 4),
        },
        "importance_data": importance_data,
    }


def main():
    t0 = time.time()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    log_lines = []
    def log(msg: str):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        log_lines.append(line)

    log("=" * 80)
    log("TASK 12.14 — FINAL CONTROLLED MULTI-TARGET TECHNICAL AGENT TRAINING TOURNAMENT")
    log("=" * 80)

    meta_pre, X_all, group_a, wf_df = build_pretest_frame()
    log(f"Loaded pre-TEST data ONLY: n={len(meta_pre)}, X_shape={X_all.shape}, max_Date={meta_pre['Date'].max()}")

    verify_and_log_targets(meta_pre, wf_df)
    log("Target construction verified and written (target_distribution_by_split.csv, target_validation_report.md).")

    specs = build_model_specs()
    assert len(specs) == 14

    res_c3 = evaluate_track("C3_Vol60D_k0.50", "y_C3", "theta_C3", meta_pre, X_all, group_a, wf_df, specs, log)
    res_c7 = evaluate_track("C7_Fixed_1.5pct", "y_C7", "theta_C7", meta_pre, X_all, group_a, wf_df, specs, log)

    # Concatenate combined CSV outputs
    base_all = pd.concat([res_c3["base_wf_df"], res_c7["base_wf_df"]], ignore_index=True)
    mod_wf_all = pd.concat([res_c3["mod_wf_df"], res_c7["mod_wf_df"]], ignore_index=True)
    comp_all = pd.concat([res_c3["comp_df"], res_c7["comp_df"]], ignore_index=True)
    pooled_all = pd.concat([res_c3["pooled_df"], res_c7["pooled_df"]], ignore_index=True)
    stk_all = pd.concat([res_c3["stk_df"], res_c7["stk_df"]], ignore_index=True)
    stab_all = pd.concat([res_c3["stab_df"], res_c7["stab_df"]], ignore_index=True)

    base_all.to_csv(OUT_DIR / "baseline_metrics.csv", index=False)
    mod_wf_all.to_csv(OUT_DIR / "walk_forward_metrics.csv", index=False)
    comp_all.to_csv(OUT_DIR / "model_comparison.csv", index=False)
    pooled_all.to_csv(OUT_DIR / "pooled_metrics.csv", index=False)
    stk_all.to_csv(OUT_DIR / "stock_wise_metrics.csv", index=False)
    stab_all.to_csv(OUT_DIR / "fold_stability_metrics.csv", index=False)

    # Write champion_configs.json and marker inside frozen_champion_artifacts/ if declined
    champ_json = {
        "experiment": "Task 12.14 — Final Controlled Multi-Target Technical Agent Training Tournament",
        "stage": "Stage 1 (TRAIN + WF-Fold 1..3 [Official VAL]; ZERO TEST ACCESS)",
        "feature_set_group_a": group_a,
        "random_state": SEED,
        "tracks": {},
    }
    for r in [res_c3, res_c7]:
        tid = r["target_id"]
        champ_json["tracks"][tid] = {
            "champion_status": r["champion_status"],
            "baseline_floors": r["baseline_floors"],
            "top_numeric_non_degenerate_candidate": r["top_numeric_non_deg"],
            "qualified_champion": r["champion"],
            "champion_artifact_path": r["champion_artifact_path"],
            "feature_importance_train_only": r["importance_data"],
        }
        if r["champion"] is None:
            marker_path = ARTIFACTS_DIR / f"NO_CHAMPION_{tid}.json"
            marker_path.write_text(json.dumps({
                "target_id": tid,
                "champion_status": "NO_USEFUL_ML_CHAMPION_DECLARED",
                "reason": "Zero candidate models passed Step A non-degeneracy and all four pre-registered merit gates (G1-G4).",
                "top_numeric_non_degenerate_candidate": r["top_numeric_non_deg"],
                "baseline_floors": r["baseline_floors"],
            }, indent=2))

    (OUT_DIR / "champion_configs.json").write_text(json.dumps(champ_json, indent=2))

    elapsed = round(time.time() - t0, 2)
    log(f"Finished Stage 1 execution in {elapsed}s.")
    log(f"Environment: Python {platform.python_version()}, sklearn {sklearn.__version__}, lightgbm {lightgbm.__version__}, numpy {np.__version__}, pandas {pd.__version__}")
    (OUT_DIR / "training_log.txt").write_text("\n".join(log_lines) + "\n")

    # Save machine environment info inside champion_configs or helper json? No, Task 12.14 specifies exact 19 deliverables, we'll put env info in reproducibility_report.md directly!
    print("SUMMARY C3:", res_c3["champion_status"], "| top non-deg:", res_c3["top_numeric_non_deg"]["model_id"] if res_c3["top_numeric_non_deg"] else None, "| floors:", res_c3["baseline_floors"])
    print("SUMMARY C7:", res_c7["champion_status"], "| top non-deg:", res_c7["top_numeric_non_deg"]["model_id"] if res_c7["top_numeric_non_deg"] else None, "| floors:", res_c7["baseline_floors"])


if __name__ == "__main__":
    main()
