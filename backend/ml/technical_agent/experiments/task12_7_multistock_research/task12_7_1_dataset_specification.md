# Task 12.7.1 — Multi-Stock Dataset Specification & Integrity Plan

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Document Type:** Formal Technical Specification & Integrity Protocol  
**Status:** Specification & Planning Only (No Data Downloaded; No Models Trained)

---

## 1. Executive Summary

This specification establishes the quantitative and engineering blueprint for constructing the **Technical Agent Multi-Stock Panel Dataset**. Following the Task 12.7 feasibility study, which demonstrated the mathematical and statistical hazards of single-stock modeling, this document resolves all open ambiguities regarding:
- Stock universe selection and survivorship bias controls.
- Primary and fallback data source protocols.
- Corporate action adjustments (splits, bonuses, dividends).
- Panel dataset schema and leak-free feature/target engineering.
- Mathematical target definitions and class boundary rules.
- Missing data policies and validation assertions.
- Chronological, date-based train/validation/test splitting with mandatory 5-session purging.
- Objective **Stop/Go Criteria** governing whether downloaded data may proceed to model training.

> [!IMPORTANT]
> **Strict Non-Execution Rule:** This document is purely an engineering and scientific specification. In strict adherence to experimental controls, **zero market data has been downloaded, zero models have been trained, and zero production application code has been modified.**

---

## 2. Dataset Scope Specification

### 2.1 Initial Dataset Scale
- **Number of Equities:** Exactly **10 stocks** in the initial cohort.
- **Rationale:** 10 equities provide adequate cross-sector economic representation while generating ~25,000 panel observations over a decade (a 10-fold increase over the Reliance baseline). This scale is sufficiently compact to permit manual auditing of every corporate action, split, and date gap before scaling to larger universes (NIFTY 50 or NIFTY 100).

### 2.2 Observation Period
- **Proposed Calendar Window:** **2014-01-01 to 2023-12-31** (10 full calendar years, approximately 2,470 trading sessions per equity).
- **Macroeconomic Cycle Representation:**
  - *2014–2017:* Post-election cyclical bull market and structural reform period.
  - *2018–2019:* NBFC liquidity crisis, midcap correction, and corporate tax cuts.
  - *2020:* COVID-19 liquidity shock, extreme volatility spike, and historic monetary easing.
  - *2021–2023:* High-inflation post-pandemic recovery, global interest rate hikes, and capital expenditure boom.

### 2.3 Core Data Ingestion Requirements
- **Frequency:** Daily session frequency (1 Day bar interval).
- **Required Fields:** `Date`, `Symbol`, `Open`, `High`, `Low`, `Close`, `Adj_Close`, `Volume`.
- **Market Context Streams:**
  - **NIFTY 50 Index (`^NSEI`):** Benchmark equity market return and trend context.
  - **India VIX (`^INDIAVIX`):** Benchmark market volatility and fear gauge context.
- **Minimum Completeness Ceiling:** Each constituent equity must have valid trading data for at least **98.5%** of official NSE trading sessions across the 10-year window.

---

## 3. Stock Universe Selection Policy

### 3.1 Quantitative Selection Criteria
To eliminate convenience sampling, constituent stocks must satisfy four mandatory rules:
1. **Liquidity / ADV Hurdle:** Top quartile of Average Daily Traded Value (ADTV > ₹150 Crore/day) on the National Stock Exchange (NSE) over the observation window to ensure low bid-ask friction and tight clearing prices.
2. **Sector Representation Limits:** Strict ceiling of **maximum 2 stocks per sector** across at least **6 distinct sectors** (GICS/NSE industry classification).
3. **Continuous Listing Continuity:** Active, continuous trading on the NSE since prior to January 1, 2014, with zero extended trading suspensions (> 5 consecutive sessions).
4. **Structural Capital Stationarity:** Absence of catastrophic debt restructuring, insolvency proceedings (NCLT), or complex demergers that distort historical price continuity beyond standard split multipliers.

