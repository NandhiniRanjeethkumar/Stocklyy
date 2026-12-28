"""
phase_a_tail_diagnosis.py
=========================
Task 12.41 Phase A: Extreme-Event & Tail-Risk Coverage Error Diagnosis.
Distinguishes volatility forecast bias (v_true / v_pred) from tail-kurtosis / gap-shock
misses (`|r - mu| / sigma_pred > 1.96`) across March 2020, HIGH-vol transitions,
gap jumps, downside vs upside tail events, per-fold and per-company slices.

Strictly bounded to Date <= '2022-06-24'. Zero access to TEST or PURGE_2.
"""

from __future__ import annotations

import math
from pathlib import Path
import sys
from typing import Any, Dict, List

from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from scipy.stats import kurtosis, skew

EXP_DIR = Path(__file__).resolve().parent
BACKEND_DIR = EXP_DIR.parents[3]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.technical_agent.forecasting import Z_80, Z_95  # noqa: E402
from ml.technical_agent.experiments.task12_39_volatility_forecasting.vol_feature_pipeline import (  # noqa: E402
    MAX_ALLOWED_DEV_DATE,
    RANDOM_SEED,
    TRADING_DAYS_PER_YEAR,
    VOL_FEATURES,
    build_volatility_research_panel,
    fit_and_forecast_garch,
)
from ml.technical_agent.experiments.task12_39_volatility_forecasting.run_volatility_experiments import (  # noqa: E402
    TRAIN_MIN_DATE,
    WF_FOLDS,
    _precompute_m1_exact_rolling_scales,
)

T40_EXTRA = ["downside_rv_20d", "vix_over_rv60", "log_gjr_var_h", "log_garch_var_h"]
T40_FEATS = VOL_FEATURES + T40_EXTRA


