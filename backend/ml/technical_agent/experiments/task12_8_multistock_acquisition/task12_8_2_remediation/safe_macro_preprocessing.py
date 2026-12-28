"""
Task 12.8.2 — Safe Macro Data Preprocessing Implementation
Addresses Audit Finding F-04 by eliminating `.bfill()` and enforcing strict causal forward-fill rules:
1. Uses forward-fill ONLY for isolated single-session gaps (`max_consecutive_gaps == 1`).
2. Never backfills from future observations (no `.bfill()`, no `method='bfill'`).
3. Raises ValueError if the initial observation in the window is missing and cannot be resolved from t-1 history.
4. Raises ValueError if consecutive gap length > 1 or imputation rate exceeds 0.5% ceiling.
5. Preserves `Macro_Imputed_Flag`.
"""

import os
import pandas as pd
import numpy as np

RAW_MACRO_PATH = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/raw/raw_macro_data.csv"
ORIG_PANEL_PATH = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/multistock_panel_dataset.csv"


def _max_consecutive_true(bool_series: pd.Series) -> int:
    """Return the maximum consecutive run length of True values."""
    if bool_series.empty or not bool_series.any():
        return 0
    groups = (~bool_series).cumsum()
    runs = bool_series.groupby(groups).sum()
    return int(runs.max())


def preprocess_macro_series_safe(
    raw_macro_df: pd.DataFrame,
    start_obs: str = "2014-01-01",
    end_obs: str = "2023-12-31",
    max_imputation_rate: float = 0.005,
) -> pd.DataFrame:
    """
    Safely align and preprocess macro benchmark series (^NSEI and ^INDIAVIX)
    without any future-looking backfill operations.
    """
    df = raw_macro_df.copy()
    df["Date"] = pd.to_datetime(df["Date"]).dt.strftime("%Y-%m-%d")

    nsei = df[df["Symbol"] == "^NSEI"].sort_values("Date").reset_index(drop=True)
    vix = df[df["Symbol"] == "^INDIAVIX"].sort_values("Date").reset_index(drop=True)

    if nsei.empty or vix.empty:
        raise ValueError("Missing required macro symbol (^NSEI or ^INDIAVIX).")

    # Master trading calendar from ^NSEI in the observation window
    nsei_obs = nsei[(nsei["Date"] >= start_obs) & (nsei["Date"] <= end_obs)].copy()
    if nsei_obs.empty:
        raise ValueError(f"No ^NSEI sessions found in window [{start_obs}, {end_obs}].")

    master_calendar = sorted(nsei_obs["Date"].unique().tolist())

    # Compute causal returns on full pre-warmed ^NSEI history before filtering
    nsei["Nifty50_Close"] = nsei["Close"]
    nsei["Nifty50_Return"] = nsei["Close"].pct_change()

    # Align ^NSEI onto master calendar
    cal_df = pd.DataFrame({"Date": master_calendar})
    cal_df = cal_df.merge(
        nsei[["Date", "Nifty50_Close", "Nifty50_Return"]],
        on="Date",
        how="left",
    )

    if cal_df["Nifty50_Close"].isnull().any():
        raise ValueError("Master calendar alignment failed: ^NSEI has missing Close values.")
    if cal_df["Nifty50_Return"].isnull().any():
        raise ValueError("Initial ^NSEI return is missing (insufficient pre-window warmup).")

    # Align ^INDIAVIX onto full history up to end_obs so pre-window t-1 values are available if needed
    all_dates_pre_and_obs = sorted(
        set(master_calendar).union(
            set(vix[vix["Date"] < start_obs]["Date"].tolist())
        )
    )
    full_vix_frame = pd.DataFrame({"Date": all_dates_pre_and_obs}).merge(
        vix[["Date", "Close"]].rename(columns={"Close": "IndiaVIX_Raw"}),
        on="Date",
        how="left",
    )

    # Filter to observation window AFTER identifying whether pre-window history resolves day 0
    obs_mask = (full_vix_frame["Date"] >= start_obs) & (full_vix_frame["Date"] <= end_obs)
    if not obs_mask.any():
        raise ValueError("Observation window contains zero dates.")

    # Check consecutive gaps inside observation window BEFORE imputation
    obs_vix_missing = full_vix_frame.loc[obs_mask, "IndiaVIX_Raw"].isnull()
    max_gap_len = _max_consecutive_true(obs_vix_missing)
    if max_gap_len > 1:
        raise ValueError(
            f"Multi-session VIX gap detected (consecutive length={max_gap_len} > 1). "
            "Isolated-single-session rule violated."
        )

    imputation_rate = float(obs_vix_missing.sum()) / float(len(master_calendar))
    if imputation_rate > max_imputation_rate:
        raise ValueError(
            f"VIX imputation rate {imputation_rate:.4%} exceeds ceiling {max_imputation_rate:.2%}."
        )

    # Record imputation flag before forward-fill
    full_vix_frame["Macro_Imputed_Flag"] = full_vix_frame["IndiaVIX_Raw"].isnull().astype(int)

    # Strictly causal forward-fill ONLY (never fill from future observations)
    full_vix_frame["IndiaVIX_Close"] = full_vix_frame["IndiaVIX_Raw"].ffill()

    # Slice back strictly to observation master calendar
    obs_vix = full_vix_frame[full_vix_frame["Date"].isin(master_calendar)].sort_values("Date").reset_index(drop=True)

    # Explicit boundary check: initial macro observation MUST NOT be missing
    if pd.isnull(obs_vix.loc[0, "IndiaVIX_Close"]):
        raise ValueError(
            f"Initial macro observation at {obs_vix.loc[0, 'Date']} is missing and cannot be resolved "
            "from t-1 history. Backfill from future observations is strictly prohibited."
        )

    if obs_vix["IndiaVIX_Close"].isnull().any():
        raise ValueError("Unresolved missing IndiaVIX_Close values remain after forward-fill.")

    # Causal daily change: 0.0 on imputed sessions (where t is carried forward from t-1), raw diff otherwise
    vix_raw_diff = vix[["Date", "Close"]].copy()
    vix_raw_diff["Raw_Diff"] = vix_raw_diff["Close"].diff()

    obs_vix = obs_vix.merge(vix_raw_diff[["Date", "Raw_Diff"]], on="Date", how="left")
    obs_vix["IndiaVIX_Daily_Change"] = np.where(
        obs_vix["Macro_Imputed_Flag"] == 1,
        0.0,
        obs_vix["Raw_Diff"].fillna(0.0),
    )

    if pd.isnull(obs_vix.loc[0, "IndiaVIX_Daily_Change"]):
        raise ValueError("Initial IndiaVIX_Daily_Change is null.")

    result = cal_df.merge(
        obs_vix[["Date", "IndiaVIX_Close", "IndiaVIX_Daily_Change", "Macro_Imputed_Flag"]],
        on="Date",
        how="inner",
    )
    return result


