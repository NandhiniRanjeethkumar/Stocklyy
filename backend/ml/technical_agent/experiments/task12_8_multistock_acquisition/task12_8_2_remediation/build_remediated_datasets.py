"""
Build Feature Manifest CSV and Derived Feature-Safe Dataset(s) from the untouched original panel.
"""

import os
import json
import pandas as pd

REMEDIATION_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation"
ORIG_PANEL_PATH = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/multistock_panel_dataset.csv"
WHITELIST_PATH = os.path.join(REMEDIATION_DIR, "feature_whitelist.json")

MANIFEST_ENTRIES = [
    # Metadata (NOT ALLOWED for training)
    ("Date", "METADATA", "Trading session date (YYYY-MM-DD)", "Master calendar date from ^NSEI", "time t (calendar metadata)", "NO_LEAKAGE_METADATA_ONLY", "FALSE"),
    ("Symbol", "METADATA", "NSE equity ticker symbol", "Ticker identifier (e.g., RELIANCE.NS)", "static identifier (metadata only)", "METADATA_IDENTIFIER_NOT_ALLOWED_BY_DEFAULT", "FALSE"),
    ("Split", "METADATA", "Chronological partition label", "TRAIN / PURGE_1 / VAL / PURGE_2 / TEST based on master calendar indices", "ex-post experimental partition metadata", "PARTITION_METADATA_NOT_ALLOWED", "FALSE"),

    # Approved 33 Time-t Features (ALLOWED for training)
    ("Adj_Open", "FEATURE", "Corporate-action proportionally adjusted Open price", "Open_t * (Adj_Close_t / Close_t)", "time t (adjusted OHLC series; note back-adjustment scaling)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Adj_High", "FEATURE", "Corporate-action proportionally adjusted High price", "High_t * (Adj_Close_t / Close_t)", "time t (adjusted OHLC series; note back-adjustment scaling)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Adj_Low", "FEATURE", "Corporate-action proportionally adjusted Low price", "Low_t * (Adj_Close_t / Close_t)", "time t (adjusted OHLC series; note back-adjustment scaling)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Adj_Close", "FEATURE", "Corporate-action adjusted Close price", "Yahoo Finance Adj Close at session t", "time t (adjusted close series)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Adj_Volume", "FEATURE", "Split-adjusted trading volume (dividends excluded)", "Volume_t * prod_{tau > t} Split_Ratio_tau", "time t (split-adjusted share volume)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Daily_Return", "FEATURE", "1-day percentage return on Adj_Close", "(Adj_Close_t - Adj_Close_{t-1}) / Adj_Close_{t-1}", "time t close (uses t-1 to t)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Log_Return", "FEATURE", "1-day logarithmic return on Adj_Close", "ln(Adj_Close_t / Adj_Close_{t-1})", "time t close (uses t-1 to t)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Intraday_Return", "FEATURE", "Intraday Open-to-Close return", "(Adj_Close_t - Adj_Open_t) / Adj_Open_t", "time t close (uses t open and close)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Price_Range", "FEATURE", "Intraday High-Low normalized range", "(Adj_High_t - Adj_Low_t) / Adj_Low_t", "time t close (uses t high and low)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("SMA_10", "FEATURE", "10-day simple moving average of Adj_Close", "mean(Adj_Close_{t-9..t})", "time t close (trailing 10 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("SMA_20", "FEATURE", "20-day simple moving average of Adj_Close", "mean(Adj_Close_{t-19..t})", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("SMA_50", "FEATURE", "50-day simple moving average of Adj_Close", "mean(Adj_Close_{t-49..t})", "time t close (trailing 50 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Close_to_SMA_10", "FEATURE", "Ratio of Adj_Close to 10-day SMA", "Adj_Close_t / SMA_10_t", "time t close (trailing 10 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Close_to_SMA_20", "FEATURE", "Ratio of Adj_Close to 20-day SMA", "Adj_Close_t / SMA_20_t", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Close_to_SMA_50", "FEATURE", "Ratio of Adj_Close to 50-day SMA", "Adj_Close_t / SMA_50_t", "time t close (trailing 50 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("RSI_14", "FEATURE", "14-day Wilder Relative Strength Index", "100 - 100 / (1 + EMA_14(gain) / EMA_14(loss))", "time t close (trailing Wilder EWM)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("MACD_Line", "FEATURE", "MACD line (12-day EMA minus 26-day EMA)", "EMA_12(Adj_Close) - EMA_26(Adj_Close)", "time t close (trailing EMAs)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("MACD_Signal", "FEATURE", "9-day EMA signal line of MACD", "EMA_9(MACD_Line)", "time t close (trailing EMA)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("MACD_Hist", "FEATURE", "MACD histogram", "MACD_Line_t - MACD_Signal_t", "time t close (trailing EMAs)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("ATR_14", "FEATURE", "14-day Wilder Average True Range", "EMA_14(max(H-L, |H-C_{t-1}|, |L-C_{t-1}|))", "time t close (trailing 14-day EWM)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("ATR_Pct_14", "FEATURE", "ATR_14 normalized by Adj_Close", "ATR_14_t / Adj_Close_t", "time t close (trailing 14-day EWM)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("BB_Upper", "FEATURE", "Upper Bollinger Band (20D SMA + 2 std)", "SMA_20_t + 2 * std(Adj_Close_{t-19..t})", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("BB_Lower", "FEATURE", "Lower Bollinger Band (20D SMA - 2 std)", "SMA_20_t - 2 * std(Adj_Close_{t-19..t})", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("BB_Width", "FEATURE", "Normalized Bollinger Band width", "(BB_Upper_t - BB_Lower_t) / SMA_20_t", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("BB_PctB", "FEATURE", "Bollinger Band %B position", "(Adj_Close_t - BB_Lower_t) / (BB_Upper_t - BB_Lower_t)", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Vol_20D", "FEATURE", "20-day rolling daily return standard deviation", "std(Daily_Return_{t-19..t})", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Volume_SMA_20", "FEATURE", "20-day simple moving average of Adj_Volume", "mean(Adj_Volume_{t-19..t})", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Volume_Ratio_20", "FEATURE", "Ratio of current Adj_Volume to 20-day Volume SMA", "Adj_Volume_t / Volume_SMA_20_t", "time t close (trailing 20 sessions)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Nifty50_Close", "FEATURE", "NIFTY 50 benchmark index closing level", "^NSEI Close at session t", "time t close", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Nifty50_Return", "FEATURE", "NIFTY 50 1-day percentage return", "(Nifty50_Close_t - Nifty50_Close_{t-1}) / Nifty50_Close_{t-1}", "time t close (uses t-1 to t)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("IndiaVIX_Close", "FEATURE", "India VIX closing volatility index (single-session gaps ffilled from t-1)", "^INDIAVIX Close at t (or t-1 if Macro_Imputed_Flag==1)", "time t close (or t-1 when forward-filled)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("IndiaVIX_Daily_Change", "FEATURE", "1-day point change in India VIX", "IndiaVIX_Close_t - IndiaVIX_Close_{t-1} (0.0 on imputed sessions)", "time t close (uses t-1 to t)", "SAFE_WHITELISTED_TIME_T", "TRUE"),
    ("Macro_Imputed_Flag", "FEATURE", "Binary indicator that IndiaVIX_Close was forward-filled from t-1", "1 if raw ^INDIAVIX missing at t else 0", "time t close (observation availability flag)", "SAFE_WHITELISTED_TIME_T", "TRUE"),

    # Prediction Targets (NOT ALLOWED as training features)
    ("Target_5D", "TARGET", "5-trading-day binary direction label", "1.0 if Forward_Return_5D > 0 else 0.0", "time t+5 (future outcome label)", "TARGET_VARIABLE_NOT_ALLOWED", "FALSE"),
    ("Target_3Class", "TARGET", "Volatility-adjusted 3-class direction label", "UP if ret > Threshold_5D, DOWN if ret < -Threshold_5D, else NEUTRAL", "time t+5 (future outcome label)", "TARGET_VARIABLE_NOT_ALLOWED", "FALSE"),
    ("Target_3Class_Num", "TARGET", "Numeric encoding of Target_3Class", "DOWN->0, NEUTRAL->1, UP->2", "time t+5 (future outcome label)", "TARGET_VARIABLE_NOT_ALLOWED", "FALSE"),

    # Forward-Looking Leakage Columns (STRICTLY NOT ALLOWED)
    ("Forward_Close_5D", "FORBIDDEN_FORWARD_LOOKING", "Adjusted Close price 5 trading sessions in the future", "Adj_Close_{t+5}", "time t+5 (FUTURE INFORMATION)", "CRITICAL_LEAKAGE_NOT_ALLOWED", "FALSE"),
    ("Forward_Return_5D", "FORBIDDEN_FORWARD_LOOKING", "Continuous 5-trading-day forward return", "(Adj_Close_{t+5} - Adj_Close_t) / Adj_Close_t", "time t+5 (FUTURE INFORMATION)", "CRITICAL_LEAKAGE_NOT_ALLOWED", "FALSE"),

    # Excluded Auxiliary / Raw / Corporate-Action Columns (NOT ALLOWED in model matrix)
    ("Open", "EXCLUDED_AUXILIARY", "Raw unadjusted Open price", "Yahoo Finance raw Open_t", "time t (unadjusted raw scale)", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("High", "EXCLUDED_AUXILIARY", "Raw unadjusted High price", "Yahoo Finance raw High_t", "time t (unadjusted raw scale)", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Low", "EXCLUDED_AUXILIARY", "Raw unadjusted Low price", "Yahoo Finance raw Low_t", "time t (unadjusted raw scale)", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Close", "EXCLUDED_AUXILIARY", "Raw unadjusted Close price", "Yahoo Finance raw Close_t", "time t (unadjusted raw scale)", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Volume", "EXCLUDED_AUXILIARY", "Raw unadjusted Volume", "Yahoo Finance raw Volume_t", "time t (unadjusted raw volume)", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Adjustment_Factor_k", "EXCLUDED_AUXILIARY", "Cumulative price back-adjustment factor", "Adj_Close_t / Close_t", "ex-post cumulative corporate action ratio", "EXCLUDED_EX_POST_FACTOR_NOT_ALLOWED", "FALSE"),
    ("Split_Factor_S", "EXCLUDED_AUXILIARY", "Cumulative future split multiplier", "prod_{tau > t} Split_Ratio_tau", "ex-post cumulative future split multiplier", "EXCLUDED_EX_POST_FACTOR_NOT_ALLOWED", "FALSE"),
    ("Dividends", "EXCLUDED_AUXILIARY", "Cash dividend declared on session t", "Yahoo Finance Dividends_t", "time t corporate action event", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Stock Splits", "EXCLUDED_AUXILIARY", "Stock split/bonus ratio declared on session t", "Yahoo Finance Stock Splits_t", "time t corporate action event", "EXCLUDED_NOT_IN_WHITELIST", "FALSE"),
    ("Threshold_5D", "EXCLUDED_AUXILIARY", "Volatility threshold used to label Target_3Class", "0.5 * Vol_20D_t * sqrt(5)", "time t (target construction auxiliary parameter)", "EXCLUDED_TARGET_HELPER_NOT_ALLOWED", "FALSE"),
]

def main():
    with open(WHITELIST_PATH, "r") as f:
        whitelist = json.load(f)

    panel_df = pd.read_csv(ORIG_PANEL_PATH)
    orig_cols = list(panel_df.columns)

    # Verify manifest covers every single column in original panel
    manifest_df = pd.DataFrame(
        MANIFEST_ENTRIES,
        columns=[
            "feature_name",
            "role",
            "feature_description",
            "formula_definition",
            "data_availability_time",
            "leakage_status",
            "allowed_for_training",
        ],
    )

    assert set(manifest_df["feature_name"]) == set(orig_cols), "Manifest must match original 51 columns exactly!"
    assert len(manifest_df) == len(orig_cols) == 51

    allowed_from_manifest = manifest_df.loc[manifest_df["allowed_for_training"] == "TRUE", "feature_name"].tolist()
    assert allowed_from_manifest == whitelist["approved_features"], "Manifest TRUE features must match whitelist!"

    manifest_path = os.path.join(REMEDIATION_DIR, "feature_manifest.csv")
    manifest_df.to_csv(manifest_path, index=False)
    print(f"Saved feature manifest ({len(manifest_df)} rows) to {manifest_path}")

    # Build derived feature-safe datasets (strictly read-only on original panel)
    metadata_cols = whitelist["metadata_columns"]
    feature_cols = whitelist["approved_features"]
    target_cols = whitelist["target_columns"]

    # Order: Metadata -> Approved Features -> Targets
    safe_cols = metadata_cols + feature_cols + target_cols
    safe_df = panel_df[safe_cols].copy()

    safe_panel_path = os.path.join(REMEDIATION_DIR, "feature_safe_panel_dataset.csv")
    safe_df.to_csv(safe_panel_path, index=False)
    print(f"Saved feature-safe panel dataset ({safe_df.shape[0]} rows x {safe_df.shape[1]} cols) to {safe_panel_path}")

    # Also export strictly separated matrices: X, y, metadata
    X_df = panel_df[feature_cols].copy()
    y_df = panel_df[target_cols].copy()
    meta_df = panel_df[metadata_cols].copy()

    X_df.to_csv(os.path.join(REMEDIATION_DIR, "model_features_X.csv"), index=False)
    y_df.to_csv(os.path.join(REMEDIATION_DIR, "targets_y.csv"), index=False)
    meta_df.to_csv(os.path.join(REMEDIATION_DIR, "metadata.csv"), index=False)
    print(f"Saved separated files: model_features_X.csv {X_df.shape}, targets_y.csv {y_df.shape}, metadata.csv {meta_df.shape}")

if __name__ == "__main__":
    main()
