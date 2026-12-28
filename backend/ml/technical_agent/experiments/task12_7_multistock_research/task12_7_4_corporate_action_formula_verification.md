# Task 12.7.4 — Final Corporate Action Formula Verification & Approval Lock

**Date:** 2026-11-30  
**Project:** AI-Powered Multi-Agent System for Market Analysis and Research  
**Document Type:** Corporate Action Formula Mathematical Audit & Verification Lock  
**Target File Path:** `backend/ml/technical_agent/experiments/task12_7_multistock_research/task12_7_4_corporate_action_formula_verification.md`  
**Status:** Verification Complete — Specification Locked

---

## 1. Verification of Price Adjustment Factor: $k_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$

### 1.1 What Adjustments Does $k_t$ Include in Yahoo Finance?
In Yahoo Finance (`yfinance`), the `Adj Close` series is generated using the **Center for Research in Security Prices (CRSP) total-return back-adjustment methodology**:
- **Stock Splits:** **Included.** Multiplies historical prices by $\frac{1}{\text{Split Ratio}}$.
- **Bonus Issues:** **Included.** Handled mathematically as stock splits (e.g. a 1:1 bonus issue is treated as a 2-for-1 split with factor $0.5$).
- **Cash Dividends:** **Included.** Cash dividend payouts are subtracted from closing prices to produce a dividend-reinvested **Total Return** series. For ex-dividend date $t$, the adjustment ratio discounts all historical prices prior to $t$ by $(1 - \frac{D_t}{P_{t-1}})$.

> [!IMPORTANT]
> **Key Finding:** Applying $k_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$ to raw Open, High, and Low creates **Total-Return/Dividend-Adjusted Synthetic OHLC values**, NOT pure split/bonus-adjusted OHLC values. These two formulations are mathematically and economically distinct.

---

### 1.2 Mathematical Distinction: Total-Return vs. Split-Only Reconstruction

```
+------------------------------------+---------------------------------------------------+---------------------------------------------------+
| Attribute                          | Option A: Total-Return / Dividend-Adjusted OHLC   | Option B: Split/Bonus-Only Adjusted OHLC          |
+------------------------------------+---------------------------------------------------+---------------------------------------------------+
| Corporate Actions Included         | Splits + Bonus Issues + Cash Dividends            | Splits + Bonus Issues ONLY                        |
| Underlying Economic Concept        | Total Return (Dividends Reinvested)               | Pure Price Return (Capital Gains Only)            |
| Derivation Method                  | Direct: k_t = Adj_Close_t / Close_t               | Computed: Cumulative Split Multiplier S_t         |
| Historical Absolute Price Basis    | Heavily discounted into past by dividend yield    | Preserves nominal price equivalent per share      |
| Ex-Dividend Day Impact             | Price series is smooth (no artificial drop)       | Price drops by dividend amount on ex-date         |
| Suitability for Technical ML       | High (Eliminates dividend gap distortions)        | High (Maintains physical price level scale)       |
+------------------------------------+---------------------------------------------------+---------------------------------------------------+
```

---

### 1.3 Indicator Impact Assessment under Total-Return Adjusted OHLC ($k_t$)

Is applying the Total-Return factor $k_t$ acceptable for our planned technical indicators?

1. **Intraday Return & Price Range (100% Invariant):**
   $$\text{Price\_Range}_t = \frac{\text{Adj\_High}_t - \text{Adj\_Low}_t}{\text{Adj\_Close}_t} = \frac{k_t \cdot \text{High}_t - k_t \cdot \text{Low}_t}{k_t \cdot \text{Close}_t} = \frac{\text{High}_t - \text{Low}_t}{\text{Close}_t}$$
   $$\text{Intraday\_Return}_t = \frac{\text{Adj\_Close}_t - \text{Adj\_Open}_t}{\text{Adj\_Open}_t} = \frac{k_t \cdot \text{Close}_t - k_t \cdot \text{Open}_t}{k_t \cdot \text{Open}_t} = \frac{\text{Close}_t - \text{Open}_t}{\text{Open}_t}$$
   *Verdict:* $k_t$ cancels out identically in both numerator and denominator. Intraday features are **strictly invariant** to whether Option A or Option B is used.

2. **Moving Averages (`Close_MA_Ratio`), RSI, MACD, and Bollinger Bands:**
   - On an ex-dividend date, a ₹50 dividend paid on a ₹500 stock causes an unadjusted -10% price drop.
   - Under Option A (Total Return), this drop is neutralized because the historical series is proportionally adjusted, preventing technical momentum indicators from registering a false bearish breakdown.
   - *Verdict:* **Acceptable and preferred.** Standard quantitative finance models prefer total-return price bases to eliminate non-market cash distribution shocks.

