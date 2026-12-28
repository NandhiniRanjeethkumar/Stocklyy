"""
manifests_and_quality.py
========================
Generate source/licensing manifests, raw & processed SHA256 manifests,
dataset quality reports, feature/target summary CSVs, and chronological
purged walk-forward fold definitions under `backend/ml/risk_agent/`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .config import MANIFESTS_DIR, MAX_ALLOWED_DEV_DATE, RANDOM_SEED, REPORTS_DIR
from .supplemental_acquisition import sha256_file


def summarize_dataframe_quality(
    df: pd.DataFrame,
    dataset_name: str,
    date_col: str = "Date",
    key_cols: List[str] | None = None,
) -> Dict[str, Any]:
    """Compute exact row/column/date/duplicate/missingness audit statistics."""
    dup_count = int(df.duplicated(subset=key_cols).sum()) if key_cols else int(df.duplicated().sum())
    if date_col in df.columns and not df.empty:
        dt_series = pd.to_datetime(df[date_col], errors="coerce").dropna()
        dmin = dt_series.min().strftime("%Y-%m-%d") if not dt_series.empty else "N/A"
        dmax = dt_series.max().strftime("%Y-%m-%d") if not dt_series.empty else "N/A"
    else:
        dmin, dmax = "N/A", "N/A"

    return {
        "dataset": dataset_name,
        "rows": int(len(df)),
        "columns": int(len(df.columns)),
        "min_date": dmin,
        "max_date": dmax,
        "duplicate_key_rows": dup_count,
        "total_missing_cells": int(df.isna().sum().sum()),
        "pct_missing_cells": round(
            float(df.isna().sum().sum() / max(len(df) * max(len(df.columns), 1), 1) * 100.0),
            4,
        ),
        "unique_symbols": int(df["Symbol"].nunique()) if "Symbol" in df.columns else 0,
    }


def summarize_numeric_columns(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    """Compute non-null counts, missing rates, means, stds, and key quantiles."""
    rows: List[Dict[str, Any]] = []
    n_total = max(len(df), 1)
    for col in columns:
        if col not in df.columns:
            continue
        s = pd.to_numeric(df[col], errors="coerce")
        valid = s.dropna()
        n_valid = int(len(valid))
        rows.append(
            {
                "column": col,
                "total_rows": int(len(df)),
                "non_null_count": n_valid,
                "missing_count": int(len(df) - n_valid),
                "missing_pct": round(float((len(df) - n_valid) / n_total * 100.0), 3),
                "mean": round(float(valid.mean()), 6) if n_valid > 0 else None,
                "std": round(float(valid.std()), 6) if n_valid > 1 else None,
                "p05": round(float(valid.quantile(0.05)), 6) if n_valid > 0 else None,
                "median": round(float(valid.median()), 6) if n_valid > 0 else None,
                "p95": round(float(valid.quantile(0.95)), 6) if n_valid > 0 else None,
            }
        )
    return pd.DataFrame(rows)


def write_all_manifests_and_reports(
    *,
    source_records: List[Dict[str, Any]],
    raw_paths: Dict[str, Path],
    processed_paths: Dict[str, Path],
    quality_rows: List[Dict[str, Any]],
    feature_summary_df: pd.DataFrame,
    target_summary_df: pd.DataFrame,
    fold_rows: List[Dict[str, Any]],
    manifests_dir: Path = MANIFESTS_DIR,
    reports_dir: Path = REPORTS_DIR,
) -> Dict[str, Path]:
    """Persist all reproducible audit manifests and CSV reports cleanly."""
    manifests_dir.mkdir(parents=True, exist_ok=True)
    reports_dir.mkdir(parents=True, exist_ok=True)

    source_manifest_path = manifests_dir / "source_and_license_manifest.json"
    raw_sha_path = manifests_dir / "raw_sha256_manifest.csv"
    proc_sha_path = manifests_dir / "processed_sha256_manifest.csv"
    quality_path = reports_dir / "dataset_quality_report.csv"
    feat_summary_path = reports_dir / "risk_features_summary.csv"
    targ_summary_path = reports_dir / "risk_targets_summary.csv"
    folds_path = reports_dir / "chronological_fold_definitions.csv"

    manifest_doc = {
        "task": "Task 15.2 — Risk Analysis Agent Dataset Acquisition & Causal Preprocessing",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "random_seed": RANDOM_SEED,
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "test_and_purge2_accessed": False,
        "fred_api_used_for_ml": False,
        "sources": source_records,
    }
    source_manifest_path.write_text(json.dumps(manifest_doc, indent=2), encoding="utf-8")

    raw_rows = [
        {
            "artifact_id": k,
            "path": str(p),
            "size_bytes": int(p.stat().st_size),
            "sha256": sha256_file(p),
        }
        for k, p in sorted(raw_paths.items())
        if p.exists()
    ]
    pd.DataFrame(raw_rows).to_csv(raw_sha_path, index=False)

    proc_rows = [
        {
            "artifact_id": k,
            "path": str(p),
            "size_bytes": int(p.stat().st_size),
            "sha256": sha256_file(p),
        }
        for k, p in sorted(processed_paths.items())
        if p.exists()
    ]
    pd.DataFrame(proc_rows).to_csv(proc_sha_path, index=False)

    pd.DataFrame(quality_rows).to_csv(quality_path, index=False)
    feature_summary_df.to_csv(feat_summary_path, index=False)
    target_summary_df.to_csv(targ_summary_path, index=False)
    pd.DataFrame(fold_rows).to_csv(folds_path, index=False)

    return {
        "source_manifest": source_manifest_path,
        "raw_sha256_manifest": raw_sha_path,
        "processed_sha256_manifest": proc_sha_path,
        "dataset_quality_report": quality_path,
        "risk_features_summary": feat_summary_path,
        "risk_targets_summary": targ_summary_path,
        "chronological_fold_definitions": folds_path,
    }
