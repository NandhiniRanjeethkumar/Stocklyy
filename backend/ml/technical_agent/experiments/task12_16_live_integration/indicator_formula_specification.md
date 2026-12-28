# Technical Indicator Formula Specification (`core.py`)

**Implementation Module:** [core.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/ml/technical_agent/core.py)  
**Zero-Leakage & No-ML Guarantee:** Every indicator uses strictly causal closing/high/low/volume history up to bar $t$. No future prices, fitted scalers, or ML predictions are involved.

---

## 1. Trend Indicators

| Indicator | API Field | Mathematical Formula | Warm-Up Requirement | Availability Rule |
| :--- | :--- | :--- | :---: | :--- |
| **SMA 20** | `sma_20` | $\frac{1}{20} \sum_{i=0}^{19} C_{t-i}$ | `20` bars | `null` if $N < 20$ |
| **SMA 50** | `sma_50` | $\frac{1}{50} \sum_{i=0}^{49} C_{t-i}$ | `50` bars | `null` if $N < 50$ |
| **SMA 200** | `sma_200` | $\frac{1}{200} \sum_{i=0}^{199} C_{t-i}$ | `200` bars | `null` if $N < 200$ |
| **EMA 12** | `ema_12` | $\text{EMA}_{11} = \text{mean}(C_{0..11});\; \text{EMA}_t = k C_t + (1-k)\text{EMA}_{t-1},\; k = \frac{2}{13}$ | `12` bars | `null` if $N < 12$ |
| **EMA 26** | `ema_26` | $\text{EMA}_{25} = \text{mean}(C_{0..25});\; \text{EMA}_t = k C_t + (1-k)\text{EMA}_{t-1},\; k = \frac{2}{27}$ | `26` bars | `null` if $N < 26$ |
| **EMA 50** | `ema_50` | $\text{EMA}_{49} = \text{mean}(C_{0..49});\; \text{EMA}_t = k C_t + (1-k)\text{EMA}_{t-1},\; k = \frac{2}{51}$ | `50` bars | `null` if $N < 50$ |

---

## 2. Momentum Indicators

| Indicator | API Field | Mathematical Formula | Warm-Up Requirement | Edge-Case Handling |
| :--- | :--- | :--- | :---: | :--- |
| **RSI 14** | `rsi_14` | $\Delta_i = C_i - C_{i-1}$ ($i \ge 1$); $G_i = \max(\Delta_i, 0)$, $L_i = \max(-\Delta_i, 0)$. Seed at $t=14$: $\bar{G}_{14} = \frac{1}{14}\sum_{i=1}^{14} G_i$, $\bar{L}_{14} = \frac{1}{14}\sum_{i=1}^{14} L_i$. Wilder recursion: $\bar{G}_t = \frac{13\bar{G}_{t-1} + G_t}{14}$, $\bar{L}_t = \frac{13\bar{L}_{t-1} + L_t}{14}$. $\text{RSI}_t = 100 - \frac{100}{1 + \bar{G}_t/\bar{L}_t}$. | `15` bars | Flat prices ($\bar{G}_t = \bar{L}_t = 0$) $\rightarrow$ `50.0`; zero loss ($\bar{L}_t = 0, \bar{G}_t > 0$) $\rightarrow$ `100.0`; `null` if $N < 15$. |
| **MACD Line** | `macd` | $\text{EMA}_{12}(C)_t - \text{EMA}_{26}(C)_t$ (defined from index `25`) | `26` bars | `null` if $N < 26$ |
| **MACD Signal** | `macd_signal` | SMA-seeded `EMA(9)` computed over valid `MACD Line` values (`index >= 25`) | `34` bars | `null` if $N < 34$ |
| **MACD Histogram** | `macd_histogram` | $\text{MACD\_Line}_t - \text{MACD\_Signal}_t$ | `34` bars | `null` if $N < 34$ |

---

## 3. Volatility Indicators

| Indicator | API Field | Mathematical Formula | Warm-Up Requirement | Notes |
| :--- | :--- | :--- | :---: | :--- |
| **Bollinger Middle** | `bollinger_middle` | $\text{SMA}_{20}(C)_t$ | `20` bars | Identical to `sma_20`. |
| **Bollinger Upper** | `bollinger_upper` | $\text{SMA}_{20}(C)_t + 2.0 \times s_{20}(C)_t$ | `20` bars | Sample std (`ddof=1`); flat prices $\rightarrow$ equals `bollinger_middle`. |
| **Bollinger Lower** | `bollinger_lower` | $\text{SMA}_{20}(C)_t - 2.0 \times s_{20}(C)_t$ | `20` bars | Sample std (`ddof=1`). |
| **ATR 14** | `atr_14` | $\text{TR}_t = \max(H_t - L_t,\; |H_t - C_{t-1}|,\; |L_t - C_{t-1}|)$ for $t \ge 1$. Seed $\text{ATR}_{14} = \frac{1}{14}\sum_{i=1}^{14} \text{TR}_i$, then $\text{ATR}_t = \frac{13\text{ATR}_{t-1} + \text{TR}_t}{14}$. | `15` bars | Price-unit range volatility (`INR`/`USD`). `null` if $N < 15$. |
| **Volatility 20** | `volatility_20` | $s_{20}(r)_t = \sqrt{\frac{1}{19}\sum_{i=0}^{19} (r_{t-i} - \bar{r})^2}$ where $r_t = \frac{C_t}{C_{t-1}} - 1$ | `21` bars | Daily return decimal sample standard deviation (`ddof=1`). |

---

## 4. Returns

| Indicator | API Field | Mathematical Formula | Warm-Up Requirement | Unit |
| :--- | :--- | :--- | :---: | :--- |
| **Daily Return** | `daily_return` | $(C_t / C_{t-1}) - 1.0$ | `2` bars | Fractional decimal (e.g., `0.015` = `+1.5%`) |
| **5-Session Return** | `return_5d` | $(C_t / C_{t-5}) - 1.0$ | `6` bars | Fractional decimal |
| **20-Session Return** | `return_20d` | $(C_t / C_{t-20}) - 1.0$ | `21` bars | Fractional decimal |
