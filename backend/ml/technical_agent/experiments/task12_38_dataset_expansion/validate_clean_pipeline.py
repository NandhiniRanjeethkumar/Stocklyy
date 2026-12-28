"""
validate_clean_pipeline.py
==========================
Offline, reproducible cleaning, validation, NSE calendar reconciliation, and
Phase G statistical reassessment pipeline for Task 12.38.

Produces:
  - cleaned/equities/<SYM>.csv, cleaned/indices/<IDX>.csv, cleaned/removed_observations_log.csv
  - validated/expanded_panel_dev.csv, validated/expanded_indices_dev.csv,
    validated/nse_trading_calendar_dev.csv, validated/corporate_actions_dev.csv,
    validated/validated_sha256_manifest.json
  - acquisition_manifest.csv, symbol_manifest.csv, data_quality_metrics.csv,
    missing_data_report.csv, phase_g_sufficiency_stats.json
"""

from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

MAX_ALLOWED_DEV_DATE = "2022-06-24"

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.core import (  # noqa: E402
    classify_historical_trend,
    compute_macd_series,
    compute_rsi_series,
    compute_volatility_series,
)
from ml.technical_agent.experiments.task12_38_dataset_expansion.acquire_expanded_dataset import (  # noqa: E402
    HISTORICAL_EX_AND_PEERS,
    INDICES_CONFIG,
    ORIGINAL_10,
    UNAVAILABLE_OR_DELISTED_PROBES,
)

RAW_DIR = EXP_DIR / "raw"
EQ_RAW_DIR = RAW_DIR / "equities"
IDX_RAW_DIR = RAW_DIR / "indices"
NSE_DAY_DIR = RAW_DIR / "nse_archive_days"
NSE_REF_DIR = RAW_DIR / "nse_reference"

CLEAN_DIR = EXP_DIR / "cleaned"
VAL_DIR = EXP_DIR / "validated"

ACQ_LOG_PATH = RAW_DIR / "acquisition_log.json"
SHA_MANIFEST_PATH = RAW_DIR / "raw_sha256_manifest.json"
CALENDAR_AUDIT_PATH = NSE_DAY_DIR / "nse_calendar_probe_log.json"


def _sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _sha256_file(path: Path) -> str:
    return _sha256_bytes(path.read_bytes())


def _partition_label(date_str: str) -> str:
    if date_str <= "2012-12-31":
        return "PRE_DEV_HISTORY"
    if date_str <= "2013-12-31":
        return "WARMUP_2013"
    if date_str <= "2020-12-31":
        return "TRAIN"
    if date_str <= "2021-01-07":
        return "PURGE_1"
    if date_str <= MAX_ALLOWED_DEV_DATE:
        return "VAL"
    raise AssertionError(f"Unquarantined forbidden date > {MAX_ALLOWED_DEV_DATE}: {date_str}")


def _load_bhav_symbols(path: Path) -> Dict[str, float]:
    out: Dict[str, float] = {}
    if not path.exists():
        return out
    df = pd.read_csv(path)
    df.columns = [c.strip() for c in df.columns]
    if "SERIES" in df.columns:
        df = df[df["SERIES"].astype(str).str.strip() == "EQ"]
    for _, row in df.iterrows():
        sym = str(row["SYMBOL"]).strip()
        try:
            out[sym] = float(row["CLOSE"])
        except Exception:
            continue
    return out


def _load_nse_ref_symbols(fname: str) -> Dict[str, str]:
    path = NSE_REF_DIR / fname
    out: Dict[str, str] = {}
    if not path.exists():
        return out
    df = pd.read_csv(path)
    for _, row in df.iterrows():
        sym = str(row.get("Symbol", "")).strip()
        ind = str(row.get("Industry", "")).strip()
        if sym:
            out[f"{sym}.NS"] = ind
    return out


