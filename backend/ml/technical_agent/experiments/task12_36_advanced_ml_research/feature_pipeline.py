"""
feature_pipeline.py
===================
Strictly causal feature engineering module for Task 12.36 Advanced ML Research.
Enforces:
  - Zero access to rows > MAX_ALLOWED_DEV_DATE ('2022-06-24').
  - Only causal lookback windows (<= t); zero centered/backward windows, zero bfill.
  - Causal index/VIX alignment using strictly ffill (no future lookup).
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

MAX_ALLOWED_DEV_DATE = "2022-06-24"
RANDOM_SEED = 42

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
    FIT_WINDOW_BARS,
)

ACQ_DIR = BACKEND_DIR / "ml" / "technical_agent" / "experiments" / "task12_8_multistock_acquisition"
ADJUSTED_CSV = ACQ_DIR / "processed" / "adjusted_stock_data.csv"
NSEI_CSV = ACQ_DIR / "raw" / "raw_NSEI.csv"
VIX_CSV = ACQ_DIR / "raw" / "raw_INDIAVIX.csv"
WF_PROTOCOL_CSV = (
    BACKEND_DIR
    / "ml"
    / "technical_agent"
    / "experiments"
    / "task12_13_final_protocol_lock"
    / "final_walk_forward_protocol.csv"
)

BASE_22_FEATURES = [
    "ret_1d",
    "ret_5d",
    "ret_10d",
    "ret_20d",
    "ret_60d",
    "vol_5d",
    "vol_20d",
    "vol_60d",
    "vol_ratio_20_60",
    "atr_pct_14",
    "close_to_sma20",
    "close_to_sma50",
    "close_to_sma200",
    "ema12_to_ema26",
    "ema26_to_ema50",
    "bb_pct_b",
    "bb_width",
    "rsi_14_norm",
    "macd_hist_pct",
    "vol_rel_20d",
    "intraday_range_pct",
    "close_loc_in_range",
]

EXPANDED_FEATURES = BASE_22_FEATURES + [
    # Additional causal price dynamics & range structure
    "ret_2d",
    "mom_accel_5_20",
    "pct_from_20d_high",
    "pct_from_20d_low",
    # Volatility clustering & change
    "vol_ratio_5_20",
    "vol20_chg_5d",
    # Price-volume flow
    "vol_ratio_5_20d",
    "pv_impulse_5d",
    # Causal broad market & cross-sectional cohort context (Nifty50, IndiaVIX, equal-weight cohort)
    "nifty_ret_5d",
    "nifty_ret_20d",
    "rel_vs_nifty_5d",
    "rel_vs_nifty_20d",
    "rel_vs_cohort_5d",
    "rel_vs_cohort_20d",
    "indiavix_z_252",
    "indiavix_chg_5d",
]


def _ewma_vol_series(log_rets: np.ndarray, span: int = 30) -> np.ndarray:
    alpha = 2.0 / (span + 1.0)
    out = np.full(len(log_rets), 0.015, dtype=np.float64)
    if len(log_rets) == 0:
        return out
    ewma_var = float(log_rets[0] ** 2)
    out[0] = max(math.sqrt(ewma_var), 1e-4)
    for t in range(1, len(log_rets)):
        ewma_var = (1.0 - alpha) * ewma_var + alpha * float(log_rets[t] ** 2)
        out[t] = max(math.sqrt(ewma_var), 1e-4)
    return out


def _m1_drift_series(closes: np.ndarray) -> np.ndarray:
    """Per-bar strictly causal M1 trailing log-return drift shrunk by DRIFT_SHRINKAGE."""
    log_c = np.log(np.maximum(closes, 1e-8))
    rets = np.diff(log_c)
    out = np.zeros(len(closes), dtype=np.float64)
    win = FIT_WINDOW_BARS - 1  # 252 daily returns matching FIT_WINDOW_BARS=253 closes
    for t in range(1, len(closes)):
        s = max(0, t - win)
        out[t] = float(np.mean(rets[s:t])) * DRIFT_SHRINKAGE
    return out


def _load_causal_market_context(master_dates: List[str]) -> pd.DataFrame:
    """Align Nifty50 and IndiaVIX onto stock calendar strictly via causal forward-fill (never bfill)."""
    ctx = pd.DataFrame({"Date": sorted(set(master_dates))})

    def _prep_index(csv_path: Path, val_name: str) -> pd.DataFrame:
        raw = pd.read_csv(csv_path)
        raw["Date"] = raw["Date"].astype(str).str[:10]
        raw = raw[raw["Date"] <= MAX_ALLOWED_DEV_DATE].copy()
        assert raw["Date"].max() <= MAX_ALLOWED_DEV_DATE
        px_col = "Adj Close" if "Adj Close" in raw.columns else "Close"
        raw[val_name] = pd.to_numeric(raw[px_col], errors="coerce")
        raw = raw[["Date", val_name]].dropna().drop_duplicates(subset=["Date"], keep="last")
        return raw.sort_values("Date")

    nsei = _prep_index(NSEI_CSV, "nifty_px")
    vix = _prep_index(VIX_CSV, "vix_px")

    ctx = ctx.merge(nsei, on="Date", how="left").merge(vix, on="Date", how="left")
    ctx["nifty_px"] = ctx["nifty_px"].ffill()
    ctx["vix_px"] = ctx["vix_px"].ffill()

    log_n = np.log(np.maximum(ctx["nifty_px"].to_numpy(dtype=np.float64), 1e-8))
    n5 = np.full(len(ctx), np.nan, dtype=np.float64)
    n20 = np.full(len(ctx), np.nan, dtype=np.float64)
    n5[5:] = log_n[5:] - log_n[:-5]
    n20[20:] = log_n[20:] - log_n[:-20]
    ctx["nifty_ret_5d"] = n5
    ctx["nifty_ret_20d"] = n20

    vx = ctx["vix_px"]
    vx_mean = vx.rolling(252, min_periods=60).mean()
    vx_std = vx.rolling(252, min_periods=60).std(ddof=1).replace(0.0, np.nan)
    ctx["indiavix_z_252"] = (vx - vx_mean) / vx_std
    ctx["indiavix_chg_5d"] = np.log(np.maximum(vx, 1e-4) / np.maximum(vx.shift(5), 1e-4))
    return ctx[["Date", "nifty_ret_5d", "nifty_ret_20d", "indiavix_z_252", "indiavix_chg_5d"]]


def build_approved_research_panel() -> Tuple[pd.DataFrame, Dict[str, Tuple[List[str], np.ndarray]]]:
    """
    Build strictly leak-free research panel for `Date <= '2022-06-24'`, containing
    base + expanded features, causal volatility/trend regime labels, and multi-horizon targets.
    """
    raw = pd.read_csv(ADJUSTED_CSV)
    dev = raw[raw["Date"].astype(str) <= MAX_ALLOWED_DEV_DATE].copy()
    assert dev["Date"].max() <= MAX_ALLOWED_DEV_DATE, "LEAKAGE VIOLATION: Date > 2022-06-24!"
    dev = dev.sort_values(["Symbol", "Date"]).reset_index(drop=True)

    symbols = sorted(dev["Symbol"].unique())
    master_dates = sorted(dev["Date"].astype(str).unique())
    mkt_ctx = _load_causal_market_context(master_dates)

    frames: List[pd.DataFrame] = []
    close_lookup: Dict[str, Tuple[List[str], np.ndarray]] = {}

    for sym in symbols:
        sdf = dev[dev["Symbol"] == sym].reset_index(drop=True)
        c = sdf["Adj_Close"].to_numpy(dtype=np.float64)
        h = sdf["Adj_High"].to_numpy(dtype=np.float64)
        l = sdf["Adj_Low"].to_numpy(dtype=np.float64)
        v = np.maximum(sdf["Adj_Volume"].to_numpy(dtype=np.float64), 0.0)
        dates = sdf["Date"].astype(str).tolist()
        close_lookup[sym] = (dates, c)

        log_c = np.log(np.maximum(c, 1e-8))
        log_rets_1 = np.diff(log_c, prepend=log_c[0])
        log_v = np.log1p(v)

        def _lag_ret(k: int) -> np.ndarray:
            arr = np.full(len(c), np.nan, dtype=np.float64)
            arr[k:] = log_c[k:] - log_c[:-k]
            return arr

        sma20 = compute_sma_series(c, 20)
        sma50 = compute_sma_series(c, 50)
        sma200 = compute_sma_series(c, 200)
        ema12 = compute_ema_series(c, 12)
        ema26 = compute_ema_series(c, 26)
        ema50 = compute_ema_series(c, 50)
        rsi14 = compute_rsi_series(c, 14)
        _, _, macd_hist = compute_macd_series(c, 12, 26, 9)
        bb_mid, bb_up, bb_lo = compute_bollinger_series(c, 20, 2.0)
        atr14 = compute_atr_series(h, l, c, 14)
        vol5 = compute_volatility_series(c, 5)
        vol20 = compute_volatility_series(c, 20)
        vol60 = compute_volatility_series(c, 60)

        vol_sma5 = compute_sma_series(log_v, 5)
        vol_sma20 = compute_sma_series(log_v, 20)
        bb_span = np.where((bb_up - bb_lo) > 1e-8, bb_up - bb_lo, np.nan)
        hl_span = np.where((h - l) > 1e-8, h - l, np.nan)

        roll20_hi = pd.Series(h).rolling(20, min_periods=20).max().to_numpy(dtype=np.float64)
        roll20_lo = pd.Series(l).rolling(20, min_periods=20).min().to_numpy(dtype=np.float64)
        vol20_s = pd.Series(vol20)
        pv_raw = pd.Series(np.sign(log_rets_1) * (log_v - pd.Series(vol_sma20))).rolling(5, min_periods=5).mean().to_numpy(dtype=np.float64)

        r5 = _lag_ret(5)
        r20 = _lag_ret(20)
        v_rel = log_v - vol_sma20

        # Causal 3-bucket volatility regime (`HIGH`, `NORMAL`, `LOW`) + 3-bucket trend regime (`UPWARD`, `DOWNWARD`, `SIDEWAYS`)
        vol_ratio = np.where(vol60 > 1e-8, vol20 / vol60, np.nan)
        vol_regime_3 = np.where(
            np.isnan(vol_ratio),
            "UNKNOWN",
            np.where(vol_ratio >= 1.25, "HIGH", np.where(vol_ratio <= 0.80, "LOW", "NORMAL")),
        )

        # Lightweight vectorised causal trend alignment at t using core.py definitions (SMA20/50/200 & EMA12/26 & RSI14)
        trend_bucket = []
        for idx_bar in range(len(c)):
            if idx_bar < 200:
                trend_bucket.append("UNKNOWN")
                continue
            cls_res = classify_historical_trend(
                {
                    "sma_20": float(sma20[idx_bar]),
                    "sma_50": float(sma50[idx_bar]),
                    "sma_200": float(sma200[idx_bar]),
                    "ema_12": float(ema12[idx_bar]),
                    "ema_26": float(ema26[idx_bar]),
                    "ema_50": float(ema50[idx_bar]),
                    "rsi_14": float(rsi14[idx_bar]),
                    "macd": float(ema12[idx_bar] - ema26[idx_bar]),
                    "macd_signal": float((ema12[idx_bar] - ema26[idx_bar]) - macd_hist[idx_bar]),
                    "return_20d": float(math.exp(r20[idx_bar]) - 1.0) if not np.isnan(r20[idx_bar]) else 0.0,
                },
                float(c[idx_bar]),
                idx_bar + 1,
            )["classification"]
            trend_bucket.append("SIDEWAYS" if cls_res == "MIXED" else cls_res)

        df_sym = pd.DataFrame(
            {
                "Date": dates,
                "Symbol": sym,
                "Adj_Close": c,
                "ewma_vol": _ewma_vol_series(log_rets_1, span=30),
                "m1_mu_daily": _m1_drift_series(c),
                "vol_regime_3": vol_regime_3,
                "trend_regime_3": trend_bucket,
                # Base 22 features
                "ret_1d": _lag_ret(1),
                "ret_5d": r5,
                "ret_10d": _lag_ret(10),
                "ret_20d": r20,
                "ret_60d": _lag_ret(60),
                "vol_5d": vol5,
                "vol_20d": vol20,
                "vol_60d": vol60,
                "vol_ratio_20_60": np.where(vol60 > 1e-8, vol20 / vol60, 1.0),
                "atr_pct_14": atr14 / np.maximum(c, 1e-8),
                "close_to_sma20": (c / np.where(sma20 > 1e-8, sma20, np.nan)) - 1.0,
                "close_to_sma50": (c / np.where(sma50 > 1e-8, sma50, np.nan)) - 1.0,
                "close_to_sma200": (c / np.where(sma200 > 1e-8, sma200, np.nan)) - 1.0,
                "ema12_to_ema26": (ema12 / np.where(ema26 > 1e-8, ema26, np.nan)) - 1.0,
                "ema26_to_ema50": (ema26 / np.where(ema50 > 1e-8, ema50, np.nan)) - 1.0,
                "bb_pct_b": (c - bb_lo) / bb_span,
                "bb_width": (bb_up - bb_lo) / np.where(bb_mid > 1e-8, bb_mid, np.nan),
                "rsi_14_norm": (rsi14 - 50.0) / 50.0,
                "macd_hist_pct": macd_hist / np.maximum(c, 1e-8),
                "vol_rel_20d": v_rel,
                "intraday_range_pct": (h - l) / np.maximum(c, 1e-8),
                "close_loc_in_range": np.where(np.isnan(hl_span), 0.5, (c - l) / hl_span),
                # Additional Phase B features
                "ret_2d": _lag_ret(2),
                "mom_accel_5_20": r5 - 0.25 * r20,
                "pct_from_20d_high": (c / np.maximum(roll20_hi, 1e-8)) - 1.0,
                "pct_from_20d_low": (c / np.maximum(roll20_lo, 1e-8)) - 1.0,
                "vol_ratio_5_20": np.where(vol20 > 1e-8, vol5 / vol20, 1.0),
                "vol20_chg_5d": (vol20_s / np.maximum(vol20_s.shift(5), 1e-8) - 1.0).to_numpy(dtype=np.float64),
                "vol_ratio_5_20d": vol_sma5 - vol_sma20,
                "pv_impulse_5d": pv_raw,
            }
        )

        for hz in (5, 21):
            t_close = sdf["Adj_Close"].shift(-hz)
            df_sym[f"target_close_{hz}"] = t_close
            df_sym[f"target_date_{hz}"] = sdf["Date"].astype(str).shift(-hz)
            df_sym[f"target_logret_{hz}"] = np.log(t_close / sdf["Adj_Close"])
            df_sym[f"target_dir_{hz}"] = (t_close > sdf["Adj_Close"]).astype(float)
            df_sym.loc[t_close.isna(), f"target_dir_{hz}"] = np.nan

        frames.append(df_sym)

    panel = pd.concat(frames, ignore_index=True)

    # Same-day cross-sectional cohort returns strictly using ret_5d & ret_20d at date t (zero future info!)
    cohort_stats = (
        panel.groupby("Date")[["ret_5d", "ret_20d"]]
        .mean()
        .rename(columns={"ret_5d": "cohort_ret_5d", "ret_20d": "cohort_ret_20d"})
        .reset_index()
    )
    panel = panel.merge(cohort_stats, on="Date", how="left").merge(mkt_ctx, on="Date", how="left")
    panel["rel_vs_nifty_5d"] = panel["ret_5d"] - panel["nifty_ret_5d"]
    panel["rel_vs_nifty_20d"] = panel["ret_20d"] - panel["nifty_ret_20d"]
    panel["rel_vs_cohort_5d"] = panel["ret_5d"] - panel["cohort_ret_5d"]
    panel["rel_vs_cohort_20d"] = panel["ret_20d"] - panel["cohort_ret_20d"]

    return panel, close_lookup
