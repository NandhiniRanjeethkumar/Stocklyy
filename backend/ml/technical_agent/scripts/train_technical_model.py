"""
train_technical_model.py
========================
Phase A Training Pipeline for Technical Analysis Agent.

Reproducible script for:
1. Dataset verification & re-inspection
2. Feature engineering (SMA, EMA, RSI, MACD, Bollinger Bands, ATR, Volatility)
3. Strict chronological train / validation / test split (70 / 15 / 15)
4. Majority-class baseline calculation
5. Model training & comparison (Logistic Regression, Random Forest, Gradient Boosting)
6. Model selection based purely on Validation performance
7. Final untouched evaluation on Test set
8. Artifact serialization (model, scaler, metadata, metrics, feature importances)
"""

import json
import os
import sys
from datetime import datetime
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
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
OUTPUT_DIR = "backend/ml/technical_agent/artifacts"


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Computes standard technical indicators strictly using past data up to date T.
    Formulae and parameters:
    - SMA_50: 50-day simple moving average of Close
    - EMA_12: 12-day exponential moving average of Close
    - EMA_26: 26-day exponential moving average of Close
    - MACD: EMA_12 - EMA_26
    - MACD_Signal: 9-day EMA of MACD
    - MACD_Hist: MACD - MACD_Signal
    - RSI_14: 14-day Relative Strength Index (Wilder's smoothing)
    - BB_Middle: 20-day SMA of Close
    - BB_Upper: BB_Middle + 2 * 20-day rolling std of Close
    - BB_Lower: BB_Middle - 2 * 20-day rolling std of Close
    - BB_Width: (BB_Upper - BB_Lower) / BB_Middle
    - BB_PctB: (Close - BB_Lower) / (BB_Upper - BB_Lower + 1e-9)
    - Volatility_20: 20-day rolling std of Daily_Return
    - ATR_14: 14-day Average True Range (TR = max(H-L, |H-PrevClose|, |L-PrevClose|))
    """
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

    # 3. RSI (14 periods, Wilder's smoothing)
    delta = data["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    data["RSI_14"] = 100 - (100 / (1 + rs))

    # 4. Bollinger Bands (20 periods, 2 std deviations)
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


def main():
    print("=" * 70)
    print("TECHNICAL ANALYSIS AGENT: PHASE A MODEL TRAINING")
    print("=" * 70)

    # Step 1: Re-inspect dataset
    if not os.path.exists(DATASET_PATH):
        print(f"ERROR: Dataset not found at {DATASET_PATH}")
        sys.exit(1)

    raw_df = pd.read_csv(DATASET_PATH)
    print(f"Dataset path: {DATASET_PATH}")
    print(f"Raw shape: {raw_df.shape[0]} rows x {raw_df.shape[1]} columns")

    # Date handling and sorting verification
    raw_df["Date"] = pd.to_datetime(raw_df["Date"])
    raw_df = raw_df.sort_values("Date").reset_index(drop=True)
    start_date = raw_df["Date"].min().strftime("%Y-%m-%d")
    end_date = raw_df["Date"].max().strftime("%Y-%m-%d")
    print(f"Date range: {start_date} to {end_date}")
    print(f"Duplicate rows: {raw_df.duplicated().sum()}")
    print(f"Duplicate dates: {raw_df['Date'].duplicated().sum()}")
    print(f"Target distribution in raw data:\n{raw_df['Target'].value_counts(normalize=True).to_dict()}")

    # Step 2: Feature Engineering
    df_engineered = compute_technical_indicators(raw_df)

    # Drop warm-up rows caused by 50-period SMA
    initial_rows = len(df_engineered)
    df_clean = df_engineered.dropna().reset_index(drop=True)
    dropped_warmup = initial_rows - len(df_clean)
    print(f"\nWarm-up window rows dropped (due to 50-period rolling indicators): {dropped_warmup}")
    print(f"Clean modeling dataset shape: {df_clean.shape[0]} rows x {df_clean.shape[1]} columns")
    print(f"Clean modeling date range: {df_clean['Date'].min().strftime('%Y-%m-%d')} to {df_clean['Date'].max().strftime('%Y-%m-%d')}")

    # Feature selection:
    # Strictly exclude raw non-stationary price levels, future fields, metadata, and the target.
    # Exclude: Date, Symbol, Series, Target, raw Close/Open/High/Low/Last/Prev Close/VWAP, Turnover, Deliverable Volume, %Deliverble
    feature_cols = [
        # Original momentum and moving average ratios from features.csv
        "Daily_Return",
        "Close_MA5_Ratio",
        "Close_MA10_Ratio",
        "Close_MA20_Ratio",
        "Volatility_5",
        "Price_Range",
        "Intraday_Return",
        "Volume_Change",
        # Newly engineered indicators
        "Close_SMA50_Ratio",
        "MACD",
        "MACD_Signal",
        "MACD_Hist",
        "RSI_14",
        "BB_Width",
        "BB_PctB",
        "Volatility_20",
        "ATR_14_Ratio",
    ]

    print(f"\nSelected Feature count: {len(feature_cols)}")
    print(f"Feature list:\n{json.dumps(feature_cols, indent=2)}")

    X = df_clean[feature_cols]
    y = df_clean["Target"].astype(int)

    # Step 3: Chronological Data Split (70% Train, 15% Validation, 15% Test)
    n = len(df_clean)
    train_end = int(n * 0.70)
    val_end = int(n * 0.85)

    X_train, y_train = X.iloc[:train_end], y.iloc[:train_end]
    X_val, y_val = X.iloc[train_end:val_end], y.iloc[train_end:val_end]
    X_test, y_test = X.iloc[val_end:], y.iloc[val_end:]

    dates_train = (df_clean["Date"].iloc[0].strftime("%Y-%m-%d"), df_clean["Date"].iloc[train_end - 1].strftime("%Y-%m-%d"))
    dates_val = (df_clean["Date"].iloc[train_end].strftime("%Y-%m-%d"), df_clean["Date"].iloc[val_end - 1].strftime("%Y-%m-%d"))
    dates_test = (df_clean["Date"].iloc[val_end].strftime("%Y-%m-%d"), df_clean["Date"].iloc[-1].strftime("%Y-%m-%d"))

    split_info = {
        "train": {
            "count": len(X_train),
            "start_date": dates_train[0],
            "end_date": dates_train[1],
            "class_distribution": y_train.value_counts(normalize=True).to_dict(),
        },
        "validation": {
            "count": len(X_val),
            "start_date": dates_val[0],
            "end_date": dates_val[1],
            "class_distribution": y_val.value_counts(normalize=True).to_dict(),
        },
        "test": {
            "count": len(X_test),
            "start_date": dates_test[0],
            "end_date": dates_test[1],
            "class_distribution": y_test.value_counts(normalize=True).to_dict(),
        },
    }

    print("\nChronological Split Summary:")
    for split_name, s_info in split_info.items():
        print(f"  {split_name.upper()}: {s_info['count']} samples | {s_info['start_date']} to {s_info['end_date']} | Up: {s_info['class_distribution'].get(1, 0):.3f}")

    # Step 4: Baseline (Majority Class in Training Set)
    majority_class = int(y_train.mode()[0])
    y_val_baseline = np.full(shape=len(y_val), fill_value=majority_class)
    baseline_val_metrics = {
        "majority_class": majority_class,
        "accuracy": float(accuracy_score(y_val, y_val_baseline)),
        "balanced_accuracy": float(balanced_accuracy_score(y_val, y_val_baseline)),
        "precision": float(precision_score(y_val, y_val_baseline, zero_division=0)),
        "recall": float(recall_score(y_val, y_val_baseline, zero_division=0)),
        "f1": float(f1_score(y_val, y_val_baseline, zero_division=0)),
        "roc_auc": 0.5,
    }
    print(f"\nBaseline (Majority Class {majority_class}) on Validation:")
    print(f"  Accuracy: {baseline_val_metrics['accuracy']:.4f}")
    print(f"  F1 Score: {baseline_val_metrics['f1']:.4f}")

    # Preprocessing: Fit scaler ONLY on X_train
    scaler = StandardScaler()
    X_train_scaled = scaler.fit_transform(X_train)
    X_val_scaled = scaler.transform(X_val)
    X_test_scaled = scaler.transform(X_test)

    # Step 5: Train Candidate Models
    models = {
        "Logistic Regression": LogisticRegression(random_state=RANDOM_SEED, max_iter=1000, C=0.1),
        "Random Forest": RandomForestClassifier(
            n_estimators=100, max_depth=6, min_samples_split=10, min_samples_leaf=4, random_state=RANDOM_SEED, n_jobs=-1
        ),
        "Gradient Boosting": GradientBoostingClassifier(
            n_estimators=80, max_depth=3, learning_rate=0.05, min_samples_split=10, min_samples_leaf=4, random_state=RANDOM_SEED
        ),
    }

    validation_results = {}
    fitted_models = {}

    print("\nTraining and Evaluating on Validation Set:")
    for name, model in models.items():
        # Fit on scaled training set
        model.fit(X_train_scaled, y_train)
        fitted_models[name] = model

        # Predict on validation set
        y_val_pred = model.predict(X_val_scaled)
        y_val_proba = model.predict_proba(X_val_scaled)[:, 1] if hasattr(model, "predict_proba") else None

        acc = accuracy_score(y_val, y_val_pred)
        bal_acc = balanced_accuracy_score(y_val, y_val_pred)
        prec = precision_score(y_val, y_val_pred, zero_division=0)
        rec = recall_score(y_val, y_val_pred, zero_division=0)
        f1 = f1_score(y_val, y_val_pred, zero_division=0)
        auc = roc_auc_score(y_val, y_val_proba) if y_val_proba is not None else None
        cm = confusion_matrix(y_val, y_val_pred).tolist()

        validation_results[name] = {
            "accuracy": float(acc),
            "balanced_accuracy": float(bal_acc),
            "precision": float(prec),
            "recall": float(rec),
            "f1": float(f1),
            "roc_auc": float(auc) if auc is not None else None,
            "confusion_matrix": cm,
        }

        print(f"  [{name}]")
        print(f"    Accuracy: {acc:.4f} | Bal Acc: {bal_acc:.4f} | Precision: {prec:.4f} | Recall: {rec:.4f} | F1: {f1:.4f} | AUC: {auc:.4f}")

    # Step 6: Model Selection based on Validation Metrics
    # Choose by validation balanced accuracy / F1 score
    best_model_name = max(validation_results, key=lambda k: (validation_results[k]["balanced_accuracy"], validation_results[k]["f1"]))
    best_model = fitted_models[best_model_name]
    selection_reason = (
        f"Selected '{best_model_name}' based on the highest validation balanced accuracy "
        f"({validation_results[best_model_name]['balanced_accuracy']:.4f}) and F1 score "
        f"({validation_results[best_model_name]['f1']:.4f}) among candidate models."
    )
    print(f"\nModel Selection: {best_model_name}")
    print(f"Reason: {selection_reason}")

    # Step 7: Final Untouched Evaluation on Test Set
    y_test_pred = best_model.predict(X_test_scaled)
    y_test_proba = best_model.predict_proba(X_test_scaled)[:, 1] if hasattr(best_model, "predict_proba") else None

    test_acc = accuracy_score(y_test, y_test_pred)
    test_bal_acc = balanced_accuracy_score(y_test, y_test_pred)
    test_prec = precision_score(y_test, y_test_pred, zero_division=0)
    test_rec = recall_score(y_test, y_test_pred, zero_division=0)
    test_f1 = f1_score(y_test, y_test_pred, zero_division=0)
    test_auc = roc_auc_score(y_test, y_test_proba) if y_test_proba is not None else None
    test_cm = confusion_matrix(y_test, y_test_pred).tolist()

    test_results = {
        "model_name": best_model_name,
        "accuracy": float(test_acc),
        "balanced_accuracy": float(test_bal_acc),
        "precision": float(test_prec),
        "recall": float(test_rec),
        "f1": float(test_f1),
        "roc_auc": float(test_auc) if test_auc is not None else None,
        "confusion_matrix": test_cm,
    }

    print("\nFinal Evaluation on Untouched Test Set:")
    print(f"  Model: {best_model_name}")
    print(f"  Accuracy:          {test_acc:.4f}")
    print(f"  Balanced Accuracy: {test_bal_acc:.4f}")
    print(f"  Precision:         {test_prec:.4f}")
    print(f"  Recall:            {test_rec:.4f}")
    print(f"  F1 Score:          {test_f1:.4f}")
    print(f"  ROC-AUC:           {test_auc:.4f}")
    print(f"  Confusion Matrix:  {test_cm}")

    # Feature Importance (if tree-based or coefficients if linear)
    feature_importance = {}
    if hasattr(best_model, "feature_importances_"):
        importances = best_model.feature_importances_
        sorted_idx = np.argsort(importances)[::-1]
        for idx in sorted_idx:
            feature_importance[feature_cols[idx]] = float(importances[idx])
    elif hasattr(best_model, "coef_"):
        coefs = best_model.coef_[0]
        sorted_idx = np.argsort(np.abs(coefs))[::-1]
        for idx in sorted_idx:
            feature_importance[feature_cols[idx]] = float(coefs[idx])

    print("\nTop 7 Feature Importances / Coefficients:")
    for f_name, f_val in list(feature_importance.items())[:7]:
        print(f"  {f_name}: {f_val:.4f}")

    # Step 8: Save Artifacts
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    model_path = os.path.join(OUTPUT_DIR, "technical_analysis_model.joblib")
    scaler_path = os.path.join(OUTPUT_DIR, "feature_scaler.joblib")
    feature_list_path = os.path.join(OUTPUT_DIR, "feature_list.json")
    metadata_path = os.path.join(OUTPUT_DIR, "model_metadata.json")
    metrics_path = os.path.join(OUTPUT_DIR, "training_metrics.json")
    comparison_csv_path = os.path.join(OUTPUT_DIR, "model_comparison.csv")

    # 1. Serialized model and scaler
    joblib.dump(best_model, model_path)
    joblib.dump(scaler, scaler_path)

    # 2. Feature list
    with open(feature_list_path, "w") as f:
        json.dump(feature_cols, f, indent=2)

    # 3. Model comparison table CSV
    comparison_rows = []
    for name, res in validation_results.items():
        comparison_rows.append({
            "Model": name,
            "Val_Accuracy": res["accuracy"],
            "Val_Balanced_Accuracy": res["balanced_accuracy"],
            "Val_Precision": res["precision"],
            "Val_Recall": res["recall"],
            "Val_F1": res["f1"],
            "Val_ROC_AUC": res["roc_auc"],
        })
    pd.DataFrame(comparison_rows).to_csv(comparison_csv_path, index=False)

    # 4. Training metrics
    full_metrics = {
        "baseline_validation": baseline_val_metrics,
        "models_validation": validation_results,
        "selected_model": best_model_name,
        "selection_reason": selection_reason,
        "final_test": test_results,
        "feature_importance": feature_importance,
    }
    with open(metrics_path, "w") as f:
        json.dump(full_metrics, f, indent=2)

    # 5. Metadata
    metadata = {
        "agent": "Technical Analysis Agent",
        "phase": "Phase A - Model Training",
        "created_at": datetime.utcnow().isoformat() + "Z",
        "random_seed": RANDOM_SEED,
        "dataset": {
            "source_path": DATASET_PATH,
            "raw_rows": int(raw_df.shape[0]),
            "raw_cols": int(raw_df.shape[1]),
            "clean_rows": int(df_clean.shape[0]),
            "warmup_dropped": dropped_warmup,
            "ticker": "RELIANCE.NS",
            "date_range": [start_date, end_date],
        },
        "target": {
            "name": "Target",
            "definition": "1 if Close[T+1] > Close[T] else 0",
            "type": "binary_classification",
        },
        "split": split_info,
        "model": {
            "algorithm": best_model_name,
            "class_type": str(type(best_model)),
            "hyperparameters": best_model.get_params(),
        },
        "artifacts": {
            "model_path": model_path,
            "scaler_path": scaler_path,
            "feature_list_path": feature_list_path,
            "metrics_path": metrics_path,
            "comparison_csv_path": comparison_csv_path,
        },
    }
    with open(metadata_path, "w") as f:
        json.dump(metadata, f, indent=2)

    print("\n" + "=" * 70)
    print("ALL ARTIFACTS SUCCESSFULLY SAVED:")
    print(f"  - Model:            {model_path}")
    print(f"  - Scaler:           {scaler_path}")
    print(f"  - Features:         {feature_list_path}")
    print(f"  - Metadata:         {metadata_path}")
    print(f"  - Metrics:          {metrics_path}")
    print(f"  - Comparison CSV:   {comparison_csv_path}")
    print("=" * 70)


if __name__ == "__main__":
    main()
