"""
Dataset Collection Script for Agent 4: Technical Analysis Agent
Collects multi-year historical OHLCV data across NSE, BSE, NASDAQ, and NYSE
using Yahoo Finance (yfinance API) and stores a validated, reproducible CSV dataset.

Also supports ingesting an external OHLCV CSV via `--csv <path>` for comparison.
"""

import argparse
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd
import yfinance as yf

# Ensure backend package is importable when running as script
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services.market_data_collection import format_ticker_for_market  # noqa: E402

DATA_DIR = Path(__file__).resolve().parent / "data"
DEFAULT_OUTPUT_CSV = DATA_DIR / "stock_technical_dataset.csv"
DEFAULT_METADATA_JSON = DATA_DIR / "dataset_metadata.json"

# Balanced multi-exchange universe across sectors & geographies
COLLECTION_UNIVERSE: List[Dict[str, str]] = [
    # NSE (India)
    {"ticker": "TCS", "market": "NSE"},
    {"ticker": "INFY", "market": "NSE"},
    {"ticker": "RELIANCE", "market": "NSE"},
    {"ticker": "HDFCBANK", "market": "NSE"},
    {"ticker": "ICICIBANK", "market": "NSE"},
    {"ticker": "WIPRO", "market": "NSE"},
    {"ticker": "SBIN", "market": "NSE"},
    {"ticker": "ITC", "market": "NSE"},
    # BSE (India)
    {"ticker": "LT", "market": "BSE"},
    {"ticker": "BHARTIARTL", "market": "BSE"},
    {"ticker": "SUNPHARMA", "market": "BSE"},
    {"ticker": "MARUTI", "market": "BSE"},
    # NASDAQ (US)
    {"ticker": "AAPL", "market": "NASDAQ"},
    {"ticker": "MSFT", "market": "NASDAQ"},
    {"ticker": "GOOGL", "market": "NASDAQ"},
    {"ticker": "AMZN", "market": "NASDAQ"},
    {"ticker": "NVDA", "market": "NASDAQ"},
    {"ticker": "META", "market": "NASDAQ"},
    {"ticker": "COST", "market": "NASDAQ"},
    {"ticker": "ADBE", "market": "NASDAQ"},
    # NYSE (US)
    {"ticker": "JPM", "market": "NYSE"},
    {"ticker": "V", "market": "NYSE"},
    {"ticker": "JNJ", "market": "NYSE"},
    {"ticker": "WMT", "market": "NYSE"},
]


