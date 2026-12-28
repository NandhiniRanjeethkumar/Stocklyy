"""
tail_risk_models.py
===================
Task 12.41 Phase B — Tail-Risk Volatility Modelling.

Implements justified tail-risk volatility approaches on top of the Task 12.39
causal GJR-GARCH filtering engine:

  1. GJR-GARCH(1,1) with Gaussian innovations        (asymmetric variance baseline)
  2. GJR-GARCH(1,1) with Student-t innovations       (heavy-tailed innovations)
  3. GJR-GARCH(1,1) with Generalised Error Distribution innovations
  4. EVT residual-tail modelling: Peaks-Over-Threshold GPD fit on standardized
     residuals, used to derive extreme-quantile corrections for interval calibration
  5. Extreme-volatility classification helper (realized-vol spike indicator)

Design rules (mirror Task 12.39 / 12.40):
  - Seed 42. Strictly training-data-only MLE (causal, point-in-time).
  - Zero access to TEST / PURGE_2; bounded to Date <= '2022-06-24'.
  - Deterministic L-BFGS-B optimisation with bounded parameters.
  - Falls back to EWMA on non-convergence; strictly positive variance output.
  - Multi-step horizon forecast = expected average conditional variance over h steps.

No future-data leakage: parameters are estimated on `train_rets` only and the
conditional-variance recursion is then filtered causally along `full_rets`.
"""

from __future__ import annotations

import math
from typing import Dict, Tuple

import numpy as np
from scipy.optimize import minimize
from scipy.special import gamma as gamma_fn

TRADING_DAYS_PER_YEAR = 252.0
RANDOM_SEED = 42

# ---------------------------------------------------------------------------
# GJR-GARCH conditional variance recursion (shared by all distributions)
# ---------------------------------------------------------------------------

def _gjr_recursion(
    params: np.ndarray,
    r_sq: np.ndarray,
    neg_ind: np.ndarray,
    var0: float,
    asymmetric: bool = True,
) -> np.ndarray:
    """Forward conditional variance recursion h_t for t=1..n-1 given h_0 = var0."""
    omega, alpha, beta = float(params[0]), float(params[1]), float(params[2])
    gamma = float(params[3]) if asymmetric else 0.0
    n = len(r_sq)
    h = np.empty(n, dtype=np.float64)
    h[0] = max(float(var0), 1e-10)
    for t in range(1, n):
        h[t] = omega + (alpha + gamma * neg_ind[t - 1]) * r_sq[t - 1] + beta * h[t - 1]
        if h[t] < 1e-10:
            h[t] = 1e-10
    return h


def _gjr_multi_step_forecast(
    params: np.ndarray,
    full_rets: np.ndarray,
    horizon: int,
    var0: float,
    asymmetric: bool = True,
) -> np.ndarray:
    """
    Filter causally along full_rets with frozen train parameters and return the
    annualized sqrt of the expected average conditional variance over h steps,
    matching task12_39.fit_and_forecast_garch convention.
    """
    omega, alpha, beta = float(params[0]), float(params[1]), float(params[2])
    gamma = float(params[3]) if asymmetric else 0.0
    phi = alpha + beta + 0.5 * gamma
    if phi >= 0.995:
        phi = 0.994

    r_sq = full_rets ** 2
    neg = (full_rets < 0.0).astype(np.float64)
    n_full = len(full_rets)
    cond_var_next = np.empty(n_full, dtype=np.float64)
    h_cur = max(float(var0), 1e-10)
    cond_var_next[0] = h_cur
    for t in range(1, n_full):
        h_cur = omega + (alpha + gamma * neg[t - 1]) * r_sq[t - 1] + beta * h_cur
        h_cur = float(np.clip(h_cur, 1e-8, 0.25))
        r_t = float(full_rets[t])
        ind_t = 1.0 if r_t < 0.0 else 0.0
        cond_var_next[t] = float(
            np.clip(omega + (alpha + gamma * ind_t) * (r_t ** 2) + beta * h_cur, 1e-8, 0.25)
        )

    uncond_var = omega / max(1.0 - phi, 1e-4)
    weight_cur = (1.0 - (phi ** horizon)) / max(horizon * (1.0 - phi), 1e-6)
    avg_var_h = np.maximum(uncond_var + weight_cur * (cond_var_next - uncond_var), 1e-8)
    return np.sqrt(avg_var_h * TRADING_DAYS_PER_YEAR)
# ---------------------------------------------------------------------------
# Distribution-specific negative log-likelihoods
# ---------------------------------------------------------------------------

