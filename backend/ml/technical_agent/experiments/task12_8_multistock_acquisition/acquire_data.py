"""
Task 12.8: Multi-Stock Data Acquisition Script
Fetches historical data for the 10 provisional Indian equities, NIFTY 50, and India VIX.
Covers 2013-01-01 to 2024-01-05 (including 2013 pre-sample for liquidity audit & early 2024 for 5D targets).
"""

import os
import sys
import time
import json
import pandas as pd
import yfinance as yf

RAW_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/raw"
os.makedirs(RAW_DIR, exist_ok=True)

SYMBOLS = [
    "RELIANCE.NS",
    "TCS.NS",
    "HDFCBANK.NS",
    "ICICIBANK.NS",
    "INFY.NS",
    "HINDUNILVR.NS",
    "ITC.NS",
    "TATAMOTORS.NS",
    "SUNPHARMA.NS",
    "LT.NS",
]

MACRO_SYMBOLS = ["^NSEI", "^INDIAVIX"]

START_DATE = "2013-01-01"
END_DATE = "2024-01-06"  # inclusive through 2024-01-05

log_entries = []

def log(msg):
    print(msg)
    log_entries.append({"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"), "message": msg})

def main():
    log("=" * 80)
    log("TASK 12.8: MULTI-STOCK DATA ACQUISITION")
    log("=" * 80)
    log(f"Target Symbols ({len(SYMBOLS)}): {SYMBOLS}")
    log(f"Macro Symbols ({len(MACRO_SYMBOLS)}): {MACRO_SYMBOLS}")
    log(f"Date Range: {START_DATE} to {END_DATE}")

    all_stock_dfs = []
    all_splits = []
    all_dividends = []
    symbol_status = {}

    # 1. Fetch Stock Data
    for sym in SYMBOLS:
        log(f"\nFetching data for {sym}...")
        try:
            ticker = yf.Ticker(sym)
            df = ticker.history(start=START_DATE, end=END_DATE, auto_adjust=False)
            
            if df.empty:
                log(f"  [ERROR] Empty dataframe returned for {sym}")
                symbol_status[sym] = {"status": "FAILED", "rows": 0, "error": "Empty DataFrame"}
                continue

            df = df.reset_index()
            # Standardize date to YYYY-MM-DD
            if pd.api.types.is_datetime64_any_dtype(df["Date"]):
                df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
            
            df["Symbol"] = sym
            
            # Save raw individual CSV
            clean_sym = sym.replace(".", "_").replace("^", "")
            raw_path = os.path.join(RAW_DIR, f"raw_{clean_sym}.csv")
            df.to_csv(raw_path, index=False)
            log(f"  Saved raw data to {raw_path} ({len(df)} rows, {df['Date'].min()} to {df['Date'].max()})")
            
            all_stock_dfs.append(df)

            # Splits
            try:
                splits = ticker.splits
                if splits is not None and not splits.empty:
                    s_df = splits.reset_index()
                    s_df.columns = ["Date", "Split_Ratio"]
                    if pd.api.types.is_datetime64_any_dtype(s_df["Date"]):
                        s_df["Date"] = pd.to_datetime(s_df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
                    s_df["Symbol"] = sym
                    # Filter to window
                    s_df = s_df[(s_df["Date"] >= START_DATE) & (s_df["Date"] <= END_DATE)]
                    all_splits.append(s_df)
                    log(f"  Found {len(s_df)} split events in window: {s_df.to_dict('records')}")
                else:
                    log(f"  Zero split events reported for {sym}")
            except Exception as e:
                log(f"  [WARNING] Could not fetch splits for {sym}: {e}")

            # Dividends
            try:
                divs = ticker.dividends
                if divs is not None and not divs.empty:
                    d_df = divs.reset_index()
                    d_df.columns = ["Date", "Dividend"]
                    if pd.api.types.is_datetime64_any_dtype(d_df["Date"]):
                        d_df["Date"] = pd.to_datetime(d_df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
                    d_df["Symbol"] = sym
                    d_df = d_df[(d_df["Date"] >= START_DATE) & (d_df["Date"] <= END_DATE)]
                    all_dividends.append(d_df)
                    log(f"  Found {len(d_df)} dividend events in window")
                else:
                    log(f"  Zero dividend events reported for {sym}")
            except Exception as e:
                log(f"  [WARNING] Could not fetch dividends for {sym}: {e}")

            symbol_status[sym] = {
                "status": "ACQUIRED",
                "rows": len(df),
                "min_date": df["Date"].min(),
                "max_date": df["Date"].max(),
            }

            # Politeness sleep between tickers
            time.sleep(1.5)

        except Exception as e:
            log(f"  [EXCEPTION] Failed fetching {sym}: {e}")
            symbol_status[sym] = {"status": "FAILED", "error": str(e)}

    # Combine all raw stocks
    if all_stock_dfs:
        combined_stocks = pd.concat(all_stock_dfs, ignore_index=True)
        combined_stocks_path = os.path.join(RAW_DIR, "raw_stock_data.csv")
        combined_stocks.to_csv(combined_stocks_path, index=False)
        log(f"\nSaved combined raw stock data to {combined_stocks_path} ({len(combined_stocks)} total rows)")

    # Save raw splits and dividends
    if all_splits:
        combined_splits = pd.concat(all_splits, ignore_index=True)
        splits_path = os.path.join(RAW_DIR, "raw_splits.csv")
        combined_splits.to_csv(splits_path, index=False)
        log(f"Saved raw splits to {splits_path} ({len(combined_splits)} events)")
    else:
        pd.DataFrame(columns=["Date", "Split_Ratio", "Symbol"]).to_csv(os.path.join(RAW_DIR, "raw_splits.csv"), index=False)

    if all_dividends:
        combined_divs = pd.concat(all_dividends, ignore_index=True)
        divs_path = os.path.join(RAW_DIR, "raw_dividends.csv")
        combined_divs.to_csv(divs_path, index=False)
        log(f"Saved raw dividends to {divs_path} ({len(combined_divs)} events)")
    else:
        pd.DataFrame(columns=["Date", "Dividend", "Symbol"]).to_csv(os.path.join(RAW_DIR, "raw_dividends.csv"), index=False)

    # 2. Fetch Macro Data (^NSEI, ^INDIAVIX)
    all_macro_dfs = []
    macro_status = {}
    for msym in MACRO_SYMBOLS:
        log(f"\nFetching macro data for {msym}...")
        try:
            ticker = yf.Ticker(msym)
            mdf = ticker.history(start=START_DATE, end=END_DATE, auto_adjust=False)
            if mdf.empty:
                log(f"  [ERROR] Empty dataframe for {msym}")
                macro_status[msym] = {"status": "FAILED", "rows": 0}
                continue
            mdf = mdf.reset_index()
            if pd.api.types.is_datetime64_any_dtype(mdf["Date"]):
                mdf["Date"] = pd.to_datetime(mdf["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
            mdf["Symbol"] = msym

            clean_msym = msym.replace("^", "")
            m_path = os.path.join(RAW_DIR, f"raw_{clean_msym}.csv")
            mdf.to_csv(m_path, index=False)
            log(f"  Saved raw macro data to {m_path} ({len(mdf)} rows, {mdf['Date'].min()} to {mdf['Date'].max()})")
            all_macro_dfs.append(mdf)
            macro_status[msym] = {"status": "ACQUIRED", "rows": len(mdf), "min_date": mdf["Date"].min(), "max_date": mdf["Date"].max()}
            time.sleep(1.5)
        except Exception as e:
            log(f"  [EXCEPTION] Failed fetching macro {msym}: {e}")
            macro_status[msym] = {"status": "FAILED", "error": str(e)}

    if all_macro_dfs:
        combined_macro = pd.concat(all_macro_dfs, ignore_index=True)
        combined_macro_path = os.path.join(RAW_DIR, "raw_macro_data.csv")
        combined_macro.to_csv(combined_macro_path, index=False)
        log(f"Saved combined raw macro data to {combined_macro_path} ({len(combined_macro)} total rows)")

    # Save acquisition log
    acq_log_path = os.path.join(RAW_DIR, "acquisition_log.json")
    with open(acq_log_path, "w") as f:
        json.dump({
            "stock_status": symbol_status,
            "macro_status": macro_status,
            "log": log_entries,
        }, f, indent=2)
    log(f"\nAcquisition complete! Log saved to {acq_log_path}")

if __name__ == "__main__":
    main()