### 3.2 Survivorship Bias Protocol & Limitations
- **Academic Distinction:**
  - *Point-in-Time Cohort:* Selecting the 10 largest NIFTY constituents as of January 1, 2014. (Captures companies that subsequently struggled or were demoted).
  - *Static Surviving Cohort:* Selecting 10 prominent liquid companies that remained continuous market leaders from 2014 to 2024.
- **Formal Policy for Task 12.8:** The initial panel will utilize a **documented, static surviving cohort** spanning 8 diverse sectors. The survivor selection bias is explicitly acknowledged: it estimates model predictive performance conditional on large-cap firm survival. Future extensions (Phase C) will evaluate a point-in-time constituent matrix.

### 3.3 Provisional 10-Stock Cohort

| Ticker Symbol | Company Name | Sector Classification | ADV Tier | Verification Requirement Prior to Approval |
| :--- | :--- | :--- | :--- | :--- |
| `RELIANCE.NS` | Reliance Industries Ltd | Energy / Petrochemicals / Telecom | Mega-cap | Audit bonus issues (2017) and demerger of Jio Financial (2023). |
| `TCS.NS` | Tata Consultancy Services | Information Technology | Mega-cap | Audit buybacks and bonus history. |
| `HDFCBANK.NS` | HDFC Bank Ltd | Financial Services (Banking) | Mega-cap | Audit merger with HDFC Ltd (July 2023) share-count impact. |
| `ICICIBANK.NS` | ICICI Bank Ltd | Financial Services (Banking) | Mega-cap | Verify stock split (1:5 in 2014) price adjustment continuity. |
| `INFY.NS` | Infosys Ltd | Information Technology | Mega-cap | Audit bonus issues (2014, 2015, 2018). |
| `HINDUNILVR.NS`| Hindustan Unilever Ltd | Consumer Staples (FMCG) | Large-cap | Audit merger with GSK Consumer Healthcare (2020). |
| `ITC.NS` | ITC Ltd | Consumer Staples / Conglomerate | Large-cap | Audit bonus issue (2016) and Hotels demerger process. |
| `TATAMOTORS.NS`| Tata Motors Ltd | Automobile Manufacturing | Large-cap | Audit differential voting rights (DVR) and commercial turnaround. |
| `SUNPHARMA.NS` | Sun Pharmaceutical Ind. | Healthcare / Pharmaceuticals | Large-cap | Audit Ranbaxy acquisition integration (2014–2015). |
| `LT.NS` | Larsen & Toubro Ltd | Construction & Heavy Engineering | Large-cap | Audit capital restructuring and special dividend history. |

---

## 4. Data Source Specification & Acquisition Policy

### 4.1 Tiered Source Architecture
1. **Primary Source:** **Yahoo Finance (`yfinance`)**
   - *Scope:* Downloads daily OHLCV, `Adj Close`, `^NSEI`, and `^INDIAVIX`.
   - *Technical Justification:* Directly integrates with existing backend services (`backend/app/services/yahoo_finance.py`). Supports `.NS` ticker suffixes and automated split adjustments.
   - *Identified Risks:* Unofficial web API, rate limiting (HTTP 429), schema changes by Yahoo.
2. **Secondary / Validation Source:** **National Stock Exchange (NSE) Official Bhavcopy Archives**
   - *Scope:* Official exchange end-of-day master files published by NSE India.
   - *Role:* Ground truth benchmark used to cross-verify trading volume, deliverable quantity, and exact split/bonus ex-dates.

### 4.2 Ingestion & Rate-Limiting Controls
- Data ingestion must be executed as an offline, deterministic batch script (never live runtime querying inside training loops).
- Minimum request sleep interval: **1.5 seconds per ticker** with exponential backoff on HTTP 429/500 errors.
- Every downloaded time series must be serialized to an immutable raw cache directory (`data/raw/multistock/`) before feature processing.

---

## 5. Price Adjustment & Corporate Action Policy