def collect_yfinance_dataset(
    period: str = "5y",
    output_csv: Path = DEFAULT_OUTPUT_CSV,
    metadata_json: Path = DEFAULT_METADATA_JSON,
    universe: Optional[List[Dict[str, str]]] = None,
) -> pd.DataFrame:
    """Downloads, validates, and persists multi-exchange OHLCV history to CSV."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    stocks = universe or COLLECTION_UNIVERSE

    frames: List[pd.DataFrame] = []
    collected_tickers: List[str] = []
    failed_tickers: List[str] = []

    for item in stocks:
        ticker = item["ticker"].upper()
        market = item["market"].upper()
        yf_symbol = format_ticker_for_market(ticker, market)
        try:
            hist = yf.Ticker(yf_symbol).history(period=period, interval="1d", auto_adjust=True)
            if hist is None or hist.empty or len(hist) < 250:
                failed_tickers.append(f"{ticker}.{market}")
                continue

            df = hist.reset_index()
            date_col = "Date" if "Date" in df.columns else df.columns[0]
            df["Date"] = pd.to_datetime(df[date_col]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
            df = df[["Date", "Open", "High", "Low", "Close", "Volume"]].copy()
            df["Ticker"] = ticker
            df["Market"] = market
            df["YF_Symbol"] = yf_symbol

            # Basic integrity checks (drop NaNs, duplicates, negative prices)
            df = df.dropna(subset=["Date", "Open", "High", "Low", "Close"])
            df = df[(df["Close"] > 0) & (df["Open"] > 0) & (df["High"] >= df["Low"])]
            df = df.drop_duplicates(subset=["Date"], keep="last")
            df = df.sort_values("Date").reset_index(drop=True)

            if len(df) >= 250:
                frames.append(df)
                collected_tickers.append(f"{ticker} ({market})")
        except Exception as exc:
            print(f"[WARN] Skipped {yf_symbol}: {exc}")
            failed_tickers.append(f"{ticker}.{market}")

    if not frames:
        raise RuntimeError("No historical stock data could be collected from yfinance.")

    combined = pd.concat(frames, ignore_index=True)
    combined = combined.sort_values(["Market", "Ticker", "Date"]).reset_index(drop=True)
    combined.to_csv(output_csv, index=False)

    metadata = {
        "source": "Yahoo Finance (yfinance API)",
        "period": period,
        "collected_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_rows": int(len(combined)),
        "stock_count": len(collected_tickers),
        "stocks": collected_tickers,
        "failed": failed_tickers,
        "date_min": str(combined["Date"].min()),
        "date_max": str(combined["Date"].max()),
        "exchanges": sorted(combined["Market"].unique().tolist()),
        "csv_path": str(output_csv),
    }
    with open(metadata_json, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2)

    print(
        f"[OK] Collected {metadata['total_rows']:,} OHLCV rows across "
        f"{metadata['stock_count']} stocks ({metadata['date_min']} to {metadata['date_max']})."
    )
    return combined


def load_external_csv(csv_path: str) -> pd.DataFrame:
    """
    Loads an external OHLCV CSV (e.g., Kaggle nse-top-100-stocks or similar)
    and normalizes column names to ['Date', 'Open', 'High', 'Low', 'Close', 'Volume', 'Ticker', 'Market'].
    """
    df = pd.read_csv(csv_path)
    col_map = {c.lower().strip(): c for c in df.columns}

    def pick(*candidates: str) -> Optional[str]:
        for cand in candidates:
            if cand in col_map:
                return col_map[cand]
        return None

    date_c = pick("date", "timestamp", "datetime")
    close_c = pick("close", "adj close", "adj_close", "close_price")
    open_c = pick("open", "open_price") or close_c
    high_c = pick("high", "high_price") or close_c
    low_c = pick("low", "low_price") or close_c
    vol_c = pick("volume", "vol")
    ticker_c = pick("ticker", "symbol", "stock", "company")
    market_c = pick("market", "exchange")

    if not date_c or not close_c:
        raise ValueError("External CSV must contain at least Date and Close columns.")

    norm = pd.DataFrame()
    norm["Date"] = pd.to_datetime(df[date_c]).dt.strftime("%Y-%m-%d")
    norm["Open"] = pd.to_numeric(df[open_c], errors="coerce")
    norm["High"] = pd.to_numeric(df[high_c], errors="coerce")
    norm["Low"] = pd.to_numeric(df[low_c], errors="coerce")
    norm["Close"] = pd.to_numeric(df[close_c], errors="coerce")
    norm["Volume"] = pd.to_numeric(df[vol_c], errors="coerce").fillna(0.0) if vol_c else 0.0
    norm["Ticker"] = df[ticker_c].astype(str) if ticker_c else "CUSTOM"
    norm["Market"] = df[market_c].astype(str) if market_c else "NSE"
    norm["YF_Symbol"] = norm["Ticker"]

    norm = norm.dropna(subset=["Date", "Close"]).copy()
    norm = norm[norm["Close"] > 0].sort_values(["Market", "Ticker", "Date"]).reset_index(drop=True)
    return norm


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Collect multi-exchange OHLCV training dataset.")
    parser.add_argument("--period", default="5y", help="yfinance lookback period (default: 5y)")
    parser.add_argument("--csv", default=None, help="Optional external CSV path instead of yfinance")
    args = parser.parse_args()

    if args.csv:
        loaded = load_external_csv(args.csv)
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        loaded.to_csv(DEFAULT_OUTPUT_CSV, index=False)
        print(f"[OK] Normalized {len(loaded):,} rows from external CSV {args.csv}")
    else:
        collect_yfinance_dataset(period=args.period)
