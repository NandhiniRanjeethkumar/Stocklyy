# Corrected Cohort-Verification Notes (Task 12.8.2 Remediation)

**Scope:** Remediation of Audit Finding **F-02** (Cohort Selection Rule Verification) from Task 12.8.1 without fabricating archival evidence or performing new downloads.

---

## 1. Epistemic Classification Summary

| Selection Criterion | Approved Specification (Tasks 12.7.1–12.7.3) | What Was Actually Executed in Task 12.8 | Corrected Status |
| :--- | :--- | :--- | :--- |
| **Operational Liquidity Threshold** | Minimum liquidity bar in 2013 pre-sample | Tested all 10 final stocks against `Median_Turnover_INR >= 100,000,000` (₹10 Crore/day) using Yahoo Finance 2013 `Close * Volume` (`verify_cohort.py:102`). | **VERIFIED** (operational threshold used; lowest was `MARUTI.NS` at ₹88.25 Cr/day, 8.8x threshold) |
| **Top-50 Exchange-Wide Ranking** | Top-50 most traded NSE stocks during 2013 | Full-exchange 2013 NSE Bhavcopy (~1,500+ listed equities) was **NOT** acquired; no cross-sectional ranking was computed across non-cohort stocks. | **UNVERIFIED** |
| **NIFTY 50 Membership (2014-01-01)** | Verified NIFTY 50 constituent as of January 1, 2014 | `verify_cohort.py:12–63` relied on a hardcoded Python dictionary (`NIFTY_MEMBERSHIP_FACTS`); no official NSE circular or index composition file exists in `raw/`. | **ASSUMED** |
| **Sector-Cap Compliance ($\le 2$ / sector)** | Maximum 2 stocks per sector | Computed directly from the audited 10-stock sector breakdown in `processed/cohort_verification_report.csv` and `processed/audit_cohort_selection_rules.csv`. | **VERIFIED** |
| **Deterministic Sector Fallback** | Replace unavailable provisional ticker with approved sector peer | `TATAMOTORS.NS` failed with HTTP 404 (`raw/acquisition_log.json`); replaced with `MARUTI.NS` (Automobile sector peer) per Task 12.7.3 fallback rule. | **VERIFIED** |

---

## 2. Audited Sector-Cap Table (10 Included Stocks Across 7 Sectors)

| Sector | Included Stocks | Count | Cap ($\le 2$) | Verification Status |
| :--- | :--- | :---: | :---: | :--- |
| **Information Technology** | `INFY.NS`, `TCS.NS` | 2 | $\le 2$ | **VERIFIED** |
| **Financial Services** | `ICICIBANK.NS`, `HDFCBANK.NS` | 2 | $\le 2$ | **VERIFIED** |
| **Consumer Goods (FMCG)** | `ITC.NS`, `HINDUNILVR.NS` | 2 | $\le 2$ | **VERIFIED** |
| **Energy / Oil & Gas** | `RELIANCE.NS` | 1 | $\le 2$ | **VERIFIED** |
| **Automobile** | `MARUTI.NS` *(fallback replacing failed `TATAMOTORS.NS`)* | 1 | $\le 2$ | **VERIFIED** |
| **Healthcare / Pharma** | `SUNPHARMA.NS` | 1 | $\le 2$ | **VERIFIED** *(Note: corrects a prose typo in Task 12.8.1 Table 4.2 where `SUNPHARMA.NS` was misprinted as `2 of max 2`; the CSV and sector breakdown confirm `1 of max 2`)* |
| **Construction / Capital Goods** | `LT.NS` | 1 | $\le 2$ | **VERIFIED** |
| **Total Included Cohort** | **10 Symbols** | **10** | **Max 2/sector** | **VERIFIED** |

---

## 3. Per-Symbol Corrected Status Table

| Symbol | Role | Sector | 2013 Median Turnover (₹ Cr) | ₹10 Cr Operational Rule | Top-50 Exchange Rank | NIFTY 50 (2014-01-01) | Sector Cap | Final Status |
| :--- | :--- | :--- | :---: | :--- | :--- | :--- | :--- | :--- |
| `ICICIBANK.NS` | Original | Financial Services | 343.75 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `INFY.NS` | Original | Information Technology | 269.02 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `RELIANCE.NS` | Original | Energy / Oil & Gas | 246.89 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (1 of 2) | **INCLUDED** |
| `ITC.NS` | Original | Consumer Goods (FMCG) | 215.60 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `LT.NS` | Original | Construction / Capital Goods | 204.76 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (1 of 2) | **INCLUDED** |
| `HDFCBANK.NS` | Original | Financial Services | 203.38 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `TCS.NS` | Original | Information Technology | 201.35 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `HINDUNILVR.NS` | Original | Consumer Goods (FMCG) | 92.96 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (2 of 2) | **INCLUDED** |
| `SUNPHARMA.NS` | Original | Healthcare / Pharma | 90.36 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (1 of 2) | **INCLUDED** |
| `MARUTI.NS` | Fallback | Automobile | 88.25 | **VERIFIED** | **UNVERIFIED** | **ASSUMED** | **VERIFIED** (1 of 2) | **INCLUDED** |
| `TATAMOTORS.NS` | Original | Automobile | N/A | **FAILED (404)** | **FAILED (404)** | **FAILED (404)** | Replaced | **EXCLUDED** |

---

## 4. Correction Statement

Prior language in `task12_8_acquisition_report.md` describing the 10 symbols as `"VERIFIED CONSTITUENT"` of NIFTY 50 on January 1, 2014 or implying verified Top-50 exchange-wide ranking is superseded by this note. Specifically:
- **Verified empirically in project files:** 2013 pre-sample trading continuity (248 sessions, 0 zero-volume days), ₹10 Crore median daily turnover operational liquidity rule (all $\ge$ ₹88.25 Cr/day), sector-cap compliance ($\le 2$ per sector), and `TATAMOTORS.NS` $\rightarrow$ `MARUTI.NS` fallback execution.
- **Unverified in project files:** Cross-sectional Top-50 exchange-wide ranking during 2013.
- **Assumed (domain knowledge only):** Historical NIFTY 50 membership as of 2014-01-01.
