# Task 12.7 — Multi-Stock Technical ML Dataset Feasibility Research

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Phase:** Technical Analysis Agent — Dataset Expansion Feasibility Study  
**Status:** Complete (Research & Planning Only; No Models Trained; No Data Downloaded)

---

## 1. Executive Summary

Following Tasks 12 through 12.6.1, empirical findings confirmed that training technical machine learning models exclusively on a single equity time series (**Reliance Industries**, 2010–2020) imposes severe structural constraints:
- Predictive accuracy hovers near random-walk baselines (47%–51% for 1-day horizons; 43%–45% for 5-day out-of-sample test horizons).
- Single-stock models overfit idiosyncratic corporate events (such as Reliance's Jio Platforms capital raising in 2020) and conflate broad market macroeconomic trends with stock-specific technical patterns.
- A single stock provides only ~2,500 daily trading sessions over a decade, severely limiting statistical degrees of freedom for high-capacity machine learning algorithms (Random Forests, Gradient Boosting, Deep Networks).

**Objective of Task 12.7:** Conduct a formal research-only feasibility assessment for constructing a **multi-stock Indian equity panel dataset** comprising approximately 10 liquid stocks across diverse sectors, augmented with **NIFTY 50** market context and **India VIX** volatility context.

---

## 2. Research Question 1 — Dataset Design & Cross-Stock Diversity Rationale

### 2.1 The Critical Flaws of Single-Stock Historical Modeling
1. **Idiosyncratic Confounding:** When a model is trained exclusively on Reliance, an indicator like "RSI > 70" is exposed only to how Reliance responded to overbought conditions. If Reliance experienced multi-month structural rallies driven by non-technical factors (e.g., telecom tariff hikes, multi-billion-dollar foreign investments in 2020), the model learns that "overbought momentum continues indefinitely" or, conversely, over-weights mean-reversion pullbacks that were unique to energy sector cycles in 2012–2015.
2. **Sample Size & Overfitting:** Ten years of daily trading data yields approximately 2,500 sessions. Once warm-up periods and train/validation/test splits are applied, training sets contain fewer than 1,800 rows. This small sample size severely limits model capacity, forcing aggressive regularization and preventing models from learning subtle multi-variable interactions.
3. **Absence of Cross-Sectional Information:** Technical indicators are relative. An RSI of 65 on Reliance when the broader market is collapsing (relative strength) conveys vastly different predictive information than an RSI of 65 when the entire market is euphoria-driven. A single-stock dataset has zero cross-sectional visibility.

### 2.2 Why Cross-Stock Diversity Radically Improves Research Validity
- **Statistical Power Expansion:** Expanding from 1 stock to 10 stocks over a 10-year period ($2014–2024$) expands the dataset from ~2,500 rows to **~25,000 panel observations**.
- **Generalization Across Regimes & Microstructures:** Different sectors exhibit fundamentally different volatility and cyclicality profiles:
  - *Information Technology (e.g., TCS, Infosys):* Export-driven, influenced by USD/INR exchange rates and US enterprise IT spend.
  - *Banking & Financials (e.g., HDFC Bank, ICICI Bank):* Domestic credit cycles, RBI monetary policy, and interest rate yield curves.
  - *Fast-Moving Consumer Goods (e.g., Hindustan Unilever, ITC):* Low-beta defensive assets with steady cash flows and high dividend payout ratios.
  - *Automotive & Manufacturing (e.g., Tata Motors, Maruti):* Discretionary consumer demand, raw material input prices (steel/rubber), and supply chain cycles.
- **Validating Indicator Universality:** If a technical feature (e.g., `Close_MA20_Ratio` or `ATR_14_Ratio`) possesses genuine predictive power, it must demonstrate predictive validity across multiple corporate cultures, balance sheets, and sector dynamics—not merely within one Mumbai-headquartered conglomerate.

### 2.3 Macro Market & Volatility Context
To prevent models from treating each stock as an isolated island, the dataset design incorporates two macro context streams:
1. **NIFTY 50 Benchmark (`^NSEI`):**
   - Serves as the market-wide beta anchor.
   - Enables calculation of **Relative Strength** ($\text{Return}_{\text{Stock}} - \text{Return}_{\text{NIFTY}}$) and **Beta-Adjusted Residual Returns**.
2. **India VIX (`^INDIAVIX`):**
   - The premier measure of near-term market volatility derived from NIFTY option bid-ask quotes.
   - Provides an objective **Market Regime Feature** (e.g., Regime 1: Low Volatility / Bull Consolidation when VIX < 14; Regime 2: Elevated Risk / Choppy when VIX 14–20; Regime 3: Crisis / Liquidity Shock when VIX > 20).

---

## 3. Research Question 2 — Stock Selection Methodology

Selecting constituent equities by convenience, popularity, or recent market capitalization introduces severe biases. A scientifically defensible selection methodology must follow quantitative, rules-based criteria.

### 3.1 Selection Principles & Filtering Criteria
1. **Liquidity & Average Daily Turnover (ADV):**
   - Stocks must rank in the top quartile of Average Daily Trading Turnover on the National Stock Exchange (NSE) throughout the observation window.
   - *Rationale:* Ensures tight bid-ask spreads, continuous price discovery, and minimal slippage, ensuring that historical prices reflect genuine clearing equilibria rather than illiquid gaps.
2. **Sector Representation & Industrial Diversity:**
   - Maximum of 2 stocks per major sector (per GICS / NSE classification).
   - *Rationale:* Prevents a single sector (e.g., Financials, which represents ~35% of NIFTY 50) from dominating the panel sample.
3. **Data Continuity & Uninterrupted Trading History:**
   - Continuous listing on the NSE across the entire observation window (e.g., 2014-01-01 to 2024-12-31).
   - Zero prolonged trading suspensions or regulatory halts.
4. **Corporate Restructuring Stability:**
   - Avoidance of companies undergoing massive structural demergers, spin-offs, or amalgamations that create non-stationary price discontinuities that cannot be cleanly resolved via standard ratio adjustments.

### 3.2 Survivorship Bias Audit & Mitigation Strategies
- **The Hazard of Retrospective Index Selection:** If one selects the *current (2026)* constituents of the NIFTY 50 to study the 2014–2024 historical period, one introduces **survivorship bias**. Companies that performed exceptionally well over that decade (e.g., Titan, Bajaj Finance) were promoted into the index, while companies that suffered distress, bankruptcy, or massive capital destruction (e.g., Yes Bank, Reliance Communications, Dewan Housing, Suzlon) were dropped.
- **Mitigation Protocols for Academic Rigor:**
  1. *Historical Cohort Selection:* Select stocks based on their index membership and market capitalization as of the **start date of the observation window** (e.g., January 2014 NIFTY 50 constituents), rather than today's list.
  2. *Point-in-Time Accounting:* Acknowledge whether the sample reflects a survivorship-controlled cohort. If a static surviving cohort is used for baseline modeling, this limitation must be explicitly documented and bounded.

### 3.3 Corporate Actions & Price Adjustments
- Indian equities frequently engage in **stock splits** (e.g., 1:2, 1:5, 1:10), **bonus issues** (e.g., 1:1, 1:2 free bonus shares), and **large dividend payouts**.
- If raw closing prices are used, an unadjusted 1:1 bonus issue will create a synthetic -50% price crash overnight, completely corrupting moving averages, RSI, and forward returns.
- **Mandate:** The dataset must utilize **Split- and Bonus-Adjusted Close** for technical calculations, while preserving raw volume with compensatory split multipliers to maintain turnover stationarity.

### 3.4 Provisional 10-Stock Research Universe
The following provisional list illustrates the proposed multi-stock framework across 8 distinct economic sectors:

| Symbol | Company Name | Sector (NSE / GICS) | ADV / Liquidity Tier | Historical Continuity |
| :--- | :--- | :--- | :--- | :--- |
| `RELIANCE.NS` | Reliance Industries Ltd | Energy / Petrochem / Telecom | Tier 1 (Mega-cap) | Listed full decade |
| `TCS.NS` | Tata Consultancy Services | Information Technology | Tier 1 (Mega-cap) | Listed full decade |
| `HDFCBANK.NS` | HDFC Bank Ltd | Financial Services (Banking) | Tier 1 (Mega-cap) | Listed full decade |
| `ICICIBANK.NS` | ICICI Bank Ltd | Financial Services (Banking) | Tier 1 (Mega-cap) | Listed full decade |
| `INFY.NS` | Infosys Ltd | Information Technology | Tier 1 (Mega-cap) | Listed full decade |
| `HINDUNILVR.NS`| Hindustan Unilever Ltd | FMCG (Consumer Staples) | Tier 1 (Large-cap) | Listed full decade |
| `ITC.NS` | ITC Ltd | FMCG / Cigarettes / Agri | Tier 1 (Large-cap) | Listed full decade |
| `TATAMOTORS.NS`| Tata Motors Ltd | Automobile / Commercial | Tier 1 (Large-cap) | Listed full decade |
| `SUNPHARMA.NS` | Sun Pharmaceutical Ind. | Healthcare / Pharma | Tier 1 (Large-cap) | Listed full decade |
| `LT.NS` | Larsen & Toubro Ltd | Construction & Engineering | Tier 1 (Large-cap) | Listed full decade |

> [!WARNING]
> **PROVISIONAL STATUS & LIMITATIONS:** This 10-stock list is strictly illustrative and provisional. It carries survivorship bias (all 10 firms successfully navigated 2014–2024 without insolvency). In production data engineering, a point-in-time constituent list from the baseline start year must be formally audited.

---

## 4. Research Question 3 — Data Source Feasibility Audit

We evaluated four potential historical data sources for Indian equities without executing unauthorized scraping or downloads:

| Source | Coverage of NSE (.NS) | Historical Depth | Corporate Actions & Adj. Close | Rate Limits & Scraping Fragility | Research & Academic Suitability |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Yahoo Finance (`yfinance`)** | High (Covers all major NSE `.NS` tickers, `^NSEI`, `^INDIAVIX`) | > 15–20 years daily | Provides `Close` and `Adj Close` with auto-adjust options. | Unofficial API; subject to Yahoo IP rate limits, cookie handshakes, and schema shifts. | Good for initial prototyping and open research; not suitable for commercial low-latency production. |
| **NSE Official Archives (Bhavcopy)** | 100% Comprehensive (Official exchange record) | Daily archive available from 1994 to present | Raw OHLC and deliverable volume; adjustments require manual corporate action parsing. | High overhead; requires downloading daily compressed CSVs and reconstructing time series. | **Gold standard for academic research; zero third-party interpolation or synthetic gaps.** |
| **Alpha Vantage / FMP / Twelve Data** | Moderate to High (Varies by tier; Indian equities require paid tier) | ~10–20 years daily | Full split and dividend adjustment available via structured JSON REST endpoints. | Strict API quotas (e.g. 5–25 calls/min on free tiers; higher on paid tiers). | Strong for automated pipelines; high reliability, but incurs operational cost. |
| **Curated Open Repositories (Kaggle/Zenodo)** | High for specific historical snapshots | Static (e.g., 2000–2021) | Often pre-cleaned; adjustments vary depending on author methodology. | Zero rate limits (static download). | Excellent for benchmark replication, but outdated and unable to support rolling live agent updates. |

### Source Recommendation for Technical Agent Phase B:
- **Phase 1 Pipeline Ingestion:** Use `yfinance` to draft the multi-stock pipeline schema (given existing `backend/app/services/yahoo_finance.py` integration).
- **Production Ground Truth Verification:** Validate price discontinuities, bonus adjustments, and deliverable volumes against official NSE Bhavcopy historical records.

---

## 5. Research Question 4 — Panel Dataset Schema & Technical Architecture

### 5.1 Tabular Schema Definition
The multi-stock dataset must be structured as a **tidy longitudinal panel dataset** where the compound primary key is `(Date, Symbol)`.

```
========================================================================================================================
COLUMN NAME            DATA TYPE         CATEGORY          DESCRIPTION & SOURCE
========================================================================================================================
Date                   datetime64[ns]    Temporal Key      Trading session calendar date (YYYY-MM-DD).
Symbol                 category / str    Entity Key        Standardized NSE ticker identifier (e.g. 'TCS.NS', 'HDFCBANK.NS').
Open                   float64           Raw Price         Session opening price (INR).
High                   float64           Raw Price         Session high price (INR).
Low                    float64           Raw Price         Session low price (INR).
Close                  float64           Raw Price         Session unadjusted closing price (INR).
Adj_Close              float64           Adjusted Price    Adjusted closing price accounting for splits, bonus & dividends.
Volume                 int64 / float64   Activity          Total number of shares traded during the session.
Turnover               float64           Activity          Total traded monetary value (INR).
Deliverable_Volume     float64           Microstructure    Volume marked for actual delivery (where available from NSE).
------------------------------------------------------------------------------------------------------------------------
-- STOCK-SPECIFIC TECHNICAL FEATURES (Calculated strictly per-symbol) --
Daily_Return           float64           Return            (Adj_Close[t] - Adj_Close[t-1]) / Adj_Close[t-1]
MA_5, MA_10, MA_20     float64           Trend             Rolling simple moving averages of Adj_Close.
Close_MA20_Ratio       float64           Stationary Trend  Adj_Close / MA_20.
RSI_14                 float64           Momentum          14-day Wilder Relative Strength Index.
MACD, MACD_Signal      float64           Momentum          12/26 EMA difference and 9-day signal line.
Volatility_20          float64           Volatility        20-day rolling standard deviation of Daily_Return.
ATR_14_Ratio           float64           Volatility        14-day Average True Range divided by Adj_Close.
------------------------------------------------------------------------------------------------------------------------
-- MACRO & MARKET CONTEXT FEATURES (Broadcasted synchronously across all symbols on Date t) --
NIFTY_Return           float64           Market Return     1-day forward or daily return of NIFTY 50 index (^NSEI).
NIFTY_SMA50_Ratio      float64           Market Trend      NIFTY Close divided by NIFTY 50-day SMA.
NIFTY_RSI14            float64           Market Momentum   14-day RSI of NIFTY 50 index.
India_VIX_Level        float64           Volatility Regime Closing level of India VIX (^INDIAVIX).
India_VIX_Change       float64           Volatility Shock  Daily percentage change in India VIX.
Stock_Relative_Return  float64           Relative Alpha    Stock Daily_Return minus NIFTY_Return.
------------------------------------------------------------------------------------------------------------------------
-- PREDICTION TARGETS (Constructed strictly forward-looking) --
Target_5D              int8 (0 or 1)     Binary Target     1 if (Adj_Close[t+5] - Adj_Close[t]) / Adj_Close[t] > 0, else 0.
Target_3Class_Num      int8 (-1, 0, 1)   3-Class Target    +1 if return > +tau_t, -1 if return < -tau_t, else 0.
========================================================================================================================
```

### 5.2 Technical Grouping & Isolation Protocols
In a panel dataset, naive sequential operations (e.g. `df['Adj_Close'].rolling(20).mean()` or `df['Adj_Close'].shift(1)`) cause catastrophic **cross-entity contamination**: the first row of *TCS* would observe the last row of *Reliance*!
To maintain absolute data integrity:
1. **Mandatory GroupBy Execution:**
   All lag operations, rolling windows, and feature engineering functions must execute strictly within partitioned groups:
   ```python
   # STRICT PANEL DISCIPLINE: Features computed strictly per-symbol
   df['Daily_Return'] = df.groupby('Symbol')['Adj_Close'].pct_change()
   df['MA_20'] = df.groupby('Symbol')['Adj_Close'].transform(lambda x: x.rolling(20).mean())
   df['RSI_14'] = df.groupby('Symbol')['Adj_Close'].transform(compute_rsi)
   df['Forward_Return_5D'] = df.groupby('Symbol')['Adj_Close'].transform(lambda x: (x.shift(-5) - x) / x)
   ```
2. **Synchronous Macro Merging:**
   Macro features (`NIFTY 50`, `India VIX`) must be indexed strictly on `Date` and left-joined into the panel dataset:
   ```python
   # Broadcast macro context strictly on calendar date
   panel_df = pd.merge(stock_panel_df, macro_df, on='Date', how='left')
   ```

### 5.3 Calendar Synchronization, Trading Holidays & Missing Dates
- Indian markets operate on an official holiday calendar published annually by the NSE (Diwali Laxmi Pujan Muhurat trading, Holi, Independence Day, etc.).
- Occasionally, a specific stock may be suspended or halted for a session while the rest of the market trades.
- **Protocol:**
  - Create a master market calendar based strictly on the trading days where the NIFTY 50 index traded.
  - Do NOT forward-fill missing price data for halted individual stocks; missing values must be audited and either excluded or handled using strictly backward-looking imputation with missingness indicators.
  - Muhurat trading sessions (1-hour evening Diwali trading with abnormal volume and pricing dynamics) should be explicitly audited or normalized to prevent volatility distortion.

---

## 6. Strategic Takeaways & Next Steps

1. **Research Feasibility Confirmed:**
   Expanding from a single-stock dataset to a 10-stock panel dataset is technically and statistically sound. It increases sample size tenfold, provides cross-sector robustness, and eliminates idiosyncratic reliance on single-firm corporate events.
2. **Readiness for Next Phase (Task 12.8):**
   When approved to proceed, the next task should implement a **data fetching and panel builder script** to collect historical data for the provisional universe, construct the multi-index schema with macro context, and verify non-leakage before any machine learning models are trained.
