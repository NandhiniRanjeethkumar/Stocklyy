"""
audit_data_sufficiency.py
=========================
Phase A read-only audit for Task 12.37.
Strictly filters all input CSVs at load time to Date <= MAX_ALLOWED_DEV_DATE ('2022-06-24')
so permanently closed TEST data (2022-07-04..2023-12-29) and PURGE_2 are NEVER accessed.
"""

from __future__ import annotations

import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

MAX_ALLOWED_DEV_DATE = "2022-06-24"

EXP_DIR = Path(__file__).resolve().parent
ML_DIR = EXP_DIR.parents[1]
ACQ_DIR = ML_DIR / "experiments" / "task12_8_multistock_acquisition"
RAW_DIR = ACQ_DIR / "raw"
PROC_DIR = ACQ_DIR / "processed"
OUT_JSON = EXP_DIR / "phase_a_audit_summary.json"


def _load_bounded(path: Path, date_col: str = "Date") -> pd.DataFrame:
    df = pd.read_csv(path)
    df[date_col] = pd.to_datetime(df[date_col]).dt.strftime("%Y-%m-%d")
    df = df.loc[df[date_col] <= MAX_ALLOWED_DEV_DATE].copy()
    assert df[date_col].max() <= MAX_ALLOWED_DEV_DATE, f"Boundary violation in {path.name}"
    return df


