# Task 12.7.2 — Multi-Stock Dataset Specification Audit & Finalization

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Document Type:** Final Technical Dataset Specification & Engineering Plan  
**Target File Path:** `backend/ml/technical_agent/experiments/task12_7_multistock_research/task12_7_2_final_dataset_specification.md`  
**Status:** Audit & Final Specification (No Data Downloaded; No Models Trained)

---

## 1. Executive Summary

This document delivers a rigorous, scientifically grounded audit and finalization of the **Multi-Stock Dataset Specification** developed in Task 12.7.1. Following careful scrutiny of quantitative modeling assumptions, this finalized specification resolves key procedural ambiguities identified in earlier drafts:

1. **Elimination of Look-Ahead Bias in Liquidity Filtering:** Replaces full-sample retrospective ADTV measurements with a strictly point-in-time, pre-sample liquidity qualification protocol.
2. **Mathematical Precision in Data Completeness:** Replaces vague aggregate completeness statements with an exact per-stock formula indexed against an official National Stock Exchange (NSE) master trading calendar.
3. **Structured Calendar Synchronization Taxonomy:** Establishes a formal 6-tier classification for session status, distinguishing legitimate corporate halts from unexpected gaps and fatal data corruption.
4. **Correction of the Volume Adjustment Flaw:** Audits and corrects the naive `Volume * Close / Adj_Close` formula by decoupling split/bonus adjustments from dividend total-return discounting, preventing synthetic volume distortions.
5. **Rigorous Feature and Target Definitions:** Provides exact mathematical expressions, lookback spans, warm-up boundaries, session $t$ timing constraints, and out-of-sample purging protocols.
6. **Objective Quality Gates (Stop/Go):** Defines measurable verification gates with explicit formulas, failure severities, and remediation paths, clearly labeling proposed thresholds as **PROPOSED—REQUIRES APPROVAL**.

> [!IMPORTANT]
> **Strict Non-Execution Constraint:** In accordance with experimental protocols, **zero market data has been downloaded, zero models have been trained, zero prediction experiments were executed, and no production application code was modified.**

---

## 2. Decisions and Assumptions

To maintain experimental integrity, all project choices are categorized explicitly into verified facts, research assumptions, and proposed decisions:

### 2.1 Verified Facts
- **Fact 1:** Single-stock technical models trained exclusively on Reliance Industries (Tasks 12–12.6.1) hover near random walk baselines (~50% accuracy on 1-day horizons; ~44% on 5-day out-of-sample horizons during the 2020 regime shift).
- **Fact 2:** Reliance Industries underwent idiosyncratic corporate funding rounds in 2020 (raising >$20B in Jio Platforms), decoupling its technical momentum from standard Indian market conditions.
- **Fact 3:** In a 5-day forward return target, consecutive daily observations overlap by 4 trading sessions, creating serial autocorrelation that mandates strict temporal purging between training, validation, and test partitions.
- **Fact 4:** Yahoo Finance conflates cash dividends and stock splits into a single `Adj Close` column unless explicit split-only adjustment protocols are enforced.

### 2.2 Research Assumptions
- **Assumption 1:** A panel dataset of 10 liquid equities across 8 distinct economic sectors provides sufficient cross-sectional diversity to decouple broad market beta from firm-specific idiosyncratic noise.
- **Assumption 2:** The 10-year period from 2014 to 2023 captures sufficient macroeconomic diversity (cyclical expansion, midcap crisis, pandemic shock, and interest-rate tightening) to evaluate model generalizability.
- **Assumption 3:** Daily clearing prices on the NSE for top-tier liquid equities reflect genuine market equilibria with minimal bid-ask slippage.

### 2.3 Proposed Decisions (Awaiting Approval)
- **Decision 1:** Selection of the 10 provisional equities listed in Section 4 as the initial multi-stock cohort.
- **Decision 2:** Adoption of a 98.5% individual-stock trading session completeness threshold.
- **Decision 3:** Use of Yahoo Finance as the primary acquisition feed, subject to automated Bhavcopy cross-validation gates.

---

## 3. Liquidity Selection Policy Audit