Mixing adjusted and unadjusted prices without strict mathematical protocols destroys indicator validity.

### 5.1 Mandatory Adjustment Rules
1. **Technical Indicators & Return Calculation:**
   - Must use **Adjusted Prices** (`Adj_Close`).
   - *Rationale:* Stock splits (e.g., ICICI Bank 1:5 split in 2014) or bonus issues (e.g., Reliance 1:1 bonus in 2017) drop nominal share prices by 50% to 80% overnight. If unadjusted prices are used, moving averages, Bollinger Bands, and forward returns register catastrophic synthetic crashes.
2. **Adjustment Factor Application:**
   $$\text{Adj\_Ratio}_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$$
   $$\text{Adj\_Open}_t = \text{Open}_t \times \text{Adj\_Ratio}_t$$
   $$\text{Adj\_High}_t = \text{High}_t \times \text{Adj\_Ratio}_t$$
   $$\text{Adj\_Low}_t = \text{Low}_t \times \text{Adj\_Ratio}_t$$
   This ensures intra-session spreads ($\text{High} - \text{Low}$) and intraday returns are proportional and non-distorted.
3. **Volume Adjustment Policy:**
   - Raw volume must be converted to **Adjusted Volume** to maintain stationary turnover:
   $$\text{Adj\_Volume}_t = \text{Volume}_t \times \frac{1}{\text{Adj\_Ratio}_t}$$
   *Proof:* $\text{Adj\_Close}_t \times \text{Adj\_Volume}_t = \text{Close}_t \times \text{Volume}_t = \text{Total Turnover (INR)}$.
4. **Cash Dividends:**
   - Regular operational dividends are retained in the cash price series. Only capital-structure events (splits, bonus issues, capital reductions) alter the underlying bar basis.

---

## 6. Proposed Panel Dataset Schema

The panel dataset will be structured as a tidy relational table where each row is uniquely identified by `(Date, Symbol)`.