def run_self_verification() -> dict:
    """Verify real-data equivalence and negative safety checks."""
    raw_macro_df = pd.read_csv(RAW_MACRO_PATH)
    safe_macro = preprocess_macro_series_safe(raw_macro_df)

    # 1. Compare with original audited panel macro columns
    orig_panel = pd.read_csv(ORIG_PANEL_PATH)
    orig_macro = (
        orig_panel[["Date", "Nifty50_Close", "Nifty50_Return", "IndiaVIX_Close", "IndiaVIX_Daily_Change", "Macro_Imputed_Flag"]]
        .drop_duplicates(subset=["Date"])
        .sort_values("Date")
        .reset_index(drop=True)
    )

    assert len(safe_macro) == len(orig_macro) == 2453
    assert (safe_macro["Date"] == orig_macro["Date"]).all()
    assert np.allclose(safe_macro["Nifty50_Close"], orig_macro["Nifty50_Close"])
    assert np.allclose(safe_macro["Nifty50_Return"], orig_macro["Nifty50_Return"])
    assert np.allclose(safe_macro["IndiaVIX_Close"], orig_macro["IndiaVIX_Close"])
    assert np.allclose(safe_macro["IndiaVIX_Daily_Change"], orig_macro["IndiaVIX_Daily_Change"])
    assert (safe_macro["Macro_Imputed_Flag"] == orig_macro["Macro_Imputed_Flag"]).all()

    # 2. Negative Test A: Missing initial observation with no t-1 history MUST raise ValueError
    broken_init = raw_macro_df[
        ~((raw_macro_df["Symbol"] == "^INDIAVIX") & (raw_macro_df["Date"] <= "2014-01-02"))
    ].copy()
    init_error_caught = False
    try:
        preprocess_macro_series_safe(broken_init)
    except ValueError:
        init_error_caught = True
    assert init_error_caught, "Failed to raise ValueError when initial macro value was missing!"

    # 3. Negative Test B: Multi-day consecutive VIX gap MUST raise ValueError
    broken_multiday = raw_macro_df[
        ~((raw_macro_df["Symbol"] == "^INDIAVIX") & (raw_macro_df["Date"].isin(["2020-01-02", "2020-01-03"])))
    ].copy()
    gap_error_caught = False
    try:
        preprocess_macro_series_safe(broken_multiday)
    except ValueError:
        gap_error_caught = True
    assert gap_error_caught, "Failed to raise ValueError on multi-day consecutive VIX gap!"

    return {
        "master_dates": len(safe_macro),
        "imputed_vix_sessions": int(safe_macro["Macro_Imputed_Flag"].sum()),
        "imputation_rate_pct": round(float(safe_macro["Macro_Imputed_Flag"].mean()) * 100.0, 4),
        "matches_audited_panel_macro_exactly": True,
        "missing_initial_value_raises_error": init_error_caught,
        "multiday_gap_raises_error": gap_error_caught,
    }


if __name__ == "__main__":
    summary = run_self_verification()
    print("Safe macro preprocessing verification passed:")
    for k, v in summary.items():
        print(f"  {k}: {v}")
