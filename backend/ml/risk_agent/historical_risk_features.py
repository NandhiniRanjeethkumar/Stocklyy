"""
historical_risk_features.py
===========================
Deterministic, strictly causal (<= t) historical risk feature engineering.
Calculates volatility, downside semivolatility, drawdowns, recovery duration,
rolling market beta, downside beta, sector exposure, idiosyncratic volatility,
and volume / overnight-gap risk indicators.

Missing-value integrity:
  Whenever trailing history is shorter than the required lookback window or an
  index variance/session count threshold is unmet, the feature remains NaN rather
  than fabricating or back-filling placeholder values.
"""

from __future__ import annotations

import math
from typing import Dict, List

import numpy as np
import pandas as pd

from .config import TRADING_DAYS_PER_YEAR

EWMA_SPAN: int = 30

HISTORICAL_RISK_FEATURE_COLUMNS: List[str] = [
    # Realised & EWMA Volatility (annualised)
    "rv_20d_ann",
    "rv_60d_ann",
    "rv_252d_ann",
    "ewma_30_ann",
    "downside_semivol_20d_ann",
    "downside_semivol_60d_ann",
    "vol_ratio_20_60",
    # Drawdown & Recovery Duration (causal <= t)
    "hist_max_drawdown_to_date",
    "drawdown_52w_pct",
    "underwater_days_52w",
    "max_recovery_duration_to_date",
    "last_completed_recovery_days",
    # Market, Downside, Sector & Idiosyncratic Risk Exposure
    "beta_mkt_60d",
    "beta_mkt_252d",
    "downside_beta_60d",
    "downside_beta_252d",
    "sector_beta_60d",
    "sector_corr_60d",
    "sector_rv_20d_ann",
    "idiosyncratic_vol_60d_ann",
    "idiosyncratic_var_share_60d",
    # Volume & Overnight-Gap Risk
    "overnight_gap_1d",
    "overnight_gap_abs_mean_20d",
    "overnight_gap_max_abs_20d",
    "gap_down_ge2pct_count_20d",
    "vol_rel_20d",
    "amihud_illiq_20d",
    # Broad Market & Implied Volatility Context
    "nifty_rv_20d_ann",
    "vix_level",
    "vix_chg_5d",
    "vrp_20d",
]


def _causal_ewma_ann(log_rets: np.ndarray, span: int = EWMA_SPAN) -> np.ndarray:
    """Strictly causal EWMA volatility annualised by sqrt(252). First return is NaN."""
    n = len(log_rets)
    out = np.full(n, np.nan, dtype=np.float64)
    alpha = 2.0 / (span + 1.0)
    ewma_var = np.nan
    for t in range(n):
        r = log_rets[t]
        if not np.isfinite(r):
            continue
        r_sq = float(r * r)
        if not np.isfinite(ewma_var):
            ewma_var = r_sq
        else:
            ewma_var = (1.0 - alpha) * ewma_var + alpha * r_sq
        out[t] = math.sqrt(max(ewma_var, 1e-12) * TRADING_DAYS_PER_YEAR)
    return out


