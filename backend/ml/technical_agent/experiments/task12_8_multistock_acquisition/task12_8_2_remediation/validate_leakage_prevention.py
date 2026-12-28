"""
Task 12.8.2 — Leakage-Prevention Validation Script
Validates all remediation deliverables and invariants:
1. Original raw & audited panel datasets remain completely untouched (SHA-256 verified).
2. Feature whitelist JSON defines exactly 33 time-t features, with zero targets/metadata/forward-looking columns.
3. Feature manifest CSV covers all 51 original columns with strict TRUE/FALSE training flags.
4. Derived feature-safe panel dataset reconciles row-for-row (24,530 rows) and contains zero forbidden columns.
5. Separated model_features_X.csv contains ONLY the 33 whitelisted features (no targets, no metadata, no Forward_*).
6. Safe macro preprocessing module uses zero backfill operations (verified via Python AST + unit tests).
"""

import ast
import hashlib
import json
import os
import pandas as pd
import numpy as np

from safe_macro_preprocessing import run_self_verification

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
REMEDIATION_DIR = os.path.join(BASE_DIR, "task12_8_2_remediation")

EXPECTED_ORIG_HASHES = {
    os.path.join(BASE_DIR, "processed/multistock_panel_dataset.csv"): "5b119e93a004576a4c057445fd558ca1c315eda109d521679dccd4c3199e5d4e",
    os.path.join(BASE_DIR, "raw/raw_stock_data.csv"): "c8328b115c9a25577bf084c69c46a4fa8163651eb662cbe21d87913af4adf47a",
    os.path.join(BASE_DIR, "raw/raw_macro_data.csv"): "355b2d541689a14ae9fae39c35b2f0dae18af1ffc09e19852c68687b1d493686",
    os.path.join(BASE_DIR, "processed/adjusted_stock_data.csv"): "34f4a16c89b305534d2bbf410c72499219117a8cd89b8d48c8a10cb64a55eb51",
}


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_no_bfill_in_ast(py_path: str) -> bool:
    """Inspect Python AST to ensure no `.bfill()` calls or `bfill`/`backfill` string arguments exist."""
    with open(py_path, "r") as f:
        tree = ast.parse(f.read(), filename=py_path)

    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"bfill", "backfill"}:
            raise AssertionError(f"Prohibited attribute `{node.attr}` found in {py_path} line {node.lineno}")
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "fillna":
                for kw in node.keywords:
                    if kw.arg == "method" and isinstance(kw.value, ast.Constant) and kw.value.value in {"bfill", "backfill"}:
                        raise AssertionError(f"Prohibited fillna(method='{kw.value.value}') found in {py_path} line {node.lineno}")
    return True


