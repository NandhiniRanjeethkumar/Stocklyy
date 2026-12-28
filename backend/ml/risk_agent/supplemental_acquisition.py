"""
supplemental_acquisition.py
===========================
Reproducible supplemental dataset verification, acquisition, licensing audit,
and causal preprocessing for Task 15.2 (Risk Analysis Agent).

Sources handled:
  1. RBI Handbook of Statistics on Indian Economy (Public Good with Attribution):
       - Table 40: Exact event-dated Policy Repo Rate, Reverse Repo, Bank Rate, CRR, SLR
       - Table 103: Central Government Dated Securities Weighted Average Yield (FY lagged)
       - Table 133 & Table 205: RBI/FBIL INR/USD Reference Rates (FY lagged + Monthly Jan-May 2022)
     Strictly filtered to available_date <= 2022-06-24.
  2. Mendeley Corporate Default Financial Dataset (DOI: 10.17632/rv93tnjnr8.1, CC BY 4.0)
  3. IBBI Quarterly Insolvency Statistical Annex (Public Regulatory Disclosure)
  4. US Market Research Benchmark (attempted via yfinance; documented as NOT_AVAILABLE if
     network/TLS connection fails; zero FRED API ingestion and zero fabricated values).
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
import pandas as pd
import requests
import yfinance as yf

from .config import MAX_ALLOWED_DEV_DATE, PROCESSED_DATA_DIR, RAW_DATA_DIR, TRADING_DAYS_PER_YEAR

MENDELEY_API_URL = "https://data.mendeley.com/public-api/datasets/rv93tnjnr8"
MENDELEY_DOI = "10.17632/rv93tnjnr8.1"
IBBI_ANNEX_URL = (
    "https://ibbi.gov.in/uploads/publication/2023-05-22-112937-wu081-fc0acad96a898f9768945e95c640c890.xlsx"
)
RBI_TABLE_URLS = {
    "rbi_table_40_policy_rates.xlsx": (
        "https://rbidocs.rbi.org.in/rdocs/Publications/DOCs/40T_HBIE31072026FF3E894445944DA8A3C011F1653F999A.XLSX"
    ),
    "rbi_table_103_gsec_rates.xlsx": (
        "https://rbidocs.rbi.org.in/rdocs/Publications/DOCs/103T_HBIE31072026CBC674A00A3E4C7493E30BDC92E2E0DA.XLSX"
    ),
    "rbi_table_133_fx_fedai.xlsx": (
        "https://rbidocs.rbi.org.in/rdocs/Publications/DOCs/133T_HBIE3107202637939AFB4EE946719F742BEB8AEC5E18.XLSX"
    ),
    "rbi_table_205_monthly_fx.xlsx": (
        "https://rbidocs.rbi.org.in/rdocs/Publications/DOCs/205T_HBIE31072026B40F14BA1C1C40C9B8FDC62949CCB66B.XLSX"
    ),
}

US_BENCHMARKS = ["^GSPC", "^IXIC", "^VIX", "^TNX"]
US_EQUITIES = ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "JPM", "XOM", "JNJ"]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _excel_serial_to_date(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if not s:
        return None
    try:
        num = float(s)
        if 20000 <= num <= 70000:
            dt = datetime(1899, 12, 30) + timedelta(days=int(round(num)))
            return dt.strftime("%Y-%m-%d")
    except ValueError:
        pass
    try:
        dt = pd.to_datetime(s, errors="coerce")
        if pd.notna(dt):
            return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    return None


def _to_float_or_nan(val: Any) -> float:
    s = str(val or "").strip().replace(",", "")
    if not s or s in {"-", "NA", "NC", "Nil", "nil"}:
        return np.nan
    try:
        return float(s)
    except ValueError:
        return np.nan


def _parse_all_xlsx_sheets(xlsx_path: Path) -> Dict[str, List[List[str]]]:
    """Pure-Python OpenXML (.xlsx) reader returning {sheet_name: rows}."""
    ns = {
        "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
        "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    }
    sheets_data: Dict[str, List[List[str]]] = {}
    with zipfile.ZipFile(xlsx_path, "r") as z:
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        rel_map = {el.attrib["Id"]: el.attrib["Target"] for el in rels}

        shared: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            sr = ET.fromstring(z.read("xl/sharedStrings.xml"))
            for si in sr.findall("main:si", ns):
                shared.append(
                    "".join(
                        t.text or ""
                        for t in si.iter(
                            "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
                        )
                    )
                )

        for s in wb.findall(".//main:sheet", ns):
            sname = str(s.attrib.get("name", "")).strip()
            rid = s.attrib.get(
                "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
            )
            if not rid or rid not in rel_map:
                continue
            target = "xl/" + rel_map[rid].lstrip("/")
            if target not in z.namelist():
                continue
            root = ET.fromstring(z.read(target))
            rows_out: List[List[str]] = []
            for row in root.findall(".//main:sheetData/main:row", ns):
                vals: List[str] = []
                for c in row.findall("main:c", ns):
                    t = c.attrib.get("t", "")
                    v = c.find("main:v", ns)
                    isel = c.find("main:is", ns)
                    if t == "s" and v is not None:
                        vals.append(shared[int(v.text)].strip())
                    elif t == "inlineStr" and isel is not None:
                        vals.append(
                            "".join(
                                x.text or ""
                                for x in isel.iter(
                                    "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"
                                )
                            ).strip()
                        )
                    elif v is not None:
                        vals.append((v.text or "").strip())
                    else:
                        vals.append("")
                rows_out.append(vals)
            sheets_data[sname] = rows_out
    return sheets_data


def _fy_to_causal_available_date(fy_str: str) -> Optional[str]:
    """Convert '2021-22' -> '2022-04-01' (strictly after March 31 FY close)."""
    s = str(fy_str or "").strip()
    if len(s) != 7 or s[4] != "-" or not s[:4].isdigit() or not s[5:].isdigit():
        return None
    start_year = int(s[:4])
    end_year = start_year + 1
    return f"{end_year:04d}-04-01"


def acquire_and_process_rbi_dbie(
    raw_dir: Path = RAW_DATA_DIR / "rbi_dbie",
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> Dict[str, Any]:
    """
    Download/verify RBI Handbook of Statistics workbooks and construct causal
    macro series (`rbi_repo_rate`, `rbi_bank_rate`, `rbi_crr`, `rbi_slr`,
    `gsec_weighted_avg_yield_pct`, `inr_usd_rate`) bounded strictly to <= 2022-06-24.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    proc_csv = processed_dir / "rbi_macro_dev.csv"
    dl_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    raw_files: Dict[str, Path] = {}
    blocked: List[str] = []

    for fname, url in RBI_TABLE_URLS.items():
        dest = raw_dir / fname
        if not dest.exists():
            try:
                resp = requests.get(url, timeout=30)
                if resp.status_code != 200 or not resp.content.startswith(b"PK"):
                    blocked.append(f"{fname}: HTTP {resp.status_code} non-XLSX")
                    continue
                dest.write_bytes(resp.content)
            except Exception as exc:
                blocked.append(f"{fname}: {exc}")
                continue
        raw_files[fname] = dest

    if not raw_files:
        return {
            "dataset_id": "rbi_dbie_macro_indicators",
            "title": "RBI Handbook of Statistics — Macro Indicators",
            "source_url": "https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20Economy",
            "download_date_utc": dl_date,
            "status": "NOT_AVAILABLE",
            "reason": "; ".join(blocked),
        }

    # 1. Parse Table 40 (Policy Rates across all sheets)
    policy_rows: List[Dict[str, Any]] = []
    if "rbi_table_40_policy_rates.xlsx" in raw_files:
        t40_sheets = _parse_all_xlsx_sheets(raw_files["rbi_table_40_policy_rates.xlsx"])
        for rows in t40_sheets.values():
            for row in rows:
                if len(row) < 8:
                    continue
                dt = _excel_serial_to_date(row[0])
                if not dt or dt > MAX_ALLOWED_DEV_DATE:
                    continue
                policy_rows.append(
                    {
                        "Date": dt,
                        "rbi_bank_rate": _to_float_or_nan(row[1]),
                        "rbi_repo_rate": _to_float_or_nan(row[2]),
                        "rbi_reverse_repo_rate": _to_float_or_nan(row[3]),
                        "rbi_crr": _to_float_or_nan(row[6]),
                        "rbi_slr": _to_float_or_nan(row[7]),
                    }
                )
    df_pol = pd.DataFrame(policy_rows)
    if not df_pol.empty:
        df_pol = df_pol.sort_values("Date").drop_duplicates("Date", keep="last")
        # Step-function policy rates carry forward monotonically across RBI announcement dates
        for col in ("rbi_bank_rate", "rbi_repo_rate", "rbi_reverse_repo_rate", "rbi_crr", "rbi_slr"):
            df_pol[col] = df_pol[col].ffill()

    # 2. Parse Table 103 (FY Weighted Avg Central G-Sec Yield, lagged to YYYY-04-01 <= 2022-06-24)
    gsec_rows: List[Dict[str, Any]] = []
    if "rbi_table_103_gsec_rates.xlsx" in raw_files:
        t103_sheets = _parse_all_xlsx_sheets(raw_files["rbi_table_103_gsec_rates.xlsx"])
        for rows in t103_sheets.values():
            for row in rows:
                if len(row) < 3:
                    continue
                avail_dt = _fy_to_causal_available_date(row[0])
                if not avail_dt or avail_dt > MAX_ALLOWED_DEV_DATE:
                    continue
                gsec_rows.append(
                    {
                        "Date": avail_dt,
                        "gsec_weighted_avg_yield_pct": _to_float_or_nan(row[2]),
                    }
                )
    df_gsec = pd.DataFrame(gsec_rows)
    if not df_gsec.empty:
        df_gsec = df_gsec.sort_values("Date").drop_duplicates("Date", keep="last")

    # 3. Parse Table 133 (FY INR/USD End-Year lagged YYYY-04-01) + Table 205 (Jan-May 2022 monthly)
    fx_rows: List[Dict[str, Any]] = []
    if "rbi_table_133_fx_fedai.xlsx" in raw_files:
        t133_sheets = _parse_all_xlsx_sheets(raw_files["rbi_table_133_fx_fedai.xlsx"])
        for rows in t133_sheets.values():
            for row in rows:
                if len(row) < 5:
                    continue
                avail_dt = _fy_to_causal_available_date(row[0])
                if not avail_dt or avail_dt > MAX_ALLOWED_DEV_DATE:
                    continue
                rate = _to_float_or_nan(row[4])  # US Dollar End-year rate
                if np.isfinite(rate):
                    fx_rows.append({"Date": avail_dt, "inr_usd_rate": rate})

    if "rbi_table_205_monthly_fx.xlsx" in raw_files:
        month_ends = {
            "Jan": ("01", "31"),
            "Feb": ("02", "28"),
            "Mar": ("03", "31"),
            "Apr": ("04", "30"),
            "May": ("05", "31"),
            "Jun": ("06", "30"),
        }
        t205_sheets = _parse_all_xlsx_sheets(raw_files["rbi_table_205_monthly_fx.xlsx"])
        for rows in t205_sheets.values():
            cur_year = None
            for row in rows:
                c0 = str(row[0]).strip() if row else ""
                if c0.isdigit() and len(c0) == 4:
                    cur_year = c0
                    continue
                if cur_year == "2022" and c0 in month_ends and len(row) >= 5:
                    mm, dd = month_ends[c0]
                    dt = f"2022-{mm}-{dd}"
                    if dt <= MAX_ALLOWED_DEV_DATE:
                        rate = _to_float_or_nan(row[4])
                        if np.isfinite(rate):
                            fx_rows.append({"Date": dt, "inr_usd_rate": rate})

    df_fx = pd.DataFrame(fx_rows)
    if not df_fx.empty:
        df_fx = df_fx.sort_values("Date").drop_duplicates("Date", keep="last").reset_index(drop=True)
        df_fx["inr_usd_period_chg_pct"] = df_fx["inr_usd_rate"] / df_fx["inr_usd_rate"].shift(1) - 1.0

    # Combine unified RBI macro timeline strictly <= 2022-06-24 without bfill
    all_dates = sorted(
        set(df_pol["Date"].tolist() if not df_pol.empty else [])
        | set(df_gsec["Date"].tolist() if not df_gsec.empty else [])
        | set(df_fx["Date"].tolist() if not df_fx.empty else [])
    )
    macro_df = pd.DataFrame({"Date": all_dates})
    for sub in (df_pol, df_gsec, df_fx):
        if not sub.empty:
            macro_df = macro_df.merge(sub, on="Date", how="left")
    macro_df = macro_df.sort_values("Date").reset_index(drop=True)
    for col in [c for c in macro_df.columns if c != "Date"]:
        macro_df[col] = macro_df[col].ffill()

    macro_df = macro_df[macro_df["Date"] <= MAX_ALLOWED_DEV_DATE].reset_index(drop=True)
    macro_df.to_csv(proc_csv, index=False)

    return {
        "dataset_id": "rbi_dbie_macro_indicators",
        "title": "RBI Handbook of Statistics: Policy Repo Rate, Central G-Sec Yield & INR/USD (Pre-Cutoff)",
        "source_url": "https://www.rbi.org.in/Scripts/AnnualPublications.aspx?head=Handbook%20of%20Statistics%20on%20Indian%20Economy",
        "download_date_utc": dl_date,
        "status": "AVAILABLE" if not blocked else "PARTIAL",
        "license": "Open Public Good — Reserve Bank of India (Database on Indian Economy); free for analysis with attribution to RBI",
        "commercial_permitted": True,
        "raw_files": {k: str(v) for k, v in raw_files.items()},
        "raw_sha256": {k: sha256_file(v) for k, v in raw_files.items()},
        "processed_path": str(proc_csv),
        "processed_sha256": sha256_file(proc_csv),
        "cleaned_rows": int(len(macro_df)),
        "columns": list(macro_df.columns),
        "date_range": f"{macro_df['Date'].min()} .. {macro_df['Date'].max()}" if not macro_df.empty else "N/A",
        "missing_cells": int(macro_df.isna().sum().sum()),
        "blocked": blocked,
        "note": (
            "Annual FY series (Table 103 G-Sec yield & Table 133 INR/USD) lagged causally to YYYY-04-01; "
            "Policy Repo Rate (Table 40) mapped on exact Effective Dates; Table 205 gives monthly Jan-May 2022 FX. "
            "Zero FRED API usage and zero bfill."
        ),
    }


