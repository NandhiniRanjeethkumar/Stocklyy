"""
garch_and_tail_estimators.py
============================
Causal baselines and econometric tail-risk estimators for Task 15.3:
  1. GJR-GARCH(1,1) with Student-t innovations (train-only MLE per fold & symbol)
  2. EVT Peaks-Over-Threshold GPD fitted strictly on fold training standardized residuals
  3. Rolling 252-session Historical Simulation & Cornish-Fisher VaR/CVaR baselines
  4. Analytical Student-t + EVT VaR and Expected Shortfall mapping
"""

from __future__ import annotations

import math
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from scipy.stats import norm, t as student_t

from .config import TRADING_DAYS_PER_YEAR
from ..technical_agent.experiments.task12_41_tail_risk_calibration.tail_risk_models import (
    fit_and_forecast_garch_dist,
    fit_gpd_tail,
)


def compute_rolling_histsim_and_cf(
    returns_cum: np.ndarray,
    ewma_ann: np.ndarray,
    daily_rets: np.ndarray,
    horizon: int,
    alpha: float,
    lookback: int = 252,
) -> Dict[str, np.ndarray]:
    """
    Strictly causal Historical Simulation (rolling 252d horizon-return quantiles & ES)
    and Cornish-Fisher VaR / ES baselines without any future return access.
    Note: `returns_cum[t]` is cumulative return starting at t ([t+1..t+h]). At origin t,
    the most recent COMPLETED h-session return observable is `returns_cum[t - h]`!
    """
    n = len(returns_cum)
    hs_var = np.full(n, np.nan, dtype=np.float64)
    hs_cvar = np.full(n, np.nan, dtype=np.float64)
    cf_var = np.full(n, np.nan, dtype=np.float64)
    cf_cvar = np.full(n, np.nan, dtype=np.float64)

    z_a = float(norm.ppf(alpha))  # negative
    phi_z = float(norm.pdf(z_a))

    s_daily = pd.Series(daily_rets, dtype=np.float64)
    roll_skew = s_daily.rolling(lookback, min_periods=120).skew().to_numpy()
    roll_kurt = s_daily.rolling(lookback, min_periods=120).kurt().to_numpy()  # excess kurtosis

    for t in range(horizon + 60, n):
        # Strictly completed historical forward blocks ending at <= t -> index <= t - horizon
        end_excl = t - horizon + 1
        start_incl = max(0, end_excl - lookback)
        hist_slice = returns_cum[start_incl:end_excl]
        valid = hist_slice[np.isfinite(hist_slice)]
        if len(valid) >= 60:
            q_val = float(np.quantile(valid, alpha))
            hs_var[t] = q_val
            tail = valid[valid <= q_val]
            hs_cvar[t] = float(np.mean(tail)) if len(tail) > 0 else q_val

        sig_ann = ewma_ann[t]
        if np.isfinite(sig_ann) and sig_ann > 0:
            sig_h = (sig_ann / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon)
            sk_raw = float(roll_skew[t]) if np.isfinite(roll_skew[t]) else 0.0
            ku_raw = float(roll_kurt[t]) if np.isfinite(roll_kurt[t]) else 0.0
            # Multi-period CLT scaling for daily skewness and excess kurtosis
            sk_h = np.clip(sk_raw / math.sqrt(horizon), -3.0, 3.0)
            ku_h = np.clip(ku_raw / horizon, 0.0, 15.0)
            z_cf = (
                z_a
                + (1.0 / 6.0) * (z_a**2 - 1.0) * sk_h
                + (1.0 / 24.0) * (z_a**3 - 3.0 * z_a) * ku_h
                - (1.0 / 36.0) * (2.0 * z_a**3 - 5.0 * z_a) * (sk_h**2)
            )
            # Enforce Cornish-Fisher monotonicity bound so VaR never flips positive
            z_cf = min(z_cf, z_a)
            cf_v = z_cf * sig_h
            cf_var[t] = cf_v
            # Gaussian/CF tail ES approximation scaled by CF multiplier
            es_mult = max(abs(z_cf / z_a), 1.0) * (phi_z / alpha)
            cf_cvar[t] = min(cf_v, -es_mult * sig_h)

    return {
        "hs_var": hs_var,
        "hs_cvar": hs_cvar,
        "cf_var": cf_var,
        "cf_cvar": cf_cvar,
    }


