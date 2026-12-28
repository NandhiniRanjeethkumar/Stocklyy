"""
macro_alignment.py
==================
Point-in-time macroeconomic data alignment (zero backward fill, release-date guarded)
and horizon-aware chronological walk-forward fold splitting with target purging.
"""

from __future__ import annotations

from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

from .config import MAX_ALLOWED_DEV_DATE, WF_FOLDS


def align_macro_point_in_time(
    panel_df: pd.DataFrame,
    macro_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Merge macro series (`Date`, `rbi_repo_rate`, `rbi_bank_rate`,
    `gsec_weighted_avg_yield_pct`, `inr_usd_rate`, etc.) strictly using
    `merge_asof(..., direction='backward')` so policy/yield changes take effect
    ONLY on or after their causal availability date. Never uses `bfill` or future releases.
    """
    out = panel_df.copy()
    out["Date"] = pd.to_datetime(out["Date"])

    if macro_df is None or macro_df.empty:
        for col in ("rbi_repo_rate", "gsec_weighted_avg_yield_pct", "inr_usd_rate"):
            out[col] = np.nan
        return out, {"macro_aligned": False, "reason": "empty_macro_df"}

    m = macro_df.copy()
    m["Date"] = pd.to_datetime(m["Date"])
    m = m[m["Date"] <= pd.Timestamp(MAX_ALLOWED_DEV_DATE)].sort_values("Date").drop_duplicates("Date")

    # Sort panel by Date temporarily for pd.merge_asof, then restore (Symbol, Date) order
    out_sorted = out.sort_values("Date").reset_index(drop=True)
    merged = pd.merge_asof(
        out_sorted,
        m,
        on="Date",
        direction="backward",
    )
    merged = merged.sort_values(["Symbol", "Date"]).reset_index(drop=True)

    coverage = {}
    for col in [c for c in m.columns if c != "Date"]:
        if col in merged.columns:
            coverage[col] = round(float(merged[col].notna().mean() * 100.0), 2)

    return merged, {"macro_aligned": True, "coverage_pct": coverage}


def build_purged_walk_forward_splits(
    targets_df: pd.DataFrame,
    horizon: int,
    folds: List[Dict[str, str]] = WF_FOLDS,
) -> List[Dict[str, Any]]:
    """
    Create expanding chronological walk-forward split metadata ensuring:
      - Origin `Date >= train_start` and `< val_start`
      - `target_date_h{h} < val_start` (strict purge removing overlapping future labels!)
      - Validation dates inside `[val_start, val_end]` with `target_date_h{h} <= MAX_ALLOWED_DEV_DATE`
    """
    tcol = f"target_date_h{horizon}"
    tval = f"target_cum_logret_h{horizon}"
    df = targets_df.copy()
    df["Date_str"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")

    valid_mask = df[tcol].notna() & df[tval].notna()
    df_valid = df.loc[valid_mask].copy()
    df_valid["tdate_str"] = df_valid[tcol].astype(str)

    summary_rows: List[Dict[str, Any]] = []
    for f in folds:
        pre_purge_train = df_valid[
            (df_valid["Date_str"] >= f["train_start"])
            & (df_valid["Date_str"] < f["val_start"])
        ]
        purged_train = pre_purge_train[pre_purge_train["tdate_str"] < f["val_start"]]
        val = df_valid[
            (df_valid["Date_str"] >= f["val_start"])
            & (df_valid["Date_str"] <= f["val_end"])
            & (df_valid["tdate_str"] <= MAX_ALLOWED_DEV_DATE)
        ]

        # Strict assertions preventing any future label overlap across boundary
        if not purged_train.empty:
            assert purged_train["tdate_str"].max() < f["val_start"], (
                f"Purge violation in {f['fold']} h={horizon}"
            )
        if not val.empty:
            assert val["tdate_str"].max() <= MAX_ALLOWED_DEV_DATE, (
                f"Dev cutoff violation in {f['fold']} h={horizon}"
            )

        summary_rows.append(
            {
                "horizon_sessions": horizon,
                "fold": f["fold"],
                "train_start": f["train_start"],
                "pre_purge_train_rows": int(len(pre_purge_train)),
                "purged_train_rows": int(len(purged_train)),
                "purged_overlap_rows": int(len(pre_purge_train) - len(purged_train)),
                "purged_train_max_origin_date": (
                    str(purged_train["Date_str"].max()) if not purged_train.empty else ""
                ),
                "purged_train_max_target_date": (
                    str(purged_train["tdate_str"].max()) if not purged_train.empty else ""
                ),
                "val_start": f["val_start"],
                "val_end": f["val_end"],
                "val_rows": int(len(val)),
                "val_min_origin_date": str(val["Date_str"].min()) if not val.empty else "",
                "val_max_target_date": str(val["tdate_str"].max()) if not val.empty else "",
            }
        )
    return summary_rows
