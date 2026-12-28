"""
inference.py
============
Task 13.3 / 13.5 — Read-Only Inference Engine for the Saved Task 13.2 FinBERT Model

Strict Guarantees:
  - Never retrains, fine-tunes, or mutates exported Task 13.2 model weights.
  - Verifies SHA256 integrity of `model.safetensors`, `config.json`, `tokenizer.json`,
    `tokenizer_config.json`, `label_mapping.json`, `model_config.json`, and
    `preprocessing_config.json` against `artifacts_sha256_manifest.csv` prior to loading.
  - Applies the exact `clean_financial_text` preprocessing used during training while
    preserving original input text in downstream traceability metadata.
  - On macOS (`darwin`), isolates PyTorch (`torch/lib/libomp.dylib`) inside a dedicated
    persistent subprocess worker (`--worker`) so `lib_lightgbm.dylib` (`/opt/homebrew/opt/libomp`)
    and `sklearn` (`sklearn/.dylibs/libomp.dylib`) never collide in the same process.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional, Sequence

import pandas as pd

try:
    from backend.ml.news_sentiment.preprocessing import (
        ID_TO_LABEL,
        clean_financial_text,
    )
except ImportError:
    from ml.news_sentiment.preprocessing import (
        ID_TO_LABEL,
        clean_financial_text,
    )


BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
BEST_MODEL_DIR = ARTIFACTS_DIR / "best_model"
SHA256_MANIFEST_PATH = ARTIFACTS_DIR / "artifacts_sha256_manifest.csv"
MODEL_CONFIG_PATH = ARTIFACTS_DIR / "model_config.json"
LABEL_MAPPING_PATH = ARTIFACTS_DIR / "label_mapping.json"

MAX_SEQ_LENGTH = 128
REQUIRED_ARTIFACT_FILES = (
    "artifacts/best_model/config.json",
    "artifacts/best_model/model.safetensors",
    "artifacts/best_model/tokenizer.json",
    "artifacts/best_model/tokenizer_config.json",
    "artifacts/label_mapping.json",
    "artifacts/model_config.json",
    "artifacts/preprocessing_config.json",
)


class FinBERTIntegrityError(RuntimeError):
    """Raised when saved Task 13.2 FinBERT artifacts are missing or fail SHA256 verification."""


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


class _FinBERTSubprocessWorker:
    """
    Thread-safe persistent worker process isolating PyTorch OpenMP runtime on macOS ARM64
    from LightGBM / scikit-learn OpenMP runtimes in the FastAPI server process.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen[str]] = None
        atexit.register(self.shutdown)

    def _start_unlocked(self) -> None:
        backend_root = str(BASE_DIR.parents[1])
        env = os.environ.copy()
        env["STOCKLY_FINBERT_INPROCESS"] = "1"
        env["PYTHONPATH"] = (
            f"{backend_root}{os.pathsep}{env['PYTHONPATH']}"
            if env.get("PYTHONPATH")
            else backend_root
        )
        env.setdefault("OMP_NUM_THREADS", "1")
        env.setdefault("OPENBLAS_NUM_THREADS", "1")
        env.setdefault("MKL_NUM_THREADS", "1")
        env.setdefault("TOKENIZERS_PARALLELISM", "false")
        env.setdefault("PYTHONUNBUFFERED", "1")
        self._proc = subprocess.Popen(
            [sys.executable, "-m", "ml.news_sentiment.inference", "--worker"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            cwd=backend_root,
            env=env,
        )

    def _close_proc_pipes(self, proc: subprocess.Popen[str]) -> None:
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            if stream is not None:
                try:
                    stream.close()
                except Exception:
                    pass

    def shutdown(self) -> None:
        with self._lock:
            if self._proc is not None:
                proc = self._proc
                try:
                    if proc.stdin and not proc.stdin.closed:
                        proc.stdin.write(json.dumps({"cmd": "quit"}) + "\n")
                        proc.stdin.flush()
                    self._close_proc_pipes(proc)
                    proc.wait(timeout=2.0)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
                    self._close_proc_pipes(proc)
                finally:
                    self._proc = None

    def request(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            for attempt in range(2):
                if self._proc is None or self._proc.poll() is not None:
                    self._start_unlocked()
                assert self._proc is not None and self._proc.stdin is not None and self._proc.stdout is not None
                try:
                    self._proc.stdin.write(json.dumps(payload) + "\n")
                    self._proc.stdin.flush()
                    line = self._proc.stdout.readline()
                    if not line:
                        err_tail = (self._proc.stderr.read() if self._proc.stderr else "").strip()
                        raise RuntimeError(f"FinBERT worker closed pipe unexpectedly. {err_tail}".strip())
                    resp = json.loads(line)
                    if not resp.get("ok"):
                        if resp.get("error_type") == "FinBERTIntegrityError":
                            raise FinBERTIntegrityError(resp.get("error", "Integrity failure"))
                        raise RuntimeError(resp.get("error", "FinBERT worker error"))
                    return resp
                except (BrokenPipeError, RuntimeError):
                    if self._proc is not None:
                        proc = self._proc
                        try:
                            proc.kill()
                        except Exception:
                            pass
                        self._close_proc_pipes(proc)
                        self._proc = None
                    if attempt == 1:
                        raise
            raise RuntimeError("FinBERT worker failed after retry.")


_ISOLATED_WORKER = _FinBERTSubprocessWorker()


def _should_use_isolated_worker() -> bool:
    if os.getenv("STOCKLY_FINBERT_INPROCESS", "").strip() == "1":
        return False
    return sys.platform == "darwin"


class FinBERTSentimentPredictor:
    """Thread-safe singleton inference wrapper around Task 13.2 FinBERT (`news-sentiment-v1.0`)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._loaded = False
        self._tokenizer: Any = None
        self._model: Any = None
        self._device: Any = None
        self._id_to_label: Dict[int, str] = dict(ID_TO_LABEL)
        self._model_metadata: Dict[str, Any] = {}

    def verify_artifacts_sha256(self) -> Dict[str, str]:
        """Verify SHA256 digests of all core model, tokenizer, and label files against manifest."""
        if not SHA256_MANIFEST_PATH.exists():
            raise FinBERTIntegrityError(f"Missing SHA256 manifest at {SHA256_MANIFEST_PATH}.")

        manifest_df = pd.read_csv(SHA256_MANIFEST_PATH)
        expected_map = {
            str(row.artifact_path): str(row.sha256)
            for row in manifest_df.itertuples(index=False)
        }

        verified: Dict[str, str] = {}
        for rel in REQUIRED_ARTIFACT_FILES:
            expected_hash = expected_map.get(rel)
            if not expected_hash:
                raise FinBERTIntegrityError(f"Artifact '{rel}' missing from SHA256 manifest.")
            target = BASE_DIR / rel
            if not target.exists():
                raise FinBERTIntegrityError(f"Missing required artifact file: {target}")
            actual_hash = _sha256_file(target)
            if actual_hash != expected_hash:
                raise FinBERTIntegrityError(
                    f"SHA256 checksum mismatch for '{rel}': expected {expected_hash}, got {actual_hash}."
                )
            verified[rel] = actual_hash
        return verified

    def ensure_loaded(self) -> None:
        if self._loaded:
            return
        with self._lock:
            if self._loaded:
                return
            verified_hashes = self.verify_artifacts_sha256()

            if _should_use_isolated_worker():
                resp = _ISOLATED_WORKER.request({"cmd": "meta"})
                self._model_metadata = dict(resp["metadata"])
                self._loaded = True
                return

            if LABEL_MAPPING_PATH.exists():
                lm = json.loads(LABEL_MAPPING_PATH.read_text(encoding="utf-8"))
                self._id_to_label = {int(k): str(v) for k, v in lm.get("id_to_label", {}).items()}

            model_cfg = {}
            if MODEL_CONFIG_PATH.exists():
                model_cfg = json.loads(MODEL_CONFIG_PATH.read_text(encoding="utf-8"))

            import torch  # noqa: PLC0415
            from transformers import BertForSequenceClassification, BertTokenizer  # noqa: PLC0415

            try:
                torch.set_num_threads(1)
            except Exception:
                pass
            try:
                torch.set_num_interop_threads(1)
            except RuntimeError:
                pass

            device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
            tokenizer = BertTokenizer.from_pretrained(BEST_MODEL_DIR, do_lower_case=True)
            model = BertForSequenceClassification.from_pretrained(BEST_MODEL_DIR)
            model.to(device)
            model.eval()

            self._tokenizer = tokenizer
            self._model = model
            self._device = device
            self._model_metadata = {
                "model_id": model_cfg.get("model_id", "finbert_pretrain_ft"),
                "model_name": model_cfg.get("model_name", "FinBERT (yiyanghkust/finbert-pretrain) Fine-Tuned"),
                "model_version": model_cfg.get("model_version", "news-sentiment-v1.0"),
                "license": model_cfg.get("license", "Apache-2.0"),
                "device": str(device),
                "sha256_verified": True,
                "num_verified_files": len(verified_hashes),
                "verified_model_sha256": verified_hashes.get("artifacts/best_model/model.safetensors"),
            }
            self._loaded = True

    def get_model_metadata(self) -> Dict[str, Any]:
        self.ensure_loaded()
        return dict(self._model_metadata)

    def predict_batch(self, texts: Sequence[str], batch_size: int = 16) -> List[Dict[str, Any]]:
        """
        Classify a sequence of financial texts into POSITIVE / NEGATIVE / NEUTRAL
        with calibrated softmax probabilities and confidence scores.
        """
        if not texts:
            return []

        self.ensure_loaded()

        if _should_use_isolated_worker():
            resp = _ISOLATED_WORKER.request({
                "cmd": "predict",
                "texts": [str(t or "") for t in texts],
                "batch_size": int(batch_size),
            })
            return list(resp["predictions"])

        import torch  # noqa: PLC0415

        assert self._tokenizer is not None and self._model is not None and self._device is not None

        cleaned_texts = [clean_financial_text(t) or str(t or "").strip() for t in texts]
        outputs_list: List[Dict[str, Any]] = []

        with self._lock:
            with torch.no_grad():
                for start in range(0, len(cleaned_texts), batch_size):
                    chunk = cleaned_texts[start : start + batch_size]
                    enc = self._tokenizer(
                        chunk,
                        padding=True,
                        truncation=True,
                        max_length=MAX_SEQ_LENGTH,
                        return_tensors="pt",
                    )
                    input_ids = enc["input_ids"].to(self._device)
                    attention_mask = enc["attention_mask"].to(self._device)
                    logits = self._model(input_ids=input_ids, attention_mask=attention_mask).logits
                    probs = torch.softmax(logits, dim=-1).cpu().tolist()

                    for orig_cleaned, prob_vec in zip(chunk, probs):
                        prob_map = {
                            self._id_to_label.get(i, ID_TO_LABEL[i]): round(float(p), 6)
                            for i, p in enumerate(prob_vec)
                        }
                        best_idx = max(range(len(prob_vec)), key=lambda i: prob_vec[i])
                        best_label = self._id_to_label.get(best_idx, ID_TO_LABEL[best_idx])
                        best_conf = round(float(prob_vec[best_idx]), 6)
                        polarity = round(
                            float(prob_map.get("POSITIVE", 0.0) - prob_map.get("NEGATIVE", 0.0)),
                            6,
                        )
                        outputs_list.append({
                            "label": best_label,
                            "confidence": best_conf,
                            "sentiment_score": polarity,
                            "probabilities": prob_map,
                            "cleaned_text": orig_cleaned,
                        })

        return outputs_list


_SHARED_PREDICTOR = FinBERTSentimentPredictor()


def get_finbert_predictor() -> FinBERTSentimentPredictor:
    return _SHARED_PREDICTOR


def _run_worker_loop() -> None:
    os.environ["STOCKLY_FINBERT_INPROCESS"] = "1"
    predictor = FinBERTSentimentPredictor()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            cmd = req.get("cmd")
            if cmd == "quit":
                break
            if cmd == "meta":
                sys.stdout.write(json.dumps({"ok": True, "metadata": predictor.get_model_metadata()}) + "\n")
                sys.stdout.flush()
            elif cmd == "predict":
                preds = predictor.predict_batch(
                    req.get("texts") or [],
                    batch_size=int(req.get("batch_size") or 16),
                )
                sys.stdout.write(json.dumps({"ok": True, "predictions": preds}) + "\n")
                sys.stdout.flush()
            else:
                sys.stdout.write(json.dumps({"ok": False, "error": f"Unknown cmd: {cmd}"}) + "\n")
                sys.stdout.flush()
        except FinBERTIntegrityError as exc:
            sys.stdout.write(json.dumps({"ok": False, "error_type": "FinBERTIntegrityError", "error": str(exc)}) + "\n")
            sys.stdout.flush()
        except Exception as exc:
            sys.stdout.write(json.dumps({"ok": False, "error_type": type(exc).__name__, "error": str(exc)}) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    if "--worker" in sys.argv:
        _run_worker_loop()
