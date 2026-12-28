"""
price_feature_pipeline.py
=========================
Causal feature and multi-horizon target pipeline for Task 12.43 Genuine ML Stock Price Forecasting.

Governance & Causality Guarantees:
  - Reads ONLY Task 12.38 validated development datasets strictly `Date <= '2022-06-24'`.
  - ZERO access to PURGE_2 (`2022-06-27..2022-07-01`) or permanently closed TEST (`>= 2022-07-04`).
  - All rolling windows, moving averages, EWMA volatilities, rolling Nifty beta, index alignments,
    and cross-sectional date ranks use information strictly `<= t` (zero `bfill`, zero future bars).
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd

MAX_ALLOWED_DEV_DATE = "2022-06-24"
RANDOM_SEED = 42
TRADING_DAYS_PER_YEAR = 252.0

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.core import (  # noqa: E402
    classify_historical_trend,
    compute_atr_series,
    compute_bollinger_series,
    compute_ema_series,
    compute_macd_series,
    compute_rsi_series,
    compute_sma_series,
    compute_volatility_series,
)
from ml.technical_agent.forecasting import (  # noqa: E402
    DRIFT_SHRINKAGE,
    EWMA_VOL_SPAN,
    FIT_WINDOW_BARS,
)
from ml.technical_agent.experiments.task12_39_volatility_forecasting.vol_feature_pipeline import (  # noqa: E402
    DATA_EXP_DIR,
    INDICES_CSV,
    PANEL_CSV,
    SECTOR_INDEX_MAP,
    SYMBOL_FALLBACK_SECTOR,
    SYMBOL_MANIFEST_CSV,
    _ewma_ann_series,
    _m1_daily_mu_series,
)

ANCHOR_STEPS_1W = [1, 2, 3, 4, 5]
ANCHOR_STEPS_1M = [1, 5, 10, 15, 21]
ALL_TARGET_STEPS = sorted(set(ANCHOR_STEPS_1W + ANCHOR_STEPS_1M))  # [1, 2, 3, 4, 5, 10, 15, 21]

ORIGINAL_10_SYMBOLS = [
    "HDFCBANK.NS",
    "HINDUNILVR.NS",
    "ICICIBANK.NS",
    "INFY.NS",
    "ITC.NS",
    "LT.NS",
    "MARUTI.NS",
    "RELIANCE.NS",
    "SUNPHARMA.NS",
    "TCS.NS",
]

PRICE_FEATURES: List[str] = [
    # 1. Short-horizon returns, gaps & reversal structure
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
    # 2. Multi-scale trend, MA distances & oscillators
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
    # 3. Volatility, downside tail asymmetry & liquidity flow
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
    # 4. Macro Nifty50, India VIX, Sector Index & Rolling Causal Beta Context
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
    # 5. Point-in-time cross-sectional ranks (computed strictly within Date == t)
    "cs_rank_ret_1d",
    "cs_rank_ret_5d",
    "cs_rank_ret_20d",
    "cs_rank_ret_60d",
    "cs_rank_rel_sector_5d",
    "cs_rank_vol_20d",
    "cs_rank_rsi_14",
    "cs_rank_m1_mu",
    # 6. Deterministic calendar seasonality
    "day_of_week_norm",
    "turn_of_month_flag",
]


def _build_full_index_context(master_dates: List[str], idx_df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Build strictly causal index context tables aligned onto sorted NSE master_dates."""
    out: Dict[str, pd.DataFrame] = {}
    base = pd.DataFrame({"Date": sorted(set(master_dates))})
    for sym, grp in idx_df.groupby("Symbol"):
        g = grp[["Date", "Close"]].drop_duplicates("Date").sort_values("Date").copy()
        assert str(g["Date"].max()) <= MAX_ALLOWED_DEV_DATE, f"LEAKAGE in index {sym}"
        merged = base.merge(g, on="Date", how="left")
        # Causal forward-fill only (limit=3 trading sessions, zero bfill)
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
        out[str(sym)] = merged
    return out


