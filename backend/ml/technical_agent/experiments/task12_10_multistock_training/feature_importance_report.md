# Task 12.10 — Frozen Champion Feature Importance Report

**Source:** `feature_importance.csv` (extracted from `TRAIN`-only fitted champions)  
**Feature Set:** Group A (`15` features)

---

## 1. Binary Champion (`LGBM_lr03_d3` — LightGBM Split Counts)

| Rank | Feature | Split Count (`feature_importances_`) | Category |
| :---: | :--- | :---: | :--- |
| 1 | `Nifty50_Return` | 155 | Macro Market Return |
| 2 | `BB_Width` | 102 | Relative Volatility |
| 3 | `IndiaVIX_Daily_Change` | 95 | Macro Volatility Change |
| 4 | `ATR_Pct_14` | 79 | Relative Volatility |
| 5 | `Close_to_SMA_50` | 68 | Trend Ratio |
| 6 | `Vol_20D` | 59 | Relative Volatility |
| 7 | `Volume_Ratio_20` | 56 | Relative Volume |
| 8 | `RSI_14` | 43 | Momentum Oscillator |
| 9 | `Daily_Return` | 36 | Stock Return |
| 10 | `Intraday_Return` | 34 | Intraday Candle Return |
| 11 | `Close_to_SMA_10` | 32 | Trend Ratio |
| 12 | `Close_to_SMA_20` | 24 | Trend Ratio |
| 13 | `Price_Range` | 23 | Volatility / Range |
| 14 | `BB_PctB` | 20 | Band Position |
| 15 | `Log_Return` | 7 | Stock Return |

**Interpretation:** `LGBM_lr03_d3` relied most heavily on macro return/volatility shocks (`Nifty50_Return`, `IndiaVIX_Daily_Change`) and volatility-regime width (`BB_Width`, `ATR_Pct_14`, `Vol_20D`). Because macro variables are shared identically across all 10 stocks on date $t$, splits on `Nifty50_Return` and `IndiaVIX_Daily_Change` produce broad market-wide probability shifts rather than strong stock-specific alpha, contributing to weak `TEST` generalization (`Balanced Accuracy = 49.15%`).

---

## 2. Three-Class Champion (`RF_d7_l25_bal` — Random Forest Mean Decrease in Impurity)

| Rank | Feature | Gini Importance (`feature_importances_`) | Category |
| :---: | :--- | :---: | :--- |
| 1 | `Vol_20D` | 0.2086 | Relative Volatility |
| 2 | `BB_Width` | 0.1071 | Relative Volatility |
| 3 | `ATR_Pct_14` | 0.0990 | Relative Volatility |
| 4 | `Close_to_SMA_50` | 0.0691 | Trend Ratio |
| 5 | `Volume_Ratio_20` | 0.0655 | Relative Volume |
| 6 | `Close_to_SMA_20` | 0.0605 | Trend Ratio |
| 7 | `Close_to_SMA_10` | 0.0570 | Trend Ratio |
| 8 | `BB_PctB` | 0.0543 | Band Position |
| 9 | `Nifty50_Return` | 0.0528 | Macro Market Return |
| 10 | `IndiaVIX_Daily_Change` | 0.0528 | Macro Volatility Change |
| 11 | `RSI_14` | 0.0502 | Momentum Oscillator |
| 12 | `Price_Range` | 0.0364 | Volatility / Range |
| 13 | `Intraday_Return` | 0.0303 | Intraday Candle Return |
| 14 | `Log_Return` | 0.0287 | Stock Return |
| 15 | `Daily_Return` | 0.0276 | Stock Return |

**Interpretation:** `41.5%` of total split importance concentrates in the top three trailing volatility features (`Vol_20D`, `BB_Width`, `ATR_Pct_14`), because the `Target_3Class` boundary ($\pm 0.5 \cdot \text{Vol\_20D} \cdot \sqrt{5}$) is volatility-scaled. However, when realized volatility compressed sharply from `TRAIN` (`Vol_20D` mean `1.62%`) to `TEST` (`1.15%`), the fixed `TRAIN` split thresholds under-predicted `NEUTRAL` in `TEST` (`11.22%` predicted vs. `39.24%` actual; `NEUTRAL` recall fell from `46.98%` in `VAL` to `14.36%` in `TEST`).
