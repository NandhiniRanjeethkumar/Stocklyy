"""
Task 12.6: Purged Walk-Forward Tournament: 5-Day Binary vs 3-Class Prediction
Evaluates alternative target datasets with strict 5-session purging.

Datasets evaluated:
1. reliance_5day_target_dataset.csv  -> Target_5D (UP=1, DOWN=0)
2. reliance_3class_target_dataset.csv -> Target_3Class_Num (UP=1, NEUTRAL=0, DOWN=-1)

Models:
- Logistic Regression
- Random Forest
- KNN
- LightGBM
"""

import os
import sys
import json
import numpy as np
import pandas as pd
import joblib

from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.neighbors import KNeighborsClassifier
import lightgbm as lgb
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    precision_score,
    recall_score,
    f1_score,
    roc_auc_score,
    confusion_matrix,
)

RANDOM_SEED = 42
np.random.seed(RANDOM_SEED)

PATH_5DAY = "backend/ml/technical_agent/experiments/task12_5_target_preparation/reliance_5day_target_dataset.csv"
PATH_3CLASS = "backend/ml/technical_agent/experiments/task12_5_target_preparation/reliance_3class_target_dataset.csv"
OUTPUT_DIR = "backend/ml/technical_agent/experiments/task12_6_purged_walk_forward"


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Computes canonical 17 technical indicators strictly using past data up to day t."""
    data = df.copy()

    # Moving Averages
    data["SMA_50"] = data["Close"].rolling(window=50).mean()
    data["Close_SMA50_Ratio"] = data["Close"] / data["SMA_50"]
    data["EMA_12"] = data["Close"].ewm(span=12, adjust=False).mean()
    data["EMA_26"] = data["Close"].ewm(span=26, adjust=False).mean()

    # MACD
    data["MACD"] = data["EMA_12"] - data["EMA_26"]
    data["MACD_Signal"] = data["MACD"].ewm(span=9, adjust=False).mean()
    data["MACD_Hist"] = data["MACD"] - data["MACD_Signal"]

    # RSI 14 (Wilder's smoothing)
    delta = data["Close"].diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    rs = avg_gain / (avg_loss + 1e-9)
    data["RSI_14"] = 100 - (100 / (1 + rs))

    # Bollinger Bands (20 periods, 2 std)
    bb_mid = data["Close"].rolling(window=20).mean()
    bb_std = data["Close"].rolling(window=20).std()
    data["BB_Upper"] = bb_mid + 2 * bb_std
    data["BB_Lower"] = bb_mid - 2 * bb_std
    data["BB_Width"] = (data["BB_Upper"] - data["BB_Lower"]) / (bb_mid + 1e-9)
    data["BB_PctB"] = (data["Close"] - data["BB_Lower"]) / (data["BB_Upper"] - data["BB_Lower"] + 1e-9)

    # Volatility 20
    data["Volatility_20"] = data["Daily_Return"].rolling(window=20).std()

    # ATR 14 Ratio
    prev_close = data["Close"].shift(1)
    tr1 = data["High"] - data["Low"]
    tr2 = (data["High"] - prev_close).abs()
    tr3 = (data["Low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    data["ATR_14_Ratio"] = atr / (data["Close"] + 1e-9)

    # Past 5-day return for momentum baseline
    data["Past_Return_5D"] = (data["Close"] - data["Close"].shift(5)) / data["Close"].shift(5)

    return data


def eval_binary_metrics(y_true, y_pred, y_proba=None):
    acc = accuracy_score(y_true, y_pred)
    bal_acc = balanced_accuracy_score(y_true, y_pred)
    prec = precision_score(y_true, y_pred, zero_division=0)
    rec = recall_score(y_true, y_pred, zero_division=0)
    f1 = f1_score(y_true, y_pred, zero_division=0)
    auc = (
        roc_auc_score(y_true, y_proba)
        if (y_proba is not None and len(np.unique(y_true)) > 1)
        else None
    )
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


def eval_multiclass_metrics(y_true, y_pred, y_proba=None, labels=[-1, 0, 1]):
    acc = accuracy_score(y_true, y_pred)
    bal_acc = balanced_accuracy_score(y_true, y_pred)
    macro_f1 = f1_score(y_true, y_pred, average="macro", zero_division=0)
    weighted_f1 = f1_score(y_true, y_pred, average="weighted", zero_division=0)
    try:
        auc = (
            roc_auc_score(y_true, y_proba, multi_class="ovr", average="macro")
            if (y_proba is not None and len(np.unique(y_true)) > 1)
            else None
        )
    except Exception:
        auc = None
    cm = confusion_matrix(y_true, y_pred, labels=labels).tolist()
    return {
        "accuracy": float(acc),
        "balanced_accuracy": float(bal_acc),
        "macro_f1": float(macro_f1),
        "weighted_f1": float(weighted_f1),
        "roc_auc_ovr": float(auc) if auc is not None else None,
        "confusion_matrix": cm,
    }


def run_experiment():
    print("=" * 80)
    print("TASK 12.6: PURGED WALK-FORWARD TOURNAMENT (5-DAY BINARY vs 3-CLASS)")
    print("=" * 80)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 1. Load Datasets
    print("\n[Phase 1] Loading and verifying Task 12.5 datasets...")
    df5_raw = pd.read_csv(PATH_5DAY)
    df3_raw = pd.read_csv(PATH_3CLASS)

    df5_raw["Date"] = pd.to_datetime(df5_raw["Date"])
    df3_raw["Date"] = pd.to_datetime(df3_raw["Date"])
    df5_raw = df5_raw.sort_values("Date").reset_index(drop=True)
    df3_raw = df3_raw.sort_values("Date").reset_index(drop=True)

    print(f"Loaded 5-Day Dataset:  {df5_raw.shape[0]} rows x {df5_raw.shape[1]} cols")
    print(f"Loaded 3-Class Dataset: {df3_raw.shape[0]} rows x {df3_raw.shape[1]} cols")

    # Feature Engineering (Standard 17 features)
    df5_eng = compute_technical_indicators(df5_raw).dropna().sort_values("Date").reset_index(drop=True)
    
    # Merge 3-class target into df5_eng on Date to guarantee identical timestamps & sample alignment
    df_all = pd.merge(
        df5_eng,
        df3_raw[["Date", "Target_3Class", "Target_3Class_Num", "Threshold_5D"]],
        on="Date",
        how="inner",
    ).sort_values("Date").reset_index(drop=True)

    total_samples = len(df_all)
    start_date = df_all["Date"].min().strftime("%Y-%m-%d")
    end_date = df_all["Date"].max().strftime("%Y-%m-%d")
    print(f"\nAligned clean modeling dataset: {total_samples} samples from {start_date} to {end_date}")

    FEATURE_COLS = [
        "Daily_Return",
        "Close_MA5_Ratio",
        "Close_MA10_Ratio",
        "Close_MA20_Ratio",
        "Volatility_5",
        "Price_Range",
        "Intraday_Return",
        "Volume_Change",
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
    print(f"Selected {len(FEATURE_COLS)} features: {FEATURE_COLS}")

    # 2. Experimental Protocol & 5-Session Purging
    print("\n[Phase 2] Chronological Split with 5-Session Purge/Embargo...")
    n = total_samples
    train_end_nominal = int(n * 0.70)  # 1815
    val_end_nominal = int(n * 0.85)    # 2204

    PURGE_WINDOW = 5

    # Training set purged
    train_idx_end = train_end_nominal - PURGE_WINDOW
    df_train = df_all.iloc[:train_idx_end].copy()
    df_train_purged_buffer = df_all.iloc[train_idx_end:train_end_nominal].copy()

    # Validation set purged
    val_idx_end = val_end_nominal - PURGE_WINDOW
    df_val = df_all.iloc[train_end_nominal:val_idx_end].copy()
    df_val_purged_buffer = df_all.iloc[val_idx_end:val_end_nominal].copy()

    # Test set
    df_test = df_all.iloc[val_end_nominal:].copy()

    print(f"  - Train (Purged):    {len(df_train)} rows ({df_train['Date'].iloc[0].date()} to {df_train['Date'].iloc[-1].date()})")
    print(f"  - Purge Buffer 1:    {len(df_train_purged_buffer)} rows ({df_train_purged_buffer['Date'].iloc[0].date()} to {df_train_purged_buffer['Date'].iloc[-1].date()}) [PURGED]")
    print(f"  - Val (Purged):      {len(df_val)} rows ({df_val['Date'].iloc[0].date()} to {df_val['Date'].iloc[-1].date()})")
    print(f"  - Purge Buffer 2:    {len(df_val_purged_buffer)} rows ({df_val_purged_buffer['Date'].iloc[0].date()} to {df_val_purged_buffer['Date'].iloc[-1].date()}) [PURGED]")
    print(f"  - Test (Evaluation): {len(df_test)} rows ({df_test['Date'].iloc[0].date()} to {df_test['Date'].iloc[-1].date()})")

    # Scaler fitted strictly on Train
    scaler = StandardScaler().fit(df_train[FEATURE_COLS])
    X_tr_s = scaler.transform(df_train[FEATURE_COLS])
    X_va_s = scaler.transform(df_val[FEATURE_COLS])
    X_te_s = scaler.transform(df_test[FEATURE_COLS])

    X_tr_r = df_train[FEATURE_COLS].values
    X_va_r = df_val[FEATURE_COLS].values
    X_te_r = df_test[FEATURE_COLS].values

    # Models dictionary
    def get_models():
        return {
            "Logistic Regression": (
                LogisticRegression(C=0.1, max_iter=1000, random_state=RANDOM_SEED),
                True,  # use scaled
            ),
            "Random Forest": (
                RandomForestClassifier(
                    n_estimators=100, max_depth=5, min_samples_leaf=10, random_state=RANDOM_SEED, n_jobs=-1
                ),
                False,
            ),
            "KNN": (
                KNeighborsClassifier(n_neighbors=15, weights="uniform", n_jobs=-1),
                True,  # use scaled
            ),
            "LightGBM": (
                lgb.LGBMClassifier(
                    n_estimators=80,
                    max_depth=4,
                    learning_rate=0.03,
                    min_child_samples=20,
                    random_state=RANDOM_SEED,
                    verbose=-1,
                    n_jobs=-1,
                ),
                False,
            ),
        }

    # =========================================================================
    # PART A: TARGET A — FIVE-DAY BINARY DIRECTION PREDICTION (Target_5D)
    # =========================================================================
    print("\n" + "=" * 60)
    print("EVALUATING TARGET A: FIVE-DAY BINARY DIRECTION (Target_5D)")
    print("=" * 60)

    y_train_5d = df_train["Target_5D"].astype(int).values
    y_val_5d = df_val["Target_5D"].astype(int).values
    y_test_5d = df_test["Target_5D"].astype(int).values

    print(f"Train Class Balance: UP={np.mean(y_train_5d==1)*100:.2f}%, DOWN={np.mean(y_train_5d==0)*100:.2f}%")
    print(f"Val Class Balance:   UP={np.mean(y_val_5d==1)*100:.2f}%, DOWN={np.mean(y_val_5d==0)*100:.2f}%")
    print(f"Test Class Balance:  UP={np.mean(y_test_5d==1)*100:.2f}%, DOWN={np.mean(y_test_5d==0)*100:.2f}%")

    # Baselines for 5D
    baselines_5d = {}

    # 1. Majority Class Baseline (Train majority is 1 / UP)
    maj_class_5d = int(pd.Series(y_train_5d).mode()[0])
    y_pred_maj_val = np.full_like(y_val_5d, maj_class_5d)
    y_pred_maj_test = np.full_like(y_test_5d, maj_class_5d)
    baselines_5d["Majority Class Baseline"] = {
        "val": eval_binary_metrics(y_val_5d, y_pred_maj_val),
        "test": eval_binary_metrics(y_test_5d, y_pred_maj_test),
    }

    # 2. Always-UP Baseline (Explicitly Always 1)
    y_pred_up_val = np.ones_like(y_val_5d)
    y_pred_up_test = np.ones_like(y_test_5d)
    baselines_5d["Always-UP Baseline"] = {
        "val": eval_binary_metrics(y_val_5d, y_pred_up_val),
        "test": eval_binary_metrics(y_test_5d, y_pred_up_test),
    }

    # 3. 1-Day Momentum Baseline (Predict UP if Daily_Return > 0 else 0)
    y_pred_mom1_val = (df_val["Daily_Return"].values > 0).astype(int)
    y_pred_mom1_test = (df_test["Daily_Return"].values > 0).astype(int)
    baselines_5d["Previous-Day Momentum Baseline"] = {
        "val": eval_binary_metrics(y_val_5d, y_pred_mom1_val),
        "test": eval_binary_metrics(y_test_5d, y_pred_mom1_test),
    }

    # 4. Past 5-Day Momentum Baseline (Predict UP if Past_Return_5D > 0 else 0)
    y_pred_mom5_val = (df_val["Past_Return_5D"].values > 0).astype(int)
    y_pred_mom5_test = (df_test["Past_Return_5D"].values > 0).astype(int)
    baselines_5d["Past 5-Day Momentum Baseline"] = {
        "val": eval_binary_metrics(y_val_5d, y_pred_mom5_val),
        "test": eval_binary_metrics(y_test_5d, y_pred_mom5_test),
    }

    # Purged Walk-Forward for Target A (3 Expanding Folds across Train+Val)
    print("\nRunning 3-Fold Purged Walk-Forward CV for Target A...")
    train_val_df_5d = df_all.iloc[:val_end_nominal].reset_index(drop=True)
    n_tv = len(train_val_df_5d)
    fold_size = n_tv // 5

    models_5d = get_models()
    wf_results_5d = {m: [] for m in models_5d}

    for fold_i in range(1, 4):
        split_idx = fold_size * (fold_i + 1)
        next_idx = min(split_idx + fold_size, n_tv)

        # Apply 5-session purge to training fold
        tr_f = train_val_df_5d.iloc[: split_idx - PURGE_WINDOW]
        va_f = train_val_df_5d.iloc[split_idx:next_idx]
        y_tr_f = tr_f["Target_5D"].astype(int).values
        y_va_f = va_f["Target_5D"].astype(int).values

        s_f = StandardScaler().fit(tr_f[FEATURE_COLS])
        X_tr_s_f = s_f.transform(tr_f[FEATURE_COLS])
        X_va_s_f = s_f.transform(va_f[FEATURE_COLS])
        X_tr_r_f = tr_f[FEATURE_COLS].values
        X_va_r_f = va_f[FEATURE_COLS].values

        for m_name, (m_obj, use_sc) in models_5d.items():
            X_tr_cur = X_tr_s_f if use_sc else X_tr_r_f
            X_va_cur = X_va_s_f if use_sc else X_va_r_f
            m_obj.fit(X_tr_cur, y_tr_f)
            p = m_obj.predict(X_va_cur)
            pr = m_obj.predict_proba(X_va_cur)[:, 1] if hasattr(m_obj, "predict_proba") else None
            wf_results_5d[m_name].append(eval_binary_metrics(y_va_f, p, pr))

    wf_summary_5d = {}
    for m_name, res_list in wf_results_5d.items():
        wf_summary_5d[m_name] = {
            "accuracy_mean": float(np.mean([r["accuracy"] for r in res_list])),
            "accuracy_std": float(np.std([r["accuracy"] for r in res_list])),
            "balanced_accuracy_mean": float(np.mean([r["balanced_accuracy"] for r in res_list])),
            "balanced_accuracy_std": float(np.std([r["balanced_accuracy"] for r in res_list])),
            "roc_auc_mean": float(np.mean([r["roc_auc"] for r in res_list if r["roc_auc"] is not None])),
            "roc_auc_std": float(np.std([r["roc_auc"] for r in res_list if r["roc_auc"] is not None])),
        }

    # Model Training on Full Purged Train & Evaluation on Val and Test
    results_5d = {}
    fitted_models_5d = {}

    for m_name, (m_obj, use_sc) in models_5d.items():
        X_tr = X_tr_s if use_sc else X_tr_r
        X_va = X_va_s if use_sc else X_va_r
        X_te = X_te_s if use_sc else X_te_r

        m_obj.fit(X_tr, y_train_5d)
        p_val = m_obj.predict(X_va)
        pr_val = m_obj.predict_proba(X_va)[:, 1] if hasattr(m_obj, "predict_proba") else None
        val_res = eval_binary_metrics(y_val_5d, p_val, pr_val)

        p_test = m_obj.predict(X_te)
        pr_test = m_obj.predict_proba(X_te)[:, 1] if hasattr(m_obj, "predict_proba") else None
        test_res = eval_binary_metrics(y_test_5d, p_test, pr_test)

        results_5d[m_name] = {
            "validation": val_res,
            "test": test_res,
            "walk_forward": wf_summary_5d[m_name],
        }
        fitted_models_5d[m_name] = m_obj
        joblib.dump(m_obj, os.path.join(OUTPUT_DIR, f"model_5d_{m_name.lower().replace(' ', '_')}.joblib"))

    # =========================================================================
    # PART B: TARGET B — VOLATILITY-ADJUSTED THREE-CLASS PREDICTION (Target_3Class)
    # =========================================================================
    print("\n" + "=" * 60)
    print("EVALUATING TARGET B: VOLATILITY-ADJUSTED THREE-CLASS (Target_3Class)")
    print("=" * 60)

    y_train_3c = df_train["Target_3Class_Num"].astype(int).values
    y_val_3c = df_val["Target_3Class_Num"].astype(int).values
    y_test_3c = df_test["Target_3Class_Num"].astype(int).values

    print(
        f"Train 3-Class Balance: UP={np.mean(y_train_3c==1)*100:.2f}%, "
        f"NEUTRAL={np.mean(y_train_3c==0)*100:.2f}%, DOWN={np.mean(y_train_3c==-1)*100:.2f}%"
    )
    print(
        f"Val 3-Class Balance:   UP={np.mean(y_val_3c==1)*100:.2f}%, "
        f"NEUTRAL={np.mean(y_val_3c==0)*100:.2f}%, DOWN={np.mean(y_val_3c==-1)*100:.2f}%"
    )
    print(
        f"Test 3-Class Balance:  UP={np.mean(y_test_3c==1)*100:.2f}%, "
        f"NEUTRAL={np.mean(y_test_3c==0)*100:.2f}%, DOWN={np.mean(y_test_3c==-1)*100:.2f}%"
    )

    # Baselines for 3-Class
    baselines_3c = {}

    # 1. Majority Class Baseline (Train majority is 1 / UP)
    maj_class_3c = int(pd.Series(y_train_3c).mode()[0])
    y_pred_maj3_val = np.full_like(y_val_3c, maj_class_3c)
    y_pred_maj3_test = np.full_like(y_test_3c, maj_class_3c)
    baselines_3c["Majority Class Baseline"] = {
        "val": eval_multiclass_metrics(y_val_3c, y_pred_maj3_val),
        "test": eval_multiclass_metrics(y_test_3c, y_pred_maj3_test),
    }

    # 2. Simple Deterministic Momentum Baseline
    # Predict UP if Past_Return_5D > Threshold_5D, DOWN if < -Threshold_5D, else NEUTRAL (0)
    def momentum_3c_pred(df_sub):
        preds = []
        for _, row in df_sub.iterrows():
            ret = row["Past_Return_5D"]
            thr = row["Threshold_5D"]
            if ret > thr:
                preds.append(1)
            elif ret < -thr:
                preds.append(-1)
            else:
                preds.append(0)
        return np.array(preds)

    y_pred_mom3_val = momentum_3c_pred(df_val)
    y_pred_mom3_test = momentum_3c_pred(df_test)
    baselines_3c["Deterministic Momentum Baseline"] = {
        "val": eval_multiclass_metrics(y_val_3c, y_pred_mom3_val),
        "test": eval_multiclass_metrics(y_test_3c, y_pred_mom3_test),
    }

    # 3. Class-Frequency Stratified Prior Baseline (Simulated deterministic with seed 42)
    p_up = np.mean(y_train_3c == 1)
    p_neu = np.mean(y_train_3c == 0)
    p_dn = np.mean(y_train_3c == -1)
    rng = np.random.RandomState(RANDOM_SEED)
    y_pred_strat_val = rng.choice([1, 0, -1], size=len(y_val_3c), p=[p_up, p_neu, p_dn])
    y_pred_strat_test = rng.choice([1, 0, -1], size=len(y_test_3c), p=[p_up, p_neu, p_dn])
    baselines_3c["Class-Frequency Prior Baseline"] = {
        "val": eval_multiclass_metrics(y_val_3c, y_pred_strat_val),
        "test": eval_multiclass_metrics(y_test_3c, y_pred_strat_test),
    }

    # Purged Walk-Forward for Target B (3 Expanding Folds)
    print("\nRunning 3-Fold Purged Walk-Forward CV for Target B...")
    models_3c = get_models()
    wf_results_3c = {m: [] for m in models_3c}

    for fold_i in range(1, 4):
        split_idx = fold_size * (fold_i + 1)
        next_idx = min(split_idx + fold_size, n_tv)

        tr_f = train_val_df_5d.iloc[: split_idx - PURGE_WINDOW]
        va_f = train_val_df_5d.iloc[split_idx:next_idx]
        y_tr_f = tr_f["Target_3Class_Num"].astype(int).values
        y_va_f = va_f["Target_3Class_Num"].astype(int).values

        s_f = StandardScaler().fit(tr_f[FEATURE_COLS])
        X_tr_s_f = s_f.transform(tr_f[FEATURE_COLS])
        X_va_s_f = s_f.transform(va_f[FEATURE_COLS])
        X_tr_r_f = tr_f[FEATURE_COLS].values
        X_va_r_f = va_f[FEATURE_COLS].values

        for m_name, (m_obj, use_sc) in models_3c.items():
            X_tr_cur = X_tr_s_f if use_sc else X_tr_r_f
            X_va_cur = X_va_s_f if use_sc else X_va_r_f
            m_obj.fit(X_tr_cur, y_tr_f)
            p = m_obj.predict(X_va_cur)
            pr = m_obj.predict_proba(X_va_cur) if hasattr(m_obj, "predict_proba") else None
            wf_results_3c[m_name].append(eval_multiclass_metrics(y_va_f, p, pr))

    wf_summary_3c = {}
    for m_name, res_list in wf_results_3c.items():
        wf_summary_3c[m_name] = {
            "accuracy_mean": float(np.mean([r["accuracy"] for r in res_list])),
            "accuracy_std": float(np.std([r["accuracy"] for r in res_list])),
            "balanced_accuracy_mean": float(np.mean([r["balanced_accuracy"] for r in res_list])),
            "balanced_accuracy_std": float(np.std([r["balanced_accuracy"] for r in res_list])),
            "macro_f1_mean": float(np.mean([r["macro_f1"] for r in res_list])),
            "macro_f1_std": float(np.std([r["macro_f1"] for r in res_list])),
        }

    # Model Training on Full Purged Train & Evaluation on Val and Test for 3-Class
    results_3c = {}
    fitted_models_3c = {}

    for m_name, (m_obj, use_sc) in models_3c.items():
        X_tr = X_tr_s if use_sc else X_tr_r
        X_va = X_va_s if use_sc else X_va_r
        X_te = X_te_s if use_sc else X_te_r

        m_obj.fit(X_tr, y_train_3c)
        p_val = m_obj.predict(X_va)
        pr_val = m_obj.predict_proba(X_va) if hasattr(m_obj, "predict_proba") else None
        val_res = eval_multiclass_metrics(y_val_3c, p_val, pr_val)

        p_test = m_obj.predict(X_te)
        pr_test = m_obj.predict_proba(X_te) if hasattr(m_obj, "predict_proba") else None
        test_res = eval_multiclass_metrics(y_test_3c, p_test, pr_test)

        results_3c[m_name] = {
            "validation": val_res,
            "test": test_res,
            "walk_forward": wf_summary_3c[m_name],
        }
        fitted_models_3c[m_name] = m_obj
        joblib.dump(m_obj, os.path.join(OUTPUT_DIR, f"model_3c_{m_name.lower().replace(' ', '_')}.joblib"))

    # Save Scaler
    joblib.dump(scaler, os.path.join(OUTPUT_DIR, "feature_scaler.joblib"))

    # =========================================================================
    # CREATE TABULAR COMPARISON CSVs
    # =========================================================================
    # 1. 5-Day Binary Comparison CSV
    rows_5d = []
    # Add Baselines
    for b_name, b_data in baselines_5d.items():
        rows_5d.append({
            "Type": "Baseline",
            "Model": b_name,
            "Val_Accuracy": b_data["val"]["accuracy"],
            "Val_Balanced_Accuracy": b_data["val"]["balanced_accuracy"],
            "Val_F1": b_data["val"]["f1"],
            "Val_ROC_AUC": b_data["val"]["roc_auc"],
            "WF_Accuracy_Mean": None,
            "WF_Accuracy_Std": None,
            "Test_Accuracy": b_data["test"]["accuracy"],
            "Test_Balanced_Accuracy": b_data["test"]["balanced_accuracy"],
            "Test_Precision": b_data["test"]["precision"],
            "Test_Recall": b_data["test"]["recall"],
            "Test_F1": b_data["test"]["f1"],
            "Test_ROC_AUC": b_data["test"]["roc_auc"],
            "Test_CM": str(b_data["test"]["confusion_matrix"]),
        })
    # Add ML Models
    for m_name, m_data in results_5d.items():
        rows_5d.append({
            "Type": "ML Model",
            "Model": m_name,
            "Val_Accuracy": m_data["validation"]["accuracy"],
            "Val_Balanced_Accuracy": m_data["validation"]["balanced_accuracy"],
            "Val_F1": m_data["validation"]["f1"],
            "Val_ROC_AUC": m_data["validation"]["roc_auc"],
            "WF_Accuracy_Mean": m_data["walk_forward"]["accuracy_mean"],
            "WF_Accuracy_Std": m_data["walk_forward"]["accuracy_std"],
            "Test_Accuracy": m_data["test"]["accuracy"],
            "Test_Balanced_Accuracy": m_data["test"]["balanced_accuracy"],
            "Test_Precision": m_data["test"]["precision"],
            "Test_Recall": m_data["test"]["recall"],
            "Test_F1": m_data["test"]["f1"],
            "Test_ROC_AUC": m_data["test"]["roc_auc"],
            "Test_CM": str(m_data["test"]["confusion_matrix"]),
        })
    df_comp_5d = pd.DataFrame(rows_5d)
    csv_5d_path = os.path.join(OUTPUT_DIR, "model_comparison_5day_binary.csv")
    df_comp_5d.to_csv(csv_5d_path, index=False)
    print(f"\nSaved 5-Day Binary comparison to: {csv_5d_path}")

    # 2. 3-Class Comparison CSV
    rows_3c = []
    # Add Baselines
    for b_name, b_data in baselines_3c.items():
        rows_3c.append({
            "Type": "Baseline",
            "Model": b_name,
            "Val_Accuracy": b_data["val"]["accuracy"],
            "Val_Balanced_Accuracy": b_data["val"]["balanced_accuracy"],
            "Val_Macro_F1": b_data["val"]["macro_f1"],
            "Val_Weighted_F1": b_data["val"]["weighted_f1"],
            "WF_Accuracy_Mean": None,
            "WF_Accuracy_Std": None,
            "Test_Accuracy": b_data["test"]["accuracy"],
            "Test_Balanced_Accuracy": b_data["test"]["balanced_accuracy"],
            "Test_Macro_F1": b_data["test"]["macro_f1"],
            "Test_Weighted_F1": b_data["test"]["weighted_f1"],
            "Test_CM": str(b_data["test"]["confusion_matrix"]),
        })
    # Add ML Models
    for m_name, m_data in results_3c.items():
        rows_3c.append({
            "Type": "ML Model",
            "Model": m_name,
            "Val_Accuracy": m_data["validation"]["accuracy"],
            "Val_Balanced_Accuracy": m_data["validation"]["balanced_accuracy"],
            "Val_Macro_F1": m_data["validation"]["macro_f1"],
            "Val_Weighted_F1": m_data["validation"]["weighted_f1"],
            "WF_Accuracy_Mean": m_data["walk_forward"]["accuracy_mean"],
            "WF_Accuracy_Std": m_data["walk_forward"]["accuracy_std"],
            "Test_Accuracy": m_data["test"]["accuracy"],
            "Test_Balanced_Accuracy": m_data["test"]["balanced_accuracy"],
            "Test_Macro_F1": m_data["test"]["macro_f1"],
            "Test_Weighted_F1": m_data["test"]["weighted_f1"],
            "Test_CM": str(m_data["test"]["confusion_matrix"]),
        })
    df_comp_3c = pd.DataFrame(rows_3c)
    csv_3c_path = os.path.join(OUTPUT_DIR, "model_comparison_3class.csv")
    df_comp_3c.to_csv(csv_3c_path, index=False)
    print(f"Saved 3-Class comparison to: {csv_3c_path}")

    # 3. Save JSON master report
    master_report = {
        "dataset_alignment": {
            "total_clean_samples": total_samples,
            "date_range": [start_date, end_date],
            "feature_count": len(FEATURE_COLS),
            "feature_names": FEATURE_COLS,
            "purging_window_sessions": PURGE_WINDOW,
            "splits": {
                "train_purged_samples": len(df_train),
                "train_dates": [df_train["Date"].iloc[0].strftime("%Y-%m-%d"), df_train["Date"].iloc[-1].strftime("%Y-%m-%d")],
                "train_purge_buffer_samples": len(df_train_purged_buffer),
                "val_purged_samples": len(df_val),
                "val_dates": [df_val["Date"].iloc[0].strftime("%Y-%m-%d"), df_val["Date"].iloc[-1].strftime("%Y-%m-%d")],
                "val_purge_buffer_samples": len(df_val_purged_buffer),
                "test_samples": len(df_test),
                "test_dates": [df_test["Date"].iloc[0].strftime("%Y-%m-%d"), df_test["Date"].iloc[-1].strftime("%Y-%m-%d")],
            },
        },
        "target_a_5day_binary": {
            "baselines": baselines_5d,
            "models": results_5d,
        },
        "target_b_3class": {
            "baselines": baselines_3c,
            "models": results_3c,
        },
        "comparison_with_previous_1day_model": {
            "task_12_baseline_gradient_boosting_test_acc": 0.4718,
            "task_12_1_optimization_test_acc": 0.4872,
            "task_12_3_knn_tournament_winner_test_acc": 0.5128,
            "task_12_3_tree_models_walk_forward_acc": "~50.3% - 51.5%",
        },
    }

    json_report_path = os.path.join(OUTPUT_DIR, "tournament_metrics.json")
    with open(json_report_path, "w") as f:
        json.dump(master_report, f, indent=2)
    print(f"Saved Tournament JSON metrics to: {json_report_path}")

    print("\n" + "=" * 80)
    print("TASK 12.6 EXPERIMENT COMPLETED SUCCESSFULLY!")
    print("=" * 80)


if __name__ == "__main__":
    run_experiment()
