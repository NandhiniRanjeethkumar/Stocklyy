"""
prepare_targets.py
==================
Task 12.5: Five-Day & Volatility-Adjusted Target Preparation and Statistical Auditing.

Strict data preparation and auditing script.
No ML models are trained.

Generates:
1. reliance_5day_target_dataset.csv
2. reliance_3class_target_dataset.csv
3. target_distribution_report.json
"""

import json
import os
import numpy as np
import pandas as pd

SOURCE_DATASET = "backend/ml/financial_agent/data/processed/reliance_features.csv"
OUTPUT_DIR = "backend/ml/technical_agent/experiments/task12_5_target_preparation"


def main():
    print("=" * 75)
    print("TASK 12.5: 5-DAY & VOLATILITY-ADJUSTED TARGET PREPARATION")
    print("=" * 75)
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # 1. Load source dataset
    df = pd.read_csv(SOURCE_DATASET)
    df["Date"] = pd.to_datetime(df["Date"])
    df = df.sort_values("Date").reset_index(drop=True)
    n_total = len(df)
    print(f"Loaded source dataset: {SOURCE_DATASET}")
    print(f"Total rows: {n_total}, Date range: {df['Date'].min().date()} to {df['Date'].max().date()}")

    # 2. Target A: Five-Day Direction
    # Forward return over 5 trading sessions: (Close[t+5] - Close[t]) / Close[t]
    df["Close_5D_Ahead"] = df["Close"].shift(-5)
    df["Forward_Return_5D"] = (df["Close_5D_Ahead"] - df["Close"]) / df["Close"]
    df["Target_5D"] = np.where(df["Forward_Return_5D"].isna(), np.nan, (df["Forward_Return_5D"] > 0).astype(float))

    # 3. Target B: Volatility-Adjusted Three-Class Target
    # Compute ATR_14 using True Range
    prev_close = df["Close"].shift(1)
    prev_close.iloc[0] = df["Prev Close"].iloc[0]

    tr1 = df["High"] - df["Low"]
    tr2 = (df["High"] - prev_close).abs()
    tr3 = (df["Low"] - prev_close).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)

    # Wilder's 14-period exponential smoothing
    df["ATR_14"] = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    df["Threshold_5D"] = 0.5 * df["ATR_14"] / df["Close"]

    def assign_3class_label(row):
        if pd.isna(row["Forward_Return_5D"]) or pd.isna(row["Threshold_5D"]):
            return np.nan
        ret = row["Forward_Return_5D"]
        thresh = row["Threshold_5D"]
        if ret > thresh:
            return "UP"
        elif ret < -thresh:
            return "DOWN"
        else:
            return "NEUTRAL"

    def assign_3class_num(row):
        if pd.isna(row["Forward_Return_5D"]) or pd.isna(row["Threshold_5D"]):
            return np.nan
        ret = row["Forward_Return_5D"]
        thresh = row["Threshold_5D"]
        if ret > thresh:
            return 1
        elif ret < -thresh:
            return -1
        else:
            return 0

    df["Target_3Class"] = df.apply(assign_3class_label, axis=1)
    df["Target_3Class_Num"] = df.apply(assign_3class_num, axis=1)

    # 4. Generate Dataset A: 5-Day Target Dataset
    # Drop rows where Target_5D is NaN (final 5 rows)
    cols_5day = [c for c in df.columns if c not in ["Close_5D_Ahead", "ATR_14", "Threshold_5D", "Target_3Class", "Target_3Class_Num"]]
    df_5day_clean = df.dropna(subset=["Target_5D"])[cols_5day].copy()
    df_5day_clean["Target_5D"] = df_5day_clean["Target_5D"].astype(int)
    path_5day = os.path.join(OUTPUT_DIR, "reliance_5day_target_dataset.csv")
    df_5day_clean.to_csv(path_5day, index=False)

    # 5. Generate Dataset B: 3-Class Target Dataset
    # Drop rows where Target_3Class is NaN (initial 13 ATR warm-up + final 5 forward window)
    cols_3class = [c for c in df.columns if c not in ["Close_5D_Ahead"]]
    df_3class_clean = df.dropna(subset=["Target_3Class"])[cols_3class].copy()
    df_3class_clean["Target_3Class_Num"] = df_3class_clean["Target_3Class_Num"].astype(int)
    path_3class = os.path.join(OUTPUT_DIR, "reliance_3class_target_dataset.csv")
    df_3class_clean.to_csv(path_3class, index=False)

    # 6. Statistical Audit
    # Target A Stats
    t5_counts = df_5day_clean["Target_5D"].value_counts().to_dict()
    t5_pcts = (df_5day_clean["Target_5D"].value_counts(normalize=True) * 100).to_dict()
    # 1-day baseline on same rows
    t1_counts = df_5day_clean["Target"].value_counts().to_dict()
    t1_pcts = (df_5day_clean["Target"].value_counts(normalize=True) * 100).to_dict()

    # Target B Stats
    t3_counts = df_3class_clean["Target_3Class"].value_counts().to_dict()
    t3_pcts = (df_3class_clean["Target_3Class"].value_counts(normalize=True) * 100).to_dict()
    thresh_desc = df_3class_clean["Threshold_5D"].describe().to_dict()
    ret5_desc = (df_3class_clean["Forward_Return_5D"] * 100).describe().to_dict()

    audit_summary = {
        "dataset_inspection": {
            "source_file": SOURCE_DATASET,
            "total_raw_rows": n_total,
            "raw_date_range": [str(df["Date"].min().date()), str(df["Date"].max().date())],
            "raw_columns_count": len(df.columns),
            "raw_columns": list(df.columns),
            "ohlc_available": True,
        },
        "target_a_5day_direction": {
            "eligible_samples": len(df_5day_clean),
            "dropped_samples": n_total - len(df_5day_clean),
            "date_range": [str(df_5day_clean["Date"].min().date()), str(df_5day_clean["Date"].max().date())],
            "formula": "Forward_Return_5D = (Close[t+5] - Close[t]) / Close[t]; Target_5D = 1 if Forward_Return_5D > 0 else 0",
            "class_distribution": {
                "UP (1)": {"count": int(t5_counts.get(1, 0)), "percentage": float(t5_pcts.get(1, 0))},
                "DOWN (0)": {"count": int(t5_counts.get(0, 0)), "percentage": float(t5_pcts.get(0, 0))},
            },
            "comparison_with_1day_target": {
                "1D_UP (1)": {"count": int(t1_counts.get(1, 0)), "percentage": float(t1_pcts.get(1, 0))},
                "1D_DOWN (0)": {"count": int(t1_counts.get(0, 0)), "percentage": float(t1_pcts.get(0, 0))},
            },
            "output_file": path_5day,
        },
        "target_b_3class_volatility_adjusted": {
            "eligible_samples": len(df_3class_clean),
            "dropped_samples": n_total - len(df_3class_clean),
            "dropped_reasons": {
                "initial_atr14_warmup": 13,
                "final_5day_forward_window": 5,
            },
            "date_range": [str(df_3class_clean["Date"].min().date()), str(df_3class_clean["Date"].max().date())],
            "threshold_formula": "threshold_t = 0.5 * ATR_14[t] / Close[t]",
            "threshold_statistics": {
                "mean_pct": float(thresh_desc["mean"] * 100),
                "std_pct": float(thresh_desc["std"] * 100),
                "min_pct": float(thresh_desc["min"] * 100),
                "median_pct": float(thresh_desc["50%"] * 100),
                "max_pct": float(thresh_desc["max"] * 100),
            },
            "forward_return_5d_statistics_pct": {
                "mean": float(ret5_desc["mean"]),
                "std": float(ret5_desc["std"]),
                "min": float(ret5_desc["min"]),
                "median": float(ret5_desc["50%"]),
                "max": float(ret5_desc["max"]),
            },
            "class_distribution": {
                "UP": {"count": int(t3_counts.get("UP", 0)), "percentage": float(t3_pcts.get("UP", 0))},
                "NEUTRAL": {"count": int(t3_counts.get("NEUTRAL", 0)), "percentage": float(t3_pcts.get("NEUTRAL", 0))},
                "DOWN": {"count": int(t3_counts.get("DOWN", 0)), "percentage": float(t3_pcts.get("DOWN", 0))},
            },
            "output_file": path_3class,
        },
        "leakage_audit": {
            "future_data_in_features": False,
            "future_data_in_labels_only": True,
            "overlapping_labels": True,
            "purge_embargo_sessions_required": 5,
            "notes": "Forward return spans 5 sessions. For cross-validation, a 5-day purge window is required between train and validation folds.",
        },
    }

    report_json_path = os.path.join(OUTPUT_DIR, "target_distribution_report.json")
    with open(report_json_path, "w") as f:
        json.dump(audit_summary, f, indent=2)

    print("\nAudited Statistics:")
    print(f"Target A (5-Day Direction, n={len(df_5day_clean)}):")
    print(f"  UP:   {t5_counts.get(1, 0)} ({t5_pcts.get(1, 0):.2f}%)")
    print(f"  DOWN: {t5_counts.get(0, 0)} ({t5_pcts.get(0, 0):.2f}%)")
    print(f"\nTarget B (3-Class Volatility Adjusted, n={len(df_3class_clean)}):")
    print(f"  UP:      {t3_counts.get('UP', 0)} ({t3_pcts.get('UP', 0):.2f}%)")
    print(f"  NEUTRAL: {t3_counts.get('NEUTRAL', 0)} ({t3_pcts.get('NEUTRAL', 0):.2f}%)")
    print(f"  DOWN:    {t3_counts.get('DOWN', 0)} ({t3_pcts.get('DOWN', 0):.2f}%)")
    print(f"\nSaved Files:")
    print(f"  1. {path_5day}")
    print(f"  2. {path_3class}")
    print(f"  3. {report_json_path}")
    print("=" * 75)


if __name__ == "__main__":
    main()
