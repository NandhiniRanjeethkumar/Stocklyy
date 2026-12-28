# Existing Three-Class Target Definition Audit (Task 12.12 — Section 2)

**Audited Source Code:** `backend/ml/technical_agent/experiments/task12_8_multistock_acquisition/construct_panel_dataset.py` (lines 54–125)  
**Comparison Reference:** `backend/ml/technical_agent/experiments/task12_5_target_preparation/prepare_targets.py` (lines 40–84)  

---

## 1. Exact Multi-Stock Target Implementation Verified From Source Code

Inspecting `construct_panel_dataset.py` directly (inside `for sym, df_s in stocks_df.groupby("Symbol"):`) confirms the exact formulas used to create `Target_3Class` and `Target_3Class_Num` in the multi-stock panel:

1. **Five-Day Forward Close & Return (`lines 98–99`):**
   ```python
   df["Forward_Close_5D"] = df["Adj_Close"].shift(-5)
   df["Forward_Return_5D"] = (df["Forward_Close_5D"] - df["Adj_Close"]) / df["Adj_Close"]
   ```
   $$\text{Forward\_Return\_5D}_{i,t} = \frac{\text{Adj\_Close}_{i,t+5} - \text{Adj\_Close}_{i,t}}{\text{Adj\_Close}_{i,t}}$$
   *Implementation nuance:* `.shift(-5)` runs on `adjusted_stock_data.csv` (which contains 2013–2024 trading sessions, including the 12 non-`^NSEI` dates in 2014–2020) prior to inner-joining the `^NSEI` master calendar at `line 155`.

2. **Volatility Input (`lines 58, 91`):**
   ```python
   df["Daily_Return"] = df["Adj_Close"].pct_change()
   df["Vol_20D"] = df["Daily_Return"].rolling(20, min_periods=20).std()
   ```
   - **Important Discrepancy vs. Task 12.5:** Unlike Task 12.5 (`prepare_targets.py:56`, which defined `Threshold_5D = 0.5 * ATR_14 / Close` using Wilder ATR without $\sqrt{5}$), the Task 12.8 multi-stock panel uses **`Vol_20D`** (20-session trailing sample standard deviation of daily adjusted close-to-close returns, `ddof=1`), **not ATR**.

3. **Classification Threshold (`line 105`):**
   ```python
   df["Threshold_5D"] = 0.5 * df["Vol_20D"] * np.sqrt(5)
   ```
   $$\text{Threshold\_5D}_{i,t} = 0.5 \times \text{Vol\_20D}_{i,t} \times \sqrt{5}$$

4. **Three-Class Label Conditions & Numeric Mapping (`lines 107–122`):**
   - **UP Condition (`Target_3Class_Num = 2`):** `Forward_Return_5D > Threshold_5D`
   - **DOWN Condition (`Target_3Class_Num = 0`):** `Forward_Return_5D < -Threshold_5D`
   - **NEUTRAL Condition (`Target_3Class_Num = 1`):** `-Threshold_5D <= Forward_Return_5D <= Threshold_5D`
   - *(Note: Task 12.5 encoded `{DOWN: -1, NEUTRAL: 0, UP: 1}`, whereas Task 12.8 encodes `{DOWN: 0, NEUTRAL: 1, UP: 2}` for multiclass classifiers.)*

---

## 2. Structural Observations From Source Code Review

1. **Purely Causal Volatility Input:** `Vol_20D` uses `rolling(20)` ending at session $t$, strictly causal with zero future leakage.
2. **Short-Window Volatility Coupling:** Because `Threshold_5D` scales linearly with a 20-day sample standard deviation, sudden 1–20 day shocks inflate `Threshold_5D`, whereas quiet 1-month periods compress `Threshold_5D` sharply.
3. **Feature-Target Coupling:** `Vol_20D` is simultaneously the exact denominator/scale of the `Target_3Class` label boundary **and** a direct input feature inside `primary_feature_set.json` (Group A).
