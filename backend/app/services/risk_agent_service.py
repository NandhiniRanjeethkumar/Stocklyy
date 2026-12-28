"""
risk_agent_service.py
=====================
Task 15.4 — Independent Risk Analysis Agent & Cross-Agent Devil's Advocate Service.

Coordinates:
  - Live adjusted OHLCV acquisition & cleaning (`yahoo_finance.get_technical_ohlcv_history`)
  - Validation & freshness checks (`ml.technical_agent.core`, `technical_agent_service`)
  - Causal historical risk feature calculation (`ml.risk_agent.historical_risk_features`)
  - Promoted Task 15.3 ML inference (`M3_GJR_LGBM_Ensemble` 21d vol & `M1_GJR_GARCH_t_EVT` 5d 5% VaR/CVaR)
    with SHA256 verification and macOS-safe single-threaded execution
  - Explicitly attributed deterministic fallbacks (EWMA, GJR-GARCH-t, Cornish-Fisher,
    Historical Simulation, Empirical Drawdown Quantiles, Stress Scenarios; NO invented ML probs)
  - Devil's Advocate cross-agent contradiction engine (`ml.risk_agent.devils_advocate_design`)
"""

from __future__ import annotations

from datetime import datetime, timezone
import logging
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

try:
    from app.services.fundamental_agent_service import sanitize_for_strict_json
    from app.services.technical_agent_service import (
        resolve_symbol_and_market,
        validate_data_freshness,
    )
    from app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from ml.risk_agent.devils_advocate_design import (
        CrossAgentRiskSnapshot,
        evaluate_devils_advocate_rules,
    )
    from ml.risk_agent.live_risk_inference import (
        MIN_BARS_FOR_RISK_ANALYSIS,
        _fit_live_gjr_garch,
        compute_90d_scenario_stress_paths,
        compute_deterministic_fallbacks_and_scenarios,
        compute_live_historical_risk_dataframe,
        get_promoted_artifact_manifest_summary,
        predict_promoted_tail_5d_5pct,
        predict_promoted_volatility_21d,
        resolve_sector_index_for_live_symbol,
    )
    from ml.technical_agent.core import OHLCVValidationError, validate_and_prepare_ohlcv
except ImportError:
    from backend.app.services.fundamental_agent_service import sanitize_for_strict_json
    from backend.app.services.technical_agent_service import (
        resolve_symbol_and_market,
        validate_data_freshness,
    )
    from backend.app.services.yahoo_finance import DATA_SOURCE, get_technical_ohlcv_history
    from backend.ml.risk_agent.devils_advocate_design import (
        CrossAgentRiskSnapshot,
        evaluate_devils_advocate_rules,
    )
    from backend.ml.risk_agent.live_risk_inference import (
        MIN_BARS_FOR_RISK_ANALYSIS,
        _fit_live_gjr_garch,
        compute_90d_scenario_stress_paths,
        compute_deterministic_fallbacks_and_scenarios,
        compute_live_historical_risk_dataframe,
        get_promoted_artifact_manifest_summary,
        predict_promoted_tail_5d_5pct,
        predict_promoted_volatility_21d,
        resolve_sector_index_for_live_symbol,
    )
    from backend.ml.technical_agent.core import OHLCVValidationError, validate_and_prepare_ohlcv


logger = logging.getLogger(__name__)

RISK_MANDATORY_DISCLAIMER = (
    "Risk Analysis Agent outputs combine deterministic historical risk measurements, "
    "calibrated GJR-GARCH-t / LightGBM volatility and EVT tail estimators (promoted Task 15.3 NSE models only), "
    "and cross-agent Devil's Advocate contradiction rules. Targets without a Task 15.3 champion use "
    "explicit deterministic fallbacks or remain unavailable. Informational only; NOT investment advice."
)


def _risk_error(error_code: str, error_message: str) -> Dict[str, Any]:
    return sanitize_for_strict_json({
        "success": False,
        "agent_name": "Risk Analysis Agent",
        "analysis_mode": "quantitative_risk_and_devils_advocate",
        "risk_status": "UNAVAILABLE",
        "disclaimer": RISK_MANDATORY_DISCLAIMER,
        "overall_risk_level": None,
        "metadata": {},
        "model_metadata": {"promoted_artifacts": get_promoted_artifact_manifest_summary()},
        "historical_risk_metrics": {},
        "ml_volatility_21d": {"available": False, "estimation_type": "unavailable"},
        "tail_risk_5d_5pct": {"available": False, "estimation_type": "unavailable"},
        "deterministic_fallbacks": {},
        "downside_scenarios": [],
        "scenario_stress_90d": {"available": False, "estimation_type": "unavailable"},
        "risk_factors": [],
        "devils_advocate": {},
        "limitations": [],
        "unavailable_outputs": [],
        "error_code": error_code,
        "error": error_message,
    })


