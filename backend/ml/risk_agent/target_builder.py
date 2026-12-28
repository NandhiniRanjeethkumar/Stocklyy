"""
target_builder.py
=================
Leakage-safe forward target construction for Risk Analysis Agent horizons
h in {5, 21} trading sessions.

Targets per horizon h:
  - `target_date_h{h}`: exact calendar date of observation t + h (used for purging).
  - `target_cum_logret_h{h}`: ln(AdjClose_{t+h} / AdjClose_t)
  - `target_rv_ann_h{h}`: sqrt(252 / h * sum_{j=1..h} r_{t+j}^2)
  - `target_max_drawdown_h{h}`: worst peak-to-trough percentage drop over [t, t+h]
  - `target_downside_breach_2sigma_h{h}`: 1 if cum_logret < -1.96 * ewma_daily_vol_t * sqrt(h)
  - `target_loss_ge_5pct_h{h}`: 1 if exp(cum_logret) - 1 <= -0.05 else 0
  - `target_loss_ge_10pct_h{h}`: 1 if exp(cum_logret) - 1 <= -0.10 else 0
  - `target_dd_ge_10pct_h{h}`: 1 if target_max_drawdown <= -0.10 else 0

All future observations are strictly isolated into target tables (`target_builder.py`)
after historical causal features are computed; missing forward bars preserve NaN.
"""

from __future__ import annotations

import math
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from .config import HORIZONS, MAX_ALLOWED_DEV_DATE, TRADING_DAYS_PER_YEAR

Z_95 = 1.959963984540054


def build_forward_risk_targets(
    panel_df: pd.DataFrame,
    horizons: Tuple[int, ...] = HORIZONS,
) -> pd.DataFrame:
    """
    Construct strictly forward [t+1, ..., t+h] downside-risk targets per (Symbol, Date).
    Expects `ewma_30_ann` (computed causally <= t) for downside breach threshold baseline.
    """
    target_pieces: List[pd.DataFrame] = []

    for symbol, grp in panel_df.groupby("Symbol", sort=True):
        g = grp.sort_values("Date").reset_index(drop=True)
        n = len(g)
        dates = pd.to_datetime(g["Date"]).dt.strftime("%Y-%m-%d").to_numpy()
        adj = g["Adj Close"].to_numpy(dtype=np.float64)
        log_ret = g["log_ret_1d"].to_numpy(dtype=np.float64)
        ewma_ann = (
            g["ewma_30_ann"].to_numpy(dtype=np.float64)
            if "ewma_30_ann" in g.columns
            else np.full(n, np.nan, dtype=np.float64)
        )

        out = pd.DataFrame(
            {
                "Symbol": str(symbol),
                "Date": dates,
                "split_partition": (
                    g["split_partition"].to_numpy()
                    if "split_partition" in g.columns
                    else "UNKNOWN"
                ),
            }
        )

        for h in horizons:
            t_date = np.full(n, None, dtype=object)
            t_cum = np.full(n, np.nan, dtype=np.float64)
            t_rv = np.full(n, np.nan, dtype=np.float64)
            t_dd = np.full(n, np.nan, dtype=np.float64)
            t_breach = np.full(n, np.nan, dtype=np.float64)
            t_loss5 = np.full(n, np.nan, dtype=np.float64)
            t_loss10 = np.full(n, np.nan, dtype=np.float64)
            t_dd10 = np.full(n, np.nan, dtype=np.float64)

            for t in range(n - h):
                end_idx = t + h
                future_date = str(dates[end_idx])
                if future_date > MAX_ALLOWED_DEV_DATE:
                    continue
                p0 = adj[t]
                ph = adj[end_idx]
                fut_adj = adj[t : end_idx + 1]
                fut_rets = log_ret[t + 1 : end_idx + 1]

                if not (np.isfinite(p0) and p0 > 0 and np.isfinite(ph) and ph > 0):
                    continue
                if np.any(~np.isfinite(fut_adj)) or np.any(fut_adj <= 0):
                    continue
                if np.any(~np.isfinite(fut_rets)):
                    continue

                t_date[t] = future_date
                cum_ret = float(math.log(ph / p0))
                t_cum[t] = cum_ret

                # Future realised annualised volatility over [t+1..t+h]
                t_rv[t] = float(
                    math.sqrt(max(float(np.mean(fut_rets ** 2)), 0.0) * TRADING_DAYS_PER_YEAR)
                )

                # Maximum peak-to-trough drawdown encountered during future window [t..t+h]
                running_peak = np.maximum.accumulate(fut_adj)
                rel_dd = (fut_adj / running_peak) - 1.0
                max_dd = float(np.min(rel_dd))
                t_dd[t] = max_dd

                # Loss-threshold binary indicators
                simple_cum = math.exp(cum_ret) - 1.0
                t_loss5[t] = 1.0 if simple_cum <= -0.05 else 0.0
                t_loss10[t] = 1.0 if simple_cum <= -0.10 else 0.0
                t_dd10[t] = 1.0 if max_dd <= -0.10 else 0.0

                # Downside breach indicator against causal 95% EWMA tail threshold (-1.96 * sigma_h)
                if np.isfinite(ewma_ann[t]) and ewma_ann[t] > 0:
                    ewma_h_std = (ewma_ann[t] / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(h)
                    t_breach[t] = 1.0 if cum_ret < (-Z_95 * ewma_h_std) else 0.0

            out[f"target_date_h{h}"] = t_date
            out[f"target_cum_logret_h{h}"] = t_cum
            out[f"target_rv_ann_h{h}"] = t_rv
            out[f"target_max_drawdown_h{h}"] = t_dd
            out[f"target_downside_breach_2sigma_h{h}"] = t_breach
            out[f"target_loss_ge_5pct_h{h}"] = t_loss5
            out[f"target_loss_ge_10pct_h{h}"] = t_loss10
            out[f"target_dd_ge_10pct_h{h}"] = t_dd10

        target_pieces.append(out)

    return pd.concat(target_pieces, ignore_index=True)
