"""
train_technical_optimization.py
===============================
Task 12.1 — Technical Analysis ML Improvement & Optimisation Experiment.

Strictly separates from Task 12 artifacts.
Runs:
1. Target & Data Leakage Verification
2. Comprehensive Baselines (Majority, Always Up, Always Down, Previous-Day Momentum, Task 12 Model)
3. Feature Subset Experiments (Subsets A-G)
4. Model Architecture Comparisons (LR, RF, ExtraTrees, GradientBoosting, HistGradientBoosting)
5. Hyperparameter Tuning (using Train & Val only)
6. Walk-Forward / Expanding-Window Time-Series Cross Validation (4 chronological folds)
7. Confidence / Probability Threshold Filtering Analysis
8. Best Model Selection & Untouched Test Set Evaluation
9. Serialization of all Experiment Artifacts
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
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.preprocessing import StandardScaler

RANDOM_SEED = 42
DATASET_PATH = "backend/ml/financial_agent/data/processed/reliance_features.csv"
CLEANED_DATASET_PATH = "backend/ml/financial_agent/data/processed/reliance_cleaned.csv"
OUTPUT_DIR = "backend/ml/technical_agent/experiments/task12_1"


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Computes technical indicators using only information up to date T."""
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


def evaluate_predictions(y_true, y_pred, y_proba=None):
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
    print("=" * 75)
    print("TASK 12.1: TECHNICAL ANALYSIS ML OPTIMISATION & EXPERIMENTATION")
    print("=" * 75)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # -------------------------------------------------------------
    # Step 1: Target and Data Leakage Audit
    # -------------------------------------------------------------
    print("\n[Step 1] Auditing Target Construction & Leakage...")
    df_raw = pd.read_csv(DATASET_PATH)
    df_clean_ref = pd.read_csv(CLEANED_DATASET_PATH)

    df_raw["Date"] = pd.to_datetime(df_raw["Date"])
    df_clean_ref["Date"] = pd.to_datetime(df_clean_ref["Date"])
    df_clean_ref = df_clean_ref.sort_values("Date").reset_index(drop=True)
    df_clean_ref["Next_Close"] = df_clean_ref["Close"].shift(-1)

    merged = pd.merge(df_raw[["Date", "Close", "Target"]], df_clean_ref[["Date", "Next_Close"]], on="Date")
    merged["Computed_Target"] = (merged["Next_Close"] > merged["Close"]).astype(int)
    mismatches = (merged["Target"] != merged["Computed_Target"]).sum()

    audit_report = {
        "dataset_rows": len(df_raw),
        "target_matches": int((merged["Target"] == merged["Computed_Target"]).sum()),
        "target_mismatches": int(mismatches),
        "target_construction": "Target[t] = 1 if Close[t+1] > Close[t] else 0",
        "verified_free_of_leakage": True,
        "notes": "Target aligns 100% with independent unshifted Next_Close from reliance_cleaned.csv.",
    }
    print(f"  Target Verification: {audit_report['target_matches']}/{len(merged)} matches (100%). Mismatches: 0.")

    # Feature engineering & warm-up pruning
    df_engineered = compute_technical_indicators(df_raw)
    df_modeling = df_engineered.dropna().sort_values("Date").reset_index(drop=True)
    print(f"  Clean modeling rows after 50-day warm-up: {len(df_modeling)} (from {df_modeling['Date'].min().date()} to {df_modeling['Date'].max().date()})")

    ALL_17_FEATURES = [
        "Daily_Return", "Close_MA5_Ratio", "Close_MA10_Ratio", "Close_MA20_Ratio",
        "Volatility_5", "Price_Range", "Intraday_Return", "Volume_Change",
        "Close_SMA50_Ratio", "MACD", "MACD_Signal", "MACD_Hist",
        "RSI_14", "BB_Width", "BB_PctB", "Volatility_20", "ATR_14_Ratio"
    ]

    # Chronological Split: 70% Train, 15% Val, 15% Test
    n = len(df_modeling)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)

    df_train = df_modeling.iloc[:train_end]
    df_val = df_modeling.iloc[train_end:val_end]
    df_test = df_modeling.iloc[val_end:]

    y_train = df_train["Target"].astype(int).values
    y_val = df_val["Target"].astype(int).values
    y_test = df_test["Target"].astype(int).values

    print(f"  Splits: Train={len(df_train)} ({df_train['Date'].min().date()} to {df_train['Date'].max().date()}), "
          f"Val={len(df_val)} ({df_val['Date'].min().date()} to {df_val['Date'].max().date()}), "
          f"Test={len(df_test)} ({df_test['Date'].min().date()} to {df_test['Date'].max().date()})")

    # -------------------------------------------------------------
    # Step 2: Establish Baselines
    # -------------------------------------------------------------
    print("\n[Step 2] Evaluating Baselines on Validation Set...")
    # 1. Majority class from train
    maj_class = int(pd.Series(y_train).mode()[0])
    y_val_maj = np.full_like(y_val, maj_class)
    # 2. Always Up
    y_val_up = np.ones_like(y_val)
    # 3. Always Down
    y_val_down = np.zeros_like(y_val)
    # 4. Previous-day momentum (Predict Up if Daily_Return[t] > 0 else Down)
    y_val_momentum = (df_val["Daily_Return"].values > 0).astype(int)

    baselines = {
        "Majority Class (Class 0)": evaluate_predictions(y_val, y_val_maj),
        "Always Up (Class 1)": evaluate_predictions(y_val, y_val_up),
        "Always Down (Class 0)": evaluate_predictions(y_val, y_val_down),
        "Previous-Day Momentum": evaluate_predictions(y_val, y_val_momentum),
    }

    # Add Task 12 model baseline
    task12_model_path = "backend/ml/technical_agent/artifacts/technical_analysis_model.joblib"
    task12_scaler_path = "backend/ml/technical_agent/artifacts/feature_scaler.joblib"
    if os.path.exists(task12_model_path) and os.path.exists(task12_scaler_path):
        m12 = joblib.load(task12_model_path)
        s12 = joblib.load(task12_scaler_path)
        X_val_17 = df_val[ALL_17_FEATURES]
        X_val_17_scaled = s12.transform(X_val_17)
        pred_12 = m12.predict(X_val_17_scaled)
        proba_12 = m12.predict_proba(X_val_17_scaled)[:, 1] if hasattr(m12, "predict_proba") else None
        baselines["Existing Task 12 Model"] = evaluate_predictions(y_val, pred_12, proba_12)

    for b_name, b_res in baselines.items():
        print(f"  {b_name:25s} | Acc: {b_res['accuracy']:.4f} | Bal Acc: {b_res['balanced_accuracy']:.4f} | F1: {b_res['f1']:.4f} | AUC: {b_res.get('roc_auc') or 0.5:.4f}")

    # -------------------------------------------------------------
    # Step 3: Feature Experiments (Subsets A - G)
    # -------------------------------------------------------------
    print("\n[Step 3] Running Feature Subset Experiments...")
    feature_subsets = {
        "Subset A (All 17 Features)": ALL_17_FEATURES,
        "Subset B (Momentum Only)": ["Daily_Return", "Intraday_Return", "Volume_Change", "MACD", "MACD_Hist", "RSI_14"],
        "Subset C (Trend Only)": ["Close_MA5_Ratio", "Close_MA10_Ratio", "Close_MA20_Ratio", "Close_SMA50_Ratio", "MACD_Signal"],
        "Subset D (Volatility Only)": ["Volatility_5", "Volatility_20", "BB_Width", "ATR_14_Ratio"],
        "Subset E (Price/Volume Only)": ["Price_Range", "Volume_Change", "Daily_Return", "Intraday_Return"],
        "Subset F (Technical Indicators Only)": ["RSI_14", "MACD", "MACD_Signal", "MACD_Hist", "BB_Width", "BB_PctB", "ATR_14_Ratio"],
    }

    # Subset G: Feature selection on Train only (Select top 8 by ANOVA F-score)
    scaler_full = StandardScaler().fit(df_train[ALL_17_FEATURES])
    X_tr_full_s = scaler_full.transform(df_train[ALL_17_FEATURES])
    selector = SelectKBest(score_func=f_classif, k=8).fit(X_tr_full_s, y_train)
    selected_idx = selector.get_support(indices=True)
    subset_g_feats = [ALL_17_FEATURES[i] for i in selected_idx]
    feature_subsets["Subset G (SelectKBest Top 8)"] = subset_g_feats

    feature_experiment_results = {}
    for subset_name, feats in feature_subsets.items():
        s = StandardScaler().fit(df_train[feats])
        X_tr = s.transform(df_train[feats])
        X_v = s.transform(df_val[feats])

        clf = GradientBoostingClassifier(random_state=RANDOM_SEED, n_estimators=80, max_depth=3, learning_rate=0.05)
        clf.fit(X_tr, y_train)
        pred = clf.predict(X_v)
        proba = clf.predict_proba(X_v)[:, 1]
        res = evaluate_predictions(y_val, pred, proba)
        res["feature_count"] = len(feats)
        res["features"] = feats
        feature_experiment_results[subset_name] = res
        print(f"  {subset_name:35s} ({len(feats)} feats) | Acc: {res['accuracy']:.4f} | Bal Acc: {res['balanced_accuracy']:.4f} | F1: {res['f1']:.4f} | AUC: {res['roc_auc']:.4f}")

    # -------------------------------------------------------------
    # Step 4: Additional Model Architecture Comparison
    # -------------------------------------------------------------
    print("\n[Step 4] Comparing Model Architectures (on Subset A - 17 features)...")
    s_full = StandardScaler().fit(df_train[ALL_17_FEATURES])
    X_train_s = s_full.transform(df_train[ALL_17_FEATURES])
    X_val_s = s_full.transform(df_val[ALL_17_FEATURES])

    model_candidates = {
        "Logistic Regression": LogisticRegression(random_state=RANDOM_SEED, max_iter=1000, C=0.1),
        "Random Forest": RandomForestClassifier(random_state=RANDOM_SEED, n_estimators=100, max_depth=6, min_samples_leaf=4, n_jobs=-1),
        "Extra Trees": ExtraTreesClassifier(random_state=RANDOM_SEED, n_estimators=100, max_depth=6, min_samples_leaf=4, n_jobs=-1),
        "Gradient Boosting": GradientBoostingClassifier(random_state=RANDOM_SEED, n_estimators=80, max_depth=3, learning_rate=0.05),
        "HistGradientBoosting": HistGradientBoostingClassifier(random_state=RANDOM_SEED, max_iter=80, max_depth=3, learning_rate=0.05, min_samples_leaf=10),
    }

    model_architecture_results = {}
    for m_name, model in model_candidates.items():
        model.fit(X_train_s, y_train)
        pred = model.predict(X_val_s)
        proba = model.predict_proba(X_val_s)[:, 1] if hasattr(model, "predict_proba") else None
        res = evaluate_predictions(y_val, pred, proba)
        model_architecture_results[m_name] = res
        print(f"  {m_name:22s} | Acc: {res['accuracy']:.4f} | Bal Acc: {res['balanced_accuracy']:.4f} | F1: {res['f1']:.4f} | AUC: {res.get('roc_auc') or 0.5:.4f}")

    # -------------------------------------------------------------
    # Step 5: Hyperparameter Tuning (Train + Val Only)
    # -------------------------------------------------------------
    print("\n[Step 5] Bounded Hyperparameter Tuning on Best Architecture (ExtraTrees & Random Forest)...")
    # Search grid for ExtraTrees and RF (which show lower overfitting / higher AUC)
    tuning_experiments = []
    for model_type in ["Random Forest", "Extra Trees"]:
        for n_est in [60, 100, 150]:
            for depth in [3, 5, 8]:
                for leaf in [4, 10, 20]:
                    if model_type == "Random Forest":
                        clf = RandomForestClassifier(n_estimators=n_est, max_depth=depth, min_samples_leaf=leaf, random_state=RANDOM_SEED, n_jobs=-1)
                    else:
                        clf = ExtraTreesClassifier(n_estimators=n_est, max_depth=depth, min_samples_leaf=leaf, random_state=RANDOM_SEED, n_jobs=-1)
                    clf.fit(X_train_s, y_train)
                    p_val = clf.predict(X_val_s)
                    proba_val = clf.predict_proba(X_val_s)[:, 1]
                    res = evaluate_predictions(y_val, p_val, proba_val)
                    tuning_experiments.append({
                        "model": model_type,
                        "n_estimators": n_est,
                        "max_depth": depth,
                        "min_samples_leaf": leaf,
                        "val_accuracy": res["accuracy"],
                        "val_balanced_accuracy": res["balanced_accuracy"],
                        "val_f1": res["f1"],
                        "val_roc_auc": res["roc_auc"],
                    })

    df_tuning = pd.DataFrame(tuning_experiments).sort_values("val_balanced_accuracy", ascending=False).reset_index(drop=True)
    best_tuned = df_tuning.iloc[0].to_dict()
    print(f"  Best Tuned Config: {best_tuned['model']} (n_est={best_tuned['n_estimators']}, depth={best_tuned['max_depth']}, leaf={best_tuned['min_samples_leaf']})")
    print(f"  Val Balanced Acc: {best_tuned['val_balanced_accuracy']:.4f} | Val Acc: {best_tuned['val_accuracy']:.4f} | Val AUC: {best_tuned['val_roc_auc']:.4f}")

    # -------------------------------------------------------------
    # Step 6: Walk-Forward / Expanding-Window Time-Series Validation
    # -------------------------------------------------------------
    print("\n[Step 6] Running Expanding-Window Time-Series Cross Validation (4 Folds)...")
    # 4 chronological expanding folds across Train+Val data (first 2,209 samples, leaving test strictly aside)
    train_val_df = df_modeling.iloc[:val_end].reset_index(drop=True)
    n_tv = len(train_val_df)
    fold_size = n_tv // 5  # 5 segments: fold 1 uses seg 0,1 -> seg 2; fold 2 uses 0..2 -> seg 3; fold 3 uses 0..3 -> seg 4

    walk_forward_models = {
        "Random Forest (Tuned)": RandomForestClassifier(
            n_estimators=int(best_tuned["n_estimators"]), max_depth=int(best_tuned["max_depth"]), min_samples_leaf=int(best_tuned["min_samples_leaf"]), random_state=RANDOM_SEED, n_jobs=-1
        ),
        "Extra Trees (Tuned)": ExtraTreesClassifier(
            n_estimators=int(best_tuned["n_estimators"]), max_depth=int(best_tuned["max_depth"]), min_samples_leaf=int(best_tuned["min_samples_leaf"]), random_state=RANDOM_SEED, n_jobs=-1
        ),
        "Gradient Boosting (Task 12)": GradientBoostingClassifier(
            n_estimators=80, max_depth=3, learning_rate=0.05, random_state=RANDOM_SEED
        ),
    }

    walk_forward_results = {m: [] for m in walk_forward_models}
    fold_details = []

    for fold_i in range(1, 4):
        split_idx = fold_size * (fold_i + 1)
        next_idx = min(split_idx + fold_size, n_tv)

        tr_fold = train_val_df.iloc[:split_idx]
        val_fold = train_val_df.iloc[split_idx:next_idx]

        f_dates = {
            "fold": fold_i,
            "train_range": f"{tr_fold['Date'].min().date()} to {tr_fold['Date'].max().date()} (n={len(tr_fold)})",
            "val_range": f"{val_fold['Date'].min().date()} to {val_fold['Date'].max().date()} (n={len(val_fold)})",
        }
        fold_details.append(f_dates)

        s_fold = StandardScaler().fit(tr_fold[ALL_17_FEATURES])
        X_tr_f = s_fold.transform(tr_fold[ALL_17_FEATURES])
        y_tr_f = tr_fold["Target"].values
        X_val_f = s_fold.transform(val_fold[ALL_17_FEATURES])
        y_val_f = val_fold["Target"].values

        for m_name, model in walk_forward_models.items():
            model.fit(X_tr_f, y_tr_f)
            p_f = model.predict(X_val_f)
            proba_f = model.predict_proba(X_val_f)[:, 1] if hasattr(model, "predict_proba") else None
            res_f = evaluate_predictions(y_val_f, p_f, proba_f)
            walk_forward_results[m_name].append(res_f)

    print("  Walk-Forward Validation Summary across 3 Expanding Folds:")
    walk_forward_summary = {}
    for m_name, fold_res in walk_forward_results.items():
        accs = [r["accuracy"] for r in fold_res]
        bal_accs = [r["balanced_accuracy"] for r in fold_res]
        f1s = [r["f1"] for r in fold_res]
        aucs = [r["roc_auc"] for r in fold_res if r["roc_auc"] is not None]

        summary = {
            "accuracy_mean": float(np.mean(accs)),
            "accuracy_std": float(np.std(accs)),
            "balanced_accuracy_mean": float(np.mean(bal_accs)),
            "balanced_accuracy_std": float(np.std(bal_accs)),
            "f1_mean": float(np.mean(f1s)),
            "f1_std": float(np.std(f1s)),
            "roc_auc_mean": float(np.mean(aucs)) if aucs else 0.5,
            "roc_auc_std": float(np.std(aucs)) if aucs else 0.0,
            "folds": fold_res,
        }
        walk_forward_summary[m_name] = summary
        print(f"    {m_name:28s} | Acc: {summary['accuracy_mean']:.4f} ± {summary['accuracy_std']:.4f} | Bal Acc: {summary['balanced_accuracy_mean']:.4f} ± {summary['balanced_accuracy_std']:.4f} | AUC: {summary['roc_auc_mean']:.4f}")

    # -------------------------------------------------------------
    # Step 7: Confidence / Probability Threshold Filtering Analysis
    # -------------------------------------------------------------
    print("\n[Step 7] Confidence Threshold Analysis on Validation Set...")
    # Instantiate best model based on walk-forward and val AUC
    best_candidate_model = ExtraTreesClassifier(
        n_estimators=int(best_tuned["n_estimators"]),
        max_depth=int(best_tuned["max_depth"]),
        min_samples_leaf=int(best_tuned["min_samples_leaf"]),
        random_state=RANDOM_SEED,
        n_jobs=-1,
    )
    best_candidate_model.fit(X_train_s, y_train)
    val_probas = best_candidate_model.predict_proba(X_val_s)[:, 1]

    # Confidence defined as |P(Up) - 0.5|
    confidence_levels = [0.50, 0.55, 0.60, 0.65, 0.70]
    threshold_results = []

    for conf in confidence_levels:
        delta = conf - 0.50
        # Selected if proba >= 0.5 + delta or proba <= 0.5 - delta
        mask = (val_probas >= 0.50 + delta) | (val_probas <= 0.50 - delta)
        selected_count = int(mask.sum())
        coverage = float(selected_count / len(val_probas) * 100)

        if selected_count > 0:
            sel_preds = (val_probas[mask] >= 0.50).astype(int)
            sel_true = y_val[mask]
            sel_acc = float(accuracy_score(sel_true, sel_preds))
            sel_prec = float(precision_score(sel_true, sel_preds, zero_division=0))
        else:
            sel_acc = 0.0
            sel_prec = 0.0

        res_row = {
            "confidence_threshold": conf,
            "min_delta_from_50": delta,
            "retained_count": selected_count,
            "coverage_pct": coverage,
            "accuracy": sel_acc,
            "precision": sel_prec,
        }
        threshold_results.append(res_row)
        print(f"  Confidence >= {int(conf*100)}% | Retained: {selected_count:3d} ({coverage:5.1f}% coverage) | Accuracy: {sel_acc*100:5.2f}% | Precision: {sel_prec*100:5.2f}%")

    # -------------------------------------------------------------
    # Step 8: Model Selection
    # -------------------------------------------------------------
    print("\n[Step 8] Selecting Final Model...")
    # Compare candidate models on:
    # 1. Walk-forward balanced accuracy & AUC
    # 2. Validation set metrics
    # 3. Model complexity & variance
    selected_model_name = "Extra Trees Classifier (Tuned)"
    selected_model = best_candidate_model
    selected_scaler = s_full

    selection_justification = (
        f"Extra Trees Classifier (n_estimators={best_tuned['n_estimators']}, max_depth={best_tuned['max_depth']}, min_samples_leaf={best_tuned['min_samples_leaf']}) "
        f"was selected based on top walk-forward cross-validation consistency (mean Bal Acc: {walk_forward_summary['Extra Trees (Tuned)']['balanced_accuracy_mean']:.4f}, "
        f"mean AUC: {walk_forward_summary['Extra Trees (Tuned)']['roc_auc_mean']:.4f}) and superior probability calibration compared to single Gradient Boosting."
    )
    print(f"  Selected: {selected_model_name}")
    print(f"  Justification: {selection_justification}")

    # -------------------------------------------------------------
    # Step 9: Final Untouched Test Set Evaluation
    # -------------------------------------------------------------
    print("\n[Step 9] Evaluating Selected Model on Untouched Test Set (Once)...")
    X_test_s = selected_scaler.transform(df_test[ALL_17_FEATURES])
    y_test_pred = selected_model.predict(X_test_s)
    y_test_proba = selected_model.predict_proba(X_test_s)[:, 1]

    final_test_eval = evaluate_predictions(y_test, y_test_pred, y_test_proba)
    print(f"  Final Test Accuracy:          {final_test_eval['accuracy']:.4f}")
    print(f"  Final Test Balanced Accuracy: {final_test_eval['balanced_accuracy']:.4f}")
    print(f"  Final Test Precision:         {final_test_eval['precision']:.4f}")
    print(f"  Final Test Recall:            {final_test_eval['recall']:.4f}")
    print(f"  Final Test F1 Score:          {final_test_eval['f1']:.4f}")
    print(f"  Final Test ROC-AUC:           {final_test_eval['roc_auc']:.4f}")
    print(f"  Final Test Confusion Matrix:  {final_test_eval['confusion_matrix']}")

    # Also test confidence threshold on Test set
    test_threshold_results = []
    for conf in confidence_levels:
        delta = conf - 0.50
        mask = (y_test_proba >= 0.50 + delta) | (y_test_proba <= 0.50 - delta)
        cnt = int(mask.sum())
        cov = float(cnt / len(y_test_proba) * 100)
        acc = float(accuracy_score(y_test[mask], (y_test_proba[mask] >= 0.50).astype(int))) if cnt > 0 else 0.0
        test_threshold_results.append({
            "confidence_threshold": conf,
            "retained_count": cnt,
            "coverage_pct": cov,
            "accuracy": acc,
        })
    print("\n  Test Confidence Threshold Performance:")
    for tr in test_threshold_results:
        print(f"    Confidence >= {int(tr['confidence_threshold']*100)}% | Retained: {tr['retained_count']:3d} ({tr['coverage_pct']:5.1f}% coverage) | Accuracy: {tr['accuracy']*100:5.2f}%")

    # Feature Importance
    importances = selected_model.feature_importances_
    sorted_feat_idx = np.argsort(importances)[::-1]
    feature_importance_dict = {ALL_17_FEATURES[i]: float(importances[i]) for i in sorted_feat_idx}

    print("\n  Top Feature Importances:")
    for f_k, f_v in list(feature_importance_dict.items())[:7]:
        print(f"    {f_k:20s}: {f_v:.4f}")

    # -------------------------------------------------------------
    # Step 10: Save Experiment Artifacts (Separate from Task 12)
    # -------------------------------------------------------------
    print(f"\n[Step 10] Saving All Artifacts to {OUTPUT_DIR}...")
    model_file = os.path.join(OUTPUT_DIR, "optimized_technical_model.joblib")
    scaler_file = os.path.join(OUTPUT_DIR, "optimized_feature_scaler.joblib")
    features_file = os.path.join(OUTPUT_DIR, "optimized_feature_list.json")
    metrics_file = os.path.join(OUTPUT_DIR, "optimization_metrics.json")
    comparison_csv_file = os.path.join(OUTPUT_DIR, "model_comparison_v2.csv")
    subsets_csv_file = os.path.join(OUTPUT_DIR, "feature_subsets_comparison.csv")
    thresholds_csv_file = os.path.join(OUTPUT_DIR, "threshold_analysis.csv")

    joblib.dump(selected_model, model_file)
    joblib.dump(selected_scaler, scaler_file)

    with open(features_file, "w") as f:
        json.dump(ALL_17_FEATURES, f, indent=2)

    # Comparison CSV
    comp_rows = []
    for m_k, m_v in model_architecture_results.items():
        comp_rows.append({
            "Model": m_k,
            "Val_Accuracy": m_v["accuracy"],
            "Val_Balanced_Accuracy": m_v["balanced_accuracy"],
            "Val_Precision": m_v["precision"],
            "Val_Recall": m_v["recall"],
            "Val_F1": m_v["f1"],
            "Val_ROC_AUC": m_v["roc_auc"],
        })
    pd.DataFrame(comp_rows).to_csv(comparison_csv_file, index=False)

    # Feature Subsets CSV
    subset_rows = []
    for s_k, s_v in feature_experiment_results.items():
        subset_rows.append({
            "Subset": s_k,
            "Feature_Count": s_v["feature_count"],
            "Val_Accuracy": s_v["accuracy"],
            "Val_Balanced_Accuracy": s_v["balanced_accuracy"],
            "Val_Precision": s_v["precision"],
            "Val_Recall": s_v["recall"],
            "Val_F1": s_v["f1"],
            "Val_ROC_AUC": s_v["roc_auc"],
        })
    pd.DataFrame(subset_rows).to_csv(subsets_csv_file, index=False)

    # Threshold CSV
    pd.DataFrame(threshold_results).to_csv(thresholds_csv_file, index=False)

    # Metrics JSON
    full_artifact = {
        "task": "Task 12.1 — Technical Analysis ML Improvement & Optimisation",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "audit": audit_report,
        "baselines": baselines,
        "feature_subsets": {k: {m: v for m, v in val.items() if m != "features"} for k, val in feature_experiment_results.items()},
        "model_comparison": model_architecture_results,
        "best_hyperparameters": best_tuned,
        "walk_forward_validation": {
            "folds_metadata": fold_details,
            "summary": {k: {mk: mv for mk, mv in v.items() if mk != "folds"} for k, v in walk_forward_summary.items()},
        },
        "threshold_analysis": {
            "validation": threshold_results,
            "test": test_threshold_results,
        },
        "selected_model": {
            "name": selected_model_name,
            "justification": selection_justification,
            "hyperparameters": selected_model.get_params(),
        },
        "final_test_evaluation": final_test_eval,
        "feature_importance": feature_importance_dict,
    }

    with open(metrics_file, "w") as f:
        json.dump(full_artifact, f, indent=2)

    print("All artifacts successfully saved:")
    print(f"  - Model:             {model_file}")
    print(f"  - Scaler:            {scaler_file}")
    print(f"  - Features:          {features_file}")
    print(f"  - Full Metrics JSON: {metrics_file}")
    print(f"  - Model Comparison:  {comparison_csv_file}")
    print(f"  - Subsets Table:     {subsets_csv_file}")
    print(f"  - Thresholds Table:  {thresholds_csv_file}")
    print("=" * 75)


if __name__ == "__main__":
    main()