def _analyze_slice(
    df: pd.DataFrame,
    v_pred_col: str,
    hw80_col: str,
    hw95_col: str,
    horizon: int,
    slice_name: str,
    method_name: str,
) -> Dict[str, Any]:
    if len(df) == 0:
        return {}
    t_rv = f"target_rv_ann_{horizon}"
    t_cum = f"target_cum_logret_{horizon}"
    cum = df[t_cum].to_numpy(dtype=np.float64)
    center = horizon * df["m1_daily_mu"].to_numpy(dtype=np.float64)
    err = cum - center
    v_true = df[t_rv].to_numpy(dtype=np.float64) ** 2
    v_pred = np.maximum(df[v_pred_col].to_numpy(dtype=np.float64) ** 2, 1e-10)
    sig_step = np.maximum((df[v_pred_col].to_numpy(dtype=np.float64) / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-6)
    z_std = err / sig_step

    hw80 = df[hw80_col].to_numpy(dtype=np.float64)
    hw95 = df[hw95_col].to_numpy(dtype=np.float64)

    miss_up_95 = err > hw95
    miss_dn_95 = err < -hw95
    picp_80 = float(np.mean(np.abs(err) <= hw80) * 100.0)
    picp_95 = float(np.mean(np.abs(err) <= hw95) * 100.0)

    return {
        "horizon": horizon,
        "slice": slice_name,
        "method": method_name,
        "N": int(len(df)),
        "PICP_80_Pct": round(picp_80, 2),
        "PICP_95_Pct": round(picp_95, 2),
        "Downside_Miss_95_Pct": round(float(np.mean(miss_dn_95) * 100.0), 2),
        "Upside_Miss_95_Pct": round(float(np.mean(miss_up_95) * 100.0), 2),
        "Mean_W95_Pct": round(float(np.mean((np.exp(hw95) - np.exp(-hw95)) * 100.0)), 2),
        "Mean_VarRatio_TrueOverPred": round(float(np.mean(v_true / v_pred)), 4),
        "StdZ_Skew": round(float(skew(z_std)), 4),
        "StdZ_ExcessKurtosis": round(float(kurtosis(z_std)), 4),
        "StdZ_P025": round(float(np.quantile(z_std, 0.025)), 4),
        "StdZ_P975": round(float(np.quantile(z_std, 0.975)), 4),
        "StdZ_Abs_Q95": round(float(np.quantile(np.abs(z_std), 0.95)), 4),
    }


def main() -> None:
    panel, sym_meta = build_volatility_research_panel()
    assert str(panel["Date"].max()) <= MAX_ALLOWED_DEV_DATE

    # Extra causal downside/gap features
    panel["downside_rv_20d"] = np.nan
    panel["max_abs_daily_ret_5d"] = np.nan
    panel["max_gap_next_h_5"] = np.nan
    panel["max_gap_next_h_21"] = np.nan
    for sym, grp in panel.groupby("Symbol"):
        idxs = grp.index.to_numpy()
        lr1 = grp["lr1"].to_numpy(dtype=np.float64)
        neg_sq = (np.minimum(lr1, 0.0)) ** 2
        d_rv = np.sqrt(pd.Series(neg_sq).rolling(20, min_periods=20).mean() * TRADING_DAYS_PER_YEAR).to_numpy(dtype=np.float64)
        max_5 = pd.Series(np.abs(lr1)).rolling(5, min_periods=5).max().to_numpy(dtype=np.float64)
        # Forward max daily shock strictly for diagnostic stratification (NOT as feature!)
        g5 = pd.Series(np.abs(lr1)).rolling(5, min_periods=5).max().shift(-5).to_numpy(dtype=np.float64)
        g21 = pd.Series(np.abs(lr1)).rolling(21, min_periods=21).max().shift(-21).to_numpy(dtype=np.float64)
        panel.loc[idxs, "downside_rv_20d"] = d_rv
        panel.loc[idxs, "max_abs_daily_ret_5d"] = max_5
        panel.loc[idxs, "max_gap_next_h_5"] = g5
        panel.loc[idxs, "max_gap_next_h_21"] = g21
    panel["vix_over_rv60"] = panel["vix_level"] / np.maximum(panel["rv_60d_ann"], 1e-3)

    panel["m1_s80_5"], panel["m1_s95_5"] = _precompute_m1_exact_rolling_scales(panel, 5)
    panel["m1_s80_21"], panel["m1_s95_21"] = _precompute_m1_exact_rolling_scales(panel, 21)

    idx_by_sym: Dict[str, List[int]] = {}
    for pos, sym in enumerate(panel["Symbol"].astype(str)):
        idx_by_sym.setdefault(sym, []).append(pos)

    diag_rows: List[Dict[str, Any]] = []
    for horizon in (5, 21):
        t_rv = f"target_rv_ann_{horizon}"
        t_date = f"target_date_{horizon}"
        t_cum = f"target_cum_logret_{horizon}"

        valid = (
            panel[VOL_FEATURES].notna().all(axis=1)
            & panel["downside_rv_20d"].notna()
            & panel["vix_over_rv60"].notna()
            & panel[t_rv].notna()
            & panel[t_cum].notna()
            & (panel["vol_regime_3"] != "UNKNOWN")
            & (panel["Date"] >= TRAIN_MIN_DATE)
            & (panel[t_date].astype(str) <= MAX_ALLOWED_DEV_DATE)
        )

        va_chunks: List[pd.DataFrame] = []
        for fcfg in WF_FOLDS:
            v_start, v_end = fcfg["val_start"], fcfg["val_end"]
            tr_m = valid & (panel[t_date].astype(str) < v_start)
            va_m = valid & (panel["Date"] >= v_start) & (panel["Date"] <= v_end) & (panel[t_date].astype(str) <= v_end)

            garch_c = np.full(len(panel), np.nan, dtype=np.float64)
            gjr_c = np.full(len(panel), np.nan, dtype=np.float64)
            for sym, m in sym_meta.items():
                dates = np.array(m["dates"], dtype=object)
                lr1, ewma_a = m["lr1"], m["ewma_30_ann"]
                end_i = -1
                for i in range(len(dates) - horizon):
                    if dates[i + horizon] < v_start:
                        end_i = i + horizon
                gp, _ = fit_and_forecast_garch(lr1[1 : end_i + 1], lr1, horizon, ewma_a, asymmetric=False) if end_i >= 10 else (ewma_a.copy(), {})
                gjp, _ = fit_and_forecast_garch(lr1[1 : end_i + 1], lr1, horizon, ewma_a, asymmetric=True) if end_i >= 10 else (ewma_a.copy(), {})
                garch_c[idx_by_sym[sym]] = gp
                gjr_c[idx_by_sym[sym]] = gjp
            panel["log_garch_var_h"] = np.log(np.maximum(garch_c, 1e-4) ** 2)
            panel["log_gjr_var_h"] = np.log(np.maximum(gjr_c, 1e-4) ** 2)

            tr_df = panel.loc[tr_m].copy()
            va_df = panel.loc[va_m].copy()
            lg = LGBMRegressor(
                objective="gamma",
                n_estimators=240,
                max_depth=4,
                num_leaves=15,
                learning_rate=0.03,
                subsample=0.8,
                subsample_freq=1,
                colsample_bytree=0.8,
                reg_lambda=15.0,
                min_child_samples=80,
                random_state=RANDOM_SEED,
                n_jobs=-1,
                verbose=-1,
            )
            lg.fit(tr_df[T40_FEATS].to_numpy(dtype=np.float64), tr_df[t_rv].to_numpy(dtype=np.float64) ** 2)
            va_df["ml_qlike_rv"] = np.sqrt(np.clip(lg.predict(va_df[T40_FEATS].to_numpy(dtype=np.float64)), 1e-6, 9.0))
            tr_ml_rv = np.sqrt(np.clip(lg.predict(tr_df[T40_FEATS].to_numpy(dtype=np.float64)), 1e-6, 9.0))

            # Calibrate Pooled Conformal on TRAIN residuals for fair comparison vs M1
            step_tr = np.maximum((tr_ml_rv / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
            step_va = np.maximum((va_df["ml_qlike_rv"].to_numpy(dtype=np.float64) / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
            res_tr = np.abs(tr_df[t_cum].to_numpy(dtype=np.float64) - horizon * tr_df["m1_daily_mu"].to_numpy(dtype=np.float64)) / step_tr
            q80, q95 = float(np.quantile(res_tr, 0.80)), float(np.quantile(res_tr, 0.95))

            ew_step = np.maximum((va_df["ewma_30_ann"].to_numpy(dtype=np.float64) / math.sqrt(TRADING_DAYS_PER_YEAR)) * math.sqrt(horizon), 1e-4)
            va_df["m1_hw80"] = Z_80 * va_df[f"m1_s80_{horizon}"] * ew_step
            va_df["m1_hw95"] = np.maximum(Z_95 * va_df[f"m1_s95_{horizon}"], Z_80 * va_df[f"m1_s80_{horizon}"]) * ew_step
            va_df["ml_hw80"] = q80 * step_va
            va_df["ml_hw95"] = q95 * step_va
            va_df["fold"] = fcfg["fold"]
            va_chunks.append(va_df)

        va_all = pd.concat(va_chunks, ignore_index=True)
        # Transition: LOW/NORMAL -> future spike >= 1.5x trailing 60d
        spike_mask = (va_all[t_rv] >= 1.50 * va_all["rv_60d_ann"]).to_numpy()
        trans_mask = ((va_all["vol_regime_3"] != "HIGH") & spike_mask)
        gap_mask = (va_all[f"max_gap_next_h_{horizon}"] >= 0.05).to_numpy()
        dn_mask = (va_all[t_cum] <= -0.05).to_numpy()

        slice_defs = [
            ("ALL", np.ones(len(va_all), dtype=bool)),
            ("WF-Fold 1", (va_all["fold"] == "WF-Fold 1").to_numpy()),
            ("WF-Fold 2", (va_all["fold"] == "WF-Fold 2").to_numpy()),
            ("WF-Fold 3", (va_all["fold"] == "WF-Fold 3").to_numpy()),
            ("MARCH_2020_SHOCK", ((va_all["Date"] >= "2020-02-24") & (va_all["Date"] <= "2020-05-29")).to_numpy()),
            ("REGIME_HIGH", (va_all["vol_regime_3"] == "HIGH").to_numpy()),
            ("REGIME_NORMAL", (va_all["vol_regime_3"] == "NORMAL").to_numpy()),
            ("REGIME_LOW", (va_all["vol_regime_3"] == "LOW").to_numpy()),
            ("HIGH_VOL_TRANSITION_SPIKE", trans_mask),
            ("SUDDEN_DAILY_GAP_GE5PCT", gap_mask),
            ("DOWNSIDE_SHOCK_LE_NEG5PCT", dn_mask),
        ]
        for s_name, m in slice_defs:
            sub = va_all.loc[m]
            diag_rows.append(_analyze_slice(sub, "ewma_30_ann", "m1_hw80", "m1_hw95", horizon, s_name, "I0_M1_Baseline"))
            diag_rows.append(_analyze_slice(sub, "ml_qlike_rv", "ml_hw80", "ml_hw95", horizon, s_name, "ML_LGBM_Gamma_PooledConf"))

    out = pd.DataFrame([r for r in diag_rows if r])
    out.to_csv(EXP_DIR / "tail_event_analysis.csv", index=False)
    print(out.to_string(index=False))


if __name__ == "__main__":
    main()