```
========================================================================================================================
FIELD NAME               DATA TYPE          CATEGORY         DESCRIPTION
========================================================================================================================
Date                     datetime64[ns]     Temporal Key     Trading session date (YYYY-MM-DD).
Symbol                   category           Entity Key       Standardized NSE ticker identifier (e.g. 'TCS.NS').
Open                     float64            Raw Price        Raw session opening price (INR).
High                     float64            Raw Price        Raw session high price (INR).
Low                      float64            Raw Price        Raw session low price (INR).
Close                    float64            Raw Price        Raw unadjusted session close (INR).
Adj_Close                float64            Adjusted Price   Corporate action adjusted closing price (INR).
Volume                   float64            Raw Volume       Number of shares traded during session.
Adj_Volume               float64            Adjusted Volume  Volume adjusted by corporate action split factor.
------------------------------------------------------------------------------------------------------------------------
-- STOCK-SPECIFIC TECHNICAL FEATURES (Calculated strictly per-symbol via groupby) --
Daily_Return             float64            Return           1-day return: (Adj_Close[t] - Adj_Close[t-1]) / Adj_Close[t-1]
Close_MA5_Ratio          float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 5)[t]
Close_MA10_Ratio         float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 10)[t]
Close_MA20_Ratio         float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 20)[t]
Close_SMA50_Ratio        float64            Trend Ratio      Adj_Close[t] / SMA(Adj_Close, 50)[t]
RSI_14                   float64            Momentum         14-period Relative Strength Index (Wilder's Smoothing)
MACD                     float64            Momentum         EMA(Adj_Close, 12) - EMA(Adj_Close, 26)
MACD_Signal              float64            Momentum         EMA(MACD, 9)
MACD_Hist                float64            Momentum         MACD - MACD_Signal
BB_Width                 float64            Volatility       (BB_Upper - BB_Lower) / BB_Middle (20 periods, 2 std)
BB_PctB                  float64            Volatility       (Adj_Close - BB_Lower) / (BB_Upper - BB_Lower + 1e-9)
Volatility_5             float64            Volatility       5-day rolling standard deviation of Daily_Return
Volatility_20            float64            Volatility       20-day rolling standard deviation of Daily_Return
ATR_14_Ratio             float64            Volatility       Wilder's 14-period ATR divided by Adj_Close[t]
Price_Range              float64            Intraday Spread  (Adj_High[t] - Adj_Low[t]) / Adj_Close[t]
Intraday_Return          float64            Intraday Trend   (Adj_Close[t] - Adj_Open[t]) / Adj_Open[t]
Volume_Change            float64            Volume Momentum  (Volume[t] - Volume[t-1]) / (Volume[t-1] + 1)
Volume_MA20_Ratio        float64            Volume Trend     Volume[t] / SMA(Volume, 20)[t]
------------------------------------------------------------------------------------------------------------------------
-- MACRO & MARKET CONTEXT FEATURES (Broadcasted by Date across all symbols) --
NIFTY_Return             float64            Market Return    Daily percentage change of NIFTY 50 (^NSEI)
NIFTY_SMA50_Ratio        float64            Market Trend     NIFTY Close / NIFTY SMA(50)
NIFTY_RSI14              float64            Market Momentum  14-day RSI of NIFTY 50 index
India_VIX_Level          float64            Volatility Level Closing value of India VIX (^INDIAVIX)
India_VIX_Change         float64            Volatility Shock Daily percentage change of India VIX
Stock_Relative_Return    float64            Relative Alpha   Daily_Return[t] - NIFTY_Return[t]
------------------------------------------------------------------------------------------------------------------------
-- PREDICTION TARGETS (Constructed strictly forward-looking; excluded from feature tensors) --
Forward_Return_1D        float64            Target Basis     (Adj_Close[t+1] - Adj_Close[t]) / Adj_Close[t]
Target_1D                int8               Binary Target    1 if Forward_Return_1D > 0 else 0
Forward_Return_5D        float64            Target Basis     (Adj_Close[t+5] - Adj_Close[t]) / Adj_Close[t]
Target_5D                int8               Binary Target    1 if Forward_Return_5D > 0 else 0
Threshold_5D             float64            Dynamic Barrier  0.5 * ATR_14[t] / Adj_Close[t]
Target_3Class_Num        int8               3-Class Target   +1 if Ret > +Thr, -1 if Ret < -Thr, else 0
========================================================================================================================
```

---

## 7. Mathematical Feature Specifications

Every technical feature is calculated strictly using data up to and including session $t$.

| Feature Name | Exact Mathematical Formula | Lookback Window | Required Inputs | Warm-up Rows Dropped |
| :--- | :--- | :--- | :--- | :--- |
| `Daily_Return` | $\frac{P_t - P_{t-1}}{P_{t-1}}$ | 1 session | `Adj_Close` | 1 |
| `Close_MA_k_Ratio` | $\frac{P_t}{\frac{1}{k}\sum_{i=0}^{k-1} P_{t-i}}$ | $k \in \{5, 10, 20, 50\}$ | `Adj_Close` | 50 (max $k$) |
| `RSI_14` | $100 - \frac{100}{1 + RS_t}$, where $RS = \frac{\text{EMA}_{14}(\text{Gain})}{\text{EMA}_{14}(\text{Loss})}$ | 14 sessions | `Adj_Close` | 14 |
| `MACD` | $\text{EMA}_{12}(P) - \text{EMA}_{26}(P)$ | 26 sessions | `Adj_Close` | 26 |
| `MACD_Signal` | $\text{EMA}_9(\text{MACD})$ | 9 sessions | `MACD` | 34 ($26 + 8$) |
| `Volatility_20` | $\sqrt{\frac{1}{19}\sum_{i=0}^{19} (r_{t-i} - \bar{r})^2}$ | 20 sessions | `Daily_Return` | 20 |
| `ATR_14_Ratio` | $\frac{\text{EMA}_{14}(\max(H-L, \|H-C_{t-1}\|, \|L-C_{t-1}\|))}{P_t}$ | 14 sessions | `High`, `Low`, `Close`, `Adj_Close` | 14 |
| `Volume_MA20_Ratio`| $\frac{V_t}{\frac{1}{20}\sum_{i=0}^{19} V_{t-i}}$ | 20 sessions | `Volume` | 20 |

