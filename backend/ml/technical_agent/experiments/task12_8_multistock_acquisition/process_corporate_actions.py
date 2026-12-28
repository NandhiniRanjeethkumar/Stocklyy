"""
Task 12.8 - Phase 2: Corporate Action Processing
Calculates:
1. Proportional adjusted OHLC using k_t = Adj_Close_t / Close_t
2. Split-adjusted volume using cumulative split multiplier S_t (cash dividends strictly excluded)
"""

import os
import pandas as pd
import numpy as np

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
RAW_DIR = os.path.join(BASE_DIR, "raw")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
os.makedirs(PROCESSED_DIR, exist_ok=True)

def main():
    print("=" * 80)
    print("TASK 12.8 - PHASE 2: CORPORATE ACTION PROCESSING")
    print("=" * 80)

    # 1. Load raw data
    stocks_df = pd.read_csv(os.path.join(RAW_DIR, "raw_stock_data.csv"))
    splits_df = pd.read_csv(os.path.join(RAW_DIR, "raw_splits.csv"))

    print(f"Loaded raw stock data: {len(stocks_df)} rows across {stocks_df['Symbol'].nunique()} symbols.")
    print(f"Loaded splits: {len(splits_df)} split events.")

    # Standardize column names
    if "Adj Close" in stocks_df.columns:
        stocks_df.rename(columns={"Adj Close": "Adj_Close"}, inplace=True)

    # Ensure Date format
    stocks_df["Date"] = pd.to_datetime(stocks_df["Date"]).dt.strftime("%Y-%m-%d")
    splits_df["Date"] = pd.to_datetime(splits_df["Date"]).dt.strftime("%Y-%m-%d")

    # Sort
    stocks_df.sort_values(by=["Symbol", "Date"], inplace=True)

    # 2. Process per symbol
    processed_dfs = []
    split_summary = []

    for sym, group in stocks_df.groupby("Symbol"):
        group = group.copy().sort_values("Date").reset_index(drop=True)
        sym_splits = splits_df[splits_df["Symbol"] == sym].sort_values("Date")
        
        # Calculate price adjustment factor k_t
        # k_t = Adj_Close / Close
        group["Adjustment_Factor_k"] = group["Adj_Close"] / group["Close"]
        
        # Proportional OHLC
        group["Adj_Open"] = group["Open"] * group["Adjustment_Factor_k"]
        group["Adj_High"] = group["High"] * group["Adjustment_Factor_k"]
        group["Adj_Low"] = group["Low"] * group["Adjustment_Factor_k"]
        
        # Calculate S_t (split/bonus multiplier)
        # S_t = product of split ratios for all splits occurring AFTER date t
        # For dates on or after the last split, S_t = 1.0
        s_multipliers = np.ones(len(group), dtype=float)
        
        if not sym_splits.empty:
            split_records = sym_splits.to_dict("records")
            for i, row in group.iterrows():
                row_date = row["Date"]
                # Splits occurring strictly AFTER this trading session
                future_splits = [s["Split_Ratio"] for s in split_records if s["Date"] > row_date]
                if future_splits:
                    s_multipliers[i] = np.prod(future_splits)
                else:
                    s_multipliers[i] = 1.0
                    
            split_summary.append({
                "Symbol": sym,
                "Splits_Count": len(sym_splits),
                "Split_Dates": [s["Date"] for s in split_records],
                "Split_Ratios": [s["Split_Ratio"] for s in split_records],
                "Max_S_t": float(np.max(s_multipliers)),
                "Min_S_t": float(np.min(s_multipliers)),
            })
        else:
            split_summary.append({
                "Symbol": sym,
                "Splits_Count": 0,
                "Split_Dates": [],
                "Split_Ratios": [],
                "Max_S_t": 1.0,
                "Min_S_t": 1.0,
            })
            
        group["Split_Factor_S"] = s_multipliers
        group["Adj_Volume"] = group["Volume"] * group["Split_Factor_S"]
        
        processed_dfs.append(group)

    final_df = pd.concat(processed_dfs, ignore_index=True)
    
    # Save split summary report
    split_summary_df = pd.DataFrame(split_summary)
    split_summary_path = os.path.join(PROCESSED_DIR, "split_processing_summary.csv")
    split_summary_df.to_csv(split_summary_path, index=False)
    print(f"\nSaved split processing summary to {split_summary_path}")
    print(split_summary_df[["Symbol", "Splits_Count", "Max_S_t", "Min_S_t"]])

    # 3. Verification & Assertions
    print("\nVerifying mathematical consistency...")
    # OHLC validity on adjusted series (with floating point tolerance 1e-4)
    invalid_high = final_df[final_df["Adj_High"] < (np.maximum(final_df["Adj_Open"], final_df["Adj_Close"]) - 1e-4)]
    invalid_low = final_df[final_df["Adj_Low"] > (np.minimum(final_df["Adj_Open"], final_df["Adj_Close"]) + 1e-4)]
    invalid_vol = final_df[final_df["Adj_Volume"] < 0]

    print(f"Invalid Adj_High rows: {len(invalid_high)}")
    print(f"Invalid Adj_Low rows: {len(invalid_low)}")
    print(f"Invalid Adj_Volume rows: {len(invalid_vol)}")

    if len(invalid_high) > 0 or len(invalid_low) > 0 or len(invalid_vol) > 0:
        raise ValueError("Corporate action adjusted OHLC failed validity checks!")

    # Check non-nullness
    cols_to_check = ["Date", "Symbol", "Open", "High", "Low", "Close", "Adj_Close", "Adj_Open", "Adj_High", "Adj_Low", "Volume", "Adj_Volume", "Adjustment_Factor_k", "Split_Factor_S"]
    null_counts = final_df[cols_to_check].isnull().sum()
    print(f"Null counts across key columns:\n{null_counts}")

    # Reorder columns
    ordered_cols = [
        "Date", "Symbol",
        "Open", "High", "Low", "Close", "Adj_Close", "Volume",
        "Adjustment_Factor_k", "Adj_Open", "Adj_High", "Adj_Low", "Split_Factor_S", "Adj_Volume",
        "Dividends", "Stock Splits"
    ]
    # Keep any additional columns at the end
    remaining_cols = [c for c in final_df.columns if c not in ordered_cols]
    final_df = final_df[ordered_cols + remaining_cols]

    # Save processed file
    out_path = os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv")
    final_df.to_csv(out_path, index=False)
    print(f"\nSuccessfully saved adjusted stock data to {out_path} ({len(final_df)} rows)")

if __name__ == "__main__":
    main()
