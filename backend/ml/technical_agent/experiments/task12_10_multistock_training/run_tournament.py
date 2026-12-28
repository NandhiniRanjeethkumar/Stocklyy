"""
Task 12.10 — Locked Multi-Stock Technical Agent ML Tournament
Strictly implements Task 12.9.1 Final Protocol:
- Phase 2: 7 causal non-ML baselines across TRAIN, WF folds, VAL, and TEST
- Phase 3: Group A (15 features) 5-family expanding purged walk-forward tournament
- Phase 4: Group B (16) and Group C (33) validation-only ablations (ZERO TEST)
- Phase 5: Champion selection with exact non-degeneracy filter & tie-breakers
- Phase 6: Final champion fit strictly on TRAIN only (17,120 rows)
- Phase 7: Isolated single-shot TEST evaluation (2 frozen champions + 7 baselines ONLY)
"""

import json
import os
import time
import warnings
import joblib
import numpy as np
import pandas as pd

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
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
)

warnings.filterwarnings("ignore", category=UserWarning)

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
REM_DIR = os.path.join(BASE_DIR, "task12_8_2_remediation")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
RAW_DIR = os.path.join(BASE_DIR, "raw")
PROTO_DIR = "backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation"
OUT_DIR = "backend/ml/technical_agent/experiments/task12_10_multistock_training"

SEED = 42
FAMILY_SIMPLICITY_RANK = {
    "LogisticRegression": 1,
    "ExtraTrees": 2,
    "RandomForest": 3,
    "HistGradientBoosting": 4,
    "LightGBM": 5,
}


def compute_binary_metrics(y_true: np.ndarray, y_pred: np.ndarray, y_score: np.ndarray | None = None) -> dict:
    """Compute all locked binary evaluation metrics."""
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1])
    tn, fp, fn, tp = [int(v) for v in cm.ravel()]
    n = len(y_true)
    roc = float("nan")
    if y_score is not None and len(np.unique(y_true)) == 2:
        try:
            roc = float(roc_auc_score(y_true, y_score))
        except Exception:
            roc = float("nan")

    pred_up_pct = float((y_pred == 1).mean()) * 100.0
    pred_dn_pct = float((y_pred == 0).mean()) * 100.0
    true_up_pct = float((y_true == 1).mean()) * 100.0
    true_dn_pct = float((y_true == 0).mean()) * 100.0

    return {
        "n_samples": int(n),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "balanced_accuracy": float(balanced_accuracy_score(y_true, y_pred)),
        "precision": float(precision_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, pos_label=1, zero_division=0)),
        "roc_auc": roc,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "tp": tp,
        "pred_up_pct": round(pred_up_pct, 2),
        "pred_down_pct": round(pred_dn_pct, 2),
        "true_up_pct": round(true_up_pct, 2),
        "true_down_pct": round(true_dn_pct, 2),
        "min_pred_class_share": float(min((y_pred == 0).mean(), (y_pred == 1).mean())),
    }


def compute_3class_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> dict:
    """Compute all locked three-class evaluation metrics (0=DOWN, 1=NEUTRAL, 2=UP)."""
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
        "confusion_matrix": cm.tolist(),
    }


