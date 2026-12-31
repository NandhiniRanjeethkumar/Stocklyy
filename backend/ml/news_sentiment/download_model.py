
"""Download the verified Stockly FinBERT artifacts from Hugging Face."""

import csv
import hashlib
import os
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download


BASE_DIR = Path(__file__).resolve().parent
ARTIFACTS_DIR = BASE_DIR / "artifacts"
MANIFEST_PATH = ARTIFACTS_DIR / "artifacts_sha256_manifest.csv"

REPO_ID = "nandhiniranjeeth/stockly-finbert"

REQUIRED_FILES = (
    "artifacts/best_model/config.json",
    "artifacts/best_model/model.safetensors",
    "artifacts/best_model/tokenizer.json",
    "artifacts/best_model/tokenizer_config.json",
    "artifacts/label_mapping.json",
    "artifacts/model_config.json",
    "artifacts/preprocessing_config.json",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()

    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            digest.update(chunk)

    return digest.hexdigest()


def expected_hashes() -> dict[str, str]:
    if not MANIFEST_PATH.is_file():
        raise RuntimeError(f"FinBERT checksum manifest not found: {MANIFEST_PATH}")

    with MANIFEST_PATH.open("r", encoding="utf-8", newline="") as file:
        rows = csv.DictReader(file)
        hashes = {
            row["artifact_path"]: row["sha256"]
            for row in rows
        }

    missing = [name for name in REQUIRED_FILES if name not in hashes]

    if missing:
        raise RuntimeError(f"Missing files in checksum manifest: {missing}")

    return hashes


def download_finbert_model() -> None:
    hashes = expected_hashes()

    # First check whether the existing local model is already valid.
    all_valid = all(
        (BASE_DIR / name).is_file()
        and sha256_file(BASE_DIR / name) == hashes[name]
        for name in REQUIRED_FILES
    )

    if all_valid:
        print("STOCKLY_FINBERT: Existing artifacts verified; download skipped.")
        return

    # A token is required only if files need downloading.
    token = os.getenv("HF_TOKEN")

    if not token:
        raise RuntimeError("HF_TOKEN environment variable is missing.")

    print("STOCKLY_FINBERT: Downloading model artifacts from Hugging Face...")

    temporary_files: list[tuple[Path, Path]] = []

    try:
        for relative_path in REQUIRED_FILES:
            destination = BASE_DIR / relative_path

            if (
                destination.is_file()
                and sha256_file(destination) == hashes[relative_path]
            ):
                continue

            downloaded = Path(
                hf_hub_download(
                    repo_id=REPO_ID,
                    filename=relative_path,
                    token=token,
                )
            )

            if sha256_file(downloaded) != hashes[relative_path]:
                raise RuntimeError(
                    f"SHA-256 verification failed for {relative_path}"
                )

            destination.parent.mkdir(parents=True, exist_ok=True)

            temporary = destination.with_name(destination.name + ".download")
            shutil.copy2(downloaded, temporary)
            temporary_files.append((temporary, destination))

        for temporary, destination in temporary_files:
            temporary.replace(destination)

        print("STOCKLY_FINBERT: Download and checksum verification successful.")

    finally:
        for temporary, _ in temporary_files:
            if temporary.exists():
                temporary.unlink()


if __name__ == "__main__":
    download_finbert_model()