def _nll_gaussian(params, valid_train, r_sq, neg_ind, var0, asymmetric):
    h = _gjr_recursion(params, r_sq, neg_ind, var0, asymmetric)
    return 0.5 * float(np.sum(np.log(h) + r_sq / h))


def _nll_studentt(params, valid_train, r_sq, neg_ind, var0, asymmetric):
    """Student-t innovations NLL (dropping parameter-independent constants).

    ell ~ -0.5*log(h_t) - (nu+1)/2 * log(1 + r_t^2 / ((nu-2) * h_t))
    NLL = 0.5*log(h_t) + (nu+1)/2 * log(1 + r_t^2 / ((nu-2)*h_t))
    """
    nu = float(params[-1])
    if nu <= 2.05:
        return 1e12
    h = _gjr_recursion(params[:-1], r_sq, neg_ind, var0, asymmetric)
    ratio = r_sq / ((nu - 2.0) * np.maximum(h, 1e-12))
    ratio = np.clip(ratio, 1e-12, 1e6)
    return 0.5 * float(np.sum(np.log(h) + (nu + 1.0) * np.log1p(ratio)))


def _nll_ged(params, valid_train, r_sq, neg_ind, var0, asymmetric):
    """Generalised Error Distribution NLL (dropping constants).

    s_t = sqrt(h_t) * c,  c = sqrt(Gamma(1/beta) / Gamma(3/beta))  -> Var = h_t
    log f(r) = log(beta) - log(2 s Gamma(1/beta)) - (|r|/s)^beta
    NLL = sum((|r|/s)^beta + 0.5 log(h_t)) + const
    """
    shape = float(params[-1])
    if shape <= 0.2 or shape > 2.0:
        return 1e12
    c = math.sqrt(gamma_fn(1.0 / shape) / gamma_fn(3.0 / shape))
    h = _gjr_recursion(params[:-1], r_sq, neg_ind, var0, asymmetric)
    s = np.sqrt(np.maximum(h, 1e-12)) * c
    powered = np.power(np.abs(valid_train) / np.maximum(s, 1e-12), shape)
    return float(np.sum(powered + 0.5 * np.log(np.maximum(h, 1e-12))))


# ---------------------------------------------------------------------------
# Fitter
# ---------------------------------------------------------------------------

def fit_and_forecast_garch_dist(
    train_rets: np.ndarray,
    full_rets: np.ndarray,
    horizon: int,
    ewma_ann_fallback: np.ndarray,
    distribution: str = "gaussian",
    asymmetric: bool = True,
) -> Tuple[np.ndarray, Dict[str, object]]:
    info: Dict[str, object] = {
        "distribution": distribution,
        "asymmetric": asymmetric,
        "converged": False,
        "reason": "",
        "params": {},
    }
    valid_train = train_rets[np.isfinite(train_rets)]
    if len(valid_train) < 252:
        info["reason"] = "insufficient_train_bars"
        return ewma_ann_fallback.copy(), info
    var0 = max(float(np.var(valid_train)), 1e-7)
    r_sq = valid_train ** 2
    neg_ind = (valid_train < 0.0).astype(np.float64)
    if distribution == "gaussian":
        nll = lambda p: _nll_gaussian(p, valid_train, r_sq, neg_ind, var0, asymmetric)
        x0 = np.array([0.04 * var0, 0.05, 0.87, 0.06], dtype=np.float64) if asymmetric else np.array(
            [0.04 * var0, 0.07, 0.89], dtype=np.float64
        )
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98)]
        if asymmetric:
            bounds.append((0.0, 0.35))
    elif distribution == "studentt":
        nll = lambda p: _nll_studentt(p, valid_train, r_sq, neg_ind, var0, asymmetric)
        x0 = np.array([0.04 * var0, 0.05, 0.87, 0.06, 6.0], dtype=np.float64) if asymmetric else np.array(
            [0.04 * var0, 0.07, 0.89, 6.0], dtype=np.float64
        )
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98)]
        if asymmetric:
            bounds.append((0.0, 0.35))
        bounds.append((2.1, 60.0))
    elif distribution == "ged":
        nll = lambda p: _nll_ged(p, valid_train, r_sq, neg_ind, var0, asymmetric)
        x0 = np.array([0.04 * var0, 0.05, 0.87, 0.06, 1.5], dtype=np.float64) if asymmetric else np.array(
            [0.04 * var0, 0.07, 0.89, 1.5], dtype=np.float64
        )
        bounds = [(1e-8, 0.5 * var0 + 1e-4), (0.001, 0.35), (0.30, 0.98)]
        if asymmetric:
            bounds.append((0.0, 0.35))
        bounds.append((0.2, 2.0))
    else:
        raise ValueError(f"Unknown distribution: {distribution}")
    if len(x0) != len(bounds):
        info["reason"] = "parameter_bound_mismatch"
        return ewma_ann_fallback.copy(), info
    res = minimize(nll, x0=x0, method="L-BFGS-B", bounds=bounds, options={"maxiter": 200})
    if not res.success:
        info["reason"] = f"opt_failed:{str(res.message)[:40]}"
        return ewma_ann_fallback.copy(), info
    params = np.asarray(res.x, dtype=np.float64)
    omega, alpha, beta = float(params[0]), float(params[1]), float(params[2])
    gamma = float(params[3]) if asymmetric else 0.0
    phi = alpha + beta + 0.5 * gamma
    if phi >= 0.995 or omega <= 1e-9 or not np.isfinite(phi):
        info["reason"] = "non_stationary_or_degenerate"
        return ewma_ann_fallback.copy(), info
    shape_val = None if distribution == "gaussian" else float(params[-1])
    pred = _gjr_multi_step_forecast(params, full_rets, horizon, var0, asymmetric)
    info.update({
        "converged": True, "omega": omega, "alpha": alpha, "beta": beta, "gamma": gamma,
        "phi": float(phi), "shape": shape_val, "nll": float(res.fun),
    })
    return pred, info



