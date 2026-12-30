"""
Shared Technical Indicator Calculation & Leak-Free ML Feature Engineering.
Used identically during offline multi-model training and live Agent 4 inference
to prevent training-serving skew and look-ahead bias.
"""

from typing import List, Tuple
import numpy as np
import pandas as pd

FEATURE_COLUMNS: List[str] = [
    "ret_1d",
    "ret_3d",
    "ret_5d",
    "ret_10d",
    "ret_20d",
    "dist_sma20",
    "dist_sma50",
    "dist_sma200",
    "ema_spread_pct",
    "rsi_norm",
    "macd_pct",
    "macd_hist_pct",
    "volatility_20d",
    "hl_range_pct",
    "vol_ratio",
]

SEQUENCE_LENGTH: int = 20


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """
    Takes an OHLCV DataFrame sorted ascending by Date with columns:
    ['Date', 'Open', 'High', 'Low', 'Close', 'Volume'].
    Returns a copy enriched with SMA, EMA, RSI(14), MACD(12,26,9),
    daily returns, and rolling 20-day annualized volatility.
    All computations strictly use past/current data (<= t).
    """
    out = df.copy()
    out = out.sort_values("Date").reset_index(drop=True)

    for col in ["Open", "High", "Low", "Close", "Volume"]:
        out[col] = pd.to_numeric(out[col], errors="coerce")

    out = out.dropna(subset=["Close"]).reset_index(drop=True)
    out = out[out["Close"] > 0].reset_index(drop=True)

    close = out["Close"]
    high = out["High"].fillna(close)
    low = out["Low"].fillna(close)
    volume = out["Volume"].fillna(0.0).clip(lower=0.0)

    # Simple Moving Averages (strict min_periods so short windows stay null instead of fabricated)
    out["SMA_20"] = close.rolling(window=20, min_periods=20).mean()
    out["SMA_50"] = close.rolling(window=50, min_periods=50).mean()
    out["SMA_200"] = close.rolling(window=200, min_periods=200).mean()

    # Exponential Moving Averages
    out["EMA_12"] = close.ewm(span=12, adjust=False).mean()
    out["EMA_26"] = close.ewm(span=26, adjust=False).mean()
    out["EMA_50"] = close.ewm(span=50, adjust=False).mean()

    # RSI (14) using Wilder's smoothing
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = (-delta).clip(lower=0.0)
    avg_gain = gain.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / 14.0, min_periods=14, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - (100.0 / (1.0 + rs))
    # Handle zero-loss (purely rising) -> 100, zero-gain & zero-loss -> 50
    rsi = np.where((avg_loss == 0) & (avg_gain > 0), 100.0, rsi)
    rsi = np.where((avg_loss == 0) & (avg_gain == 0), 50.0, rsi)
    out["RSI_14"] = pd.Series(rsi, index=out.index)

    # MACD (12, 26, 9)
    out["MACD"] = out["EMA_12"] - out["EMA_26"]
    out["MACD_Signal"] = out["MACD"].ewm(span=9, adjust=False).mean()
    out["MACD_Hist"] = out["MACD"] - out["MACD_Signal"]

    # Returns & Historical Volatility
    out["Daily_Return"] = close.pct_change()
    out["Volatility_20d"] = out["Daily_Return"].rolling(window=20, min_periods=20).std()
    out["Annualized_Volatility_20d"] = out["Volatility_20d"] * np.sqrt(252.0) * 100.0

    # Normalized, scale-invariant ML features (zero look-ahead)
    out["ret_1d"] = close.pct_change(1)
    out["ret_3d"] = close.pct_change(3)
    out["ret_5d"] = close.pct_change(5)
    out["ret_10d"] = close.pct_change(10)
    out["ret_20d"] = close.pct_change(20)

    out["dist_sma20"] = (close / out["SMA_20"]) - 1.0
    out["dist_sma50"] = (close / out["SMA_50"]) - 1.0
    # If SMA_200 is not yet formed in shorter live queries, fall back to SMA_50 distance for model continuity
    sma200_proxy = out["SMA_200"].fillna(out["SMA_50"]).fillna(out["SMA_20"]).fillna(close)
    out["dist_sma200"] = (close / sma200_proxy) - 1.0

    out["ema_spread_pct"] = (out["EMA_12"] - out["EMA_26"]) / close
    out["rsi_norm"] = (out["RSI_14"] - 50.0) / 50.0
    out["macd_pct"] = out["MACD"] / close
    out["macd_hist_pct"] = out["MACD_Hist"] / close
    out["volatility_20d"] = out["Volatility_20d"]
    out["hl_range_pct"] = ((high - low) / close).clip(lower=0.0, upper=0.5)

    vol_sma20 = volume.rolling(window=20, min_periods=5).mean().replace(0.0, np.nan)
    out["vol_ratio"] = ((volume / vol_sma20) - 1.0).fillna(0.0).clip(-2.0, 5.0)

    return out


def prepare_supervised_rows(df_ind: pd.DataFrame, horizon: int = 1) -> pd.DataFrame:
    """
    Attaches leak-free supervised targets for training & evaluation:
    - target_next_return: Close[t+1] / Close[t] - 1 (winsorized to +/-15% to guard split artifacts)
    - target_trend_regime: Smoothed 5-day forward regime (1 if 5-day forward avg >= current Close, else 0)
    Drops warm-up rows where core features or targets are NaN.
    """
    work = df_ind.copy()
    raw_next_ret = (work["Close"].shift(-horizon) / work["Close"]) - 1.0
    work["target_next_return"] = raw_next_ret.clip(-0.15, 0.15)
    work["target_next_close"] = work["Close"].shift(-horizon)
    work["current_close"] = work["Close"]

    # Smoothed 5-day forward trend regime (1 = upward drift, 0 = downward drift)
    fwd_5d_mean = (
        work["Close"].shift(-1)
        + work["Close"].shift(-2)
        + work["Close"].shift(-3)
        + work["Close"].shift(-4)
        + work["Close"].shift(-5)
    ) / 5.0
    work["target_trend_up"] = (fwd_5d_mean >= work["Close"]).astype(int)

    required = FEATURE_COLUMNS + ["target_next_return", "target_next_close", "current_close"]
    work = work.replace([np.inf, -np.inf], np.nan).dropna(subset=required).reset_index(drop=True)
    return work


def build_sequences(
    X_scaled: np.ndarray,
    y_values: np.ndarray,
    seq_len: int = SEQUENCE_LENGTH,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Creates rolling temporal sequences of shape (N - seq_len + 1, seq_len, n_features)
    aligned with target y[t] at sequence end index t (strictly causal).
    """
    if len(X_scaled) < seq_len:
        return np.empty((0, seq_len, X_scaled.shape[1])), np.empty((0,))

    X_seq = []
    y_seq = []
    for end_idx in range(seq_len - 1, len(X_scaled)):
        start_idx = end_idx - seq_len + 1
        X_seq.append(X_scaled[start_idx : end_idx + 1])
        y_seq.append(y_values[end_idx])

    return np.asarray(X_seq, dtype=np.float32), np.asarray(y_seq, dtype=np.float32)
