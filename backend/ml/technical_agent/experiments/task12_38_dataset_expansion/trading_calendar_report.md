# Task 12.38 — Phase D: Trading Calendar, Holiday & Muhurat Reconciliation Report

**Calendar Script:** [reconcile_nse_calendar_and_gaps.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/reconcile_nse_calendar_and_gaps.py)  
**Verified Calendar Table:** [nse_trading_calendar_dev.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/validated/nse_trading_calendar_dev.csv)

---

## 1. Master NSE Calendar Reconciliation (`2010-01-01` .. `2022-06-24`)

Across `2010-01-04` to `2022-06-24`, the pipeline probed **`32`** anomalous calendar dates against official NSE Daily Index Archives (`ind_close_all_DDMMYYYY.csv`):

- **`8` Confirmed Non-Trading NSE Holidays Removed (`HTTP 404` on NSE Archives -> `507` stale flat rows deleted):**
  - `2010-02-06` (Saturday non-trading stale feed bar)
  - `2011-05-31`, `2011-07-14`, `2011-11-24`, `2011-12-26`, `2012-01-02`
  - `2014-04-24` (Mumbai Lok Sabha Election holiday — Yahoo carried flat `Open=High=Low=Close, Volume=0` across active cohorts)
  - `2014-10-15` (Maharashtra Assembly Election holiday — Yahoo carried flat `Open=High=Low=Close, Volume=0`)
- **`24` Genuine Active NSE Sessions Confirmed (`HTTP 200` on NSE Archives):**
  - Includes weekend/special **Diwali Muhurat Trading Sessions** (such as `2019-10-27` Sunday and `2020-11-14` Saturday) as well as special NSE dates (`2015-01-01`, `2015-04-15`, `2016-01-01`, `2016-08-12`, `2018-01-01`, `2019-01-01`, `2021-01-22`, `2021-02-15`, `2021-02-17`, `2021-05-05`) that Yahoo Finance's `^NSEI` or `^INDIAVIX` feeds intermittently skipped.
  - Because `2014-04-24` and `2014-10-15` were cleanly removed, the `2014-01-02..2022-06-24` modeling window moved from `2,090` stale sessions to **`2,088` verified NSE trading sessions** (out of **`3,073` verified sessions since `2010-01-04`**).

---

## 2. Equity & Index Alignment Policy Implemented

1. **Zero Forward-Fill of Equity OHLCV:** Missing equity sessions (for late listings or genuine symbol trading halts) are left explicitly absent rather than carried forward; exact missing percentages per ticker are logged in [missing_data_report.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/missing_data_report.csv).
2. **Stale Zero-Volume Separation:** On verified active NSE trading days where an individual equity had `Open == Close & High == Low & Volume <= 0` (`39` equity rows total, incl. `MARUTI.NS` on `2015-08-12`), the pipeline preserves the price record only with `stale_zero_vol_flag = 1` and sets `Volume = NaN` so fake `0` volume never corrupts volume averages.
3. **As-Of Backward Index Policy:** Downstream macro/index joins (`expanded_indices_dev.csv`) use exact IST closing availability (`15:30+05:30`) with backward as-of lookups only (`direction="backward"`), never `bfill`.