def build_price_research_panel() -> Tuple[pd.DataFrame, Dict[str, Tuple[List[str], np.ndarray]], pd.DataFrame]:
    """
    Build strictly causal 77-equity feature & multi-horizon target panel (Date <= '2022-06-24').

    Returns:
      - panel: DataFrame with causal features, regime labels, and forward targets for k in ALL_TARGET_STEPS.
      - close_lookup: symbol -> (dates_list, adj_close_array) for exact baseline/M1 replay.
      - nifty_df_raw: full causal ^NSEI macro context series for optional market-timing models.
    """
    panel_raw = pd.read_csv(PANEL_CSV)
    idx_raw = pd.read_csv(INDICES_CSV)
    sym_man = pd.read_csv(SYMBOL_MANIFEST_CSV)

    assert str(panel_raw["Date"].max()) <= MAX_ALLOWED_DEV_DATE, "LEAKAGE: panel exceeds dev cutoff"
    assert str(idx_raw["Date"].max()) <= MAX_ALLOWED_DEV_DATE, "LEAKAGE: indices exceed dev cutoff"

    usable_df = sym_man[sym_man["usable_for_dev_modeling"] == True].copy()
    usable_syms = set(usable_df["symbol"].astype(str))
    sector_lookup = dict(zip(usable_df["symbol"].astype(str), usable_df["sector_industry"].astype(str)))

    panel_raw = panel_raw[panel_raw["Symbol"].isin(usable_syms)].copy()
    master_dates = sorted(panel_raw["Date"].astype(str).unique().tolist())
    idx_ctx = _build_full_index_context(master_dates, idx_raw)

    nifty_full = idx_ctx["^NSEI"].copy()
    nifty_df = nifty_full.rename(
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
    # Forward market returns strictly for Phase A / Factor Target diagnostics & training targets only (never features!)
    n_logc = pd.Series(np.log(np.where(nifty_full["idx_close"] > 0, nifty_full["idx_close"], np.nan)))
    nifty_tgt = pd.DataFrame({"Date": nifty_full["Date"]})
    for k in ALL_TARGET_STEPS:
        nifty_tgt[f"nifty_fwd_logret_{k}"] = (n_logc.shift(-k) - n_logc).to_numpy(dtype=np.float64)

    vix_raw = idx_ctx["^INDIAVIX"].copy()
    vix_c = pd.Series(vix_raw["idx_close"])
    vix_log = np.log(np.maximum(vix_c, 1e-4))
    vix_mu252 = vix_c.rolling(252, min_periods=60).mean()
    vix_sd252 = vix_c.rolling(252, min_periods=60).std(ddof=1)
    vix_df = pd.DataFrame(
        {
            "Date": vix_raw["Date"],
            "vix_level": vix_c.to_numpy(dtype=np.float64) / 100.0,
            "vix_chg_1d": (vix_log - vix_log.shift(1)).to_numpy(dtype=np.float64),
            "vix_chg_5d": (vix_log - vix_log.shift(5)).to_numpy(dtype=np.float64),
            "vix_z_252": ((vix_c - vix_mu252) / np.maximum(vix_sd252, 1e-4)).to_numpy(dtype=np.float64),
        }
    )

    frames: List[pd.DataFrame] = []
    close_lookup: Dict[str, Tuple[List[str], np.ndarray]] = {}

    for sym in sorted(usable_syms):
        sdf = panel_raw[panel_raw["Symbol"] == sym].sort_values("Date").reset_index(drop=True)
        dates = sdf["Date"].astype(str).tolist()
        c = sdf["Adj Close"].to_numpy(dtype=np.float64)
        close_raw = sdf["Close"].to_numpy(dtype=np.float64)
        # Apply corporate-action adjustment ratio consistently to O/H/L so splits don't create false gaps
        adj_factor = np.where(close_raw > 1e-8, c / close_raw, 1.0)
        o = sdf["Open"].to_numpy(dtype=np.float64) * adj_factor
        h = sdf["High"].to_numpy(dtype=np.float64) * adj_factor
        l = sdf["Low"].to_numpy(dtype=np.float64) * adj_factor
        v = pd.to_numeric(sdf["Volume"], errors="coerce").to_numpy(dtype=np.float64)

        close_lookup[sym] = (dates, c)

        log_c = np.log(np.maximum(c, 1e-8))
        log_c_s = pd.Series(log_c)
        lr1 = np.diff(log_c, prepend=np.nan)
        lr1_s = pd.Series(lr1)

        # Core canonical causal technical indicators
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

        core_v20 = compute_volatility_series(c, 20)
        core_v60 = compute_volatility_series(c, 60)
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

        vol_ratio_20_60 = np.where(core_v60 > 1e-8, core_v20 / core_v60, np.nan)
        vol_regime_3 = np.where(
            np.isnan(vol_ratio_20_60),
            "UNKNOWN",
            np.where(vol_ratio_20_60 >= 1.25, "HIGH", np.where(vol_ratio_20_60 <= 0.80, "LOW", "NORMAL")),
        )

        # Causal Trend Regime (same logic as core.classify_historical_trend, vectorized safely)
        trend_reg = np.full(len(c), "UNKNOWN", dtype=object)
        for idx_i in range(len(c)):
            if np.isfinite(sma20[idx_i]) and np.isfinite(sma50[idx_i]):
                if np.isfinite(sma200[idx_i]):
                    if c[idx_i] > sma50[idx_i] > sma200[idx_i]:
                        trend_reg[idx_i] = "UPWARD"
                    elif c[idx_i] < sma50[idx_i] < sma200[idx_i]:
                        trend_reg[idx_i] = "DOWNWARD"
                    else:
                        trend_reg[idx_i] = "SIDEWAYS"
                else:
                    if c[idx_i] > sma20[idx_i] > sma50[idx_i]:
                        trend_reg[idx_i] = "UPWARD"
                    elif c[idx_i] < sma20[idx_i] < sma50[idx_i]:
                        trend_reg[idx_i] = "DOWNWARD"
                    else:
                        trend_reg[idx_i] = "SIDEWAYS"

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

        log_v = np.log1p(v)
        vol_sma5 = pd.Series(log_v).rolling(5, min_periods=3).mean().to_numpy(dtype=np.float64)
        vol_sma20 = pd.Series(log_v).rolling(20, min_periods=10).mean().to_numpy(dtype=np.float64)
        vol_rel_20d = np.where(np.isnan(log_v) | np.isnan(vol_sma20), 0.0, log_v - vol_sma20)
        vol_ratio_5_20d = np.where(np.isnan(vol_sma5) | np.isnan(vol_sma20), 0.0, vol_sma5 - vol_sma20)
        pv_signed = np.sign(np.nan_to_num(ret_1d, 0.0)) * vol_rel_20d
        pv_impulse_5d = pd.Series(pv_signed).rolling(5, min_periods=5).mean().to_numpy(dtype=np.float64)

        ind_label = sector_lookup.get(sym, "HISTORICAL_OR_UNLISTED")
        sec_idx = SECTOR_INDEX_MAP.get(ind_label, SYMBOL_FALLBACK_SECTOR.get(sym, "^NSEI"))
        sec_df = idx_ctx.get(sec_idx, idx_ctx["^NSEI"])[
            ["Date", "idx_ret5", "idx_ret20", "idx_rv20_ann"]
        ].rename(
            columns={
                "idx_ret5": "sector_ret_5d",
                "idx_ret20": "sector_ret_20d",
                "idx_rv20_ann": "sector_rv_20d",
            }
        )

        # Deterministic calendar signals
        dt_idx = pd.to_datetime(dates)
        dow_norm = (dt_idx.day_of_week.to_numpy(dtype=np.float64) - 2.0) / 2.0
        dom = dt_idx.day.to_numpy(dtype=np.int32)
        tom_flag = np.where((dom <= 4) | (dom >= 27), 1.0, 0.0)

        sym_frame = pd.DataFrame(
            {
                "Date": dates,
                "Symbol": sym,
                "sector_industry": ind_label,
                "mapped_sector_index": sec_idx,
                "split_partition": sdf["split_partition"].astype(str),
                "Adj_Close": c,
                "lr1": lr1,
                "vol_regime_3": vol_regime_3,
                "trend_regime_3": trend_reg,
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

        sym_frame = (
            sym_frame.merge(nifty_df, on="Date", how="left")
            .merge(nifty_tgt, on="Date", how="left")
            .merge(vix_df, on="Date", how="left")
            .merge(sec_df, on="Date", how="left")
        )
        sym_frame["sector_ret_5d"] = sym_frame["sector_ret_5d"].fillna(sym_frame["nifty_ret_5d"])
        sym_frame["sector_ret_20d"] = sym_frame["sector_ret_20d"].fillna(sym_frame["nifty_ret_20d"])
        sym_frame["sector_rv_20d"] = sym_frame["sector_rv_20d"].fillna(sym_frame["nifty_rv_20d"])

        sym_frame["vrp_20d"] = sym_frame["vix_level"] - sym_frame["rv_20d_ann"]
        sym_frame["vix_over_rv60"] = sym_frame["vix_level"] / np.maximum(sym_frame["rv_60d_ann"], 1e-3)
        sym_frame["rel_vs_nifty_5d"] = sym_frame["ret_5d"] - sym_frame["nifty_ret_5d"]
        sym_frame["rel_vs_nifty_20d"] = sym_frame["ret_20d"] - sym_frame["nifty_ret_20d"]
        sym_frame["rel_vs_sector_5d"] = sym_frame["ret_5d"] - sym_frame["sector_ret_5d"]
        sym_frame["rel_vs_sector_20d"] = sym_frame["ret_20d"] - sym_frame["sector_ret_20d"]

        # Strictly causal 60-day rolling market beta against ^NSEI (`<= t`)
        cov60 = sym_frame["lr1"].rolling(60, min_periods=40).cov(sym_frame["nifty_lr1"])
        var60 = sym_frame["nifty_lr1"].rolling(60, min_periods=40).var()
        beta60 = np.clip((cov60 / np.maximum(var60, 1e-8)).fillna(1.0).to_numpy(dtype=np.float64), 0.1, 2.2)
        sym_frame["beta_nifty_60d"] = beta60
        sym_frame["idio_ret_5d"] = sym_frame["ret_5d"] - beta60 * sym_frame["nifty_ret_5d"]
        sym_frame["idio_ret_20d"] = sym_frame["ret_20d"] - beta60 * sym_frame["nifty_ret_20d"]

        # Strictly causal future targets for k in [1, 2, 3, 4, 5, 10, 15, 21]
        date_s = pd.Series(dates)
        for k in ALL_TARGET_STEPS:
            fut_c = pd.Series(c).shift(-k).to_numpy(dtype=np.float64)
            fut_logret = (log_c_s.shift(-k) - log_c_s).to_numpy(dtype=np.float64)
            sym_frame[f"target_close_{k}"] = fut_c
            sym_frame[f"target_date_{k}"] = date_s.shift(-k).to_numpy()
            sym_frame[f"target_logret_{k}"] = fut_logret
            sym_frame[f"target_zret_{k}"] = fut_logret / np.maximum(ewma_daily_sig * math.sqrt(k), 1e-4)
            sym_frame[f"target_excess_nifty_{k}"] = fut_logret - beta60 * sym_frame[f"nifty_fwd_logret_{k}"].to_numpy(dtype=np.float64)

        frames.append(sym_frame)

    panel = pd.concat(frames, ignore_index=True)

    # Strictly point-in-time cross-sectional ranks computed ONLY within each single Date t
    rank_sources = {
        "cs_rank_ret_1d": "ret_1d",
        "cs_rank_ret_5d": "ret_5d",
        "cs_rank_ret_20d": "ret_20d",
        "cs_rank_ret_60d": "ret_60d",
        "cs_rank_rel_sector_5d": "rel_vs_sector_5d",
        "cs_rank_vol_20d": "rv_20d_ann",
        "cs_rank_rsi_14": "rsi_14_norm",
        "cs_rank_m1_mu": "m1_daily_mu",
    }
    for out_col, src_col in rank_sources.items():
        panel[out_col] = panel.groupby("Date")[src_col].rank(pct=True, method="average") - 0.5
        panel[out_col] = panel[out_col].fillna(0.0)

    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE, "LEAKAGE: Final panel exceeded cutoff"
    return panel, close_lookup, nifty_df
