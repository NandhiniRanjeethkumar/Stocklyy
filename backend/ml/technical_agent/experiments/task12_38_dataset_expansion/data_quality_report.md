# Task 12.38 — Phase D & E: Data Quality & Corporate-Action Validation Report

**Validation Processor:** [validate_clean_pipeline.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/validate_clean_pipeline.py)  
**Detailed Logs:** [data_quality_metrics.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/data_quality_metrics.csv), [removed_observations_log.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/cleaned/removed_observations_log.csv)

---

## 1. Automated Cleaning Summary (`229,346` Equities + `31,943` Index Bars Cleaned)

| Audit Check | Observed Outcome (`<= 2022-06-24`) | Disposition |
| --- | ---: | --- |
| **Raw equity rows ingested (`79` populated tickers)** | `229,853` (`229,346` cleaned + `507` removed) | Stored immutably in `raw/equities/` with SHA-256 checks |
| **Confirmed NSE holiday rows removed (`HTTP 404` NSE Archives)** | **`507`** rows across `8` holiday dates | Deleted from `cleaned/` & `validated/` and logged per `(Symbol, Date)` |
| **Duplicate `(Symbol, Date)` rows removed** | `0` equities / `0` indices | Checked deterministically across all `90` asset files |
| **Invalid OHLC envelopes / Non-finite price rows removed** | `0` | Verified `Open, High, Low, Close > 0`, `Low <= Open/Close <= High` |
| **Stale `Volume <= 0` equity rows flagged** | **`39`** rows across cleaned active days | Flagged `stale_zero_vol_flag = 1`; `Volume` set to `NaN` on flat stale bars |
| **Index zero-volume behavior** | Spot indices (`^INDIAVIX = 3,073`, others partial) | Expected index construction (spot indices carry `Volume = 0` or partial constituents); ignored as liquidity metrics |
| **Pre-cutoff Corporate Actions (`2010–2022-06-24`)** | **`70` splits** & **`1,303` dividend events** (`1,367` action rows in `corporate_actions_dev.csv`) | Verified & persisted cleanly in `validated/corporate_actions_dev.csv` |

---

## 2. Nominal vs. Back-Adjusted Corporate Action Audit (`NSE Bhavcopy Ground Truth`)

Comparing Yahoo's raw `Close` (`auto_adjust=False`) on **`2022-06-24`** directly against official unadjusted NSE Equity Bhavcopy (`cm24JUN2022bhav.csv`):

- **`56` equities match unadjusted nominal NSE Bhavcopy closes** within `<2%` (`price_adjustment_audit = "Match nominal Bhavcopy"`).
- **`20` equities diverge against `2022-06-24` unadjusted NSE Bhavcopy closes** (`"Diverges vs unadj Bhavcopy (post-2022 split/bonus back-adjusted by Yahoo)"`), proving that Yahoo Finance back-adjusts historical `Close` and `Adj Close` whenever splits/bonuses occur *after* `2022-06-24` (such as `TATASTEEL.NS` 10:1 split in July 2022 or `RELIANCE.NS` 1:1 bonus in October 2024).
- **3 remaining symbols** (`ETERNAL.NS`, etc. under renamed exchange symbols) lacked direct ticker-name match on the `2022-06-24` Bhavcopy (`"No Bhavcopy comparison"`).
- **Modeling Impact:** Relative price ratios and log-returns ($\ln(C_t / C_{t-k})$) remain invariant to constant multiplicative split factors across the development window, while **absolute rupee targets** using mixed nominal/post-split Yahoo series must be avoided (consistent with Task 12.36 findings).