def fit_fold_gjr_t_and_evt(
    df_panel: pd.DataFrame,
    val_start_date_str: str,
    horizon: int,
) -> Tuple[np.ndarray, Dict[str, object]]:
    """
    Fit GJR-GARCH(1,1)-t per equity strictly on rows with Date < val_start_date_str
    (before fold purge boundary), filter causally along all rows, and calibrate a
    pooled training EVT GPD tail model on negative multi-step standardized losses.
    """
    n_total = len(df_panel)
    pred_vol_ann = np.full(n_total, np.nan, dtype=np.float64)
    train_std_losses: list[np.ndarray] = []

    target_col = f"target_cum_logret_h{horizon}"
    tdate_col = f"target_date_h{horizon}"

    for _, grp in df_panel.groupby("Symbol", sort=False):
        idx = grp.index.to_numpy()
        dates = grp["Date"].to_numpy()
        rets = grp["log_ret_1d"].to_numpy(dtype=np.float64)
        ewma = grp["ewma_30_ann"].to_numpy(dtype=np.float64)
        ewma_safe = np.where(np.isfinite(ewma), ewma, 0.28)

        train_mask = dates < val_start_date_str
        train_rets = rets[train_mask]
        full_rets_clean = np.where(np.isfinite(rets), rets, 0.0)
        full_vol, _info = fit_and_forecast_garch_dist(
            train_rets=train_rets,
            full_rets=full_rets_clean,
            horizon=horizon,
            ewma_ann_fallback=ewma_safe,
            distribution="studentt",
            asymmetric=True,
        )
        full_vol = np.where(np.isfinite(full_vol), full_vol, ewma_safe)
        pred_vol_ann[idx] = np.clip(full_vol, 0.03, 2.50)

        # Collect strictly purged training residuals (tdate < val_start_date_str) for EVT GPD fit
        t_cum = grp[target_col].to_numpy(dtype=np.float64)
        t_dates = grp[tdate_col].fillna("9999-99-99").astype(str).to_numpy()
        purged_ok = train_mask & (t_dates < val_start_date_str) & np.isfinite(t_cum) & np.isfinite(full_vol)
        if int(purged_ok.sum()) > 0:
            sig_h = (full_vol[purged_ok] / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon)
            # Negative loss sign: z_loss > 0 means downside loss
            z_loss = -t_cum[purged_ok] / np.maximum(sig_h, 1e-6)
            train_std_losses.append(z_loss)

    pooled_losses = np.concatenate(train_std_losses) if train_std_losses else np.array([], dtype=np.float64)
    # Fit GPD strictly on upside of positive losses (i.e. lower return tail magnitude)
    pos_losses = pooled_losses[pooled_losses > 0.0]
    gpd_info = fit_gpd_tail(pos_losses, tail_level=0.80)

    # Also store empirical training quantile & ES fallback on standardized losses for stability
    empir_sorted = np.sort(pooled_losses) if len(pooled_losses) > 0 else np.array([1.645, 2.0])

    def evt_var_cvar_multipliers(alpha: float) -> Tuple[float, float]:
        # Standard quantile on ALL pooled standardized losses (z_loss quantile at 1 - alpha)
        q_emp = float(np.quantile(empir_sorted, 1.0 - alpha)) if len(empir_sorted) >= 20 else float(student_t.ppf(1.0 - alpha, df=6))
        if gpd_info.get("reliable") and "tail_quantile" in gpd_info:
            # Map unconditional exceedance level on positive losses
            p_pos = len(pos_losses) / max(len(pooled_losses), 1)
            cond_level = 1.0 - (alpha / max(p_pos, 1e-4))
            if 0.80 <= cond_level < 1.0:
                q_gpd = float(gpd_info["tail_quantile"](cond_level))  # type: ignore[operator]
                xi = float(gpd_info["xi"])  # type: ignore[arg-type]
                sigma = float(gpd_info["sigma"])  # type: ignore[arg-type]
                u = float(gpd_info["threshold"])  # type: ignore[arg-type]
                if xi < 0.9:
                    es_gpd = (q_gpd + sigma - xi * u) / max(1.0 - xi, 0.15)
                else:
                    es_gpd = q_gpd * 1.25
                z_var = float(np.clip(0.5 * q_gpd + 0.5 * q_emp, 0.8, 5.0))
                z_es = float(np.clip(max(es_gpd, z_var * 1.15), z_var, 6.5))
                return z_var, z_es
        tail_vals = pooled_losses[pooled_losses >= q_emp]
        z_es = float(np.mean(tail_vals)) if len(tail_vals) > 0 else q_emp * 1.25
        return q_emp, max(z_es, q_emp)

    return pred_vol_ann, {"gpd_info": gpd_info, "multipliers": evt_var_cvar_multipliers}
