# Task 12.14 — Feature Importance Report (`TRAIN`-Only Reference Models)

**Scope:** Diagnostic importances extracted strictly from `TRAIN` (`2014-01-02`..`2020-12-31`, `17,120` rows) fits of each track's top non-degenerate tree ensemble and top non-degenerate linear model (`champion_configs.json`). Because neither track qualified a champion (`NO_USEFUL_ML_CHAMPION_DECLARED`), these importances explain **what structure the models fitted**—primarily volatility magnitude and coarse trend—rather than deployable directional alpha.

---

## 1. Primary Target (`C3_Vol60D_k0.50`) — Feature Importances (`TRAIN`-Only)

Top non-degenerate Tree: **`RF_d5_l50_bal`** (normalized Gini importance)  
Top non-degenerate Linear: **`LR_C1.0_bal`** (mean `|coef|` across 3 standardized classes)

| Rank (Tree) | Feature | `RF_d5_l50_bal` Importance | `LR_C1.0_bal` Mean `\|coef\|` | Category |
| :---: | :--- | :---: | :---: | :--- |
| 1 | `Vol_20D` (`INCLUDED_MONITORED`) | **0.1186** | 0.0781 | Short-term volatility proxy |
| 2 | `ATR_Pct_14` (`INCLUDED_MONITORED`) | **0.1149** | 0.0107 | Range volatility proxy |
| 3 | `Close_to_SMA_50` | **0.1010** | 0.0947 | Medium-term trend ratio |
| 4 | `BB_Width` (`INCLUDED_MONITORED`) | **0.0978** | 0.0187 | Bollinger volatility width |
| 5 | `Volume_Ratio_20` | 0.0884 | 0.0124 | Relative volume |
| 6 | `RSI_14` | 0.0745 | 0.0734 | Momentum oscillator |
| 7 | `Nifty50_Return` | 0.0644 | 0.0364 | Market return |
| 8 | `IndiaVIX_Daily_Change` | 0.0639 | 0.0112 | Macro VIX change |
| 9 | `Close_to_SMA_20` | 0.0633 | 0.0405 | Medium trend ratio |
| 10 | `Close_to_SMA_10` | 0.0548 | 0.0220 | Short trend ratio |
| 11 | `BB_PctB` | 0.0545 | 0.0493 | Band position |
| 12 | `Price_Range` | 0.0352 | 0.0421 | Intraday range |
| 13 | `Intraday_Return` | 0.0261 | 0.0157 | Open-to-Close return |
| 14 | `Daily_Return` | 0.0228 | **0.4898** | 1-day return |
| 15 | `Log_Return` | 0.0199 | **0.5193** | 1-day log return |

**Interpretation (`C3`):**
- In `RF_d5_l50_bal`, the 3 monitored volatility proxies (`Vol_20D` + `ATR_Pct_14` + `BB_Width`) account for **`33.13%`** of total Gini split importance—models differentiate `NEUTRAL` vs extreme moves mainly through short-horizon volatility mismatches against the slower 60-day threshold $\theta^{(C3)}$, rather than directional timing (all 1D returns contribute `< 7%` combined).
- In `LR_C1.0_bal`, `Daily_Return` and `Log_Return` carry huge opposing/collinear weights (`0.49` and `0.52`), yet yield only `0.3403` `WF Mean Macro F1` (`-0.0059` behind `B_Prev1D_SignMatch`).

---

## 2. Secondary Target (`C7_Fixed_1.5pct`) — Feature Importances (`TRAIN`-Only)

Top non-degenerate Tree: **`ET_d7_l25_bal`** (normalized Gini importance)  
Top non-degenerate Linear: **`LR_C1.0_bal`** (mean `|coef|` across 3 standardized classes)

| Rank (Tree) | Feature | `ET_d7_l25_bal` Importance | `LR_C1.0_bal` Mean `\|coef\|` | Category |
| :---: | :--- | :---: | :---: | :--- |
| 1 | `ATR_Pct_14` (`INCLUDED_MONITORED`) | **0.2139** | 0.1843 | Range volatility proxy |
| 2 | `Vol_20D` (`INCLUDED_MONITORED`) | **0.1502** | 0.0529 | 20D return volatility |
| 3 | `Close_to_SMA_50` | 0.0878 | 0.0158 | Medium-term trend ratio |
| 4 | `Price_Range` | 0.0876 | 0.0223 | Intraday high-low range |
| 5 | `RSI_14` | 0.0800 | 0.0781 | Momentum oscillator |
| 6 | `BB_Width` (`INCLUDED_MONITORED`) | **0.0675** | 0.0165 | Bollinger volatility width |
| 7 | `Close_to_SMA_20` | 0.0536 | 0.0528 | Medium trend ratio |
| 8 | `Nifty50_Return` | 0.0481 | 0.0209 | Market return |
| 9 | `Close_to_SMA_10` | 0.0390 | 0.0096 | Short trend ratio |
| 10 | `BB_PctB` | 0.0375 | 0.0516 | Band position |
| 11 | `IndiaVIX_Daily_Change` | 0.0332 | 0.0156 | Macro VIX change |
| 12 | `Log_Return` | 0.0293 | **0.3802** | 1-day log return |
| 13 | `Daily_Return` | 0.0290 | **0.3634** | 1-day return |
| 14 | `Intraday_Return` | 0.0264 | 0.0075 | Open-to-Close return |
| 15 | `Volume_Ratio_20` | 0.0169 | 0.0076 | Relative volume |

**Interpretation (`C7`):**
- Under fixed $\pm 1.5\%$ thresholds, volatility sorting dominates tree splits even more strongly: **`ATR_Pct_14` (`21.39%`) + `Vol_20D` (`15.02%`) + `Price_Range` (`8.76%`) + `BB_Width` (`6.75%`) = `51.92%`** of all `ET_d7_l25_bal` importance! Even `LR_C1.0_bal` lifts `ATR_Pct_14` coefficient magnitude from `0.0107` (`C3`) to **`0.1843` (`C7`)**.
- Physically, high-volatility stocks (`MARUTI`, `RELIANCE`, `ITC` regimes) cross $\pm 1.5\%$ easily while low-volatility regimes stay inside `NEUTRAL`—explaining why `ET`/`RF` beat baselines on high-variance regimes (`WF1`/`WF2`) but lose across `5–6 / 10` individual tickers in `VAL` (`G3` failure).