def _fetch_optional_context_frame(
    *,
    ticker: str,
    period: str,
    market_for_freshness: str,
    min_bars: int,
    reference_utc: Optional[datetime],
    align_max_date: Optional[str] = None,
) -> Tuple[Optional[pd.DataFrame], Optional[str]]:
    """Fetch, causally cap at `align_max_date` (avoiding 24h index pre-open bars), and freshness-check a context feed."""
    try:
        res = get_technical_ohlcv_history(ticker, period=period)
    except Exception as exc:
        return None, f"Failed retrieving context feed '{ticker}': {exc}"

    if not res or not res.get("success") or not res.get("data"):
        msg = (res or {}).get("message") or "Empty context response."
        return None, f"Unavailable context feed '{ticker}': {msg}"

    raw_rows = res["data"]
    if align_max_date:
        raw_rows = [row for row in raw_rows if str(row.get("date", "")) <= align_max_date]

    try:
        df, _ = validate_and_prepare_ohlcv(raw_rows, min_observations=min_bars)
    except OHLCVValidationError as exc:
        return None, f"Insufficient/invalid bars for context feed '{ticker}': {exc}"

    fresh = validate_data_freshness(
        latest_bar_date=str(df["date"].iloc[-1]),
        market=market_for_freshness,
        reference_utc=reference_utc,
    )
    if fresh.get("is_stale"):
        return None, f"Stale context feed '{ticker}': {fresh.get('message')}"

    return df, None


def _safe_num(val: Any, scale: float = 1.0, ndigits: int = 2) -> Optional[float]:
    try:
        num = float(val)
        if not np.isfinite(num):
            return None
        return round(num * scale, ndigits)
    except Exception:
        return None


_SENTINEL_LABELS = {"", "UNAVAILABLE", "INSUFFICIENT_DATA", "UNKNOWN", "N/A", "NONE", "NULL"}


def _clean_agent_label(val: Any) -> Optional[str]:
    if val is None:
        return None
    text = str(val).strip()
    if text.upper() in _SENTINEL_LABELS:
        return None
    return text


def _first_not_none(*values: Any) -> Any:
    for v in values:
        if v is not None:
            return v
    return None


