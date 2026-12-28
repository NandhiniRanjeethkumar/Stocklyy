"""
run_walk_forward_validation.py
==============================
Phase E chronological walk-forward forecasting evaluation strictly inside
approved development/validation boundaries (Date <= 2022-06-24).
NEVER loads or accesses PURGE_2 (2022-06-27..2022-07-01) or permanently closed
TEST data (2022-07-04..2023-12-29).
"""

from __future__ import annotations

import math
import os
from typing import Any, Dict, List, Tuple
import numpy as np
import pandas as pd

MAX_ALLOWED_DEV_DATE = "2022-06-24"

REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..")
)
ADJUSTED_CSV = os.path.join(
    REPO_ROOT,
    "backend",
    "ml",
    "technical_agent",
    "experiments",
    "task12_8_multistock_acquisition",
    "processed",
    "adjusted_stock_data.csv",
)
WF_PROTOCOL_CSV = os.path.join(
    REPO_ROOT,
    "backend",
    "ml",
    "technical_agent",
    "experiments",
    "task12_13_final_protocol_lock",
    "final_walk_forward_protocol.csv",
)


def _ewma_vol(log_rets: np.ndarray, span: int = 30) -> float:
    if len(log_rets) < 10:
        return float(np.std(log_rets, ddof=1)) if len(log_rets) > 1 else 0.015
    lam = 1.0 - 2.0 / (span + 1.0)
    w = np.array([(1.0 - lam) * (lam ** i) for i in range(len(log_rets) - 1, -1, -1)], dtype=float)
    w /= w.sum()
    var = float(np.sum(w * (log_rets ** 2)))
    return max(math.sqrt(var), 1e-4)


