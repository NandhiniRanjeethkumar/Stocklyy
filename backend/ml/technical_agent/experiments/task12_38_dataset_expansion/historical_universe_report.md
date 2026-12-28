# Task 12.38 — Phase B: Historical Universe Expansion & Survivorship Report

**Manifest:** [symbol_manifest.csv](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/symbol_manifest.csv)  
**Pipeline Entrypoint:** [acquire_expanded_dataset.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/acquire_expanded_dataset.py)

---

## 1. Two-Stage Reproducible Acquisition (`Pilot -> Scaled Expanded Universe`)

1. **Stage 1 — Reproducible Pilot (`--mode pilot`, `21` Equities + `11` Indices):**
   - Verified bounded queries (`2010-01-01` to `2022-06-24`), immutable SHA-256 caching, and clean failure handling for `5` unavailable/delisted/post-cutoff probes (`HDFC.NS`, `JIOFIN.NS`, `JPASSOCIAT.NS`, `RANBAXY.NS`, `TATAMOTORS.NS`), yielding **`16 / 21`** populated pilot equities and **`11 / 11`** indices.
2. **Stage 2 — Scaled Expanded Universe (`--mode full`, `86` Attempted Symbols):**
   - Merged the original `10` survivors, `39` non-overlapping NIFTY 50 snapshot constituents (`ind_nifty50list.csv`), **`30` historical ex-NIFTY 50 / distressed / large-cap peer equities (`HISTORICAL_EX_NIFTY50_OR_PEER`)** active in 2010–2022 (`YESBANK.NS`, `ZEEL.NS`, `GAIL.NS`, `VEDL.NS`, `IOC.NS`, `BPCL.NS`, `HINDPETRO.NS`, `SHREECEM.NS`, `UPL.NS`, `LUPIN.NS`, `AUROPHARMA.NS`, `HEROMOTOCO.NS`, `INDUSINDBK.NS`, `AMBUJACEM.NS`, `ACC.NS`, `PNB.NS`, `BHEL.NS`, `IDEA.NS`, `BANKBARODA.NS`, `INDUSTOWER.NS`, `DABUR.NS`, `GODREJCP.NS`, `BRITANNIA.NS`, `PIDILITIND.NS`, `SIEMENS.NS`, `DLF.NS`, `BOSCHLTD.NS`, `NMDC.NS`, `SAIL.NS`, `DIVISLAB.NS`), and `7` delisted/merged/renamed/post-cutoff stress probes.

---

## 2. Explicit Disposition of All `86` Symbols (Zero Silent Discards)

| Disposition Category | Count | Details Verified Against NSE `2014-01-02` & `2022-06-24` Bhavcopies |
| --- | ---: | --- |
| **Usable for Dev Modeling (`TRAIN >= 252` & `VAL == 362`)** | **`77`** | `68` full-2014–2022 Bhavcopy-verified companies (`2,088` dev sessions each) + `9` post-2014 IPO/rename companies with valid dev coverage (`>= 252` `TRAIN` rows + full `362` `VAL` rows) |
| **Acquired Late-IPO Exclusions (`usable = False`)** | **`2`** | `MAXHEALTH.NS` (`2020-08-21`, only `92` `TRAIN` rows); `ETERNAL.NS` / Zomato (`2021-07-23`, `0` `TRAIN` rows, `230` `VAL` rows) — retained in `raw/` & `symbol_manifest.csv`, excluded from full-cycle modeling |
| **Unavailable / Delisted / Post-Cutoff Probes (`0` pre-cutoff rows)** | **`7`** | **`CAIRN.NS`** (merged 2017), **`HDFC.NS`** (merged 2023 -> Yahoo returns delisted 404 despite trading on `2014-01-02` NSE Bhavcopy), **`JIOFIN.NS`** (demerged 2023 -> didn't exist `<= 2022-06-24`), **`JPASSOCIAT.NS`**, **`MINDTREE.NS`**, **`RANBAXY.NS`** (merged 2015), **`TATAMOTORS.NS`** (demerger/ticker anomaly; `TMPV.NS` reflects post-cutoff corporate restructure) |
| **Total Logged Symbols** | **`86`** | Every attempted symbol documented with status, dates, Bhavcopy presence, and caveats in `symbol_manifest.csv` |

---

## 3. Survivorship Bias & Point-in-Time Membership Limitation

1. **Why Current Index Constituents Cannot Represent History:** Official `ind_nifty50list.csv` (`50` names) includes post-cutoff listings (`JIOFIN`), late-cycle listings (`ETERNAL`, `MAXHEALTH`), and post-cutoff ticker splits (`TMPV`) while omitting distress/exclusions (`YESBANK`, `ZEEL`, `PNB`, `IDEA`, `BHEL`, `JPASSOCIAT`, `HDFC`, `CAIRN`, `RANBAXY`).
2. **Mitigation Achieved:** Adding `30` historical ex-NIFTY/peer equities active in 2014–2022 (such as `YESBANK.NS`, `IDEA.NS`, `PNB.NS`, `BHEL.NS`, `ZEEL.NS`, `SAIL.NS`, `VEDL.NS`) substantially diversifies survivorship performance profiles beyond the original `10` blue-chip winners.
3. **Explicit Honest Limitation (`NOT SURVIVORSHIP-BIAS-FREE`):** Because structured historical **NIFTY 50 / NIFTY 100 exact entry/exit constituent weight tables** (`2010–2022`) are **not freely available** without an authorized NSE Data & Analytics / commercial survivorship-free constituent feed — and `7` delisted/merged tickers (`HDFC`, `RANBAXY`, `CAIRN`, `JPASSOCIAT`, `MINDTREE`, `TATAMOTORS`) returned zero rows on Yahoo Finance — **we do NOT claim this dataset is survivorship-bias-free**. Any future research using it must explicitly treat cross-sectional models as subject to partial survivorship bias unless backfilled from NSE historical Equity Bhavcopies (`cmDDMMMYYYYbhav.csv.zip`) plus exchange reconstitution circulars.