def compute_causal_past5d_return(meta_df: pd.DataFrame) -> np.ndarray:
    """
    Clarification C-01: Compute causal trailing 5-session return aligned to ^NSEI calendar
    (2013 ^NSEI dates + 2014-2023 master calendar dates) so TRAIN days 0..3 have exact 2013 lags.
    """
    adj = pd.read_csv(os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv"))
    macro = pd.read_csv(os.path.join(RAW_DIR, "raw_macro_data.csv"))

    adj["Date"] = pd.to_datetime(adj["Date"]).dt.strftime("%Y-%m-%d")
    macro["Date"] = pd.to_datetime(macro["Date"]).dt.strftime("%Y-%m-%d")

    nsei_dates = set(
        macro[(macro["Symbol"] == "^NSEI") & (macro["Date"] >= "2013-01-01") & (macro["Date"] <= "2023-12-31")]["Date"]
    )
    adj_nsei = adj[adj["Date"].isin(nsei_dates)].sort_values(["Symbol", "Date"]).copy()
    adj_nsei["R_trail_5D"] = adj_nsei.groupby("Symbol")["Adj_Close"].transform(lambda s: s / s.shift(5) - 1.0)

    aligned = meta_df[["Date", "Symbol"]].merge(adj_nsei[["Date", "Symbol", "R_trail_5D"]], on=["Date", "Symbol"], how="left")
    if aligned["R_trail_5D"].isnull().any():
        raise ValueError("Nulls detected in causal Past-5D trailing return alignment!")
    return aligned["R_trail_5D"].to_numpy()


def build_candidate_specs() -> list[tuple[str, str, str, dict, callable]]:
    """Return the exact 14 pre-registered model configurations from Task 12.9.1 spec."""
    specs = [
        ("LR_C0.1", "LogisticRegression", "StandardScaler (train-only)", {"C": 0.1, "class_weight": None, "max_iter": 1000},
         lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=0.1, class_weight=None, max_iter=1000, random_state=SEED))])),
        ("LR_C0.1_bal", "LogisticRegression", "StandardScaler (train-only)", {"C": 0.1, "class_weight": "balanced", "max_iter": 1000},
         lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=0.1, class_weight="balanced", max_iter=1000, random_state=SEED))])),
        ("LR_C1.0", "LogisticRegression", "StandardScaler (train-only)", {"C": 1.0, "class_weight": None, "max_iter": 1000},
         lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight=None, max_iter=1000, random_state=SEED))])),
        ("LR_C1.0_bal", "LogisticRegression", "StandardScaler (train-only)", {"C": 1.0, "class_weight": "balanced", "max_iter": 1000},
         lambda: Pipeline([("scaler", StandardScaler()), ("clf", LogisticRegression(C=1.0, class_weight="balanced", max_iter=1000, random_state=SEED))])),

        ("RF_d5_l50", "RandomForest", "None (raw features)", {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50, "class_weight": None},
         lambda: RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, class_weight=None, n_jobs=-1, random_state=SEED)),
        ("RF_d5_l50_bal", "RandomForest", "None (raw features)", {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50, "class_weight": "balanced"},
         lambda: RandomForestClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, class_weight="balanced", n_jobs=-1, random_state=SEED)),
        ("RF_d7_l25", "RandomForest", "None (raw features)", {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25, "class_weight": None},
         lambda: RandomForestClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight=None, n_jobs=-1, random_state=SEED)),
        ("RF_d7_l25_bal", "RandomForest", "None (raw features)", {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25, "class_weight": "balanced"},
         lambda: RandomForestClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, class_weight="balanced", n_jobs=-1, random_state=SEED)),

        ("ET_d5_l50", "ExtraTrees", "None (raw features)", {"n_estimators": 200, "max_depth": 5, "min_samples_leaf": 50},
         lambda: ExtraTreesClassifier(n_estimators=200, max_depth=5, min_samples_leaf=50, n_jobs=-1, random_state=SEED)),
        ("ET_d7_l25", "ExtraTrees", "None (raw features)", {"n_estimators": 200, "max_depth": 7, "min_samples_leaf": 25},
         lambda: ExtraTreesClassifier(n_estimators=200, max_depth=7, min_samples_leaf=25, n_jobs=-1, random_state=SEED)),

        ("HGB_lr03_ln15", "HistGradientBoosting", "None (raw features)", {"max_iter": 150, "learning_rate": 0.03, "max_leaf_nodes": 15, "min_samples_leaf": 50, "l2_regularization": 5.0},
         lambda: HistGradientBoostingClassifier(max_iter=150, learning_rate=0.03, max_leaf_nodes=15, min_samples_leaf=50, l2_regularization=5.0, early_stopping=False, random_state=SEED)),
        ("HGB_lr05_ln31", "HistGradientBoosting", "None (raw features)", {"max_iter": 150, "learning_rate": 0.05, "max_leaf_nodes": 31, "min_samples_leaf": 100, "l2_regularization": 10.0},
         lambda: HistGradientBoostingClassifier(max_iter=150, learning_rate=0.05, max_leaf_nodes=31, min_samples_leaf=100, l2_regularization=10.0, early_stopping=False, random_state=SEED)),

        ("LGBM_lr03_d3", "LightGBM", "None (raw features)", {"n_estimators": 150, "learning_rate": 0.03, "max_depth": 3, "num_leaves": 7, "min_child_samples": 100, "reg_lambda": 5.0, "subsample": 0.8, "colsample_bytree": 0.8},
         lambda: LGBMClassifier(n_estimators=150, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=100, reg_lambda=5.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, n_jobs=-1, random_state=SEED, verbose=-1)),
        ("LGBM_lr05_d4", "LightGBM", "None (raw features)", {"n_estimators": 150, "learning_rate": 0.05, "max_depth": 4, "num_leaves": 15, "min_child_samples": 50, "reg_lambda": 10.0, "subsample": 0.8, "colsample_bytree": 0.8},
         lambda: LGBMClassifier(n_estimators=150, learning_rate=0.05, max_depth=4, num_leaves=15, min_child_samples=50, reg_lambda=10.0, subsample=0.8, subsample_freq=1, colsample_bytree=0.8, n_jobs=-1, random_state=SEED, verbose=-1)),
    ]
    return specs


def eval_baselines_on_slice(
    y5_train: np.ndarray,
    y3_train: np.ndarray,
    y5_eval: np.ndarray,
    y3_eval: np.ndarray,
    daily_ret_eval: np.ndarray,
    r5d_trail_eval: np.ndarray,
    vol20_eval: np.ndarray,
    rng_seed: int,
) -> tuple[list[dict], list[dict], dict, dict]:
    """Evaluate all 7 locked baselines using strictly TrainSlice priors and causal time-t info."""
    # Binary baselines
    maj_5d = int(pd.Series(y5_train).mode().iloc[0])
    prior_up_5d = float((y5_train == 1).mean())

    bin_preds = {
        "B_5D_Majority": (np.full(len(y5_eval), maj_5d, dtype=int), np.full(len(y5_eval), prior_up_5d)),
        "B_5D_AlwaysUP": (np.ones(len(y5_eval), dtype=int), np.ones(len(y5_eval), dtype=float)),
        "B_5D_Prev1D_Mom": ((daily_ret_eval > 0).astype(int), daily_ret_eval),
        "B_5D_Past5D_Mom": ((r5d_trail_eval > 0).astype(int), r5d_trail_eval),
    }

    bin_rows = []
    for bname, (bp, bs) in bin_preds.items():
        m = compute_binary_metrics(y5_eval, bp, bs)
        m["baseline_id"] = bname
        bin_rows.append(m)

    # 3-Class baselines
    maj_3c = int(pd.Series(y3_train).mode().iloc[0])
    theta = 0.5 * vol20_eval * np.sqrt(5.0)
    det_mom = np.where(r5d_trail_eval > theta, 2, np.where(r5d_trail_eval < -theta, 0, 1))
    priors_3c = np.array([(y3_train == c).mean() for c in [0, 1, 2]], dtype=float)
    priors_3c = priors_3c / priors_3c.sum()
    rng = np.random.default_rng(rng_seed)
    freq_draw = rng.choice([0, 1, 2], size=len(y3_eval), p=priors_3c)

    tri_preds = {
        "B_3C_Majority": np.full(len(y3_eval), maj_3c, dtype=int),
        "B_3C_DetMomentum": det_mom.astype(int),
        "B_3C_ClassFreq": freq_draw.astype(int),
    }

    tri_rows = []
    for bname, tp in tri_preds.items():
        m = compute_3class_metrics(y3_eval, tp)
        m["baseline_id"] = bname
        tri_rows.append(m)

    return bin_rows, tri_rows, bin_preds, tri_preds


