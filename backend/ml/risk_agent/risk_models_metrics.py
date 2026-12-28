"""
risk_models_metrics.py
======================
Task-specific econometric and ML evaluation metrics for Task 15.3:
  - Volatility: QLIKE, MAE, RMSE, MASE vs EWMA, Volatility-Spike ROC-AUC & PR-AUC
  - Downside probability: Brier Score, Log Loss, ROC-AUC, PR-AUC, 10-bin ECE
  - Tail risk VaR & CVaR: Pinball Loss, VaR breach rate, Kupiec POF LR/p-value,
    Christoffersen Independence & Conditional Coverage LR/p-value, ES Backtest ratio
  - Drawdown severity: Quantile Loss, Interval Coverage (PICP), Downside Miss Rate
"""

from __future__ import annotations

import math
from typing import Dict

import numpy as np
from scipy.stats import chi2
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    log_loss,
    roc_auc_score,
)


def qlike_loss(y_true_ann: np.ndarray, y_pred_ann: np.ndarray) -> float:
    """Patton (2011) strictly consistent variance QLIKE loss."""
    v_t = np.maximum(np.asarray(y_true_ann, dtype=np.float64), 1e-4) ** 2
    v_p = np.maximum(np.asarray(y_pred_ann, dtype=np.float64), 1e-4) ** 2
    ratio = v_t / v_p
    return float(np.mean(ratio - np.log(ratio) - 1.0))


def evaluate_volatility_metrics(
    y_true_ann: np.ndarray,
    y_pred_ann: np.ndarray,
    ewma_mae_ref: float,
    trail_60d_ann: np.ndarray,
) -> Dict[str, float]:
    yt = np.asarray(y_true_ann, dtype=np.float64) * 100.0
    yp = np.maximum(np.asarray(y_pred_ann, dtype=np.float64), 1e-4) * 100.0
    t60 = np.maximum(np.asarray(trail_60d_ann, dtype=np.float64), 1e-4)

    mae = float(np.mean(np.abs(yt - yp)))
    rmse = float(np.sqrt(np.mean((yt - yp) ** 2)))
    mase = mae / max(ewma_mae_ref, 1e-8)
    ql = qlike_loss(y_true_ann, y_pred_ann)

    true_spike = (np.asarray(y_true_ann) >= 1.25 * t60).astype(int)
    pred_score = np.asarray(y_pred_ann) / t60
    finite_sp = np.isfinite(true_spike) & np.isfinite(pred_score)
    if int(finite_sp.sum()) > 10 and len(np.unique(true_spike[finite_sp])) > 1:
        spike_roc = float(roc_auc_score(true_spike[finite_sp], pred_score[finite_sp]))
        spike_pr = float(average_precision_score(true_spike[finite_sp], pred_score[finite_sp]))
    else:
        spike_roc, spike_pr = float("nan"), float("nan")

    return {
        "N": int(len(yt)),
        "MAE_AnnPct": round(mae, 4),
        "RMSE_AnnPct": round(rmse, 4),
        "MASE_vs_EWMA": round(mase, 4),
        "QLIKE": round(ql, 4),
        "Spike_ROC_AUC": round(spike_roc, 4) if np.isfinite(spike_roc) else np.nan,
        "Spike_PR_AUC": round(spike_pr, 4) if np.isfinite(spike_pr) else np.nan,
    }


def expected_calibration_error(y_true: np.ndarray, y_prob: np.ndarray, n_bins: int = 10) -> float:
    """10-bin Expected Calibration Error (ECE)."""
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.clip(np.asarray(y_prob, dtype=np.float64), 0.0, 1.0)
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    n = len(yt)
    if n == 0:
        return float("nan")
    for b in range(n_bins):
        if b == n_bins - 1:
            mask = (yp >= edges[b]) & (yp <= edges[b + 1])
        else:
            mask = (yp >= edges[b]) & (yp < edges[b + 1])
        cnt = int(mask.sum())
        if cnt > 0:
            acc = float(np.mean(yt[mask]))
            conf = float(np.mean(yp[mask]))
            ece += (cnt / n) * abs(acc - conf)
    return float(ece)