def _read_nse_day_index_map(probe_log: Dict[str, Any]) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Return {date: {index_name_upper: {open, high, low, close, volume}}} from cached NSE archive CSVs."""
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for d, info in probe_log.get("dates", {}).items():
        if d > MAX_ALLOWED_DEV_DATE or info.get("status") != "ACTIVE_NSE_SESSION":
            continue
        rf = EXP_DIR / info["raw_file"]
        if not rf.exists():
            continue
        try:
            ndf = pd.read_csv(rf)
        except Exception:
            continue
        ndf.columns = [c.strip() for c in ndf.columns]
        day_map: Dict[str, Dict[str, Any]] = {}
        for _, r in ndf.iterrows():
            nm = str(r.get("Index Name", "")).strip().upper()
            try:
                c_val = float(r.get("Closing Index Value", "nan"))
                if np.isnan(c_val) or c_val <= 0:
                    continue
                o_val = pd.to_numeric(r.get("Open Index Value"), errors="coerce")
                h_val = pd.to_numeric(r.get("High Index Value"), errors="coerce")
                l_val = pd.to_numeric(r.get("Low Index Value"), errors="coerce")
                vol_val = pd.to_numeric(r.get("Volume"), errors="coerce")
                day_map[nm] = {
                    "open": float(o_val) if pd.notna(o_val) and o_val > 0 else c_val,
                    "high": float(h_val) if pd.notna(h_val) and h_val > 0 else c_val,
                    "low": float(l_val) if pd.notna(l_val) and l_val > 0 else c_val,
                    "close": c_val,
                    "volume": float(vol_val) if pd.notna(vol_val) and vol_val >= 0 else np.nan,
                }
            except Exception:
                continue
        out[d] = day_map
    return out


def main() -> None:
    CLEAN_DIR.mkdir(parents=True, exist_ok=True)
    (CLEAN_DIR / "equities").mkdir(parents=True, exist_ok=True)
    (CLEAN_DIR / "indices").mkdir(parents=True, exist_ok=True)
    VAL_DIR.mkdir(parents=True, exist_ok=True)

    acq_log = json.loads(ACQ_LOG_PATH.read_text())
    probe_log = json.loads(CALENDAR_AUDIT_PATH.read_text()) if CALENDAR_AUDIT_PATH.exists() else {"dates": {}}
    nse_day_idx_map = _read_nse_day_index_map(probe_log)

    confirmed_holidays = {
        d for d, info in probe_log.get("dates", {}).items() if info.get("status") == "CONFIRMED_NSE_HOLIDAY_404"
    }

    nifty50_ref = _load_nse_ref_symbols("ind_nifty50list.csv")
    nifty100_ref = _load_nse_ref_symbols("ind_nifty100list.csv")
    bhav_2014 = _load_bhav_symbols(NSE_REF_DIR / "cm02JAN2014bhav.csv")
    bhav_2022 = _load_bhav_symbols(NSE_REF_DIR / "cm24JUN2022bhav.csv")

    removed_log: List[Dict[str, Any]] = []
    dq_rows: List[Dict[str, Any]] = []
    symbol_manifest_rows: List[Dict[str, Any]] = []
    cleaned_eq_frames: List[pd.DataFrame] = []
    corp_actions_frames: List[pd.DataFrame] = []

    latest_eq_runs = {
        item["symbol"]: item for run in acq_log.get("runs", []) for item in run.get("equities", [])
    }

    # --- Phase D: Clean all equity CSVs ---
    all_raw_eq = {p.stem.replace("_NS", ".NS"): p for p in sorted(EQ_RAW_DIR.glob("*.csv")) if ".conflict_" not in p.name}
    attempted_symbols = sorted(set(latest_eq_runs.keys()) | set(all_raw_eq.keys()))

    for sym in attempted_symbols:
        run_info = latest_eq_runs.get(sym, {})
        in_n50 = sym in nifty50_ref
        in_n100 = sym in nifty100_ref
        base_code = sym.replace(".NS", "")
        in_bhav_2014 = base_code in bhav_2014
        in_bhav_2022 = base_code in bhav_2022
        cohort_tag = (
            "ORIGINAL_10"
            if sym in ORIGINAL_10
            else (
                "UNAVAILABLE_OR_DELISTED_PROBE"
                if sym in UNAVAILABLE_OR_DELISTED_PROBES
                else ("CURRENT_NIFTY50_EXPANSION" if in_n50 else "HISTORICAL_EX_NIFTY50_OR_PEER")
            )
        )

        raw_path = all_raw_eq.get(sym)
        if raw_path is None or not raw_path.exists():
            symbol_manifest_rows.append(
                {
                    "symbol": sym,
                    "cohort_tag": cohort_tag,
                    "sector_industry": nifty50_ref.get(sym) or nifty100_ref.get(sym) or "UNKNOWN_OR_HISTORICAL",
                    "status": run_info.get("status", "NOT_AVAILABLE"),
                    "in_current_nifty50": in_n50,
                    "in_current_nifty100": in_n100,
                    "in_2014_01_02_bhavcopy": in_bhav_2014,
                    "in_2022_06_24_bhavcopy": in_bhav_2022,
                    "raw_rows": 0,
                    "cleaned_rows": 0,
                    "min_date": None,
                    "max_date": None,
                    "train_rows": 0,
                    "val_rows": 0,
                    "usable_for_dev_modeling": False,
                    "survivorship_and_pit_note": f"No pre-cutoff rows ({run_info.get('error', 'missing')}); logged without silent discard.",
                }
            )
            continue

        df = pd.read_csv(raw_path)
        assert str(df["Date"].max()) <= MAX_ALLOWED_DEV_DATE
        raw_n = len(df)

        # 1. Remove confirmed NSE holidays (e.g. 2014-04-24, 2014-10-15 election holidays)
        hol_mask = df["Date"].astype(str).isin(confirmed_holidays)
        for d_rem in df.loc[hol_mask, "Date"].astype(str):
            removed_log.append({"symbol": sym, "date": d_rem, "reason": "CONFIRMED_NSE_HOLIDAY_404"})
        df = df.loc[~hol_mask].copy()

        # 2. Deduplicate dates
        dup_mask = df["Date"].duplicated(keep="last")
        for d_rem in df.loc[dup_mask, "Date"].astype(str):
            removed_log.append({"symbol": sym, "date": d_rem, "reason": "DUPLICATE_DATE"})
        df = df.loc[~dup_mask].copy()

        # 3. Validate OHLC envelope & finite positive prices
        for col in ["Open", "High", "Low", "Close", "Adj Close", "Volume"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        valid_px = (
            np.isfinite(df["Open"])
            & np.isfinite(df["High"])
            & np.isfinite(df["Low"])
            & np.isfinite(df["Close"])
            & (df["Open"] > 0)
            & (df["High"] > 0)
            & (df["Low"] > 0)
            & (df["Close"] > 0)
            & (df["Low"] <= df["High"])
            & (df["Low"] <= df["Open"])
            & (df["Open"] <= df["High"])
            & (df["Low"] <= df["Close"])
            & (df["Close"] <= df["High"])
        )
        for d_rem in df.loc[~valid_px, "Date"].astype(str):
            removed_log.append({"symbol": sym, "date": d_rem, "reason": "INVALID_OHLC_OR_NONFINITE"})
        df = df.loc[valid_px].copy()

        # 4. Flag & sanitize stale flat zero-volume bars on otherwise active NSE trading days
        vol_zero_mask = df["Volume"].isna() | (df["Volume"] <= 0)
        flat_bar_mask = (df["Open"] == df["Close"]) & (df["High"] == df["Low"])
        stale_mask = vol_zero_mask & flat_bar_mask
        df["stale_zero_vol_flag"] = vol_zero_mask.astype(int)
        # Never treat Vol==0 on a stale flat bar as valid traded liquidity
        df.loc[stale_mask, "Volume"] = np.nan
        df["available_at_ist"] = df["Date"].astype(str) + "T15:30:00+05:30"
        df["split_partition"] = df["Date"].astype(str).map(_partition_label)
        df = df.sort_values("Date").reset_index(drop=True)

        # Save cleaned per-symbol file
        out_clean = CLEAN_DIR / "equities" / f"{raw_path.stem}.csv"
        df.to_csv(out_clean, index=False)

        train_n = int((df["split_partition"] == "TRAIN").sum())
        val_n = int((df["split_partition"] == "VAL").sum())
        usable = train_n >= 252 and val_n == 362

        # Compute corporate actions summary & spot close comparison
        div_cnt = int((df.get("Dividends", pd.Series(dtype=float)).fillna(0.0) > 0).sum())
        spl_cnt = int((df.get("Stock Splits", pd.Series(dtype=float)).fillna(0.0) > 0).sum())
        if div_cnt > 0 or spl_cnt > 0:
            ca_sub = df.loc[
                (df["Dividends"].fillna(0.0) > 0) | (df["Stock Splits"].fillna(0.0) > 0),
                ["Date", "Symbol", "Dividends", "Stock Splits", "Close", "Adj Close"],
            ].copy()
            corp_actions_frames.append(ca_sub)

        c_2022 = df.loc[df["Date"] == MAX_ALLOWED_DEV_DATE, "Close"]
        yf_close_cutoff = float(c_2022.iloc[0]) if len(c_2022) else np.nan
        bhav_close_cutoff = bhav_2022.get(base_code, np.nan)
        post_cutoff_adj_note = (
            "Match nominal Bhavcopy"
            if (pd.notna(yf_close_cutoff) and pd.notna(bhav_close_cutoff) and abs(yf_close_cutoff - bhav_close_cutoff) / max(bhav_close_cutoff, 1e-6) < 0.02)
            else ("Diverges vs unadj Bhavcopy (post-2022 split/bonus back-adjusted by Yahoo)" if pd.notna(yf_close_cutoff) and pd.notna(bhav_close_cutoff) else "No Bhavcopy comparison")
        )

        dq_rows.append(
            {
                "symbol": sym,
                "asset_type": "EQUITY",
                "raw_rows": raw_n,
                "removed_holiday_rows": int(hol_mask.sum()),
                "removed_dup_rows": int(dup_mask.sum()),
                "removed_invalid_ohlc_rows": int((~valid_px).sum()),
                "flagged_zero_vol_rows": int(vol_zero_mask.sum()),
                "cleaned_rows": int(len(df)),
                "splits_le_cutoff": spl_cnt,
                "dividends_le_cutoff": div_cnt,
                "bhav_2022_06_24_close": bhav_close_cutoff,
                "yf_2022_06_24_close": yf_close_cutoff,
                "price_adjustment_audit": post_cutoff_adj_note,
            }
        )

        note_parts = []
        if sym in ORIGINAL_10:
            note_parts.append("Original 10-stock cohort")
        elif sym in HISTORICAL_EX_AND_PEERS:
            note_parts.append("Historical NIFTY/peer addition to reduce survivorship skew")
        else:
            note_parts.append("Current NIFTY50 snapshot member")
        if not in_bhav_2014:
            note_parts.append("Not listed on 2014-01-02 NSE Bhavcopy (partial history)")
        note_parts.append("WARNING: Full historical NIFTY entry/exit dates not available without NSE vendor license")

        symbol_manifest_rows.append(
            {
                "symbol": sym,
                "cohort_tag": cohort_tag,
                "sector_industry": nifty50_ref.get(sym) or nifty100_ref.get(sym) or "HISTORICAL_OR_UNLISTED",
                "status": "ACQUIRED_CLEANED",
                "in_current_nifty50": in_n50,
                "in_current_nifty100": in_n100,
                "in_2014_01_02_bhavcopy": in_bhav_2014,
                "in_2022_06_24_bhavcopy": in_bhav_2022,
                "raw_rows": raw_n,
                "cleaned_rows": int(len(df)),
                "min_date": str(df["Date"].min()),
                "max_date": str(df["Date"].max()),
                "train_rows": train_n,
                "val_rows": val_n,
                "usable_for_dev_modeling": usable,
                "survivorship_and_pit_note": "; ".join(note_parts),
            }
        )
        cleaned_eq_frames.append(df)

    # --- Construct Master Verified Equity Trading Calendar ---
    panel_all = pd.concat(cleaned_eq_frames, ignore_index=True)
    assert str(panel_all["Date"].max()) <= MAX_ALLOWED_DEV_DATE
    cal_df = (
        panel_all.groupby("Date")
        .agg(active_symbols=("Symbol", "count"), split_partition=("split_partition", "first"))
        .reset_index()
        .sort_values("Date")
    )
    cal_df["session_type"] = cal_df["Date"].map(
        lambda d: "MUHURAT_OR_SPECIAL_NSE_VERIFIED"
        if probe_log.get("dates", {}).get(d, {}).get("status") == "ACTIVE_NSE_SESSION"
        and pd.Timestamp(d).day_of_week >= 5
        else "REGULAR_NSE_TRADING_DAY"
    )
    master_dates = cal_df["Date"].tolist()

    # --- Phase C & D: Clean & Reconcile Broad, VIX, and Sectoral Indices ---
    cleaned_idx_frames: List[pd.DataFrame] = []
    missing_rows: List[Dict[str, Any]] = []
    for cfg in INDICES_CONFIG:
        yf_sym = cfg["yf_symbol"]
        nse_name_u = cfg["nse_name"].upper()
        slug = cfg["slug"]
        raw_p = IDX_RAW_DIR / f"{slug}.csv"
        idf = pd.read_csv(raw_p)
        assert str(idf["Date"].max()) <= MAX_ALLOWED_DEV_DATE
        raw_idx_n = len(idf)
        hol_m = idf["Date"].astype(str).isin(confirmed_holidays)
        idf = idf.loc[~hol_m].drop_duplicates(subset=["Date"], keep="last").copy()
        for col in ["Open", "High", "Low", "Close", "Volume"]:
            if col in idf.columns:
                idf[col] = pd.to_numeric(idf[col], errors="coerce")
        idf["data_source"] = "YFINANCE"

        min_d = str(idf["Date"].min())
        expected_dates = [d for d in master_dates if d >= min_d]
        have_dates = set(idf["Date"].astype(str))
        missing_before = [d for d in expected_dates if d not in have_dates]

        patched_rows = []
        still_missing = []
        # Alternative NSE names pre-2015 ("CNX Nifty", "CNX IT", "Bank Nifty", etc.)
        nse_aliases = {
            "NIFTY 50": ["NIFTY 50", "CNX NIFTY"],
            "INDIA VIX": ["INDIA VIX"],
            "NIFTY BANK": ["NIFTY BANK", "BANK NIFTY"],
            "NIFTY IT": ["NIFTY IT", "CNX IT"],
            "NIFTY PHARMA": ["NIFTY PHARMA", "CNX PHARMA"],
            "NIFTY AUTO": ["NIFTY AUTO", "CNX AUTO"],
            "NIFTY FMCG": ["NIFTY FMCG", "CNX FMCG"],
            "NIFTY ENERGY": ["NIFTY ENERGY", "CNX ENERGY"],
            "NIFTY METAL": ["NIFTY METAL", "CNX METAL"],
            "NIFTY INFRA": ["NIFTY INFRA", "CNX INFRA"],
            "NIFTY REALTY": ["NIFTY REALTY", "CNX REALTY"],
        }.get(nse_name_u, [nse_name_u])

        for md in missing_before:
            day_map = nse_day_idx_map.get(md, {})
            found = None
            for alias in nse_aliases:
                if alias in day_map:
                    found = day_map[alias]
                    break
            if found is not None:
                patched_rows.append(
                    {
                        "Date": md,
                        "Open": found["open"],
                        "High": found["high"],
                        "Low": found["low"],
                        "Close": found["close"],
                        "Adj Close": found["close"],
                        "Volume": found["volume"],
                        "Symbol": yf_sym,
                        "data_source": "NSE_INDICES_ARCHIVE",
                    }
                )
            else:
                still_missing.append(md)

        if patched_rows:
            idf = pd.concat([idf, pd.DataFrame(patched_rows)], ignore_index=True)

        idf = idf.sort_values("Date").reset_index(drop=True)
        idf["available_at_ist"] = idf["Date"].astype(str) + "T15:30:00+05:30"
        idf["split_partition"] = idf["Date"].astype(str).map(_partition_label)
        idf["index_category"] = cfg["category"]
        idf["nse_name"] = cfg["nse_name"]
        idf.to_csv(CLEAN_DIR / "indices" / f"{slug}.csv", index=False)
        cleaned_idx_frames.append(idf)

        missing_rows.append(
            {
                "symbol": yf_sym,
                "asset_type": "INDEX",
                "expected_sessions_since_inception": len(expected_dates),
                "observed_before_reconcile": len(have_dates),
                "patched_from_nse_archive": len(patched_rows),
                "remaining_missing_sessions": len(still_missing),
                "missing_pct_after_clean": round(100.0 * len(still_missing) / max(len(expected_dates), 1), 4),
                "zero_volume_rows": int((pd.to_numeric(idf["Volume"], errors="coerce").fillna(0.0) <= 0).sum()),
            }
        )
        dq_rows.append(
            {
                "symbol": yf_sym,
                "asset_type": "INDEX",
                "raw_rows": raw_idx_n,
                "removed_holiday_rows": int(hol_m.sum()),
                "removed_dup_rows": 0,
                "removed_invalid_ohlc_rows": 0,
                "flagged_zero_vol_rows": int((pd.to_numeric(idf["Volume"], errors="coerce").fillna(0.0) <= 0).sum()),
                "cleaned_rows": int(len(idf)),
                "splits_le_cutoff": 0,
                "dividends_le_cutoff": 0,
                "bhav_2022_06_24_close": np.nan,
                "yf_2022_06_24_close": float(idf.loc[idf["Date"] == MAX_ALLOWED_DEV_DATE, "Close"].iloc[0]),
                "price_adjustment_audit": f"Patched {len(patched_rows)} sessions directly from official NSE Archives; remaining gaps kept un-fabricated",
            }
        )

    # Also compute missingness rows per equity on verified master_dates
    for sym, grp in panel_all.groupby("Symbol"):
        min_d = str(grp["Date"].min())
        exp_n = sum(1 for d in master_dates if d >= min_d)
        obs_n = int(grp["Date"].nunique())
        miss_n = exp_n - obs_n
        missing_rows.append(
            {
                "symbol": sym,
                "asset_type": "EQUITY",
                "expected_sessions_since_inception": exp_n,
                "observed_before_reconcile": obs_n,
                "patched_from_nse_archive": 0,
                "remaining_missing_sessions": miss_n,
                "missing_pct_after_clean": round(100.0 * miss_n / max(exp_n, 1), 4),
                "zero_volume_rows": int(grp["stale_zero_vol_flag"].sum()),
            }
        )

    # --- Save Validated Panel, Indices, Calendar & Corporate Actions ---
    panel_all = panel_all.sort_values(["Symbol", "Date"]).reset_index(drop=True)
    panel_all.to_csv(VAL_DIR / "expanded_panel_dev.csv", index=False)

    idx_all = pd.concat(cleaned_idx_frames, ignore_index=True).sort_values(["Symbol", "Date"]).reset_index(drop=True)
    idx_all.to_csv(VAL_DIR / "expanded_indices_dev.csv", index=False)

    cal_df.to_csv(VAL_DIR / "nse_trading_calendar_dev.csv", index=False)
    corp_all = pd.concat(corp_actions_frames, ignore_index=True).sort_values(["Symbol", "Date"]).reset_index(drop=True)
    corp_all.to_csv(VAL_DIR / "corporate_actions_dev.csv", index=False)

    pd.DataFrame(removed_log).to_csv(CLEAN_DIR / "removed_observations_log.csv", index=False)
    pd.DataFrame(symbol_manifest_rows).to_csv(EXP_DIR / "symbol_manifest.csv", index=False)
    pd.DataFrame(dq_rows).to_csv(EXP_DIR / "data_quality_metrics.csv", index=False)
    pd.DataFrame(missing_rows).to_csv(EXP_DIR / "missing_data_report.csv", index=False)

    # --- Acquisition Manifest CSV ---
    acq_manifest_rows = []
    sha_raw = json.loads(SHA_MANIFEST_PATH.read_text())
    for rel, info in sorted(sha_raw.items()):
        acq_manifest_rows.append(
            {
                "artifact_stage": "RAW",
                "relative_path": rel,
                "source": info.get("source"),
                "acquired_utc": info.get("acquired_utc"),
                "sha256": info.get("sha256"),
            }
        )
    val_sha: Dict[str, str] = {}
    for vp in sorted(VAL_DIR.glob("*.csv")):
        h = _sha256_file(vp)
        rel = str(vp.relative_to(EXP_DIR))
        val_sha[rel] = h
        acq_manifest_rows.append(
            {
                "artifact_stage": "VALIDATED",
                "relative_path": rel,
                "source": "validate_clean_pipeline.py",
                "acquired_utc": pd.Timestamp.now("UTC").isoformat(),
                "sha256": h,
            }
        )
    (VAL_DIR / "validated_sha256_manifest.json").write_text(json.dumps(val_sha, indent=2, sort_keys=True))
    pd.DataFrame(acq_manifest_rows).to_csv(EXP_DIR / "acquisition_manifest.csv", index=False)

    # --- Phase G: Quantitative Reassessment vs Original 10-Stock Dataset ---
    sym_df = pd.DataFrame(symbol_manifest_rows)
    usable_syms = sorted(sym_df.loc[sym_df["usable_for_dev_modeling"] == True, "symbol"].tolist())
    full_2014_syms = sorted(sym_df.loc[(sym_df["usable_for_dev_modeling"] == True) & (sym_df["in_2014_01_02_bhavcopy"] == True), "symbol"].tolist())
    dev_panel = panel_all[panel_all["Date"] >= "2014-01-02"].copy()
    usable_dev_panel = dev_panel[dev_panel["Symbol"].isin(usable_syms)].copy()

    # Exact usable 5d & 21d target windows inside dev (2014-01-02 .. 2022-06-24), computed using pre-2014 warmup bars
    n5_usable = 0
    n21_usable = 0
    trend_counts: Dict[str, int] = {}
    vol_counts: Dict[str, int] = {}
    full_usable_panel = panel_all[panel_all["Symbol"].isin(usable_syms)].copy()
    for sym, grp in full_usable_panel.groupby("Symbol"):
        grp = grp.sort_values("Date").reset_index(drop=True)
        closes_arr = grp["Adj Close"].to_numpy(dtype=np.float64)
        vol20 = compute_volatility_series(closes_arr, 20)
        vol60 = compute_volatility_series(closes_arr, 60)
        vol_ratio = np.where(vol60 > 1e-8, vol20 / vol60, np.nan)
        s = pd.Series(closes_arr)
        sma20 = s.rolling(20).mean().to_numpy()
        sma50 = s.rolling(50).mean().to_numpy()
        sma200 = s.rolling(200).mean().to_numpy()
        ema12 = s.ewm(span=12, adjust=False).mean().to_numpy()
        ema26 = s.ewm(span=26, adjust=False).mean().to_numpy()
        ema50 = s.ewm(span=50, adjust=False).mean().to_numpy()
        rsi14 = compute_rsi_series(closes_arr, 14)
        _, _, macd_hist = compute_macd_series(closes_arr, 12, 26, 9)

        dev_mask = grp["Date"] >= "2014-01-02"
        dev_len = int(dev_mask.sum())
        n5_usable += max(dev_len - 5, 0)
        n21_usable += max(dev_len - 21, 0)
        closes = closes_arr.tolist()
        for i in range(len(grp)):
            if grp.loc[i, "Date"] < "2014-01-02":
                continue
            ratio_i = vol_ratio[i]
            if np.isnan(ratio_i):
                vr = "UNKNOWN"
            elif ratio_i >= 1.25:
                vr = "HIGH"
            elif ratio_i <= 0.80:
                vr = "LOW"
            else:
                vr = "NORMAL"
            vol_counts[vr] = vol_counts.get(vr, 0) + 1
            if i < 200 or np.isnan(sma200[i]):
                tr = "UNKNOWN"
            else:
                r20 = (closes[i] / closes[i - 20] - 1.0) if i >= 20 else 0.0
                macd_val = float(ema12[i] - ema26[i])
                macd_sig = macd_val - float(macd_hist[i]) if not np.isnan(macd_hist[i]) else macd_val
                cls_res = classify_historical_trend(
                    {
                        "sma_20": float(sma20[i]),
                        "sma_50": float(sma50[i]),
                        "sma_200": float(sma200[i]),
                        "ema_12": float(ema12[i]),
                        "ema_26": float(ema26[i]),
                        "ema_50": float(ema50[i]),
                        "rsi_14": float(rsi14[i]) if not np.isnan(rsi14[i]) else 50.0,
                        "macd": macd_val,
                        "macd_signal": macd_sig,
                        "return_20d": float(r20),
                    },
                    float(closes[i]),
                    i + 1,
                )["classification"]
                tr = "SIDEWAYS" if cls_res == "MIXED" else cls_res
            trend_counts[tr] = trend_counts.get(tr, 0) + 1

    # Full 2010..2022-06-24 non-overlapping calendar blocks across usable panel
    dev_unique_dates = int(usable_dev_panel["Date"].nunique())
    all_unique_dates = int(panel_all[panel_all["Symbol"].isin(usable_syms)]["Date"].nunique())

    phase_g = {
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "attempted_equities_total": int(len(attempted_symbols)),
        "acquired_equities_nonempty": int(len(all_raw_eq)),
        "failed_or_post_cutoff_probes": sorted(sym_df.loc[sym_df["cleaned_rows"] == 0, "symbol"].tolist()),
        "usable_modeling_companies_train_ge_252_val_362": len(usable_syms),
        "full_2014_plus_bhav_verified_companies": len(full_2014_syms),
        "total_cleaned_panel_rows_2010_to_cutoff": int(len(panel_all)),
        "total_dev_panel_rows_2014_to_cutoff_usable": int(len(usable_dev_panel)),
        "total_indices_acquired": int(len(cleaned_idx_frames)),
        "master_calendar_dates_2010_to_cutoff": int(len(master_dates)),
        "master_calendar_dates_2014_to_cutoff": int(dev_unique_dates),
        "effective_independent_5d_calendar_blocks_2010_to_cutoff": round(all_unique_dates / 5.0, 1),
        "effective_independent_21d_calendar_blocks_2010_to_cutoff": round(all_unique_dates / 21.0, 1),
        "effective_independent_5d_calendar_blocks_2014_to_cutoff": round(dev_unique_dates / 5.0, 1),
        "effective_independent_21d_calendar_blocks_2014_to_cutoff": round(dev_unique_dates / 21.0, 1),
        "usable_5d_target_windows_2014_to_cutoff": int(n5_usable),
        "usable_21d_target_windows_2014_to_cutoff": int(n21_usable),
        "total_removed_holiday_or_invalid_rows": int(len(removed_log)),
        "total_corporate_action_rows_le_cutoff": int(len(corp_all)),
        "usable_dev_trend_regimes": trend_counts,
        "usable_dev_vol_regimes": vol_counts,
        "missing_indices_summary": [m for m in missing_rows if m["asset_type"] == "INDEX"],
    }
    (EXP_DIR / "phase_g_sufficiency_stats.json").write_text(json.dumps(phase_g, indent=2))
    print(json.dumps(phase_g, indent=2))


if __name__ == "__main__":
    main()
