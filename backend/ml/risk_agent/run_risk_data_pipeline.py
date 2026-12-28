"""
run_risk_data_pipeline.py
=========================
Reproducible Task 15.2 entry point executing:
  1. Reuse & validation of Task 12.38 development market datasets (Date <= 2022-06-24).
  2. Supplemental dataset verification/acquisition (RBI DBIE Handbook workbooks,
     Mendeley Default CC BY 4.0, IBBI Insolvency Annex, US Market Research check;
     zero FRED ML ingestion).
  3. Deterministic historical risk feature engineering (no lookahead, NaN preserved).
  4. Point-in-time RBI macro alignment (no bfill).
  5. Leakage-safe 5-session & 21-session forward downside-risk target generation.
  6. Expanding purged walk-forward fold generation, SHA256 manifests, and CSV quality reports.
"""

from __future__ import annotations

from pathlib import Path
import sys
from typing import Any, Dict, List

import numpy as np
import pandas as pd

RISK_DIR = Path(__file__).resolve().parent
BACKEND_DIR = RISK_DIR.parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.risk_agent.config import (  # noqa: E402
    HORIZONS,
    MAX_ALLOWED_DEV_DATE,
    PROCESSED_DATA_DIR,
    RANDOM_SEED,
)
from ml.risk_agent.data_loader import load_task12_38_dev_datasets  # noqa: E402
from ml.risk_agent.historical_risk_features import (  # noqa: E402
    HISTORICAL_RISK_FEATURE_COLUMNS,
    compute_historical_risk_features,
)
from ml.risk_agent.macro_alignment import (  # noqa: E402
    align_macro_point_in_time,
    build_purged_walk_forward_splits,
)
from ml.risk_agent.manifests_and_quality import (  # noqa: E402
    summarize_dataframe_quality,
    summarize_numeric_columns,
    write_all_manifests_and_reports,
)
from ml.risk_agent.supplemental_acquisition import (  # noqa: E402
    acquire_and_process_ibbi,
    acquire_and_process_mendeley,
    acquire_and_process_rbi_dbie,
    acquire_and_process_us_market_research,
)
from ml.risk_agent.target_builder import build_forward_risk_targets  # noqa: E402


