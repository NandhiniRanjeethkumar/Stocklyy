"""
data_loader.py
==============
Load and validate Task 12.38 approved development market datasets
(`Date <= 2022-06-24`), compute corporate-action-aware log returns,
and enforce strict quarantine against TEST and PURGE_2 partitions.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Tuple

import numpy as np
import pandas as pd

from .config import (
    MAX_ALLOWED_DEV_DATE,
    SECTOR_INDEX_MAP,
    SYMBOL_FALLBACK_SECTOR,
    TASK_12_38_DIR,
    TASK_12_38_VALIDATED_DIR,
)

BLOCKED_PARTITIONS = {"PURGE_2", "TEST", "HOLDOUT", "POST_CUTOFF"}


def assert_dev_cutoff_and_partition(df: pd.DataFrame, dataset_name: str) -> None:
    """Enforce zero access to post-cutoff dates, PURGE_2, or TEST partitions."""
    if df.empty or "Date" not in df.columns:
        return
    max_date = pd.to_datetime(df["Date"]).max().strftime("%Y-%m-%d")
    if max_date > MAX_ALLOWED_DEV_DATE:
        raise AssertionError(
            f"{dataset_name} contains post-cutoff Date={max_date} > {MAX_ALLOWED_DEV_DATE}"
        )
    if "split_partition" in df.columns:
        bad = set(df["split_partition"].dropna().astype(str).str.upper()) & BLOCKED_PARTITIONS
        if bad:
            raise AssertionError(f"{dataset_name} contains blocked partitions: {sorted(bad)}")


def resolve_sector_index_map(symbol_manifest_df: pd.DataFrame) -> Dict[str, str]:
    """Map equity symbol to its causal NSE sector index (or broad market fallback)."""
    mapping: Dict[str, str] = {}
    if not symbol_manifest_df.empty and "symbol" in symbol_manifest_df.columns:
        for _, row in symbol_manifest_df.iterrows():
            sym = str(row.get("symbol", "")).strip()
            sec = str(row.get("sector_industry", "")).strip()
            if not sym:
                continue
            mapping[sym] = SECTOR_INDEX_MAP.get(
                sec, SYMBOL_FALLBACK_SECTOR.get(sym, "^NSEI")
            )
    return mapping


def compute_corporate_action_aware_returns(
    panel_df: pd.DataFrame,
    actions_df: pd.DataFrame,
) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    """
    Sort panel by (Symbol, Date), flag duplicate or non-positive price records,
    attach corporate-action metadata (`has_dividend_event`, `has_split_event`,
    `action_factor`), and compute adjusted close-to-close log returns (`log_ret_1d`)
    and overnight gaps (`overnight_gap_1d`).
    """
    df = panel_df.copy()
    df["Date"] = pd.to_datetime(df["Date"])
    dup_count = int(df.duplicated(subset=["Symbol", "Date"]).sum())
    if dup_count > 0:
        df = df.drop_duplicates(subset=["Symbol", "Date"], keep="last")

    df = df.sort_values(["Symbol", "Date"]).reset_index(drop=True)

    invalid_price_mask = (df["Adj Close"] <= 0) | (~np.isfinite(df["Adj Close"]))
    invalid_price_count = int(invalid_price_mask.sum())
    if invalid_price_count > 0:
        df.loc[invalid_price_mask, "Adj Close"] = np.nan

    # Corporate action flags joined by (Symbol, Date) without any lookahead
    if not actions_df.empty:
        act = actions_df.copy()
        act["Date"] = pd.to_datetime(act["Date"])
        act_grp = (
            act.groupby(["Symbol", "Date"], as_index=False)
            .agg({"Dividends": "sum", "Stock Splits": "sum"})
            .rename(
                columns={
                    "Dividends": "ca_dividends_day",
                    "Stock Splits": "ca_splits_day",
                }
            )
        )
        df = df.merge(act_grp, on=["Symbol", "Date"], how="left")
    else:
        df["ca_dividends_day"] = np.nan
        df["ca_splits_day"] = np.nan

    div_vals = pd.to_numeric(df["Dividends"], errors="coerce").fillna(0.0)
    spl_vals = pd.to_numeric(df["Stock Splits"], errors="coerce").fillna(0.0)
    df["has_dividend_event"] = (div_vals > 0).astype(int)
    df["has_split_event"] = (spl_vals > 0).astype(int)

    # Strictly causal adjusted log return and overnight return
    prev_adj = df.groupby("Symbol")["Adj Close"].shift(1)
    prev_close = df.groupby("Symbol")["Close"].shift(1)

    valid_adj = (df["Adj Close"] > 0) & (prev_adj > 0)
    df["log_ret_1d"] = np.where(valid_adj, np.log(df["Adj Close"] / prev_adj), np.nan)
    df["simple_ret_1d"] = np.where(valid_adj, (df["Adj Close"] / prev_adj) - 1.0, np.nan)

    # Compute overnight gap using nominal Open / prev_Close only when no split occurred on date t
    valid_gap = (df["Open"] > 0) & (prev_close > 0) & (df["has_split_event"] == 0)
    df["overnight_gap_1d"] = np.where(
        valid_gap, np.log(df["Open"] / prev_close), np.nan
    )

    stats = {
        "duplicate_symbol_date_rows_dropped": dup_count,
        "invalid_nonpositive_adj_close_rows": invalid_price_count,
        "dividend_event_rows": int(df["has_dividend_event"].sum()),
        "split_event_rows": int(df["has_split_event"].sum()),
        "valid_log_ret_1d_rows": int(df["log_ret_1d"].notna().sum()),
    }
    return df, stats


def load_task12_38_dev_datasets(
    validated_dir: Path = TASK_12_38_VALIDATED_DIR,
    manifest_dir: Path = TASK_12_38_DIR,
) -> Dict[str, Any]:
    """Load all Task 12.38 validated development tables cleanly with cutoff assertions."""
    panel_path = validated_dir / "expanded_panel_dev.csv"
    indices_path = validated_dir / "expanded_indices_dev.csv"
    actions_path = validated_dir / "corporate_actions_dev.csv"
    calendar_path = validated_dir / "nse_trading_calendar_dev.csv"
    symbol_manifest_path = manifest_dir / "symbol_manifest.csv"

    panel_raw = pd.read_csv(panel_path)
    indices_raw = pd.read_csv(indices_path)
    actions_raw = pd.read_csv(actions_path)
    calendar_raw = pd.read_csv(calendar_path)
    symbol_manifest = pd.read_csv(symbol_manifest_path)

    assert_dev_cutoff_and_partition(panel_raw, "expanded_panel_dev.csv")
    assert_dev_cutoff_and_partition(indices_raw, "expanded_indices_dev.csv")
    assert_dev_cutoff_and_partition(actions_raw, "corporate_actions_dev.csv")
    assert_dev_cutoff_and_partition(calendar_raw, "nse_trading_calendar_dev.csv")

    panel_df, return_stats = compute_corporate_action_aware_returns(panel_raw, actions_raw)

    # Index log returns sorted cleanly by (Symbol, Date)
    indices_df = indices_raw.copy()
    indices_df["Date"] = pd.to_datetime(indices_df["Date"])
    indices_df = indices_df.drop_duplicates(subset=["Symbol", "Date"], keep="last")
    indices_df = indices_df.sort_values(["Symbol", "Date"]).reset_index(drop=True)
    prev_idx_adj = indices_df.groupby("Symbol")["Adj Close"].shift(1)
    valid_idx = (indices_df["Adj Close"] > 0) & (prev_idx_adj > 0)
    indices_df["log_ret_1d"] = np.where(
        valid_idx, np.log(indices_df["Adj Close"] / prev_idx_adj), np.nan
    )

    sector_map = resolve_sector_index_map(symbol_manifest)

    return {
        "panel_df": panel_df,
        "indices_df": indices_df,
        "actions_df": actions_raw,
        "calendar_df": calendar_raw,
        "symbol_manifest_df": symbol_manifest,
        "sector_map": sector_map,
        "return_stats": return_stats,
        "source_paths": {
            "expanded_panel_dev": panel_path,
            "expanded_indices_dev": indices_path,
            "corporate_actions_dev": actions_path,
            "nse_trading_calendar_dev": calendar_path,
            "symbol_manifest": symbol_manifest_path,
        },
    }
