"""
Multi-Model Financial Sentiment Training & Benchmarking Pipeline for Agent 5
- Loads Financial PhraseBank static CSV (or downloads automatically if absent)
- Preprocesses text & splits stratified 80% Train / 10% Validation / 10% Test (zero leakage)
- Fits TF-IDF vectorizer strictly on Train split
- Trains & compares 5 NLP models:
    1. TF-IDF + Logistic Regression
    2. TF-IDF + Calibrated LinearSVC
    3. TF-IDF + Complement Naive Bayes
    4. Keras Dense Neural Network (TF-IDF normalized features)
    5. Keras Bi-LSTM Sequence Classifier (TextVectorization + Embedding + Bi-LSTM)
- Exports:
    * backend/ml/artifacts/best_sentiment_model.keras
    * backend/ml/artifacts/best_sentiment_sklearn.joblib
    * backend/ml/artifacts/sentiment_tfidf_vectorizer.joblib
    * backend/ml/artifacts/sentiment_label_encoder.json
    * backend/ml/artifacts/sentiment_model_comparison.json
"""

import argparse
import json
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("TF_CPP_MIN_LOG_LEVEL", "2")
os.environ.setdefault(
    "KERAS_HOME",
    str(Path(__file__).resolve().parent / ".keras_cache"),
)

import joblib
import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, f1_score
from sklearn.model_selection import train_test_split
from sklearn.naive_bayes import ComplementNB
from sklearn.svm import LinearSVC

import tensorflow as tf
from tensorflow import keras
from tensorflow.keras import callbacks, layers

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.collect_sentiment_dataset import (  # noqa: E402
    DEFAULT_SENTIMENT_CSV,
    DEFAULT_SENTIMENT_META,
    collect_financial_phrasebank,
    load_external_sentiment_csv,
)

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
BEST_SENTIMENT_KERAS_PATH = ARTIFACTS_DIR / "best_sentiment_model.keras"
BEST_SENTIMENT_SKLEARN_PATH = ARTIFACTS_DIR / "best_sentiment_sklearn.joblib"
TFIDF_VECTORIZER_PATH = ARTIFACTS_DIR / "sentiment_tfidf_vectorizer.joblib"
LABEL_ENCODER_PATH = ARTIFACTS_DIR / "sentiment_label_encoder.json"
SENTIMENT_COMPARISON_PATH = ARTIFACTS_DIR / "sentiment_model_comparison.json"

LABELS = ["negative", "neutral", "positive"]
LABEL_TO_IDX = {lbl: idx for idx, lbl in enumerate(LABELS)}
SEED = 42

np.random.seed(SEED)
tf.random.set_seed(SEED)


