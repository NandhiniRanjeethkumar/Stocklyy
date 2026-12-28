# Task 12.38 — Phase G: Dataset Sufficiency Reassessment Comparison

**Baseline Reference:** Task 12.37 [phase_a_audit_summary.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_37_forecasting_strategy_research/phase_a_audit_summary.json)  
**Expanded Statistics Source:** [phase_g_sufficiency_stats.json](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/phase_g_sufficiency_stats.json)

---

## 1. Quantitative Comparison: Original `10`-Stock vs. Task 12.38 Expanded Dataset (`Date <= 2022-06-24`)

| Metric | Original Dataset (Task 12.8 / 12.37) | Task 12.38 Expanded Dataset | Net Change / Structural Impact |
| --- | --- | --- | --- |
| **Attempted Symbols** | `11` (`10` acquired + `TATAMOTORS.NS` failed) | **`86`** (`79` populated + `7` failed/post-cutoff probes logged) | **7.8x** broader historical coverage + explicit attrition audit |
| **Usable Modeling Equities (`TRAIN >= 252` & `VAL = 362`)** | **`10`** | **`77`** (`68` full 2014–2022 Bhavcopy-verified + `9` partial `>=252`-bar listings) | **`7.7x`** cross-sectional universe breadth (`N_cs`: `10 -> 77`) |
| **Approved Date Span** | `2013-01-01` .. `2022-06-24` (`9.5 yrs`) | **`2010-01-04` .. `2022-06-24` (`12.5 yrs`)** | Adds **`+3 years`** (`2010–2012` post-GFC European debt & RBI tightening cycle) |
| **Total Cleaned Equity Observations (`<= cutoff`)** | `23,390` | **`229,346`** *(incl. `2010–2022`)* | **`9.8x`** more equity observations |
| **Modeling Dev Panel Rows (`2014-01-02 .. cutoff`)** | `20,900` | **`157,697`** (`usable 77`) | **`7.55x`** cross-sectional panel scale |
| **Broad & Sectoral Indices** | `2` (`^NSEI` 13 gaps, `^INDIAVIX` 15 gaps, **`0` sectors**) | **`11`** (`^NSEI`, `^INDIAVIX` + **`9` NSE Sector Indices**; `9/11` have `0` missing sessions) | Eliminates `NOT AVAILABLE` sector bottleneck completely |
| **Sectors Represented (Current NIFTY/Peer Cohort)** | `6` coarse buckets (`1–2` stocks each) | **`17+` NSE industries** (`13` Financial Services, `6` Auto, `6` Oil/Gas, `6` FMCG, `5` Metals, `5` Healthcare, `4` IT, plus `15` historical peers) | Enables sector-relative & market-neutral return modeling |
| **Usable `5d` Target Windows (`2014..cutoff`)** | `20,850` | **`157,312`** | **`7.54x`** (`N_cs = 77` per date) |
| **Usable `21d` Target Windows (`2014..cutoff`)** | `20,690` | **`156,080`** | **`7.54x`** (`N_cs = 77` per date) |
| **Effective Independent Calendar Time Blocks (`2014..cutoff`)** | `~418.0` (`5d`) / `~99.5` (`21d`) | **`417.6` (`5d`) / `99.4` (`21d`)** | **Unchanged** over `2014–2022` (`2,088` verified NSE days vs `2,090` stale) |
| **Effective Independent Calendar Time Blocks (`2010..cutoff`)** | *Unavailable pre-2013* | **`614.6` (`5d`) / `146.3` (`21d`)** (`3,073` days) | **`+47%` more independent time episodes** if including `2010–2013` pre-dev history |
| **Causal `HIGH` Volatility Samples (`2014..cutoff`)** | `2,466` | **`19,020`** (`7.7x`) | Richer crisis & tail-uncertainty calibration buffer |
| **Causal Trend Regime Balance (`2014..cutoff`)** | `SIDEWAYS 10,420` / `UP 7,402` / `DOWN 3,078` | **`SIDEWAYS 77,269` (`49.0%`) / `UPWARD 50,859` (`32.3%`) / `DOWNWARD 28,769` (`18.2%`)** (`800` warmup) | Balanced regime transitions across all 3 trend states |
| **Corporate Actions (`Splits` / `Dividends <= cutoff`)** | `12` / `152` | **`70` splits / `1,303` dividends** (`1,367` action dates logged) | Broad event calibration coverage |

---

## 2. Critical Methodological Caveat: Cross-Sectional Scale $\neq$ Temporal Independence

Expanding from `10` to `77` equities increased **row counts (`7.55x`)** and **cross-sectional sample diversity (`N_cs = 77` daily peer comparisons)** cleanly — yet **equities co-move dynamically under shared NIFTY 50 & RBI macro shocks**. Across `2014-01-02..2022-06-24`, there remain only **`~99.4` distinct non-overlapping 21-trading-day months** (and **`~146.3` across `2010–2022`**). Therefore:
- Increasing `N` does **NOT** multiply independent macroeconomic sample size by `7.7x`.
- Future ML must predict **cross-sectional / sector-neutral excess performance** and **conditional volatility / conformal quantiles**, rather than assuming `156,080` overlapping `21d` rows equal `156,080` independent market realizations.