def evaluate_probability_metrics(y_true: np.ndarray, y_prob: np.ndarray) -> Dict[str, float]:
    yt = np.asarray(y_true, dtype=int)
    yp = np.clip(np.asarray(y_prob, dtype=np.float64), 1e-6, 1.0 - 1e-6)
    brier = float(brier_score_loss(yt, yp))
    ll = float(log_loss(yt, yp, labels=[0, 1]))
    ece = expected_calibration_error(yt, yp, n_bins=10)
    if len(np.unique(yt)) > 1:
        roc = float(roc_auc_score(yt, yp))
        pr = float(average_precision_score(yt, yp))
    else:
        roc, pr = float("nan"), float("nan")
    return {
        "N": int(len(yt)),
        "BaseRate_Pct": round(float(np.mean(yt) * 100.0), 3),
        "MeanPredProb_Pct": round(float(np.mean(yp) * 100.0), 3),
        "Brier": round(brier, 5),
        "LogLoss": round(ll, 5),
        "ROC_AUC": round(roc, 4) if np.isfinite(roc) else np.nan,
        "PR_AUC": round(pr, 4) if np.isfinite(pr) else np.nan,
        "ECE": round(ece, 5),
    }


def pinball_loss(y_true: np.ndarray, y_pred: np.ndarray, alpha: float) -> float:
    err = np.asarray(y_true, dtype=np.float64) - np.asarray(y_pred, dtype=np.float64)
    return float(np.mean(np.maximum(alpha * err, (alpha - 1.0) * err)))


def kupiec_and_christoffersen(exceedances: np.ndarray, alpha: float) -> Dict[str, float]:
    """
    Kupiec POF (unconditional coverage) and Christoffersen (1998)
    independence & conditional coverage likelihood ratio tests.
    """
    exc = np.asarray(exceedances, dtype=int)
    n = len(exc)
    if n < 2:
        return {
            "kupiec_lr": np.nan,
            "kupiec_p": np.nan,
            "christoffersen_ind_lr": np.nan,
            "christoffersen_cc_lr": np.nan,
            "christoffersen_cc_p": np.nan,
        }
    x = int(exc.sum())
    pi_hat = np.clip(x / n, 1e-9, 1.0 - 1e-9)
    a = np.clip(alpha, 1e-9, 1.0 - 1e-9)

    ll_null = (n - x) * math.log(1.0 - a) + x * math.log(a)
    ll_alt = (n - x) * math.log(1.0 - pi_hat) + x * math.log(pi_hat)
    lr_pof = max(0.0, -2.0 * (ll_null - ll_alt))
    p_pof = float(1.0 - chi2.cdf(lr_pof, df=1))

    # First-order Markov transitions within the sequence
    prev = exc[:-1]
    curr = exc[1:]
    n00 = int(np.sum((prev == 0) & (curr == 0)))
    n01 = int(np.sum((prev == 0) & (curr == 1)))
    n10 = int(np.sum((prev == 1) & (curr == 0)))
    n11 = int(np.sum((prev == 1) & (curr == 1)))

    if (n00 + n01) == 0 or (n10 + n11) == 0 or n01 == 0 or n11 == 0:
        # Handle boundary transitions smoothly
        pi2 = np.clip((n01 + n11) / max(n - 1, 1), 1e-9, 1.0 - 1e-9)
        p01 = np.clip(n01 / max(n00 + n01, 1), 1e-9, 1.0 - 1e-9)
        p11 = np.clip(n11 / max(n10 + n11, 1), 1e-9, 1.0 - 1e-9)
        ll_ind_null = (n00 + n10) * math.log(1.0 - pi2) + (n01 + n11) * math.log(pi2)
        ll_ind_alt = (
            n00 * math.log(1.0 - p01)
            + n01 * math.log(p01)
            + n10 * math.log(1.0 - p11)
            + n11 * math.log(p11)
        )
        lr_ind = max(0.0, -2.0 * (ll_ind_null - ll_ind_alt))
    else:
        pi2 = (n01 + n11) / (n00 + n01 + n10 + n11)
        p01 = n01 / (n00 + n01)
        p11 = n11 / (n10 + n11)
        ll_ind_null = (n00 + n10) * math.log(1.0 - pi2) + (n01 + n11) * math.log(pi2)
        ll_ind_alt = (
            n00 * math.log(1.0 - p01)
            + n01 * math.log(p01)
            + n10 * math.log(1.0 - p11)
            + n11 * math.log(p11)
        )
        lr_ind = max(0.0, -2.0 * (ll_ind_null - ll_ind_alt))

    lr_cc = lr_pof + lr_ind
    p_cc = float(1.0 - chi2.cdf(lr_cc, df=2))
    return {
        "kupiec_lr": round(lr_pof, 4),
        "kupiec_p": round(p_pof, 6),
        "christoffersen_ind_lr": round(lr_ind, 4),
        "christoffersen_cc_lr": round(lr_cc, 4),
        "christoffersen_cc_p": round(p_cc, 6),
    }