# ---------------------------------------------------------------------------
# EVT residual-tail modelling (Peaks-Over-Threshold, Generalised Pareto)
# ---------------------------------------------------------------------------

def fit_gpd_tail(standardized_residuals: np.ndarray, tail_level: float = 0.90) -> Dict[str, object]:
    z = np.asarray(standardized_residuals, dtype=np.float64)
    z = z[np.isfinite(z)]
    z_abs = np.abs(z)
    n = len(z_abs)
    info: Dict[str, object] = {
        "n": int(n), "tail_level": float(tail_level), "n_exceedances": 0,
        "threshold": float("nan"), "xi": float("nan"), "sigma": float("nan"),
        "method": "none", "reliable": False,
    }
    if n < 50:
        info["reason"] = "insufficient_observations"
        return info
    u = float(np.quantile(z_abs, tail_level))
    exc = z_abs[z_abs > u] - u
    n_ex = len(exc)
    info["threshold"] = u
    info["n_exceedances"] = int(n_ex)
    if n_ex < 10:
        info["reason"] = "insufficient_exceedances"
        return info

    def _nll(params):
        xi, sigma = float(params[0]), float(params[1])
        if sigma <= 1e-9:
            return 1e12
        if np.any(1.0 + xi * exc / sigma <= 0):
            return 1e12
        return n_ex * math.log(sigma) + (1.0 + 1.0 / xi) * float(np.sum(np.log1p(xi * exc / sigma)))

    best = None
    best_nll = np.inf
    for x0_xi in (-0.3, 0.0, 0.3):
        for x0_sig in (float(np.std(exc)), 0.5):
            try:
                res = minimize(
                    _nll, x0=np.array([x0_xi, x0_sig]),
                    method="L-BFGS-B", bounds=[(-0.9, 0.9), (1e-6, 10.0)],
                    options={"maxiter": 200},
                )
                if res.success and res.fun < best_nll:
                    best_nll = float(res.fun)
                    best = np.asarray(res.x)
            except Exception:
                continue
    if best is None:
        info["reason"] = "gpd_mle_failed"
        return info
    xi, sigma = float(best[0]), float(best[1])
    info.update({"xi": xi, "sigma": sigma, "method": "mle", "reliable": True})

    def tail_quantile(level: float) -> float:
        if not info["reliable"]:
            return float("nan")
        tail_prob = (1.0 - level) * n / max(n_ex, 1)
        if abs(xi) < 1e-6:
            y = sigma * math.log(1.0 / max(tail_prob, 1e-12))
        else:
            y = (sigma / xi) * (math.pow(max(tail_prob, 1e-12), -xi) - 1.0)
        return u + max(y, 0.0)

    info["tail_quantile"] = tail_quantile
    return info


# ---------------------------------------------------------------------------
# Extreme-volatility classification
# ---------------------------------------------------------------------------

def extreme_volatility_classification(
    realized_vol: np.ndarray,
    trailing_vol: np.ndarray,
    spike_multiplier: float = 1.5,
) -> np.ndarray:
    rv = np.asarray(realized_vol, dtype=np.float64)
    tr = np.asarray(trailing_vol, dtype=np.float64)
    return (rv >= spike_multiplier * np.maximum(tr, 1e-6)).astype(int)
