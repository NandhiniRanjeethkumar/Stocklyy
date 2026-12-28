"""
reconcile_nse_calendar_and_gaps.py
==================================
Queries official NSE Archives (`ind_close_all_DDMMYYYY.csv`, Date <= '2022-06-24')
ONLY for:
  1. Suspect holiday dates where equities show simultaneous flat Volume==0 rows.
  2. Missing dates in Yahoo Finance broad/volatility/sector index feeds relative
     to the observed equity trading calendar.

Stores every downloaded daily NSE index archive CSV immutably under raw/nse_archive_days/
with SHA-256 verification and strict Date <= '2022-06-24' enforcement.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import time
from typing import Any, Dict, List, Set

import pandas as pd
import requests

MAX_ALLOWED_DEV_DATE = "2022-06-24"
EXP_DIR = Path(__file__).resolve().parent
RAW_DIR = EXP_DIR / "raw"
EQ_RAW_DIR = RAW_DIR / "equities"
IDX_RAW_DIR = RAW_DIR / "indices"
NSE_DAY_DIR = RAW_DIR / "nse_archive_days"
SHA_MANIFEST_PATH = RAW_DIR / "raw_sha256_manifest.json"
CALENDAR_AUDIT_PATH = NSE_DAY_DIR / "nse_calendar_probe_log.json"

HEADERS = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"}


def _load_json(path: Path, default: Any) -> Any:
    return json.loads(path.read_text()) if path.exists() else default


def _save_json(path: Path, obj: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=2, sort_keys=True))


def main() -> None:
    NSE_DAY_DIR.mkdir(parents=True, exist_ok=True)
    sha_manifest = _load_json(SHA_MANIFEST_PATH, {})
    probe_log: Dict[str, Any] = _load_json(CALENDAR_AUDIT_PATH, {"dates": {}})

    # Collect equity calendar and zero-vol simultaneous suspect dates
    date_stats: Dict[str, List[bool]] = {}
    for p in sorted(EQ_RAW_DIR.glob("*.csv")):
        if ".conflict_" in p.name:
            continue
        df = pd.read_csv(p)
        if df.empty:
            continue
        assert str(df["Date"].max()) <= MAX_ALLOWED_DEV_DATE
        flat_zero = (
            (pd.to_numeric(df["Volume"], errors="coerce").fillna(0.0) <= 0)
            & (df["Open"] == df["Close"])
            & (df["High"] == df["Low"])
        )
        for d, fz in zip(df["Date"].astype(str), flat_zero):
            date_stats.setdefault(d, []).append(bool(fz))

    all_eq_dates: Set[str] = set(date_stats.keys())
    suspect_holiday_dates = {
        d for d, flags in date_stats.items() if len(flags) >= 5 and (sum(flags) / len(flags)) >= 0.8
    }

    # Collect missing dates for core broad/vol indices (^NSEI, ^INDIAVIX) vs 2013+ equity dates
    # plus missing dates across core sectoral indices (where already launched)
    core_missing: Set[str] = set()
    for p in sorted(IDX_RAW_DIR.glob("*.csv")):
        if ".conflict_" in p.name:
            continue
        idf = pd.read_csv(p)
        if idf.empty:
            continue
        assert str(idf["Date"].max()) <= MAX_ALLOWED_DEV_DATE
        min_d = str(idf["Date"].min())
        have_dates = set(idf["Date"].astype(str))
        # Check gaps strictly within the index's live historical window
        gaps = {d for d in all_eq_dates if d >= min_d and d not in have_dates}
        core_missing.update(gaps)

    target_dates = sorted((suspect_holiday_dates | core_missing) - set())
    target_dates = [d for d in target_dates if d <= MAX_ALLOWED_DEV_DATE]
    print(f"Target dates to verify against official NSE Archives: {len(target_dates)} "
          f"(suspect holidays={len(suspect_holiday_dates)}, index gaps={len(core_missing)})")

    fetched_count = 0
    cached_count = 0
    for d in target_dates:
        assert d <= MAX_ALLOWED_DEV_DATE
        if d in probe_log["dates"] and probe_log["dates"][d].get("status") in ("ACTIVE_NSE_SESSION", "CONFIRMED_NSE_HOLIDAY_404"):
            cached_count += 1
            continue

        ddmmyyyy = datetime.strptime(d, "%Y-%m-%d").strftime("%d%m%Y")
        url = f"https://nsearchives.nseindia.com/content/indices/ind_close_all_{ddmmyyyy}.csv"
        target_csv = NSE_DAY_DIR / f"ind_close_all_{ddmmyyyy}.csv"
        rel = str(target_csv.relative_to(EXP_DIR))

        try:
            r = requests.get(url, headers=HEADERS, timeout=10)
            if r.status_code == 200 and "Index Name" in r.text:
                if not target_csv.exists():
                    target_csv.write_bytes(r.content)
                    sha_manifest[rel] = {
                        "sha256": hashlib.sha256(r.content).hexdigest(),
                        "source": url,
                        "acquired_utc": datetime.now(timezone.utc).isoformat(),
                    }
                probe_log["dates"][d] = {
                    "status": "ACTIVE_NSE_SESSION",
                    "http_status": 200,
                    "url": url,
                    "raw_file": rel,
                    "is_suspect_eq_zero_vol": d in suspect_holiday_dates,
                }
            elif r.status_code == 404:
                probe_log["dates"][d] = {
                    "status": "CONFIRMED_NSE_HOLIDAY_404",
                    "http_status": 404,
                    "url": url,
                    "is_suspect_eq_zero_vol": d in suspect_holiday_dates,
                }
            else:
                probe_log["dates"][d] = {
                    "status": f"HTTP_{r.status_code}",
                    "http_status": r.status_code,
                    "url": url,
                    "is_suspect_eq_zero_vol": d in suspect_holiday_dates,
                }
            fetched_count += 1
            time.sleep(0.06)
        except Exception as exc:
            probe_log["dates"][d] = {
                "status": "ERROR",
                "error": f"{type(exc).__name__}: {str(exc)[:120]}",
                "url": url,
            }

    _save_json(SHA_MANIFEST_PATH, sha_manifest)
    _save_json(CALENDAR_AUDIT_PATH, probe_log)
    confirmed_holidays = [d for d, info in probe_log["dates"].items() if info.get("status") == "CONFIRMED_NSE_HOLIDAY_404"]
    active_patched = [d for d, info in probe_log["dates"].items() if info.get("status") == "ACTIVE_NSE_SESSION"]
    print(f"NSE Calendar Probe complete: fetched={fetched_count}, cached={cached_count} | "
          f"confirmed_holidays_404={len(confirmed_holidays)} | active_nse_sessions_200={len(active_patched)}")


if __name__ == "__main__":
    main()