def evaluate_tail_var_cvar(
    y_true_ret: np.ndarray,
    var_pred: np.ndarray,
    cvar_pred: np.ndarray,
    alpha: float,
) -> Dict[str, float]:
    """Evaluate lower-tail VaR & Expected Shortfall (returns & VaR/CVaR negative for losses)."""
    yt = np.asarray(y_true_ret, dtype=np.float64)
    vq = np.asarray(var_pred, dtype=np.float64)
    es = np.minimum(np.asarray(cvar_pred, dtype=np.float64), vq)

    exceed = (yt < vq).astype(int)
    breach_rate = float(np.mean(exceed) * 100.0)
    pb = pinball_loss(yt, vq, alpha) * 100.0

    tests = kupiec_and_christoffersen(exceed, alpha=alpha)

    if int(exceed.sum()) > 0:
        actual_es = float(np.mean(yt[exceed == 1]))
        pred_es_on_breach = float(np.mean(es[exceed == 1]))
        # Severity ratio: |actual_exceedance_loss| / |predicted_CVaR| (~1.0 ideal; >1 underestimates crash)
        es_severity_ratio = abs(actual_es) / max(abs(pred_es_on_breach), 1e-6)
        es_bias_pct = (actual_es - pred_es_on_breach) * 100.0
    else:
        actual_es = np.nan
        pred_es_on_breach = float(np.mean(es))
        es_severity_ratio = 0.0
        es_bias_pct = 0.0

    return {
        "N": int(len(yt)),
        "TargetAlpha_Pct": round(alpha * 100.0, 1),
        "PinballLoss_Pct": round(pb, 4),
        "VaR_BreachRate_Pct": round(breach_rate, 3),
        "Mean_VaR_Pct": round(float(np.mean(vq) * 100.0), 3),
        "Mean_CVaR_Pct": round(float(np.mean(es) * 100.0), 3),
        "Actual_Exceedance_Mean_Pct": round(actual_es * 100.0, 3) if np.isfinite(actual_es) else np.nan,
        "ES_Severity_Ratio": round(es_severity_ratio, 4),
        "ES_Bias_Pct": round(es_bias_pct, 3),
        "Kupiec_LR": tests["kupiec_lr"],
        "Kupiec_p": tests["kupiec_p"],
        "Christoffersen_Ind_LR": tests["christoffersen_ind_lr"],
        "Christoffersen_CC_LR": tests["christoffersen_cc_lr"],
        "Christoffersen_CC_p": tests["christoffersen_cc_p"],
    }
