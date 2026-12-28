"""
acquire_expanded_dataset.py
===========================
Reproducible research-only historical market data acquisition pipeline for Task 12.38.

Safeguards:
  1. Hard cutoff Date <= '2022-06-24' (end='2022-06-25' in API pulls + explicit assertion).
     Permanently closed PURGE_2 (2022-06-27..2022-07-01) and TEST (2022-07-04..2023-12-29)
     are NEVER requested, saved, or accessed.
  2. Immutable write-once raw storage with SHA-256 verification: re-runs verify checksums
     and reuse existing cached files cleanly without silently overwriting prior acquisitions.
  3. Pilot mode ('pilot') validates a 21-symbol representative cohort + all 11 indices before
     scaling to the full expanded universe ('full').
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Tuple
import zipfile

import pandas as pd
import requests
import yfinance as yf

MAX_ALLOWED_DEV_DATE = "2022-06-24"
START_DATE = "2010-01-01"
YF_END_EXCLUSIVE = "2022-06-25"  # Yahoo Finance end is exclusive -> max returned date 2022-06-24

EXP_DIR = Path(__file__).resolve().parent
RAW_DIR = EXP_DIR / "raw"
EQ_RAW_DIR = RAW_DIR / "equities"
IDX_RAW_DIR = RAW_DIR / "indices"
ACT_RAW_DIR = RAW_DIR / "actions"
NSE_REF_DIR = RAW_DIR / "nse_reference"
QUARANTINE_DIR = EXP_DIR / "quarantine"
SHA_MANIFEST_PATH = RAW_DIR / "raw_sha256_manifest.json"
ACQ_LOG_PATH = RAW_DIR / "acquisition_log.json"

ORIGINAL_10 = [
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "INFY.NS",
    "HINDUNILVR.NS",
    "ITC.NS",
    "MARUTI.NS",
    "SUNPHARMA.NS",
    "LT.NS",
]

# Historical large-cap peers / NIFTY 50 exclusions (2010..2022-06-24) to mitigate survivor bias,
# plus explicit delisted/renamed/unavailable stress probes that must be logged cleanly.
HISTORICAL_EX_AND_PEERS = [
    "YESBANK.NS",
    "ZEEL.NS",
    "GAIL.NS",
    "VEDL.NS",
    "IOC.NS",
    "BPCL.NS",
    "HINDPETRO.NS",
    "SHREECEM.NS",
    "UPL.NS",
    "LUPIN.NS",
    "AUROPHARMA.NS",
    "HEROMOTOCO.NS",
    "INDUSINDBK.NS",
    "AMBUJACEM.NS",
    "ACC.NS",
    "PNB.NS",
    "BHEL.NS",
    "IDEA.NS",
    "BANKBARODA.NS",
    "INDUSTOWER.NS",
    "DABUR.NS",
    "GODREJCP.NS",
    "BRITANNIA.NS",
    "PIDILITIND.NS",
    "SIEMENS.NS",
    "DLF.NS",
    "BOSCHLTD.NS",
    "NMDC.NS",
    "SAIL.NS",
    "DIVISLAB.NS",
]

UNAVAILABLE_OR_DELISTED_PROBES = [
    "TATAMOTORS.NS",  # Known broken / demerger ticker rename anomaly in Task 12.8
    "HDFC.NS",        # Merged into HDFCBANK in 2023; check historical Yahoo behavior
    "RANBAXY.NS",     # Delisted 2015 after Sun Pharma merger
    "CAIRN.NS",       # Merged into Vedanta 2017
    "JPASSOCIAT.NS",  # Excluded / distressed historical NIFTY constituent
    "MINDTREE.NS",    # Merged into LTIMindtree late 2022
    "JIOFIN.NS",      # Listed post-cutoff (2023) -> must report 0 pre-cutoff rows
]

PILOT_EXTRA = [
    "SBIN.NS",
    "BHARTIARTL.NS",
    "ASIANPAINT.NS",
    "YESBANK.NS",
    "GAIL.NS",
    "HDFCLIFE.NS",
    "TATAMOTORS.NS",
    "HDFC.NS",
    "RANBAXY.NS",
    "JPASSOCIAT.NS",
    "JIOFIN.NS",
]

INDICES_CONFIG: List[Dict[str, str]] = [
    {"yf_symbol": "^NSEI", "nse_name": "Nifty 50", "slug": "NSEI", "category": "Broad Benchmark"},
    {"yf_symbol": "^INDIAVIX", "nse_name": "India VIX", "slug": "INDIAVIX", "category": "Implied Volatility"},
    {"yf_symbol": "^NSEBANK", "nse_name": "Nifty Bank", "slug": "NSEBANK", "category": "Sector - Banking"},
    {"yf_symbol": "^CNXIT", "nse_name": "Nifty IT", "slug": "CNXIT", "category": "Sector - IT"},
    {"yf_symbol": "^CNXPHARMA", "nse_name": "Nifty Pharma", "slug": "CNXPHARMA", "category": "Sector - Pharma"},
    {"yf_symbol": "^CNXAUTO", "nse_name": "Nifty Auto", "slug": "CNXAUTO", "category": "Sector - Auto"},
    {"yf_symbol": "^CNXFMCG", "nse_name": "Nifty FMCG", "slug": "CNXFMCG", "category": "Sector - FMCG"},
    {"yf_symbol": "^CNXENERGY", "nse_name": "Nifty Energy", "slug": "CNXENERGY", "category": "Sector - Energy"},
    {"yf_symbol": "^CNXMETAL", "nse_name": "Nifty Metal", "slug": "CNXMETAL", "category": "Sector - Metal"},
    {"yf_symbol": "^CNXINFRA", "nse_name": "Nifty Infra", "slug": "CNXINFRA", "category": "Sector - Infra"},
    {"yf_symbol": "^CNXREALTY", "nse_name": "Nifty Realty", "slug": "CNXREALTY", "category": "Sector - Realty"},
]

NSE_SNAPSHOT_URLS = {
    "ind_nifty50list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv",
    "ind_nifty100list.csv": "https://nsearchives.nseindia.com/content/indices/ind_nifty100list.csv",
    "ind_niftybanklist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftybanklist.csv",
    "ind_niftyitlist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftyitlist.csv",
    "ind_niftypharmalist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftypharmalist.csv",
    "ind_niftyautolist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftyautolist.csv",
    "ind_niftyfmcglist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftyfmcglist.csv",
    "ind_niftyenergylist.csv": "https://nsearchives.nseindia.com/content/indices/ind_niftyenergylist.csv",
}

NSE_SPOT_BHAVCOPIES = [
    ("cm02JAN2014bhav.csv.zip", "https://nsearchives.nseindia.com/content/historical/EQUITIES/2014/JAN/cm02JAN2014bhav.csv.zip"),
    ("cm24JUN2022bhav.csv.zip", "https://nsearchives.nseindia.com/content/historical/EQUITIES/2022/JUN/cm24JUN2022bhav.csv.zip"),
]

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_json(path: Path, default: Any) -> Any:
    if path.exists():
        return json.loads(path.read_text())
    return default


def _save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True))


def _ensure_quarantine_lock() -> None:
    QUARANTINE_DIR.mkdir(parents=True, exist_ok=True)
    lock_md = QUARANTINE_DIR / "QUARTER_BOUNDARY_LOCK.md"
    if not lock_md.exists():
        lock_md.write_text(
            "# Permanent Closed-TEST Quarantine Lock\n\n"
            "- Approved development horizon ceiling: `Date <= 2022-06-24`\n"
            "- Quarantined partitions (NEVER fetched, stored, or inspected): "
            "`PURGE_2` (`2022-06-27..2022-07-01`) and `TEST` (`2022-07-04..2023-12-29`).\n"
            "- Enforcement: All upstream API calls set `end='2022-06-25'` (exclusive) and "
            "assert `max(Date) <= '2022-06-24'` before writing raw files.\n"
        )


def _write_once_verified(
    path: Path, content_bytes: bytes, sha_manifest: Dict[str, Any], source_url: str
) -> Tuple[str, str]:
    rel = str(path.relative_to(EXP_DIR))
    new_sha = hashlib.sha256(content_bytes).hexdigest()
    if path.exists():
        existing_sha = _sha256_file(path)
        recorded = sha_manifest.get(rel, {}).get("sha256")
        if recorded == existing_sha:
            return "CACHED_VERIFIED", existing_sha
        # Never silently clobber existing data: archive timestamped version instead
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        backup = path.with_name(f"{path.stem}.conflict_{ts}{path.suffix}")
        backup.write_bytes(content_bytes)
        sha_manifest[str(backup.relative_to(EXP_DIR))] = {
            "sha256": new_sha,
            "source": source_url,
            "acquired_utc": datetime.now(timezone.utc).isoformat(),
            "note": "Non-overwriting snapshot written because prior file checksum differed",
        }
        return "CONFLICT_ARCHIVED", existing_sha
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content_bytes)
    sha_manifest[rel] = {
        "sha256": new_sha,
        "source": source_url,
        "acquired_utc": datetime.now(timezone.utc).isoformat(),
    }
    return "ACQUIRED_NEW", new_sha


def fetch_nse_references(sha_manifest: Dict[str, Any]) -> Dict[str, Any]:
    NSE_REF_DIR.mkdir(parents=True, exist_ok=True)
    meta: Dict[str, Any] = {}
    for fname, url in NSE_SNAPSHOT_URLS.items():
        target = NSE_REF_DIR / fname
        if target.exists() and str(target.relative_to(EXP_DIR)) in sha_manifest:
            meta[fname] = {"status": "CACHED_VERIFIED", "url": url, "sha256": _sha256_file(target)}
            continue
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200 and len(r.content) > 50:
            st, digest = _write_once_verified(target, r.content, sha_manifest, url)
            meta[fname] = {"status": st, "url": url, "sha256": digest}
        else:
            meta[fname] = {"status": f"HTTP_{r.status_code}", "url": url}

    for zname, url in NSE_SPOT_BHAVCOPIES:
        csv_name = zname.replace(".zip", "")
        target = NSE_REF_DIR / csv_name
        if target.exists() and str(target.relative_to(EXP_DIR)) in sha_manifest:
            meta[csv_name] = {"status": "CACHED_VERIFIED", "url": url, "sha256": _sha256_file(target)}
            continue
        r = requests.get(url, headers=HEADERS, timeout=15)
        if r.status_code == 200:
            with zipfile.ZipFile(io.BytesIO(r.content)) as zf:
                inner = zf.open(zf.namelist()[0]).read()
                st, digest = _write_once_verified(target, inner, sha_manifest, url)
                meta[csv_name] = {"status": st, "url": url, "sha256": digest}
        else:
            meta[csv_name] = {"status": f"HTTP_{r.status_code}", "url": url}
    return meta


def fetch_yf_bounded(symbol: str, is_index: bool, sha_manifest: Dict[str, Any]) -> Dict[str, Any]:
    slug = symbol.replace("^", "").replace(".", "_")
    out_path = (IDX_RAW_DIR / f"{slug}.csv") if is_index else (EQ_RAW_DIR / f"{slug}.csv")
    rel = str(out_path.relative_to(EXP_DIR))

    if out_path.exists() and rel in sha_manifest:
        existing_sha = _sha256_file(out_path)
        if sha_manifest[rel]["sha256"] == existing_sha:
            df_cached = pd.read_csv(out_path)
            if len(df_cached) > 0:
                assert str(df_cached["Date"].max()) <= MAX_ALLOWED_DEV_DATE
            return {
                "symbol": symbol,
                "status": "CACHED_VERIFIED",
                "rows": int(len(df_cached)),
                "min_date": str(df_cached["Date"].min()) if len(df_cached) else None,
                "max_date": str(df_cached["Date"].max()) if len(df_cached) else None,
                "raw_file": rel,
                "sha256": existing_sha,
                "retrieved_utc": sha_manifest[rel]["acquired_utc"],
            }

    retrieved_utc = datetime.now(timezone.utc).isoformat()
    try:
        df = yf.Ticker(symbol).history(
            start=START_DATE,
            end=YF_END_EXCLUSIVE,
            interval="1d",
            auto_adjust=False,
            actions=True,
        )
    except Exception as exc:
        return {
            "symbol": symbol,
            "status": "FAILED_EXCEPTION",
            "error": f"{type(exc).__name__}: {str(exc)[:180]}",
            "rows": 0,
            "retrieved_utc": retrieved_utc,
        }

    if df is None or df.empty:
        return {
            "symbol": symbol,
            "status": "EMPTY_OR_UNAVAILABLE",
            "error": "Zero rows returned for <= 2022-06-24",
            "rows": 0,
            "retrieved_utc": retrieved_utc,
        }

    df = df.reset_index()
    df["Date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")
    df = df.loc[df["Date"] <= MAX_ALLOWED_DEV_DATE].copy()
    if df.empty:
        return {
            "symbol": symbol,
            "status": "NO_PRE_CUTOFF_HISTORY",
            "error": f"No observations on or before {MAX_ALLOWED_DEV_DATE}",
            "rows": 0,
            "retrieved_utc": retrieved_utc,
        }

    assert str(df["Date"].max()) <= MAX_ALLOWED_DEV_DATE, f"Cutoff violation on {symbol}"
    df["Symbol"] = symbol
    df["Retrieved_UTC"] = retrieved_utc
    cols = [
        c
        for c in [
            "Date",
            "Open",
            "High",
            "Low",
            "Close",
            "Adj Close",
            "Volume",
            "Dividends",
            "Stock Splits",
            "Symbol",
            "Retrieved_UTC",
        ]
        if c in df.columns
    ]
    df = df[cols].sort_values("Date").reset_index(drop=True)
    csv_bytes = df.to_csv(index=False).encode("utf-8")
    st, digest = _write_once_verified(out_path, csv_bytes, sha_manifest, f"yfinance:{symbol}")

    # Save corporate actions raw log if equity
    if not is_index and ("Dividends" in df.columns or "Stock Splits" in df.columns):
        act_mask = ((df.get("Dividends", 0.0).fillna(0.0) != 0.0) | (df.get("Stock Splits", 0.0).fillna(0.0) != 0.0))
        act_df = df.loc[act_mask, [c for c in ["Date", "Symbol", "Dividends", "Stock Splits"] if c in df.columns]]
        if not act_df.empty:
            act_path = ACT_RAW_DIR / f"{slug}_actions.csv"
            _write_once_verified(act_path, act_df.to_csv(index=False).encode("utf-8"), sha_manifest, f"yfinance_actions:{symbol}")

    return {
        "symbol": symbol,
        "status": st,
        "rows": int(len(df)),
        "min_date": str(df["Date"].min()),
        "max_date": str(df["Date"].max()),
        "raw_file": rel,
        "sha256": digest,
        "retrieved_utc": retrieved_utc,
    }


def _build_universe(mode: str) -> List[str]:
    if mode == "pilot":
        return sorted(set(ORIGINAL_10 + PILOT_EXTRA))

    nifty50_path = NSE_REF_DIR / "ind_nifty50list.csv"
    nifty50_syms: List[str] = []
    if nifty50_path.exists():
        with open(nifty50_path, "r", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                sym = row.get("Symbol", "").strip()
                if sym:
                    nifty50_syms.append(f"{sym}.NS")
    universe = sorted(set(ORIGINAL_10 + nifty50_syms + HISTORICAL_EX_AND_PEERS + UNAVAILABLE_OR_DELISTED_PROBES))
    return universe


def main() -> None:
    parser = argparse.ArgumentParser(description="Task 12.38 Bounded Market Data Acquisition Pipeline")
    parser.add_argument("--mode", choices=["pilot", "full"], required=True)
    args = parser.parse_args()

    _ensure_quarantine_lock()
    for d in (RAW_DIR, EQ_RAW_DIR, IDX_RAW_DIR, ACT_RAW_DIR, NSE_REF_DIR):
        d.mkdir(parents=True, exist_ok=True)

    sha_manifest = _load_json(SHA_MANIFEST_PATH, {})
    acq_log = _load_json(ACQ_LOG_PATH, {"runs": []})

    run_started = datetime.now(timezone.utc).isoformat()
    nse_meta = fetch_nse_references(sha_manifest)
    universe = _build_universe(args.mode)

    index_results = []
    for cfg in INDICES_CONFIG:
        res = fetch_yf_bounded(cfg["yf_symbol"], is_index=True, sha_manifest=sha_manifest)
        res["category"] = cfg["category"]
        res["nse_name"] = cfg["nse_name"]
        index_results.append(res)
        if res["status"] == "ACQUIRED_NEW":
            time.sleep(0.1)

    equity_results = []
    for sym in universe:
        res = fetch_yf_bounded(sym, is_index=False, sha_manifest=sha_manifest)
        equity_results.append(res)
        if res["status"] == "ACQUIRED_NEW":
            time.sleep(0.08)

    run_record = {
        "mode": args.mode,
        "started_utc": run_started,
        "finished_utc": datetime.now(timezone.utc).isoformat(),
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "universe_attempted": len(universe),
        "nse_reference_meta": nse_meta,
        "indices": index_results,
        "equities": equity_results,
    }
    acq_log["runs"].append(run_record)
    _save_json(SHA_MANIFEST_PATH, sha_manifest)
    _save_json(ACQ_LOG_PATH, acq_log)

    ok_eq = [x for x in equity_results if x["rows"] > 0]
    fail_eq = [x for x in equity_results if x["rows"] == 0]
    ok_idx = [x for x in index_results if x["rows"] > 0]
    print(f"[{args.mode.upper()}] Indices acquired/verified: {len(ok_idx)}/{len(index_results)}")
    print(f"[{args.mode.upper()}] Equities with pre-cutoff rows: {len(ok_eq)}/{len(universe)} | Zero-row/failed probes: {len(fail_eq)}")
    for f in fail_eq:
        print("  PROBED FAILURE/UNAVAILABLE:", f["symbol"], "->", f["status"], f.get("error", ""))


if __name__ == "__main__":
    main()
