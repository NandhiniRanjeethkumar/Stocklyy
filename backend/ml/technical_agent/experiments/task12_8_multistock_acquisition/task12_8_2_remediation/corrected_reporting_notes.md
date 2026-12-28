# Corrected Reporting Notes (Task 12.8.2 Remediation)

**Scope:** Remediation of Audit Findings **F-01** (Row Count Reconciliation) and **F-05** (Completeness Reporting Nuance) from Task 12.8.1.

---

## 1. Exact Row Count & Calendar Reconciliation

Downstream consumers and audit readers must distinguish between the **pre-master-calendar stock window** audited in Task 12.8 Gate 2 and the **final master-calendar-aligned panel dataset**:

| Stage / Artifact | Unique Trading Dates | Symbols | Exact Row Count | Date Range | Explanation |
| :--- | :---: | :---: | :---: | :---: | :--- |
| **Raw & Adjusted Series** (`raw_stock_data.csv`, `adjusted_stock_data.csv`) | 2,718 | 10 | **27,180** | `2013-01-01` to `2024-01-05` | Includes 2013 pre-sample warmup/liquidity data (248 dates), 2014–2023 observation window (2,465 raw dates), and Jan 2024 forward target buffer (5 dates). |
| **Pre-Master-Calendar Stock Window** (`stocks_window` audited by Gate 2 & Gate 3) | **2,465** | 10 | **24,650** | `2014-01-01` to `2023-12-31` | All stock trading sessions in the 10-year calendar window prior to joining the `^NSEI` master calendar. |
| **Excluded Non-Master Stock Sessions** (Difference) | **12** | 10 | **120** | Subset of 2014–2020 | 12 sessions where all 10 equities had Yahoo Finance records, but `^NSEI` benchmark data was absent (`2014-01-01`, `2014-02-17`, `2014-04-24`, `2014-10-15`, `2015-01-01`, `2015-04-15`, `2016-01-01`, `2016-08-12`, `2018-01-01`, `2019-01-01`, `2019-10-27`, `2020-11-14`). |
| **Final Panel Dataset** (`multistock_panel_dataset.csv` & `feature_safe_panel_dataset.csv`) | **2,453** | 10 | **24,530** | `2014-01-02` to `2023-12-29` | Inner join of equity features onto the **2,453** `^NSEI` master calendar sessions (`24,650 - 120 = 24,530`). |

---

## 2. Corrected Completeness Reporting

In `execute_quality_gates.py`, Gate 1 computed `len(present_dates) / total_master_sessions * 100.0` using **2,465** raw stock sessions in the numerator and **2,453** master calendar sessions in the denominator, printing `100.4892%`, which `task12_8_acquisition_report.md` simplified to `100.00%`.

To avoid misleading rounding or mixing numerators and denominators, completeness must be reported as two distinct, unambiguous metrics:

1. **Master-Calendar Completeness (Strict Panel Denominator):**
   - Master calendar sessions (`^NSEI` in `2014-01-01`..`2023-12-31`): **2,453**
   - Present master sessions per symbol (all 10 symbols): **2,453**
   - Missing master sessions per symbol (all 10 symbols): **0**
   - **Master-Calendar Coverage:** $2,453 / 2,453 = \mathbf{100.0000\%}$ (exceeds $\ge 98.5\%$ gate).
2. **Pre-Join Raw Window Sessions (Equity-Only Calendar):**
   - Raw equity sessions per symbol in `2014-01-01`..`2023-12-31`: **2,465**
   - Extra non-master equity sessions per symbol: **12** (pruned cleanly by the inner join with `^NSEI` to preserve synchronized market-benchmark coverage).
   - Unadjusted ratio logged in `execute_quality_gates.py`: $2,465 / 2,453 = \mathbf{100.4892\%}$.

---

## 3. Exact Chronological Partition Boundaries

Instead of coarse year labels ("2014–2020", "2021–2022", "2022–2023"), all reporting references the exact trading-date boundaries on the 2,453-session master calendar:

| Partition | Rows | Master Dates | First Date | Last Date |
| :--- | :---: | :---: | :---: | :---: |
| `TRAIN` | 17,120 | 1,712 | `2014-01-02` | `2020-12-31` |
| `PURGE_1` | 50 | 5 | `2021-01-01` | `2021-01-07` |
| `VAL` | 3,620 | 362 | `2021-01-08` | `2022-06-24` |
| `PURGE_2` | 50 | 5 | `2022-06-27` | `2022-07-01` |
| `TEST` | 3,690 | 369 | `2022-07-04` | `2023-12-29` |
| **Total** | **24,530** | **2,453** | `2014-01-02` | `2023-12-29` |