---

## 8. Target Specifications

### 8.1 Mathematical Formulations
1. **Target 1: One-Day Binary Direction (`Target_1D`)**
   $$R_{1D, t} = \frac{P_{t+1} - P_t}{P_t}$$
   $$\text{Target\_1D}_t = \begin{cases} 1 & \text{if } R_{1D, t} > 0 \\ 0 & \text{if } R_{1D, t} \le 0 \end{cases}$$
   - *Final Rows Removed:* Exactly **1 final row per symbol** (at end of series).
   - *Label Realization Date:* Close of trading day $t+1$.

2. **Target 2: Five-Day Binary Direction (`Target_5D`)**
   $$R_{5D, t} = \frac{P_{t+5} - P_t}{P_t}$$
   $$\text{Target\_5D}_t = \begin{cases} 1 & \text{if } R_{5D, t} > 0 \\ 0 & \text{if } R_{5D, t} \le 0 \end{cases}$$
   - *Final Rows Removed:* Exactly **5 final rows per symbol**.
   - *Label Realization Date:* Close of trading day $t+5$.

3. **Target 3: Volatility-Adjusted Three-Class (`Target_3Class_Num`)**
   $$\tau_t = 0.5 \times \frac{ATR_{14}[t]}{P_t}$$
   $$\text{Target\_3Class\_Num}_t = \begin{cases} +1 \text{ (UP)} & \text{if } R_{5D, t} > +\tau_t \\ 0 \text{ (NEUTRAL)} & \text{if } -\tau_t \le R_{5D, t} \le +\tau_t \\ -1 \text{ (DOWN)} & \text{if } R_{5D, t} < -\tau_t \end{cases}$$
   - *Class Boundary Rule:* Exact zero returns and flat price action collapse into Class 0 (Neutral).
   - *Final Rows Removed:* Exactly **5 final rows per symbol**.
   - *Initial Warm-up Rows Removed:* Exactly **14 initial rows** (for $ATR_{14}$ stabilization).

### 8.2 Recommended Target Retention for Initial Multi-Stock Experiment
- **Recommendation:** Retain **Target_5D (Binary)** and **Target_3Class_Num (Three-Class)**.
- **Scientific Justification:** Retaining the 5-day horizon provides a direct, leak-free comparison to the Task 12.6 single-stock baseline. It directly answers whether expanding from 1 stock to 10 stocks resolves the model breakdown observed during the 2020 regime shift.

---

## 9. Missing Data & Quality Assurance Policy

| Anomaly Type | Detection Assertion | Mandatory Remediation Protocol |
| :--- | :--- | :--- |
| **Missing Trading Days** | Date present in NIFTY 50 calendar but missing for stock $S$. | **Do NOT forward-fill prices.** If missingness is $\le 3$ isolated days (e.g. temporary suspension), drop that symbol's rows on that date. If $> 10$ days, discard stock. |
| **Zero Trading Volume** | $\text{Volume}_t = 0$ on valid market day. | Indicates trading halt or circuit lock. Flag row; do NOT treat as zero return. Exclude from training samples. |
| **Invalid OHLC Topology** | $\text{High} < \max(\text{Open}, \text{Close})$ or $\text{Low} > \min(\text{Open}, \text{Close})$. | Reject record as corrupted. Re-fetch from secondary source (Bhavcopy). |
| **Duplicate Records** | $\text{Count}(\text{Date}, \text{Symbol}) > 1$. | Fatal schema violation. Script must assert `df.duplicated(subset=['Date', 'Symbol']).sum() == 0`. |
| **Missing Market Context** | $\text{NaN}$ in NIFTY 50 or India VIX on valid stock date. | Impute only if market holiday misalignment (e.g., special Saturday trading); otherwise flag and audit. |