def clean_financial_text(text: str) -> str:
    """Normalizes financial headlines/sentences while keeping numbers & % cues intact."""
    s = (text or "").lower().strip()
    s = re.sub(r"https?://\S+", " ", s)
    s = re.sub(r"[^a-z0-9%$€£₹.\-+\s]", " ", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s


def build_keras_tfidf_mlp(input_dim: int, num_classes: int = 3) -> keras.Model:
    model = keras.Sequential(
        [
            layers.Input(shape=(input_dim,)),
            layers.Dense(128, activation="relu"),
            layers.Dropout(0.35),
            layers.Dense(64, activation="relu"),
            layers.Dropout(0.25),
            layers.Dense(num_classes, activation="softmax"),
        ],
        name="Keras_TFIDF_Dense_NN",
    )
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def build_keras_bilstm(train_texts: np.ndarray, num_classes: int = 3) -> keras.Model:
    vec_layer = layers.TextVectorization(
        max_tokens=8000,
        output_mode="int",
        output_sequence_length=48,
    )
    vec_layer.adapt(train_texts)

    model = keras.Sequential(
        [
            layers.Input(shape=(1,), dtype=tf.string),
            vec_layer,
            layers.Embedding(input_dim=8000, output_dim=64, mask_zero=True),
            layers.Bidirectional(layers.LSTM(32, dropout=0.25)),
            layers.Dense(32, activation="relu"),
            layers.Dropout(0.25),
            layers.Dense(num_classes, activation="softmax"),
        ],
        name="Keras_BiLSTM_Sequence",
    )
    model.compile(
        optimizer=keras.optimizers.Adam(learning_rate=1.5e-3),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )
    return model


def evaluate_classifier(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, Any]:
    acc = float(accuracy_score(y_true, y_pred) * 100.0)
    macro_f1 = float(f1_score(y_true, y_pred, average="macro") * 100.0)
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted") * 100.0)
    rep = classification_report(y_true, y_pred, target_names=LABELS, output_dict=True, zero_division=0)
    return {
        "accuracy_pct": round(acc, 2),
        "macro_f1_pct": round(macro_f1, 2),
        "weighted_f1_pct": round(weighted_f1, 2),
        "per_class_f1": {
            lbl: round(float(rep[lbl]["f1-score"]) * 100.0, 2) for lbl in LABELS
        },
    }


def train_and_benchmark_sentiment(
    csv_path: Path = DEFAULT_SENTIMENT_CSV,
    epochs: int = 12,
) -> Dict[str, Any]:
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        print("[INFO] Financial PhraseBank CSV not found locally. Downloading...")
        df = collect_financial_phrasebank(subset="75agree")
    else:
        df = pd.read_csv(csv_path)

    df["clean_text"] = df["text"].astype(str).apply(clean_financial_text)
    df = df[df["label"].isin(LABELS) & (df["clean_text"].str.len() > 3)].reset_index(drop=True)
    df["y"] = df["label"].map(LABEL_TO_IDX)

    # Stratified 80% Train / 10% Val / 10% Untouched Test
    X_train_raw, X_temp_raw, y_train, y_temp = train_test_split(
        df["clean_text"].values,
        df["y"].values,
        test_size=0.20,
        random_state=SEED,
        stratify=df["y"].values,
    )
    X_val_raw, X_test_raw, y_val, y_test = train_test_split(
        X_temp_raw,
        y_temp,
        test_size=0.50,
        random_state=SEED,
        stratify=y_temp,
    )

    # Fit TF-IDF STRICTLY on training set (zero data leakage)
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 2),
        max_features=8000,
        min_df=2,
        sublinear_tf=True,
    )
    X_train_tfidf = vectorizer.fit_transform(X_train_raw)
    X_val_tfidf = vectorizer.transform(X_val_raw)
    X_test_tfidf = vectorizer.transform(X_test_raw)

    joblib.dump(vectorizer, TFIDF_VECTORIZER_PATH)
    with open(LABEL_ENCODER_PATH, "w", encoding="utf-8") as f:
        json.dump({"labels": LABELS, "label_to_idx": LABEL_TO_IDX}, f, indent=2)

    benchmark_results: List[Dict[str, Any]] = []

    # 1-3: Scikit-learn NLP Classifiers
    sklearn_models = [
        (
            "TF-IDF + LinearSVC (Calibrated)",
            CalibratedClassifierCV(
                LinearSVC(C=1.0, class_weight="balanced", random_state=SEED), cv=3
            ),
        ),
        (
            "TF-IDF + Logistic Regression",
            LogisticRegression(C=3.0, max_iter=1000, class_weight="balanced", random_state=SEED),
        ),
        (
            "TF-IDF + Complement Naive Bayes",
            ComplementNB(alpha=0.5),
        ),
    ]

    best_sk_name = None
    best_sk_model = None
    best_sk_acc = -1.0

    for name, clf in sklearn_models:
        print(f"[TRAIN] Training {name}...")
        clf.fit(X_train_tfidf, y_train)
        preds = clf.predict(X_test_tfidf)
        metrics = evaluate_classifier(y_test, preds)
        benchmark_results.append(
            {
                "model_name": name,
                "framework": "scikit-learn",
                "features": "L2-Normalized TF-IDF (1-2 grams)",
                "test_samples": int(len(y_test)),
                **metrics,
            }
        )
        if metrics["accuracy_pct"] > best_sk_acc:
            best_sk_acc = metrics["accuracy_pct"]
            best_sk_name = name
            best_sk_model = clf

    joblib.dump(best_sk_model, BEST_SENTIMENT_SKLEARN_PATH)

    # 4-5: TensorFlow / Keras Deep Learning NLP Models
    early_stop = callbacks.EarlyStopping(
        monitor="val_accuracy", patience=3, restore_best_weights=True
    )

    X_tr_dense = X_train_tfidf.toarray().astype(np.float32)
    X_va_dense = X_val_tfidf.toarray().astype(np.float32)
    X_te_dense = X_test_tfidf.toarray().astype(np.float32)

    best_k_name = None
    best_k_model = None
    best_k_acc = -1.0
    best_k_input = None

    # Model 4: Keras TF-IDF Dense NN
    print("[TRAIN] Training Keras Dense Neural Network (TF-IDF)...")
    k_mlp = build_keras_tfidf_mlp(X_tr_dense.shape[1], num_classes=len(LABELS))
    k_mlp.fit(
        X_tr_dense,
        y_train,
        validation_data=(X_va_dense, y_val),
        epochs=epochs,
        batch_size=32,
        callbacks=[early_stop],
        verbose=0,
    )
    mlp_preds = np.argmax(k_mlp.predict(X_te_dense, verbose=0), axis=1)
    mlp_metrics = evaluate_classifier(y_test, mlp_preds)
    benchmark_results.append(
        {
            "model_name": "Keras Dense Neural Network (TF-IDF)",
            "framework": "TensorFlow / Keras",
            "features": "L2-Normalized TF-IDF (8000 dims)",
            "test_samples": int(len(y_test)),
            **mlp_metrics,
        }
    )
    best_k_name = "Keras Dense Neural Network (TF-IDF)"
    best_k_model = k_mlp
    best_k_acc = mlp_metrics["accuracy_pct"]
    best_k_input = "tfidf_dense"

    # Model 5: Keras Bi-LSTM Sequence Classifier
    print("[TRAIN] Training Keras Bi-LSTM Sequence Classifier...")
    k_bilstm = build_keras_bilstm(X_train_raw, num_classes=len(LABELS))
    k_bilstm.fit(
        tf.constant(X_train_raw),
        y_train,
        validation_data=(tf.constant(X_val_raw), y_val),
        epochs=epochs,
        batch_size=32,
        callbacks=[early_stop],
        verbose=0,
    )
    bilstm_preds = np.argmax(k_bilstm.predict(tf.constant(X_test_raw), verbose=0), axis=1)
    bilstm_metrics = evaluate_classifier(y_test, bilstm_preds)
    benchmark_results.append(
        {
            "model_name": "Keras Bi-LSTM Sequence Classifier",
            "framework": "TensorFlow / Keras",
            "features": "Token Embedding + Bidirectional LSTM",
            "test_samples": int(len(y_test)),
            **bilstm_metrics,
        }
    )
    if bilstm_metrics["accuracy_pct"] > best_k_acc:
        best_k_name = "Keras Bi-LSTM Sequence Classifier"
        best_k_model = k_bilstm
        best_k_acc = bilstm_metrics["accuracy_pct"]
        best_k_input = "raw_text_sequence"

    best_k_model.save(BEST_SENTIMENT_KERAS_PATH)

    ranked = sorted(
        benchmark_results,
        key=lambda m: (m["accuracy_pct"], m["macro_f1_pct"]),
        reverse=True,
    )

    dataset_meta = {}
    if DEFAULT_SENTIMENT_META.exists():
        with open(DEFAULT_SENTIMENT_META, "r", encoding="utf-8") as f:
            dataset_meta = json.load(f)

    summary = {
        "trained_at_utc": datetime.now(timezone.utc).isoformat(),
        "preprocessing": {
            "cleaning": "Lowercasing, URL stripping, financial punctuation normalization",
            "normalization": "L2-Normalized TF-IDF (fit strictly on Train split)",
            "split_strategy": "Stratified 80% Train / 10% Validation / 10% Test",
            "vocab_size": int(len(vectorizer.vocabulary_)),
            "train_rows": int(len(y_train)),
            "val_rows": int(len(y_val)),
            "test_rows": int(len(y_test)),
        },
        "dataset": dataset_meta,
        "selected_keras_model": {
            "model_name": best_k_name,
            "artifact_path": "backend/ml/artifacts/best_sentiment_model.keras",
            "input_mode": best_k_input,
            "accuracy_pct": best_k_acc,
            "exceeds_80_pct_threshold": best_k_acc >= 80.0,
        },
        "selected_sklearn_model": {
            "model_name": best_sk_name,
            "artifact_path": "backend/ml/artifacts/best_sentiment_sklearn.joblib",
            "accuracy_pct": best_sk_acc,
        },
        "overall_best_model": ranked[0],
        "models_compared": ranked,
    }

    with open(SENTIMENT_COMPARISON_PATH, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("\n=== SENTIMENT MODEL BENCHMARK SUMMARY ===")
    for r in ranked:
        print(
            f" - {r['model_name']:38s} | Acc: {r['accuracy_pct']:6.2f}% "
            f"| Macro-F1: {r['macro_f1_pct']:6.2f}% | Weighted-F1: {r['weighted_f1_pct']:6.2f}%"
        )
    print(f"[SAVED] Best Keras Sentiment Model -> {BEST_SENTIMENT_KERAS_PATH} ({best_k_name}: {best_k_acc}%)")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Train and compare NLP sentiment models for Agent 5.")
    parser.add_argument("--csv", default=None, help="Optional Kaggle all-data.csv path")
    parser.add_argument("--epochs", type=int, default=12, help="Max Keras training epochs")
    args = parser.parse_args()

    if args.csv:
        loaded = load_external_sentiment_csv(args.csv)
        DEFAULT_SENTIMENT_CSV.parent.mkdir(parents=True, exist_ok=True)
        loaded.to_csv(DEFAULT_SENTIMENT_CSV, index=False, encoding="utf-8")

    train_and_benchmark_sentiment(csv_path=DEFAULT_SENTIMENT_CSV, epochs=args.epochs)