def main() -> None:
    adj = _load_bounded(PROC_DIR / "adjusted_stock_data.csv")
    splits = _load_bounded(RAW_DIR / "raw_splits.csv")
    divs = _load_bounded(RAW_DIR / "raw_dividends.csv")
    nsei = _load_bounded(RAW_DIR / "raw_NSEI.csv")
    vix = _load_bounded(RAW_DIR / "raw_INDIAVIX.csv")
    macro = _load_bounded(RAW_DIR / "raw_macro_data.csv")

    raw_frames = []
    for p in sorted(RAW_DIR.glob("raw_*_NS.csv")):
        r = _load_bounded(p)
        raw_frames.append(r)
    raw_all = pd.concat(raw_frames, ignore_index=True)

    symbols = sorted(adj["Symbol"].unique().tolist())
    assert len(symbols) == 10

    # Per-symbol audit on adjusted_stock_data.csv (<= 2022-06-24)
    per_symbol = []
    master_dates = sorted(adj["Date"].unique().tolist())
    master_set = set(master_dates)

    for sym in symbols:
        sub = adj[adj["Symbol"] == sym].sort_values("Date").reset_index(drop=True)
        train_sub = sub[(sub["Date"] >= "2014-01-02") & (sub["Date"] <= "2020-12-31")]
        purge1_sub = sub[(sub["Date"] >= "2021-01-01") & (sub["Date"] <= "2021-01-07")]
        val_sub = sub[(sub["Date"] >= "2021-01-08") & (sub["Date"] <= "2022-06-24")]
        warmup_sub = sub[sub["Date"] < "2014-01-02"]

        nan_counts = {
            c: int(sub[c].isna().sum())
            for c in ["Open", "High", "Low", "Close", "Volume"]
            if c in sub.columns
        }
        zero_vol = int((sub["Volume"] <= 0).sum()) if "Volume" in sub.columns else -1
        bad_ohlc = int(((sub["Low"] > sub["High"]) | (sub["Close"] <= 0)).sum())
        missing_vs_master = len(master_set - set(sub["Date"]))
        dup_dates = int(sub["Date"].duplicated().sum())

        adj_col = "Close" if "Close" in sub.columns else "Adj Close"
        rets = np.log(sub[adj_col] / sub[adj_col].shift(1)).dropna()
        extreme_moves = int((rets.abs() > 0.15).sum())

        sym_splits = splits[splits["Symbol"] == sym]
        sym_divs = divs[divs["Symbol"] == sym]

        # Also check raw unadjusted jump vs adjusted return on split dates
        raw_sym = raw_all[raw_all["Symbol"] == sym].sort_values("Date").set_index("Date")
        adj_sym = sub.set_index("Date")
        split_checks = []
        for _, sp in sym_splits.iterrows():
            d = sp["Date"]
            ratio = float(sp["Split_Ratio"])
            prev_dates = [x for x in raw_sym.index if x < d]
            if d in raw_sym.index and d in adj_sym.index and prev_dates:
                d_prev = prev_dates[-1]
                raw_ratio = float(raw_sym.loc[d_prev, "Close"] / raw_sym.loc[d, "Close"])
                adj_ret = float((adj_sym.loc[d, adj_col] / adj_sym.loc[d_prev, adj_col]) - 1.0)
                split_checks.append(
                    {
                        "date": d,
                        "split_ratio": ratio,
                        "raw_prev_over_curr": round(raw_ratio, 4),
                        "adj_day_return": round(adj_ret, 4),
                    }
                )

        per_symbol.append(
            {
                "symbol": sym,
                "total_rows_le_cutoff": int(len(sub)),
                "warmup_2013_rows": int(len(warmup_sub)),
                "train_rows": int(len(train_sub)),
                "purge1_rows": int(len(purge1_sub)),
                "val_rows": int(len(val_sub)),
                "min_date": str(sub["Date"].min()),
                "max_date": str(sub["Date"].max()),
                "duplicate_dates": dup_dates,
                "missing_vs_master_calendar": int(missing_vs_master),
                "nan_counts": nan_counts,
                "zero_volume_days": zero_vol,
                "bad_ohlc_rows": bad_ohlc,
                "daily_abs_logret_gt_15pct": extreme_moves,
                "splits_le_cutoff": int(len(sym_splits)),
                "dividends_le_cutoff": int(len(sym_divs)),
                "split_continuity_checks": split_checks,
            }
        )

    # Check raw vs adjusted schema
    adj_cols = adj.columns.tolist()
    raw_cols = raw_all.columns.tolist()

    # Check NSEI & VIX alignment against master equity dates
    nsei_sorted = nsei.sort_values("Date")
    vix_sorted = vix.sort_values("Date")
    nsei_dates = set(nsei_sorted["Date"])
    vix_dates = set(vix_sorted["Date"])

    nsei_dev = nsei_sorted[nsei_sorted["Date"] >= "2014-01-02"].copy()
    vix_dev = vix_sorted[vix_sorted["Date"] >= "2014-01-02"].copy()
    nsei_dev["log_ret"] = np.log(nsei_dev["Close"] / nsei_dev["Close"].shift(1))
    nsei_dev["vol_20d_ann"] = nsei_dev["log_ret"].rolling(20).std() * np.sqrt(252) * 100.0
    nsei_dev["cum_max"] = nsei_dev["Close"].cummax()
    nsei_dev["drawdown_pct"] = (nsei_dev["Close"] / nsei_dev["cum_max"] - 1.0) * 100.0

    # Yearly breakdown on modeling dev window (2014-01-02 .. 2022-06-24)
    nsei_dev["Year"] = nsei_dev["Date"].str[:4]
    vix_dev["Year"] = vix_dev["Date"].str[:4]
    yearly_regime = []
    for yr, grp in nsei_dev.groupby("Year"):
        v_grp = vix_dev[vix_dev["Year"] == yr]
        ret_yr = (float(grp["Close"].iloc[-1]) / float(grp["Close"].iloc[0]) - 1.0) * 100.0
        # max drawdown inside year
        yr_dd = ((grp["Close"] / grp["Close"].cummax()) - 1.0).min() * 100.0
        ann_vol = float(grp["log_ret"].std() * np.sqrt(252) * 100.0)
        vix_mean = float(v_grp["Close"].mean()) if len(v_grp) else None
        vix_max = float(v_grp["Close"].max()) if len(v_grp) else None
        yearly_regime.append(
            {
                "year": yr,
                "sessions": int(len(grp)),
                "nsei_return_pct": round(ret_yr, 2),
                "nsei_intraperiod_max_dd_pct": round(float(yr_dd), 2),
                "nsei_realized_ann_vol_pct": round(ann_vol, 2),
                "vix_mean": round(vix_mean, 2) if vix_mean is not None else None,
                "vix_max": round(vix_max, 2) if vix_max is not None else None,
            }
        )

    # Check raw_NS vs adjusted gaps on master calendar
    dev_master = [d for d in master_dates if d >= "2014-01-02"]
    nsei_missing_master = sorted(list(master_set - nsei_dates))
    vix_missing_master = sorted(list(master_set - vix_dates))
    nsei_missing_dev = sorted(list(set(dev_master) - nsei_dates))
    vix_missing_dev = sorted(list(set(dev_master) - vix_dates))

    # Zero-volume audit across symbols
    zero_vol_rows = adj[adj["Volume"] <= 0][["Date", "Symbol", "Volume", "Close"]]
    zero_vol_dates = sorted(zero_vol_rows["Date"].unique().tolist())

    # Sector index check in repo
    raw_files = sorted([p.name for p in RAW_DIR.glob("*.csv")])

    # Regime distribution on WF-Fold 3 / Dev using Phase A definition
    summary = {
        "max_allowed_dev_date": MAX_ALLOWED_DEV_DATE,
        "adjusted_columns": adj_cols,
        "raw_columns": raw_cols,
        "raw_csv_files": raw_files,
        "num_companies": len(symbols),
        "symbols": symbols,
        "total_adjusted_rows_le_cutoff": int(len(adj)),
        "total_master_sessions_le_cutoff": int(len(master_dates)),
        "master_min_date": str(master_dates[0]),
        "master_max_date": str(master_dates[-1]),
        "modeling_dev_sessions_2014_to_cutoff": int(len(dev_master)),
        "nsei_audit": {
            "total_rows_le_cutoff": int(len(nsei)),
            "min_date": str(nsei_sorted["Date"].min()),
            "max_date": str(nsei_sorted["Date"].max()),
            "missing_dates_vs_master_all": int(len(nsei_missing_master)),
            "missing_dates_vs_dev_2014_plus": int(len(nsei_missing_dev)),
            "sample_missing_dev_dates": nsei_missing_dev,
            "zero_volume_rows": int((nsei["Volume"] <= 0).sum()) if "Volume" in nsei.columns else None,
            "nan_close_rows": int(nsei["Close"].isna().sum()),
        },
        "indiavix_audit": {
            "total_rows_le_cutoff": int(len(vix)),
            "min_date": str(vix_sorted["Date"].min()),
            "max_date": str(vix_sorted["Date"].max()),
            "missing_dates_vs_master_all": int(len(vix_missing_master)),
            "missing_dates_vs_dev_2014_plus": int(len(vix_missing_dev)),
            "sample_missing_dev_dates": vix_missing_dev[:10],
            "zero_volume_rows": int((vix["Volume"] <= 0).sum()) if "Volume" in vix.columns else None,
            "nan_close_rows": int(vix["Close"].isna().sum()),
            "vix_min": round(float(vix_dev["Close"].min()), 2),
            "vix_median": round(float(vix_dev["Close"].median()), 2),
            "vix_p95": round(float(vix_dev["Close"].quantile(0.95)), 2),
            "vix_max": round(float(vix_dev["Close"].max()), 2),
        },
        "macro_file_columns": macro.columns.tolist(),
        "sector_index_files_present": False,
        "total_splits_le_cutoff": int(len(splits)),
        "total_dividends_le_cutoff": int(len(divs)),
        "zero_volume_unique_dates": zero_vol_dates,
        "zero_volume_total_rows": int(len(zero_vol_rows)),
        "yearly_nsei_vix_regimes": yearly_regime,
        "per_symbol": per_symbol,
    }

    OUT_JSON.write_text(json.dumps(summary, indent=2))
    print(f"Wrote {OUT_JSON}")
    print(json.dumps({k: v for k, v in summary.items() if k != "per_symbol"}, indent=2))


if __name__ == "__main__":
    main()
