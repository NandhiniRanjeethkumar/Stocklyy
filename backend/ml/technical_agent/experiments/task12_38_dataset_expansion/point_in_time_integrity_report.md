# Task 12.38 — Phase F: Point-in-Time Safety, Quarantine & Leakage Audit

**Quarantine Lock:** [QUARTER_BOUNDARY_LOCK.md](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/quarantine/QUARTER_BOUNDARY_LOCK.md)  
**Automated Integrity Tests:** [test_dataset_pipeline.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/experiments/task12_38_dataset_expansion/test_dataset_pipeline.py)

---

## 1. Permanent Closed-`TEST` & `PURGE_2` Quarantine Proof

1. **Ingress Cutoff Before Network Fetch (`end = "2022-06-25"` exclusive):** Neither raw downloads nor calendar archive probes ever queried dates `>= 2022-06-25`.
2. **Write-Time Assertions:** Both `acquire_expanded_dataset.py` and `validate_clean_pipeline.py` enforce `assert str(df["Date"].max()) <= "2022-06-24"` on every equity, index, calendar, and corporate-action table before disk persistence.
3. **Partition Mapping Integrity (`_partition_label`):**
   - `PRE_DEV_HISTORY`: `2010-01-01` .. `2012-12-31`
   - `WARMUP_2013`: `2013-01-01` .. `2013-12-31`
   - `TRAIN`: `2014-01-02` .. `2020-12-31`
   - `PURGE_1`: `2021-01-01` .. `2021-01-07`
   - `VAL`: `2021-01-08` .. `2022-06-24`
   - Any row `> "2022-06-24"` raises an immediate `AssertionError`. Zero `PURGE_2` or `TEST` rows exist anywhere under `task12_38_dataset_expansion/`.

---

## 2. Leakage Vectors Explicitly Audited & Controlled

| Potential Leakage Vector | Risk Level Identified | Control / Documentation Applied |
| --- | --- | --- |
| **1. Closed `TEST` / `PURGE_2` Inspection** | **Eliminated (`ZERO`)** | Physically absent from `raw/`, `cleaned/`, and `validated/`; verified via `test_validated_panel_and_indices_cutoff_and_cleaning` (`3/3 PASS`) |
| **2. Future Constituents Applied Historically** | **Mitigated & Documented** | `JIOFIN.NS` returned `0` pre-cutoff rows and is blocked; `MAXHEALTH.NS` (`92` TRAIN) & `ETERNAL.NS` (`0` TRAIN) marked `usable_for_dev_modeling = False`; `30` historical ex-NIFTY50 peers added; explicit non-survivorship-free warning issued |
| **3. Post-2022 Split Back-Adjustments (`Yahoo`)** | **Identified (`20` symbols)** | Documented empirically vs `2022-06-24` NSE Bhavcopy: relative log-returns remain causally invariant, while post-cutoff nominal rupee price levels should not be compared across unadjusted Bhavcopy splits without circular re-basing |
| **4. Election Holiday Stale Price Carry-Over** | **Eliminated (`507` rows)** | Verified against `404` on NSE Archives (`2014-04-24`, `2014-10-15`, plus `6` 2010–2012 dates) and removed cleanly |
| **5. Index Timezone & Lookahead Joins** | **Controlled (`15:30 IST`)** | Standardized `available_at_ist = "<Date>T15:30:00+05:30"` across equities & indices; `bfill` strictly prohibited |
| **6. Delayed Macro Revisions** | **Deferred (`Not Joined Here`)** | Point-in-time macro/FX series kept separate until release-timestamp store (`RBI DBIE`/`FBIL`) is sourced cleanly (per Phase E design in Task 12.37) |
