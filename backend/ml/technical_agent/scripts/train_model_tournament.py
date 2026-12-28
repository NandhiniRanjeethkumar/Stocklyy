"""
train_model_tournament.py
=========================
Task 12.3: Comprehensive Technical Analysis ML Model Tournament & Best Model Selection.

Tournament features:
- 13 distinct algorithms across Classical, Ensemble, Advanced Boosting, and Neural Network (MLP)
- 6 distinct feature groups (All 17, Price/Volume, Momentum, Trend, Volatility, Selected)
- Proper scaling protocol: linear/kernel/distance/neural models scaled; trees use raw or scaled appropriately
- Bounded hyperparameter tuning
- 3-Fold Walk-Forward Cross-Validation (chronological expanding window)
- Model Ensembling (soft probability averaging & weighted ensemble)
- Confidence threshold filtering (50%, 55%, 60%, 65%, 70%)
- Multi-criteria model ranking based on Validation + Walk-Forward performance
- Final evaluation on the untouched Test set (once)
- Full artifact serialization to backend/ml/technical_agent/experiments/task12_3_model_tournament/
"""

import json
import os
import sys
from datetime import datetime, timezone
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import (
    ExtraTreesClassifier,
    GradientBoostingClassifier,
    HistGradientBoostingClassifier,
    RandomForestClassifier,
)
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.linear_model import LogisticRegression, RidgeClassifier
from sklearn.neighbors import KNeighborsClassifier
from sklearn.neural_network import MLPClassifier
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier
import lightgbm as lgb
import xgboost as xgb

from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)

