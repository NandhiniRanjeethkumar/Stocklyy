# Task 12.37 — Phase A: Historical Data Sufficiency Audit

**Scope Constraint:** Strictly bounded to **approved historical development history (`Date <= 2022-06-24`)** ([adjusted_stock_data.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/processed/adjusted_stock_data.csv), `raw_NSEI.csv`, `raw_INDIAVIX.csv`, `raw_splits.csv`, `raw_dividends.csv`). Permanently closed `PURGE_2` (`2022-06-27`–`2022-07-01`) and `TEST` (`2022-07-04`–`2023-12-29`) partitions were **never accessed**. All statistics below were computed directly via [audit_data_sufficiency.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_37_forecasting_strategy_research/audit_data_sufficiency.py) and stored in [phase_a_audit_summary.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_37_forecasting_strategy_research/phase_a_audit_summary.json).

---

## 1. Inventory & Coverage Summary (`Date <= 2022-06-24`)

| Dimension | Verified Observation (`<= 2022-06-24`) |
| --- | --- |
| **Approved Equities** | **`10`** NSE large-cap constituents: `HDFCBANK.NS`, `HINDUNILVR.NS`, `ICICIBANK.NS`, `INFY.NS`, `ITC.NS`, `LT.NS`, `MARUTI.NS`, `RELIANCE.NS`, `SUNPHARMA.NS`, `TCS.NS` *(note: original target `TATAMOTORS.NS` failed acquisition in Task 12.8 with HTTP 404 / empty DataFrame and was replaced by `MARUTI.NS`)* |
| **Date Span (All Approved Bars)** | **`2013-01-01` to `2022-06-24`** (`2,339` master sessions; `23,390` panel rows) |
| **Warmup Buffer (`2013`)** | **`249`** sessions per company (`2013-01-01`–`2013-12-31`, `2,490` rows) for SMA-200 / rolling-252 causal warmup |
| **Modeling Dev Window (`2014–2022-06-24`)** | **`2,090`** sessions per company (`20,900` rows across `TRAIN` `1,723` + `PURGE_1` `5` + `VAL` `362`) |
| **NIFTY 50 Index (`raw_NSEI.csv`)** | **Available** — `2,326` rows (`2013-01-02` to `2022-06-24`); `0` NaN closes; **13 dates missing** vs stock master calendar (`11` in `TRAIN` 2014–2020) |
| **India VIX (`raw_INDIAVIX.csv`)** | **Available** — `2,324` rows (`2013-01-01` to `2022-06-24`); `0` NaN closes; **15 dates missing** vs stock master calendar (`15` in 2014–2022); `Volume = 0` on all `2,324` rows |
| **Sector-Index History** | **`NOT AVAILABLE`** (no Nifty Bank, Nifty IT, Nifty Pharma, Nifty Auto, Nifty FMCG, or Nifty Energy files exist locally) |
| **Data Frequency & Consistency** | Fixed **1-day (`1D`) End-of-Day** daily bars; `0` duplicate `(Symbol, Date)` rows; `0` NaNs across `Open/High/Low/Close/Adj_Close/Volume`; `0` OHLC envelope violations (`Low <= Close <= High`, `Close > 0`) |

> **Pipeline Alignment Discrepancy Discovered:** During `TRAIN` (`2014-01-02`–`2020-12-31`), equities contain `1,723` trading dates while `raw_NSEI.csv` has `1,712` dates (`11` missing: `2014-02-17`, `2014-04-24`, `2014-10-15`, `2015-01-01`, `2015-04-15`, `2016-01-01`, `2016-08-12`, `2018-01-01`, `2019-01-01`, Diwali Muhurat `2019-10-27`, and `2020-11-14`). Earlier inner joins silently dropped those `11` equity sessions (`1,723 -> 1,712`), whereas Task 12.36 causal `ffill` kept all `2,090` dev sessions (`20,900` rows).

---

## 2. Per-Company Completeness, Volume & Corporate-Action Audit

