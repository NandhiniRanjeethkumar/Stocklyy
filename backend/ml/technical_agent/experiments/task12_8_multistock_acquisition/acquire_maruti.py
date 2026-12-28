"""
Fetch MARUTI.NS as the approved fallback for TATAMOTORS.NS (Automobile sector).
"""
import os
import json
import time
import pandas as pd
import yfinance as yf

RAW_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/raw"
START_DATE = "2013-01-01"
END_DATE = "2024-01-06"
SYM = "MARUTI.NS"

def main():
    print(f"Fetching fallback data for {SYM} ({START_DATE} to {END_DATE})...")
    ticker = yf.Ticker(SYM)
    df = ticker.history(start=START_DATE, end=END_DATE, auto_adjust=False)
    
    if df.empty:
        print(f"[ERROR] Failed to fetch {SYM}")
        return
        
    df = df.reset_index()
    if pd.api.types.is_datetime64_any_dtype(df["Date"]):
        df["Date"] = pd.to_datetime(df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
    df["Symbol"] = SYM
    
    clean_sym = SYM.replace(".", "_")
    raw_path = os.path.join(RAW_DIR, f"raw_{clean_sym}.csv")
    df.to_csv(raw_path, index=False)
    print(f"Saved {SYM} to {raw_path} ({len(df)} rows, {df['Date'].min()} to {df['Date'].max()})")
    
    # Splits
    splits = ticker.splits
    if splits is not None and not splits.empty:
        s_df = splits.reset_index()
        s_df.columns = ["Date", "Split_Ratio"]
        if pd.api.types.is_datetime64_any_dtype(s_df["Date"]):
            s_df["Date"] = pd.to_datetime(s_df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
        s_df["Symbol"] = SYM
        s_df = s_df[(s_df["Date"] >= START_DATE) & (s_df["Date"] <= END_DATE)]
        print(f"Splits for {SYM}: {len(s_df)} events")
    else:
        s_df = pd.DataFrame(columns=["Date", "Split_Ratio", "Symbol"])
        print(f"Zero splits for {SYM}")

    # Dividends
    divs = ticker.dividends
    if divs is not None and not divs.empty:
        d_df = divs.reset_index()
        d_df.columns = ["Date", "Dividend"]
        if pd.api.types.is_datetime64_any_dtype(d_df["Date"]):
            d_df["Date"] = pd.to_datetime(d_df["Date"]).dt.tz_localize(None).dt.strftime("%Y-%m-%d")
        d_df["Symbol"] = SYM
        d_df = d_df[(d_df["Date"] >= START_DATE) & (d_df["Date"] <= END_DATE)]
        print(f"Dividends for {SYM}: {len(d_df)} events")
    else:
        d_df = pd.DataFrame(columns=["Date", "Dividend", "Symbol"])
        print(f"Zero dividends for {SYM}")

    # Append to combined files
    combined_stocks_path = os.path.join(RAW_DIR, "raw_stock_data.csv")
    comb_df = pd.read_csv(combined_stocks_path)
    # Filter out any existing MARUTI.NS just in case
    comb_df = comb_df[comb_df["Symbol"] != SYM]
    comb_df = pd.concat([comb_df, df], ignore_index=True)
    comb_df.sort_values(by=["Symbol", "Date"], inplace=True)
    comb_df.to_csv(combined_stocks_path, index=False)
    print(f"Updated {combined_stocks_path} -> Total rows: {len(comb_df)}, Total unique symbols: {comb_df['Symbol'].nunique()}")

    splits_path = os.path.join(RAW_DIR, "raw_splits.csv")
    comb_splits = pd.read_csv(splits_path)
    comb_splits = comb_splits[comb_splits["Symbol"] != SYM]
    if not s_df.empty:
        comb_splits = pd.concat([comb_splits, s_df], ignore_index=True)
    comb_splits.to_csv(splits_path, index=False)
    print(f"Updated {splits_path} -> Total split events: {len(comb_splits)}")

    divs_path = os.path.join(RAW_DIR, "raw_dividends.csv")
    comb_divs = pd.read_csv(divs_path)
    comb_divs = comb_divs[comb_divs["Symbol"] != SYM]
    if not d_df.empty:
        comb_divs = pd.concat([comb_divs, d_df], ignore_index=True)
    comb_divs.to_csv(divs_path, index=False)
    print(f"Updated {divs_path} -> Total dividend events: {len(comb_divs)}")

    # Update acquisition_log.json
    acq_log_path = os.path.join(RAW_DIR, "acquisition_log.json")
    with open(acq_log_path, "r") as f:
        log_data = json.load(f)
    
    log_data["stock_status"][SYM] = {
        "status": "ACQUIRED_FALLBACK",
        "rows": len(df),
        "min_date": df["Date"].min(),
        "max_date": df["Date"].max(),
        "replaces": "TATAMOTORS.NS",
        "fallback_reason": "TATAMOTORS.NS failed with HTTP 404 (possibly delisted/ticker format changed on Yahoo Finance); MARUTI.NS used as approved Automobile sector peer."
    }
    with open(acq_log_path, "w") as f:
        json.dump(log_data, f, indent=2)
    print("Updated acquisition_log.json successfully.")

if __name__ == "__main__":
    main()
