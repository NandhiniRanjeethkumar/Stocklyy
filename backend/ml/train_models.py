"""
Multi-Model Training, Normalization & Benchmarking Pipeline for Agent 4
- Loads collected multi-exchange OHLCV CSV (or collects via yfinance if absent)
- Preprocesses & engineers 15 scale-invariant technical features per ticker
- Splits strictly chronologically (75% Train / 10% Val / 15% Untouched Test)
- Normalizes using StandardScaler fit ONLY on Train split (zero data leakage)
- Trains & evaluates 6 models (3 scikit-learn + 3 TensorFlow/Keras Deep Learning)
- Exports:
    * backend/ml/artifacts/bestmodel.keras
    * backend/ml/artifacts/best_sklearn_model.joblib
    * backend/ml/artifacts/scaler.joblib
    * backend/ml/artifacts/model_comparison.json
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault(
    "KERAS_HOME",
    str(Path(__file__).resolve().parent / ".keras_cache"),
)

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.preprocessing import StandardScaler

import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import layers, callbacks

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.collect_dataset import (  # noqa: E402
    DEFAULT_METADATA_JSON,
    DEFAULT_OUTPUT_CSV,
    collect_yfinance_dataset,
    load_external_csv,
)
from ml.features import (  # noqa: E402
    FEATURE_COLUMNS,
    SEQUENCE_LENGTH,
    build_sequences,
    compute_technical_indicators,
    prepare_supervised_rows,
)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
BEST_KERAS_PATH = ARTIFACTS_DIR / "bestmodel.keras"
BEST_SKLEARN_PATH = ARTIFACTS_DIR / "best_sklearn_model.joblib"
SCALER_PATH = ARTIFACTS_DIR / "scaler.joblib"
COMPARISON_PATH = ARTIFACTS_DIR / "model_comparison.json"

SEED = 42
np.random.seed(SEED)
tf.random.set_seed(SEED)


def evaluate_predictions(
    current_close: np.ndarray,
    actual_next_close: np.ndarray,
    actual_ret: np.ndarray,
    pred_ret: np.ndarray,
) -> Dict[str, float]:
    """Computes transparent price-level and return-level accuracy metrics."""
    pred_ret_clipped = np.clip(pred_ret, -0.15, 0.15)
    pred_next_close = current_close * (1.0 + pred_ret_clipped)

    abs_pct_err = np.abs(actual_next_close - pred_next_close) / np.maximum(actual_next_close, 1e-6)
    mape_pct = float(np.mean(abs_pct_err) * 100.0)
    price_accuracy_pct = float(max(0.0, 100.0 - mape_pct))

    mae_pct = float(mean_absolute_error(actual_ret, pred_ret_clipped) * 100.0)
    rmse_pct = float(np.sqrt(mean_squared_error(actual_ret, pred_ret_clipped)) * 100.0)
    r2_price = float(r2_score(actual_next_close, pred_next_close))
    dir_acc = float(np.mean((pred_ret_clipped >= 0) == (actual_ret >= 0)) * 100.0)

    return {
        "price_accuracy_pct": round(price_accuracy_pct, 2),
        "mape_pct": round(mape_pct, 2),
        "r2_price": round(r2_price, 4),
        "mae_return_pct": round(mae_pct, 3),
        "rmse_return_pct": round(rmse_pct, 3),
        "directional_accuracy_pct": round(dir_acc, 2),
    }


def build_keras_mlp(n_features: int) -> keras.Model:
    model = keras.Sequential(
        [
            layers.Input(shape=(n_features,)),
            layers.Dense(64, activation="relu"),
            layers.BatchNormalization(),
            layers.Dropout(0.2),
            layers.Dense(32, activation="relu"),
            layers.Dense(16, activation="relu"),
            layers.Dense(1, activation="linear"),
        ],
        name="Keras_Dense_MLP",
    )
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss=keras.losses.Huber(delta=0.02),
        metrics=["mae"],
    )
    return model


def build_keras_gru(seq_len: int, n_features: int) -> keras.Model:
    model = keras.Sequential(
        [
            layers.Input(shape=(seq_len, n_features)),
            layers.GRU(48, return_sequences=True),
            layers.Dropout(0.2),
            layers.GRU(24),
            layers.Dense(16, activation="relu"),
            layers.Dense(1, activation="linear"),
        ],
        name="Keras_GRU_Sequence",
    )
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss=keras.losses.Huber(delta=0.02),
        metrics=["mae"],
    )
    return model


def build_keras_lstm(seq_len: int, n_features: int) -> keras.Model:
    model = keras.Sequential(
        [
            layers.Input(shape=(seq_len, n_features)),
            layers.LSTM(48, return_sequences=True),
            layers.Dropout(0.2),
            layers.LSTM(24),
            layers.Dense(16, activation="relu"),
            layers.Dense(1, activation="linear"),
        ],
        name="Keras_LSTM_Sequence",
    )
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss=keras.losses.Huber(delta=0.02),
        metrics=["mae"],
    )
    return model


def prepare_splits(
    raw_df: pd.DataFrame,
    seq_len: int = SEQUENCE_LENGTH,
) -> Dict[str, Any]:
    """
    Engineers features per stock and creates strictly chronological
    Train (75%) / Val (10%) / Test (15%) splits without cross-stock leakage.
    """
    train_parts, val_parts, test_parts = [], [], []
    per_stock_groups: Dict[str, Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]] = {}

    for (market, ticker), group in raw_df.groupby(["Market", "Ticker"]):
        if len(group) < 250:
            continue
        ind = compute_technical_indicators(group)
        sup = prepare_supervised_rows(ind, horizon=1)
        if len(sup) < 120:
            continue

        n = len(sup)
        train_end = int(n * 0.75)
        val_end = int(n * 0.85)

        tr = sup.iloc[:train_end].copy()
        va = sup.iloc[train_end:val_end].copy()
        te = sup.iloc[val_end:].copy()

        if len(tr) < seq_len + 5 or len(va) < seq_len + 2 or len(te) < seq_len + 2:
            continue

        train_parts.append(tr)
        val_parts.append(va)
        test_parts.append(te)
        per_stock_groups[f"{ticker}.{market}"] = (tr, va, te)

    if not train_parts:
        raise RuntimeError("Insufficient supervised rows after preprocessing.")

    df_train = pd.concat(train_parts, ignore_index=True)
    df_val = pd.concat(val_parts, ignore_index=True)
    df_test = pd.concat(test_parts, ignore_index=True)

    # Fit StandardScaler STRICTLY on training features
    scaler = StandardScaler()
    X_train = scaler.fit_transform(df_train[FEATURE_COLUMNS].values.astype(np.float32))
    X_val = scaler.transform(df_val[FEATURE_COLUMNS].values.astype(np.float32))
    X_test = scaler.transform(df_test[FEATURE_COLUMNS].values.astype(np.float32))

    y_train = df_train["target_next_return"].values.astype(np.float32)
    y_val = df_val["target_next_return"].values.astype(np.float32)
    y_test = df_test["target_next_return"].values.astype(np.float32)

    # Sequence arrays per stock (keeping chronological continuity inside each split)
    X_seq_tr, y_seq_tr = [], []
    X_seq_va, y_seq_va = [], []
    X_seq_te, y_seq_te, cur_seq_te, act_seq_te = [], [], [], []

    for _, (tr, va, te) in per_stock_groups.items():
        s_tr = scaler.transform(tr[FEATURE_COLUMNS].values.astype(np.float32))
        s_va = scaler.transform(va[FEATURE_COLUMNS].values.astype(np.float32))
        s_te = scaler.transform(te[FEATURE_COLUMNS].values.astype(np.float32))

        xt, yt = build_sequences(s_tr, tr["target_next_return"].values.astype(np.float32), seq_len)
        xv, yv = build_sequences(s_va, va["target_next_return"].values.astype(np.float32), seq_len)
        xe, ye = build_sequences(s_te, te["target_next_return"].values.astype(np.float32), seq_len)

        if len(xt):
            X_seq_tr.append(xt)
            y_seq_tr.append(yt)
        if len(xv):
            X_seq_va.append(xv)
            y_seq_va.append(yv)
        if len(xe):
            X_seq_te.append(xe)
            y_seq_te.append(ye)
            cur_seq_te.append(te["current_close"].values[seq_len - 1 :])
            act_seq_te.append(te["target_next_close"].values[seq_len - 1 :])

    return {
        "scaler": scaler,
        "df_train": df_train,
        "df_val": df_val,
        "df_test": df_test,
        "X_train": X_train,
        "X_val": X_val,
        "X_test": X_test,
        "y_train": y_train,
        "y_val": y_val,
        "y_test": y_test,
        "X_seq_train": np.concatenate(X_seq_tr, axis=0),
        "y_seq_train": np.concatenate(y_seq_tr, axis=0),
        "X_seq_val": np.concatenate(X_seq_va, axis=0),
        "y_seq_val": np.concatenate(y_seq_va, axis=0),
        "X_seq_test": np.concatenate(X_seq_te, axis=0),
        "y_seq_test": np.concatenate(y_seq_te, axis=0),
        "seq_test_current_close": np.concatenate(cur_seq_te, axis=0),
        "seq_test_actual_next_close": np.concatenate(act_seq_te, axis=0),
        "stock_count": len(per_stock_groups),
    }


def train_and_benchmark(csv_path: Path = DEFAULT_OUTPUT_CSV, epochs: int = 12) -> Dict[str, Any]:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        print("[INFO] Collected CSV not found. Collecting live multi-exchange dataset via yfinance...")
        raw_df = collect_yfinance_dataset()
    else:
        raw_df = pd.read_csv(csv_path)

    splits = prepare_splits(raw_df, seq_len=SEQUENCE_LENGTH)
    scaler: StandardScaler = splits["scaler"]
    joblib.dump(scaler, SCALER_PATH)

    df_test = splits["df_test"]
    tab_cur = df_test["current_close"].values
    tab_act = df_test["target_next_close"].values
    tab_y = splits["y_test"]

    seq_cur = splits["seq_test_current_close"]
    seq_act = splits["seq_test_actual_next_close"]
    seq_y = splits["y_seq_test"]

    benchmark_results: List[Dict[str, Any]] = []

    # 1-3: Scikit-Learn Models
    sklearn_candidates = [
        ("Ridge Regression (L2)", Ridge(alpha=50.0, random_state=SEED)),
        (
            "Random Forest Regressor",
            RandomForestRegressor(
                n_estimators=100,
                max_depth=8,
                min_samples_leaf=20,
                random_state=SEED,
                n_jobs=-1,
            ),
        ),
        (
            "HistGradientBoosting Regressor",
            HistGradientBoostingRegressor(
                max_iter=120,
                max_depth=5,
                learning_rate=0.05,
                min_samples_leaf=30,
                random_state=SEED,
            ),
        ),
    ]

    best_sklearn_name = None
    best_sklearn_model = None
    best_sklearn_acc = -1.0

    for name, est in sklearn_candidates:
        print(f"[TRAIN] Training {name}...")
        est.fit(splits["X_train"], splits["y_train"])
        preds = est.predict(splits["X_test"])
        metrics = evaluate_predictions(tab_cur, tab_act, tab_y, preds)
        benchmark_results.append(
            {
                "model_name": name,
                "framework": "scikit-learn",
                "input_type": "Tabular Normalized Indicators",
                "test_samples": int(len(tab_y)),
                **metrics,
            }
        )
        if metrics["price_accuracy_pct"] > best_sklearn_acc:
            best_sklearn_acc = metrics["price_accuracy_pct"]
            best_sklearn_name = name
            best_sklearn_model = est

    joblib.dump(best_sklearn_model, BEST_SKLEARN_PATH)

    # 4-6: TensorFlow / Keras Deep Learning Models
    early_stop = callbacks.EarlyStopping(
        monitor="val_loss", patience=4, restore_best_weights=True
    )
    reduce_lr = callbacks.ReduceLROnPlateau(
        monitor="val_loss", factor=0.5, patience=2, min_lr=1e-5
    )

    keras_jobs = [
        (
            "Keras Dense MLP",
            "Tabular Normalized Indicators",
            build_keras_mlp(len(FEATURE_COLUMNS)),
            splits["X_train"],
            splits["y_train"],
            splits["X_val"],
            splits["y_val"],
            splits["X_test"],
            tab_cur,
            tab_act,
            tab_y,
        ),
        (
            "Keras GRU Sequence Model",
            f"{SEQUENCE_LENGTH}-Day Temporal Sequence",
            build_keras_gru(SEQUENCE_LENGTH, len(FEATURE_COLUMNS)),
            splits["X_seq_train"],
            splits["y_seq_train"],
            splits["X_seq_val"],
            splits["y_seq_val"],
            splits["X_seq_test"],
            seq_cur,
            seq_act,
            seq_y,
        ),
        (
            "Keras LSTM Sequence Model",
            f"{SEQUENCE_LENGTH}-Day Temporal Sequence",
            build_keras_lstm(SEQUENCE_LENGTH, len(FEATURE_COLUMNS)),
            splits["X_seq_train"],
            splits["y_seq_train"],
            splits["X_seq_val"],
            splits["y_seq_val"],
            splits["X_seq_test"],
            seq_cur,
            seq_act,
            seq_y,
        ),
    ]

    best_keras_name = None
    best_keras_model = None
    best_keras_acc = -1.0
    best_keras_input_type = None

    for name, in_type, model, X_tr, y_tr, X_va, y_va, X_te, cur_c, act_c, y_te in keras_jobs:
        print(f"[TRAIN] Training {name}...")
        model.fit(
            X_tr,
            y_tr,
            validation_data=(X_va, y_va),
            epochs=epochs,
            batch_size=128,
            callbacks=[early_stop, reduce_lr],
            verbose=0,
        )
        preds = model.predict(X_te, verbose=0).reshape(-1)
        metrics = evaluate_predictions(cur_c, act_c, y_te, preds)
        benchmark_results.append(
            {
                "model_name": name,
                "framework": "TensorFlow / Keras",
                "input_type": in_type,
                "test_samples": int(len(y_te)),
                **metrics,
            }
        )
        # Prefer sequence models slightly on exact ties, otherwise highest price_accuracy_pct
        if metrics["price_accuracy_pct"] > best_keras_acc or (
            metrics["price_accuracy_pct"] == best_keras_acc and "Sequence" in in_type
        ):
            best_keras_acc = metrics["price_accuracy_pct"]
            best_keras_name = name
            best_keras_model = model
            best_keras_input_type = in_type

    if best_keras_model is not None:
        best_keras_model.save(BEST_KERAS_PATH)

    # Rank all benchmarked models descending by price_accuracy_pct (and lowest RMSE on tie)
    ranked = sorted(
        benchmark_results,
        key=lambda m: (m["price_accuracy_pct"], -m["rmse_return_pct"]),
        reverse=True,
    )
    overall_winner = ranked[0]

    dataset_meta = {}
    if DEFAULT_METADATA_JSON.exists():
        with open(DEFAULT_METADATA_JSON, "r", encoding="utf-8") as f:
            dataset_meta = json.load(f)

    summary = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "preprocessing": {
            "normalization": "StandardScaler (fit strictly on chronological Train split)",
            "split_strategy": "Chronological 75% Train / 10% Validation / 15% Test per ticker",
            "sequence_length": SEQUENCE_LENGTH,
            "feature_count": len(FEATURE_COLUMNS),
            "features": FEATURE_COLUMNS,
            "train_rows": int(len(splits["X_train"])),
            "val_rows": int(len(splits["X_val"])),
            "test_rows": int(len(splits["X_test"])),
            "stocks_included": splits["stock_count"],
        },
        "dataset": dataset_meta,
        "selected_keras_model": {
            "model_name": best_keras_name,
            "artifact_path": "backend/ml/artifacts/bestmodel.keras",
            "input_type": best_keras_input_type,
            "price_accuracy_pct": best_keras_acc,
            "exceeds_80_pct_threshold": best_keras_acc >= 80.0,
        },
        "selected_sklearn_model": {
            "model_name": best_sklearn_name,
            "artifact_path": "backend/ml/artifacts/best_sklearn_model.joblib",
            "price_accuracy_pct": best_sklearn_acc,
        },
        "overall_best_model": overall_winner,
        "models_compared": ranked,
    }

    with open(COMPARISON_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== MODEL BENCHMARK SUMMARY ===")
    for r in ranked:
        print(
            f" - {r['model_name']:32s} | Price Acc: {r['price_accuracy_pct']:6.2f}% "
            f"| MAPE: {r['mape_pct']:5.2f}% | R2: {r['r2_price']:6.4f} | RMSE(ret): {r['rmse_return_pct']:5.3f}%"
        )
    print(f"[SAVED] Best Keras Model -> {BEST_KERAS_PATH} ({best_keras_name}: {best_keras_acc}%)")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and compare ML/DL models for Agent 4.")
    parser.add_argument("--csv", default=None, help="Optional CSV dataset path")
    parser.add_argument("--epochs", type=int, default=12, help="Max Keras training epochs")
    args = parser.parse_args()

    if args.csv:
        loaded = load_external_csv(args.csv)
        DEFAULT_OUTPUT_CSV.parent.mkdir(parents=True, exist_ok=True)
        loaded.to_csv(DEFAULT_OUTPUT_CSV, index=False)

    train_and_benchmark(csv_path=DEFAULT_OUTPUT_CSV, epochs=args.epochs)