| Symbol | Total Rows (`<= 2022-06-24`) | `TRAIN` (`2014–2020`) | `PURGE_1` | `VAL` (`2021–2022-06-24`) | Missing Dates vs Master | `NaN`s | `Volume == 0` Days | Splits (`<= Cutoff`) | Dividends (`<= Cutoff`) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `HDFCBANK.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 1 | 10 |
| `HINDUNILVR.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 0 | 20 |
| `ICICIBANK.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 2 | 9 |
| `INFY.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 3 | 20 |
| `ITC.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 1 | 12 |
| `LT.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 2 | 12 |
| `MARUTI.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 3 | 0 | 9 |
| `RELIANCE.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 1 | 9 |
| `SUNPHARMA.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 1 | 12 |
| `TCS.NS` | 2,339 | 1,723 | 5 | 362 | 0 | 0 | 2 | 1 | 39 |
| **Total Cohort** | **23,390** | **17,230** | **50** | **3,620** | **0** | **0** | **21** | **12** | **152** |

### Specific Quality Findings

1. **Zero-Volume Stale Bars (`21` equity rows):** All 10 symbols have flat bars (`Open = High = Low = Close`, `Volume = 0`) on **`2014-04-24`** (Mumbai Lok Sabha election holiday) and **`2014-10-15`** (Maharashtra Assembly election holiday), plus `MARUTI.NS` has one flat bar (`4504.30`, `Volume = 0`) on **`2015-08-12`**. While harmless for price continuity, computing `log_v = 0` or volume-surge ratios on stale bars creates artificial volume shocks unless filtered by `Volume > 0`.
2. **Corporate-Action Adjustment Quality (High Integrity):** All **`12`** split/bonus events (e.g., `HDFCBANK.NS` 2:1 on `2019-09-19`, `ICICIBANK.NS` 5:1 on `2014-12-04` and 1.1:1 on `2017-06-20`, `INFY.NS` 2:1 on `2014-12-02`, `2015-06-15`, `2018-09-04`, `ITC.NS` 1.5:1 on `2016-07-01`, `LT.NS` 1.5:1 on `2013-07-11` and `2017-07-13`, `RELIANCE.NS` 2:1 on `2017-09-07`, `SUNPHARMA.NS` 2:1 on `2013-07-29`, `TCS.NS` 2:1 on `2018-05-31`) were **already cleanly pre-adjusted** in `adjusted_stock_data.csv` with continuous ex-date adjusted returns between `-2.22%` and `+2.79%`, alongside **`152`** dividend events reflected in `Adj_Close`. No artificial `2x–5x` split-cliff discontinuities remain.
3. **Survivorship Bias (`Significant Limitation`):** All 10 symbols were selected ex-post as liquid large-cap Nifty survivors still active in 2024+, omitting delisted/demoted index members (and replacing failed `TATAMOTORS.NS`).

---

## 3. Historical Market-Regime Coverage (`2014-01-02` to `2022-06-24`)

### Annual Macroeconomic & Volatility Span (`raw_NSEI.csv` & `raw_INDIAVIX.csv`)

| Year | Sessions | NIFTY 50 Return | Max Intraperiod Drawdown | NIFTY Ann. Vol | India VIX Mean | India VIX Peak | Dominant Regime Character |
| :---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| `2014` | 240 | +33.14% | -6.50% | 12.73% | 17.14 | 37.71 | Post-election bull rally |
| `2015` | 244 | -5.35% | -15.98% | 16.44% | 17.63 | 28.72 | EM / China slowdown grind down |
| `2016` | 244 | +5.06% | -11.66% | 15.20% | 16.61 | 25.97 | Recoveries + Nov demonetisation dip |
| `2017` | 248 | +28.75% | -4.11% | 9.02% | 12.62 | 16.83 | Low-volatility structural uptrend |
| `2018` | 245 | +4.03% | -14.55% | 12.90% | 15.07 | 21.36 | Mid-cap / NBFC liquidity wobble |
| `2019` | 241 | +12.75% | -11.45% | 13.87% | 16.54 | 28.66 | Pre-election volatility + corporate tax cut |
| `2020` | 250 | +14.77% | **-38.44%** | **31.82%** | **26.88** | **83.61** | COVID-19 tail shock + V-shaped recovery |
| `2021` | 248 | +23.79% | -10.08% | 15.66% | 17.95 | 28.14 | Liquidity bull run (`VAL` H1) |
| `2022*` | 119 | -10.93% | -16.47% | 21.05% | 21.42 | 31.98 | Rate-hike bear tightening (`<= 2022-06-24`) |

- **Causal Trend Distribution (`20,900` dev rows):** `SIDEWAYS = 10,420` (`49.86%`), `UPWARD = 7,402` (`35.42%`), `DOWNWARD = 3,078` (`14.73%`).
- **Causal Volatility Distribution (`20,900` dev rows):** `NORMAL = 13,864` (`66.33%`), `LOW = 4,570` (`21.87%`), `HIGH = 2,466` (`11.80%`). India VIX spans `10.45` (min) to `83.61` (max), median `16.29`, 95th percentile `28.43`.
- **Horizon Target Sample Counts (`<= 2022-06-24`):** `5d` targets = `20,850` overlapping rows (`4,170` non-overlapping 5-day blocks across 10 stocks; `53.47%` positive); `21d` targets = `20,690` overlapping rows (only **~98.5 non-overlapping monthly blocks per stock** across 8.5 years; `58.26%` positive).

---

## 4. Sufficiency Assessment by Forecasting Task

| Modelling Objective | Verdict | Quantitative Evidence & Bottleneck |
| --- | --- | --- |
| **1. Short-Horizon (`5d`) Point Return** | **Marginally Adequate for Linear/Regularised Models Only; Insufficient Breadth for Complex ML** | `~417` independent 5-day episodes per stock (`10` names). In Task 12.36, `std(ret_5d) = 0.0403` vs near-zero predictive correlation (`<= 0.022`), producing negative OOS $R^2$ (`-0.0061` to `-0.0123`). |
| **2. One-Month (`21d`) Point Return** | **INSUFFICIENT** | Only **`~98` non-overlapping monthly periods per stock** over 2014–2022. Rolling overlapping training windows (`N_eff << N_rows`) cause severe serial correlation overfitting (`LightGBM_d4 train_r2 = 0.1435 -> val_r2 = -0.0067`) and failure in `WF-Fold 3`. |
| **3. Cross-Company Learning** | **INSUFFICIENT UNIVERSE (`N=10` Names Too Narrow)** | `10` stocks capture just 6 sectors (`1–2` names each), giving almost zero cross-sectional breadth (`N_cs = 10`). True cross-sectional equity ML (Gu, Kelly & Xiu 2020) typically requires **50–500 stocks** plus **sector-index benchmarks (`NOT AVAILABLE`)** and **fundamental/valuation factors (`NOT AVAILABLE` historically)**. |
| **4. Market-Regime Modelling** | **PARTIALLY ADEQUATE (Needs Sector + Macro Yield/FX)** | 2014–2022 contains distinct bull, grind-down, high-VIX crash, and rate-hike tightening regimes (`India VIX` `10.45–83.61`), yet only **1 systemic crash** (Mar 2020) and missing macro/rates (`RBI Repo`, `USD/INR`, `India 10Y`) and sector indices limit regime transitions. |
| **5. Volatility & Tail-Interval Forecasting** | **SUFFICIENT** | `2,339` daily sessions per symbol × `10` stocks + clean OHLC + `India VIX` (`2,324` rows) exhibit strong volatility clustering, allowing EWMA, GARCH, and `I3_Regime_Conformal` calibration to track conditional uncertainty cleanly (Task 12.36 `95% PICP = 94.3%–95.4%`). |
