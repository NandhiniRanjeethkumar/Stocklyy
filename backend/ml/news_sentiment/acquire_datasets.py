"""
acquire_datasets.py
===================
Task 13.2 — Phase 1: License-Gated Raw Financial Sentiment Dataset Acquisition

Downloads ONLY datasets whose actual upstream and repository licenses are
verified permissive and compatible with commercial/production research use,
preserving raw files untouched and recording pinned Hugging Face commit SHAs,
download UTC timestamps, byte sizes, SHA256 hashes, and exclusion records for
non-commercial / unlicensed sources (e.g., FinGPT bundled FPB CC BY-NC-SA 3.0).
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import requests


BASE_DIR = Path(__file__).resolve().parent
RAW_DIR = BASE_DIR / "data" / "raw"
MANIFEST_DIR = BASE_DIR / "manifests"


APPROVED_SOURCES: List[Dict[str, Any]] = [
    {
        "dataset_id": "zeroshot/twitter-financial-news-sentiment",
        "short_name": "zeroshot_tfns",
        "hf_revision": "ccbe24de388e287beb92dd393a335c376b350ac3",
        "declared_license": "MIT",
        "commercial_permitted": True,
        "provenance": "Original annotated financial tweet & market headline corpus (TFNS v1.0.0)",
        "files": [
            "README.md",
            "sent_dataset_meta.txt",
            "sent_train.csv",
            "sent_valid.csv",
        ],
    },
    {
        "dataset_id": "TimKoornstra/financial-tweets-sentiment",
        "short_name": "timkoornstra_tweets",
        "hf_revision": "bba602698fd6f18226f6404fd8fb637ef67fa1eb",
        "declared_license": "MIT",
        "commercial_permitted": True,
        "provenance": "Curated English financial market tweets (deduplicated against TFNS downstream)",
        "files": [
            "README.md",
            "data/train-00000-of-00001.parquet",
        ],
    },
    {
        "dataset_id": "Jean-Baptiste/financial_news_sentiment",
        "short_name": "jb_financial_news",
        "hf_revision": "547fa98342d2c80734a1c841dbf3de2cfcaaab95",
        "declared_license": "MIT",
        "commercial_permitted": True,
        "provenance": "Manually validated sentiment on ~1,779 formal Canadian corporate news articles",
        "files": [
            "README.md",
            "data/train-00000-of-00001-f6c9e78174b9882e.parquet",
            "data/test-00000-of-00001-f8c02546a74f96bb.parquet",
        ],
    },
]

EXCLUDED_SOURCES: List[Dict[str, Any]] = [
    {
        "dataset_id": "FinGPT/fingpt-sentiment-train",
        "hf_revision": "a2701f2155c1371ba38b92a2c41e8b0c0fca7614",
        "declared_license": "None on HF dataset card (MIT on code repo only); bundles mixed upstream sources",
        "commercial_permitted": False,
        "reason_excluded": (
            "Per AI4Finance-Foundation/FinGPT making_data.ipynb, includes takala/financial_phrasebank "
            "(21,804 repeated rows under CC BY-NC-SA 3.0 Non-Commercial), pauri32/fiqa-2018 (19,698 repeated "
            "rows, unspecified license), and oliverwang15/news_with_gpt_instructions (16,184 rows, unspecified "
            "license / OpenAI synthetic outputs), plus 2x repeated TFNS (already acquired directly under MIT)."
        ),
    },
    {
        "dataset_id": "FinGPT/fingpt-sentiment-cls",
        "hf_revision": "5527379ef81887a5f37231de630f97d2f2b26278",
        "declared_license": "None on HF dataset card",
        "commercial_permitted": False,
        "reason_excluded": (
            "Bundles identical non-commercial FPB / unspecified FiQA & NWGI sources and collapses labels "
            "to binary negative/positive (drops NEUTRAL)."
        ),
    },
    {
        "dataset_id": "takala/financial_phrasebank",
        "hf_revision": "8d3fe0c36d5feec6b3cc5e455b0fcb4820fb9964",
        "declared_license": "CC BY-NC-SA 3.0",
        "commercial_permitted": False,
        "reason_excluded": "Non-Commercial Share-Alike license incompatible with Stockly production/commercial use.",
    },
    {
        "dataset_id": "ProsusAI/finbert",
        "hf_revision": "0bc2ac10dda6929bcb1f77ccc43c7ec5c424f031",
        "declared_license": "CC BY-NC-SA 4.0",
        "commercial_permitted": False,
        "reason_excluded": "Pretrained weights licensed CC BY-NC-SA 4.0 (Non-Commercial); replaced by Apache-2.0 yiyanghkust/finbert-pretrain.",
    },
]


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _download_hf_file(dataset_id: str, revision: str, rel_file: str, dest: Path) -> None:
    url = f"https://huggingface.co/datasets/{dataset_id}/resolve/{revision}/{rel_file}"
    dest.parent.mkdir(parents=True, exist_ok=True)
    with requests.get(url, stream=True, timeout=60, allow_redirects=True) as resp:
        resp.raise_for_status()
        with dest.open("wb") as out:
            for chunk in resp.iter_content(chunk_size=1024 * 256):
                if chunk:
                    out.write(chunk)


def run_acquisition() -> Dict[str, Any]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_DIR.mkdir(parents=True, exist_ok=True)

    acquired_records: List[Dict[str, Any]] = []
    file_hashes: List[Dict[str, Any]] = []

    for src in APPROVED_SOURCES:
        src_dir = RAW_DIR / src["short_name"]
        src_files: List[Dict[str, Any]] = []

        for rel in src["files"]:
            dest = src_dir / rel
            if not dest.exists():
                _download_hf_file(src["dataset_id"], src["hf_revision"], rel, dest)
                downloaded_new = True
            else:
                downloaded_new = False

            digest = _sha256_file(dest)
            size_bytes = dest.stat().st_size
            dl_ts = datetime.now(timezone.utc).isoformat()
            rec = {
                "dataset_id": src["dataset_id"],
                "short_name": src["short_name"],
                "hf_revision": src["hf_revision"],
                "relative_path": str(dest.relative_to(BASE_DIR)),
                "sha256": digest,
                "size_bytes": size_bytes,
                "verified_at_utc": dl_ts,
                "downloaded_in_this_run": downloaded_new,
                "license": src["declared_license"],
            }
            src_files.append(rec)
            file_hashes.append(rec)

        acquired_records.append({
            **src,
            "acquired_files": src_files,
        })

    manifest = {
        "task": "Task 13.2 — News & Sentiment Dataset Acquisition",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "approved_sources": acquired_records,
        "excluded_incompatible_sources": EXCLUDED_SOURCES,
    }

    (MANIFEST_DIR / "source_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    pd.DataFrame(file_hashes).to_csv(MANIFEST_DIR / "raw_sha256_manifest.csv", index=False)
    pd.DataFrame(EXCLUDED_SOURCES).to_csv(MANIFEST_DIR / "excluded_sources_audit.csv", index=False)
    print(f"Acquired {len(file_hashes)} raw files across {len(APPROVED_SOURCES)} MIT-licensed datasets.")
    print(f"Excluded {len(EXCLUDED_SOURCES)} incompatible/non-commercial sources cleanly.")
    return manifest


if __name__ == "__main__":
    run_acquisition()