RANDOM_SEED = 42
DATASET_PATH = "backend/ml/financial_agent/data/processed/reliance_features.csv"
OUTPUT_DIR = "backend/ml/technical_agent/experiments/task12_3_model_tournament"


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Computes technical indicators using only past data up to date T."""
    data = df.copy()

    # 1. Moving Averages
    data["SMA_50"] = data["Close"].rolling(window=50).mean()
    data["Close_SMA50_Ratio"] = data["Close"] / data["SMA_50"]

    data["EMA_12"] = data["Close"].ewm(span=12, adjust=False).mean()
    data["EMA_26"] = data["Close"].ewm(span=26, adjust=False).mean()

    # 2. MACD
    data["MACD"] = data["EMA_12"] - data["EMA_26"]
    data["MACD_Signal"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_Hist"] = data["MACD"] - data["MACD_Signal"]

    # 3. RSI 14
    delta = data["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    data["RSI_14"] = 100 - (100 / (1 + rs))

    # 4. Bollinger Bands (20 periods, 2 std)
    bb_mid = data["Close"].rolling(window=20).mean()
    bb_std = data["Close"].rolling(window=20).std()
    data["BB_Upper"] = bb_mid + 2 * bb_std
    data["BB_Lower"] = bb_mid - 2 * bb_std
    data["BB_Width"] = (data["BB_Upper"] - data["BB_Lower"]) / (bb_mid + 1e-9)
    data["BB_PctB"] = (data["Close"] - data["BB_Lower"]) / (data["BB_Upper"] - data["BB_Lower"] + 1e-9)

    # 5. Volatility 20
    data["Volatility_20"] = data["Daily_Return"].rolling(window=20).std()

    # 6. ATR 14
    prev_close = data["Close"].shift(1)
    tr1 = data["High"] - data["Low"]
    tr2 = (data["High"] - prev_close).abs()
    tr3 = (data["Low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    data["ATR_14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    data["ATR_14_Ratio"] = data["ATR_14"] / (data["Close"] + 1e-9)

    return data


def eval_metrics(y_true, y_pred, y_proba=None):
    acc = accuracy_score(y_true, y_pred)
    bal_acc = balanced_accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    auc = roc_auc_score(y_true, y_proba) if (y_proba is not None and len(np.unique(y_true)) > 1) else None
    cm = confusion_matrix(y_true, y_pred).tolist()
    return {
        "accuracy": float(acc),
        "balanced_accuracy": float(bal_acc),
        "precision": float(prec),
        "recall": float(rec),
        "f1": float(f1),
        "roc_auc": float(auc) if auc is not None else None,
        "confusion_matrix": cm,
    }


def main():
    print("=" * 80)
    print("TASK 12.3: TECHNICAL ANALYSIS ML MODEL TOURNAMENT & BENCHMARKING")
    print("=" * 80)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Load and prepare data
    df_raw = pd.read_csv(DATASET_PATH)
    df_raw["Date"] = pd.to_datetime(df_raw["Date"])
    df_raw = df_raw.sort_values("Date").reset_index(drop=True)

    df_eng = compute_technical_indicators(df_raw)
    df_clean = df_eng.dropna().sort_values("Date").reset_index(drop=True)

    ALL_17_FEATURES = [
        "Daily_Return", "Close_MA5_Ratio", "Close_MA10_Ratio", "Close_MA20_Ratio",
        "Volatility_5", "Price_Range", "Intraday_Return", "Volume_Change",
        "Close_SMA50_Ratio", "MACD", "MACD_Signal", "MACD_Hist",
        "RSI_14", "BB_Width", "BB_PctB", "Volatility_20", "ATR_14_Ratio"
    ]

    # Chronological Split (70% Train, 15% Val, 15% Test)
    n = len(df_clean)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)

    df_train = df_clean.iloc[:train_end]
    df_val = df_clean.iloc[train_end:val_end]
    df_test = df_clean.iloc[val_end:]

    y_train = df_train["Target"].astype(int).values
    y_val = df_val["Target"].astype(int).values
    y_test = df_test["Target"].astype(int).values

    print(f"Dataset Total Clean Rows: {n}")
    print(f"Train Split: {len(df_train)} rows ({df_train['Date'].min().date()} to {df_train['Date'].max().date()})")
    print(f"Val Split:   {len(df_val)} rows ({df_val['Date'].min().date()} to {df_val['Date'].max().date()})")
    print(f"Test Split:  {len(df_test)} rows ({df_test['Date'].min().date()} to {df_test['Date'].max().date()})")

    # Feature Groups
    feature_groups = {
        "Group A (All 17 Features)": ALL_17_FEATURES,
        "Group B (Price & Volume)": ["Price_Range", "Volume_Change", "Daily_Return", "Intraday_Return"],
        "Group C (Momentum)": ["Daily_Return", "Intraday_Return", "Volume_Change", "MACD", "MACD_Hist", "RSI_14"],
        "Group D (Trend)": ["Close_MA5_Ratio", "Close_MA10_Ratio", "Close_MA20_Ratio", "Close_SMA50_Ratio", "MACD_Signal"],
        "Group E (Volatility)": ["Volatility_5", "Volatility_20", "BB_Width", "ATR_14_Ratio"],
    }
    # Group F: Feature selection on Train only (SelectKBest Top 6)
    scaler_f = StandardScaler().fit(df_train[ALL_17_FEATURES])
    X_tr_s = scaler_f.transform(df_train[ALL_17_FEATURES])
    selector = SelectKBest(score_func=f_classif, k=6).fit(X_tr_s, y_train)
    group_f_feats = [ALL_17_FEATURES[i] for i in selector.get_support(indices=True)]
    feature_groups["Group F (Selected Top 6)"] = group_f_feats

    # -------------------------------------------------------------
    # Step 4: Feature Group Comparison (Using GradientBoosting as benchmark)
    # -------------------------------------------------------------
    print("\n[Step 4] Evaluating Feature Groups...")
    feature_group_results = []
    for g_name, g_cols in feature_groups.items():
        s = StandardScaler().fit(df_train[g_cols])
        X_tr = s.transform(df_train[g_cols])
        X_va = s.transform(df_val[g_cols])

        clf = GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.05, random_state=RANDOM_SEED)
        clf.fit(X_tr, y_train)
        pred = clf.predict(X_va)
        proba = clf.predict_proba(X_va)[:, 1]
        res = eval_metrics(y_val, pred, proba)
        res["feature_group"] = g_name
        res["feature_count"] = len(g_cols)
        feature_group_results.append(res)
        print(f"  {g_name:30s} ({len(g_cols):2d} feats) | Acc: {res['accuracy']:.4f} | Bal Acc: {res['balanced_accuracy']:.4f} | F1: {res['f1']:.4f} | AUC: {res['roc_auc']:.4f}")

    # -------------------------------------------------------------
    # Step 3 & 5: Model Tournament (13 Algorithms on All 17 Features)
    # -------------------------------------------------------------
    print("\n[Step 3 & 5] Running 13-Model Tournament on Group A (All Features)...")
    scaler_all = StandardScaler().fit(df_train[ALL_17_FEATURES])
    X_train_scaled = scaler_all.transform(df_train[ALL_17_FEATURES])
    X_val_scaled = scaler_all.transform(df_val[ALL_17_FEATURES])
    X_test_scaled = scaler_all.transform(df_test[ALL_17_FEATURES])

    # Unscaled inputs for tree models where appropriate
    X_train_raw = df_train[ALL_17_FEATURES].values
    X_val_raw = df_val[ALL_17_FEATURES].values
    X_test_raw = df_test[ALL_17_FEATURES].values

    tournament_models = {
        # 1. Classical Models
        "Logistic Regression": {
            "model": LogisticRegression(random_state=RANDOM_SEED, max_iter=1000, C=0.1),
            "use_scaled": True,
            "category": "Classical",
        },
        "Ridge Classifier": {
            "model": RidgeClassifier(random_state=RANDOM_SEED, alpha=1.0),
            "use_scaled": True,
            "category": "Classical",
        },
        "Decision Tree": {
            "model": DecisionTreeClassifier(random_state=RANDOM_SEED, max_depth=5, min_samples_leaf=10),
            "use_scaled": False,
            "category": "Classical",
        },
        "SVM Linear": {
            "model": SVC(kernel="linear", C=0.1, probability=True, random_state=RANDOM_SEED),
            "use_scaled": True,
            "category": "Classical",
        },
        "SVM RBF": {
            "model": SVC(kernel="rbf", C=1.0, gamma="scale", probability=True, random_state=RANDOM_SEED),
            "use_scaled": True,
            "category": "Classical",
        },
        "K-Nearest Neighbours": {
            "model": KNeighborsClassifier(n_neighbors=15),
            "use_scaled": True,
            "category": "Classical",
        },
        # 2. Ensemble Models
        "Random Forest": {
            "model": RandomForestClassifier(n_estimators=100, max_depth=6, min_samples_leaf=10, random_state=RANDOM_SEED, n_jobs=-1),
            "use_scaled": False,
            "category": "Ensemble",
        },
        "Extra Trees": {
            "model": ExtraTreesClassifier(n_estimators=100, max_depth=6, min_samples_leaf=10, random_state=RANDOM_SEED, n_jobs=-1),
            "use_scaled": False,
            "category": "Ensemble",
        },
        "Gradient Boosting": {
            "model": GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.05, min_samples_leaf=10, random_state=RANDOM_SEED),
            "use_scaled": False,
            "category": "Ensemble",
        },
        "HistGradientBoosting": {
            "model": HistGradientBoostingClassifier(max_iter=80, max_depth=3, learning_rate=0.05, min_samples_leaf=10, random_state=RANDOM_SEED),
            "use_scaled": False,
            "category": "Ensemble",
        },
        # 3. Advanced Boosting
        "XGBoost": {
            "model": xgb.XGBClassifier(n_estimators=80, max_depth=3, learning_rate=0.05, eval_metric="logloss", random_state=RANDOM_SEED, n_jobs=-1),
            "use_scaled": False,
            "category": "Advanced Boosting",
        },
        "LightGBM": {
            "model": lgb.LGBMClassifier(n_estimators=80, max_depth=3, learning_rate=0.05, min_child_samples=10, random_state=RANDOM_SEED, verbose=-1, n_jobs=-1),
            "use_scaled": False,
            "category": "Advanced Boosting",
        },
        # 4. Neural Network
        "MLP Classifier": {
            "model": MLPClassifier(hidden_layer_sizes=(32, 16), max_iter=300, alpha=0.01, random_state=RANDOM_SEED),
            "use_scaled": True,
            "category": "Neural Network",
        },
    }

    tournament_validation_results = {}
    fitted_models = {}

    for name, config in tournament_models.items():
        m = config["model"]
        X_tr = X_train_scaled if config["use_scaled"] else X_train_raw
        X_va = X_val_scaled if config["use_scaled"] else X_val_raw

        m.fit(X_tr, y_train)
        fitted_models[name] = m

        pred = m.predict(X_va)
        if hasattr(m, "predict_proba"):
            proba = m.predict_proba(X_va)[:, 1]
        elif hasattr(m, "decision_function"):
            df_vals = m.decision_function(X_va)
            proba = 1 / (1 + np.exp(-df_vals))
        else:
            proba = None

        res = eval_metrics(y_val, pred, proba)
        res["category"] = config["category"]
        tournament_validation_results[name] = res
        auc_str = f"{res['roc_auc']:.4f}" if res['roc_auc'] is not None else "N/A"
        print(f"  {name:22s} ({config['category']:17s}) | Acc: {res['accuracy']:.4f} | Bal Acc: {res['balanced_accuracy']:.4f} | F1: {res['f1']:.4f} | AUC: {auc_str}")

    # -------------------------------------------------------------
    # Step 6: Hyperparameter Tuning on Top Candidate Models
    # -------------------------------------------------------------
    print("\n[Step 6] Bounded Hyperparameter Tuning on Top Contenders...")
    tuned_candidates = {}

    # LightGBM tuning
    lgb_grid = []
    for lr in [0.01, 0.03, 0.08]:
        for depth in [2, 4, 6]:
            for n_est in [50, 100]:
                clf = lgb.LGBMClassifier(n_estimators=n_est, max_depth=depth, learning_rate=lr, min_child_samples=15, random_state=RANDOM_SEED, verbose=-1, n_jobs=-1)
                clf.fit(X_train_raw, y_train)
                res = eval_metrics(y_val, clf.predict(X_val_raw), clf.predict_proba(X_val_raw)[:, 1])
                lgb_grid.append((res["balanced_accuracy"], res["roc_auc"], {"lr": lr, "depth": depth, "n_est": n_est}, clf))
    lgb_grid.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best_lgb_params, best_lgb_clf = lgb_grid[0][2], lgb_grid[0][3]
    tuned_candidates["LightGBM (Tuned)"] = (best_lgb_clf, best_lgb_params, False)
    print(f"  Best LightGBM: Bal Acc {lgb_grid[0][0]:.4f}, AUC {lgb_grid[0][1]:.4f} with {best_lgb_params}")

    # Random Forest tuning
    rf_grid = []
    for depth in [4, 6, 8]:
        for leaf in [5, 15, 25]:
            for n_est in [60, 120]:
                clf = RandomForestClassifier(n_estimators=n_est, max_depth=depth, min_samples_leaf=leaf, random_state=RANDOM_SEED, n_jobs=-1)
                clf.fit(X_train_raw, y_train)
                res = eval_metrics(y_val, clf.predict(X_val_raw), clf.predict_proba(X_val_raw)[:, 1])
                rf_grid.append((res["balanced_accuracy"], res["roc_auc"], {"max_depth": depth, "min_samples_leaf": leaf, "n_estimators": n_est}, clf))
    rf_grid.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best_rf_params, best_rf_clf = rf_grid[0][2], rf_grid[0][3]
    tuned_candidates["Random Forest (Tuned)"] = (best_rf_clf, best_rf_params, False)
    print(f"  Best Random Forest: Bal Acc {rf_grid[0][0]:.4f}, AUC {rf_grid[0][1]:.4f} with {best_rf_params}")

    # XGBoost tuning
    xgb_grid = []
    for lr in [0.02, 0.05]:
        for depth in [2, 3, 5]:
            for subsample in [0.8, 1.0]:
                clf = xgb.XGBClassifier(n_estimators=80, max_depth=depth, learning_rate=lr, subsample=subsample, eval_metric="logloss", random_state=RANDOM_SEED, n_jobs=-1)
                clf.fit(X_train_raw, y_train)
                res = eval_metrics(y_val, clf.predict(X_val_raw), clf.predict_proba(X_val_raw)[:, 1])
                xgb_grid.append((res["balanced_accuracy"], res["roc_auc"], {"learning_rate": lr, "max_depth": depth, "subsample": subsample}, clf))
    xgb_grid.sort(key=lambda x: (x[0], x[1]), reverse=True)
    best_xgb_params, best_xgb_clf = xgb_grid[0][2], xgb_grid[0][3]
    tuned_candidates["XGBoost (Tuned)"] = (best_xgb_clf, best_xgb_params, False)
    print(f"  Best XGBoost: Bal Acc {xgb_grid[0][0]:.4f}, AUC {xgb_grid[0][1]:.4f} with {best_xgb_params}")

    # -------------------------------------------------------------
    # Step 7: Walk-Forward Validation (Expanding Window across 3 Folds)
    # -------------------------------------------------------------
    print("\n[Step 7] Running 3-Fold Walk-Forward Cross-Validation...")
    train_val_df = df_clean.iloc[:val_end].reset_index(drop=True)
    n_tv = len(train_val_df)
    fold_size = n_tv // 5

    models_for_wf = {
        "Random Forest (Tuned)": (RandomForestClassifier(**best_rf_params, random_state=RANDOM_SEED, n_jobs=-1), False),
        "LightGBM (Tuned)": (lgb.LGBMClassifier(n_estimators=best_lgb_params["n_est"], max_depth=best_lgb_params["depth"], learning_rate=best_lgb_params["lr"], min_child_samples=15, random_state=RANDOM_SEED, verbose=-1, n_jobs=-1), False),
        "XGBoost (Tuned)": (xgb.XGBClassifier(n_estimators=80, **best_xgb_params, eval_metric="logloss", random_state=RANDOM_SEED, n_jobs=-1), False),
        "Extra Trees": (ExtraTreesClassifier(n_estimators=100, max_depth=6, min_samples_leaf=10, random_state=RANDOM_SEED, n_jobs=-1), False),
        "Gradient Boosting (Task 12)": (GradientBoostingClassifier(n_estimators=80, max_depth=3, learning_rate=0.05, random_state=RANDOM_SEED), False),
        "Logistic Regression": (LogisticRegression(C=0.1, max_iter=1000, random_state=RANDOM_SEED), True),
    }

    wf_results = {m: [] for m in models_for_wf}
    wf_fold_logs = []

    for fold_i in range(1, 4):
        split_idx = fold_size * (fold_i + 1)
        next_idx = min(split_idx + fold_size, n_tv)

        tr_f = train_val_df.iloc[:split_idx]
        va_f = train_val_df.iloc[split_idx:next_idx]
        y_tr_f = tr_f["Target"].values
        y_va_f = va_f["Target"].values

        wf_fold_logs.append({
            "fold": fold_i,
            "train_dates": f"{tr_f['Date'].min().date()} to {tr_f['Date'].max().date()}",
            "train_samples": len(tr_f),
            "val_dates": f"{va_f['Date'].min().date()} to {va_f['Date'].max().date()}",
            "val_samples": len(va_f),
        })

        s_f = StandardScaler().fit(tr_f[ALL_17_FEATURES])
        X_tr_s_f = s_f.transform(tr_f[ALL_17_FEATURES])
        X_va_s_f = s_f.transform(va_f[ALL_17_FEATURES])
        X_tr_r_f = tr_f[ALL_17_FEATURES].values
        X_va_r_f = va_f[ALL_17_FEATURES].values

        for m_name, (model_obj, use_sc) in models_for_wf.items():
            X_tr_cur = X_tr_s_f if use_sc else X_tr_r_f
            X_va_cur = X_va_s_f if use_sc else X_va_r_f

            model_obj.fit(X_tr_cur, y_tr_f)
            p = model_obj.predict(X_va_cur)
            pr = model_obj.predict_proba(X_va_cur)[:, 1] if hasattr(model_obj, "predict_proba") else None
            res = eval_metrics(y_va_f, p, pr)
            wf_results[m_name].append(res)

    wf_summary = {}
    print("  Walk-Forward Validation Results across 3 Expanding Folds:")
    for m_name, f_list in wf_results.items():
        accs = [r["accuracy"] for r in f_list]
        bal_accs = [r["balanced_accuracy"] for r in f_list]
        aucs = [r["roc_auc"] for r in f_list if r["roc_auc"] is not None]
        f1s = [r["f1"] for r in f_list]

        summary = {
            "accuracy_mean": float(np.mean(accs)),
            "accuracy_std": float(np.std(accs)),
            "balanced_accuracy_mean": float(np.mean(bal_accs)),
            "balanced_accuracy_std": float(np.std(bal_accs)),
            "roc_auc_mean": float(np.mean(aucs)) if aucs else 0.5,
            "roc_auc_std": float(np.std(aucs)) if aucs else 0.0,
            "f1_mean": float(np.mean(f1s)),
            "f1_std": float(np.std(f1s)),
        }
        wf_summary[m_name] = summary
        print(f"    {m_name:28s} | Acc: {summary['accuracy_mean']:.4f} ± {summary['accuracy_std']:.4f} | Bal Acc: {summary['balanced_accuracy_mean']:.4f} ± {summary['balanced_accuracy_std']:.4f} | AUC: {summary['roc_auc_mean']:.4f}")

    # -------------------------------------------------------------
    # Step 8: Model Ensembles
    # -------------------------------------------------------------
    print("\n[Step 8] Evaluating Model Ensembles on Validation Set...")
    # Get probability predictions from top 3 candidates: RF (Tuned), LightGBM (Tuned), XGBoost (Tuned)
    m_rf = best_rf_clf
    m_lgb = best_lgb_clf
    m_xgb = best_xgb_clf

    p_rf_val = m_rf.predict_proba(X_val_raw)[:, 1]
    p_lgb_val = m_lgb.predict_proba(X_val_raw)[:, 1]
    p_xgb_val = m_xgb.predict_proba(X_val_raw)[:, 1]

    # 1. Equal-Weight Soft Voting (Average Probability)
    p_ens_val = (p_rf_val + p_lgb_val + p_xgb_val) / 3.0
    pred_ens_val = (p_ens_val >= 0.50).astype(int)
    res_ens_equal = eval_metrics(y_val, pred_ens_val, p_ens_val)

    # 2. Performance-Weighted Probability Ensemble
    # Weights proportional to validation balanced accuracy
    w_rf = wf_summary["Random Forest (Tuned)"]["balanced_accuracy_mean"]
    w_lgb = wf_summary["LightGBM (Tuned)"]["balanced_accuracy_mean"]
    w_xgb = wf_summary["XGBoost (Tuned)"]["balanced_accuracy_mean"]
    total_w = w_rf + w_lgb + w_xgb
    p_ens_weighted_val = (w_rf * p_rf_val + w_lgb * p_lgb_val + w_xgb * p_xgb_val) / total_w
    pred_ens_weighted_val = (p_ens_weighted_val >= 0.50).astype(int)
    res_ens_weighted = eval_metrics(y_val, pred_ens_weighted_val, p_ens_weighted_val)

    ensemble_results = {
        "Equal-Weight Ensemble (RF + LGB + XGB)": res_ens_equal,
        "Weighted Ensemble (RF + LGB + XGB)": res_ens_weighted,
    }
    for e_name, e_res in ensemble_results.items():
        print(f"  {e_name:42s} | Acc: {e_res['accuracy']:.4f} | Bal Acc: {e_res['balanced_accuracy']:.4f} | F1: {e_res['f1']:.4f} | AUC: {e_res['roc_auc']:.4f}")

    # -------------------------------------------------------------
    # Step 10: Model Ranking based on Val + Walk-Forward Stability
    # -------------------------------------------------------------
    print("\n[Step 10] Computing Multi-Criteria Model Ranking...")
    # Explicit mapping between tournament model names and walk-forward summary names
    MODEL_TO_WF_MAP = {
        "Random Forest": "Random Forest (Tuned)",
        "LightGBM": "LightGBM (Tuned)",
        "XGBoost": "XGBoost (Tuned)",
        "Extra Trees": "Extra Trees",
        "Gradient Boosting": "Gradient Boosting (Task 12)",
        "Logistic Regression": "Logistic Regression",
    }

    ranking_records = []
    for name, v_res in tournament_validation_results.items():
        wf_key = MODEL_TO_WF_MAP.get(name)
        wf = wf_summary.get(wf_key) if wf_key else None

        # Do NOT silently substitute validation metrics if walk-forward is unavailable
        wf_acc = wf["accuracy_mean"] if wf is not None else None
        wf_bal_acc = wf["balanced_accuracy_mean"] if wf is not None else None
        wf_auc = wf["roc_auc_mean"] if wf is not None else None

        # Composite ranking score:
        # If model participated in walk-forward cross-validation, combine validation and walk-forward metrics.
        # If model did not participate in walk-forward, composite score is based purely on validation metrics.
        if wf is not None:
            composite_score = (
                0.40 * v_res["balanced_accuracy"] +
                0.40 * wf_bal_acc +
                0.20 * (v_res["roc_auc"] or 0.5)
            )
        else:
            composite_score = (
                0.70 * v_res["balanced_accuracy"] +
                0.30 * (v_res["roc_auc"] or 0.5)
            )

        ranking_records.append({
            "model": name,
            "category": v_res["category"],
            "val_accuracy": v_res["accuracy"],
            "val_balanced_accuracy": v_res["balanced_accuracy"],
            "val_f1": v_res["f1"],
            "val_roc_auc": v_res["roc_auc"],
            "wf_accuracy_mean": wf_acc,
            "wf_balanced_accuracy_mean": wf_bal_acc,
            "wf_roc_auc_mean": wf_auc,
            "composite_score": composite_score,
        })

    df_ranking = pd.DataFrame(ranking_records).sort_values("composite_score", ascending=False).reset_index(drop=True)
    df_ranking["rank"] = df_ranking.index + 1
    print(df_ranking[["rank", "model", "category", "val_accuracy", "wf_accuracy_mean", "composite_score"]].to_string(index=False))

    winner_model_name = df_ranking.iloc[0]["model"]
    winner_config = tournament_models[winner_model_name]
    winner_model = fitted_models[winner_model_name]
    print(f"\nTournament Winner: {winner_model_name}")

    # -------------------------------------------------------------
    # Step 9: Confidence Analysis on Tournament Winner (Validation Set)
    # -------------------------------------------------------------
    print(f"\n[Step 9] Confidence Threshold Analysis on Winner ({winner_model_name})...")
    X_va_w = X_val_scaled if winner_config["use_scaled"] else X_val_raw
    val_probas_w = winner_model.predict_proba(X_va_w)[:, 1]

    confidence_levels = [0.50, 0.55, 0.60, 0.65, 0.70]
    conf_results = []
    for conf in confidence_levels:
        delta = conf - 0.50
        mask = (val_probas_w >= 0.50 + delta) | (val_probas_w <= 0.50 - delta)
        cnt = int(mask.sum())
        cov = float(cnt / len(val_probas_w) * 100)
        if cnt > 0:
            sel_preds = (val_probas_w[mask] >= 0.50).astype(int)
            sel_acc = float(accuracy_score(y_val[mask], sel_preds))
            sel_prec = float(precision_score(y_val[mask], sel_preds, zero_division=0))
        else:
            sel_acc = 0.0
            sel_prec = 0.0
        conf_results.append({
            "confidence_threshold": conf,
            "retained_count": cnt,
            "coverage_pct": cov,
            "accuracy": sel_acc,
            "precision": sel_prec,
        })
        print(f"  Confidence >= {int(conf*100)}% | Retained: {cnt:3d} ({cov:5.1f}% coverage) | Accuracy: {sel_acc*100:5.2f}% | Precision: {sel_prec*100:5.2f}%")

    # -------------------------------------------------------------
    # Step 11: Final Evaluation on Untouched Test Set (Once)
    # -------------------------------------------------------------
    print(f"\n[Step 11] Evaluating Winner ({winner_model_name}) on Untouched Test Set...")
    X_te_w = X_test_scaled if winner_config["use_scaled"] else X_test_raw
    y_test_pred = winner_model.predict(X_te_w)
    y_test_proba = winner_model.predict_proba(X_te_w)[:, 1]
    final_test_eval = eval_metrics(y_test, y_test_pred, y_test_proba)

    print(f"  Test Accuracy:          {final_test_eval['accuracy']:.4f}")
    print(f"  Test Balanced Accuracy: {final_test_eval['balanced_accuracy']:.4f}")
    print(f"  Test Precision:         {final_test_eval['precision']:.4f}")
    print(f"  Test Recall:            {final_test_eval['recall']:.4f}")
    print(f"  Test F1 Score:          {final_test_eval['f1']:.4f}")
    print(f"  Test ROC-AUC:           {final_test_eval['roc_auc']:.4f}")
    print(f"  Test Confusion Matrix:  {final_test_eval['confusion_matrix']}")

    # Benchmark comparison against prior baselines on the same test set
    benchmarks = {
        "Majority Baseline": {"accuracy": 0.4974, "balanced_accuracy": 0.5000, "f1": 0.0000, "roc_auc": 0.5000},
        "Always Up": {"accuracy": 0.5026, "balanced_accuracy": 0.5000, "f1": 0.6690, "roc_auc": 0.5000},
        "Previous-Day Momentum": {"accuracy": 0.5077, "balanced_accuracy": 0.5076, "f1": 0.5152, "roc_auc": 0.5076},
        "Task 12 Original Model (GBDT)": {"accuracy": 0.4718, "balanced_accuracy": 0.4717, "f1": 0.4798, "roc_auc": 0.4774},
        "Task 12.1 Optimized Model (ExtraTrees)": {"accuracy": 0.4872, "balanced_accuracy": 0.4881, "f1": 0.3750, "roc_auc": 0.4685},
        f"Task 12.3 Winner ({winner_model_name})": final_test_eval,
    }

    # -------------------------------------------------------------
    # Step 12: Save All Artifacts in Dedicated Directory
    # -------------------------------------------------------------
    print(f"\n[Step 12] Saving All Artifacts to {OUTPUT_DIR}...")
    model_save_path = os.path.join(OUTPUT_DIR, "best_tournament_model.joblib")
    scaler_save_path = os.path.join(OUTPUT_DIR, "tournament_scaler.joblib")
    feature_save_path = os.path.join(OUTPUT_DIR, "tournament_features.json")
    metadata_save_path = os.path.join(OUTPUT_DIR, "tournament_metadata.json")
    metrics_save_path = os.path.join(OUTPUT_DIR, "tournament_metrics.json")

    # CSV files requested in Step 12
    csv_model_comparison = os.path.join(OUTPUT_DIR, "model_comparison.csv")
    csv_walk_forward = os.path.join(OUTPUT_DIR, "walk_forward_results.csv")
    csv_feature_comparison = os.path.join(OUTPUT_DIR, "feature_comparison.csv")
    csv_ensemble_results = os.path.join(OUTPUT_DIR, "ensemble_results.csv")
    csv_confidence_results = os.path.join(OUTPUT_DIR, "confidence_results.csv")
    csv_model_ranking = os.path.join(OUTPUT_DIR, "model_ranking.csv")

    joblib.dump(winner_model, model_save_path)
    joblib.dump(scaler_all, scaler_save_path)

    with open(feature_save_path, "w") as f:
        json.dump(ALL_17_FEATURES, f, indent=2)

    # 1. Model comparison CSV
    pd.DataFrame(ranking_records).to_csv(csv_model_comparison, index=False)

    # 2. Walk-forward CSV
    wf_rows = []
    for m_k, m_v in wf_summary.items():
        wf_rows.append({"model": m_k, **m_v})
    pd.DataFrame(wf_rows).to_csv(csv_walk_forward, index=False)

    # 3. Feature comparison CSV
    pd.DataFrame(feature_group_results).to_csv(csv_feature_comparison, index=False)

    # 4. Ensemble results CSV
    ens_rows = []
    for e_k, e_v in ensemble_results.items():
        ens_rows.append({"ensemble": e_k, **e_v})
    pd.DataFrame(ens_rows).to_csv(csv_ensemble_results, index=False)

    # 5. Confidence results CSV
    pd.DataFrame(conf_results).to_csv(csv_confidence_results, index=False)

    # 6. Model ranking CSV
    df_ranking.to_csv(csv_model_ranking, index=False)

    # Full Metrics JSON
    tournament_payload = {
        "tournament_name": "Task 12.3 ML Model Tournament",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "models_evaluated": list(tournament_models.keys()),
        "models_unavailable": {
            "CatBoost": "Excluded to preserve lightweight dependencies and avoid binary incompatibilities; LightGBM, XGBoost, and HistGradientBoosting were evaluated.",
            "LSTM": "PyTorch/TensorFlow not installed; tabular dataset of 2,599 daily observations is not suitable for deep recurrent models without high risk of overfitting.",
            "GRU": "PyTorch/TensorFlow not installed; same reason as LSTM.",
        },
        "feature_groups": feature_group_results,
        "validation_results": tournament_validation_results,
        "tuned_hyperparameters": {
            "LightGBM": best_lgb_params,
            "Random_Forest": best_rf_params,
            "XGBoost": best_xgb_params,
        },
        "walk_forward_summary": wf_summary,
        "ensemble_results": ensemble_results,
        "model_ranking": df_ranking.to_dict(orient="records"),
        "winning_model": {
            "name": winner_model_name,
            "category": winner_config["category"],
            "hyperparameters": winner_model.get_params(),
        },
        "final_test_evaluation": final_test_eval,
        "benchmark_comparison": benchmarks,
        "confidence_thresholds": conf_results,
    }

    with open(metrics_save_path, "w") as f:
        json.dump(tournament_payload, f, indent=2)

    with open(metadata_save_path, "w") as f:
        json.dump({
            "task": "Task 12.3 Model Tournament",
            "date": datetime.now(timezone.utc).isoformat(),
            "winner": winner_model_name,
            "features_used": ALL_17_FEATURES,
            "test_accuracy": final_test_eval["accuracy"],
            "test_balanced_accuracy": final_test_eval["balanced_accuracy"],
            "test_roc_auc": final_test_eval["roc_auc"],
        }, f, indent=2)

    print("\nAll Tournament Artifacts Saved:")
    print(f"  - Model:             {model_save_path}")
    print(f"  - Scaler:            {scaler_save_path}")
    print(f"  - Features:          {feature_save_path}")
    print(f"  - Metrics JSON:      {metrics_save_path}")
    print(f"  - Model Comparison:  {csv_model_comparison}")
    print(f"  - Walk-Forward CSV:  {csv_walk_forward}")
    print(f"  - Feature Comp CSV:  {csv_feature_comparison}")
    print(f"  - Ensemble CSV:      {csv_ensemble_results}")
    print(f"  - Confidence CSV:    {csv_confidence_results}")
    print(f"  - Model Ranking CSV: {csv_model_ranking}")
    print("=" * 80)


if __name__ == "__main__":
    main()
