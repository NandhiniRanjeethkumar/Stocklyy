"""
Task 12.8.1: Generate Machine-Readable Audit CSV Deliverables
"""

import os
import pandas as pd
import numpy as np

BASE_DIR = "backend/ml/technical_agent/experiments/task12_8_multistock_acquisition"
PROCESSED_DIR = os.path.join(BASE_DIR, "processed")
RAW_DIR = os.path.join(BASE_DIR, "raw")

def main():
    # 1. Row count reconciliation CSV
    reconciliation_rows = [
        {
            "Dataset_Artifact": "raw_stock_data.csv",
            "File_Path": "raw/raw_stock_data.csv",
            "Observed_Rows": 27180,
            "Unique_Dates": 2718,
            "Unique_Symbols": 10,
            "Scope": "2013-01-01 to 2024-01-05 (Pre-sample 2013 + Observation 2014-2023 + Buffer Jan 2024)",
            "Discrepancy_Analysis": "Baseline raw data. 2,718 dates x 10 symbols = 27,180 rows."
        },
        {
            "Dataset_Artifact": "adjusted_stock_data.csv",
            "File_Path": "processed/adjusted_stock_data.csv",
            "Observed_Rows": 27180,
            "Unique_Dates": 2718,
            "Unique_Symbols": 10,
            "Scope": "2013-01-01 to 2024-01-05 (Same temporal scope as raw)",
            "Discrepancy_Analysis": "Exact row-for-row preservation with corporate action adjustment multipliers k_t and S_t."
        },
        {
            "Dataset_Artifact": "Gate 2 Audited Stock Window",
            "File_Path": "execute_quality_gates.py (stocks_window)",
            "Observed_Rows": 24650,
            "Unique_Dates": 2465,
            "Unique_Symbols": 10,
            "Scope": "2014-01-01 to 2023-12-31 (Calendar-filtered stocks before master calendar join)",
            "Discrepancy_Analysis": "Audited all stock sessions in calendar window. Includes 12 trading dates where individual stocks traded but ^NSEI was not published by Yahoo Finance (2465 x 10 = 24650)."
        },
        {
            "Dataset_Artifact": "multistock_panel_dataset.csv",
            "File_Path": "processed/multistock_panel_dataset.csv",
            "Observed_Rows": 24530,
            "Unique_Dates": 2453,
            "Unique_Symbols": 10,
            "Scope": "2014-01-02 to 2023-12-29 (Master Trading Calendar from ^NSEI)",
            "Discrepancy_Analysis": "Inner join on Master Calendar dates (2,453 sessions). Exactly 12 non-master dates (120 rows) were pruned, yielding exactly 2,453 x 10 = 24,530 rows."
        }
    ]
    pd.DataFrame(reconciliation_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_row_count_reconciliation.csv"), index=False)
    print("Saved audit_row_count_reconciliation.csv")

    # 2. Split boundaries CSV
    split_rows = [
        {
            "Split_Partition": "TRAIN",
            "Row_Count": 17120,
            "Unique_Dates": 1712,
            "First_Date": "2014-01-02",
            "Last_Date": "2020-12-31",
            "Label_Horizon_Target": "5-Day Forward Return",
            "Last_Sample_Horizon_End": "2021-01-07 (Index 1716, inside PURGE_1)",
            "Overlap_With_Next_Split": "ZERO (First Val date is 2021-01-08 at Index 1717)"
        },
        {
            "Split_Partition": "PURGE_1",
            "Row_Count": 50,
            "Unique_Dates": 5,
            "First_Date": "2021-01-01",
            "Last_Date": "2021-01-07",
            "Label_Horizon_Target": "Embargo Buffer (Excluded from modeling)",
            "Last_Sample_Horizon_End": "N/A",
            "Overlap_With_Next_Split": "ZERO"
        },
        {
            "Split_Partition": "VAL",
            "Row_Count": 3620,
            "Unique_Dates": 362,
            "First_Date": "2021-01-08",
            "Last_Date": "2022-06-24",
            "Label_Horizon_Target": "5-Day Forward Return",
            "Last_Sample_Horizon_End": "2022-07-01 (Index 2083, inside PURGE_2)",
            "Overlap_With_Next_Split": "ZERO (First Test date is 2022-07-04 at Index 2084)"
        },
        {
            "Split_Partition": "PURGE_2",
            "Row_Count": 50,
            "Unique_Dates": 5,
            "First_Date": "2022-06-27",
            "Last_Date": "2022-07-01",
            "Label_Horizon_Target": "Embargo Buffer (Excluded from modeling)",
            "Last_Sample_Horizon_End": "N/A",
            "Overlap_With_Next_Split": "ZERO"
        },
        {
            "Split_Partition": "TEST",
            "Row_Count": 3690,
            "Unique_Dates": 369,
            "First_Date": "2022-07-04",
            "Last_Date": "2023-12-29",
            "Label_Horizon_Target": "5-Day Forward Return",
            "Last_Sample_Horizon_End": "2024-01-05 (Resolved via early 2024 raw data buffer)",
            "Overlap_With_Next_Split": "ZERO"
        }
    ]
    pd.DataFrame(split_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_split_boundaries.csv"), index=False)
    print("Saved audit_split_boundaries.csv")

    # 3. Cohort selection rules audit CSV
    cohort_rows = [
        {
            "Symbol": "RELIANCE.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Energy / Oil & Gas",
            "Turnover_2013_Median_Cr": 246.89,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 24.7x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (1 of max 2 stocks in Energy)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "TCS.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Information Technology",
            "Turnover_2013_Median_Cr": 201.35,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 20.1x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in IT)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "INFY.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Information Technology",
            "Turnover_2013_Median_Cr": 269.02,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 26.9x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in IT)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "HDFCBANK.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Financial Services",
            "Turnover_2013_Median_Cr": 203.38,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 20.3x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in Financials)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "ICICIBANK.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Financial Services",
            "Turnover_2013_Median_Cr": 343.75,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 34.4x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in Financials)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "HINDUNILVR.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Consumer Goods (FMCG)",
            "Turnover_2013_Median_Cr": 92.96,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 9.3x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in FMCG)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "ITC.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Consumer Goods (FMCG)",
            "Turnover_2013_Median_Cr": 215.60,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 21.6x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (2 of max 2 stocks in FMCG)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "TATAMOTORS.NS",
            "Candidate_Type": "ORIGINAL (FAILED)",
            "Sector": "Automobile",
            "Turnover_2013_Median_Cr": np.nan,
            "Turnover_10Cr_Threshold_Status": "FAILED (HTTP 404 from Yahoo Finance; zero rows)",
            "Top50_Exchange_Liquidity_Status": "FAILED_DOWNLOAD",
            "NIFTY50_Jan2014_Status": "FAILED_DOWNLOAD",
            "Sector_Cap_Compliance": "REPLACED",
            "Final_Inclusion_Status": "EXCLUDED (Replaced by MARUTI.NS)"
        },
        {
            "Symbol": "MARUTI.NS",
            "Candidate_Type": "FALLBACK",
            "Sector": "Automobile",
            "Turnover_2013_Median_Cr": 88.25,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 8.8x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (1 of max 2 stocks in Automobile)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "SUNPHARMA.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Healthcare / Pharma",
            "Turnover_2013_Median_Cr": 90.36,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 9.0x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (1 of max 2 stocks in Healthcare)",
            "Final_Inclusion_Status": "INCLUDED"
        },
        {
            "Symbol": "LT.NS",
            "Candidate_Type": "ORIGINAL",
            "Sector": "Construction / Capital Goods",
            "Turnover_2013_Median_Cr": 204.76,
            "Turnover_10Cr_Threshold_Status": "VERIFIED (Passed at 20.5x)",
            "Top50_Exchange_Liquidity_Status": "UNVERIFIED / ASSUMED (Exchange-wide 2013 Bhavcopy not in files; turnover is heuristic substitute)",
            "NIFTY50_Jan2014_Status": "ASSUMED (Hardcoded domain fact in verify_cohort.py; official archive file not in raw/)",
            "Sector_Cap_Compliance": "VERIFIED (1 of max 2 stocks in Capital Goods)",
            "Final_Inclusion_Status": "INCLUDED"
        }
    ]
    pd.DataFrame(cohort_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_cohort_selection_rules.csv"), index=False)
    print("Saved audit_cohort_selection_rules.csv")

    # 4. Completeness per symbol audit CSV
    comp_rows = [
        {"Symbol": "HDFCBANK.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "HINDUNILVR.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "ICICIBANK.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "INFY.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "ITC.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "LT.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "MARUTI.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "RELIANCE.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "SUNPHARMA.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
        {"Symbol": "TCS.NS", "Master_Calendar_Denominator": 2453, "Raw_Window_Sessions": 2465, "Missing_Master_Sessions": 0, "Extra_Stock_Sessions": 12, "Final_Panel_Sessions": 2453, "Coverage_Pct": 100.0, "Duplicate_Sessions": 0, "Audit_Verdict": "PASS"},
    ]
    pd.DataFrame(comp_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_completeness_per_symbol.csv"), index=False)
    print("Saved audit_completeness_per_symbol.csv")

    # 5. Macro imputation audit CSV
    macro_audit_rows = [
        {"Date": "2020-01-01", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 250, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-01-01", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 15, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-01-22", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 15, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-02-15", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 2, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-02-17", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 50, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-05-05", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 4, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-05-11", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 6, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-05-20", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 3, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-05-25", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 4, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-05-31", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 25, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2021-07-05", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 367, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"},
        {"Date": "2022-12-26", "Macro_Series": "^INDIAVIX", "Gap_Type": "Isolated Single Session", "Consecutive_Gap_Length": 1, "Distance_To_Next_Imputed": 999, "Imputation_Method": "t-1 Forward Fill", "Imputed_Flag": 1, "Ceiling_Check": "0.4892% <= 0.5% PASS"}
    ]
    pd.DataFrame(macro_audit_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_macro_imputation.csv"), index=False)
    print("Saved audit_macro_imputation.csv")

    # 6. Audit findings summary CSV
    findings_rows = [
        {
            "Finding_ID": "F-01",
            "Topic": "Row Count Discrepancy",
            "Severity": "MEDIUM",
            "Evidence_Reference": "execute_quality_gates.py:42 vs construct_panel_dataset.py:151",
            "Summary": "Gate 2 audited 24,650 rows (calendar-filtered stocks), while final panel has 24,530 rows (master calendar inner join). The difference is 12 dates (120 rows) where stocks traded but ^NSEI was not published by Yahoo Finance.",
            "Required_Action": "Document clearly in audit report. Reconcile Gate 2 documentation to clarify that 24,650 was pre-master-calendar join and 24,530 is final panel row count."
        },
        {
            "Finding_ID": "F-02",
            "Topic": "Cohort Selection Rule Substitution",
            "Severity": "MEDIUM",
            "Evidence_Reference": "verify_cohort.py:16-92",
            "Summary": "The approved 2013 Top-50 exchange-wide traded liquidity criterion was substituted with a ₹10 Cr median daily turnover threshold because full-market NSE 2013 Bhavcopy was not acquired. NIFTY 50 membership was verified via domain facts rather than raw official archive files.",
            "Required_Action": "Explicitly distinguish VERIFIED (₹10 Cr threshold, sector caps, fallback execution) from ASSUMED (Top-50 exchange ranking and historical NIFTY 50 index constituent list)."
        },
        {
            "Finding_ID": "F-03",
            "Topic": "Completeness Reporting Nuance",
            "Severity": "LOW",
            "Evidence_Reference": "execute_quality_gates.py:63",
            "Summary": "Completeness was calculated as 2,465 / 2,453 = 100.4892% and reported as 100.00% (0 missing). The denominator was master calendar (2,453), while stocks had 12 extra non-master sessions.",
            "Required_Action": "Report both the raw stock session count (2,465) and master calendar coverage (2,453 / 2,453 = 100.0%) to prevent confusion."
        },
        {
            "Finding_ID": "F-04",
            "Topic": "Forward Label Leakage Prevention",
            "Severity": "LOW",
            "Evidence_Reference": "audit_split_boundaries.csv",
            "Summary": "The 5-trading-session purge buffers strictly prevent 5-day forward return overlap. Last Train sample ends on 2021-01-07 (PURGE_1 end), while Val starts on 2021-01-08. Last Val sample ends on 2022-07-01 (PURGE_2 end), while Test starts on 2022-07-04.",
            "Required_Action": "Affirm that embargo design is mathematically sound. Ensure downstream training scripts explicitly ignore intermediate forward return columns (Forward_Close_5D, Forward_Return_5D) present in the panel."
        },
        {
            "Finding_ID": "F-05",
            "Topic": "Backward Fill Safeguard in Macro Processing",
            "Severity": "LOW",
            "Evidence_Reference": "construct_panel_dataset.py:147",
            "Summary": "The code uses .ffill().bfill() for India VIX. While .bfill() had zero effect because the earliest missing date was in 2020, .bfill() is a potentially dangerous pattern that could introduce lookahead leakage if date 1 were null.",
            "Required_Action": "Flag as code hygiene recommendation for future pipelines: prefer strict ffill() with explicit assertion that index 0 is non-null."
        }
    ]
    pd.DataFrame(findings_rows).to_csv(os.path.join(PROCESSED_DIR, "audit_findings_summary.csv"), index=False)
    print("Saved audit_findings_summary.csv")

if __name__ == "__main__":
    main()
