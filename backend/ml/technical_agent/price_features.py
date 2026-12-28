"""
price_features.py
=================
Causal single-stock feature engineering matching Task 12.43 (`price_feature_pipeline.py`)
for live ML price-forecasting inference (`1w`: All 76 features; `1m`: Stationary 49 features).

Guarantees:
  - Identical feature names, exact ordering, mathematical definitions, and missing-value rules
    as offline Task 12.43 training (`price_feature_pipeline.py`).
  - Zero access to offline CSVs, TEST, or PURGE_2 datasets at runtime.
  - Strictly causal lookbacks (<= t) and strictly causal index ffill(limit=3) with zero bfill.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

try:
    from ml.technical_agent.core import (
        compute_atr_series,
        compute_bollinger_series,
        compute_ema_series,
        compute_macd_series,
        compute_rsi_series,
        compute_sma_series,
        compute_volatility_series,
    )
    from ml.technical_agent.forecasting import (
        DRIFT_SHRINKAGE,
        EWMA_VOL_SPAN,
        FIT_WINDOW_BARS,
    )
except ImportError:
    from backend.ml.technical_agent.core import (
        compute_atr_series,
        compute_bollinger_series,
        compute_ema_series,
        compute_macd_series,
        compute_rsi_series,
        compute_sma_series,
        compute_volatility_series,
    )
    from backend.ml.technical_agent.forecasting import (
        DRIFT_SHRINKAGE,
        EWMA_VOL_SPAN,
        FIT_WINDOW_BARS,
    )

TRADING_DAYS_PER_YEAR = 252.0
MIN_BARS_FOR_ML_ALL75 = 200
MIN_BARS_FOR_ML_STAT49 = 200  # Preserves M1 / core SMA200 context + 60d VIX warmup
MIN_CONTEXT_BARS = 60

# Exact 76-feature order used to train `ml10_histgb_l1_all75_h5.joblib`
PRICE_FEATURES: List[str] = [
    "ret_1d",
    "ret_2d",
    "ret_3d",
    "ret_5d",
    "z_ret_1d",
    "z_ret_5d",
    "rev_1_5",
    "overnight_gap_1d",
    "intraday_ret_1d",
    "intraday_range_pct",
    "close_loc_in_range",
    "ret_10d",
    "ret_20d",
    "ret_60d",
    "ret_120d",
    "mom_accel_5_20",
    "mom_20_60",
    "close_to_sma20",
    "close_to_sma50",
    "close_to_sma200",
    "ema12_to_ema26",
    "ema26_to_ema50",
    "pct_from_20d_high",
    "pct_from_60d_high",
    "pct_from_20d_low",
    "bb_pct_b",
    "bb_width",
    "rsi_14_norm",
    "macd_hist_pct",
    "m1_daily_mu",
    "rv_5d_ann",
    "rv_20d_ann",
    "rv_60d_ann",
    "ewma_30_ann",
    "ewma_daily_sig",
    "parkinson_vol_20d",
    "atr_pct_14",
    "downside_rv_20d",
    "vol_ratio_5_20",
    "vol_ratio_20_60",
    "vol_rel_20d",
    "vol_ratio_5_20d",
    "pv_impulse_5d",
    "nifty_ret_1d",
    "nifty_ret_5d",
    "nifty_ret_20d",
    "nifty_ret_60d",
    "nifty_close_to_sma50",
    "nifty_rv_5d",
    "nifty_rv_20d",
    "vix_level",
    "vix_chg_1d",
    "vix_chg_5d",
    "vix_z_252",
    "vrp_20d",
    "vix_over_rv60",
    "sector_ret_5d",
    "sector_ret_20d",
    "sector_rv_20d",
    "rel_vs_nifty_5d",
    "rel_vs_nifty_20d",
    "rel_vs_sector_5d",
    "rel_vs_sector_20d",
    "beta_nifty_60d",
    "idio_ret_5d",
    "idio_ret_20d",
    "cs_rank_ret_1d",
    "cs_rank_ret_5d",
    "cs_rank_ret_20d",
    "cs_rank_ret_60d",
    "cs_rank_rel_sector_5d",
    "cs_rank_vol_20d",
    "cs_rank_rsi_14",
    "cs_rank_m1_mu",
    "day_of_week_norm",
    "turn_of_month_flag",
]

# Exact 49-feature order used to train `ml7_lightgbm_huber_stat_h21.joblib`
STATIONARY_FEATURES: List[str] = [
    "ret_1d",
    "ret_2d",
    "ret_3d",
    "ret_5d",
    "z_ret_1d",
    "z_ret_5d",
    "rev_1_5",
    "overnight_gap_1d",
    "intraday_ret_1d",
    "intraday_range_pct",
    "close_loc_in_range",
    "ret_10d",
    "ret_20d",
    "mom_accel_5_20",
    "close_to_sma20",
    "close_to_sma50",
    "pct_from_20d_high",
    "pct_from_20d_low",
    "bb_pct_b",
    "rsi_14_norm",
    "macd_hist_pct",
    "vol_ratio_5_20",
    "vol_ratio_20_60",
    "vol_rel_20d",
    "vol_ratio_5_20d",
    "pv_impulse_5d",
    "nifty_ret_1d",
    "nifty_ret_5d",
    "nifty_close_to_sma50",
    "vix_chg_1d",
    "vix_chg_5d",
    "vrp_20d",
    "sector_ret_5d",
    "rel_vs_nifty_5d",
    "rel_vs_nifty_20d",
    "rel_vs_sector_5d",
    "rel_vs_sector_20d",
    "idio_ret_5d",
    "idio_ret_20d",
    "cs_rank_ret_1d",
    "cs_rank_ret_5d",
    "cs_rank_ret_20d",
    "cs_rank_ret_60d",
    "cs_rank_rel_sector_5d",
    "cs_rank_vol_20d",
    "cs_rank_rsi_14",
    "cs_rank_m1_mu",
    "day_of_week_norm",
    "turn_of_month_flag",
]

CURATED_NSE_SECTOR_MAP: Dict[str, str] = {
    "ACC.NS": "^CNXINFRA",
    "ADANIENT.NS": "^CNXMETAL",
    "ADANIPORTS.NS": "^CNXINFRA",
    "AMBUJACEM.NS": "^NSEI",
    "APOLLOHOSP.NS": "^CNXPHARMA",
    "ASIANPAINT.NS": "^NSEI",
    "AUROPHARMA.NS": "^CNXPHARMA",
    "AXISBANK.NS": "^NSEBANK",
    "BAJAJ-AUTO.NS": "^CNXAUTO",
    "BAJAJFINSV.NS": "^NSEBANK",
    "BAJFINANCE.NS": "^NSEBANK",
    "BANKBARODA.NS": "^NSEBANK",
    "BEL.NS": "^CNXINFRA",
    "BHARTIARTL.NS": "^NSEI",
    "BHEL.NS": "^CNXINFRA",
    "BOSCHLTD.NS": "^CNXAUTO",
    "BPCL.NS": "^CNXENERGY",
    "BRITANNIA.NS": "^CNXFMCG",
    "BSE.NS": "^NSEBANK",
    "CIPLA.NS": "^CNXPHARMA",
    "COALINDIA.NS": "^CNXENERGY",
    "DABUR.NS": "^CNXFMCG",
    "DIVISLAB.NS": "^CNXPHARMA",
    "DLF.NS": "^CNXREALTY",
    "DRREDDY.NS": "^CNXPHARMA",
    "EICHERMOT.NS": "^CNXAUTO",
    "GAIL.NS": "^CNXENERGY",
    "GODREJCP.NS": "^CNXFMCG",
    "GRASIM.NS": "^NSEI",
    "HCLTECH.NS": "^CNXIT",
    "HDFCBANK.NS": "^NSEBANK",
    "HDFCLIFE.NS": "^NSEBANK",
    "HEROMOTOCO.NS": "^CNXAUTO",
    "HINDALCO.NS": "^CNXMETAL",
    "HINDPETRO.NS": "^CNXENERGY",
    "HINDUNILVR.NS": "^CNXFMCG",
    "ICICIBANK.NS": "^NSEBANK",
    "IDEA.NS": "^NSEI",
    "INDIGO.NS": "^CNXINFRA",
    "INDUSINDBK.NS": "^NSEBANK",
    "INDUSTOWER.NS": "^CNXINFRA",
    "INFY.NS": "^CNXIT",
    "IOC.NS": "^CNXENERGY",
    "ITC.NS": "^CNXFMCG",
    "JSWSTEEL.NS": "^CNXMETAL",
    "KOTAKBANK.NS": "^NSEBANK",
    "LT.NS": "^CNXINFRA",
    "LUPIN.NS": "^CNXPHARMA",
    "M&M.NS": "^CNXAUTO",
    "MARUTI.NS": "^CNXAUTO",
    "NESTLEIND.NS": "^CNXFMCG",
    "NMDC.NS": "^CNXMETAL",
    "NTPC.NS": "^CNXINFRA",
    "ONGC.NS": "^CNXENERGY",
    "PIDILITIND.NS": "^NSEI",
    "PNB.NS": "^NSEBANK",
    "POWERGRID.NS": "^CNXINFRA",
    "RELIANCE.NS": "^CNXENERGY",
    "SAIL.NS": "^CNXMETAL",
    "SBILIFE.NS": "^NSEBANK",
    "SBIN.NS": "^NSEBANK",
    "SHREECEM.NS": "^CNXINFRA",
    "SHRIRAMFIN.NS": "^NSEBANK",
    "SIEMENS.NS": "^CNXINFRA",
    "SUNPHARMA.NS": "^CNXPHARMA",
    "TATACONSUM.NS": "^CNXFMCG",
    "TATASTEEL.NS": "^CNXMETAL",
    "TCS.NS": "^CNXIT",
    "TECHM.NS": "^CNXIT",
    "TITAN.NS": "^NSEI",
    "TMPV.NS": "^CNXAUTO",
    "TRENT.NS": "^NSEI",
    "ULTRACEMCO.NS": "^NSEI",
    "UPL.NS": "^NSEI",
    "VEDL.NS": "^CNXMETAL",
    "YESBANK.NS": "^NSEBANK",
    "ZEEL.NS": "^NSEI",
}

YAHOO_SECTOR_TO_NSE_INDEX: Dict[str, str] = {
    "financial services": "^NSEBANK",
    "technology": "^CNXIT",
    "information technology": "^CNXIT",
    "healthcare": "^CNXPHARMA",
    "consumer defensive": "^CNXFMCG",
    "fast moving consumer goods": "^CNXFMCG",
    "energy": "^CNXENERGY",
    "oil gas & consumable fuels": "^CNXENERGY",
    "basic materials": "^CNXMETAL",
    "metals & mining": "^CNXMETAL",
    "industrials": "^CNXINFRA",
    "utilities": "^CNXINFRA",
    "construction": "^CNXINFRA",
    "capital goods": "^CNXINFRA",
    "services": "^CNXINFRA",
    "real estate": "^CNXREALTY",
    "realty": "^CNXREALTY",
    "automobile and auto components": "^CNXAUTO",
}


def resolve_nse_sector_index(symbol: str, yahoo_sector: Optional[str] = None) -> str:
    """Resolve curated NSE sector index ticker matching Task 12.43 training mappings."""
    cleaned = (symbol or "").strip().upper()
    if cleaned in CURATED_NSE_SECTOR_MAP:
        return CURATED_NSE_SECTOR_MAP[cleaned]
    if yahoo_sector and yahoo_sector.strip():
        sec_key = yahoo_sector.strip().lower()
        if sec_key in YAHOO_SECTOR_TO_NSE_INDEX:
            return YAHOO_SECTOR_TO_NSE_INDEX[sec_key]
    return "^NSEI"


def _ewma_ann_series(log_rets: np.ndarray, span: int = EWMA_VOL_SPAN) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.full(len(log_rets), np.nan, dtype=np.float64)
    if len(log_rets) == 0:
        return out
    ewma_var = float(log_rets[1] ** 2) if len(log_rets) > 1 and np.isfinite(log_rets[1]) else 0.0002
    out[0] = math.sqrt(max(ewma_var, 1e-8) * TRADING_DAYS_PER_YEAR)
    for t in range(1, len(log_rets)):
        r = float(log_rets[t]) if np.isfinite(log_rets[t]) else 0.0
        ewma_var = (1.0 - alpha) * ewma_var + alpha * (r ** 2)
        out[t] = math.sqrt(max(ewma_var, 1e-8) * TRADING_DAYS_PER_YEAR)
    return out


def _m1_daily_mu_series(closes: np.ndarray) -> np.ndarray:
    log_c = np.log(np.maximum(closes, 1e-8))
    rets = np.diff(log_c)
    out = np.zeros(len(closes), dtype=np.float64)
    win = FIT_WINDOW_BARS - 1
    for t in range(1, len(closes)):
        s = max(0, t - win)
        out[t] = float(np.mean(rets[s:t])) * DRIFT_SHRINKAGE
    return out


def prepare_causal_index_frame(index_df: pd.DataFrame, master_dates: Sequence[str]) -> pd.DataFrame:
    """
    Align an index close series onto sorted stock session dates using strictly causal
    ffill(limit=3) with zero bfill, identical to Task 12.43 `_build_full_index_context`.
    """
    base = pd.DataFrame({"Date": list(master_dates)})
    col_date = "Date" if "Date" in index_df.columns else "date"
    col_close = "Close" if "Close" in index_df.columns else "close"
    g = index_df[[col_date, col_close]].copy()
    g.columns = ["Date", "Close"]
    g["Date"] = g["Date"].astype(str)
    g = g.drop_duplicates("Date").sort_values("Date")

    merged = base.merge(g, on="Date", how="left")
    merged["Close"] = pd.to_numeric(merged["Close"], errors="coerce").ffill(limit=3)
    c = merged["Close"].to_numpy(dtype=np.float64)
    log_c = np.log(np.where(c > 0, c, np.nan))
    lr1 = np.diff(log_c, prepend=np.nan)
    lr_s = pd.Series(lr1)
    log_c_s = pd.Series(log_c)

    sma50 = log_c_s.rolling(50, min_periods=30).mean()
    merged["idx_close"] = c
    merged["idx_lr1"] = lr1
    merged["idx_ret1"] = (log_c_s - log_c_s.shift(1)).to_numpy(dtype=np.float64)
    merged["idx_ret5"] = (log_c_s - log_c_s.shift(5)).to_numpy(dtype=np.float64)
    merged["idx_ret20"] = (log_c_s - log_c_s.shift(20)).to_numpy(dtype=np.float64)
    merged["idx_ret60"] = (log_c_s - log_c_s.shift(60)).to_numpy(dtype=np.float64)
    merged["idx_close_to_sma50"] = (log_c_s - sma50).to_numpy(dtype=np.float64)
    merged["idx_rv5_ann"] = np.sqrt((lr_s ** 2).rolling(5, min_periods=5).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
    merged["idx_rv20_ann"] = np.sqrt((lr_s ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
    return merged


def compute_single_stock_price_features(
    stock_df: pd.DataFrame,
    nifty_df: pd.DataFrame,
    vix_df: pd.DataFrame,
    sector_df: Optional[pd.DataFrame] = None,
    *,
    already_adjusted: bool = True,
) -> pd.DataFrame:
    """
    Compute the exact 76 Task 12.43 causal features on chronologically sorted stock OHLCV
    plus aligned NIFTY 50, India VIX, and mapped NSE sector index frames.

    Missing-value handling matches training:
      - Leading technical warmup NaNs are preserved loudly so callers verify `notna().all()`.
      - Volume NaNs -> 0.0 relative impulse (`vol_rel_20d`, `vol_ratio_5_20d`).
      - Sector context falls back to NIFTY 50 per-session values when unavailable or NaN.
      - Cross-sectional date ranks (`cs_rank_*`) default to neutral median `0.0` for
        single-stock live inference (preventing degenerate N=1 `+0.5` rank skew).
    """
    sdf = stock_df.sort_values("date" if "date" in stock_df.columns else "Date").reset_index(drop=True)
    dates = sdf["date" if "date" in sdf.columns else "Date"].astype(str).tolist()

    if already_adjusted:
        c = sdf["close" if "close" in sdf.columns else "Close"].to_numpy(dtype=np.float64)
        o = sdf["open" if "open" in sdf.columns else "Open"].to_numpy(dtype=np.float64)
        h = sdf["high" if "high" in sdf.columns else "High"].to_numpy(dtype=np.float64)
        l = sdf["low" if "low" in sdf.columns else "Low"].to_numpy(dtype=np.float64)
    else:
        c = sdf["Adj Close"].to_numpy(dtype=np.float64)
        close_raw = sdf["Close"].to_numpy(dtype=np.float64)
        adj_factor = np.where(close_raw > 1e-8, c / close_raw, 1.0)
        o = sdf["Open"].to_numpy(dtype=np.float64) * adj_factor
        h = sdf["High"].to_numpy(dtype=np.float64) * adj_factor
        l = sdf["Low"].to_numpy(dtype=np.float64) * adj_factor

    v_col = "volume" if "volume" in sdf.columns else "Volume"
    v = pd.to_numeric(sdf[v_col], errors="coerce").to_numpy(dtype=np.float64)

    log_c = np.log(np.maximum(c, 1e-8))
    log_c_s = pd.Series(log_c)
    lr1 = np.diff(log_c, prepend=np.nan)
    lr1_s = pd.Series(lr1)

    sma20 = compute_sma_series(c, 20)
    sma50 = compute_sma_series(c, 50)
    sma200 = compute_sma_series(c, 200)
    ema12 = compute_ema_series(c, 12)
    ema26 = compute_ema_series(c, 26)
    ema50 = compute_ema_series(c, 50)
    rsi14 = compute_rsi_series(c, 14)
    _, _, macd_hist = compute_macd_series(c, 12, 26, 9)
    bb_up, bb_mid, bb_lo = compute_bollinger_series(c, 20, 2.0)
    atr14 = compute_atr_series(h, l, c, 14)

    ewma_30_ann = _ewma_ann_series(lr1, span=EWMA_VOL_SPAN)
    ewma_daily_sig = ewma_30_ann / math.sqrt(TRADING_DAYS_PER_YEAR)

    rv_5d_ann = np.sqrt((lr1_s ** 2).rolling(5, min_periods=5).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
    rv_20d_ann = np.sqrt((lr1_s ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
    rv_60d_ann = np.sqrt((lr1_s ** 2).rolling(60, min_periods=60).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)

    neg_sq = np.where(np.isnan(lr1), np.nan, np.where(lr1 < 0.0, lr1 ** 2, 0.0))
    downside_rv_20d = np.sqrt(pd.Series(neg_sq).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)

    hl_sq = (np.log(np.maximum(h, 1e-8) / np.maximum(l, 1e-8))) ** 2
    parkinson_20 = np.sqrt(
        pd.Series(hl_sq).rolling(20, min_periods=20).mean() * (TRADING_DAYS_PER_YEAR / (4.0 * math.log(2.0)))
    ).to_numpy(dtype=np.float64)

    core_v20 = compute_volatility_series(c, 20)
    core_v60 = compute_volatility_series(c, 60)
    vol_ratio_20_60 = np.where(core_v60 > 1e-8, core_v20 / core_v60, np.nan)

    ret_1d = lr1
    ret_2d = (log_c_s - log_c_s.shift(2)).to_numpy(dtype=np.float64)
    ret_3d = (log_c_s - log_c_s.shift(3)).to_numpy(dtype=np.float64)
    ret_5d = (log_c_s - log_c_s.shift(5)).to_numpy(dtype=np.float64)
    ret_10d = (log_c_s - log_c_s.shift(10)).to_numpy(dtype=np.float64)
    ret_20d = (log_c_s - log_c_s.shift(20)).to_numpy(dtype=np.float64)
    ret_60d = (log_c_s - log_c_s.shift(60)).to_numpy(dtype=np.float64)
    ret_120d = (log_c_s - log_c_s.shift(120)).to_numpy(dtype=np.float64)

    high_20 = pd.Series(h).rolling(20, min_periods=20).max().to_numpy(dtype=np.float64)
    high_60 = pd.Series(h).rolling(60, min_periods=60).max().to_numpy(dtype=np.float64)
    low_20 = pd.Series(l).rolling(20, min_periods=20).min().to_numpy(dtype=np.float64)
    bb_span = np.where((bb_up - bb_lo) > 1e-8, bb_up - bb_lo, np.nan)
    hl_span = np.where((h - l) > 1e-8, h - l, np.nan)

    prev_c = pd.Series(c).shift(1).to_numpy(dtype=np.float64)
    overnight_gap = np.log(np.maximum(o, 1e-8) / np.maximum(prev_c, 1e-8))
    intraday_ret = np.log(np.maximum(c, 1e-8) / np.maximum(o, 1e-8))

    log_v = np.log1p(np.maximum(v, 0.0))
    vol_sma5 = pd.Series(log_v).rolling(5, min_periods=3).mean().to_numpy(dtype=np.float64)
    vol_sma20 = pd.Series(log_v).rolling(20, min_periods=10).mean().to_numpy(dtype=np.float64)
    vol_rel_20d = np.where(np.isnan(log_v) | np.isnan(vol_sma20), 0.0, log_v - vol_sma20)
    vol_ratio_5_20d = np.where(np.isnan(vol_sma5) | np.isnan(vol_sma20), 0.0, vol_sma5 - vol_sma20)
    pv_signed = np.sign(np.nan_to_num(ret_1d, 0.0)) * vol_rel_20d
    pv_impulse_5d = pd.Series(pv_signed).rolling(5, min_periods=5).mean().to_numpy(dtype=np.float64)

    dt_idx = pd.to_datetime(dates)
    dow_norm = (dt_idx.day_of_week.to_numpy(dtype=np.float64) - 2.0) / 2.0
    dom = dt_idx.day.to_numpy(dtype=np.int32)
    tom_flag = np.where((dom <= 4) | (dom >= 27), 1.0, 0.0)

    nifty_ctx = prepare_causal_index_frame(nifty_df, dates).rename(
        columns={
            "idx_lr1": "nifty_lr1",
            "idx_ret1": "nifty_ret_1d",
            "idx_ret5": "nifty_ret_5d",
            "idx_ret20": "nifty_ret_20d",
            "idx_ret60": "nifty_ret_60d",
            "idx_close_to_sma50": "nifty_close_to_sma50",
            "idx_rv5_ann": "nifty_rv_5d",
            "idx_rv20_ann": "nifty_rv_20d",
        }
    )[
        [
            "Date",
            "nifty_lr1",
            "nifty_ret_1d",
            "nifty_ret_5d",
            "nifty_ret_20d",
            "nifty_ret_60d",
            "nifty_close_to_sma50",
            "nifty_rv_5d",
            "nifty_rv_20d",
        ]
    ]

    vix_ctx = prepare_causal_index_frame(vix_df, dates)
    vix_c = pd.Series(vix_ctx["idx_close"])
    vix_log = np.log(np.maximum(vix_c, 1e-4))
    vix_mu252 = vix_c.rolling(252, min_periods=60).mean()
    vix_sd252 = vix_c.rolling(252, min_periods=60).std(ddof=1)
    vix_feats = pd.DataFrame(
        {
            "Date": vix_ctx["Date"],
            "vix_level": vix_c.to_numpy(dtype=np.float64) / 100.0,
            "vix_chg_1d": (vix_log - vix_log.shift(1)).to_numpy(dtype=np.float64),
            "vix_chg_5d": (vix_log - vix_log.shift(5)).to_numpy(dtype=np.float64),
            "vix_z_252": ((vix_c - vix_mu252) / np.maximum(vix_sd252, 1e-4)).to_numpy(dtype=np.float64),
        }
    )

    if sector_df is not None and not sector_df.empty:
        sec_ctx = prepare_causal_index_frame(sector_df, dates)[
            ["Date", "idx_ret5", "idx_ret20", "idx_rv20_ann"]
        ].rename(
            columns={
                "idx_ret5": "sector_ret_5d",
                "idx_ret20": "sector_ret_20d",
                "idx_rv20_ann": "sector_rv_20d",
            }
        )
    else:
        sec_ctx = nifty_ctx[["Date", "nifty_ret_5d", "nifty_ret_20d", "nifty_rv_20d"]].rename(
            columns={
                "nifty_ret_5d": "sector_ret_5d",
                "nifty_ret_20d": "sector_ret_20d",
                "nifty_rv_20d": "sector_rv_20d",
            }
        )

    frame = pd.DataFrame(
        {
            "Date": dates,
            "lr1": lr1,
            "ret_1d": ret_1d,
            "ret_2d": ret_2d,
            "ret_3d": ret_3d,
            "ret_5d": ret_5d,
            "z_ret_1d": np.clip(ret_1d / np.maximum(ewma_daily_sig, 1e-4), -6.0, 6.0),
            "z_ret_5d": np.clip(ret_5d / np.maximum(ewma_daily_sig * math.sqrt(5.0), 1e-4), -6.0, 6.0),
            "rev_1_5": ret_1d - 0.2 * ret_5d,
            "overnight_gap_1d": np.clip(overnight_gap, -0.25, 0.25),
            "intraday_ret_1d": np.clip(intraday_ret, -0.25, 0.25),
            "intraday_range_pct": (h - l) / np.maximum(c, 1e-8),
            "close_loc_in_range": np.where(np.isnan(hl_span), 0.5, (c - l) / hl_span),
            "ret_10d": ret_10d,
            "ret_20d": ret_20d,
            "ret_60d": ret_60d,
            "ret_120d": ret_120d,
            "mom_accel_5_20": ret_5d - 0.25 * ret_20d,
            "mom_20_60": ret_20d - (ret_60d / 3.0),
            "close_to_sma20": (c / np.where(sma20 > 1e-8, sma20, np.nan)) - 1.0,
            "close_to_sma50": (c / np.where(sma50 > 1e-8, sma50, np.nan)) - 1.0,
            "close_to_sma200": (c / np.where(sma200 > 1e-8, sma200, np.nan)) - 1.0,
            "ema12_to_ema26": (ema12 / np.where(ema26 > 1e-8, ema26, np.nan)) - 1.0,
            "ema26_to_ema50": (ema26 / np.where(ema50 > 1e-8, ema50, np.nan)) - 1.0,
            "pct_from_20d_high": (c / np.maximum(high_20, 1e-8)) - 1.0,
            "pct_from_60d_high": (c / np.maximum(high_60, 1e-8)) - 1.0,
            "pct_from_20d_low": (c / np.maximum(low_20, 1e-8)) - 1.0,
            "bb_pct_b": np.where(np.isnan(bb_span), 0.5, (c - bb_lo) / bb_span),
            "bb_width": (bb_up - bb_lo) / np.where(bb_mid > 1e-8, bb_mid, np.nan),
            "rsi_14_norm": (rsi14 - 50.0) / 50.0,
            "macd_hist_pct": macd_hist / np.maximum(c, 1e-8),
            "m1_daily_mu": _m1_daily_mu_series(c),
            "rv_5d_ann": rv_5d_ann,
            "rv_20d_ann": rv_20d_ann,
            "rv_60d_ann": rv_60d_ann,
            "ewma_30_ann": ewma_30_ann,
            "ewma_daily_sig": ewma_daily_sig,
            "parkinson_vol_20d": parkinson_20,
            "atr_pct_14": atr14 / np.maximum(c, 1e-8),
            "downside_rv_20d": downside_rv_20d,
            "vol_ratio_5_20": np.where(rv_20d_ann > 1e-6, rv_5d_ann / rv_20d_ann, 1.0),
            "vol_ratio_20_60": np.where(np.isnan(vol_ratio_20_60), 1.0, vol_ratio_20_60),
            "vol_rel_20d": vol_rel_20d,
            "vol_ratio_5_20d": vol_ratio_5_20d,
            "pv_impulse_5d": pv_impulse_5d,
            "day_of_week_norm": dow_norm,
            "turn_of_month_flag": tom_flag,
        }
    )

    frame = (
        frame.merge(nifty_ctx, on="Date", how="left")
        .merge(vix_feats, on="Date", how="left")
        .merge(sec_ctx, on="Date", how="left")
    )
    frame["sector_ret_5d"] = frame["sector_ret_5d"].fillna(frame["nifty_ret_5d"])
    frame["sector_ret_20d"] = frame["sector_ret_20d"].fillna(frame["nifty_ret_20d"])
    frame["sector_rv_20d"] = frame["sector_rv_20d"].fillna(frame["nifty_rv_20d"])

    frame["vrp_20d"] = frame["vix_level"] - frame["rv_20d_ann"]
    frame["vix_over_rv60"] = frame["vix_level"] / np.maximum(frame["rv_60d_ann"], 1e-3)
    frame["rel_vs_nifty_5d"] = frame["ret_5d"] - frame["nifty_ret_5d"]
    frame["rel_vs_nifty_20d"] = frame["ret_20d"] - frame["nifty_ret_20d"]
    frame["rel_vs_sector_5d"] = frame["ret_5d"] - frame["sector_ret_5d"]
    frame["rel_vs_sector_20d"] = frame["ret_20d"] - frame["sector_ret_20d"]

    cov60 = frame["lr1"].rolling(60, min_periods=40).cov(frame["nifty_lr1"])
    var60 = frame["nifty_lr1"].rolling(60, min_periods=40).var()
    beta60 = np.clip((cov60 / np.maximum(var60, 1e-8)).fillna(1.0).to_numpy(dtype=np.float64), 0.1, 2.2)
    frame["beta_nifty_60d"] = beta60
    frame["idio_ret_5d"] = frame["ret_5d"] - beta60 * frame["nifty_ret_5d"]
    frame["idio_ret_20d"] = frame["ret_20d"] - beta60 * frame["nifty_ret_20d"]

    # Neutral cross-sectional median rank (0.0) when evaluating single-stock live inference
    for cs_col in (
        "cs_rank_ret_1d",
        "cs_rank_ret_5d",
        "cs_rank_ret_20d",
        "cs_rank_ret_60d",
        "cs_rank_rel_sector_5d",
        "cs_rank_vol_20d",
        "cs_rank_rsi_14",
        "cs_rank_m1_mu",
    ):
        frame[cs_col] = 0.0

    return frame
