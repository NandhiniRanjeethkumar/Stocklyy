"""
Task 12.10 — Phase 1: Preflight Validation
Independently validates all 12 protocol requirements before any model training occurs.
"""

import hashlib
import json
import os
import platform
import sys
import pandas as pd
import numpy as np
import sklearn
import lightgbm
import scipy

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
REM_DIR = os.path.join(BASE_DIR, "task12_8_2_remediation")
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
RAW_DIR = os.path.join(BASE_DIR, "raw")
PROTO_DIR = "backend/ml/technical_agent/experiments/task12_9_1_protocol_finalisation"
OUT_DIR = "backend/ml/technical_agent/experiments/task12_10_multistock_training"

EXPECTED_SHA256 = {
    os.path.join(PROCESSED_DIR, "multistock_panel_dataset.csv"): "5b119e93a004576a4c057445fd558ca1c315eda109d521679dccd4c3199e5d4e",
    os.path.join(RAW_DIR, "raw_stock_data.csv"): "c8328b115c9a25577bf084c69c46a4fa8163651eb662cbe21d87913af4adf47a",
    os.path.join(RAW_DIR, "raw_macro_data.csv"): "355b2d541689a14ae9fae39c35b2f0dae18af1ffc09e19852c68687b1d493686",
    os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv"): "34f4a16c89b305534d2bbf410c72499219117a8cd89b8d48c8a10cb64a55eb51",
    os.path.join(REM_DIR, "model_features_X.csv"): "a02e069d049434da61c00f01ce1de9b079acbd3b3c49836fe1281a1a44f61f6a",
    os.path.join(REM_DIR, "targets_y.csv"): "64dbbf2f411a00e1c07640fc71025cd1aac07cb79ca0f02afc49ff593289731e",
    os.path.join(REM_DIR, "metadata.csv"): "3ff035350ceba765b84396106f3915d21aa86d2a8d0e253daec3c00acb1a7ea1",
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    checks = []

    def record(cid: int, name: str, passed: bool, details: str):
        status = "PASS" if passed else "FAIL"
        checks.append({"check_id": cid, "check_name": name, "status": status, "details": details})
        if not passed:
            raise RuntimeError(f"PREFLIGHT STOP [{cid}: {name}]: {details}")

    # 1. Input files exist
    required_files = [
        os.path.join(REM_DIR, "model_features_X.csv"),
        os.path.join(REM_DIR, "targets_y.csv"),
        os.path.join(REM_DIR, "metadata.csv"),
        os.path.join(PROCESSED_DIR, "adjusted_stock_data.csv"),
        os.path.join(RAW_DIR, "raw_macro_data.csv"),
        os.path.join(PROTO_DIR, "primary_feature_set.json"),
        os.path.join(PROTO_DIR, "macro_context_feature_set.json"),
        os.path.join(PROTO_DIR, "full_feature_ablation_set.json"),
        os.path.join(PROTO_DIR, "walk_forward_fold_definitions.csv"),
    ]
    missing = [p for p in required_files if not os.path.exists(p)]
    record(1, "Input Files Exist", len(missing) == 0, f"All {len(required_files)} required input/protocol files verified present; missing={missing}")

    # 2. SHA-256 Checksums
    recorded_hashes = {}
    mismatches = []
    for p, exp in EXPECTED_SHA256.items():
        actual = sha256_file(p)
        recorded_hashes[p] = actual
        if actual != exp:
            mismatches.append(p)
    for p in required_files:
        if p not in recorded_hashes:
            recorded_hashes[p] = sha256_file(p)
    record(2, "SHA-256 Checksums Verified", len(mismatches) == 0, f"All 7 tracked data artifacts match expected Task 12.8.3 SHA-256 checksums; mismatches={mismatches}")

    # Load data
    X = pd.read_csv(os.path.join(REM_DIR, "model_features_X.csv"))
    y = pd.read_csv(os.path.join(REM_DIR, "targets_y.csv"))
    meta = pd.read_csv(os.path.join(REM_DIR, "metadata.csv"))
    orig = pd.read_csv(os.path.join(PROCESSED_DIR, "multistock_panel_dataset.csv"))
    ga = json.load(open(os.path.join(PROTO_DIR, "primary_feature_set.json")))
    gb = json.load(open(os.path.join(PROTO_DIR, "macro_context_feature_set.json")))
    gc = json.load(open(os.path.join(PROTO_DIR, "full_feature_ablation_set.json")))
    wf_csv = pd.read_csv(os.path.join(PROTO_DIR, "walk_forward_fold_definitions.csv"))

    # 3. Dataset dimensions
    dim_ok = (X.shape == (24530, 33)) and (y.shape == (24530, 3)) and (meta.shape == (24530, 3))
    record(3, "Dataset Dimensions Match Protocol", dim_ok, f"X={X.shape}, y={y.shape}, meta={meta.shape}")

    # 4. Feature group definitions valid and exact
    fa, fb, fc = ga["features"], gb["features"], gc["features"]
    grp_ok = (
        len(fa) == 15
        and len(fb) == 16
        and len(fc) == 33
        and set(fb) - set(fa) == {"IndiaVIX_Close"}
        and set(fb).issubset(set(fc))
        and set(fc) == set(X.columns)
        and "Macro_Imputed_Flag" not in fa
        and "Macro_Imputed_Flag" not in fb
    )
    record(4, "Feature Group Definitions Valid", grp_ok, f"Group A={len(fa)}, Group B={len(fb)}, Group C={len(fc)}; Macro_Imputed_Flag excluded from A & B")

    # 5. X, y, and metadata row alignment & target formulas
    align_ok = (
        meta.equals(orig[["Date", "Symbol", "Split"]])
        and y.equals(orig[["Target_5D", "Target_3Class", "Target_3Class_Num"]])
        and np.allclose(X.to_numpy(), orig[list(X.columns)].to_numpy())
        and bool((y["Target_5D"] == (orig["Forward_Return_5D"] > 0).astype(float)).all())
        and bool((y["Target_3Class"].map({"DOWN": 0, "NEUTRAL": 1, "UP": 2}) == y["Target_3Class_Num"]).all())
    )
    record(5, "Row Alignment & Target Formulas", align_ok, "X, y, meta exact row-for-row match with original panel; Target_5D and Target_3Class 100% consistent")

    # 6. Target distributions computed per partition
    dist_rows = []
    for sp in ["TRAIN", "PURGE_1", "VAL", "PURGE_2", "TEST"]:
        sub_y = y[meta["Split"] == sp]
        t5 = sub_y["Target_5D"].value_counts(normalize=True).to_dict()
        t3 = sub_y["Target_3Class"].value_counts(normalize=True).to_dict()
        dist_rows.append({
            "Split": sp,
            "Rows": int(len(sub_y)),
            "Target_5D_UP_Pct": round(t5.get(1.0, 0.0) * 100, 2),
            "Target_3Class_DOWN_Pct": round(t3.get("DOWN", 0.0) * 100, 2),
            "Target_3Class_NEUTRAL_Pct": round(t3.get("NEUTRAL", 0.0) * 100, 2),
            "Target_3Class_UP_Pct": round(t3.get("UP", 0.0) * 100, 2),
        })
    record(6, "Target Distributions Per Partition", True, json.dumps(dist_rows))

    # 7. Stock/date partition boundaries
    expected_bounds = {
        "TRAIN": (1712, 17120, "2014-01-02", "2020-12-31"),
        "PURGE_1": (5, 50, "2021-01-01", "2021-01-07"),
        "VAL": (362, 3620, "2021-01-08", "2022-06-24"),
        "PURGE_2": (5, 50, "2022-06-27", "2022-07-01"),
        "TEST": (369, 3690, "2022-07-04", "2023-12-29"),
    }
    bounds_ok = True
    for sp, (ed, er, smin, smax) in expected_bounds.items():
        sub = meta[meta["Split"] == sp]
        if not (sub["Date"].nunique() == ed and len(sub) == er and sub["Date"].min() == smin and sub["Date"].max() == smax):
            bounds_ok = False
    one_split_per_date = bool((meta.groupby("Date")["Split"].nunique() == 1).all())
    record(7, "Partition Boundaries Exact", bounds_ok and one_split_per_date, "All 5 partitions match exact dates/counts; every date maps to 1 Split across all stocks")

    # 8. Purge boundaries exact
    master_dates = sorted(meta["Date"].unique().tolist())
    didx = {d: i for i, d in enumerate(master_dates)}
    tr_last = didx[meta.loc[meta["Split"] == "TRAIN", "Date"].max()]
    va_first = didx[meta.loc[meta["Split"] == "VAL", "Date"].min()]
    va_last = didx[meta.loc[meta["Split"] == "VAL", "Date"].max()]
    te_first = didx[meta.loc[meta["Split"] == "TEST", "Date"].min()]
    purge_ok = (va_first - tr_last == 6) and (te_first - va_last == 6)
    record(8, "Purge Boundaries Exact (5 Sessions)", purge_ok, f"TRAIN->VAL gap={va_first - tr_last - 1} sessions; VAL->TEST gap={te_first - va_last - 1} sessions")

    # 9. Walk-forward fold CSV matches master calendar
    wf_ok = True
    for _, row in wf_csv.iterrows():
        tr_dates = [d for d in master_dates if row["train_start_date"] <= d <= row["train_end_date"]]
        pg_dates = [d for d in master_dates if row["purge_start_date"] <= d <= row["purge_end_date"]]
        va_dates = [d for d in master_dates if row["val_start_date"] <= d <= row["val_end_date"]]
        if not (
            len(tr_dates) == int(row["train_unique_dates"])
            and len(pg_dates) == int(row["purge_unique_dates"]) == 5
            and len(va_dates) == int(row["val_unique_dates"])
            and didx[row["train_end_date"]] + 5 < didx[row["val_start_date"]]
        ):
            wf_ok = False
    record(9, "Walk-Forward Folds Match CSV", wf_ok, f"All {len(wf_csv)} expanding folds verified against master calendar with 5-session purge")

    # 10. No forbidden columns present
    forbidden = {"Forward_Close_5D", "Forward_Return_5D", "Target_5D", "Target_3Class", "Target_3Class_Num", "Date", "Symbol", "Split", "Threshold_5D"}
    forb_ok = set(X.columns).isdisjoint(forbidden)
    record(10, "Zero Forbidden Columns in X", forb_ok, "Zero Forward_*, Target_*, Date, Symbol, Split, or Threshold_5D columns in X")

    # 11. No missing, infinite, or non-numeric feature values
    finite_ok = (
        all(np.issubdtype(dt, np.number) for dt in X.dtypes)
        and int(X.isnull().sum().sum()) == 0
        and int(np.isinf(X.to_numpy()).sum()) == 0
        and int(y.isnull().sum().sum()) == 0
        and int(meta.isnull().sum().sum()) == 0
    )
    record(11, "Zero Missing / Infinite / Invalid Values", finite_ok, "All 24,530x33 features numeric and finite; 0 nulls across X, y, meta")

    # 12. All 10 stocks represented equally in every partition
    stocks_ok = True
    for sp, (ed, _, _, _) in expected_bounds.items():
        sub = meta[meta["Split"] == sp]
        counts = sub.groupby("Symbol")["Date"].nunique()
        if len(counts) != 10 or not (counts == ed).all():
            stocks_ok = False
    record(12, "All 10 Stocks Represented Equally", stocks_ok, "All 10 NSE symbols present for 100% of dates in every split")

    # Save CSV + Report + Environment Metadata
    checks_df = pd.DataFrame(checks)
    checks_df.to_csv(os.path.join(OUT_DIR, "preflight_validation.csv"), index=False)

    env_meta = {
        "seed": 42,
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "packages": {
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scikit-learn": sklearn.__version__,
            "lightgbm": lightgbm.__version__,
            "scipy": scipy.__version__,
        },
        "input_sha256": recorded_hashes,
        "partition_distributions": dist_rows,
    }
    with open(os.path.join(OUT_DIR, "reproducibility_environment.json"), "w") as f:
        json.dump(env_meta, f, indent=2)

    report_lines = [
        "# Task 12.10 — Phase 1 Preflight Validation Report",
        "",
        "**Status:** **PREFLIGHT PASSED (12 / 12 CHECKS)**",
        f"**Python:** `{env_meta['python_version']}` | **pandas:** `{pd.__version__}` | **numpy:** `{np.__version__}` | **scikit-learn:** `{sklearn.__version__}` | **lightgbm:** `{lightgbm.__version__}` | **Seed:** `42`",
        "",
        "## Preflight Check Results",
        "",
        "| ID | Check | Status | Details |",
        "| :---: | :--- | :---: | :--- |",
    ]
    for r in checks:
        report_lines.append(f"| {r['check_id']} | {r['check_name']} | **{r['status']}** | {r['details']} |")
    report_lines.extend([
        "",
        "## Partition Target Distributions",
        "",
        "| Split | Rows | Target_5D UP % | Target_3Class DOWN % | NEUTRAL % | UP % |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ])
    for d in dist_rows:
        report_lines.append(
            f"| `{d['Split']}` | {d['Rows']} | {d['Target_5D_UP_Pct']}% | {d['Target_3Class_DOWN_Pct']}% | {d['Target_3Class_NEUTRAL_Pct']}% | {d['Target_3Class_UP_Pct']}% |"
        )
    with open(os.path.join(OUT_DIR, "preflight_validation_report.md"), "w") as f:
        f.write("\n".join(report_lines) + "\n")

    print("=" * 80)
    print("PHASE 1 PREFLIGHT VALIDATION: 12 / 12 CHECKS PASSED")
    print("=" * 80)


if __name__ == "__main__":
    main()