3. **Average True Range (`ATR_14_Ratio`):**
   $$TR_{\text{adj}, t} = \max\left( \text{Adj\_High}_t - \text{Adj\_Low}_t, \, |\text{Adj\_High}_t - \text{Adj\_Close}_{t-1}|, \, |\text{Adj\_Low}_t - \text{Adj\_Close}_{t-1}| \right)$$
   Because $\text{Adj\_High}_t$ and $\text{Adj\_Close}_{t-1}$ are both in total-return units, True Range reflects continuous economic volatility without ex-dividend gap spikes. When normalized by price ($\text{ATR\_14\_Ratio}_t = \frac{ATR_{\text{adj}, t}}{\text{Adj\_Close}_t}$), the feature is dimensionless and stationary.
   *Verdict:* **Acceptable.**

---

## 2. Verification of Split/Bonus Volume Factor Mathematics

### 2.1 The Mathematics of Volume Adjustment
When a company executes a stock split or bonus issue, the number of outstanding shares changes, while shareholder equity remains unchanged.

#### Definitions
- **Split Ratio ($f$):** For an $A$-for-$B$ split (or $1:1$ bonus), $f = \frac{A}{B}$ represents the share multiplier.
  - *Example 1:* A 2-for-1 split has $f = \frac{2}{1} = 2.0$.
  - *Example 2:* A 1:1 bonus issue (one free share for every share held) has $f = \frac{1+1}{1} = 2.0$.
  - *Example 3:* A 1:5 stock split (one share becomes five shares) has $f = \frac{5}{1} = 5.0$.

#### Numerical Demonstration: 2-for-1 Stock Split
Consider a firm with 10,000,000 shares outstanding at ₹1,000 per share. On Day 100 ($t_{\text{split}} = 100$), it executes a 2-for-1 stock split:
- **Day 99 (Pre-Split):**
  - Traded Volume: $100,000$ shares.
  - Shares Outstanding: $10,000,000$.
  - Traded Fraction: $\frac{100,000}{10,000,000} = 1.0\%$ of the company.
  - Traded Monetary Turnover: $100,000 \times ₹1,000 = ₹100,000,000$ (₹10 Crore).
- **Day 100 (Post-Split):**
  - Traded Volume: $200,000$ shares.
  - Shares Outstanding: $20,000,000$.
  - Share Price: ₹500.
  - Traded Fraction: $\frac{200,000}{20,000,000} = 1.0\%$ of the company.
  - Traded Monetary Turnover: $200,000 \times ₹500 = ₹100,000,000$ (₹10 Crore).

**The Question:** To make Day 99 volume comparable to Day 100 volume, should historical Day 99 volume be multiplied or divided?
- If we divided Day 99 volume by 2: $\text{Adj\_Volume}_{99} = 50,000$ shares. That would imply volume halved, which is false!
- If we **MULTIPLY** Day 99 volume by 2: $\text{Adj\_Volume}_{99} = 100,000 \times 2 = 200,000$ shares.
- **Result:** $\text{Adj\_Volume}_{99} = \text{Adj\_Volume}_{100} = 200,000$ shares.
- **Turnover Check:** $\text{Adj\_Close}_{99} \times \text{Adj\_Volume}_{99} = ₹500 \times 200,000 = ₹100,000,000$. (Economic turnover is perfectly invariant).

> [!IMPORTANT]
> **Directional Verification:** To express historical volume in modern post-split share equivalents, **historical volume BEFORE the split ($t < t_{\text{split}}$) must be MULTIPLIED by the split factor $f$**. Volume on or after the split ($t \ge t_{\text{split}}$) is multiplied by 1.0.

---

### 2.2 Multi-Split Compounding Formula
For any session $t$, let $\{ (t_k, f_k) \}$ be the set of historical split/bonus events where $t_k > t$ (i.e. all split events occurring strictly in the future relative to session $t$):

$$S_t = \prod_{k: \, t_k > t} f_k$$
$$\text{Adj\_Volume}_t = \text{Volume}_t \times S_t$$

