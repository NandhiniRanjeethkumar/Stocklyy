# Task 12.38 — Phase C: Broad & Sectoral Index Acquisition Report

**Validated Output:** [expanded_indices_dev.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/validated/expanded_indices_dev.csv)  
**Missingness Audit:** [missing_data_report.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/missing_data_report.csv)

All `11` broad benchmark, implied-volatility, and NSE sectoral indices missing from Tasks 12.35–12.37 have been acquired strictly for `Date <= 2022-06-24`, standardized to `IST (+05:30)`, and reconciled against official NSE Daily Index Archives (`nsearchives.nseindia.com/content/indices/ind_close_all_DDMMYYYY.csv`) without fabricating missing prices.

---

## 1. Acquired Index & Sector Coverage Inventory

| Symbol | Official NSE Index Name | Category | Exchange | Frequency | Observed Span (`<= 2022-06-24`) | Yahoo Raw Sessions | Patched From Official NSE Archive | Cleaned Sessions | Remaining Missing (%) | Licensing Status |
| --- | --- | --- | --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| `^NSEI` | Nifty 50 | Broad Benchmark | NSE | `1D` (IST `15:30`) | `2010-01-04` .. `2022-06-24` | 3,060 | **+10** | 3,070 | `3` (`0.0976%`) | Research-only (`yfinance` + NSE archive patch) |
| `^INDIAVIX` | India VIX | Implied Volatility | NSE | `1D` (IST `15:30`) | `2010-01-04` .. `2022-06-24` | 3,060 | **+13** | 3,073 | **`0`** (`0.00%`) | Research-only |
| `^NSEBANK` | Nifty Bank | Sector - Banking | NSE | `1D` (IST `15:30`) | `2010-01-04` .. `2022-06-24` | 3,071 | **+2** | 3,073 | **`0`** (`0.00%`) | Research-only |
| `^CNXIT` | Nifty IT | Sector - IT | NSE | `1D` (IST `15:30`) | `2010-01-04` .. `2022-06-24` | 3,071 | **+2** | 3,073 | **`0`** (`0.00%`) | Research-only |
| `^CNXPHARMA` | Nifty Pharma | Sector - Pharma | NSE | `1D` (IST `15:30`) | `2011-01-31` .. `2022-06-24` | 2,802 | **+2** | 2,804 | **`0`** (`0.00%`) | Research-only |
| `^CNXAUTO` | Nifty Auto | Sector - Auto | NSE | `1D` (IST `15:30`) | `2011-07-12` .. `2022-06-24` | 2,681 | **+12** | 2,693 | **`0`** (`0.00%`) | Research-only |
| `^CNXFMCG` | Nifty FMCG | Sector - FMCG | NSE | `1D` (IST `15:30`) | `2011-01-31` .. `2022-06-24` | 2,791 | **+13** | 2,804 | **`0`** (`0.00%`) | Research-only |
| `^CNXENERGY` | Nifty Energy | Sector - Energy | NSE | `1D` (IST `15:30`) | `2011-01-31` .. `2022-06-24` | 2,792 | **+12** | 2,804 | **`0`** (`0.00%`) | Research-only |
| `^CNXMETAL` | Nifty Metal | Sector - Metal | NSE | `1D` (IST `15:30`) | `2011-07-12` .. `2022-06-24` | 2,681 | **+12** | 2,693 | **`0`** (`0.00%`) | Research-only |
| `^CNXINFRA` | Nifty Infra | Sector - Infra | NSE | `1D` (IST `15:30`) | `2010-07-19` .. `2022-06-24` | 2,927 | 0 | 2,927 | `12` (`0.4083%`) | Research-only |
| `^CNXREALTY` | Nifty Realty | Sector - Realty | NSE | `1D` (IST `15:30`) | `2010-07-19` .. `2022-06-24` | 2,927 | **+12** | 2,939 | **`0`** (`0.00%`) | Research-only |

---

## 2. Reconciled Gaps & Integrity Rules

1. **Zero Fabricated Observations:** Every patched index observation carries `data_source = "NSE_INDICES_ARCHIVE"` traced directly to an immutable SHA-256 cached NSE `ind_close_all_DDMMYYYY.csv` file (`raw/nse_archive_days/`). The `3` unpatched pre-2015 `^NSEI` days and `12` pre-inception `^CNXINFRA` naming gaps remain un-interpolated (`0` fabricated prices).
2. **`9 / 11` Indices Achieved `100.0%` (`0` Missing Sessions):** Particularly notable improvements over Task 12.37: **`^INDIAVIX`** moved from `15` missing dev sessions to **`0` missing**, **`^NSEI`** dropped from `13` missing to `3`, and `8` sector indices achieved `0.00%` missingness since inception.
3. **Time Zone & Retrieval Provenance:** All raw files record `Retrieved_UTC` per observation inside `raw/indices/*.csv` and exact retrieval timestamps in [acquisition_manifest.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/acquisition_manifest.csv), with standardized `available_at_ist = "<Date>T15:30:00+05:30"`.
