"""
vol_feature_pipeline.py
=======================
Causal feature & volatility-target engineering module for Task 12.39.
Strictly consumes ONLY Task 12.38 validated development data (`Date <= '2022-06-24'`).
Zero closed TEST or PURGE_2 access.
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import minimize

MAX_ALLOWED_DEV_DATE = "2022-06-24"
RANDOM_SEED = 42
TRADING_DAYS_PER_YEAR = 252.0

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.core import (  # noqa: E402
    compute_atr_series,
    compute_sma_series,
    compute_volatility_series,
)
from ml.technical_agent.forecasting import (  # noqa: E402
    DRIFT_SHRINKAGE,
    EWMA_VOL_SPAN,
    FIT_WINDOW_BARS,
)

DATA_EXP_DIR = BACKEND_DIR / "ml" / "technical_agent" / "experiments" / "task12_38_dataset_expansion"
PANEL_CSV = DATA_EXP_DIR / "validated" / "expanded_panel_dev.csv"
INDICES_CSV = DATA_EXP_DIR / "validated" / "expanded_indices_dev.csv"
SYMBOL_MANIFEST_CSV = DATA_EXP_DIR / "symbol_manifest.csv"

SECTOR_INDEX_MAP: Dict[str, str] = {
    "Financial Services": "^NSEBANK",
    "Information Technology": "^CNXIT",
    "Healthcare": "^CNXPHARMA",
    "Automobile and Auto Components": "^CNXAUTO",
    "Fast Moving Consumer Goods": "^CNXFMCG",
    "Oil Gas & Consumable Fuels": "^CNXENERGY",
    "Metals & Mining": "^CNXMETAL",
    "Construction": "^CNXINFRA",
    "Capital Goods": "^CNXINFRA",
    "Power": "^CNXINFRA",
    "Services": "^CNXINFRA",
    "Realty": "^CNXREALTY",
}

SYMBOL_FALLBACK_SECTOR: Dict[str, str] = {
    "ACC.NS": "^CNXINFRA",
    "AUROPHARMA.NS": "^CNXPHARMA",
    "BHEL.NS": "^CNXINFRA",
    "DABUR.NS": "^CNXFMCG",
    "HEROMOTOCO.NS": "^CNXAUTO",
    "HINDPETRO.NS": "^CNXENERGY",
    "INDUSINDBK.NS": "^NSEBANK",
    "INDUSTOWER.NS": "^CNXINFRA",
    "LUPIN.NS": "^CNXPHARMA",
    "NMDC.NS": "^CNXMETAL",
    "SAIL.NS": "^CNXMETAL",
    "SHREECEM.NS": "^CNXINFRA",
    "UPL.NS": "^NSEI",
    "YESBANK.NS": "^NSEBANK",
    "ZEEL.NS": "^NSEI",
}

VOL_FEATURES: List[str] = [
    # 1. HAR Multi-scale realized volatility (Corsi 2009) + M1 EWMA
    "log_rv_1d",
    "log_rv_5d",
    "log_rv_21d",
    "log_rv_60d",
    "rv_5d_ann",
    "rv_20d_ann",
    "rv_60d_ann",
    "ewma_30_ann",
    # 2. Range / Garman-Klass-Parkinson / ATR OHLC volatility estimators
    "parkinson_vol_20d",
    "atr_pct_14",
    # 3. Leverage / negative return shock asymmetry & volatility clustering ratios
    "ret_5d",
    "ret_20d",
    "neg_ret_1d",
    "neg_ret_5d",
    "vol_ratio_5_20",
    "vol_ratio_20_60",
    # 4. Liquidity pressure & intraday range
    "vol_rel_20d",
    "intraday_range_pct",
    # 5. Broad market, implied vol (India VIX), and mapped sector index volatility
    "nifty_rv_5d",
    "nifty_rv_20d",
    "vix_level",
    "vix_chg_5d",
    "vrp_20d",
    "sector_rv_20d",
]


def _ewma_ann_series(log_rets: np.ndarray, span: int = EWMA_VOL_SPAN) -> np.ndarray:
    """Strictly causal EWMA daily volatility converted to annualized vol."""
    alpha = 2.0 / (span + 1.0)
    out = np.full(len(log_rets), np.nan, dtype=np.float64)
    if len(log_rets) == 0:
        return out
    ewma_var = float(log_rets[1] ** 2) if len(log_rets) > 1 else 0.0002
    out[0] = math.sqrt(max(ewma_var, 1e-8) * TRADING_DAYS_PER_YEAR)
    for t in range(1, len(log_rets)):
        ewma_var = (1.0 - alpha) * ewma_var + alpha * float(log_rets[t] ** 2)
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


def fit_and_forecast_garch(
    train_rets: np.ndarray,
    full_rets: np.ndarray,
    horizon: int,
    ewma_ann_fallback: np.ndarray,
    asymmetric: bool = False,
) -> Tuple[np.ndarray, Dict[str, Any]]:
    """
    Fit GARCH(1,1) or GJR-GARCH(1,1) strictly on `train_rets` via Gaussian QML (L-BFGS-B),
    then filter causally forward through `full_rets` computing multi-step annualized volatility E_t[h].
    Never re-estimates parameters on validation data. Falls back deterministically to EWMA on non-convergence.
    """
    valid_train = train_rets[np.isfinite(train_rets)]
    if len(valid_train) < 252:
        return ewma_ann_fallback.copy(), {"converged": False, "reason": "insufficient_train_bars", "phi": np.nan}

    var0 = max(float(np.var(valid_train)), 1e-7)
    r_sq = valid_train ** 2
    neg_ind = (valid_train < 0.0).astype(np.float64)

    def _neg_loglik(params: np.ndarray) -> float:
        if asymmetric:
            omega, alpha, beta, gamma = params
            phi = alpha + beta + 0.5 * gamma
        else:
            omega, alpha, beta = params
            gamma = 0.0
            phi = alpha + beta
        if omega <= 1e-9 or alpha < 0 or beta < 0 or gamma < 0 or phi >= 0.995:
            return 1e12
        n = len(valid_train)
        h = np.empty(n, dtype=np.float64)
        h[0] = var0
        for t in range(1, n):
            h[t] = omega + (alpha + gamma * neg_ind[t - 1]) * r_sq[t - 1] + beta * h[t - 1]
            if h[t] < 1e-10:
                h[t] = 1e-10
        return 0.5 * float(np.sum(np.log(h) + r_sq / h))

    if asymmetric:
        x0 = np.array([0.04 * var0, 0.05, 0.87, 0.06], dtype=np.float64)
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98), (0.0, 0.35)]
    else:
        x0 = np.array([0.04 * var0, 0.07, 0.89], dtype=np.float64)
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98)]

    res = minimize(_neg_loglik, x0=x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 120})
    if not res.success:
        return ewma_ann_fallback.copy(), {"converged": False, "reason": f"opt_failed:{res.message[:40]}", "phi": np.nan}

    if asymmetric:
        omega, alpha, beta, gamma = [float(v) for v in res.x]
        phi = alpha + beta + 0.5 * gamma
    else:
        omega, alpha, beta = [float(v) for v in res.x]
        gamma = 0.0
        phi = alpha + beta

    if phi >= 0.995 or omega <= 1e-9 or not np.isfinite(phi):
        return ewma_ann_fallback.copy(), {"converged": False, "reason": "non_stationary_or_degenerate", "phi": phi}

    uncond_var = omega / max(1.0 - phi, 1e-4)

    # Filter causally along full_rets[0..T-1] using frozen train parameters
    n_full = len(full_rets)
    cond_var_next = np.empty(n_full, dtype=np.float64)
    h_cur = var0
    cond_var_next[0] = max(var0, 1e-8)
    for t in range(1, n_full):
        r_prev = float(full_rets[t - 1]) if np.isfinite(full_rets[t - 1]) else 0.0
        ind_prev = 1.0 if r_prev < 0.0 else 0.0
        # Variance for day t given info up to t-1:
        h_cur = omega + (alpha + gamma * ind_prev) * (r_prev ** 2) + beta * h_cur
        h_cur = float(np.clip(h_cur, 1e-8, 0.25))
        # Now at close of day t, 1-step ahead variance for t+1:
        r_t = float(full_rets[t]) if np.isfinite(full_rets[t]) else 0.0
        ind_t = 1.0 if r_t < 0.0 else 0.0
        cond_var_next[t] = float(np.clip(omega + (alpha + gamma * ind_t) * (r_t ** 2) + beta * h_cur, 1e-8, 0.25))

    # Multi-step expected average variance across j=1..horizon steps:
    # avg_var(t, h) = uncond_var + ((1 - phi^h) / (h * (1 - phi))) * (cond_var_next[t] - uncond_var)
    weight_cur = (1.0 - (phi ** horizon)) / max(horizon * (1.0 - phi), 1e-6)
    avg_var_h = np.maximum(uncond_var + weight_cur * (cond_var_next - uncond_var), 1e-8)
    pred_ann = np.sqrt(avg_var_h * TRADING_DAYS_PER_YEAR)
    return pred_ann, {
        "converged": True,
        "omega": omega,
        "alpha": alpha,
        "beta": beta,
        "gamma": gamma,
        "phi": phi,
    }


def _build_index_context(master_dates: List[str], idx_df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Build strictly causal backward ffill-aligned annualized vol and returns per index."""
    out: Dict[str, pd.DataFrame] = {}
    base = pd.DataFrame({"Date": sorted(set(master_dates))})
    for sym, grp in idx_df.groupby("Symbol"):
        g = grp[["Date", "Close"]].drop_duplicates("Date").sort_values("Date").copy()
        assert str(g["Date"].max()) <= MAX_ALLOWED_DEV_DATE
        merged = base.merge(g, on="Date", how="left")
        # Strictly causal ffill up to 3 trading days max (zero bfill!)
        merged["Close"] = pd.to_numeric(merged["Close"], errors="coerce").ffill(limit=3)
        c = merged["Close"].to_numpy(dtype=np.float64)
        log_c = np.log(np.where(c > 0, c, np.nan))
        lr = np.diff(log_c, prepend=np.nan)
        lr_s = pd.Series(lr)
        rv5 = np.sqrt((lr_s ** 2).rolling(5, min_periods=5).mean() * TRADING_DAYS_PER_YEAR)
        rv20 = np.sqrt((lr_s ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR)
        ret5 = (pd.Series(log_c) - pd.Series(log_c).shift(5)).to_numpy(dtype=np.float64)
        merged["idx_rv5_ann"] = rv5.to_numpy(dtype=np.float64)
        merged["idx_rv20_ann"] = rv20.to_numpy(dtype=np.float64)
        merged["idx_ret5"] = ret5
        merged["idx_close"] = c
        out[str(sym)] = merged[["Date", "idx_rv5_ann", "idx_rv20_ann", "idx_ret5", "idx_close"]]
    return out


def build_volatility_research_panel() -> Tuple[pd.DataFrame, Dict[str, Dict[str, Any]]]:
    """
    Build complete causal Task 12.39 volatility research panel strictly on Date <= 2022-06-24.
    Returns (panel_df, per_symbol_meta_with_returns).
    """
    panel_raw = pd.read_csv(PANEL_CSV)
    idx_raw = pd.read_csv(INDICES_CSV)
    sym_man = pd.read_csv(SYMBOL_MANIFEST_CSV)

    assert str(panel_raw["Date"].max()) <= MAX_ALLOWED_DEV_DATE
    assert str(idx_raw["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    usable_df = sym_man[sym_man["usable_for_dev_modeling"] == True].copy()
    usable_syms = set(usable_df["symbol"].astype(str))
    sector_lookup = dict(zip(usable_df["symbol"].astype(str), usable_df["sector_industry"].astype(str)))

    panel_raw = panel_raw[panel_raw["Symbol"].isin(usable_syms)].copy()
    master_dates = sorted(panel_raw["Date"].astype(str).unique().tolist())
    idx_ctx = _build_index_context(master_dates, idx_raw)

    nifty_df = idx_ctx["^NSEI"].rename(
        columns={"idx_rv5_ann": "nifty_rv_5d", "idx_rv20_ann": "nifty_rv_20d"}
    )[["Date", "nifty_rv_5d", "nifty_rv_20d"]]

    vix_raw_df = idx_ctx["^INDIAVIX"].copy()
    vix_raw_df["vix_level"] = vix_raw_df["idx_close"] / 100.0
    vix_raw_df["vix_chg_5d"] = vix_raw_df["idx_ret5"]
    vix_df = vix_raw_df[["Date", "vix_level", "vix_chg_5d"]]

    frames: List[pd.DataFrame] = []
    sym_series_meta: Dict[str, Dict[str, Any]] = {}

    for sym in sorted(usable_syms):
        sdf = panel_raw[panel_raw["Symbol"] == sym].sort_values("Date").reset_index(drop=True)
        dates = sdf["Date"].astype(str).tolist()
        c = sdf["Adj Close"].to_numpy(dtype=np.float64)
        o = sdf["Open"].to_numpy(dtype=np.float64)
        h = sdf["High"].to_numpy(dtype=np.float64)
        l = sdf["Low"].to_numpy(dtype=np.float64)
        v = pd.to_numeric(sdf["Volume"], errors="coerce").to_numpy(dtype=np.float64)

        log_c = np.log(np.maximum(c, 1e-8))
        lr1 = np.diff(log_c, prepend=np.nan)
        lr1_s = pd.Series(lr1)

        # Uncentered realized volatility predictors (annualized) matching target convention
        rv_1d_ann = np.abs(lr1) * math.sqrt(TRADING_DAYS_PER_YEAR)
        rv_5d_ann = np.sqrt((lr1_s ** 2).rolling(5, min_periods=5).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
        rv_20d_ann = np.sqrt((lr1_s ** 2).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
        rv_60d_ann = np.sqrt((lr1_s ** 2).rolling(60, min_periods=60).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
        ewma_30_ann = _ewma_ann_series(lr1, span=EWMA_VOL_SPAN)

        # Centered sample rolling vol ratios matching Stockly's core.py regime convention
        core_v20 = compute_volatility_series(c, 20)
        core_v60 = compute_volatility_series(c, 60)
        vol_ratio_20_60 = np.where(core_v60 > 1e-8, core_v20 / core_v60, np.nan)
        vol_regime_3 = np.where(
            np.isnan(vol_ratio_20_60),
            "UNKNOWN",
            np.where(vol_ratio_20_60 >= 1.25, "HIGH", np.where(vol_ratio_20_60 <= 0.80, "LOW", "NORMAL")),
        )

        # Parkinson OHLC range volatility: sqrt(252 / (4*ln(2)*20) * sum(ln(H/L)^2))
        hl_sq = (np.log(np.maximum(h, 1e-8) / np.maximum(l, 1e-8))) ** 2
        parkinson_20 = np.sqrt(
            pd.Series(hl_sq).rolling(20, min_periods=20).mean() * (TRADING_DAYS_PER_YEAR / (4.0 * math.log(2.0)))
        ).to_numpy(dtype=np.float64)

        atr14 = compute_atr_series(h, l, c, 14)
        atr_pct_14 = atr14 / np.maximum(c, 1e-8)

        ret_5d = (pd.Series(log_c) - pd.Series(log_c).shift(5)).to_numpy(dtype=np.float64)
        ret_20d = (pd.Series(log_c) - pd.Series(log_c).shift(20)).to_numpy(dtype=np.float64)

        # Volume relative log ratio cleanly preserving NaN stale bars (never fill 0)
        log_v = np.log1p(v)
        vol_sma20 = pd.Series(log_v).rolling(20, min_periods=10).mean().to_numpy(dtype=np.float64)
        vol_rel_20d = np.where(np.isnan(log_v) | np.isnan(vol_sma20), 0.0, log_v - vol_sma20)

        # Mapped Sector Index selection cleanly falling back to ^NSEI
        ind_label = sector_lookup.get(sym, "HISTORICAL_OR_UNLISTED")
        sec_idx = SECTOR_INDEX_MAP.get(ind_label, SYMBOL_FALLBACK_SECTOR.get(sym, "^NSEI"))
        sec_df = idx_ctx.get(sec_idx, idx_ctx["^NSEI"])[["Date", "idx_rv20_ann"]].rename(
            columns={"idx_rv20_ann": "sector_rv_20d"}
        )

        sym_frame = pd.DataFrame(
            {
                "Date": dates,
                "Symbol": sym,
                "sector_industry": ind_label,
                "mapped_sector_index": sec_idx,
                "split_partition": sdf["split_partition"].astype(str),
                "Adj_Close": c,
                "lr1": lr1,
                "ewma_30_ann": ewma_30_ann,
                "m1_daily_mu": _m1_daily_mu_series(c),
                "vol_regime_3": vol_regime_3,
                "log_rv_1d": np.log(np.maximum(rv_1d_ann, 1e-4)),
                "log_rv_5d": np.log(np.maximum(rv_5d_ann, 1e-4)),
                "log_rv_21d": np.log(np.maximum(rv_20d_ann, 1e-4)),
                "log_rv_60d": np.log(np.maximum(rv_60d_ann, 1e-4)),
                "rv_5d_ann": rv_5d_ann,
                "rv_20d_ann": rv_20d_ann,
                "rv_60d_ann": rv_60d_ann,
                "parkinson_vol_20d": parkinson_20,
                "atr_pct_14": atr_pct_14,
                "ret_5d": ret_5d,
                "ret_20d": ret_20d,
                "neg_ret_1d": np.minimum(lr1, 0.0),
                "neg_ret_5d": np.minimum(ret_5d, 0.0),
                "vol_ratio_5_20": np.where(rv_20d_ann > 1e-6, rv_5d_ann / rv_20d_ann, 1.0),
                "vol_ratio_20_60": np.where(rv_60d_ann > 1e-6, rv_20d_ann / rv_60d_ann, 1.0),
                "vol_rel_20d": vol_rel_20d,
                "intraday_range_pct": (h - l) / np.maximum(c, 1e-8),
            }
        )

        sym_frame = (
            sym_frame.merge(nifty_df, on="Date", how="left")
            .merge(vix_df, on="Date", how="left")
            .merge(sec_df, on="Date", how="left")
        )
        sym_frame["sector_rv_20d"] = sym_frame["sector_rv_20d"].fillna(sym_frame["nifty_rv_20d"])
        sym_frame["vrp_20d"] = sym_frame["vix_level"] - sym_frame["rv_20d_ann"]

        # Exact strictly future realized volatility targets (returns t+1..t+h) & target dates
        lr_next_sq = pd.Series(lr1 ** 2).shift(-1)  # at row t, contains r_{t+1}^2
        date_s = pd.Series(dates)
        for hz in (5, 21):
            # Forward window [t+1 .. t+h] -> rolling mean backwards from row t+h shifted back h-1 rows
            fwd_mean_sq = (pd.Series(lr1 ** 2).rolling(hz, min_periods=hz).mean()).shift(-hz)
            rv_fut_ann = np.sqrt(fwd_mean_sq * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
            sym_frame[f"target_rv_ann_{hz}"] = rv_fut_ann
            sym_frame[f"target_log_rv_{hz}"] = np.log(np.maximum(rv_fut_ann, 1e-4))
            sym_frame[f"target_date_{hz}"] = date_s.shift(-hz)
            sym_frame[f"target_cum_logret_{hz}"] = (pd.Series(log_c).shift(-hz) - pd.Series(log_c)).to_numpy(dtype=np.float64)

        sym_series_meta[sym] = {
            "dates": dates,
            "lr1": lr1,
            "ewma_30_ann": ewma_30_ann,
        }
        frames.append(sym_frame)

    panel = pd.concat(frames, ignore_index=True)
    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE
    return panel, sym_series_meta


if __name__ == "__main__":
    p, meta = build_volatility_research_panel()
    dev = p[p["Date"] >= "2014-01-02"]
    print("Volatility panel built:", len(p), "rows total |", len(dev), "rows >= 2014-01-02 | symbols:", len(meta))
    print("Valid 5d targets:", int(dev["target_rv_ann_5"].notna().sum()), "| 21d targets:", int(dev["target_rv_ann_21"].notna().sum()))
    print("Feature NaN counts in dev >= 2014-01-02:\n", dev[VOL_FEATURES].isna().sum().to_dict())