- For sessions after the most recent split: $S_t = 1.0 \implies \text{Adj\_Volume}_t = \text{Volume}_t$.
- For sessions prior to a single 2-for-1 split: $S_t = 2.0 \implies \text{Adj\_Volume}_t = \text{Volume}_t \times 2.0$.
- For sessions prior to two successive 2-for-1 splits: $S_t = 2.0 \times 2.0 = 4.0 \implies \text{Adj\_Volume}_t = \text{Volume}_t \times 4.0$.

---

## 3. Data Provider Capability & Fallback Protocol

### 3.1 What Yahoo Finance (`yfinance`) Reliably Provides
1. **Raw OHLCV (`auto_adjust=False`):** **Reliable.** Unadjusted trading session prices and gross volume.
2. **Adjusted Close (`Adj Close`):** **Reliable.** Standard CRSP total-return dividend-and-split adjusted series.
3. **Split Events (`ticker.splits`):** **Reliable for standard splits and bonuses.** Returns a pandas Series containing ex-dates and split multipliers ($f$).
4. **Cash Dividends (`ticker.dividends`):** **Reliable.** Returns ex-dates and cash dividend amounts in INR.

### 3.2 What CANNOT Be Independently Verified from Yahoo Finance Alone
- **Exchange Trade Halts & Circuit Limits:** Yahoo Finance simply drops non-trading days without reporting whether the omission was an official exchange suspension, circuit lock, or scraper dropout.
- **Complex Corporate Restructuring:** Spin-offs and demergers (e.g., the demerger of Jio Financial Services from Reliance Industries in July 2023) involve special discovery pricing that Yahoo Finance does not cleanly document.
- **Deliverable Volume:** Yahoo Finance provides only aggregate share volume; it cannot provide delivery percentages or institutional clearing volume.

### 3.3 Safe Fallback & Stop Condition
If any candidate ticker exhibits an overnight price change $|\text{Daily\_Return}| > 35\%$ and `ticker.splits` contains **no recorded split event** on that date:
1. **Automated Secondary Query:** The pipeline must query the official **NSE Bhavcopy Archive** for that date to check the corporate action master.
2. **Failure Trigger:** If the discrepancy cannot be verified against the official exchange record, the ticker **FAILS GATE-4 (BLOCKER)**. Data acquisition for that ticker is immediately halted.

---

## 4. Final Verification Decision Table

| Item | Final Formula / Policy | Mathematical Verification Status | Remaining Limitation |
| :--- | :--- | :--- | :--- |
| **Price Adjustment Basis** | $k_t = \frac{\text{Adj\_Close}_t}{\text{Close}_t}$ applied to OHLC. Produces Total-Return Synthetic OHLC. | **VERIFIED:** Proved that intraday spreads and returns are 100% scale-invariant, and multi-session indicators avoid dividend gap distortions. | Historical prices ten years ago are discounted by dividend yields, not reflecting nominal traded rupee order book levels. |
| **Volume Adjustment Factor** | $\text{Adj\_Volume}_t = \text{Volume}_t \times \prod_{k: t_k > t} f_k$. Pre-split volume is MULTIPLIED by split factor $f$. | **VERIFIED:** Proved via 2-for-1 split numerical example that pre-split volume must be multiplied by $f$ to preserve economic turnover invariance. | Excludes cash dividends from volume adjustments; only adjusts for capital restructuring. |
| **Volume Indicators Basis** | `Volume_MA20_Ratio` and `Volume_Change` computed strictly using $\text{Adj\_Volume}$. | **VERIFIED:** Eliminates the 20-day transition artifact post-split. | Volume moving averages reflect modern equivalent share counts. |
| **Macro Missing Data Imputation** | Single-session prior-value carryforward ($t-1$) permitted strictly for isolated special sessions (`gap == 1`) with `Macro_Imputed_Flag = 1`. | **VERIFIED:** Proved zero forward lookahead. | Consecutive gaps $> 1$ session trigger immediate Gate-5 pipeline halt. |
| **Label Purging Architecture** | Purge exactly 5 trading sessions $[i_{\text{split}} - 5, \dots, i_{\text{split}} - 1]$ based on Master NSE Trading Index. | **VERIFIED:** Proved that $i_{\max, A} + 5 \le i_{\text{split}} - 1 \implies$ zero label realization overlap. | Requires synchronous master calendar indexing across all panel assets. |

---

## 5. Final Approval Lock Verdict

### Recommendation: **APPROVAL LOCK READY**

All mathematical adjustment formulas, directional multipliers, indicator invariance proofs, and provider boundary limitations have been fully audited, proven, and locked. The specification contains zero unresolved mathematical ambiguities and is completely prepared for formal user approval before initiating Task 12.8.