---

## 10. Leakage-Safe Dataset Splitting & Embargo Protocol

### 10.1 Absolute Prohibition of Random Splitting
- Random splitting (e.g. `train_test_split(shuffle=True)`) randomly assigns different stocks from the **same calendar date** $D$ to both Train and Test.
- Because Indian equities share cross-sectional market beta on date $D$ (e.g. Union Budget day, COVID announcements), the training set would observe the market return of date $D$ from Reliance, leaking the exact market direction for TCS in the test set!
- **Strict Mandate:** **Partitioning must be strictly DATE-BASED.** All 10 stocks on date $D$ must reside in the identical partition.

### 10.2 Five-Session Purged Partitioning Architecture
Given $N_{\text{dates}}$ total calendar trading dates:
- **Chronological Split Proportions:** 70% Train, 15% Validation, 15% Test.
- **Purge Buffer 1 (Train-to-Val Embargo):**
  - Drop the final **5 trading dates** of the training partition.
  - *Mathematical Guarantee:* The last retained training sample on date $T_{\text{train\_end}} - 5$ realizes its forward return on date $T_{\text{train\_end}}$. Validation starts on date $T_{\text{train\_end}} + 1$. Zero forward-looking leakage.
- **Purge Buffer 2 (Val-to-Test Embargo):**
  - Drop the final **5 trading dates** of the validation partition.
  - *Mathematical Guarantee:* The last retained validation sample realizes its forward return before the test set begins.
- **Scaler Isolation:** Feature scalers (`StandardScaler`) must be fit strictly on the Purged Training Partition and applied out-of-sample to Validation and Test.

---

## 11. Objective Stop/Go Quality Criteria

Before any machine learning training script is permitted to execute on the multi-stock dataset, the dataset must pass the following quantitative assertions:

| Check # | Verification Gate | Proposed Acceptance Threshold | Consequence of Failure |
| :--- | :--- | :--- | :--- |
| **Gate 1** | Cross-Stock Completeness | $\ge 98.5\%$ valid dates present across all 10 symbols | **STOP:** Replace non-compliant ticker. |
| **Gate 2** | Primary Key Uniqueness | Zero duplicates on `(Date, Symbol)` | **STOP:** Resolve ETL duplication. |
| **Gate 3** | OHLC Logical Validity | 100% of rows pass $\text{High} \ge \text{Low} \ge 0$ | **STOP:** Scrub corrupted price feeds. |
| **Gate 4** | Corporate Action Jump Check | Zero unadjusted overnight returns $> \pm 35\%$ without major macro catalyst | **STOP:** Re-apply split/bonus adjustments. |
| **Gate 5** | Macro Synchronicity | 100% of stock dates have matching NIFTY 50 and India VIX | **STOP:** Synchronize calendar dates. |
| **Gate 6** | Purge Embargo Separation | Exactly 5 trading dates dropped between Train/Val and Val/Test | **STOP:** Rebuild split indices. |

---

## 12. Open Decisions Requiring Approval

Prior to launching data acquisition in subsequent tasks, user sign-off is required on:
1. **Approval of the 10-Stock Provisional Cohort:** Confirm the proposed 10 tickers (`RELIANCE.NS`, `TCS.NS`, `HDFCBANK.NS`, `ICICIBANK.NS`, `INFY.NS`, `HINDUNILVR.NS`, `ITC.NS`, `TATAMOTORS.NS`, `SUNPHARMA.NS`, `LT.NS`).
2. **Approval of the 10-Year Observation Window:** Confirm `2014-01-01` to `2023-12-31`.
3. **Approval of Target Strategy:** Confirm evaluating both **Target_5D** and **Target_3Class_Num** using the Purged Walk-Forward methodology.