### 3.1 Flaw in Earlier Specification
The earlier specification (Task 12.7.1) proposed selecting stocks with an Average Daily Traded Value (ADTV) $> \text{₹150 Crore/day}$ evaluated *over the entire 2014–2023 observation period*.
- **The Look-Ahead Hazard:** Evaluating turnover across 2014–2023 uses future trading data (e.g. 2021–2023 retail volume surge post-pandemic) to qualify a stock for entry in 2014.
- **Nominal Inflation:** In 2014, an ADTV of ₹150 Crore placed a firm in the top 10–15 most liquid stocks in India, whereas by 2023, aggregate NSE cash turnover had expanded more than 3-fold. Applying a single flat nominal threshold across a decade distorts historical liquidity comparability.

### 3.2 Finalized Point-in-Time Selection Rule
To eliminate look-ahead bias, liquidity must be evaluated strictly using **information available prior to the dataset start date ($T_0 = \text{2014-01-01}$)**:

$$\text{ADTV}_{S, 2013} = \frac{1}{N_{2013}} \sum_{t \in 2013} (\text{Close}_{S, t} \times \text{Volume}_{S, t})$$

- **Qualification Rule:**
  1. A candidate stock must rank in the **Top 50 most traded equities by ADTV** on the NSE during the 12-month pre-sample period (`2013-01-01` to `2013-12-31`).
  2. The stock must have an active, continuous presence in the **NIFTY 50 Index** as of January 1, 2014 (satisfying NSE's formal impact-cost liquidity criterion of $\le 0.50\%$ on an institutional order size of ₹5 Crore over 6 months).

---

## 4. Stock Universe Policy & Provisional Cohort

### 4.1 Selection Methodology
1. **Point-in-Time Index Grounding:** Stocks must have been constituents of the NIFTY 50 as of January 1, 2014.
2. **Sector Representation Ceiling:** Maximum of 2 stocks per GICS / NSE sector to enforce industrial diversity.
3. **Continuity Requirement:** Active continuous listing on the NSE from 2013 through 2023 with zero prolonged trading halts (> 5 consecutive sessions).

### 4.2 Provisional 10-Stock Cohort (Status: PROVISIONAL)

| Symbol | Company Name | Sector Classification | Pre-Sample Liquidity Tier (2013) | Specific Verification Required Prior to Final Go |
| :--- | :--- | :--- | :--- | :--- |
| `RELIANCE.NS` | Reliance Industries Ltd | Energy / Petrochem / Telecom | Top 5 NSE | Audit 1:1 bonus issue (2017) & Jio Financial demerger (2023). |
| `TCS.NS` | Tata Consultancy Services | Information Technology | Top 5 NSE | Audit 1:1 bonus issue (2018) & share buyback pricing. |
| `HDFCBANK.NS` | HDFC Bank Ltd | Financial Services (Banking) | Top 5 NSE | Audit HDFC Ltd merger (July 2023) share-base discontinuity. |
| `ICICIBANK.NS` | ICICI Bank Ltd | Financial Services (Banking) | Top 10 NSE | Verify 1:5 stock split (December 2014) price ratio. |
| `INFY.NS` | Infosys Ltd | Information Technology | Top 5 NSE | Audit 1:1 bonus issues (2014, 2015, 2018). |
| `HINDUNILVR.NS`| Hindustan Unilever Ltd | Consumer Staples (FMCG) | Top 15 NSE | Audit GSK Consumer Healthcare merger integration (2020). |
| `ITC.NS` | ITC Ltd | Consumer Staples / Conglomerate | Top 10 NSE | Audit 1:2 bonus issue (2016). |
| `TATAMOTORS.NS`| Tata Motors Ltd | Automobile Manufacturing | Top 15 NSE | Audit commercial turnaround and DVR shares separation. |
| `SUNPHARMA.NS` | Sun Pharmaceutical Ind. | Healthcare / Pharmaceuticals | Top 20 NSE | Audit Ranbaxy merger share swap accounting (2014–2015). |
| `LT.NS` | Larsen & Toubro Ltd | Construction & Heavy Engineering | Top 15 NSE | Audit special dividends and infrastructure asset restructuring. |

> [!WARNING]
> **Survivorship Limitation:** This cohort is composed of firms that survived and remained major market caps through 2023. This is an explicit, bounded research simplification for Phase 1. It must not be generalized as an unbiased sample of the broader 2014 Indian equity universe.

---

## 5. Data Source Specification & Rate-Limiting Policy

### 5.1 Primary Source: Yahoo Finance (`yfinance`)
- **Library & Endpoints:** `yfinance` Python library accessing official ticker bars for `.NS` suffix symbols, `^NSEI` (NIFTY 50), and `^INDIAVIX` (India VIX).
- **Fields Ingested:** `Date`, `Open`, `High`, `Low`, `Close`, `Adj Close`, `Volume`.
- **Known Limitations:**
  - Unofficial scraping interface subject to HTTP 429 rate limiting and intermittent JSON structure changes.
  - Dividends are folded into `Adj Close` by default, requiring isolation of pure split multipliers.
- **Rate-Limiting Controls:** Mandatory **1.5-second sleep** between ticker requests with exponential backoff up to 3 retries. All raw downloads must be written to disk (`backend/ml/technical_agent/data/raw/`) before parsing.

### 5.2 Fallback & Ground Truth: NSE Official Bhavcopy Archives
- **Role:** If Yahoo Finance data exhibits unresolvable price jumps, missing bars (> 3 consecutive sessions), or anomalous zero-volume stretches, the exact dates must be cross-referenced against the official end-of-day **NSE Bhavcopy master archives**.

---

## 6. Corporate Action & Price/Volume Adjustment Policy

### 6.1 Audit of the Proposed Volume Adjustment Formula
In Task 12.7.1, the following formula was proposed:
$$\text{Adjusted Volume} = \text{Volume} \times \frac{\text{Close}}{\text{Adjusted Close}}$$

- **Critical Audit Finding:** This formula is **mathematically invalid** if `Adjusted Close` reflects dividend reinvestment (total return).
  - When a company pays a cash dividend, `Adjusted Close` drops relative to `Close`, making $\frac{\text{Close}}{\text{Adjusted Close}} > 1$.
  - Multiplying volume by this dividend ratio artificially inflates historical trading volume, implying more shares were traded than economically existed!
  - Dividend payments do not change share counts; only stock splits and bonus issues change share counts.

### 6.2 Finalized Adjustment Rules
1. **Price Basis for Returns and Indicators:**
   - Must use **Split- and Bonus-Adjusted Prices** ($\text{Close}_{\text{split\_adj}}$).
   - If Yahoo Finance's `Adj Close` is used, dividend adjustment must either be explicitly accepted as a total-return series or pure split multipliers ($S_t$) must be parsed from corporate action tables:
     $$\text{Close}_{\text{adj}, t} = \text{Close}_t \times \prod_{i \ge t} S_i$$
2. **Volume Basis:**
   - **Retain Raw Volume (`Volume`)** in the base dataset table.
   - For all volume-derived indicators, compute **Normalized Volume Ratios**:
     $$\text{Volume\_MA20\_Ratio}_t = \frac{\text{Volume}_t}{\frac{1}{20}\sum_{i=0}^{19} \text{Volume}_{t-i}}$$
   - *Mathematical Benefit:* A rolling moving average of volume absorbs any split re-scaling within 20 trading sessions. Normalizing volume by its own local rolling mean produces a strictly stationary ratio and avoids synthetic volume distortion.

---

## 7. Panel Dataset Schema & Relational Structure

The panel dataset will be persisted as a parquet/CSV table uniquely indexed by `(Date, Symbol)`:

```
========================================================================================================================
FIELD NAME               DATA TYPE          CATEGORY         DESCRIPTION & ORIGIN
========================================================================================================================
Date                     datetime64[ns]     Primary Key      Official calendar trading date (YYYY-MM-DD).
Symbol                   category           Primary Key      Standardized NSE symbol (e.g. 'TCS.NS', 'HDFCBANK.NS').
Open                     float64            Raw Price        Raw session opening price in INR.
High                     float64            Raw Price        Raw session high price in INR.
Low                      float64            Raw Price        Raw session low price in INR.
Close                    float64            Raw Price        Raw session closing price in INR.
Adj_Close                float64            Adjusted Price   Split- and bonus-adjusted closing price.
Volume                   float64            Raw Volume       Number of shares traded during the session.
------------------------------------------------------------------------------------------------------------------------
-- TECHNICAL FEATURES (Calculated strictly per-symbol via groupby) --
Daily_Return             float64            Return           1-day return: (Adj_Close[t] - Adj_Close[t-1]) / Adj_Close[t-1]
Close_MA5_Ratio          float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 5)[t]
Close_MA10_Ratio         float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 10)[t]
Close_MA20_Ratio         float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 20)[t]
Close_SMA50_Ratio        float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 50)[t]
RSI_14                   float64            Momentum         14-period Relative Strength Index (Wilder's smoothing)
MACD                     float64            Momentum         EMA(Adj_Close, 12) - EMA(Adj_Close, 26)
MACD_Signal              float64            Momentum         EMA(MACD, 9)
MACD_Hist                float64            Momentum         MACD - MACD_Signal
BB_Width                 float64            Volatility       (BB_Upper - BB_Lower) / BB_Middle (20 periods, 2 std)
BB_PctB                  float64            Volatility       (Adj_Close - BB_Lower) / (BB_Upper - BB_Lower + 1e-9)
Volatility_5             float64            Volatility       5-day rolling standard deviation of Daily_Return
Volatility_20            float64            Volatility       20-day rolling standard deviation of Daily_Return
ATR_14_Ratio             float64            Volatility       Wilder's 14-period ATR divided by Adj_Close[t]
Price_Range              float64            Intraday Spread  (High[t] - Low[t]) / Close[t]
Intraday_Return          float64            Intraday Trend   (Close[t] - Open[t]) / Open[t]
Volume_Change            float64            Volume Momentum  (Volume[t] - Volume[t-1]) / (Volume[t-1] + 1)
Volume_MA20_Ratio        float64            Volume Trend     Volume[t] / SMA(Volume, 20)[t]
------------------------------------------------------------------------------------------------------------------------
-- MACRO & MARKET CONTEXT (Joined strictly on calendar Date) --
NIFTY_Return             float64            Market Return    Daily return of NIFTY 50 Index (^NSEI)
NIFTY_SMA50_Ratio        float64            Market Trend     NIFTY Close / NIFTY SMA(50)
NIFTY_RSI14              float64            Market Momentum  14-day Wilder RSI of NIFTY 50
India_VIX_Level          float64            Volatility Level Closing level of India VIX (^INDIAVIX)
India_VIX_Change         float64            Volatility Shock Daily percentage change of India VIX
Stock_Relative_Return    float64            Alpha Spread     Daily_Return[t] - NIFTY_Return[t]
------------------------------------------------------------------------------------------------------------------------
-- PREDICTION TARGETS (Excluded from feature tensors) --
Forward_Return_5D        float64            Target Return    (Adj_Close[t+5] - Adj_Close[t]) / Adj_Close[t]
Target_5D                int8               Binary Target    1 if Forward_Return_5D > 0 else 0
Threshold_5D             float64            Dynamic Barrier  0.5 * ATR_14[t] / Adj_Close[t]
Target_3Class_Num        int8               3-Class Target   +1 if Return > +Threshold, -1 if Return < -Threshold, else 0
========================================================================================================================
```

---

## 8. Exact Technical Feature Definitions

All features must be computed strictly using data available at or before the market close of session $t$ ($T \le t$).

| Feature Name | Exact Mathematical Formula | Lookback Window | Price Basis | Warm-up Sessions Dropped | Availability at Prediction |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `Daily_Return` | $\frac{P_t - P_{t-1}}{P_{t-1}}$ | 1 session | `Adj_Close` | 1 | End of session $t$ |
| `Close_MA_k_Ratio` | $\frac{P_t}{\frac{1}{k}\sum_{i=0}^{k-1} P_{t-i}}, \quad k \in \{5, 10, 20, 50\}$ | $k$ sessions | `Adj_Close` | 50 (for MA-50) | End of session $t$ |
| `RSI_14` | $100 - \frac{100}{1 + RS_t}, \quad RS = \frac{\text{EMA}_{14}(\text{Gain})}{\text{EMA}_{14}(\text{Loss})}$ | 14 sessions | `Adj_Close` | 14 | End of session $t$ |
| `MACD` | $\text{EMA}_{12}(P) - \text{EMA}_{26}(P)$ | 26 sessions | `Adj_Close` | 26 | End of session $t$ |
| `MACD_Signal` | $\text{EMA}_9(\text{MACD})$ | 9 sessions | `MACD` | 34 ($26 + 8$) | End of session $t$ |
| `MACD_Hist` | $\text{MACD}_t - \text{MACD\_Signal}_t$ | 34 sessions | `MACD` | 34 | End of session $t$ |
| `BB_Width` | $\frac{\text{BB\_Upper} - \text{BB\_Lower}}{\text{BB\_Middle}}, \quad \text{std}=2$ | 20 sessions | `Adj_Close` | 20 | End of session $t$ |
| `BB_PctB` | $\frac{P_t - \text{BB\_Lower}}{\text{BB\_Upper} - \text{BB\_Lower} + 1e-9}$ | 20 sessions | `Adj_Close` | 20 | End of session $t$ |
| `Volatility_5` | $\sqrt{\frac{1}{4}\sum_{i=0}^4 (r_{t-i} - \bar{r}_5)^2}$ | 5 sessions | `Daily_Return` | 5 | End of session $t$ |
| `Volatility_20` | $\sqrt{\frac{1}{19}\sum_{i=0}^{19} (r_{t-i} - \bar{r}_{20})^2}$ | 20 sessions | `Daily_Return` | 20 | End of session $t$ |
| `ATR_14_Ratio` | $\frac{\text{EMA}_{14}(\text{True Range})}{P_t}$ | 14 sessions | `High, Low, Close` | 14 | End of session $t$ |
| `Price_Range` | $\frac{\text{High}_t - \text{Low}_t}{\text{Close}_t}$ | 1 session | `High, Low, Close` | 0 | End of session $t$ |
| `Intraday_Return`| $\frac{\text{Close}_t - \text{Open}_t}{\text{Open}_t}$ | 1 session | `Open, Close` | 0 | End of session $t$ |
| `Volume_Change` | $\frac{\text{Volume}_t - \text{Volume}_{t-1}}{\text{Volume}_{t-1} + 1}$ | 1 session | `Volume` | 1 | End of session $t$ |
| `Volume_MA20_Ratio`| $\frac{\text{Volume}_t}{\frac{1}{20}\sum_{i=0}^{19} \text{Volume}_{t-i}}$ | 20 sessions | `Volume` | 20 | End of session $t$ |

---

## 9. Target Definitions

### 9.1 Target A: Five-Session Binary Direction (`Target_5D`)
$$\text{Forward\_Return\_5D}_t = \frac{\text{Adj\_Close}_{t+5} - \text{Adj\_Close}_t}{\text{Adj\_Close}_t}$$
$$\text{Target\_5D}_t = \begin{cases} 1 & \text{if } \text{Forward\_Return\_5D}_t > 0 \\ 0 & \text{if } \text{Forward\_Return\_5D}_t \le 0 \end{cases}$$
- **Zero Return Handling:** Exact $0.00\%$ return is assigned to Class 0 (Down/Flat).
- **Final Rows Removed:** Exactly the final **5 trading sessions** per stock are dropped.
- **Label Realization Date:** Close of session $t+5$.

### 9.2 Target B: Volatility-Adjusted Three-Class Direction (`Target_3Class_Num`)
$$\tau_t = 0.5 \times \frac{ATR_{14}[t]}{\text{Adj\_Close}_t}$$
$$\text{Target\_3Class\_Num}_t = \begin{cases} +1 \text{ (UP)} & \text{if } \text{Forward\_Return\_5D}_t > +\tau_t \\ 0 \text{ (NEUTRAL)} & \text{if } -\tau_t \le \text{Forward\_Return\_5D}_t \le +\tau_t \\ -1 \text{ (DOWN)} & \text{if } \text{Forward\_Return\_5D}_t < -\tau_t \end{cases}$$
- **Neutral Boundary Rule:** Any forward movement smaller than half of the prevailing 14-period daily ATR is categorized as **Class 0 (Neutral)**.
- **Warm-up Rows Dropped:** First 14 sessions per stock (to stabilize $ATR_{14}$).
- **Final Rows Removed:** Final 5 sessions per stock.
- **Scientific Utility:** Enables filtering false breakouts and treating Class 0 as a cash/hold state in trade execution simulation.

---

## 10. Missing Data Policy & Calendar Taxonomy

### 10.1 Six-Tier Session Classification System

| Category Code | Classification Name | Definition | System Handling & Action |
| :--- | :--- | :--- | :--- |
| **CAT-1** | `NORMAL_SESSION` | Official NSE session; valid OHLCV; $\text{Volume} > 0$. | **Acceptable.** Included in feature/target pipeline. |
| **CAT-2** | `OFFICIAL_HALT` | Exchange-notified trading suspension (e.g. demerger record date). | **Investigate.** Acceptable if $\le 5$ days. Do NOT forward-fill; flag and omit forward return across gap. |
| **CAT-3** | `UNEXPECTED_MISSING` | Market open and active, but ticker record missing in feed. | **Investigate.** If $\le 2$ sessions, fetch Bhavcopy fallback. If unresolvable and $> 5$ sessions, discard ticker. |
| **CAT-4** | `INVALID_OHLCV` | Violation of $\text{High} \ge \max(\text{Open}, \text{Close})$ or $\text{Low} \le \min(\text{Open}, \text{Close})$. | **Fatal Error.** Row rejected immediately. Must be repaired via Bhavcopy. |
| **CAT-5** | `MISSING_MACRO` | Stock traded, but NIFTY 50 or India VIX missing. | **Investigate.** Impute strictly using prior session close with missingness flag; reject if $> 3$ consecutive sessions. |
| **CAT-6** | `NON_APPLICABLE` | Date prior to official listing or post-delisting. | **Fatal Error.** Ticker disqualified if date falls within 2014–2023 observation window. |

### 10.2 Exact Completeness Metric
Let $M_{\text{NSE}}$ be the master calendar of official trading sessions where the NIFTY 50 traded.
$$\text{Completeness}_S = \frac{\sum_{t \in M_{\text{NSE}}} \mathbb{I}(\text{Stock } S \text{ has valid CAT-1 data on date } t)}{|M_{\text{NSE}}|}$$
- **Proposed Threshold (PROPOSED—REQUIRES APPROVAL):** $\text{Completeness}_S \ge 98.5\%$ for **every individual stock** independently. Aggregating completeness across the panel is strictly prohibited.

---

## 11. Leakage-Safe Dataset Splitting Protocol

### 11.1 Date-Based Partitioning Mandate
- **Rule:** The dataset must be partitioned chronologically by **Unique Calendar Trading Date ($D$)**.
- **Cross-Sectional Integrity:** All 10 stocks on date $D$ must reside in the identical partition. Random sample-level splitting is strictly prohibited because cross-sectional market beta (e.g. monetary policy shocks) will leak between folds.

### 11.2 Five-Session Purged Partitioning Architecture
- **Chronological Proportions:** 70% Train, 15% Validation, 15% Test.
- **Trading Sessions vs. Calendar Days:** The purge window refers strictly to **5 TRADING SESSIONS**, not calendar days (e.g., a 5-session purge spanning a weekend covers 7 calendar days).
- **Purge Buffer 1 (Train-to-Val Embargo):**
  - Drop the final 5 trading dates of the training partition ($T_{\text{train\_end}} - 4$ to $T_{\text{train\_end}}$).
  - Guarantees that no training sample's 5-day forward target observes price realization inside the validation set.
- **Purge Buffer 2 (Val-to-Test Embargo):**
  - Drop the final 5 trading dates of the validation partition ($T_{\text{val\_end}} - 4$ to $T_{\text{val\_end}}$).
- **Scaler Isolation:** Feature scalers (`StandardScaler`) must be fit strictly on the Purged Training Partition and applied out-of-sample to Validation and Test.

---

## 12. Objective Quality Gates (Stop/Go Criteria)

Before any machine learning training script is permitted to access the multi-stock panel, the dataset must pass all 7 automated verification gates:

| Gate ID | Verification Metric | Exact Formula / Test | Scope | Proposed Acceptance Threshold | Severity | Remediation Action |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| **GATE-1** | Per-Stock Completeness | $\text{Valid Sessions} / |M_{\text{NSE}}|$ | Per Stock | **$\ge 98.5\%$ [PROPOSED—REQUIRES APPROVAL]** | BLOCKER | Replace ticker with reserve candidate. |
| **GATE-2** | Primary Key Uniqueness | `df.duplicated(['Date','Symbol']).sum()` | Full Panel | **$== 0$ (Zero duplicates)** | BLOCKER | Drop redundant records and fix ETL. |
| **GATE-3** | OHLC Logical Validity | $\text{High} \ge \max(O,C) \land \text{Low} \le \min(O,C)$ | Full Panel | **$100.0\%$ rows pass** | BLOCKER | Scrub corrupted rows via Bhavcopy. |
| **GATE-4** | Corporate Action Jumps | $|\text{Daily\_Return}| > 35\%$ without macro catalyst | Per Stock | **$== 0$ unadjusted split jumps** | BLOCKER | Re-apply split/bonus multipliers. |
| **GATE-5** | Macro Alignment | $\text{Count}(\text{Date with NaN in NIFTY/VIX})$ | Date Index | **$== 0$ unhandled macro gaps** | BLOCKER | Align against master NSE calendar. |
| **GATE-6** | Embargo Verification | $\text{DateOverlap}(\text{Train Target Window}, \text{Val})$ | Split Boundary| **$== 0$ overlapping sessions** | BLOCKER | Enforce 5-trading-session purge. |
| **GATE-7** | Target Distribution Health | Class frequencies in Train, Val, Test | Per Target | **Minority class $\ge 20\%$ [PROPOSED]** | WARNING | Audit class imbalance and re-tune $\tau$. |

---

## 13. Risks and Limitations

1. **Survivorship Bias in Static Cohort:** Using 10 long-term surviving large caps estimates predictability conditional on survival, ignoring historical distressed delistings.
2. **Yahoo Finance API Fragility:** Ingestion scripts may encounter IP rate-limiting (HTTP 429). The batch fetcher must enforce exponential backoff.
3. **Macro Context Coverage:** India VIX data availability on Yahoo Finance occasionally contains isolated nulls on truncated half-day or special Saturday sessions.
4. **Structural Capital Discontinuities:** Mergers (e.g., HDFC Ltd into HDFC Bank in 2023) alter market cap and share floats, which standard split adjustments do not completely normalize.

---

## 14. Decisions Requiring User Approval

The following specific parameters require formal confirmation before proceeding to data acquisition:
1. **Approval of Proposed 10-Stock Cohort:** Confirm `RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `TATAMOTORS.NS`, `SUNPHARMA.NS`, and `LT.NS`.
2. **Approval of the 10-Year Observation Window:** Confirm `2014-01-01` to `2023-12-31`.
3. **Approval of the 98.5% Per-Stock Completeness Threshold:** Confirm Gate-1 threshold.
4. **Approval of the 5-Trading-Session Purge/Embargo Window:** Confirm Gate-6 split architecture.

---

## 15. Final Go/No-Go Recommendation for Data Acquisition

### Formal Recommendation: **CONDITIONAL GO**

The dataset specification is now technically complete, mathematically leak-free, and engineering-ready.
- **Condition for Execution:** Data acquisition may begin once the user signs off on the four open approval items in Section 14.
- **Pipeline Implementation Safeguards:** Ingestion will run strictly as an offline batch extraction script, followed immediately by automated execution of the 7 Quality Gates before any machine learning code is initialized.
