"""
devils_advocate_design.py
=========================
Task 15.3 Section 6 — Devil's Advocate & Cross-Agent Contradiction Challenger Specification.

This research module defines the exact structured input contracts and deterministic
contradiction rules used by the upcoming Risk Analysis Agent (Task 15.4) to challenge
optimistic conclusions from Fundamental, Technical, Price Forecast, and News & Sentiment
agents.

NOTE: Standalone design/evaluation module ONLY for Task 15.3.
NOT integrated into the live Central Multi-Agent Orchestrator yet.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class OptimismChallengeFlag:
    rule_id: str
    severity: str  # HIGH | MEDIUM | LOW
    conflicting_agents: List[str]
    optimistic_claim: str
    risk_counter_evidence: str
    explanation: str
    affected_agent: str = "unknown"
    timestamp_utc: Optional[str] = None
    evidence: Dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class CrossAgentRiskSnapshot:
    """Inputs collected across upstream agents + Risk Agent quantitative estimates."""

    symbol: str
    horizon_sessions: int = 21
    data_timestamp: Optional[str] = None
    # Upstream agent outputs (optional; missing preserves None)
    forecast_expected_return_pct: Optional[float] = None
    forecast_model_kind: Optional[str] = None
    technical_trend: Optional[str] = None
    fundamental_profitability_class: Optional[str] = None
    debt_to_equity: Optional[float] = None
    current_ratio: Optional[float] = None
    revenue_growth_yoy_pct: Optional[float] = None
    fundamental_data_quality: Optional[str] = None
    news_sentiment_label: Optional[str] = None
    news_confidence: Optional[float] = None
    # Quantitative Risk Agent estimates (ML probabilities remain None if unpromoted)
    forecast_vol_ann_pct: Optional[float] = None
    vol_ratio_20_60: Optional[float] = None
    prob_loss_ge_5pct: Optional[float] = None
    prob_dd_ge_10pct: Optional[float] = None
    var_5pct_pct: Optional[float] = None
    cvar_5pct_pct: Optional[float] = None
    drawdown_52w_pct: Optional[float] = None
    downside_beta_60d: Optional[float] = None
    vix_level: Optional[float] = None
    # Measured deterministic downside risk signals (never fabricated ML probabilities)
    downside_semivol_20d_ann_pct: Optional[float] = None
    hist_dd21_p10_pct: Optional[float] = None
    historical_loss_ge5pct_freq_pct: Optional[float] = None


_SENTINEL_LABELS = {"", "UNAVAILABLE", "INSUFFICIENT_DATA", "UNKNOWN", "N/A", "NONE", "NULL"}


def _is_valid_label(val: Optional[str]) -> bool:
    if val is None:
        return False
    return str(val).strip().upper() not in _SENTINEL_LABELS


def evaluate_devils_advocate_rules(snapshot: CrossAgentRiskSnapshot) -> Dict[str, Any]:
    """
    Evaluate deterministic, evidence-backed contradiction rules challenging
    optimistic signals from other Stockly agents. Zero fabricated data.
    Explicitly distinguishes genuine cross-agent contradictions from incomplete data.
    """
    evaluated_at_utc = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    rule_ts = snapshot.data_timestamp or evaluated_at_utc
    challenges: List[OptimismChallengeFlag] = []
    incomplete_data_notices: List[str] = []
    missing_evidence_notices: List[str] = []

    has_fund_signal = any((
        _is_valid_label(snapshot.fundamental_profitability_class),
        snapshot.debt_to_equity is not None,
        snapshot.current_ratio is not None,
        snapshot.revenue_growth_yoy_pct is not None,
    ))
    has_tech_signal = _is_valid_label(snapshot.technical_trend)
    has_forecast_signal = snapshot.forecast_expected_return_pct is not None
    has_news_signal = _is_valid_label(snapshot.news_sentiment_label)
    has_risk_evidence = any(
        val is not None
        for val in (
            snapshot.forecast_vol_ann_pct,
            snapshot.vol_ratio_20_60,
            snapshot.prob_loss_ge_5pct,
            snapshot.prob_dd_ge_10pct,
            snapshot.var_5pct_pct,
            snapshot.cvar_5pct_pct,
            snapshot.drawdown_52w_pct,
            snapshot.downside_beta_60d,
            snapshot.vix_level,
            snapshot.downside_semivol_20d_ann_pct,
            snapshot.hist_dd21_p10_pct,
            snapshot.historical_loss_ge5pct_freq_pct,
        )
    )

    if not has_fund_signal:
        msg = "Fundamental agent metrics unavailable; DA_02 balance-sheet contradiction checks skipped."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    if not has_tech_signal and not has_forecast_signal:
        msg = "Technical trend and price forecast unavailable; DA_01/DA_04/DA_05 bullish price checks skipped or partial."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    elif not has_tech_signal:
        msg = "Technical trend unavailable; DA_01/DA_05 rely on price forecast only."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    elif not has_forecast_signal:
        msg = "Price forecast unavailable; DA_04 upside-vs-tail-loss check skipped."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    if not has_news_signal:
        msg = "News & Sentiment label unavailable; DA_03 headline optimism check skipped."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    if not has_risk_evidence:
        msg = "Quantitative Risk Agent metrics unavailable; risk-based contradiction checks skipped."
        incomplete_data_notices.append(msg)
        missing_evidence_notices.append(msg)
    if snapshot.prob_loss_ge_5pct is None and snapshot.prob_dd_ge_10pct is None:
        # Informational disclosure only: Task 15.3 rejected ML downside classifiers, so live
        # evaluations rely on deterministic volatility, drawdown, and tail VaR/CVaR evidence.
        incomplete_data_notices.append(
            "ML downside probabilities unavailable (NO USEFUL ML CHAMPION in Task 15.3); "
            "DA_01 uses only measured historical/tail downside indicators when present."
        )

    exp_ret = snapshot.forecast_expected_return_pct
    tech_upper = str(snapshot.technical_trend).strip().upper() if has_tech_signal else ""
    trend_up = tech_upper in {"UPWARD", "BULLISH", "UPTREND"}
    trend_down = tech_upper in {"DOWNWARD", "BEARISH", "DOWNTREND"}
    optimistic_price = (exp_ret is not None and exp_ret > 1.0) or trend_up
    news_upper = str(snapshot.news_sentiment_label).strip().upper() if has_news_signal else ""
    news_conf_txt = f"{snapshot.news_confidence:.2f}" if snapshot.news_confidence is not None else "N/A"

    # Rule 1: Positive Technical/ML Forecast vs High Downside / Drawdown Risk
    ml_prob_high = (
        (snapshot.prob_loss_ge_5pct is not None and snapshot.prob_loss_ge_5pct >= 0.25)
        or (snapshot.prob_dd_ge_10pct is not None and snapshot.prob_dd_ge_10pct >= 0.30)
    )
    det_downside_high = (
        (snapshot.hist_dd21_p10_pct is not None and snapshot.hist_dd21_p10_pct <= -10.0)
        or (snapshot.downside_semivol_20d_ann_pct is not None and snapshot.downside_semivol_20d_ann_pct >= 35.0)
        or (snapshot.historical_loss_ge5pct_freq_pct is not None and snapshot.historical_loss_ge5pct_freq_pct >= 25.0)
        or (snapshot.var_5pct_pct is not None and snapshot.var_5pct_pct <= -8.0)
    )
    if optimistic_price and (ml_prob_high or det_downside_high):
        ev_parts: List[str] = []
        if snapshot.prob_loss_ge_5pct is not None and snapshot.prob_loss_ge_5pct >= 0.25:
            ev_parts.append(f"Predicted P(loss >= 5%)={snapshot.prob_loss_ge_5pct * 100:.1f}%")
        if snapshot.prob_dd_ge_10pct is not None and snapshot.prob_dd_ge_10pct >= 0.30:
            ev_parts.append(f"Predicted P(max drawdown >= 10%)={snapshot.prob_dd_ge_10pct * 100:.1f}%")
        if snapshot.hist_dd21_p10_pct is not None and snapshot.hist_dd21_p10_pct <= -10.0:
            ev_parts.append(f"Trailing 21d drawdown 10th-pct={snapshot.hist_dd21_p10_pct:.2f}%")
        if snapshot.downside_semivol_20d_ann_pct is not None and snapshot.downside_semivol_20d_ann_pct >= 35.0:
            ev_parts.append(f"Downside semivol(20d ann)={snapshot.downside_semivol_20d_ann_pct:.2f}%")
        if snapshot.historical_loss_ge5pct_freq_pct is not None and snapshot.historical_loss_ge5pct_freq_pct >= 25.0:
            ev_parts.append(f"Empirical {snapshot.horizon_sessions}d loss>=5% freq={snapshot.historical_loss_ge5pct_freq_pct:.1f}%")
        if snapshot.var_5pct_pct is not None and snapshot.var_5pct_pct <= -8.0:
            ev_parts.append(f"Tail 5% VaR={snapshot.var_5pct_pct:.2f}%")

        challenges.append(
            OptimismChallengeFlag(
                rule_id="DA_01_BULLISH_TECH_VS_HIGH_DOWNSIDE_PROB",
                severity="HIGH",
                conflicting_agents=["technical", "forecast", "risk"],
                affected_agent="technical" if trend_up else "forecast",
                timestamp_utc=rule_ts,
                optimistic_claim=(
                    f"Technical trend={snapshot.technical_trend or 'N/A'}, "
                    f"expected {snapshot.horizon_sessions}d return={exp_ret if exp_ret is not None else 'N/A'}%."
                ),
                risk_counter_evidence="; ".join(ev_parts),
                evidence={
                    "technical_trend": snapshot.technical_trend,
                    "forecast_expected_return_pct": exp_ret,
                    "prob_loss_ge_5pct": snapshot.prob_loss_ge_5pct,
                    "prob_dd_ge_10pct": snapshot.prob_dd_ge_10pct,
                    "hist_dd21_p10_pct": snapshot.hist_dd21_p10_pct,
                    "downside_semivol_20d_ann_pct": snapshot.downside_semivol_20d_ann_pct,
                    "historical_loss_ge5pct_freq_pct": snapshot.historical_loss_ge5pct_freq_pct,
                    "var_5pct_pct": snapshot.var_5pct_pct,
                },
                explanation=(
                    "Point upside forecasts or bullish technical trends overlook elevated downside severity "
                    "indicated by measured downside volatility, historical drawdown tails, or tail VaR."
                ),
            )
        )

    # Rule 2: Positive Fundamental Profitability vs Leverage / Liquidity / Growth Deterioration
    prof_cls = str(snapshot.fundamental_profitability_class or "").strip().lower()
    negated_prof = any(
        neg in prof_cls
        for neg in ("unprofitable", "non-profitable", "non profitable", "not profitable", "weak", "loss", "poor")
    )
    weak_fund = _is_valid_label(snapshot.fundamental_profitability_class) and negated_prof
    optimistic_fund = (
        _is_valid_label(snapshot.fundamental_profitability_class)
        and not negated_prof
        and any(k in prof_cls for k in ("highly profitable", "strong", "profitable"))
    )
    if optimistic_fund:
        deteriorations: List[str] = []
        if snapshot.debt_to_equity is not None and snapshot.debt_to_equity >= 1.5:
            deteriorations.append(f"Debt/Equity={snapshot.debt_to_equity:.2f} (>=1.5x)")
        if snapshot.current_ratio is not None and snapshot.current_ratio < 1.0:
            deteriorations.append(f"Current Ratio={snapshot.current_ratio:.2f} (<1.0x)")
        if snapshot.revenue_growth_yoy_pct is not None and snapshot.revenue_growth_yoy_pct < 0.0:
            deteriorations.append(f"YoY Revenue Growth={snapshot.revenue_growth_yoy_pct:.1f}%")
        if str(snapshot.fundamental_data_quality or "").upper() in {"CRITICAL", "WARNING", "DEGRADED"}:
            deteriorations.append(f"Data Quality={snapshot.fundamental_data_quality}")
        if deteriorations:
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_02_PROFITABLE_VS_BALANCE_SHEET_STRAIN",
                    severity="HIGH" if len(deteriorations) >= 2 else "MEDIUM",
                    conflicting_agents=["fundamental", "risk"],
                    affected_agent="fundamental",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Fundamental rating='{snapshot.fundamental_profitability_class}'.",
                    risk_counter_evidence="; ".join(deteriorations),
                    evidence={
                        "fundamental_profitability_class": snapshot.fundamental_profitability_class,
                        "debt_to_equity": snapshot.debt_to_equity,
                        "current_ratio": snapshot.current_ratio,
                        "revenue_growth_yoy_pct": snapshot.revenue_growth_yoy_pct,
                        "fundamental_data_quality": snapshot.fundamental_data_quality,
                    },
                    explanation=(
                        "Historical accounting profitability does not offset balance-sheet leverage, "
                        "short-term liquidity strain, contracting revenues, or missing filing quality."
                    ),
                )
            )

    # Rule 3: Positive News Sentiment vs Volatility Surge or Deep Existing Drawdown
    news_pos = has_news_signal and str(snapshot.news_sentiment_label).strip().upper() == "POSITIVE"
    vol_surge = snapshot.vol_ratio_20_60 is not None and snapshot.vol_ratio_20_60 >= 1.25
    high_vol = snapshot.forecast_vol_ann_pct is not None and snapshot.forecast_vol_ann_pct >= 40.0
    deep_dd = snapshot.drawdown_52w_pct is not None and snapshot.drawdown_52w_pct <= -20.0
    if news_pos and (vol_surge or high_vol or deep_dd):
        reasons = []
        if snapshot.forecast_vol_ann_pct is not None and high_vol:
            reasons.append(f"Forecast vol={snapshot.forecast_vol_ann_pct:.1f}% ann")
        if snapshot.vol_ratio_20_60 is not None and vol_surge:
            reasons.append(f"Vol shock ratio 20d/60d={snapshot.vol_ratio_20_60:.2f}x")
        if snapshot.drawdown_52w_pct is not None and deep_dd:
            reasons.append(f"52w Drawdown={snapshot.drawdown_52w_pct:.1f}%")
        conf_txt = f"{snapshot.news_confidence:.2f}" if snapshot.news_confidence is not None else "N/A"
        challenges.append(
            OptimismChallengeFlag(
                rule_id="DA_03_POSITIVE_NEWS_VS_ELEVATED_MARKET_STRESS",
                severity="MEDIUM",
                conflicting_agents=["news_sentiment", "risk"],
                affected_agent="news_sentiment",
                timestamp_utc=rule_ts,
                optimistic_claim=(
                    f"FinBERT News sentiment=POSITIVE (conf={conf_txt})."
                ),
                risk_counter_evidence="; ".join(reasons),
                evidence={
                    "news_sentiment_label": snapshot.news_sentiment_label,
                    "news_confidence": snapshot.news_confidence,
                    "forecast_vol_ann_pct": snapshot.forecast_vol_ann_pct,
                    "vol_ratio_20_60": snapshot.vol_ratio_20_60,
                    "drawdown_52w_pct": snapshot.drawdown_52w_pct,
                },
                explanation=(
                    "Favourable recent headlines coincide with heightened market volatility or a deep "
                    "52-week drawdown; headline optimism may lag price-implied uncertainty."
                ),
            )
        )

    # Rule 4: Positive Expected Return vs Asymmetric Left-Tail VaR / CVaR Loss Severity
    if exp_ret is not None and exp_ret > 0.0 and snapshot.cvar_5pct_pct is not None:
        if abs(snapshot.cvar_5pct_pct) >= max(8.0, 2.5 * exp_ret):
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_04_UPSIDE_VS_ASYMMETRIC_TAIL_LOSS",
                    severity="HIGH",
                    conflicting_agents=["forecast", "risk"],
                    affected_agent="forecast",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Expected {snapshot.horizon_sessions}d return=+{exp_ret:.2f}%.",
                    risk_counter_evidence=(
                        f"Tail 5% VaR={snapshot.var_5pct_pct if snapshot.var_5pct_pct is not None else 'N/A'}%, "
                        f"CVaR (Expected Shortfall)={snapshot.cvar_5pct_pct:.2f}%."
                    ),
                    evidence={
                        "forecast_expected_return_pct": exp_ret,
                        "var_5pct_pct": snapshot.var_5pct_pct,
                        "cvar_5pct_pct": snapshot.cvar_5pct_pct,
                    },
                    explanation=(
                        "Left-tail expected shortfall magnitude substantially exceeds the central upside "
                        "estimate, creating unfavourable reward-to-tail-risk asymmetry."
                    ),
                )
            )

    # Rule 5: Optimistic Outlook vs Adverse Systemic / Downside Market Beta Stress
    if optimistic_price and (
        (snapshot.downside_beta_60d is not None and snapshot.downside_beta_60d >= 1.30)
        or (snapshot.vix_level is not None and snapshot.vix_level >= 25.0)
    ):
        stress_parts = []
        if snapshot.downside_beta_60d is not None and snapshot.downside_beta_60d >= 1.30:
            stress_parts.append(f"Downside Beta(60d)={snapshot.downside_beta_60d:.2f}")
        if snapshot.vix_level is not None and snapshot.vix_level >= 25.0:
            stress_parts.append(f"Market VIX={snapshot.vix_level:.2f} (>=25 stress threshold)")
        challenges.append(
            OptimismChallengeFlag(
                rule_id="DA_05_OUTLOOK_VS_SYSTEMIC_DOWNSIDE_EXPOSURE",
                severity="MEDIUM",
                conflicting_agents=["technical", "forecast", "risk"],
                affected_agent="technical" if trend_up else "forecast",
                timestamp_utc=rule_ts,
                optimistic_claim="Bullish price/technical stance under systemic risk.",
                risk_counter_evidence="; ".join(stress_parts),
                evidence={
                    "technical_trend": snapshot.technical_trend,
                    "forecast_expected_return_pct": exp_ret,
                    "downside_beta_60d": snapshot.downside_beta_60d,
                    "vix_level": snapshot.vix_level,
                },
                explanation=(
                    "High downside beta or elevated implied market volatility amplifies losses disproportionately "
                    "during market selloffs."
                ),
            )
        )

    # Rule 6 (Inter-Agent): Bearish Technical Trend vs Positive News Sentiment
    if trend_down and news_upper == "POSITIVE":
        challenges.append(
            OptimismChallengeFlag(
                rule_id="DA_06_BEARISH_TECH_VS_POSITIVE_NEWS",
                severity="MEDIUM",
                conflicting_agents=["technical", "news_sentiment"],
                affected_agent="news_sentiment",
                timestamp_utc=rule_ts,
                optimistic_claim=f"FinBERT News sentiment=POSITIVE (conf={news_conf_txt}).",
                risk_counter_evidence=f"Technical trend={snapshot.technical_trend}.",
                evidence={
                    "technical_trend": snapshot.technical_trend,
                    "news_sentiment_label": snapshot.news_sentiment_label,
                    "news_confidence": snapshot.news_confidence,
                },
                explanation=(
                    "Positive recent news sentiment diverges from a bearish technical price trend; "
                    "headlines may lag weakening price momentum or distribution."
                ),
            )
        )

    # Rule 7 (Inter-Agent): Forecast Return vs Technical Trend Direction (bidirectional, >=1.5% threshold)
    if has_tech_signal and has_forecast_signal:
        if trend_down and exp_ret >= 1.5:
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_07_FORECAST_VS_TECHNICAL_DIRECTION",
                    severity="MEDIUM",
                    conflicting_agents=["forecast", "technical"],
                    affected_agent="forecast",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Expected {snapshot.horizon_sessions}d return=+{exp_ret:.2f}%.",
                    risk_counter_evidence=f"Technical trend={snapshot.technical_trend}.",
                    evidence={
                        "forecast_expected_return_pct": exp_ret,
                        "technical_trend": snapshot.technical_trend,
                        "threshold_pct": 1.5,
                    },
                    explanation=(
                        "Bullish forecast return opposes the current bearish technical trend; "
                        "verify whether mean-reversion assumptions conflict with ongoing momentum."
                    ),
                )
            )
        elif trend_up and exp_ret <= -1.5:
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_07_FORECAST_VS_TECHNICAL_DIRECTION",
                    severity="MEDIUM",
                    conflicting_agents=["technical", "forecast"],
                    affected_agent="technical",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Technical trend={snapshot.technical_trend}.",
                    risk_counter_evidence=f"Expected {snapshot.horizon_sessions}d return={exp_ret:.2f}%.",
                    evidence={
                        "forecast_expected_return_pct": exp_ret,
                        "technical_trend": snapshot.technical_trend,
                        "threshold_pct": -1.5,
                    },
                    explanation=(
                        "Bullish technical trend opposes a materially negative forecast return; "
                        "short-term momentum may not align with expected horizon drift."
                    ),
                )
            )

    # Rule 8 (Inter-Agent): Positive Fundamental Profitability vs Negative News Sentiment (divergence, escalates with evidence)
    if optimistic_fund and news_upper == "NEGATIVE":
        escalation_evidence: List[str] = []
        if snapshot.news_confidence is not None and snapshot.news_confidence >= 0.70:
            escalation_evidence.append(f"News confidence={snapshot.news_confidence:.2f} (>=0.70)")
        if snapshot.drawdown_52w_pct is not None and snapshot.drawdown_52w_pct <= -15.0:
            escalation_evidence.append(f"52w Drawdown={snapshot.drawdown_52w_pct:.1f}%")
        if snapshot.vol_ratio_20_60 is not None and snapshot.vol_ratio_20_60 >= 1.25:
            escalation_evidence.append(f"Vol shock ratio 20d/60d={snapshot.vol_ratio_20_60:.2f}x")
        news_counter_parts = [f"FinBERT News sentiment=NEGATIVE (conf={news_conf_txt})"] + escalation_evidence
        challenges.append(
            OptimismChallengeFlag(
                rule_id="DA_08_POSITIVE_FUNDAMENTAL_VS_NEGATIVE_NEWS",
                severity="MEDIUM" if escalation_evidence else "LOW",
                conflicting_agents=["fundamental", "news_sentiment"],
                affected_agent="fundamental",
                timestamp_utc=rule_ts,
                optimistic_claim=f"Fundamental rating='{snapshot.fundamental_profitability_class}'.",
                risk_counter_evidence="; ".join(news_counter_parts),
                evidence={
                    "fundamental_profitability_class": snapshot.fundamental_profitability_class,
                    "news_sentiment_label": snapshot.news_sentiment_label,
                    "news_confidence": snapshot.news_confidence,
                    "drawdown_52w_pct": snapshot.drawdown_52w_pct,
                    "vol_ratio_20_60": snapshot.vol_ratio_20_60,
                    "classification": "cross_agent_divergence",
                },
                explanation=(
                    "Cross-agent divergence: strong historical financial performance and negative recent news "
                    "can coexist (for example, forward-looking headlines, regulatory events, or temporary sentiment shifts). "
                    + (
                        "Escalated because supporting confidence or market-stress evidence indicates a material disagreement."
                        if escalation_evidence
                        else "Flagged for awareness rather than as a severe contradiction."
                    )
                ),
            )
        )

    # Rule 9 (Inter-Agent): Fundamental Profitability vs Forecast Return Divergence (bidirectional, >=2.0% threshold)
    if has_forecast_signal:
        if optimistic_fund and exp_ret <= -2.0:
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_09_FUNDAMENTAL_VS_FORECAST_DIVERGENCE",
                    severity="MEDIUM",
                    conflicting_agents=["fundamental", "forecast"],
                    affected_agent="fundamental",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Fundamental rating='{snapshot.fundamental_profitability_class}'.",
                    risk_counter_evidence=f"Expected {snapshot.horizon_sessions}d return={exp_ret:.2f}%.",
                    evidence={
                        "fundamental_profitability_class": snapshot.fundamental_profitability_class,
                        "forecast_expected_return_pct": exp_ret,
                        "threshold_pct": -2.0,
                    },
                    explanation=(
                        "Positive fundamental profitability diverges from a materially negative price forecast; "
                        "near-term valuation or market positioning may weigh on price despite solid earnings history."
                    ),
                )
            )
        elif weak_fund and exp_ret >= 2.0:
            challenges.append(
                OptimismChallengeFlag(
                    rule_id="DA_09_FUNDAMENTAL_VS_FORECAST_DIVERGENCE",
                    severity="MEDIUM",
                    conflicting_agents=["fundamental", "forecast"],
                    affected_agent="forecast",
                    timestamp_utc=rule_ts,
                    optimistic_claim=f"Expected {snapshot.horizon_sessions}d return=+{exp_ret:.2f}%.",
                    risk_counter_evidence=f"Fundamental rating='{snapshot.fundamental_profitability_class}'.",
                    evidence={
                        "fundamental_profitability_class": snapshot.fundamental_profitability_class,
                        "forecast_expected_return_pct": exp_ret,
                        "threshold_pct": 2.0,
                    },
                    explanation=(
                        "Materially positive forecast return diverges from weak fundamental profitability; "
                        "price-implied upside may not be supported by underlying financial strength."
                    ),
                )
            )

    upstream_present = sum(
        1
        for flag in (has_fund_signal, has_tech_signal, has_forecast_signal, has_news_signal)
        if flag
    )
    if upstream_present == 0:
        data_completeness_status = "NO_UPSTREAM_AGENTS"
    elif missing_evidence_notices:
        data_completeness_status = "PARTIAL_UPSTREAM_DATA"
    else:
        data_completeness_status = "COMPLETE"

    high_count = sum(1 for c in challenges if c.severity == "HIGH")
    med_count = sum(1 for c in challenges if c.severity == "MEDIUM")
    if high_count >= 2:
        overall_challenge_level = "SEVERE_CONTRADICTION"
    elif high_count == 1 or med_count >= 2:
        overall_challenge_level = "ELEVATED_CAUTION"
    elif challenges:
        overall_challenge_level = "MODERATE_CAUTION"
    elif data_completeness_status == "COMPLETE":
        overall_challenge_level = "ALIGNED_NO_MAJOR_CONFLICT"
    else:
        overall_challenge_level = "INSUFFICIENT_DATA"

    return {
        "symbol": snapshot.symbol,
        "evaluated_at_utc": evaluated_at_utc,
        "data_timestamp": snapshot.data_timestamp,
        "data_completeness_status": data_completeness_status,
        "incomplete_data_notices": incomplete_data_notices,
        "challenge_count": len(challenges),
        "high_severity_count": high_count,
        "medium_severity_count": med_count,
        "overall_challenge_level": overall_challenge_level,
        "challenges": [asdict(c) for c in challenges],
    }