def acquire_and_process_mendeley(
    raw_dir: Path = RAW_DATA_DIR / "mendeley_default",
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> Dict[str, Any]:
    """Acquire/verify Mendeley Corporate Default Financial Dataset (CC BY 4.0)."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    raw_csv = raw_dir / "Company_Data.csv"
    proc_csv = processed_dir / "mendeley_corporate_default_cleaned.csv"

    expected_sha = "c1e7ce805760f0e91c23cd2e04f1cff9429d7e669a647e06f85247d499b1c249"
    license_name = "CC BY 4.0"
    download_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not raw_csv.exists():
        meta_resp = requests.get(MENDELEY_API_URL, timeout=25)
        meta_resp.raise_for_status()
        meta = meta_resp.json()
        license_name = ((meta.get("data_licence") or {}).get("short_name")) or "CC BY 4.0"
        finfo = (meta.get("files") or [])[0]
        dl_url = finfo["content_details"]["download_url"]
        expected_sha = finfo["content_details"].get("sha256_hash")
        dl_resp = requests.get(dl_url, timeout=90, allow_redirects=True)
        dl_resp.raise_for_status()
        raw_csv.write_bytes(dl_resp.content)

    actual_sha = sha256_file(raw_csv)
    df = pd.read_csv(raw_csv)
    raw_rows = int(len(df))
    exact_dups = int(df.duplicated().sum())
    df_clean = df.drop_duplicates().reset_index(drop=True)
    missing_cells = int(df_clean.isna().sum().sum())
    df_clean.to_csv(proc_csv, index=False)

    return {
        "dataset_id": "mendeley_corporate_default",
        "title": "Corporate Default Financial Dataset",
        "doi": MENDELEY_DOI,
        "source_url": "https://data.mendeley.com/datasets/rv93tnjnr8/1",
        "download_date_utc": download_date,
        "status": "AVAILABLE",
        "license": license_name,
        "commercial_permitted": True,
        "permitted_use": "Share, copy, and adapt with attribution (CC BY 4.0).",
        "raw_path": str(raw_csv),
        "raw_sha256": actual_sha,
        "expected_sha256_verified": bool(expected_sha == actual_sha),
        "processed_path": str(proc_csv),
        "processed_sha256": sha256_file(proc_csv),
        "raw_rows": raw_rows,
        "cleaned_rows": int(len(df_clean)),
        "exact_duplicates_removed": exact_dups,
        "columns": list(df_clean.columns),
        "missing_cells": missing_cells,
        "date_range": "Time-agnostic cross-section (no Date column; isolated from equity time-series folds)",
        "default_rate_pct": round(float(df_clean["Risk"].mean() * 100.0), 2) if "Risk" in df_clean else None,
    }


def acquire_and_process_ibbi(
    raw_dir: Path = RAW_DATA_DIR / "ibbi_insolvency",
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> Dict[str, Any]:
    """Acquire IBBI Quarterly Newsletter Excel and extract <= 2022-06-24 debtor records."""
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    raw_xlsx = raw_dir / "ibbi_qtr_2023_01_03_annex.xlsx"
    proc_csv = processed_dir / "ibbi_insolvency_dev.csv"
    download_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not raw_xlsx.exists():
        resp = requests.get(IBBI_ANNEX_URL, timeout=60)
        resp.raise_for_status()
        if not resp.content.startswith(b"PK"):
            return {
                "dataset_id": "ibbi_insolvency_records",
                "source_url": IBBI_ANNEX_URL,
                "status": "NOT_AVAILABLE",
                "reason": "Downloaded file is not a valid XLSX archive",
            }
        raw_xlsx.write_bytes(resp.content)

    raw_sha = sha256_file(raw_xlsx)
    sheets = _parse_all_xlsx_sheets(raw_xlsx)
    records: List[Dict[str, Any]] = []

    for row in sheets.get("Table 5", []):
        if len(row) >= 10 and row[0].isdigit():
            comm_dt = _excel_serial_to_date(row[3])
            appr_dt = _excel_serial_to_date(row[4])
            if appr_dt and appr_dt <= MAX_ALLOWED_DEV_DATE:
                records.append(
                    {
                        "source_table": "Table 5: Resolution Plans",
                        "company_name": row[1].strip(),
                        "process_outcome": "RESOLUTION_APPROVED",
                        "commencement_date": comm_dt,
                        "event_date": appr_dt,
                        "initiated_by": row[5].strip(),
                        "admitted_claims_inr_cr": _to_float_or_nan(row[6]),
                        "liquidation_value_inr_cr": _to_float_or_nan(row[7]),
                        "realisable_or_sale_inr_cr": _to_float_or_nan(row[9]),
                    }
                )

    for row in sheets.get("Table 9", []):
        if len(row) >= 8 and row[0].isdigit():
            liq_dt = _excel_serial_to_date(row[2])
            close_dt = _excel_serial_to_date(row[7])
            if close_dt and close_dt <= MAX_ALLOWED_DEV_DATE:
                records.append(
                    {
                        "source_table": "Table 9: Closed Liquidations",
                        "company_name": row[1].strip(),
                        "process_outcome": "LIQUIDATION_CLOSED",
                        "commencement_date": liq_dt,
                        "event_date": close_dt,
                        "initiated_by": None,
                        "admitted_claims_inr_cr": _to_float_or_nan(row[3]),
                        "liquidation_value_inr_cr": _to_float_or_nan(row[4]),
                        "realisable_or_sale_inr_cr": _to_float_or_nan(row[5]),
                    }
                )

    df_ibbi = pd.DataFrame(records)
    if not df_ibbi.empty:
        df_ibbi = df_ibbi.sort_values(["event_date", "company_name"]).reset_index(drop=True)
    df_ibbi.to_csv(proc_csv, index=False)

    return {
        "dataset_id": "ibbi_insolvency_records",
        "title": "IBBI Corporate Insolvency & Liquidation Records (Pre-Cutoff Filtered)",
        "source_url": IBBI_ANNEX_URL,
        "download_date_utc": download_date,
        "status": "AVAILABLE",
        "license": "IBBI Public Regulatory Disclosure (Attribution: Insolvency and Bankruptcy News, Jan-Mar 2023, Vol. 26)",
        "commercial_permitted": "Attribution required; informational regulatory disclosure",
        "raw_path": str(raw_xlsx),
        "raw_sha256": raw_sha,
        "processed_path": str(proc_csv),
        "processed_sha256": sha256_file(proc_csv),
        "cleaned_rows": int(len(df_ibbi)),
        "columns": list(df_ibbi.columns),
        "missing_cells": int(df_ibbi.isna().sum().sum()) if not df_ibbi.empty else 0,
        "date_range": (
            f"{df_ibbi['event_date'].min()} .. {df_ibbi['event_date'].max()}"
            if not df_ibbi.empty
            else "N/A"
        ),
        "note": "Filtered strictly to event_date <= 2022-06-24 from raw annex to prevent future insolvency leakage.",
    }


def _fetch_yf_history_pre_cutoff(symbol: str, start: str = "2010-01-01") -> pd.DataFrame:
    df = yf.download(
        symbol,
        start=start,
        end="2022-06-25",
        auto_adjust=False,
        actions=True,
        progress=False,
    )
    if df is None or df.empty:
        return pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    df = df.reset_index()
    df["Date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")
    df = df[df["Date"] <= MAX_ALLOWED_DEV_DATE].copy()
    df["Symbol"] = symbol
    return df


def acquire_and_process_us_market_research(
    raw_dir: Path = RAW_DATA_DIR / "us_market_research",
    processed_dir: Path = PROCESSED_DATA_DIR,
) -> Dict[str, Any]:
    """
    Attempt lightweight US market benchmark acquisition via yfinance (<= 2022-06-24).
    If Yahoo Finance resets/blocks connections, explicitly returns NOT_AVAILABLE
    without inventing data or falling back to FRED API.
    """
    raw_dir.mkdir(parents=True, exist_ok=True)
    processed_dir.mkdir(parents=True, exist_ok=True)
    raw_us_csv = raw_dir / "us_benchmark_and_equities_raw_dev.csv"
    proc_us_csv = processed_dir / "us_market_risk_dev.csv"
    dl_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    if not raw_us_csv.exists():
        us_frames = []
        for sym in US_BENCHMARKS + US_EQUITIES:
            try:
                frame = _fetch_yf_history_pre_cutoff(sym)
                if not frame.empty:
                    us_frames.append(frame)
            except Exception:
                continue
        if not us_frames:
            return {
                "dataset_id": "us_market_research_dev",
                "title": "Lightweight US Market Benchmarks & Sample Equities (yfinance, <= 2022-06-24)",
                "source_url": "Yahoo Finance via yfinance (zero FRED API used)",
                "download_date_utc": dl_date,
                "status": "NOT_AVAILABLE",
                "license": "yfinance (Apache-2.0 client); Yahoo endpoints strictly research-only",
                "commercial_permitted": False,
                "reason": "Yahoo Finance TLS/HTTP endpoints returned connection reset / no price data during acquisition; not fabricated.",
            }
        pd.concat(us_frames, ignore_index=True).to_csv(raw_us_csv, index=False)

    us_raw = pd.read_csv(raw_us_csv)
    assert us_raw["Date"].max() <= MAX_ALLOWED_DEV_DATE
    us_raw["Date"] = pd.to_datetime(us_raw["Date"])
    us_raw = us_raw.drop_duplicates(["Symbol", "Date"]).sort_values(["Symbol", "Date"]).reset_index(drop=True)
    prev_adj = us_raw.groupby("Symbol")["Adj Close"].shift(1)
    us_raw["log_ret_1d"] = np.where(
        (us_raw["Adj Close"] > 0) & (prev_adj > 0),
        np.log(us_raw["Adj Close"] / prev_adj),
        np.nan,
    )
    us_raw["rv_20d_ann"] = np.sqrt(
        (us_raw["log_ret_1d"] ** 2)
        .groupby(us_raw["Symbol"])
        .transform(lambda s: s.rolling(20, min_periods=20).mean())
        * TRADING_DAYS_PER_YEAR
    )
    us_raw["Date"] = us_raw["Date"].dt.strftime("%Y-%m-%d")
    us_raw.to_csv(proc_us_csv, index=False)

    return {
        "dataset_id": "us_market_research_dev",
        "title": "Lightweight US Market Benchmarks & Sample Equities (<= 2022-06-24)",
        "source_url": "Yahoo Finance via yfinance (Date <= 2022-06-24; zero FRED API used)",
        "download_date_utc": dl_date,
        "status": "AVAILABLE",
        "license": "yfinance (Apache-2.0 client); Yahoo data strictly personal/non-commercial offline research only",
        "commercial_permitted": False,
        "raw_path": str(raw_us_csv),
        "raw_sha256": sha256_file(raw_us_csv),
        "processed_path": str(proc_us_csv),
        "processed_sha256": sha256_file(proc_us_csv),
        "cleaned_rows": int(len(us_raw)),
        "columns": list(us_raw.columns),
        "date_range": f"{us_raw['Date'].min()} .. {us_raw['Date'].max()}",
        "missing_cells": int(us_raw.isna().sum().sum()),
    }