def _causal_drawdown_and_recovery(adj_close: np.ndarray) -> Dict[str, np.ndarray]:
    """
    Compute strictly causal expanding peak max drawdown, 52-week (252-bar) rolling
    peak drawdown, current underwater days, and historical recovery durations.
    Preserves NaN where history is insufficient (<20 bars for expanding DD,
    <252 bars for 52w DD).
    """
    n = len(adj_close)
    hist_max_dd = np.full(n, np.nan, dtype=np.float64)
    dd_52w = np.full(n, np.nan, dtype=np.float64)
    underwater_52w = np.full(n, np.nan, dtype=np.float64)
    max_recovery = np.full(n, np.nan, dtype=np.float64)
    last_completed_recovery = np.full(n, np.nan, dtype=np.float64)

    exp_peak = np.nan
    worst_dd_so_far = 0.0
    in_drawdown = False
    current_dd_days = 0
    best_recovery = 0
    last_rec = np.nan
    valid_obs = 0

    for t in range(n):
        p = adj_close[t]
        if not np.isfinite(p) or p <= 0:
            continue
        valid_obs += 1
        if not np.isfinite(exp_peak) or p >= exp_peak:
            if in_drawdown and current_dd_days > 0:
                last_rec = float(current_dd_days)
                if current_dd_days > best_recovery:
                    best_recovery = current_dd_days
            exp_peak = p
            in_drawdown = False
            current_dd_days = 0
        else:
            in_drawdown = True
            current_dd_days += 1

        cur_exp_dd = (p / exp_peak) - 1.0
        if cur_exp_dd < worst_dd_so_far:
            worst_dd_so_far = float(cur_exp_dd)

        if valid_obs >= 20:
            hist_max_dd[t] = worst_dd_so_far
            max_recovery[t] = float(max(best_recovery, current_dd_days))
            last_completed_recovery[t] = last_rec

    # Strictly causal 252-session rolling peak drawdown & underwater days since 52w high
    s_close = pd.Series(adj_close, dtype=np.float64)
    roll_peak_252 = s_close.rolling(252, min_periods=252).max().to_numpy()
    dd_52w = np.where(
        np.isfinite(roll_peak_252) & (roll_peak_252 > 0) & np.isfinite(adj_close),
        (adj_close / roll_peak_252) - 1.0,
        np.nan,
    )

    # Underwater duration within rolling 52w state: consecutive sessions below roll_peak_252
    uw_count = 0
    for t in range(n):
        if not np.isfinite(dd_52w[t]):
            uw_count = 0
            continue
        if dd_52w[t] < -1e-9:
            uw_count += 1
        else:
            uw_count = 0
        underwater_52w[t] = float(uw_count)

    return {
        "hist_max_drawdown_to_date": hist_max_dd,
        "drawdown_52w_pct": dd_52w,
        "underwater_days_52w": underwater_52w,
        "max_recovery_duration_to_date": max_recovery,
        "last_completed_recovery_days": last_completed_recovery,
    }


def _rolling_beta_and_idio(
    r_stock: np.ndarray,
    r_mkt: np.ndarray,
    window: int,
    min_periods: int,
    min_neg_obs: int,
) -> Dict[str, np.ndarray]:
    """
    Strictly causal rolling OLS beta, downside beta (r_mkt < 0),
    idiosyncratic annualised vol, and idiosyncratic variance share (1 - R^2).
    """
    n = len(r_stock)
    beta = np.full(n, np.nan, dtype=np.float64)
    down_beta = np.full(n, np.nan, dtype=np.float64)
    idio_vol = np.full(n, np.nan, dtype=np.float64)
    idio_share = np.full(n, np.nan, dtype=np.float64)

    for t in range(window - 1, n):
        start = t - window + 1
        xs = r_mkt[start : t + 1]
        ys = r_stock[start : t + 1]
        valid = np.isfinite(xs) & np.isfinite(ys)
        if int(valid.sum()) < min_periods:
            continue
        xv = xs[valid]
        yv = ys[valid]
        var_x = float(np.var(xv, ddof=1))
        var_y = float(np.var(yv, ddof=1))
        if var_x <= 1e-12 or not np.isfinite(var_x):
            continue
        cov_xy = float(np.cov(xv, yv, ddof=1)[0, 1])
        b = cov_xy / var_x
        beta[t] = b

        alpha_hat = float(np.mean(yv) - b * np.mean(xv))
        resid = yv - (alpha_hat + b * xv)
        var_eps = float(np.var(resid, ddof=1))
        idio_vol[t] = math.sqrt(max(var_eps, 0.0) * TRADING_DAYS_PER_YEAR)
        if var_y > 1e-12:
            idio_share[t] = float(np.clip(var_eps / var_y, 0.0, 1.0))

        neg_mask = xv < 0.0
        if int(neg_mask.sum()) >= min_neg_obs:
            x_neg = xv[neg_mask]
            y_neg = yv[neg_mask]
            var_xn = float(np.var(x_neg, ddof=1))
            if var_xn > 1e-12:
                down_beta[t] = float(np.cov(x_neg, y_neg, ddof=1)[0, 1] / var_xn)

    return {
        "beta": beta,
        "downside_beta": down_beta,
        "idio_vol": idio_vol,
        "idio_share": idio_share,
    }


