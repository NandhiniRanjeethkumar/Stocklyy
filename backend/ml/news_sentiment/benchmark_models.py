"""
benchmark_models.py
===================
Task 13.2 — Phases 3, 4 & 5: Offline Model Benchmarking, Validation Selection,
Held-Out Test Evaluation, and Versioned Artifact Export (Random Seed = 42).

Models benchmarked on IDENTICAL `train.csv` / `val.csv` splits:
  1. TF-IDF + Logistic Regression
  2. TF-IDF + Linear SVM (LinearSVC)
  3. TF-IDF + Naive Bayes (ComplementNB / MultinomialNB)
  4. Finance-Domain Transformer: `yiyanghkust/finbert-pretrain` (Apache-2.0 license)

Protocol:
  - Select best model strictly from `val.csv` Macro F1.
  - Evaluate held-out `test.csv` ONLY AFTER best model selection is locked.
  - Save champion weights, tokenizer/vectorizer, preprocessing config, label mapping,
    model config/version, dataset & license manifests, CSV reports, and SHA256 hashes.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path

os.environ.setdefault("HF_HUB_DISABLE_PROGRESS_BARS", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
import random
import shutil
import time
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
)
from sklearn.naive_bayes import ComplementNB, MultinomialNB
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
import torch
from torch.utils.data import DataLoader, Dataset
from transformers import (
    BertConfig,
    BertForSequenceClassification,
    BertTokenizer,
    get_linear_schedule_with_warmup,
)

try:
    from backend.ml.news_sentiment.preprocessing import (
        CANONICAL_LABELS,
        ID_TO_LABEL,
        LABEL_TO_ID,
    )
except ImportError:
    from preprocessing import CANONICAL_LABELS, ID_TO_LABEL, LABEL_TO_ID


SEED = 42
MODEL_VERSION = "news-sentiment-v1.0"
FINBERT_PRETRAIN_ID = "yiyanghkust/finbert-pretrain"
FINBERT_PRETRAIN_REVISION = "main"
FINBERT_LICENSE = "Apache-2.0"

BASE_DIR = Path(__file__).resolve().parent
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MANIFEST_DIR = BASE_DIR / "manifests"
ARTIFACTS_DIR = BASE_DIR / "artifacts"
BEST_MODEL_DIR = ARTIFACTS_DIR / "best_model"
BASELINE_DIR = ARTIFACTS_DIR / "baselines"


def _set_seed(seed: int = SEED) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _build_tfidf_vectorizer() -> TfidfVectorizer:
    # Financial-domain token regex preserves $CASHTAGS, tickers with dots (RELIANCE.NS), and +/- percentages
    return TfidfVectorizer(
        lowercase=True,
        token_pattern=r"(?u)[$+\-]?\b[\w.%-]{2,}\b|\b[\w]{1,}\b",
        ngram_range=(1, 2),
        min_df=2,
        max_df=0.95,
        max_features=80000,
        sublinear_tf=True,
    )


def _compute_metrics(
    y_true: np.ndarray,
    y_pred: np.ndarray,
    train_time_sec: float,
    inference_time_sec: float,
) -> Dict[str, Any]:
    acc = float(accuracy_score(y_true, y_pred))
    macro_f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    weighted_f1 = float(f1_score(y_true, y_pred, average="weighted", zero_division=0))
    rep = classification_report(
        y_true,
        y_pred,
        labels=[0, 1, 2],
        target_names=list(CANONICAL_LABELS),
        output_dict=True,
        zero_division=0,
    )
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2])
    n = max(1, len(y_true))

    per_class: Dict[str, Any] = {}
    class_errors: List[Dict[str, Any]] = []
    for cid, cname in enumerate(CANONICAL_LABELS):
        row = cm[cid]
        total_cls = int(row.sum())
        correct_cls = int(row[cid])
        err_cnt = total_cls - correct_cls
        err_rate = float(err_cnt / total_cls) if total_cls > 0 else 0.0
        misclassified_as = {
            CANONICAL_LABELS[j]: int(row[j])
            for j in range(len(CANONICAL_LABELS))
            if j != cid
        }
        per_class[cname] = {
            "precision": float(rep[cname]["precision"]),
            "recall": float(rep[cname]["recall"]),
            "f1": float(rep[cname]["f1-score"]),
            "support": int(rep[cname]["support"]),
            "error_count": err_cnt,
            "error_rate": err_rate,
            "misclassified_as": misclassified_as,
        }
        class_errors.append({
            "true_class": cname,
            "support": total_cls,
            "correct": correct_cls,
            "errors": err_cnt,
            "error_rate": round(err_rate, 6),
            **{f"pred_{k}": v for k, v in misclassified_as.items()},
        })

    return {
        "accuracy": acc,
        "macro_f1": macro_f1,
        "weighted_f1": weighted_f1,
        "train_time_sec": round(float(train_time_sec), 4),
        "inference_time_sec": round(float(inference_time_sec), 4),
        "inference_ms_per_sample": round((float(inference_time_sec) / n) * 1000.0, 4),
        "per_class": per_class,
        "confusion_matrix": cm.tolist(),
        "class_errors": class_errors,
    }


def _benchmark_tfidf_models(
    train_texts: List[str],
    y_train: np.ndarray,
    val_texts: List[str],
    y_val: np.ndarray,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    fitted_candidates: Dict[str, Any] = {}

    families = [
        (
            "tfidf_logreg",
            "TF-IDF + Logistic Regression",
            [
                {"C": 1.0, "class_weight": None},
                {"C": 2.0, "class_weight": None},
                {"C": 1.0, "class_weight": "balanced"},
                {"C": 2.0, "class_weight": "balanced"},
            ],
            lambda cfg: LogisticRegression(
                C=cfg["C"],
                class_weight=cfg["class_weight"],
                max_iter=1000,
                random_state=SEED,
            ),
        ),
        (
            "tfidf_linear_svm",
            "TF-IDF + Linear SVM",
            [
                {"C": 0.25, "class_weight": None},
                {"C": 0.5, "class_weight": None},
                {"C": 1.0, "class_weight": None},
                {"C": 0.5, "class_weight": "balanced"},
            ],
            lambda cfg: LinearSVC(
                C=cfg["C"],
                class_weight=cfg["class_weight"],
                random_state=SEED,
                max_iter=3000,
            ),
        ),
        (
            "tfidf_naive_bayes",
            "TF-IDF + Naive Bayes",
            [
                {"variant": "ComplementNB", "alpha": 0.3},
                {"variant": "ComplementNB", "alpha": 0.5},
                {"variant": "MultinomialNB", "alpha": 0.3},
                {"variant": "MultinomialNB", "alpha": 0.5},
            ],
            lambda cfg: (
                ComplementNB(alpha=cfg["alpha"])
                if cfg["variant"] == "ComplementNB"
                else MultinomialNB(alpha=cfg["alpha"])
            ),
        ),
    ]

    for model_id, display_name, configs, builder in families:
        best_cfg = None
        best_pipe = None
        best_metrics = None

        for cfg in configs:
            pipe = Pipeline([
                ("tfidf", _build_tfidf_vectorizer()),
                ("clf", builder(cfg)),
            ])
            t0 = time.perf_counter()
            pipe.fit(train_texts, y_train)
            train_sec = time.perf_counter() - t0

            t1 = time.perf_counter()
            val_preds = pipe.predict(val_texts)
            inf_sec = time.perf_counter() - t1

            m = _compute_metrics(y_val, val_preds, train_sec, inf_sec)
            if best_metrics is None or m["macro_f1"] > best_metrics["macro_f1"]:
                best_cfg = cfg
                best_pipe = pipe
                best_metrics = m

        print(
            f"[VAL] {display_name} ({best_cfg}): acc={best_metrics['accuracy']:.4f}, "
            f"macro_f1={best_metrics['macro_f1']:.4f}, train={best_metrics['train_time_sec']:.2f}s, "
            f"inf={best_metrics['inference_time_sec']:.3f}s"
        )
        results.append({
            "model_id": model_id,
            "model_name": display_name,
            "model_family": "classical_tfidf",
            "license": "Project-Owned (MIT corpus + BSD scikit-learn)",
            "best_hyperparams": best_cfg,
            "val_metrics": best_metrics,
        })
        fitted_candidates[model_id] = {
            "type": "sklearn_pipeline",
            "pipeline": best_pipe,
            "hyperparams": best_cfg,
        }

    return results, fitted_candidates


class _TokenizedTextDataset(Dataset):
    def __init__(self, input_ids: List[List[int]], labels: np.ndarray | None = None):
        self.input_ids = input_ids
        self.labels = labels

    def __len__(self) -> int:
        return len(self.input_ids)

    def __getitem__(self, idx: int) -> Tuple[List[int], int | None]:
        lbl = int(self.labels[idx]) if self.labels is not None else None
        return self.input_ids[idx], lbl


def _make_collate_fn(pad_id: int = 0):
    def _collate(batch: List[Tuple[List[int], int | None]]) -> Dict[str, torch.Tensor]:
        max_len = max(len(x[0]) for x in batch)
        bs = len(batch)
        input_ids = torch.full((bs, max_len), pad_id, dtype=torch.long)
        attention_mask = torch.zeros((bs, max_len), dtype=torch.long)
        has_labels = batch[0][1] is not None
        labels = torch.zeros(bs, dtype=torch.long) if has_labels else None
        for i, (ids, lbl) in enumerate(batch):
            seq_len = len(ids)
            input_ids[i, :seq_len] = torch.tensor(ids, dtype=torch.long)
            attention_mask[i, :seq_len] = 1
            if has_labels and lbl is not None:
                labels[i] = lbl
        out = {"input_ids": input_ids, "attention_mask": attention_mask}
        if labels is not None:
            out["labels"] = labels
        return out
    return _collate


def _predict_transformer(
    model: BertForSequenceClassification,
    loader: DataLoader,
    device: torch.device,
) -> Tuple[np.ndarray, np.ndarray, float]:
    model.eval()
    all_preds: List[np.ndarray] = []
    all_probs: List[np.ndarray] = []
    t0 = time.perf_counter()
    with torch.no_grad():
        for batch in loader:
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            outputs = model(input_ids=input_ids, attention_mask=attention_mask)
            probs = torch.softmax(outputs.logits, dim=-1).cpu().numpy()
            preds = np.argmax(probs, axis=-1)
            all_probs.append(probs)
            all_preds.append(preds)
    inf_sec = time.perf_counter() - t0
    return np.concatenate(all_preds, axis=0), np.concatenate(all_probs, axis=0), inf_sec


def _benchmark_finbert(
    train_texts: List[str],
    y_train: np.ndarray,
    val_texts: List[str],
    y_val: np.ndarray,
    max_length: int = 128,
    epochs: int = 2,
    batch_size: int = 8,
    grad_accum_steps: int = 4,
    lr: float = 2e-5,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"Training {FINBERT_PRETRAIN_ID} ({FINBERT_LICENSE}) on device={device} (bs={batch_size}, accum={grad_accum_steps}) ...", flush=True)

    tokenizer = BertTokenizer.from_pretrained(FINBERT_PRETRAIN_ID, do_lower_case=True)
    train_ids = tokenizer(train_texts, truncation=True, max_length=max_length)["input_ids"]
    val_ids = tokenizer(val_texts, truncation=True, max_length=max_length)["input_ids"]
    collate_fn = _make_collate_fn(tokenizer.pad_token_id or 0)

    gen = torch.Generator()
    gen.manual_seed(SEED)
    train_loader = DataLoader(
        _TokenizedTextDataset(train_ids, y_train),
        batch_size=batch_size,
        shuffle=True,
        generator=gen,
        collate_fn=collate_fn,
    )
    val_loader = DataLoader(
        _TokenizedTextDataset(val_ids, y_val),
        batch_size=32,
        shuffle=False,
        collate_fn=collate_fn,
    )

    cfg = BertConfig.from_pretrained(
        FINBERT_PRETRAIN_ID,
        num_labels=len(CANONICAL_LABELS),
        id2label=ID_TO_LABEL,
        label2id=LABEL_TO_ID,
    )
    model = BertForSequenceClassification.from_pretrained(
        FINBERT_PRETRAIN_ID,
        config=cfg,
    )
    if hasattr(model, "activation_checkpointing_enable"):
        model.activation_checkpointing_enable()
    elif hasattr(model, "gradient_checkpointing_enable"):
        model.gradient_checkpointing_enable()
    model.to(device)

    optimizer = torch.optim.AdamW(model.parameters(), lr=lr, weight_decay=0.01)
    steps_per_epoch = max(1, (len(train_loader) + grad_accum_steps - 1) // grad_accum_steps)
    total_steps = steps_per_epoch * epochs
    scheduler = get_linear_schedule_with_warmup(
        optimizer,
        num_warmup_steps=max(1, int(0.1 * total_steps)),
        num_training_steps=total_steps,
    )

    temp_ckpt_dir = ARTIFACTS_DIR / "_tmp_finbert_best"
    if temp_ckpt_dir.exists():
        shutil.rmtree(temp_ckpt_dir)
    temp_ckpt_dir.mkdir(parents=True, exist_ok=True)

    best_epoch = 0
    best_val_metrics = None
    best_elapsed_train = 0.0
    cumulative_train_sec = 0.0
    epoch_history: List[Dict[str, Any]] = []

    for epoch in range(1, epochs + 1):
        model.train()
        ep_t0 = time.perf_counter()
        total_loss = 0.0
        optimizer.zero_grad()
        num_batches = len(train_loader)
        for step_idx, batch in enumerate(train_loader, start=1):
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)
            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            raw_loss = outputs.loss
            total_loss += float(raw_loss.item())
            (raw_loss / grad_accum_steps).backward()

            if step_idx % grad_accum_steps == 0 or step_idx == num_batches:
                torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=1.0)
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad()

            if step_idx % 200 == 0 and device.type == "mps":
                torch.mps.empty_cache()

            if step_idx % 400 == 0 or step_idx == num_batches:
                print(f"    epoch {epoch} step {step_idx}/{num_batches} ({time.perf_counter()-ep_t0:.1f}s)", flush=True)

        cumulative_train_sec += time.perf_counter() - ep_t0
        val_preds, _, val_inf_sec = _predict_transformer(model, val_loader, device)
        ep_metrics = _compute_metrics(y_val, val_preds, cumulative_train_sec, val_inf_sec)
        avg_loss = total_loss / max(1, num_batches)
        epoch_history.append({
            "epoch": epoch,
            "train_loss": round(avg_loss, 5),
            "val_accuracy": round(ep_metrics["accuracy"], 5),
            "val_macro_f1": round(ep_metrics["macro_f1"], 5),
            "cumulative_train_sec": round(cumulative_train_sec, 2),
        })
        print(
            f"  [FinBERT Epoch {epoch}/{epochs}] loss={avg_loss:.4f}, "
            f"val_acc={ep_metrics['accuracy']:.4f}, val_macro_f1={ep_metrics['macro_f1']:.4f}, "
            f"cum_train={cumulative_train_sec:.1f}s",
            flush=True,
        )

        if best_val_metrics is None or ep_metrics["macro_f1"] > best_val_metrics["macro_f1"]:
            best_epoch = epoch
            best_val_metrics = ep_metrics
            best_elapsed_train = cumulative_train_sec
            model.save_pretrained(temp_ckpt_dir)
            tokenizer.save_pretrained(temp_ckpt_dir)

        if device.type == "mps":
            torch.mps.empty_cache()

    result_entry = {
        "model_id": "finbert_pretrain_ft",
        "model_name": f"FinBERT ({FINBERT_PRETRAIN_ID}) Fine-Tuned",
        "model_family": "finance_transformer",
        "license": FINBERT_LICENSE,
        "best_hyperparams": {
            "base_model": FINBERT_PRETRAIN_ID,
            "best_epoch": best_epoch,
            "max_length": max_length,
            "batch_size": batch_size,
            "grad_accum_steps": grad_accum_steps,
            "effective_batch_size": batch_size * grad_accum_steps,
            "lr": lr,
            "weight_decay": 0.01,
            "device": str(device),
            "epoch_history": epoch_history,
        },
        "val_metrics": best_val_metrics,
    }
    candidate_obj = {
        "type": "hf_transformer",
        "checkpoint_dir": temp_ckpt_dir,
        "max_length": max_length,
        "device": str(device),
        "best_epoch": best_epoch,
        "train_time_sec": best_elapsed_train,
    }
    return result_entry, candidate_obj


def run_benchmark() -> Dict[str, Any]:
    _set_seed(SEED)
    ARTIFACTS_DIR.mkdir(parents=True, exist_ok=True)
    BASELINE_DIR.mkdir(parents=True, exist_ok=True)

    train_df = pd.read_csv(PROCESSED_DIR / "train.csv")
    val_df = pd.read_csv(PROCESSED_DIR / "val.csv")
    test_df = pd.read_csv(PROCESSED_DIR / "test.csv")

    train_texts = train_df["clean_text"].astype(str).tolist()
    y_train = train_df["label_id"].to_numpy(dtype=int)
    val_texts = val_df["clean_text"].astype(str).tolist()
    y_val = val_df["label_id"].to_numpy(dtype=int)

    # 1. Benchmark TF-IDF classical baselines on identical train/val splits
    tfidf_results, tfidf_candidates = _benchmark_tfidf_models(
        train_texts, y_train, val_texts, y_val
    )

    # 2. Benchmark Apache-2.0 finance transformer (`yiyanghkust/finbert-pretrain`) on identical train/val splits
    finbert_result, finbert_candidate = _benchmark_finbert(
        train_texts, y_train, val_texts, y_val
    )

    all_val_results = tfidf_results + [finbert_result]
    all_candidates = {**tfidf_candidates, "finbert_pretrain_ft": finbert_candidate}

    # Save best TF-IDF baseline separately as lightweight reference
    best_tfidf_entry = max(tfidf_results, key=lambda r: r["val_metrics"]["macro_f1"])
    best_tfidf_pipe = tfidf_candidates[best_tfidf_entry["model_id"]]["pipeline"]
    joblib.dump(best_tfidf_pipe, BASELINE_DIR / f"best_classical_{best_tfidf_entry['model_id']}.joblib")

    # 3. Select winner STRICTLY on Validation Macro F1 BEFORE touching held-out test.csv
    sorted_val = sorted(
        all_val_results,
        key=lambda r: (r["val_metrics"]["macro_f1"], r["val_metrics"]["accuracy"]),
        reverse=True,
    )
    winner = sorted_val[0]
    winner_id = winner["model_id"]
    print(f"\n=== VALIDATION WINNER LOCKED: {winner['model_name']} (val Macro F1={winner['val_metrics']['macro_f1']:.4f}) ===")

    # Export val comparison table
    val_rows = []
    for entry in sorted_val:
        vm = entry["val_metrics"]
        pc = vm["per_class"]
        val_rows.append({
            "model_id": entry["model_id"],
            "model_name": entry["model_name"],
            "model_family": entry["model_family"],
            "license": entry["license"],
            "val_accuracy": round(vm["accuracy"], 6),
            "val_macro_f1": round(vm["macro_f1"], 6),
            "val_weighted_f1": round(vm["weighted_f1"], 6),
            "pos_f1": round(pc["POSITIVE"]["f1"], 6),
            "neu_f1": round(pc["NEUTRAL"]["f1"], 6),
            "neg_f1": round(pc["NEGATIVE"]["f1"], 6),
            "train_time_sec": vm["train_time_sec"],
            "val_inference_time_sec": vm["inference_time_sec"],
            "ms_per_sample": vm["inference_ms_per_sample"],
            "selected_champion": entry["model_id"] == winner_id,
        })
    pd.DataFrame(val_rows).to_csv(ARTIFACTS_DIR / "model_comparison_val.csv", index=False)

    # 4. Evaluate ONLY the locked validation champion on held-out test.csv
    if BEST_MODEL_DIR.exists():
        shutil.rmtree(BEST_MODEL_DIR)
    BEST_MODEL_DIR.mkdir(parents=True, exist_ok=True)

    test_texts = test_df["clean_text"].astype(str).tolist()
    y_test = test_df["label_id"].to_numpy(dtype=int)

    winner_obj = all_candidates[winner_id]
    if winner_obj["type"] == "hf_transformer":
        ckpt_dir: Path = winner_obj["checkpoint_dir"]
        for item in ckpt_dir.iterdir():
            shutil.move(str(item), str(BEST_MODEL_DIR / item.name))
        shutil.rmtree(ckpt_dir, ignore_errors=True)

        device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
        best_tok = BertTokenizer.from_pretrained(BEST_MODEL_DIR, do_lower_case=True)
        best_mod = BertForSequenceClassification.from_pretrained(BEST_MODEL_DIR).to(device)
        test_ids = best_tok(
            test_texts,
            truncation=True,
            max_length=winner_obj["max_length"],
        )["input_ids"]
        test_loader = DataLoader(
            _TokenizedTextDataset(test_ids, y_test),
            batch_size=32,
            shuffle=False,
            collate_fn=_make_collate_fn(best_tok.pad_token_id or 0),
        )
        test_preds, test_probs, test_inf_sec = _predict_transformer(best_mod, test_loader, device)
    else:
        tmp_fin = ARTIFACTS_DIR / "_tmp_finbert_best"
        if tmp_fin.exists():
            shutil.rmtree(tmp_fin)
        pipe = winner_obj["pipeline"]
        joblib.dump(pipe, BEST_MODEL_DIR / "model.joblib")
        t_inf0 = time.perf_counter()
        test_preds = pipe.predict(test_texts)
        test_inf_sec = time.perf_counter() - t_inf0
        test_probs = None

    test_metrics = _compute_metrics(
        y_test,
        test_preds,
        train_time_sec=winner["val_metrics"]["train_time_sec"],
        inference_time_sec=test_inf_sec,
    )

    # Per-source held-out test breakdown
    by_source_test: Dict[str, Any] = {}
    for src_name, grp in test_df.groupby("source_dataset"):
        idx = grp.index.to_numpy()
        by_source_test[str(src_name)] = {
            "support": int(len(idx)),
            "accuracy": round(float(accuracy_score(y_test[idx], test_preds[idx])), 6),
            "macro_f1": round(float(f1_score(y_test[idx], test_preds[idx], average="macro", zero_division=0)), 6),
        }

    # Save test reports & confusion matrix & class error analysis
    cm_df = pd.DataFrame(
        test_metrics["confusion_matrix"],
        index=[f"true_{c}" for c in CANONICAL_LABELS],
        columns=[f"pred_{c}" for c in CANONICAL_LABELS],
    )
    cm_df.to_csv(ARTIFACTS_DIR / "test_confusion_matrix.csv")
    pd.DataFrame(test_metrics["class_errors"]).to_csv(ARTIFACTS_DIR / "class_error_analysis.csv", index=False)

    per_class_rows = [
        {"class": cname, **stats}
        for cname, stats in test_metrics["per_class"].items()
    ]
    pd.DataFrame(per_class_rows).to_csv(ARTIFACTS_DIR / "best_model_per_class_test_metrics.csv", index=False)

    test_summary_row = {
        "model_id": winner_id,
        "model_name": winner["model_name"],
        "model_version": MODEL_VERSION,
        "test_rows": int(len(test_df)),
        "test_accuracy": round(test_metrics["accuracy"], 6),
        "test_macro_f1": round(test_metrics["macro_f1"], 6),
        "test_weighted_f1": round(test_metrics["weighted_f1"], 6),
        "train_time_sec": test_metrics["train_time_sec"],
        "test_inference_time_sec": test_metrics["inference_time_sec"],
        "test_ms_per_sample": test_metrics["inference_ms_per_sample"],
    }
    pd.DataFrame([test_summary_row]).to_csv(ARTIFACTS_DIR / "best_model_test_metrics.csv", index=False)

    # Save top misclassified test samples per error pair (diagnostics)
    err_samples: List[Dict[str, Any]] = []
    for i, (yt, yp) in enumerate(zip(y_test, test_preds)):
        if yt != yp:
            conf = float(test_probs[i][yp]) if test_probs is not None else None
            err_samples.append({
                "sample_id": test_df.iloc[i]["sample_id"],
                "source_dataset": test_df.iloc[i]["source_dataset"],
                "true_label": ID_TO_LABEL[int(yt)],
                "pred_label": ID_TO_LABEL[int(yp)],
                "pred_confidence": round(conf, 4) if conf is not None else None,
                "clean_text": test_df.iloc[i]["clean_text"][:220],
            })
    err_df = pd.DataFrame(err_samples)
    if not err_df.empty and "pred_confidence" in err_df.columns:
        err_df = err_df.sort_values("pred_confidence", ascending=False, na_position="last")
    err_df.head(50).to_csv(ARTIFACTS_DIR / "test_top_error_examples.csv", index=False)

    # Save metadata, label mapping, preprocessing config, dataset/license manifest
    (ARTIFACTS_DIR / "label_mapping.json").write_text(
        json.dumps({"label_to_id": LABEL_TO_ID, "id_to_label": ID_TO_LABEL}, indent=2),
        encoding="utf-8",
    )
    (ARTIFACTS_DIR / "preprocessing_config.json").write_text(
        json.dumps(
            {
                "module": "backend/ml/news_sentiment/preprocessing.py",
                "function": "clean_financial_text",
                "seed": SEED,
                "min_tokens": 3,
                "min_alpha_chars": 10,
                "max_length": 128,
                "near_dup_cosine_threshold": 0.88,
                "preserves_financial_tokens": ["$CASHTAGS", "tickers", "percentages", "currency_symbols", "negations"],
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    source_manifest = json.loads((MANIFEST_DIR / "source_manifest.json").read_text(encoding="utf-8"))
    prep_report = json.loads((PROCESSED_DIR / "preprocessing_report.json").read_text(encoding="utf-8"))

    model_cfg = {
        "model_id": winner_id,
        "model_name": winner["model_name"],
        "model_version": MODEL_VERSION,
        "model_type": winner_obj["type"],
        "license": winner["license"],
        "seed": SEED,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "best_hyperparameters": winner["best_hyperparams"],
        "validation_metrics": winner["val_metrics"],
        "held_out_test_metrics": test_metrics,
        "held_out_test_by_source": by_source_test,
        "all_validation_benchmarks": all_val_results,
    }
    (ARTIFACTS_DIR / "model_config.json").write_text(json.dumps(model_cfg, indent=2), encoding="utf-8")
    (ARTIFACTS_DIR / "dataset_and_license_manifest.json").write_text(
        json.dumps({"source_manifest": source_manifest, "preprocessing_report": prep_report}, indent=2),
        encoding="utf-8",
    )

    # SHA256 hashes of all artifact files
    hash_rows = []
    for p in sorted(ARTIFACTS_DIR.rglob("*")):
        if p.is_file() and p.name != "artifacts_sha256_manifest.csv":
            hash_rows.append({
                "artifact_path": str(p.relative_to(BASE_DIR)),
                "size_bytes": p.stat().st_size,
                "sha256": _sha256_file(p),
            })
    pd.DataFrame(hash_rows).to_csv(ARTIFACTS_DIR / "artifacts_sha256_manifest.csv", index=False)

    print("\n=== HELD-OUT TEST EVALUATION SUMMARY ===")
    print(f"Champion:         {winner['model_name']} ({MODEL_VERSION})")
    print(f"Test Accuracy:    {test_metrics['accuracy']:.4f}")
    print(f"Test Macro F1:    {test_metrics['macro_f1']:.4f}")
    print(f"Test Weighted F1: {test_metrics['weighted_f1']:.4f}")
    print(f"Test Inf Time:    {test_metrics['inference_time_sec']:.3f}s ({test_metrics['inference_ms_per_sample']:.3f} ms/sample)")
    print("By Source (Test):", by_source_test)
    return model_cfg


if __name__ == "__main__":
    run_benchmark()