def main():
    results = []

    # Check 1: Original files untouched (SHA-256)
    for path, expected_hash in EXPECTED_ORIG_HASHES.items():
        actual_hash = sha256_file(path)
        assert actual_hash == expected_hash, f"Original file modified! {path}: {actual_hash} != {expected_hash}"
    results.append(("Original Files Integrity (SHA-256)", "PASS", "All 4 original raw/processed datasets match exact pre-remediation checksums."))

    # Check 2: Whitelist validation
    with open(os.path.join(REMEDIATION_DIR, "feature_whitelist.json"), "r") as f:
        wl = json.load(f)

    approved = wl["approved_features"]
    targets = wl["target_columns"]
    meta = wl["metadata_columns"]
    forbidden = wl["forbidden_forward_looking_columns"]
    excluded_aux = wl["excluded_auxiliary_columns"]

    assert len(approved) == 33, f"Expected 33 approved features, got {len(approved)}"
    assert len(set(approved)) == 33, "Duplicate feature names in whitelist"
    assert set(approved).isdisjoint(set(targets)), "Targets leaked into approved features"
    assert set(approved).isdisjoint(set(meta)), "Metadata leaked into approved features"
    assert set(approved).isdisjoint(set(forbidden)), "Forward-looking columns leaked into approved features"
    assert set(approved).isdisjoint(set(excluded_aux)), "Excluded auxiliary columns leaked into approved features"
    assert not any(c.startswith("Forward_") for c in approved), "Forward_* column in approved features"
    results.append(("Feature Whitelist Schema", "PASS", "Exactly 33 unique time-t features; strictly disjoint from targets, metadata, and Forward_* columns."))

    # Check 3: Feature Manifest CSV
    manifest_df = pd.read_csv(
        os.path.join(REMEDIATION_DIR, "feature_manifest.csv"),
        dtype=str,
        keep_default_na=False,
    )
    orig_panel = pd.read_csv(os.path.join(BASE_DIR, "processed/multistock_panel_dataset.csv"))
    assert len(manifest_df) == len(orig_panel.columns) == 51
    assert set(manifest_df["feature_name"]) == set(orig_panel.columns)

    manifest_true = manifest_df.loc[manifest_df["allowed_for_training"] == "TRUE", "feature_name"].tolist()
    assert manifest_true == approved, "Manifest TRUE rows do not match whitelist"

    for col in ["Forward_Close_5D", "Forward_Return_5D", "Target_5D", "Target_3Class", "Target_3Class_Num", "Date", "Symbol", "Split"]:
        row_flag = manifest_df.loc[manifest_df["feature_name"] == col, "allowed_for_training"].iloc[0]
        assert row_flag == "FALSE", f"Column {col} must have allowed_for_training=FALSE in manifest"
    results.append(("Feature Manifest Completeness", "PASS", "All 51 original columns documented; 33 TRUE features, 18 FALSE non-features."))

    # Check 4: Feature-Safe Panel Reconciliation
    safe_panel = pd.read_csv(os.path.join(REMEDIATION_DIR, "feature_safe_panel_dataset.csv"))
    assert len(safe_panel) == len(orig_panel) == 24530, f"Row count mismatch: {len(safe_panel)} vs {len(orig_panel)}"
    assert safe_panel.isnull().sum().sum() == 0, "Null values found in feature_safe_panel_dataset.csv"

    expected_safe_cols = meta + approved + targets
    assert list(safe_panel.columns) == expected_safe_cols, "Column mismatch in feature_safe_panel_dataset.csv"

    for col in forbidden + excluded_aux:
        assert col not in safe_panel.columns, f"Forbidden/excluded column {col} present in feature_safe_panel_dataset.csv"

    # Value-by-value reconciliation against untouched original panel
    assert (safe_panel["Date"] == orig_panel["Date"]).all()
    assert (safe_panel["Symbol"] == orig_panel["Symbol"]).all()
    assert (safe_panel["Split"] == orig_panel["Split"]).all()
    for col in approved + ["Target_5D", "Target_3Class_Num"]:
        assert np.allclose(safe_panel[col], orig_panel[col]), f"Numeric value drift in {col}"
    assert (safe_panel["Target_3Class"] == orig_panel["Target_3Class"]).all()
    results.append(("Feature-Safe Panel Reconciliation", "PASS", "24,530 rows x 39 cols match original panel identically; 0 forbidden columns; 0 nulls."))

    # Check 5: Strictly Separated X, y, metadata matrices
    X_df = pd.read_csv(os.path.join(REMEDIATION_DIR, "model_features_X.csv"))
    y_df = pd.read_csv(os.path.join(REMEDIATION_DIR, "targets_y.csv"))
    meta_df = pd.read_csv(os.path.join(REMEDIATION_DIR, "metadata.csv"))

    assert len(X_df) == len(y_df) == len(meta_df) == 24530
    assert list(X_df.columns) == approved, "model_features_X.csv columns do not match whitelist"
    assert list(y_df.columns) == targets, "targets_y.csv columns mismatch"
    assert list(meta_df.columns) == meta, "metadata.csv columns mismatch"
    assert X_df.isnull().sum().sum() == 0
    results.append(("Separated X/y/Metadata Matrices", "PASS", "model_features_X.csv (24530x33) strictly isolated from targets_y.csv and metadata.csv."))

    # Check 6: Safe Macro Preprocessing AST & Runtime Checks
    macro_script_path = os.path.join(REMEDIATION_DIR, "safe_macro_preprocessing.py")
    check_no_bfill_in_ast(macro_script_path)
    macro_summary = run_self_verification()
    assert macro_summary["matches_audited_panel_macro_exactly"] is True
    assert macro_summary["missing_initial_value_raises_error"] is True
    assert macro_summary["multiday_gap_raises_error"] is True
    results.append(("Safe Macro Preprocessing & AST Check", "PASS", "Zero backfill calls in AST; matches audited macro data; negative tests raise ValueError."))

    summary_df = pd.DataFrame(results, columns=["Validation_Check", "Status", "Details"])
    summary_path = os.path.join(REMEDIATION_DIR, "validation_results.csv")
    summary_df.to_csv(summary_path, index=False)

    print("=" * 80)
    print("TASK 12.8.2 — LEAKAGE-PREVENTION VALIDATION RESULTS")
    print("=" * 80)
    print(summary_df.to_string(index=False))
    print("\nALL VALIDATION CHECKS PASSED: True")


if __name__ == "__main__":
    main()