def forecast_naive(hist_closes: np.ndarray, horizon: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """B0: Naive Persistence point = P_t; interval bounds from trailing log-return volatility."""
    last = float(hist_closes[-1])
    log_rets = np.diff(np.log(hist_closes[-min(len(hist_closes), 253):]))
    sig = _ewma_vol(log_rets, span=30)
    steps = np.arange(1, horizon + 1, dtype=float)
    pts = np.full(horizon, last, dtype=float)
    s = sig * np.sqrt(steps)
    l80 = last * np.exp(-1.28155 * s)
    u80 = last * np.exp(+1.28155 * s)
    l95 = last * np.exp(-1.95996 * s)
    u95 = last * np.exp(+1.95996 * s)
    return pts, l80, u80, l95, u95


def forecast_moving_average(hist_closes: np.ndarray, horizon: int) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """B1: Mean-reverting anchor toward trailing SMA(20) smoothed with EWMA volatility bounds."""
    last = float(hist_closes[-1])
    sma20 = float(np.mean(hist_closes[-min(len(hist_closes), 20):]))
    log_rets = np.diff(np.log(hist_closes[-min(len(hist_closes), 253):]))
    sig = _ewma_vol(log_rets, span=30)
    steps = np.arange(1, horizon + 1, dtype=float)
    # Smooth half-life decay from spot price toward trailing 20-day mean
    decay = np.exp(-steps / 10.0)
    pts = sma20 + (last - sma20) * decay
    s = sig * np.sqrt(steps)
    l80 = pts * np.exp(-1.28155 * s)
    u80 = pts * np.exp(+1.28155 * s)
    l95 = pts * np.exp(-1.95996 * s)
    u95 = pts * np.exp(+1.95996 * s)
    return pts, l80, u80, l95, u95


def forecast_shrunk_drift(
    hist_closes: np.ndarray,
    horizon: int,
    shrinkage: float = 0.25,
    scale_80: float = 1.0,
    scale_95: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """M1: Shrunk Log-Return Drift + EWMA-Volatility + causal conformal multiplier."""
    last = float(hist_closes[-1])
    win = hist_closes[-min(len(hist_closes), 253):]
    log_rets = np.diff(np.log(win))
    mu = float(np.mean(log_rets)) * shrinkage if len(log_rets) > 0 else 0.0
    sig = _ewma_vol(log_rets, span=30)

    steps = np.arange(1, horizon + 1, dtype=float)
    center_log = np.log(last) + steps * mu
    pts = np.exp(center_log)
    s = sig * np.sqrt(steps)
    l80 = np.exp(center_log - 1.28155 * scale_80 * s)
    u80 = np.exp(center_log + 1.28155 * scale_80 * s)
    l95 = np.exp(center_log - 1.95996 * scale_95 * s)
    u95 = np.exp(center_log + 1.95996 * scale_95 * s)
    return pts, l80, u80, l95, u95


def forecast_damped_holt(
    hist_closes: np.ndarray,
    horizon: int,
    alpha: float = 0.30,
    beta: float = 0.06,
    phi: float = 0.88,
    scale_80: float = 1.0,
    scale_95: float = 1.0,
) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """M2: Bounded Damped Holt Exponential Smoothing (ETS(A,Ad,N)) on log(P_t)."""
    win = hist_closes[-min(len(hist_closes), 253):]
    y = np.log(win)
    level = float(y[0])
    trend = float(y[min(5, len(y) - 1)] - y[0]) / max(1, min(5, len(y) - 1))
    residuals = []
    for t in range(1, len(y)):
        pred = level + phi * trend
        residuals.append(float(y[t] - pred))
        new_level = alpha * float(y[t]) + (1.0 - alpha) * pred
        new_trend = beta * (new_level - level) + (1.0 - beta) * phi * trend
        level, trend = new_level, new_trend

    sig = _ewma_vol(np.array(residuals[-126:], dtype=float), span=30)
    steps = np.arange(1, horizon + 1, dtype=float)
    phi_sums = np.array([sum(phi ** j for j in range(1, int(k) + 1)) for k in steps], dtype=float)
    center_log = level + phi_sums * trend
    pts = np.exp(center_log)
    s = sig * np.sqrt(steps)
    l80 = np.exp(center_log - 1.28155 * scale_80 * s)
    u80 = np.exp(center_log + 1.28155 * scale_80 * s)
    l95 = np.exp(center_log - 1.95996 * scale_95 * s)
    u95 = np.exp(center_log + 1.95996 * scale_95 * s)
    return pts, l80, u80, l95, u95


def _causal_conformal_scales(
    hist_closes: np.ndarray,
    horizon: int,
    base_fn,
    max_calib: int = 30,
) -> Tuple[float, float]:
    """
    Strictly causal calibration: looks only backward at origins o where o + horizon < len(hist_closes),
    measuring normalized abs log errors |log(P_{o+h}) - log(Phat_{o+h})| / (sig_o * sqrt(h)).
    """
    n = len(hist_closes)
    min_fit = 126
    if n < min_fit + horizon + 10:
        return 1.0, 1.0

    start_o = max(min_fit, n - horizon - max_calib * horizon)
    norm_errs: List[float] = []
    for o in range(start_o, n - horizon, max(1, horizon)):
        sub = hist_closes[: o + 1]
        pts, l80, u80, _, _ = base_fn(sub, horizon)
        pred_h = float(pts[-1])
        half_w = max(math.log(max(float(u80[-1]), 1e-6) / max(float(l80[-1]), 1e-6)) / (2.0 * 1.28155), 1e-5)
        actual_h = float(hist_closes[o + horizon])
        norm_errs.append(abs(math.log(actual_h / pred_h)) / half_w)

    if len(norm_errs) < 8:
        return 1.0, 1.0
    q80 = float(np.quantile(norm_errs, 0.80)) / 1.28155
    q95 = float(np.quantile(norm_errs, 0.95)) / 1.95996
    # Bounded safety multipliers prevent wild collapse or degenerate explosions
    return float(np.clip(q80, 0.75, 1.85)), float(np.clip(q95, 0.75, 2.10))


def run_tournament() -> Dict[str, Any]:
    raw = pd.read_csv(ADJUSTED_CSV, usecols=["Date", "Symbol", "Adj_Close"])
    dev = raw[raw["Date"] <= MAX_ALLOWED_DEV_DATE].copy()
    assert dev["Date"].max() <= MAX_ALLOWED_DEV_DATE, "GOVERNANCE VIOLATION: Post-cutoff data accessed!"
    dev = dev.sort_values(["Symbol", "Date"]).reset_index(drop=True)

    folds_df = pd.read_csv(WF_PROTOCOL_CSV)
    symbols = sorted(dev["Symbol"].unique())

    def _run_m1(hc: np.ndarray, h: int):
        s80, s95 = _causal_conformal_scales(
            hc, h, lambda sub, hz: forecast_shrunk_drift(sub, hz, 0.25, 1.0, 1.0)
        )
        return forecast_shrunk_drift(hc, h, 0.25, s80, s95)

    def _run_m2(hc: np.ndarray, h: int):
        s80, s95 = _causal_conformal_scales(
            hc, h, lambda sub, hz: forecast_damped_holt(sub, hz, 0.30, 0.06, 0.88, 1.0, 1.0)
        )
        return forecast_damped_holt(hc, h, 0.30, 0.06, 0.88, s80, s95)

    methods = {
        "B0_Naive_Persistence": lambda hc, h: forecast_naive(hc, h),
        "B1_Moving_Avg_MeanRev": lambda hc, h: forecast_moving_average(hc, h),
        "M1_Shrunk_LogDrift_Conformal": _run_m1,
        "M2_Damped_Holt_Conformal": _run_m2,
    }

    records: List[Dict[str, Any]] = []
    for sym in symbols:
        sdf = dev[dev["Symbol"] == sym].reset_index(drop=True)
        dates = sdf["Date"].tolist()
        closes = sdf["Adj_Close"].to_numpy(dtype=float)
        # Pre-compute strictly backward 20D/60D vol ratios at each date
        log_rets = np.diff(np.log(closes), prepend=np.log(closes[0]))

        for _, frow in folds_df.iterrows():
            fold_name = str(frow["fold_name"])
            val_start = str(frow["val_start_date"])
            val_end = min(str(frow["val_end_date"]), MAX_ALLOWED_DEV_DATE)

            val_indices = [i for i, d in enumerate(dates) if val_start <= d <= val_end]
            if not val_indices:
                continue

            for h in (5, 21):
                # Non-overlapping origins spaced by h strictly ensuring target i+h falls inside fold
                for o_idx in range(val_indices[0], val_indices[-1] - h + 1, h):
                    if o_idx < 252:
                        continue
                    t_idx = o_idx + h
                    if dates[t_idx] > val_end:
                        continue

                    hist_closes = closes[: o_idx + 1]
                    actual_h = float(closes[t_idx])
                    spot = float(hist_closes[-1])

                    # Regime at origin (strictly backward <= o_idx)
                    v20 = float(np.std(log_rets[max(1, o_idx - 19): o_idx + 1], ddof=1))
                    v60 = float(np.std(log_rets[max(1, o_idx - 59): o_idx + 1], ddof=1))
                    regime = "HIGH" if v60 > 0 and (v20 / v60) >= 1.25 else "NORMAL_LOW"

                    for mname, mfn in methods.items():
                        pts, l80, u80, l95, u95 = mfn(hist_closes, h)
                        pred_h = float(pts[-1])
                        ae = abs(actual_h - pred_h)
                        se = (actual_h - pred_h) ** 2
                        # Per-origin naive error baseline for MASE parity check
                        naive_ae = abs(actual_h - spot)
                        in80 = float(l80[-1]) <= actual_h <= float(u80[-1])
                        in95 = float(l95[-1]) <= actual_h <= float(u95[-1])
                        w80_pct = (float(u80[-1]) - float(l80[-1])) / spot
                        w95_pct = (float(u95[-1]) - float(l95[-1])) / spot
                        records.append({
                            "symbol": sym,
                            "fold": fold_name,
                            "origin_date": dates[o_idx],
                            "target_date": dates[t_idx],
                            "horizon": h,
                            "method": mname,
                            "regime": regime,
                            "ae": ae,
                            "se": se,
                            "naive_ae": naive_ae,
                            "pct_ae": ae / spot,
                            "in80": float(in80),
                            "in95": float(in95),
                            "w80_pct": w80_pct,
                            "w95_pct": w95_pct,
                        })

    res_df = pd.DataFrame(records)
    summary_rows = []
    for h in (5, 21):
        sub_h = res_df[res_df["horizon"] == h]
        naive_mae_pooled = float(sub_h[sub_h["method"] == "B0_Naive_Persistence"]["ae"].mean())
        for mname in methods:
            sub = sub_h[sub_h["method"] == mname]
            mae = float(sub["ae"].mean())
            rmse = math.sqrt(float(sub["se"].mean()))
            mase = mae / naive_mae_pooled if naive_mae_pooled > 0 else float("nan")
            cov80 = float(sub["in80"].mean())
            cov95 = float(sub["in95"].mean())
            w80 = float(sub["w80_pct"].mean())
            w95 = float(sub["w95_pct"].mean())

            # Regime breakdown
            hi = sub[sub["regime"] == "HIGH"]
            lo = sub[sub["regime"] == "NORMAL_LOW"]
            summary_rows.append({
                "horizon": h,
                "method": mname,
                "N": len(sub),
                "MAE": round(mae, 4),
                "RMSE": round(rmse, 4),
                "MASE": round(mase, 4),
                "PICP_80": round(cov80, 4),
                "PICP_95": round(cov95, 4),
                "Avg_Width80_Pct": round(w80 * 100, 2),
                "Avg_Width95_Pct": round(w95 * 100, 2),
                "HighVol_PICP_80": round(float(hi["in80"].mean()), 4) if len(hi) else None,
                "NormVol_PICP_80": round(float(lo["in80"].mean()), 4) if len(lo) else None,
            })

    summary_df = pd.DataFrame(summary_rows)
    out_dir = os.path.dirname(__file__)
    summary_df.to_csv(os.path.join(out_dir, "walk_forward_summary.csv"), index=False)

    fold_rows = []
    for h in (5, 21):
        for fold in res_df["fold"].unique():
            sub_hf = res_df[(res_df["horizon"] == h) & (res_df["fold"] == fold)]
            n_mae = float(sub_hf[sub_hf["method"] == "B0_Naive_Persistence"]["ae"].mean())
            for mname in methods:
                sub = sub_hf[sub_hf["method"] == mname]
                if sub.empty:
                    continue
                mae = float(sub["ae"].mean())
                fold_rows.append({
                    "horizon": h,
                    "fold": fold,
                    "method": mname,
                    "N": len(sub),
                    "MAE": round(mae, 4),
                    "MASE": round(mae / n_mae, 4) if n_mae > 0 else None,
                    "PICP_80": round(float(sub["in80"].mean()), 4),
                    "PICP_95": round(float(sub["in95"].mean()), 4),
                })
    fold_df = pd.DataFrame(fold_rows)
    fold_df.to_csv(os.path.join(out_dir, "walk_forward_by_fold.csv"), index=False)

    print("=== POOLED WALK-FORWARD SUMMARY (Date <= 2022-06-24, ZERO TEST DATA) ===")
    print(summary_df.to_string(index=False))
    print("\n=== FOLD STABILITY SUMMARY ===")
    print(fold_df.to_string(index=False))
    return {"summary": summary_df, "by_fold": fold_df}


if __name__ == "__main__":
    run_tournament()