def _extract_upstream_fields_for_devils_advocate(
    upstream_outputs: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Safely map real Stockly Fundamental, Technical, Forecast, and News agent
    schemas into CrossAgentRiskSnapshot inputs without fabricating missing fields.
    """
    if not isinstance(upstream_outputs, dict):
        return {}

    mapped: Dict[str, Any] = {}

    # 1. Fundamental Agent (`analyze_company_fundamentals` schema)
    fund = upstream_outputs.get("fundamental") or upstream_outputs.get("fundamental_analysis")
    if isinstance(fund, dict) and fund.get("success"):
        analysis = fund.get("analysis") or {}
        rev_list = analysis.get("revenue_earnings") or []
        debt_list = analysis.get("debt_stability") or []
        ratio_list = analysis.get("financial_ratios") or []
        prof_cls = analysis.get("profitability_classification") or {}
        cls_detail = prof_cls.get("detail") or []
        cls_summary = prof_cls.get("summary") or []
        quality = analysis.get("data_quality") or {}

        latest_rev = rev_list[-1] if isinstance(rev_list, list) and rev_list else {}
        latest_debt = debt_list[-1] if isinstance(debt_list, list) and debt_list else {}
        latest_rat = ratio_list[-1] if isinstance(ratio_list, list) and ratio_list else {}

        tier = cls_detail[-1].get("Classification") if isinstance(cls_detail, list) and cls_detail else None
        if not tier and isinstance(cls_summary, list):
            for row in cls_summary:
                if row.get("Item") == "Overall Profitability Class":
                    tier = row.get("Value")
                    break

        dq_status = quality.get("status")
        if not dq_status and isinstance(cls_summary, list):
            for row in cls_summary:
                if row.get("Item") == "Data Quality Status":
                    dq_status = row.get("Value")
                    break

        mapped["fundamental_profitability_class"] = _clean_agent_label(tier)
        mapped["debt_to_equity"] = _safe_num(latest_debt.get("Debt_to_Equity_Ratio"), ndigits=4)
        mapped["current_ratio"] = _safe_num(
            _first_not_none(latest_rat.get("Current_Ratio"), latest_debt.get("Current_Ratio")),
            ndigits=4,
        )
        mapped["revenue_growth_yoy_pct"] = _safe_num(latest_rev.get("Revenue_Growth_%"), ndigits=2)
        mapped["fundamental_data_quality"] = dq_status

    # 2. Technical Agent (`analyze_stock_technicals` schema)
    tech = upstream_outputs.get("technical") or upstream_outputs.get("technical_analysis")
    if isinstance(tech, dict) and tech.get("success"):
        trend = tech.get("trend_analysis") or {}
        mapped["technical_trend"] = _clean_agent_label(
            _first_not_none(trend.get("classification"), trend.get("overall_trend"), trend.get("direction"))
        )

    # 3. Technical Forecast (`generate_stock_forecast` schema)
    fc = upstream_outputs.get("forecast") or upstream_outputs.get("technical_forecast")
    if isinstance(fc, dict) and fc.get("success") and fc.get("forecast_status") != "UNAVAILABLE":
        f_proj = fc.get("summary_projection") or {}
        f_meth = fc.get("method") or {}
        pts = fc.get("forecast_points") or []
        end_pt = pts[-1] if pts else {}
        exp_pct = (
            f_proj.get("expected_pct_change")
            if f_proj.get("expected_pct_change") is not None
            else end_pt.get("expected_return_pct")
        )
        mapped["forecast_expected_return_pct"] = _safe_num(exp_pct, ndigits=4)
        mapped["forecast_model_kind"] = f_meth.get("model_kind")

    # 4. News & Sentiment Agent (`run_news_sentiment_agent` schema)
    news = upstream_outputs.get("news_sentiment") or upstream_outputs.get("news_and_sentiment")
    if isinstance(news, dict) and news.get("success") and news.get("sentiment_status") == "AVAILABLE":
        n_sum = news.get("summary") or {}
        overall = n_sum.get("overall") or {}
        mapped["news_sentiment_label"] = _clean_agent_label(overall.get("dominant_label"))
        mapped["news_confidence"] = _safe_num(overall.get("mean_confidence"), ndigits=4)

    return mapped


def evaluate_devils_advocate_from_outputs(
    *,
    symbol: str,
    horizon_sessions: int,
    risk_result: Optional[Dict[str, Any]],
    upstream_outputs: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Evaluate all 5 Devil's Advocate contradiction rules across available upstream agent outputs
    and Risk Agent measurements. Never fabricates unavailable probabilities or upstream ratios.
    """
    up_mapped = _extract_upstream_fields_for_devils_advocate(upstream_outputs)

    hist = (risk_result or {}).get("historical_risk_metrics") or {}
    ml_vol_21 = (risk_result or {}).get("ml_volatility_21d") or {}
    det = (risk_result or {}).get("deterministic_fallbacks") or {}
    vol_5d = det.get("volatility_5d") or {}
    tail_5 = (risk_result or {}).get("tail_risk_5d_5pct") or {}
    tail_21_5 = (det.get("tail_risk_estimates") or {}).get("h21_5pct") or {}
    dd_21 = det.get("drawdown_21d") or {}
    dp = det.get("downside_probabilities") or {}
    emp_freq = dp.get("descriptive_historical_frequencies") or {}

    if horizon_sessions <= 5:
        forecast_vol = _first_not_none(vol_5d.get("forecast_vol_ann_pct"), ml_vol_21.get("forecast_vol_ann_pct"))
        var_5 = tail_5.get("var_5pct_pct")
        cvar_5 = tail_5.get("cvar_5pct_pct")
        emp_loss_freq = emp_freq.get("empirical_5d_loss_ge_5pct_freq_pct")
    else:
        forecast_vol = _first_not_none(ml_vol_21.get("forecast_vol_ann_pct"), vol_5d.get("forecast_vol_ann_pct"))
        var_5 = tail_21_5.get("var_pct") if tail_21_5.get("var_pct") is not None else tail_5.get("var_5pct_pct")
        cvar_5 = tail_21_5.get("cvar_pct") if tail_21_5.get("cvar_pct") is not None else tail_5.get("cvar_5pct_pct")
        emp_loss_freq = emp_freq.get("empirical_21d_loss_ge_5pct_freq_pct")

    data_ts = ((risk_result or {}).get("metadata") or {}).get("latest_bar_date")

    snapshot = CrossAgentRiskSnapshot(
        symbol=symbol,
        horizon_sessions=horizon_sessions,
        data_timestamp=data_ts,
        forecast_expected_return_pct=up_mapped.get("forecast_expected_return_pct"),
        forecast_model_kind=up_mapped.get("forecast_model_kind"),
        technical_trend=up_mapped.get("technical_trend"),
        fundamental_profitability_class=up_mapped.get("fundamental_profitability_class"),
        debt_to_equity=up_mapped.get("debt_to_equity"),
        current_ratio=up_mapped.get("current_ratio"),
        revenue_growth_yoy_pct=up_mapped.get("revenue_growth_yoy_pct"),
        fundamental_data_quality=up_mapped.get("fundamental_data_quality"),
        news_sentiment_label=up_mapped.get("news_sentiment_label"),
        news_confidence=up_mapped.get("news_confidence"),
        forecast_vol_ann_pct=forecast_vol,
        vol_ratio_20_60=hist.get("vol_ratio_20_60"),
        # Task 15.3 rejected ML downside classifiers -> keep None unless explicitly supplied
        prob_loss_ge_5pct=None,
        prob_dd_ge_10pct=None,
        var_5pct_pct=var_5,
        cvar_5pct_pct=cvar_5,
        drawdown_52w_pct=hist.get("drawdown_52w_pct"),
        downside_beta_60d=hist.get("downside_beta_60d"),
        vix_level=hist.get("vix_level"),
        downside_semivol_20d_ann_pct=hist.get("downside_semivol_20d_ann_pct"),
        hist_dd21_p10_pct=dd_21.get("historical_p10_drawdown_pct"),
        historical_loss_ge5pct_freq_pct=emp_loss_freq,
    )
    return evaluate_devils_advocate_rules(snapshot)


def _derive_risk_factors_and_level(
    *,
    hist: Dict[str, Any],
    ml_vol_21: Dict[str, Any],
    tail_5: Dict[str, Any],
    det_vol_5: Dict[str, Any],
    da_res: Dict[str, Any],
) -> Tuple[List[Dict[str, Any]], str]:
    """Build transparent evidence-backed risk factors and overall risk tier."""
    factors: List[Dict[str, Any]] = []
    score = 0

    proj_vol = _first_not_none(
        ml_vol_21.get("forecast_vol_ann_pct"),
        det_vol_5.get("forecast_vol_ann_pct"),
        hist.get("ewma_30_ann_pct"),
    )
    if proj_vol is not None:
        if proj_vol >= 45.0:
            score += 2
            factors.append({
                "factor": "EXTREME_VOLATILITY",
                "severity": "HIGH",
                "evidence": f"Annualised volatility forecast={proj_vol:.2f}% (>= 45% threshold).",
            })
        elif proj_vol >= 30.0:
            score += 1
            factors.append({
                "factor": "ELEVATED_VOLATILITY",
                "severity": "MEDIUM",
                "evidence": f"Annualised volatility forecast={proj_vol:.2f}% (30%–45% elevated band).",
            })

    vol_ratio = hist.get("vol_ratio_20_60")
    if vol_ratio is not None and vol_ratio >= 1.25:
        score += 1
        factors.append({
            "factor": "SHORT_TERM_VOLATILITY_SPIKE",
            "severity": "MEDIUM",
            "evidence": f"20d/60d realised volatility ratio={vol_ratio:.2f}x (>= 1.25x expansion).",
        })

    dd_52w = hist.get("drawdown_52w_pct")
    if dd_52w is not None:
        if dd_52w <= -25.0:
            score += 2
            factors.append({
                "factor": "SEVERE_52W_DRAWDOWN",
                "severity": "HIGH",
                "evidence": f"Stock is {dd_52w:.2f}% below its trailing 52-week peak.",
            })
        elif dd_52w <= -15.0:
            score += 1
            factors.append({
                "factor": "MODERATE_52W_DRAWDOWN",
                "severity": "MEDIUM",
                "evidence": f"Stock is {dd_52w:.2f}% below its trailing 52-week peak.",
            })

    cvar5 = tail_5.get("cvar_5pct_pct")
    var5 = tail_5.get("var_5pct_pct")
    if cvar5 is not None and abs(cvar5) >= 12.0:
        score += 2
        factors.append({
            "factor": "SEVERE_LEFT_TAIL_LOSS_EXPOSURE",
            "severity": "HIGH",
            "evidence": f"5-session 5% VaR={var5}%, Expected Shortfall (CVaR)={cvar5:.2f}%.",
        })
    elif var5 is not None and abs(var5) >= 7.0:
        score += 1
        factors.append({
            "factor": "ELEVATED_5D_TAIL_VAR",
            "severity": "MEDIUM",
            "evidence": f"5-session 5% VaR={var5:.2f}% (exceeds 7% weekly tail threshold).",
        })

    down_beta = hist.get("downside_beta_60d")
    if down_beta is not None and down_beta >= 1.30:
        score += 1
        factors.append({
            "factor": "HIGH_DOWNSIDE_MARKET_BETA",
            "severity": "MEDIUM",
            "evidence": f"Trailing 60d downside beta={down_beta:.2f} (>= 1.30x selloff sensitivity).",
        })

    vix = hist.get("vix_level")
    if vix is not None and vix >= 25.0:
        score += 1
        factors.append({
            "factor": "MARKET_IMPLIED_VOL_STRESS",
            "severity": "MEDIUM",
            "evidence": f"Market VIX={vix:.2f} (>= 25.0 stress regime).",
        })

    gap_cnt = hist.get("gap_down_ge2pct_count_20d")
    if gap_cnt is not None and gap_cnt >= 2:
        score += 1
        factors.append({
            "factor": "OVERNIGHT_GAP_DOWN_FREQUENCY",
            "severity": "MEDIUM",
            "evidence": f"{int(gap_cnt)} overnight gap-down events <= -2% over the past 20 sessions.",
        })

    high_da = da_res.get("high_severity_count", 0)
    if high_da >= 2:
        score += 2
    elif high_da == 1 or da_res.get("challenge_count", 0) >= 2:
        score += 1

    if score >= 6:
        level = "CRITICAL"
    elif score >= 4:
        level = "HIGH"
    elif score >= 2:
        level = "ELEVATED"
    elif score >= 1:
        level = "MODERATE"
    else:
        level = "LOW"

    return factors, level


def analyze_stock_risk(
    symbol: str,
    market: Optional[str] = None,
    horizon: str = "1m",
    period: str = "2y",
    upstream_outputs: Optional[Dict[str, Any]] = None,
    reference_utc: Optional[datetime] = None,
) -> Dict[str, Any]:
    """
    Execute complete live Risk Analysis + Devil's Advocate assessment for a target stock.
    """
    generated_at = (reference_utc or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ")
    clean_horizon = horizon if horizon in ("1w", "1m") else "1m"
    horizon_sessions = 5 if clean_horizon == "1w" else 21
    clean_period = (period or "2y").strip().lower()
    if clean_period not in ("1y", "2y", "5y"):
        clean_period = "2y"

    try:
        normalized_symbol, resolved_market = resolve_symbol_and_market(symbol, market)
    except ValueError as exc:
        return _risk_error("INVALID_SYMBOL", str(exc))

    try:
        fetch_res = get_technical_ohlcv_history(normalized_symbol, period=clean_period)
    except Exception as exc:
        return _risk_error("PROVIDER_ERROR", f"Failed to retrieve market data from provider: {exc}")

    if not fetch_res or not fetch_res.get("success"):
        return _risk_error(
            (fetch_res or {}).get("error_type", "PROVIDER_ERROR"),
            (fetch_res or {}).get("message", "Unable to retrieve market data for risk analysis."),
        )

    raw_records = fetch_res.get("data") or []
    try:
        stock_df, validation_summary = validate_and_prepare_ohlcv(
            raw_records, min_observations=MIN_BARS_FOR_RISK_ANALYSIS
        )
    except OHLCVValidationError as exc:
        return _risk_error(exc.code, str(exc))

    latest_bar_date = str(stock_df["date"].iloc[-1])
    freshness = validate_data_freshness(
        latest_bar_date=latest_bar_date,
        market=resolved_market,
        reference_utc=reference_utc,
    )
    if freshness.get("is_stale"):
        return _risk_error("STALE_DATA", freshness["message"])

    limitations: List[str] = []
    unavailable_outputs: List[Dict[str, Any]] = []
    context_period = "2y" if clean_period == "1y" else clean_period

    nifty_df = vix_df = sector_df = broad_us_df = us_vix_df = fx_df = None
    sector_symbol = "^NSEI"

    if resolved_market == "NSE":
        sector_symbol = resolve_sector_index_for_live_symbol(
            normalized_symbol, yahoo_sector=fetch_res.get("sector")
        )
        nifty_df, nifty_err = _fetch_optional_context_frame(
            ticker="^NSEI", period=context_period, market_for_freshness="NSE", min_bars=60, reference_utc=reference_utc, align_max_date=latest_bar_date
        )
        if nifty_err:
            limitations.append(nifty_err)

        vix_df, vix_err = _fetch_optional_context_frame(
            ticker="^INDIAVIX", period=context_period, market_for_freshness="NSE", min_bars=60, reference_utc=reference_utc, align_max_date=latest_bar_date
        )
        if vix_err:
            limitations.append(vix_err)

        if sector_symbol != "^NSEI":
            sector_df, sec_err = _fetch_optional_context_frame(
                ticker=sector_symbol, period=context_period, market_for_freshness="NSE", min_bars=60, reference_utc=reference_utc, align_max_date=latest_bar_date
            )
            if sec_err:
                limitations.append(f"{sec_err} Degraded causal sector benchmark to ^NSEI.")
                sector_symbol = "^NSEI"

        # Best-effort live FX feed; never blocks risk computation
        fx_df, fx_err = _fetch_optional_context_frame(
            ticker="INR=X", period=context_period, market_for_freshness="NASDAQ", min_bars=20, reference_utc=reference_utc, align_max_date=latest_bar_date
        )
        if fx_err:
            limitations.append(f"Live INR/USD FX unavailable ({fx_err}).")
    else:
        # Optional non-NSE broad market & VIX for beta / stress context (deterministic only)
        broad_us_df, us_err = _fetch_optional_context_frame(
            ticker="^GSPC", period=context_period, market_for_freshness="NASDAQ", min_bars=60, reference_utc=reference_utc, align_max_date=latest_bar_date
        )
        if us_err:
            limitations.append(f"US broad benchmark (^GSPC) unavailable for beta calculation: {us_err}")
        us_vix_df, uvix_err = _fetch_optional_context_frame(
            ticker="^VIX", period=context_period, market_for_freshness="NASDAQ", min_bars=60, reference_utc=reference_utc, align_max_date=latest_bar_date
        )
        if uvix_err:
            limitations.append(f"US implied volatility (^VIX) unavailable: {uvix_err}")

    try:
        ctx_bundle = compute_live_historical_risk_dataframe(
            symbol=normalized_symbol,
            market=resolved_market,
            stock_df=stock_df,
            nifty_df=nifty_df,
            vix_df=vix_df,
            sector_df=sector_df,
            sector_symbol=sector_symbol,
            broad_us_df=broad_us_df,
            us_vix_df=us_vix_df,
            fx_df=fx_df,
        )
        feat_df = ctx_bundle["feature_df"]
        latest_row = feat_df.iloc[-1]

        log_rets = feat_df["log_ret_1d"].to_numpy(dtype=np.float64)
        ewma_arr = feat_df["ewma_30_ann"].to_numpy(dtype=np.float64)
        gjr_h5, gjr_info_h5 = _fit_live_gjr_garch(log_rets, ewma_arr, horizon=5)
        gjr_h21, gjr_info_h21 = _fit_live_gjr_garch(log_rets, ewma_arr, horizon=21)

        det_bundle = compute_deterministic_fallbacks_and_scenarios(
            feat_df=feat_df,
            gjr_vol_h5=gjr_h5,
            gjr_info_h5=gjr_info_h5,
            gjr_vol_h21=gjr_h21,
            gjr_info_h21=gjr_info_h21,
            data_timestamp=latest_bar_date,
        )
        currency = "USD" if resolved_market in ("NASDAQ", "NYSE") else "INR"
        scenario_stress_90d = compute_90d_scenario_stress_paths(
            feat_df=feat_df,
            gjr_info=gjr_info_h21,
            data_timestamp=latest_bar_date,
            currency=currency,
            calendar_days=90,
        )

        ml_vol_21 = predict_promoted_volatility_21d(
            feat_df=feat_df,
            market=resolved_market,
            gjr_vol_h21=gjr_h21,
            gjr_info_h21=gjr_info_h21,
            data_timestamp=latest_bar_date,
        )
        cf_5_v, cf_5_es = det_bundle["cf_5d_5pct_tuple"]
        tail_5_5 = predict_promoted_tail_5d_5pct(
            feat_df=feat_df,
            market=resolved_market,
            gjr_vol_h5=gjr_h5,
            gjr_info_h5=gjr_info_h5,
            cf_var_5d_5pct=cf_5_v,
            cf_cvar_5d_5pct=cf_5_es,
            data_timestamp=latest_bar_date,
        )
    except Exception as exc:
        logger.error(f"Risk calculation failed for {normalized_symbol}: {exc}", exc_info=True)
        return _risk_error("CALCULATION_ERROR", f"Risk analysis calculation error: {exc}")

    historical_risk_metrics = {
        "latest_close": _safe_num(latest_row.get("Close"), ndigits=2),
        "rv_20d_ann_pct": _safe_num(latest_row.get("rv_20d_ann"), scale=100.0),
        "rv_60d_ann_pct": _safe_num(latest_row.get("rv_60d_ann"), scale=100.0),
        "rv_252d_ann_pct": _safe_num(latest_row.get("rv_252d_ann"), scale=100.0),
        "ewma_30_ann_pct": _safe_num(latest_row.get("ewma_30_ann"), scale=100.0),
        "downside_semivol_20d_ann_pct": _safe_num(latest_row.get("downside_semivol_20d_ann"), scale=100.0),
        "downside_semivol_60d_ann_pct": _safe_num(latest_row.get("downside_semivol_60d_ann"), scale=100.0),
        "vol_ratio_20_60": _safe_num(latest_row.get("vol_ratio_20_60"), ndigits=3),
        "hist_max_drawdown_to_date_pct": _safe_num(latest_row.get("hist_max_drawdown_to_date"), scale=100.0),
        "drawdown_52w_pct": _safe_num(latest_row.get("drawdown_52w_pct"), scale=100.0),
        "underwater_days_52w": _safe_num(latest_row.get("underwater_days_52w"), ndigits=0),
        "max_recovery_duration_days": _safe_num(latest_row.get("max_recovery_duration_to_date"), ndigits=0),
        "last_completed_recovery_days": _safe_num(latest_row.get("last_completed_recovery_days"), ndigits=0),
        "beta_mkt_60d": _safe_num(latest_row.get("beta_mkt_60d"), ndigits=3),
        "beta_mkt_252d": _safe_num(latest_row.get("beta_mkt_252d"), ndigits=3),
        "downside_beta_60d": _safe_num(latest_row.get("downside_beta_60d"), ndigits=3),
        "downside_beta_252d": _safe_num(latest_row.get("downside_beta_252d"), ndigits=3),
        "sector_beta_60d": _safe_num(latest_row.get("sector_beta_60d"), ndigits=3),
        "sector_corr_60d": _safe_num(latest_row.get("sector_corr_60d"), ndigits=3),
        "idiosyncratic_vol_60d_ann_pct": _safe_num(latest_row.get("idiosyncratic_vol_60d_ann"), scale=100.0),
        "idiosyncratic_var_share_60d": _safe_num(latest_row.get("idiosyncratic_var_share_60d"), ndigits=3),
        "overnight_gap_1d_pct": _safe_num(latest_row.get("overnight_gap_1d"), scale=100.0),
        "overnight_gap_abs_mean_20d_pct": _safe_num(latest_row.get("overnight_gap_abs_mean_20d"), scale=100.0),
        "overnight_gap_max_abs_20d_pct": _safe_num(latest_row.get("overnight_gap_max_abs_20d"), scale=100.0),
        "gap_down_ge2pct_count_20d": _safe_num(latest_row.get("gap_down_ge2pct_count_20d"), ndigits=0),
        "vol_rel_20d": _safe_num(latest_row.get("vol_rel_20d"), ndigits=3),
        "amihud_illiq_20d": _safe_num(latest_row.get("amihud_illiq_20d"), ndigits=5),
        "vix_level": _safe_num(latest_row.get("vix_level"), ndigits=2),
        "vrp_20d_pct": _safe_num(latest_row.get("vrp_20d"), scale=100.0),
        "benchmark_symbol": ctx_bundle["benchmark_symbol"],
        "vix_symbol": ctx_bundle["vix_symbol"],
        "sector_index_symbol": sector_symbol if resolved_market == "NSE" else None,
        "data_timestamp": latest_bar_date,
        "estimation_type": "deterministic_calculation",
    }

    deterministic_fallbacks = {
        "volatility_5d": det_bundle["volatility_5d"],
        "tail_risk_estimates": det_bundle["tail_estimates"],
        "drawdown_21d": det_bundle["drawdown_21d"],
        "downside_probabilities": det_bundle["downside_probabilities"],
    }

    partial_result_for_da = {
        "metadata": {"latest_bar_date": latest_bar_date},
        "historical_risk_metrics": historical_risk_metrics,
        "ml_volatility_21d": ml_vol_21,
        "tail_risk_5d_5pct": tail_5_5,
        "deterministic_fallbacks": deterministic_fallbacks,
    }
    da_res = evaluate_devils_advocate_from_outputs(
        symbol=normalized_symbol,
        horizon_sessions=horizon_sessions,
        risk_result=partial_result_for_da,
        upstream_outputs=upstream_outputs,
    )

    risk_factors, overall_risk_level = _derive_risk_factors_and_level(
        hist=historical_risk_metrics,
        ml_vol_21=ml_vol_21,
        tail_5=tail_5_5,
        det_vol_5=det_bundle["volatility_5d"],
        da_res=da_res,
    )

    limitations.extend(ml_vol_21.get("limitations") or [])
    limitations.extend(tail_5_5.get("limitations") or [])
    limitations.append(
        "Downside probability ML models remain unpromoted (NO USEFUL ML CHAMPION in Task 15.3); "
        "no ML probabilities are fabricated or served."
    )
    if resolved_market != "NSE":
        limitations.append(
            f"Market '{resolved_market}' is outside the Task 15.3 NSE ML calibration universe; "
            "all estimates strictly use deterministic single-stock / benchmark calculations."
        )

    unavailable_outputs.append({
        "output": "downside_probabilities",
        "status": "unavailable",
        "reason": "NO USEFUL ML CHAMPION in Task 15.3 across all 4 binary downside probability targets.",
    })
    if not ml_vol_21.get("ml_eligible"):
        unavailable_outputs.append({
            "output": "ml_volatility_21d_trained_ml",
            "status": "fallback_to_deterministic" if ml_vol_21.get("available") else "unavailable",
            "reason": ml_vol_21.get("fallback_reason"),
        })
    if not tail_5_5.get("ml_eligible"):
        unavailable_outputs.append({
            "output": "tail_risk_5d_5pct_evt_ml",
            "status": "fallback_to_deterministic" if tail_5_5.get("available") else "unavailable",
            "reason": tail_5_5.get("fallback_reason"),
        })

    # Deduplicate limitations cleanly while preserving order
    seen_lim = set()
    clean_limitations: List[str] = []
    for item in limitations:
        if item and item not in seen_lim:
            seen_lim.add(item)
            clean_limitations.append(item)

    return sanitize_for_strict_json({
        "success": True,
        "agent_name": "Risk Analysis Agent",
        "analysis_mode": "hybrid_promoted_ml_and_deterministic_risk",
        "risk_status": "AVAILABLE",
        "disclaimer": RISK_MANDATORY_DISCLAIMER,
        "overall_risk_level": overall_risk_level,
        "metadata": {
            "symbol": normalized_symbol,
            "company_name": fetch_res.get("company_name"),
            "market": resolved_market,
            "currency": "USD" if resolved_market in ("NASDAQ", "NYSE") else "INR",
            "data_source": fetch_res.get("data_source") or DATA_SOURCE,
            "analysis_timestamp": generated_at,
            "latest_bar_date": latest_bar_date,
            "freshness_status": freshness.get("freshness_status"),
            "observation_count": int(len(stock_df)),
            "requested_horizon": clean_horizon,
            "horizon_sessions": horizon_sessions,
            "lookback_period": clean_period,
            "cleaning_summary": validation_summary,
        },
        "model_metadata": {
            "promoted_artifacts": get_promoted_artifact_manifest_summary(),
            "volatility_21d_model_kind": ml_vol_21.get("estimation_type"),
            "tail_5d_5pct_model_kind": tail_5_5.get("estimation_type"),
            "unpromoted_workstreams": [
                "volatility_h5",
                "downside_probability_all",
                "tail_h5_alpha10",
                "tail_h21_alpha5",
                "tail_h21_alpha10",
                "drawdown_21d",
            ],
        },
        "historical_risk_metrics": historical_risk_metrics,
        "ml_volatility_21d": ml_vol_21,
        "tail_risk_5d_5pct": tail_5_5,
        "deterministic_fallbacks": deterministic_fallbacks,
        "downside_scenarios": det_bundle["downside_scenarios"],
        "scenario_stress_90d": scenario_stress_90d,
        "risk_factors": risk_factors,
        "devils_advocate": da_res,
        "limitations": clean_limitations,
        "unavailable_outputs": unavailable_outputs,
        "error_code": None,
        "error": None,
    })
