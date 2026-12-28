"""
Generate primary_feature_set_review.csv cleanly from audited Task 12.8.2 & 12.8.3 metadata.
Does NOT train models, fit scalers, or modify any upstream files.
"""

import json
import os
import pandas as pd

OUT_DIR = "backend/ml/technical_agent/experiments/task12_9_experimental_protocol"
MANIFEST_PATH = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_2_remediation/feature_manifest.csv"
SEMANTIC_PATH = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/task12_8_3_independent_audit/feature_semantic_audit.csv"
PRIMARY_JSON = os.path.join(OUT_DIR, "primary_feature_set.json")

DESCRIPTIONS = {
    "Daily_Return": (
        "1-day simple percentage return",
        "Dimensionless return from t-1 to t; directly comparable across stocks regardless of share price.",
        "SCALE_NORMALISED_STATIONARY",
        "Fat tails during macro shocks; ignores overnight vs intraday decomposition."
    ),
    "Log_Return": (
        "1-day continuously compounded logarithmic return",
        "Time-additive dimensionless return; symmetric across gains/losses and scale-invariant across stocks.",
        "SCALE_NORMALISED_STATIONARY",
        "Collinear with Daily_Return for small daily moves; fat-tailed during extreme crashes."
    ),
    "Intraday_Return": (
        "Session Open-to-Close percentage return",
        "Measures intraday buying/selling pressure independent of overnight gap or stock price level.",
        "SCALE_NORMALISED_STATIONARY",
        "Proportional adjustment preserves intraday ratios on Yahoo OHLC, but ex-dividend open/close gaps may occur."
    ),
    "Price_Range": (
        "Intraday High-Low normalized range",
        "Scale-free intraday volatility proxy comparable across ₹190 and ₹6,100 stocks.",
        "SCALE_NORMALISED_STATIONARY",
        "Sensitive to single-session intraday spikes; positively skewed."
    ),
    "Close_to_SMA_10": (
        "Short-term price extension ratio vs 10-day SMA",
        "Expresses trend position as a dimensionless multiplier (~1.00) invariant to price level or splits.",
        "SCALE_NORMALISED_STATIONARY",
        "Slightly right-skewed; assumes constant dividend/split scaling within trailing 10-day window."
    ),
    "Close_to_SMA_20": (
        "Medium-term price extension ratio vs 20-day SMA",
        "Normalizes 20-day mean reversion/momentum across stocks of arbitrary rupee price.",
        "SCALE_NORMALISED_STATIONARY",
        "Correlated with Close_to_SMA_10 and BB_PctB; minor scaling distortion only on ex-dividend dates."
    ),
    "Close_to_SMA_50": (
        "Intermediate trend extension ratio vs 50-day SMA",
        "Captures 50-day trend regime as a dimensionless ratio with 1.01x cross-stock mean spread.",
        "SCALE_NORMALISED_STATIONARY",
        "Slower reaction to regime shifts; reflects 50-day trailing anchor."
    ),
    "RSI_14": (
        "14-day Wilder Relative Strength Index oscillator",
        "Bounded [0, 100] momentum oscillator; cross-stock means cluster tightly (51.86-54.23).",
        "APPROXIMATELY_NORMALISED_BOUNDED",
        "Non-linear saturation near 0/100; Wilder EWM initialization depends slightly on pre-sample length (warmed via 2013)."
    ),
    "ATR_Pct_14": (
        "14-day Wilder ATR normalized by current Adj_Close",
        "Measures multi-day realized range volatility in percentage terms rather than rupees (1.42x cross-stock spread).",
        "SCALE_NORMALISED_STATIONARY",
        "Displays cyclical volatility clustering and Train->Test volatility compression (2.43% -> 1.77%)."
    ),
    "BB_Width": (
        "20-day Bollinger Band width normalized by SMA_20",
        "Dimensionless volatility squeeze/expansion metric comparable across all 10 equities.",
        "SCALE_NORMALISED_STATIONARY",
        "Derived from 20-day sample std; redundant/correlated with Vol_20D and ATR_Pct_14."
    ),
    "BB_PctB": (
        "Normalized price position within 20-day Bollinger Bands",
        "Dimensionless mean-reversion/breakout oscillator centered near 0.5 regardless of stock price.",
        "APPROXIMATELY_NORMALISED_UNBOUNDED_T_RATIO",
        "Can exceed [0, 1] during breakouts; unstable if 20-day price variance approaches zero (none observed)."
    ),
    "Vol_20D": (
        "20-day rolling daily return standard deviation",
        "Scale-invariant realized return volatility directly comparable across stocks.",
        "SCALE_NORMALISED_STATIONARY",
        "Backward-looking trailing std; exhibits volatility regime drift (Train 1.62% vs Test 1.15%)."
    ),
    "Volume_Ratio_20": (
        "Current split-adjusted volume relative to 20-day average volume",
        "Removes 36.5x cross-stock share-volume differences and secular liquidity drift by normalizing against stock's own 20D baseline.",
        "SCALE_NORMALISED_STATIONARY",
        "Positively skewed during earnings/news spikes; assumes S_t split multiplier is constant across the 20-day window."
    ),
    "Nifty50_Return": (
        "1-day percentage return of NIFTY 50 benchmark index",
        "Stationary macro market direction signal shared causally across all stocks on date t.",
        "SCALE_NORMALISED_STATIONARY",
        "Identical value across all 10 stocks per date; captures only broad market beta moves."
    ),
    "IndiaVIX_Close": (
        "India VIX implied market volatility index (percentage points)",
        "Quoted in annualized percentage volatility points (~10-84), independent of rupee price scale.",
        "APPROXIMATELY_NORMALISED_REGIME_LEVEL",
        "Right-skewed macro regime variable (Train mean 17.52 vs Test mean 14.06); 12 single-session gaps ffilled from t-1."
    ),
    "IndiaVIX_Daily_Change": (
        "1-day change in India VIX (percentage points)",
        "Stationary daily volatility shock signal; centered near 0.0 across splits.",
        "SCALE_NORMALISED_STATIONARY",
        "Exactly 0.0 on the 12 forward-filled VIX sessions (Macro_Imputed_Flag == 1)."
    ),
}


