"""
Task 12.8 - Phase 5: Panel Feature & Target Construction with Purged Splits
Constructs:
1. Technical features per symbol with full 2013 warmup.
2. Macro features aligned by Date.
3. 5-Day Binary Target (Target_5D) and Volatility-Adjusted 3-Class Target (Target_3Class, Target_3Class_Num).
4. Chronological 70/15/15 partitions with 5-session embargo purges.
5. Exports multistock_panel_dataset.csv and audit distribution files.
"""

import os
import json
import pandas as pd
import numpy as np

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
RAW_DIR = os.path.join(BASE_DIR, "raw")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")

START_OBS = "2014-01-01"
END_OBS = "2023-12-31"

def compute_rsi(series, period=14):
    delta = series.diff()
    gain = delta.clip(lower=0)
    loss = -delta.clip(upper=0)
    avg_gain = gain.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    rs = avg_gain / avg_loss.replace(0, np.nan)
    rsi = 100 - (100 / (1 + rs))
    return rsi

def compute_atr(high, low, close, period=14):
    tr1 = high - low
    tr2 = (high - close.shift(1)).abs()
    tr3 = (low - close.shift(1)).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1/period, min_periods=period, adjust=False).mean()
    return atr

def main():
    print("=" * 80)
    print("TASK 12.8 - PHASE 5: PANEL FEATURE & TARGET CONSTRUCTION")
    print("=" * 80)

    # 1. Load adjusted stock data (entire 2013-2024 series for warmup & forward targets)
    stocks_df = pd.read_csv(os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv"))
    stocks_df["Date"] = pd.to_datetime(stocks_df["Date"]).dt.strftime("%Y-%m-%d")
    stocks_df.sort_values(by=["Symbol", "Date"], inplace=True)
    print(f"Loaded adjusted stock data: {len(stocks_df)} rows, Date range: {stocks_df['Date'].min()} to {stocks_df['Date'].max()}")

    # 2. Compute Technical Indicators per Symbol
    processed_symbols = []
    for sym, df_s in stocks_df.groupby("Symbol"):
        df = df_s.copy().sort_values("Date").reset_index(drop=True)
        
        # Returns
        df["Daily_Return"] = df["Adj_Close"].pct_change()
        df["Log_Return"] = np.log(df["Adj_Close"] / df["Adj_Close"].shift(1))
        df["Intraday_Return"] = (df["Adj_Close"] - df["Adj_Open"]) / df["Adj_Open"]
        df["Price_Range"] = (df["Adj_High"] - df["Adj_Low"]) / df["Adj_Low"]

        # Moving Averages
        df["SMA_10"] = df["Adj_Close"].rolling(10, min_periods=10).mean()
        df["SMA_20"] = df["Adj_Close"].rolling(20, min_periods=20).mean()
        df["SMA_50"] = df["Adj_Close"].rolling(50, min_periods=50).mean()

        df["Close_to_SMA_10"] = df["Adj_Close"] / df["SMA_10"]
        df["Close_to_SMA_20"] = df["Adj_Close"] / df["SMA_20"]
        df["Close_to_SMA_50"] = df["Adj_Close"] / df["SMA_50"]

        # Momentum: RSI & MACD
        df["RSI_14"] = compute_rsi(df["Adj_Close"], period=14)
        
        ema_12 = df["Adj_Close"].ewm(span=12, adjust=False).mean()
        ema_26 = df["Adj_Close"].ewm(span=26, adjust=False).mean()
        df["MACD_Line"] = ema_12 - ema_26
        df["MACD_Signal"] = df["MACD_Line"].ewm(span=9, adjust=False).mean()
        df["MACD_Hist"] = df["MACD_Line"] - df["MACD_Signal"]

        # Volatility: ATR, BB, Vol_20D
        df["ATR_14"] = compute_atr(df["Adj_High"], df["Adj_Low"], df["Adj_Close"], period=14)
        df["ATR_Pct_14"] = df["ATR_14"] / df["Adj_Close"]

        roll_std_20 = df["Adj_Close"].rolling(20, min_periods=20).std()
        df["BB_Upper"] = df["SMA_20"] + (2 * roll_std_20)
        df["BB_Lower"] = df["SMA_20"] - (2 * roll_std_20)
        df["BB_Width"] = (df["BB_Upper"] - df["BB_Lower"]) / df["SMA_20"]
        df["BB_PctB"] = (df["Adj_Close"] - df["BB_Lower"]) / (df["BB_Upper"] - df["BB_Lower"]).replace(0, np.nan)

        df["Vol_20D"] = df["Daily_Return"].rolling(20, min_periods=20).std()

        # Volume Indicators
        df["Volume_SMA_20"] = df["Adj_Volume"].rolling(20, min_periods=20).mean()
        df["Volume_Ratio_20"] = df["Adj_Volume"] / df["Volume_SMA_20"].replace(0, np.nan)

        # Targets (Forward 5 Days)
        df["Forward_Close_5D"] = df["Adj_Close"].shift(-5)
        df["Forward_Return_5D"] = (df["Forward_Close_5D"] - df["Adj_Close"]) / df["Adj_Close"]
        
        # Target A: 5D Binary Direction
        df["Target_5D"] = np.where(df["Forward_Return_5D"].isnull(), np.nan, (df["Forward_Return_5D"] > 0).astype(float))

        # Target B: Volatility-Adjusted 3-Class
        df["Threshold_5D"] = 0.5 * df["Vol_20D"] * np.sqrt(5)
        
        def assign_3class_label(row):
            f_ret = row["Forward_Return_5D"]
            thresh = row["Threshold_5D"]
            if pd.isnull(f_ret) or pd.isnull(thresh):
                return np.nan
            if f_ret > thresh:
                return "UP"
            elif f_ret < -thresh:
                return "DOWN"
            else:
                return "NEUTRAL"

        df["Target_3Class"] = df.apply(assign_3class_label, axis=1)
        # Numerical mapping: DOWN: 0, NEUTRAL: 1, UP: 2
        mapping = {"DOWN": 0, "NEUTRAL": 1, "UP": 2}
        df["Target_3Class_Num"] = df["Target_3Class"].map(mapping)

        processed_symbols.append(df)

    all_stock_features = pd.concat(processed_symbols, ignore_index=True)

    # 3. Macro Features Alignment
    macro_df = pd.read_csv(os.path.join(RAW_DIR, "raw_macro_data.csv"))
    macro_df["Date"] = pd.to_datetime(macro_df["Date"]).dt.strftime("%Y-%m-%d")

    nsei = macro_df[macro_df["Symbol"] == "^NSEI"].copy().sort_values("Date").reset_index(drop=True)
    nsei["Nifty50_Close"] = nsei["Close"]
    nsei["Nifty50_Return"] = nsei["Close"].pct_change()

    vix = macro_df[macro_df["Symbol"] == "^INDIAVIX"].copy().sort_values("Date").reset_index(drop=True)
    vix["IndiaVIX_Close"] = vix["Close"]
    vix["IndiaVIX_Daily_Change"] = vix["Close"].diff()

    # Master calendar from ^NSEI in observation window
    master_calendar = sorted(nsei[(nsei["Date"] >= START_OBS) & (nsei["Date"] <= END_OBS)]["Date"].unique().tolist())
    total_master_sessions = len(master_calendar)
    print(f"Master Calendar Sessions in Window: {total_master_sessions}")

    macro_combined = pd.DataFrame({"Date": master_calendar})
    macro_combined = macro_combined.merge(nsei[["Date", "Nifty50_Close", "Nifty50_Return"]], on="Date", how="left")
    macro_combined = macro_combined.merge(vix[["Date", "IndiaVIX_Close", "IndiaVIX_Daily_Change"]], on="Date", how="left")

    # Impute missing VIX via t-1 forward fill
    macro_combined["Macro_Imputed_Flag"] = macro_combined["IndiaVIX_Close"].isnull().astype(int)
    macro_combined["IndiaVIX_Close"] = macro_combined["IndiaVIX_Close"].ffill().bfill()
    macro_combined["IndiaVIX_Daily_Change"] = macro_combined["IndiaVIX_Daily_Change"].fillna(0.0)

    # 4. Merge Macro Features with Stock Features
    panel_df = all_stock_features.merge(macro_combined, on="Date", how="inner")
    print(f"Panel merged with macro on master calendar dates: {len(panel_df)} rows across {panel_df['Symbol'].nunique()} symbols.")

    # 5. Define Chronological Purged Partitions
    n_train = int(np.floor(0.70 * total_master_sessions))
    n_val = int(np.floor(0.15 * total_master_sessions))
    PURGE_SESSIONS = 5

    train_dates = set(master_calendar[:n_train - PURGE_SESSIONS])
    purge_1_dates = set(master_calendar[n_train - PURGE_SESSIONS : n_train])
    val_dates = set(master_calendar[n_train : n_train + n_val - PURGE_SESSIONS])
    purge_2_dates = set(master_calendar[n_train + n_val - PURGE_SESSIONS : n_train + n_val])
    test_dates = set(master_calendar[n_train + n_val :])

    def assign_split(date_val):
        if date_val in train_dates:
            return "TRAIN"
        elif date_val in purge_1_dates:
            return "PURGE_1"
        elif date_val in val_dates:
            return "VAL"
        elif date_val in purge_2_dates:
            return "PURGE_2"
        elif date_val in test_dates:
            return "TEST"
        else:
            return "EXCLUDED"

    panel_df["Split"] = panel_df["Date"].apply(assign_split)

    # 6. Verify Target and Feature Completeness
    feature_cols = [
        "Adj_Open", "Adj_High", "Adj_Low", "Adj_Close", "Adj_Volume",
        "Daily_Return", "Log_Return", "Intraday_Return", "Price_Range",
        "SMA_10", "SMA_20", "SMA_50", "Close_to_SMA_10", "Close_to_SMA_20", "Close_to_SMA_50",
        "RSI_14", "MACD_Line", "MACD_Signal", "MACD_Hist",
        "ATR_14", "ATR_Pct_14", "BB_Upper", "BB_Lower", "BB_Width", "BB_PctB", "Vol_20D",
        "Volume_SMA_20", "Volume_Ratio_20",
        "Nifty50_Close", "Nifty50_Return", "IndiaVIX_Close", "IndiaVIX_Daily_Change", "Macro_Imputed_Flag"
    ]
    
    print("\nFeature Null Check in Observation Window (2014-2023):")
    null_counts = panel_df[feature_cols].isnull().sum()
    print(null_counts[null_counts > 0])
    if (null_counts > 0).any():
        print("Note: Nifty50_Return has nulls only on first date if not warm; let's check.")
        panel_df["Nifty50_Return"] = panel_df["Nifty50_Return"].fillna(0.0)

    # Target Null Check
    print("\nTarget Null Check:")
    print("Target_5D nulls:", panel_df["Target_5D"].isnull().sum())
    print("Target_3Class nulls:", panel_df["Target_3Class"].isnull().sum())

    # 7. Distribution by Split
    split_dist = []
    for sp in ["TRAIN", "PURGE_1", "VAL", "PURGE_2", "TEST"]:
        sp_df = panel_df[panel_df["Split"] == sp]
        t5_vc = sp_df["Target_5D"].value_counts(normalize=True).to_dict()
        t3_vc = sp_df["Target_3Class"].value_counts(normalize=True).to_dict()
        split_dist.append({
            "Split": sp,
            "Total_Rows": len(sp_df),
            "Unique_Dates": sp_df["Date"].nunique(),
            "Start_Date": sp_df["Date"].min(),
            "End_Date": sp_df["Date"].max(),
            "Target_5D_UP_Pct": round(t5_vc.get(1.0, 0.0) * 100, 2),
            "Target_5D_DOWN_Pct": round(t5_vc.get(0.0, 0.0) * 100, 2),
            "Target_3Class_UP_Pct": round(t3_vc.get("UP", 0.0) * 100, 2),
            "Target_3Class_NEUTRAL_Pct": round(t3_vc.get("NEUTRAL", 0.0) * 100, 2),
            "Target_3Class_DOWN_Pct": round(t3_vc.get("DOWN", 0.0) * 100, 2),
        })

    split_dist_df = pd.DataFrame(split_dist)
    split_dist_path = os.path.join(PROCESSED_DIR, "target_distribution_by_split.csv")
    split_dist_df.to_csv(split_dist_path, index=False)
    print("\nTarget Distribution by Split:")
    print(split_dist_df.to_string(index=False))

    # 8. Save Final Multistock Panel Dataset
    out_panel_path = os.path.join(PROCESSED_DIR, "multistock_panel_dataset.csv")
    panel_df.to_csv(out_panel_path, index=False)
    print(f"\nSuccessfully exported final panel dataset to {out_panel_path}")
    print(f"Total Rows: {len(panel_df)}, Total Columns: {len(panel_df.columns)}")

    # 9. Save Summary JSON
    summary_meta = {
        "dataset_name": "Indian Equities 10-Stock Daily Panel (2014-2023)",
        "symbols": sorted(panel_df["Symbol"].unique().tolist()),
        "total_symbols": int(panel_df["Symbol"].nunique()),
        "total_rows": int(len(panel_df)),
        "start_date": panel_df["Date"].min(),
        "end_date": panel_df["Date"].max(),
        "feature_count": len(feature_cols),
        "feature_columns": feature_cols,
        "targets": ["Target_5D", "Target_3Class", "Target_3Class_Num"],
        "splits": split_dist
    }
    with open(os.path.join(PROCESSED_DIR, "panel_summary_metrics.json"), "w") as f:
        json.dump(summary_meta, f, indent=2)
    print("Saved panel_summary_metrics.json successfully.")

if __name__ == "__main__":
    main()
