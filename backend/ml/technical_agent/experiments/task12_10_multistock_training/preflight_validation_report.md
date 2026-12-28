# Task 12.10 — Phase 1 Preflight Validation Report

**Status:** **PREFLIGHT PASSED (12 / 12 CHECKS)**
**Python:** `3.13.5` | **pandas:** `3.1.1` | **numpy:** `2.5.4` | **scikit-learn:** `1.9.1` | **lightgbm:** `4.7.0` | **Seed:** `42`

## Preflight Check Results

| ID | Check | Status | Details |
| :---: | :--- | :---: | :--- |
| 1 | Input Files Exist | **PASS** | All 9 required input/protocol files verified present; missing=[] |
| 2 | SHA-256 Checksums Verified | **PASS** | All 7 tracked data artifacts match expected Task 12.8.3 SHA-256 checksums; mismatches=[] |
| 3 | Dataset Dimensions Match Protocol | **PASS** | X=(24530, 33), y=(24530, 3), meta=(24530, 3) |
| 4 | Feature Group Definitions Valid | **PASS** | Group A=15, Group B=16, Group C=33; Macro_Imputed_Flag excluded from A & B |
| 5 | Row Alignment & Target Formulas | **PASS** | X, y, meta exact row-for-row match with original panel; Target_5D and Target_3Class 100% consistent |
| 6 | Target Distributions Per Partition | **PASS** | [{"Split": "TRAIN", "Rows": 17120, "Target_5D_UP_Pct": 53.83, "Target_3Class_DOWN_Pct": 25.59, "Target_3Class_NEUTRAL_Pct": 41.8, "Target_3Class_UP_Pct": 32.61}, {"Split": "PURGE_1", "Rows": 50, "Target_5D_UP_Pct": 82.0, "Target_3Class_DOWN_Pct": 14.0, "Target_3Class_NEUTRAL_Pct": 18.0, "Target_3Class_UP_Pct": 68.0}, {"Split": "VAL", "Rows": 3620, "Target_5D_UP_Pct": 51.93, "Target_3Class_DOWN_Pct": 27.46, "Target_3Class_NEUTRAL_Pct": 39.81, "Target_3Class_UP_Pct": 32.73}, {"Split": "PURGE_2", "Rows": 50, "Target_5D_UP_Pct": 70.0, "Target_3Class_DOWN_Pct": 12.0, "Target_3Class_NEUTRAL_Pct": 40.0, "Target_3Class_UP_Pct": 48.0}, {"Split": "TEST", "Rows": 3690, "Target_5D_UP_Pct": 56.91, "Target_3Class_DOWN_Pct": 24.66, "Target_3Class_NEUTRAL_Pct": 39.24, "Target_3Class_UP_Pct": 36.1}] |
| 7 | Partition Boundaries Exact | **PASS** | All 5 partitions match exact dates/counts; every date maps to 1 Split across all stocks |
| 8 | Purge Boundaries Exact (5 Sessions) | **PASS** | TRAIN->VAL gap=5 sessions; VAL->TEST gap=5 sessions |
| 9 | Walk-Forward Folds Match CSV | **PASS** | All 3 expanding folds verified against master calendar with 5-session purge |
| 10 | Zero Forbidden Columns in X | **PASS** | Zero Forward_*, Target_*, Date, Symbol, Split, or Threshold_5D columns in X |
| 11 | Zero Missing / Infinite / Invalid Values | **PASS** | All 24,530x33 features numeric and finite; 0 nulls across X, y, meta |
| 12 | All 10 Stocks Represented Equally | **PASS** | All 10 NSE symbols present for 100% of dates in every split |

## Partition Target Distributions

| Split | Rows | Target_5D UP % | Target_3Class DOWN % | NEUTRAL % | UP % |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `TRAIN` | 17120 | 53.83% | 25.59% | 41.8% | 32.61% |
| `PURGE_1` | 50 | 82.0% | 14.0% | 18.0% | 68.0% |
| `VAL` | 3620 | 51.93% | 27.46% | 39.81% | 32.73% |
| `PURGE_2` | 50 | 70.0% | 12.0% | 40.0% | 48.0% |
| `TEST` | 3690 | 56.91% | 24.66% | 39.24% | 36.1% |