def run_pipeline() -> Dict[str, Any]:
    np.random.seed(RANDOM_SEED)
    PROCESSED_DATA_DIR.mkdir(parents=True, exist_ok=True)

    print("=" * 72)
    print("TASK 15.2 — RISK ANALYSIS AGENT DATA ACQUISITION & CAUSAL PREPROCESSING")
    print("=" * 72)

    # 1. Load Task 12.38 approved dev datasets (<= 2022-06-24)
    t38 = load_task12_38_dev_datasets()
    panel_df = t38["panel_df"]
    indices_df = t38["indices_df"]
    sector_map = t38["sector_map"]
    print(
        f"[1/6] Loaded Task 12.38 NSE dev panel: {len(panel_df)} rows, "
        f"{panel_df['Symbol'].nunique()} symbols, max_date={panel_df['Date'].max().strftime('%Y-%m-%d')}"
    )

    # 2. Supplemental verification & acquisition
    rbi_info = acquire_and_process_rbi_dbie()
    mendeley_info = acquire_and_process_mendeley()
    ibbi_info = acquire_and_process_ibbi()
    us_info = acquire_and_process_us_market_research()
    print(
        f"[2/6] Supplemental status: RBI_DBIE={rbi_info['status']}, "
        f"Mendeley={mendeley_info['status']}, IBBI={ibbi_info['status']}, US_Research={us_info['status']}"
    )

    # 3. Historical deterministic risk features (strictly <= t)
    feat_df = compute_historical_risk_features(panel_df, indices_df, sector_map)

    # 4. Point-in-time RBI macro alignment (zero bfill)
    macro_cols: List[str] = []
    if rbi_info.get("status") in ("AVAILABLE", "PARTIAL") and "processed_path" in rbi_info:
        macro_df = pd.read_csv(rbi_info["processed_path"])
        macro_cols = [c for c in macro_df.columns if c != "Date"]
    else:
        macro_df = pd.DataFrame()
    feat_df, macro_align_stats = align_macro_point_in_time(feat_df, macro_df)
    feat_df["Date"] = pd.to_datetime(feat_df["Date"]).dt.strftime("%Y-%m-%d")
    assert feat_df["Date"].max() <= MAX_ALLOWED_DEV_DATE
    print(f"[3/6] Engineered causal historical risk features + RBI macro: shape={feat_df.shape}")

    # 5. Forward targets for h in {5, 21} (isolated output table)
    targets_df = build_forward_risk_targets(feat_df, horizons=HORIZONS)
    assert targets_df["Date"].max() <= MAX_ALLOWED_DEV_DATE
    print(f"[4/6] Built leakage-safe forward risk targets: shape={targets_df.shape}")

    # Save canonical processed risk datasets
    features_out_path = PROCESSED_DATA_DIR / "nse_risk_features_dev.csv"
    targets_out_path = PROCESSED_DATA_DIR / "nse_risk_targets_dev.csv"
    feat_df.to_csv(features_out_path, index=False)
    targets_df.to_csv(targets_out_path, index=False)

    # 6. Chronological purged walk-forward fold summary
    fold_rows: List[Dict[str, Any]] = []
    for h in HORIZONS:
        fold_rows.extend(build_purged_walk_forward_splits(targets_df, horizon=h))
    print(f"[5/6] Validated {len(fold_rows)} purged walk-forward splits (seed={RANDOM_SEED}).")

    # 7. Dataset quality & summary statistics
    all_feature_cols = HISTORICAL_RISK_FEATURE_COLUMNS + macro_cols
    target_cols = [
        c
        for h in HORIZONS
        for c in (
            f"target_cum_logret_h{h}",
            f"target_rv_ann_h{h}",
            f"target_max_drawdown_h{h}",
            f"target_downside_breach_2sigma_h{h}",
            f"target_loss_ge_5pct_h{h}",
            f"target_loss_ge_10pct_h{h}",
            f"target_dd_ge_10pct_h{h}",
        )
    ]

    feat_summary_df = summarize_numeric_columns(feat_df, all_feature_cols)
    target_summary_df = summarize_numeric_columns(targets_df, target_cols)

    quality_rows = [
        summarize_dataframe_quality(panel_df, "task12_38_expanded_panel_dev", key_cols=["Symbol", "Date"]),
        summarize_dataframe_quality(indices_df, "task12_38_expanded_indices_dev", key_cols=["Symbol", "Date"]),
        summarize_dataframe_quality(feat_df, "nse_risk_features_dev", key_cols=["Symbol", "Date"]),
        summarize_dataframe_quality(targets_df, "nse_risk_targets_dev", key_cols=["Symbol", "Date"]),
    ]

    if "processed_path" in rbi_info and Path(rbi_info["processed_path"]).exists():
        rdf = pd.read_csv(rbi_info["processed_path"])
        quality_rows.append(summarize_dataframe_quality(rdf, "rbi_macro_dev", key_cols=["Date"]))
    if mendeley_info.get("status") == "AVAILABLE":
        mdf = pd.read_csv(mendeley_info["processed_path"])
        quality_rows.append(summarize_dataframe_quality(mdf, "mendeley_corporate_default_cleaned"))
    if ibbi_info.get("status") == "AVAILABLE":
        idf = pd.read_csv(ibbi_info["processed_path"])
        quality_rows.append(summarize_dataframe_quality(idf, "ibbi_insolvency_dev", date_col="event_date"))
    if us_info.get("status") == "AVAILABLE":
        udf = pd.read_csv(us_info["processed_path"])
        quality_rows.append(summarize_dataframe_quality(udf, "us_market_risk_dev", key_cols=["Symbol", "Date"]))

    source_records = [
        {
            "dataset_id": "task12_38_nse_dev_panel",
            "title": "Task 12.38 Validated NSE Expanded Equity, Index & Corporate-Action Dev Datasets",
            "source_url": "Local Task 12.38 validated/ (Yahoo Finance + nsearchives.nseindia.com calendar)",
            "status": "AVAILABLE",
            "license": "Research-only (Yahoo Finance personal/non-commercial research + NSE public archival calendar verification; NOT approved for commercial SaaS redistribution)",
            "commercial_permitted": False,
            "date_range": "2010-01-04 .. 2022-06-24",
            "return_stats": t38["return_stats"],
        },
        rbi_info,
        mendeley_info,
        ibbi_info,
        us_info,
    ]

    raw_paths: Dict[str, Path] = dict(t38["source_paths"])
    for fname, fpath_str in rbi_info.get("raw_files", {}).items():
        raw_paths[fname.replace(".xlsx", "")] = Path(fpath_str)
    if "raw_path" in mendeley_info:
        raw_paths["mendeley_raw_csv"] = Path(mendeley_info["raw_path"])
    if "raw_path" in ibbi_info:
        raw_paths["ibbi_raw_xlsx"] = Path(ibbi_info["raw_path"])
    if "raw_path" in us_info:
        raw_paths["us_market_raw_csv"] = Path(us_info["raw_path"])

    processed_paths: Dict[str, Path] = {
        "nse_risk_features_dev": features_out_path,
        "nse_risk_targets_dev": targets_out_path,
    }
    if "processed_path" in rbi_info:
        processed_paths["rbi_macro_dev"] = Path(rbi_info["processed_path"])
    if "processed_path" in mendeley_info:
        processed_paths["mendeley_corporate_default_cleaned"] = Path(mendeley_info["processed_path"])
    if "processed_path" in ibbi_info:
        processed_paths["ibbi_insolvency_dev"] = Path(ibbi_info["processed_path"])
    if "processed_path" in us_info:
        processed_paths["us_market_risk_dev"] = Path(us_info["processed_path"])

    deliverables = write_all_manifests_and_reports(
        source_records=source_records,
        raw_paths=raw_paths,
        processed_paths=processed_paths,
        quality_rows=quality_rows,
        feature_summary_df=feat_summary_df,
        target_summary_df=target_summary_df,
        fold_rows=fold_rows,
    )
    print("[6/6] Wrote all manifests and reports under backend/ml/risk_agent/")
    return {
        "deliverables": {k: str(v) for k, v in deliverables.items()},
        "processed_paths": {k: str(v) for k, v in processed_paths.items()},
        "macro_align_stats": macro_align_stats,
    }


if __name__ == "__main__":
    out = run_pipeline()
    print(out)