def _build_index_lookup(indices_df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Create per-index Date-indexed lookup frames sorted chronologically with zero bfill."""
    lookup: Dict[str, pd.DataFrame] = {}
    for sym, grp in indices_df.groupby("Symbol"):
        g = grp.sort_values("Date").set_index("Date").copy()
        r = g["log_ret_1d"].astype(np.float64)
        g["idx_rv_20d_ann"] = np.sqrt((r ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR)
        lookup[str(sym)] = g
    return lookup


def compute_historical_risk_features(
    panel_df: pd.DataFrame,
    indices_df: pd.DataFrame,
    sector_map: Dict[str, str],
) -> pd.DataFrame:
    """
    Engineer all deterministic historical risk features across all equities in panel_df.
    Strictly uses observations <= t for every row (Symbol, Date).
    """
    idx_lookup = _build_index_lookup(indices_df)
    nifty_df = idx_lookup.get("^NSEI")
    vix_df = idx_lookup.get("^INDIAVIX")

    pieces: List[pd.DataFrame] = []

    for symbol, grp in panel_df.groupby("Symbol", sort=True):
        g = grp.sort_values("Date").reset_index(drop=True).copy()
        dates = pd.DatetimeIndex(g["Date"])
        r = g["log_ret_1d"].to_numpy(dtype=np.float64)
        adj = g["Adj Close"].to_numpy(dtype=np.float64)
        close_nom = g["Close"].to_numpy(dtype=np.float64)
        vol = g["Volume"].to_numpy(dtype=np.float64)
        gap = g["overnight_gap_1d"].to_numpy(dtype=np.float64)

        s_r = pd.Series(r, dtype=np.float64)
        s_r2 = s_r * s_r
        s_neg_r2 = pd.Series(np.where(np.isfinite(r), np.minimum(r, 0.0) ** 2, np.nan))

        # 1. Realised Volatility (20d, 60d, 252d) & Downside Semivolatility
        g["rv_20d_ann"] = np.sqrt(s_r2.rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR)
        g["rv_60d_ann"] = np.sqrt(s_r2.rolling(60, min_periods=60).mean() * TRADING_DAYS_PER_YEAR)
        g["rv_252d_ann"] = np.sqrt(s_r2.rolling(252, min_periods=252).mean() * TRADING_DAYS_PER_YEAR)
        g["ewma_30_ann"] = _causal_ewma_ann(r, span=EWMA_SPAN)

        g["downside_semivol_20d_ann"] = np.sqrt(
            s_neg_r2.rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR
        )
        g["downside_semivol_60d_ann"] = np.sqrt(
            s_neg_r2.rolling(60, min_periods=60).mean() * TRADING_DAYS_PER_YEAR
        )
        g["vol_ratio_20_60"] = np.where(
            g["rv_60d_ann"] > 1e-8, g["rv_20d_ann"] / g["rv_60d_ann"], np.nan
        )

        # 2. Drawdowns & Recovery Duration
        dd_dict = _causal_drawdown_and_recovery(adj)
        for k, arr in dd_dict.items():
            g[k] = arr

        # 3. Align Broad Market (^NSEI), India VIX (^INDIAVIX), and Sector Index causally
        if nifty_df is not None:
            r_mkt = nifty_df["log_ret_1d"].reindex(dates).to_numpy(dtype=np.float64)
            g["nifty_rv_20d_ann"] = nifty_df["idx_rv_20d_ann"].reindex(dates).to_numpy(dtype=np.float64)
        else:
            r_mkt = np.full(len(g), np.nan, dtype=np.float64)
            g["nifty_rv_20d_ann"] = np.nan

        if vix_df is not None:
            vix_close = vix_df["Close"].reindex(dates)
            g["vix_level"] = vix_close.to_numpy(dtype=np.float64)
            g["vix_chg_5d"] = (vix_close / vix_close.shift(5) - 1.0).to_numpy(dtype=np.float64)
            g["vrp_20d"] = np.where(
                np.isfinite(g["vix_level"]) & np.isfinite(g["rv_20d_ann"]),
                (g["vix_level"] / 100.0) - g["rv_20d_ann"],
                np.nan,
            )
        else:
            g["vix_level"] = np.nan
            g["vix_chg_5d"] = np.nan
            g["vrp_20d"] = np.nan

        b60 = _rolling_beta_and_idio(r, r_mkt, window=60, min_periods=60, min_neg_obs=15)
        b252 = _rolling_beta_and_idio(r, r_mkt, window=252, min_periods=252, min_neg_obs=60)
        g["beta_mkt_60d"] = b60["beta"]
        g["beta_mkt_252d"] = b252["beta"]
        g["downside_beta_60d"] = b60["downside_beta"]
        g["downside_beta_252d"] = b252["downside_beta"]
        g["idiosyncratic_vol_60d_ann"] = b60["idio_vol"]
        g["idiosyncratic_var_share_60d"] = b60["idio_share"]

        sec_sym = sector_map.get(str(symbol), "^NSEI")
        sec_df = idx_lookup.get(sec_sym, nifty_df)
        if sec_df is not None:
            r_sec = sec_df["log_ret_1d"].reindex(dates).to_numpy(dtype=np.float64)
            s_rsec = pd.Series(r_sec, dtype=np.float64)
            g["sector_rv_20d_ann"] = sec_df["idx_rv_20d_ann"].reindex(dates).to_numpy(dtype=np.float64)
            sec_out = _rolling_beta_and_idio(r, r_sec, window=60, min_periods=60, min_neg_obs=15)
            g["sector_beta_60d"] = sec_out["beta"]
            g["sector_corr_60d"] = s_r.rolling(60, min_periods=60).corr(s_rsec).to_numpy()
        else:
            g["sector_rv_20d_ann"] = np.nan
            g["sector_beta_60d"] = np.nan
            g["sector_corr_60d"] = np.nan

        # 4. Volume & Overnight-Gap Risk Indicators
        s_gap = pd.Series(gap, dtype=np.float64)
        g["overnight_gap_abs_mean_20d"] = s_gap.abs().rolling(20, min_periods=20).mean().to_numpy()
        g["overnight_gap_max_abs_20d"] = s_gap.abs().rolling(20, min_periods=20).max().to_numpy()
        g["gap_down_ge2pct_count_20d"] = (
            pd.Series(np.where(np.isfinite(gap), (gap <= -0.02).astype(float), np.nan))
            .rolling(20, min_periods=20)
            .sum()
            .to_numpy()
        )

        # Exclude stale_zero_vol_flag or Volume <= 0 from volume averages
        valid_vol = np.where((vol > 0) & np.isfinite(vol), vol, np.nan)
        s_vol = pd.Series(valid_vol, dtype=np.float64)
        vol_ma_20 = s_vol.rolling(20, min_periods=20).mean()
        g["vol_rel_20d"] = np.where(
            np.isfinite(valid_vol) & np.isfinite(vol_ma_20) & (vol_ma_20 > 0),
            valid_vol / vol_ma_20,
            np.nan,
        )

        # Amihud illiquidity: |r_t| / Rupee Turnover scaled by 1e6 for clean floating point scale
        rupee_turn = np.where(
            (vol > 0) & (close_nom > 0) & np.isfinite(r),
            close_nom * vol,
            np.nan,
        )
        daily_illiq = np.where(
            np.isfinite(rupee_turn) & (rupee_turn > 0),
            (np.abs(r) / rupee_turn) * 1e9,
            np.nan,
        )
        g["amihud_illiq_20d"] = pd.Series(daily_illiq).rolling(20, min_periods=20).mean().to_numpy()

        pieces.append(g)

    out_df = pd.concat(pieces, ignore_index=True)
    return out_df