def per_stock_summary(
    symbols: np.ndarray,
    y_true: np.ndarray,
    y_pred: np.ndarray,
    y_score: np.ndarray | None,
    task_type: str,
    model_or_baseline: str,
    split_name: str,
) -> list[dict]:
    """Compute per-stock metrics for each of the 10 symbols."""
    rows = []
    for sym in sorted(np.unique(symbols)):
        mask = (symbols == sym)
        if task_type == "binary":
            m = compute_binary_metrics(y_true[mask], y_pred[mask], y_score[mask] if y_score is not None else None)
        else:
            m = compute_3class_metrics(y_true[mask], y_pred[mask])
        m["Symbol"] = sym
        m["target"] = "Target_5D" if task_type == "binary" else "Target_3Class"
        m["model_name"] = model_or_baseline
        m["split"] = split_name
        rows.append(m)
    return rows


def run_group_walk_forward(
    group_name: str,
    features: list[str],
    X_all: pd.DataFrame,
    y5: np.ndarray,
    y3: np.ndarray,
    meta: pd.DataFrame,
    wf_df: pd.DataFrame,
    specs: list,
    log_fn,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run all 14 candidate configs across the 3 expanding purged walk-forward folds for Binary & 3-Class."""
    X_mat = X_all[features].to_numpy()
    dates_arr = meta["Date"].to_numpy()
    syms_arr = meta["Symbol"].to_numpy()

    wf_rows = []
    stock_rows = []

    for _, frow in wf_df.iterrows():
        fname = frow["fold_name"]
        tr_mask = (dates_arr >= frow["train_start_date"]) & (dates_arr <= frow["train_end_date"])
        va_mask = (dates_arr >= frow["val_start_date"]) & (dates_arr <= frow["val_end_date"])

        # Double-check purge safety dynamically
        assert not np.any(tr_mask & va_mask), f"Overlap in {fname}!"
        assert dates_arr[tr_mask].max() < frow["purge_start_date"] < frow["purge_end_date"] < dates_arr[va_mask].min()

        X_tr, X_va = X_mat[tr_mask], X_mat[va_mask]
        y5_tr, y5_va = y5[tr_mask], y5[va_mask]
        y3_tr, y3_va = y3[tr_mask], y3[va_mask]
        sym_va = syms_arr[va_mask]

        log_fn(f"  [{group_name}] {fname}: train={X_tr.shape}, val={X_va.shape}")

        for cfg_name, family, prep_desc, params, builder in specs:
            # Binary
            clf5 = builder()
            clf5.fit(X_tr, y5_tr)
            p5 = clf5.predict(X_va)
            s5 = clf5.predict_proba(X_va)[:, 1]
            m5 = compute_binary_metrics(y5_va, p5, s5)

            # Per-stock balanced accuracy on this fold
            st5 = per_stock_summary(sym_va, y5_va, p5, s5, "binary", cfg_name, fname)
            stock_bacc = [r["balanced_accuracy"] for r in st5]

            wf_rows.append({
                "feature_group": group_name,
                "target": "Target_5D",
                "fold": fname,
                "config_name": cfg_name,
                "model_family": family,
                "preprocessing": prep_desc,
                "cross_stock_mean_primary": float(np.mean(stock_bacc)),
                "cross_stock_median_primary": float(np.median(stock_bacc)),
                "cross_stock_std_primary": float(np.std(stock_bacc)),
                **m5,
            })
            if group_name == "Group_A_15" and fname == "WF-Fold 3 (Official VAL)":
                for r in st5:
                    r["feature_group"] = group_name
                    stock_rows.append(r)

            # 3-Class
            clf3 = builder()
            clf3.fit(X_tr, y3_tr)
            p3 = clf3.predict(X_va)
            m3 = compute_3class_metrics(y3_va, p3)
            m3_flat = {k: v for k, v in m3.items() if k != "confusion_matrix"}

            st3 = per_stock_summary(sym_va, y3_va, p3, None, "3class", cfg_name, fname)
            stock_mf1 = [r["macro_f1"] for r in st3]

            wf_rows.append({
                "feature_group": group_name,
                "target": "Target_3Class",
                "fold": fname,
                "config_name": cfg_name,
                "model_family": family,
                "preprocessing": prep_desc,
                "cross_stock_mean_primary": float(np.mean(stock_mf1)),
                "cross_stock_median_primary": float(np.median(stock_mf1)),
                "cross_stock_std_primary": float(np.std(stock_mf1)),
                **m3_flat,
            })
            if group_name == "Group_A_15" and fname == "WF-Fold 3 (Official VAL)":
                for r in st3:
                    r_clean = {k: v for k, v in r.items() if k != "confusion_matrix"}
                    r_clean["feature_group"] = group_name
                    stock_rows.append(r_clean)

    return pd.DataFrame(wf_rows), pd.DataFrame(stock_rows)


def select_champion(wf_group_a: pd.DataFrame, target: str, log_fn) -> tuple[pd.DataFrame, dict]:
    """Apply exact Task 12.9.1 selection criteria and tie-breakers strictly on Group A WF-Fold 1..3."""
    sub = wf_group_a[wf_group_a["target"] == target].copy()
    primary_col = "balanced_accuracy" if target == "Target_5D" else "macro_f1"
    secondary_col = "roc_auc" if target == "Target_5D" else "balanced_accuracy"
    min_share_thresh = 0.10 if target == "Target_5D" else 0.05

    agg_rows = []
    for cfg, grp in sub.groupby("config_name"):
        val_row = grp[grp["fold"] == "WF-Fold 3 (Official VAL)"].iloc[0]
        mean_prim = float(grp[primary_col].mean())
        std_prim = float(grp[primary_col].std(ddof=1))
        mean_sec = float(grp[secondary_col].mean())
        val_prim = float(val_row[primary_col])
        val_stock_mean = float(val_row["cross_stock_mean_primary"])
        val_min_share = float(val_row["min_pred_class_share"])
        family = str(val_row["model_family"])
        non_degenerate = val_min_share >= min_share_thresh

        agg_rows.append({
            "target": target,
            "config_name": cfg,
            "model_family": family,
            "simplicity_rank": FAMILY_SIMPLICITY_RANK[family],
            "wf_mean_primary": mean_prim,
            "wf_std_primary": std_prim,
            "wf_mean_secondary": mean_sec,
            "val_primary": val_prim,
            "val_secondary": float(val_row[secondary_col]),
            "val_cross_stock_mean_primary": val_stock_mean,
            "val_cross_stock_median_primary": float(val_row["cross_stock_median_primary"]),
            "val_cross_stock_std_primary": float(val_row["cross_stock_std_primary"]),
            "val_min_pred_class_share": val_min_share,
            "non_degenerate_val": non_degenerate,
            "val_accuracy": float(val_row["accuracy"]),
        })

    comp_df = pd.DataFrame(agg_rows)
    eligible = comp_df[comp_df["non_degenerate_val"]].copy()
    if eligible.empty:
        log_fn(f"[WARNING] No candidate passed non-degeneracy threshold ({min_share_thresh}) for {target}; falling back to all candidates.")
        eligible = comp_df.copy()

    # Check ties within 0.0025 of top wf_mean_primary
    top_prim = eligible["wf_mean_primary"].max()
    near_top = eligible[eligible["wf_mean_primary"] >= (top_prim - 0.0025)].copy()
    if len(near_top) > 1:
        log_fn(f"[{target}] {len(near_top)} candidates within 0.0025 of top {primary_col} ({top_prim:.4f}); applying tie-breakers.")
    near_top = near_top.sort_values(
        by=["wf_mean_secondary", "val_cross_stock_mean_primary", "wf_std_primary", "simplicity_rank", "wf_mean_primary"],
        ascending=[False, False, True, True, False],
    )
    winner = near_top.iloc[0].to_dict()
    comp_df = comp_df.sort_values(by=["non_degenerate_val", "wf_mean_primary", "wf_mean_secondary"], ascending=[False, False, False])
    comp_df["selected_champion"] = comp_df["config_name"] == winner["config_name"]
    return comp_df, winner


def main():
    t0 = time.time()
    os.makedirs(OUT_DIR, exist_ok=True)
    log_lines = []

    def log(msg: str):
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        log_lines.append(line)

    log("=" * 80)
    log("TASK 12.10 — MULTI-STOCK TECHNICAL AGENT ML TOURNAMENT")
    log("=" * 80)

    # Load validated inputs
    X_all = pd.read_csv(os.path.join(REM_DIR, "model_features_X.csv"))
    y_all = pd.read_csv(os.path.join(REM_DIR, "targets_y.csv"))
    meta = pd.read_csv(os.path.join(REM_DIR, "metadata.csv"))
    wf_df = pd.read_csv(os.path.join(PROTO_DIR, "walk_forward_fold_definitions.csv"))

    ga = json.load(open(os.path.join(PROTO_DIR, "primary_feature_set.json")))["features"]
    gb = json.load(open(os.path.join(PROTO_DIR, "macro_context_feature_set.json")))["features"]
    gc = json.load(open(os.path.join(PROTO_DIR, "full_feature_ablation_set.json")))["features"]

    y5 = y_all["Target_5D"].astype(int).to_numpy()
    y3 = y_all["Target_3Class_Num"].astype(int).to_numpy()
    daily_ret = X_all["Daily_Return"].to_numpy()
    vol20 = X_all["Vol_20D"].to_numpy()
    r5d_trail = compute_causal_past5d_return(meta)
    dates_arr = meta["Date"].to_numpy()
    syms_arr = meta["Symbol"].to_numpy()
    splits_arr = meta["Split"].to_numpy()

    # -------------------------------------------------------------
    # PHASE 2: BASELINES (TRAIN, WF Folds, VAL, TEST)
    # -------------------------------------------------------------
    log("\n--- PHASE 2: Evaluating 7 Locked Causal Baselines ---")
    baseline_records = []
    baseline_stock_records = []

    # 2a. Walk-forward fold baselines
    for _, frow in wf_df.iterrows():
        fname = frow["fold_name"]
        tr_m = (dates_arr >= frow["train_start_date"]) & (dates_arr <= frow["train_end_date"])
        va_m = (dates_arr >= frow["val_start_date"]) & (dates_arr <= frow["val_end_date"])
        b5, b3, b5_preds, b3_preds = eval_baselines_on_slice(
            y5[tr_m], y3[tr_m], y5[va_m], y3[va_m], daily_ret[va_m], r5d_trail[va_m], vol20[va_m], rng_seed=42
        )
        for r in b5:
            r["target"] = "Target_5D"
            r["split"] = fname
            baseline_records.append(r)
        for r in b3:
            r_clean = {k: v for k, v in r.items() if k != "confusion_matrix"}
            r_clean["target"] = "Target_3Class"
            r_clean["split"] = fname
            baseline_records.append(r_clean)

        if fname == "WF-Fold 3 (Official VAL)":
            for bname, (bp, bs) in b5_preds.items():
                for sr in per_stock_summary(syms_arr[va_m], y5[va_m], bp, bs, "binary", bname, "VAL"):
                    sr["feature_group"] = "Baseline"
                    baseline_stock_records.append(sr)
            for bname, tp in b3_preds.items():
                for sr in per_stock_summary(syms_arr[va_m], y3[va_m], tp, None, "3class", bname, "VAL"):
                    sr_clean = {k: v for k, v in sr.items() if k != "confusion_matrix"}
                    sr_clean["feature_group"] = "Baseline"
                    baseline_stock_records.append(sr_clean)

    # 2b. TRAIN reference & TEST isolated evaluation for baselines
    train_m = (splits_arr == "TRAIN")
    test_m = (splits_arr == "TEST")

    # TRAIN in-sample reference
    b5_tr, b3_tr, _, _ = eval_baselines_on_slice(
        y5[train_m], y3[train_m], y5[train_m], y3[train_m], daily_ret[train_m], r5d_trail[train_m], vol20[train_m], rng_seed=41
    )
    for r in b5_tr:
        r["target"] = "Target_5D"
        r["split"] = "TRAIN"
        baseline_records.append(r)
    for r in b3_tr:
        r_clean = {k: v for k, v in r.items() if k != "confusion_matrix"}
        r_clean["target"] = "Target_3Class"
        r_clean["split"] = "TRAIN"
        baseline_records.append(r_clean)

    # TEST evaluation (train priors strictly from TRAIN)
    b5_te, b3_te, b5_te_preds, b3_te_preds = eval_baselines_on_slice(
        y5[train_m], y3[train_m], y5[test_m], y3[test_m], daily_ret[test_m], r5d_trail[test_m], vol20[test_m], rng_seed=43
    )
    for r in b5_te:
        r["target"] = "Target_5D"
        r["split"] = "TEST"
        baseline_records.append(r)
    for r in b3_te:
        r_clean = {k: v for k, v in r.items() if k != "confusion_matrix"}
        r_clean["target"] = "Target_3Class"
        r_clean["split"] = "TEST"
        baseline_records.append(r_clean)
    for bname, (bp, bs) in b5_te_preds.items():
        for sr in per_stock_summary(syms_arr[test_m], y5[test_m], bp, bs, "binary", bname, "TEST"):
            sr["feature_group"] = "Baseline"
            baseline_stock_records.append(sr)
    for bname, tp in b3_te_preds.items():
        for sr in per_stock_summary(syms_arr[test_m], y3[test_m], tp, None, "3class", bname, "TEST"):
            sr_clean = {k: v for k, v in sr.items() if k != "confusion_matrix"}
            sr_clean["feature_group"] = "Baseline"
            baseline_stock_records.append(sr_clean)

    baseline_df = pd.DataFrame(baseline_records)
    baseline_df.to_csv(os.path.join(OUT_DIR, "baseline_metrics.csv"), index=False)
    log(f"Saved baseline_metrics.csv ({len(baseline_df)} rows).")

    # -------------------------------------------------------------
    # PHASE 3: PRIMARY MODEL TOURNAMENT (GROUP A - 15 FEATURES)
    # -------------------------------------------------------------
    log("\n--- PHASE 3: Running Group A (15-Feature) Purged Walk-Forward Tournament ---")
    specs = build_candidate_specs()
    wf_a_df, stock_val_a_df = run_group_walk_forward("Group_A_15", ga, X_all, y5, y3, meta, wf_df, specs, log)

    # -------------------------------------------------------------
    # PHASE 4: CONTROLLED ABLATIONS (GROUP B & GROUP C, VAL-ONLY)
    # -------------------------------------------------------------
    log("\n--- PHASE 4: Running Validation-Only Ablations (Group B=16, Group C=33) ---")
    wf_b_df, _ = run_group_walk_forward("Group_B_16", gb, X_all, y5, y3, meta, wf_df, specs, log)
    wf_c_df, _ = run_group_walk_forward("Group_C_33", gc, X_all, y5, y3, meta, wf_df, specs, log)

    all_wf_df = pd.concat([wf_a_df, wf_b_df, wf_c_df], ignore_index=True)
    all_wf_df.to_csv(os.path.join(OUT_DIR, "walk_forward_metrics.csv"), index=False)
    log(f"Saved walk_forward_metrics.csv ({len(all_wf_df)} rows).")

    # Ablation comparison summary table (mean WF and Official VAL across Group A, B, C)
    ablation_rows = []
    for (grp_name, tgt, cfg), grp in all_wf_df.groupby(["feature_group", "target", "config_name"]):
        val_r = grp[grp["fold"] == "WF-Fold 3 (Official VAL)"].iloc[0]
        if tgt == "Target_5D":
            ablation_rows.append({
                "feature_group": grp_name,
                "target": tgt,
                "config_name": cfg,
                "model_family": val_r["model_family"],
                "wf_mean_primary": round(float(grp["balanced_accuracy"].mean()), 5),
                "wf_mean_secondary": round(float(grp["roc_auc"].mean()), 5),
                "val_primary": round(float(val_r["balanced_accuracy"]), 5),
                "val_secondary": round(float(val_r["roc_auc"]), 5),
                "val_accuracy": round(float(val_r["accuracy"]), 5),
            })
        else:
            ablation_rows.append({
                "feature_group": grp_name,
                "target": tgt,
                "config_name": cfg,
                "model_family": val_r["model_family"],
                "wf_mean_primary": round(float(grp["macro_f1"].mean()), 5),
                "wf_mean_secondary": round(float(grp["balanced_accuracy"].mean()), 5),
                "val_primary": round(float(val_r["macro_f1"]), 5),
                "val_secondary": round(float(val_r["balanced_accuracy"]), 5),
                "val_accuracy": round(float(val_r["accuracy"]), 5),
            })
    ablation_df = pd.DataFrame(ablation_rows).sort_values(["target", "feature_group", "wf_mean_primary"], ascending=[True, True, False])
    ablation_df.to_csv(os.path.join(OUT_DIR, "ablation_comparison.csv"), index=False)
    log(f"Saved ablation_comparison.csv ({len(ablation_df)} rows).")

    # -------------------------------------------------------------
    # PHASE 5: CHAMPION SELECTION (STRICTLY GROUP A WF/VAL)
    # -------------------------------------------------------------
    log("\n--- PHASE 5: Selecting & Freezing Group A Champions ---")
    comp5_df, champ5_info = select_champion(wf_a_df, "Target_5D", log)
    comp3_df, champ3_info = select_champion(wf_a_df, "Target_3Class", log)
    model_comp_df = pd.concat([comp5_df, comp3_df], ignore_index=True)
    model_comp_df.to_csv(os.path.join(OUT_DIR, "model_comparison.csv"), index=False)

    spec_lookup = {c[0]: c for c in specs}
    c5_cfg = spec_lookup[champ5_info["config_name"]]
    c3_cfg = spec_lookup[champ3_info["config_name"]]

    frozen_configs = {
        "protocol_version": "Task 12.9.1 Final Protocol",
        "feature_group": "Group A — Primary (15 features)",
        "features": ga,
        "final_fit_partition": "TRAIN (2014-01-02 to 2020-12-31, 17,120 rows)",
        "seed": SEED,
        "binary_champion": {
            "config_name": c5_cfg[0],
            "model_family": c5_cfg[1],
            "preprocessing": c5_cfg[2],
            "hyperparameters": c5_cfg[3],
            "selection_metrics": champ5_info,
        },
        "three_class_champion": {
            "config_name": c3_cfg[0],
            "model_family": c3_cfg[1],
            "preprocessing": c3_cfg[2],
            "hyperparameters": c3_cfg[3],
            "selection_metrics": champ3_info,
        },
    }
    with open(os.path.join(OUT_DIR, "frozen_champion_configs.json"), "w") as f:
        json.dump(frozen_configs, f, indent=2)

    log(f"FROZEN BINARY CHAMPION:  {c5_cfg[0]} ({c5_cfg[1]}), WF Mean BalAcc={champ5_info['wf_mean_primary']:.4f}, VAL BalAcc={champ5_info['val_primary']:.4f}")
    log(f"FROZEN 3-CLASS CHAMPION: {c3_cfg[0]} ({c3_cfg[1]}), WF Mean MacroF1={champ3_info['wf_mean_primary']:.4f}, VAL MacroF1={champ3_info['val_primary']:.4f}")

    # -------------------------------------------------------------
    # PHASE 6: FINAL CHAMPION FIT ON TRAIN ONLY (17,120 ROWS)
    # -------------------------------------------------------------
    log("\n--- PHASE 6: Fitting Frozen Champions Strictly on TRAIN Only ---")
    X_train_ga = X_all.loc[train_m, ga].to_numpy()
    X_val_ga = X_all.loc[splits_arr == "VAL", ga].to_numpy()
    X_test_ga = X_all.loc[test_m, ga].to_numpy()

    y5_train_arr = y5[train_m]
    y3_train_arr = y3[train_m]

    champ5_model = c5_cfg[4]()
    champ5_model.fit(X_train_ga, y5_train_arr)
    joblib.dump(champ5_model, os.path.join(OUT_DIR, "champion_5d_group_a.joblib"))
    if isinstance(champ5_model, Pipeline) and "scaler" in champ5_model.named_steps:
        joblib.dump(champ5_model.named_steps["scaler"], os.path.join(OUT_DIR, "scaler_5d_group_a.joblib"))

    champ3_model = c3_cfg[4]()
    champ3_model.fit(X_train_ga, y3_train_arr)
    joblib.dump(champ3_model, os.path.join(OUT_DIR, "champion_3c_group_a.joblib"))
    if isinstance(champ3_model, Pipeline) and "scaler" in champ3_model.named_steps:
        joblib.dump(champ3_model.named_steps["scaler"], os.path.join(OUT_DIR, "scaler_3c_group_a.joblib"))

    log("Serialized champion_5d_group_a.joblib and champion_3c_group_a.joblib strictly from TRAIN fit.")

    # Feature importance / coefficient extraction from frozen TRAIN-fitted champions
    def extract_importance(model_obj, target_name: str, cfg_name: str, family: str) -> list[dict]:
        rows = []
        if isinstance(model_obj, Pipeline):
            clf = model_obj.named_steps["clf"]
            if hasattr(clf, "coef_"):
                coefs = clf.coef_
                if coefs.ndim == 2 and coefs.shape[0] == 1:
                    vals = np.abs(coefs[0])
                    raw_vals = coefs[0]
                else:
                    vals = np.mean(np.abs(coefs), axis=0)
                    raw_vals = np.mean(coefs, axis=0)
                for feat, v, rv in zip(ga, vals, raw_vals):
                    rows.append({"target": target_name, "config_name": cfg_name, "model_family": family, "feature": feat, "importance_abs": float(v), "raw_coef_or_gain": float(rv), "importance_type": "abs_standardized_logistic_coef"})
        elif hasattr(model_obj, "feature_importances_"):
            for feat, v in zip(ga, model_obj.feature_importances_):
                rows.append({"target": target_name, "config_name": cfg_name, "model_family": family, "feature": feat, "importance_abs": float(v), "raw_coef_or_gain": float(v), "importance_type": "tree_split_importance"})
        else:
            # HistGradientBoosting: use permutation importance on TRAIN only? Or note tree node feature counts; avoid VAL/TEST permutation!
            rows.append({"target": target_name, "config_name": cfg_name, "model_family": family, "feature": "N/A_HistGB", "importance_abs": 0.0, "raw_coef_or_gain": 0.0, "importance_type": "HistGB_no_builtin_split_importance"})
        return rows

    fi_rows = extract_importance(champ5_model, "Target_5D", c5_cfg[0], c5_cfg[1]) + extract_importance(champ3_model, "Target_3Class", c3_cfg[0], c3_cfg[1])
    fi_df = pd.DataFrame(fi_rows).sort_values(["target", "importance_abs"], ascending=[True, False])
    fi_df.to_csv(os.path.join(OUT_DIR, "feature_importance.csv"), index=False)

    # -------------------------------------------------------------
    # PHASE 7: ISOLATED SINGLE-SHOT TEST EVALUATION (2 CHAMPIONS + 7 BASELINES ONLY)
    # -------------------------------------------------------------
    log("\n--- PHASE 7: Single-Shot Isolated TEST Evaluation ---")
    p5_test = champ5_model.predict(X_test_ga)
    s5_test = champ5_model.predict_proba(X_test_ga)[:, 1]
    m5_test = compute_binary_metrics(y5[test_m], p5_test, s5_test)

    p3_test = champ3_model.predict(X_test_ga)
    m3_test = compute_3class_metrics(y3[test_m], p3_test)

    # Also capture VAL predictions from the exact same frozen models for stock/regime/confusion comparison
    val_m = (splits_arr == "VAL")
    p5_val = champ5_model.predict(X_val_ga)
    s5_val = champ5_model.predict_proba(X_val_ga)[:, 1]
    p3_val = champ3_model.predict(X_val_ga)

    test_records = [
        {"target": "Target_5D", "model_type": "FROZEN_CHAMPION_GROUP_A", "model_name": c5_cfg[0], "model_family": c5_cfg[1], **m5_test},
    ]
    for r in b5_te:
        test_records.append({"target": "Target_5D", "model_type": "BASELINE", "model_name": r["baseline_id"], "model_family": "Baseline", **{k: v for k, v in r.items() if k not in {"baseline_id", "target", "split"}}})

    test_records.append({"target": "Target_3Class", "model_type": "FROZEN_CHAMPION_GROUP_A", "model_name": c3_cfg[0], "model_family": c3_cfg[1], **{k: v for k, v in m3_test.items() if k != "confusion_matrix"}})
    for r in b3_te:
        test_records.append({"target": "Target_3Class", "model_type": "BASELINE", "model_name": r["baseline_id"], "model_family": "Baseline", **{k: v for k, v in r.items() if k not in {"baseline_id", "target", "split", "confusion_matrix"}}})

    test_df = pd.DataFrame(test_records)
    test_df.to_csv(os.path.join(OUT_DIR, "test_metrics.csv"), index=False)

    # Confusion matrices export
    cm_data = {
        "Target_5D_VAL_Champion": confusion_matrix(y5[val_m], p5_val, labels=[0, 1]).tolist(),
        "Target_5D_TEST_Champion": confusion_matrix(y5[test_m], p5_test, labels=[0, 1]).tolist(),
        "Target_3Class_VAL_Champion": confusion_matrix(y3[val_m], p3_val, labels=[0, 1, 2]).tolist(),
        "Target_3Class_TEST_Champion": m3_test["confusion_matrix"],
    }
    with open(os.path.join(OUT_DIR, "confusion_matrices.json"), "w") as f:
        json.dump(cm_data, f, indent=2)

    cm_flat = []
    for k, mat in cm_data.items():
        labels = ["DOWN(0)", "UP(1)"] if "5D" in k else ["DOWN(0)", "NEUTRAL(1)", "UP(2)"]
        for i, row_vals in enumerate(mat):
            for j, cnt in enumerate(row_vals):
                cm_flat.append({"matrix_name": k, "true_label": labels[i], "pred_label": labels[j], "count": int(cnt)})
    pd.DataFrame(cm_flat).to_csv(os.path.join(OUT_DIR, "confusion_matrices.csv"), index=False)

    # Stock-wise evaluation (VAL + TEST for frozen champions and baselines)
    champ_stock_rows = []
    for sr in per_stock_summary(syms_arr[test_m], y5[test_m], p5_test, s5_test, "binary", c5_cfg[0], "TEST"):
        sr["feature_group"] = "Group_A_15_Champion"
        champ_stock_rows.append(sr)
    for sr in per_stock_summary(syms_arr[test_m], y3[test_m], p3_test, None, "3class", c3_cfg[0], "TEST"):
        sr_clean = {k: v for k, v in sr.items() if k != "confusion_matrix"}
        sr_clean["feature_group"] = "Group_A_15_Champion"
        champ_stock_rows.append(sr_clean)

    # Combine VAL (from WF-Fold 3 champions + baselines) and TEST (champions + baselines)
    val_champ_stocks = stock_val_a_df[stock_val_a_df["model_name"].isin([c5_cfg[0], c3_cfg[0]])].copy()
    val_champ_stocks["split"] = "VAL"
    val_champ_stocks["feature_group"] = "Group_A_15_Champion"

    stock_wise_df = pd.concat([
        val_champ_stocks,
        pd.DataFrame(champ_stock_rows),
        pd.DataFrame(baseline_stock_records),
    ], ignore_index=True)
    stock_wise_df.to_csv(os.path.join(OUT_DIR, "stock_wise_metrics.csv"), index=False)

    # Causal VIX Regime Evaluation (TRAIN-frozen terciles on IndiaVIX_Close)
    vix_train = X_all.loc[train_m, "IndiaVIX_Close"]
    q33, q67 = float(np.quantile(vix_train, 1 / 3)), float(np.quantile(vix_train, 2 / 3))

    def assign_regime(v_arr: np.ndarray) -> np.ndarray:
        return np.where(v_arr <= q33, "LOW_VIX", np.where(v_arr <= q67, "MEDIUM_VIX", "HIGH_VIX"))

    vix_all = X_all["IndiaVIX_Close"].to_numpy()
    regime_rows = []
    for sp_name, sp_mask, p5_sp, s5_sp, p3_sp in [
        ("VAL", val_m, p5_val, s5_val, p3_val),
        ("TEST", test_m, p5_test, s5_test, p3_test),
    ]:
        regs = assign_regime(vix_all[sp_mask])
        for reg_label in ["LOW_VIX", "MEDIUM_VIX", "HIGH_VIX"]:
            rm = (regs == reg_label)
            if rm.sum() == 0:
                regime_rows.append({"split": sp_name, "vix_regime": reg_label, "target": "Target_5D", "model_name": c5_cfg[0], "n_samples": 0})
                regime_rows.append({"split": sp_name, "vix_regime": reg_label, "target": "Target_3Class", "model_name": c3_cfg[0], "n_samples": 0})
                continue
            m5_r = compute_binary_metrics(y5[sp_mask][rm], p5_sp[rm], s5_sp[rm])
            regime_rows.append({"split": sp_name, "vix_regime": reg_label, "target": "Target_5D", "model_name": c5_cfg[0], **m5_r})
            m3_r = compute_3class_metrics(y3[sp_mask][rm], p3_sp[rm])
            regime_rows.append({"split": sp_name, "vix_regime": reg_label, "target": "Target_3Class", "model_name": c3_cfg[0], **{k: v for k, v in m3_r.items() if k != "confusion_matrix"}})

    regime_df = pd.DataFrame(regime_rows)
    regime_df.to_csv(os.path.join(OUT_DIR, "regime_evaluation.csv"), index=False)

    # Save master JSON & training log
    elapsed = round(time.time() - t0, 2)
    log(f"\nCompleted Task 12.10 execution in {elapsed}s.")
    log(f"TEST Binary Champion ({c5_cfg[0]}): Acc={m5_test['accuracy']:.4f}, BalAcc={m5_test['balanced_accuracy']:.4f}, ROC-AUC={m5_test['roc_auc']:.4f}, F1={m5_test['f1']:.4f}")
    log(f"TEST 3-Class Champion ({c3_cfg[0]}): Acc={m3_test['accuracy']:.4f}, BalAcc={m3_test['balanced_accuracy']:.4f}, MacroF1={m3_test['macro_f1']:.4f}, WeightedF1={m3_test['weighted_f1']:.4f}")

    with open(os.path.join(OUT_DIR, "training_log.txt"), "w") as f:
        f.write("\n".join(log_lines) + "\n")

    master_metrics = {
        "vix_train_terciles": {"q33": q33, "q67": q67},
        "frozen_champions": frozen_configs,
        "test_binary_champion": m5_test,
        "test_3class_champion": m3_test,
        "confusion_matrices": cm_data,
        "elapsed_seconds": elapsed,
    }
    with open(os.path.join(OUT_DIR, "experiment_metrics.json"), "w") as f:
        json.dump(master_metrics, f, indent=2)


if __name__ == "__main__":
    main()