def main():
    with open(PRIMARY_JSON, "r") as f:
        cfg = json.load(f)

    manifest = pd.read_csv(MANIFEST_PATH, dtype=str, keep_default_na=False)
    sem = pd.read_csv(SEMANTIC_PATH)

    primary_set = set(cfg["primary_features"])
    level_set = set(cfg["excluded_unnormalised_level_features"])
    flag_set = set(cfg["excluded_quality_flag_features"])

    rows = []
    for _, srow in sem.iterrows():
        col = srow["feature_name"]
        mrow = manifest[manifest["feature_name"] == col].iloc[0]

        if col in primary_set:
            included = "TRUE"
            tech_meaning, pooled_why, norm_class, limits = DESCRIPTIONS[col]
            excl_reason = "N/A (Included in Primary Experiment A)"
        elif col in flag_set:
            included = "FALSE"
            tech_meaning = mrow["feature_description"]
            pooled_why = "Excluded from primary predictive features; retained as diagnostic data-quality metadata."
            norm_class = "SPARSE_BINARY_QUALITY_FLAG"
            limits = "Near-zero variance in TRAIN (1/1712 dates = 0.058%) and uneven prevalence in VAL (9/362 = 2.49%) per AUD-05."
            excl_reason = "AUD-05: Sparse missingness flag rather than economic/technical signal; resolves 16-vs-17 audit count transparently."
        elif col in level_set:
            included = "FALSE"
            tech_meaning = mrow["feature_description"]
            pooled_why = "Excluded from Primary Experiment A; retained only for secondary diagnostic Ablation Experiment B."
            norm_class = "NON_STATIONARY_LEVEL_UNNORMALISED"
            limits = (
                f"AUD-01: Cross-stock mean spread {srow['symbol_min_mean']} to {srow['symbol_max_mean']} "
                f"(indirect Symbol fingerprinting) and Train->Test drift ({srow['train_mean']} -> {srow['test_mean']}). "
                f"{srow['ex_post_adjustment_note']}"
            )
            excl_reason = "AUD-01: Unnormalised price, rupee-unit, volume, or index level."
        else:
            raise ValueError(f"Unexpected column {col}")

        rows.append({
            "column_name": col,
            "included_in_primary": included,
            "included_in_ablation_b": "TRUE",
            "formula": mrow["formula_definition"],
            "economic_technical_meaning": tech_meaning,
            "pooled_learning_suitability": pooled_why,
            "data_availability_timestamp": mrow["data_availability_time"],
            "stationarity_normalisation_class": norm_class,
            "known_limitations": limits,
            "exclusion_reason_if_excluded": excl_reason,
        })

    out_df = pd.DataFrame(rows)
    out_path = os.path.join(OUT_DIR, "primary_feature_set_review.csv")
    out_df.to_csv(out_path, index=False)
    print(f"Saved {out_path} ({len(out_df)} total rows; primary TRUE={(out_df['included_in_primary']=='TRUE').sum()})")


if __name__ == "__main__":
    main()
