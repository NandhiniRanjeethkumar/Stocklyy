"""
Canonical Backend Research Report Generator (Module 8 / Task 15.2)
==================================================================
Builds a complete, professional Markdown equity research report from the
existing Supervisor Agent (`OrchestratorResearchResponse`) payload.

Design guarantees:
  - Single canonical backend report builder (reused by `orchestrator_service.py`).
  - Covers all 10 required sections including news/filing URLs, timestamps,
    cross-agent agreements, Devil's Advocate conflict evidence, and disclosures.
  - Explicitly separates:
      * [Retrieved Factual Data]
      * [Calculated Metrics]
      * [AI-Generated / Model Interpretations]
  - Never fabricates missing values, source URLs, timestamps, conflicts, or metrics.
  - Discloses unavailable, failed, timed-out, or skipped agent outputs honestly.
  - Preserves compatibility with existing PostgreSQL `research_reports` table
    (no database schema migration required).
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

NA = "Not Available"

TAG_FACTUAL = "[Retrieved Factual Data]"
TAG_CALCULATED = "[Calculated Metrics]"
TAG_INTERPRETATION = "[AI-Generated / Model Interpretations]"

DEFAULT_REPORT_DISCLAIMER = (
    "This report is an automated informational research synthesis generated from "
    "available market data providers and specialist analysis models. It does not "
    "constitute investment advice, and no Buy, Sell, or Hold recommendation is issued."
)

AGENT_LABELS: Dict[str, str] = {
    "fundamental": "Fundamental Analysis Agent",
    "technical": "Technical Analysis Agent",
    "news_sentiment": "News & Sentiment Agent",
    "risk_analysis": "Risk Analysis Agent",
    "forecast": "Forecast Agent",
}

AGENT_ORDER: Tuple[str, ...] = (
    "fundamental",
    "technical",
    "news_sentiment",
    "risk_analysis",
    "forecast",
)


def _is_present(value: Any) -> bool:
    return value is not None and value != ""


def _fmt(value: Any, suffix: str = "") -> str:
    if not _is_present(value):
        return NA
    return f"{value}{suffix}"


def _fmt_num(value: Any, suffix: str = "", decimals: int = 2) -> str:
    if value is None or isinstance(value, bool):
        return NA
    try:
        num = float(value)
    except (TypeError, ValueError):
        return NA
    if num != num:  # NaN guard
        return NA
    return f"{num:.{decimals}f}{suffix}"


def _pick_latest_row(value: Any) -> Dict[str, Any]:
    if isinstance(value, list) and value:
        last = value[-1]
        return last if isinstance(last, dict) else {}
    return {}


def _agent_status_line(agent_statuses: Dict[str, Dict[str, Any]], key: str) -> Optional[str]:
    st = agent_statuses.get(key)
    if not isinstance(st, dict):
        return None
    status = st.get("status") or "UNAVAILABLE"
    if status == "SUCCESS":
        return None
    err_code = st.get("error_code")
    err_msg = st.get("error") or "No usable output returned."
    code_prefix = f"[{err_code}] " if err_code else ""
    return f"**{AGENT_LABELS.get(key, key)} ({status}):** {code_prefix}{err_msg}"


def _derive_cross_agent_agreements(
    *,
    summary_block: Dict[str, Any],
    da_res: Optional[Dict[str, Any]],
) -> List[str]:
    """Identify genuinely aligned observations backed strictly by returned outputs."""
    agreements: List[str] = []
    fund = summary_block.get("fundamental") or {}
    tech = summary_block.get("technical") or {}
    news = summary_block.get("news_sentiment") or {}
    risk = summary_block.get("risk_analysis") or {}
    fcst = summary_block.get("forecast") or {}

    if fund.get("available") and risk.get("available"):
        prof = str(fund.get("profitability_classification") or "").lower()
        risk_lvl = str(risk.get("overall_risk_level") or "").upper()
        if "profitable" in prof and "unprofitable" not in prof and risk_lvl == "LOW":
            agreements.append(
                f"Fundamental profitability classification (`{fund.get('profitability_classification')}`) "
                f"aligns with measured `{risk_lvl}` overall risk classification."
            )

    if tech.get("available") and fcst.get("available"):
        trend = str(tech.get("trend") or "").upper()
        exp_ret = fcst.get("expected_return_pct")
        if isinstance(exp_ret, (int, float)):
            if "BULL" in trend and exp_ret > 0.1:
                agreements.append(
                    f"Technical trend (`{tech.get('trend')}`) and Forecast expected return "
                    f"(`{_fmt_num(exp_ret, '%')}`) both point upward."
                )
            elif "BEAR" in trend and exp_ret < -0.1:
                agreements.append(
                    f"Technical trend (`{tech.get('trend')}`) and Forecast expected return "
                    f"(`{_fmt_num(exp_ret, '%')}`) both point downward."
                )

    if news.get("available") and tech.get("available"):
        news_lbl = str(news.get("overall_dominant_label") or "").upper()
        trend = str(tech.get("trend") or "").upper()
        if news_lbl == "NEUTRAL" and trend == "MIXED":
            agreements.append(
                "News & Sentiment (`NEUTRAL`) and Technical trend (`MIXED`) both reflect "
                "indecisive near-term market signals."
            )

    if (
        isinstance(da_res, dict)
        and da_res.get("overall_challenge_level") == "ALIGNED_NO_MAJOR_CONFLICT"
        and da_res.get("data_completeness_status") == "COMPLETE"
    ):
        agreements.append(
            "Devil's Advocate evaluated complete upstream outputs across the specialist agents "
            "and detected no major contradictions."
        )

    return agreements


def _format_news_items_lines(items: List[Dict[str, Any]], heading: str) -> List[str]:
    if not items:
        return []
    lines = [f"#### {heading}", ""]
    for item in items[:10]:
        if not isinstance(item, dict):
            continue
        title = item.get("title") or item.get("headline") or NA
        url = item.get("url")
        source = item.get("source") or NA
        pub_at = item.get("published_at") or item.get("published_at_utc") or NA
        sent_lbl = item.get("sentiment_label") or NA
        conf = _fmt_num(item.get("confidence"), "", 2)
        title_md = f"[{title}]({url})" if url else f"{title}"
        lines.append(
            f"- {title_md} — Source: {source} | Published: {pub_at} | "
            f"Sentiment: {sent_lbl} (Confidence: {conf})"
        )
    lines.append("")
    return lines


def generate_markdown_research_report(
    *,
    company_name: str,
    normalized_symbol: str,
    resolved_market: str,
    analysis_period: str,
    orchestration_result: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Build the canonical structured Markdown research report from an orchestration result.

    Returns a dictionary containing:
      - `report_content`: complete Markdown string for `research_reports.report_content`
      - `summary`: concise executive overview for `research_reports.summary`
      - `limitations_text`: newline-joined limitations for `research_reports.limitations` (or None)
    """
    summary_block = orchestration_result.get("combined_summary") or {}
    company_blk = orchestration_result.get("company") or {}
    agent_statuses = orchestration_result.get("agent_statuses") or {}
    timestamps = orchestration_result.get("timestamps") or {}
    data_sources = orchestration_result.get("data_sources") or []
    limitations_list = list(
        orchestration_result.get("limitations") or summary_block.get("limitations") or []
    )
    errors_list = list(
        orchestration_result.get("errors") or summary_block.get("errors") or []
    )
    disclaimer = orchestration_result.get("disclaimer") or DEFAULT_REPORT_DISCLAIMER

    overall_status = (
        orchestration_result.get("orchestration_status")
        or summary_block.get("orchestration_status")
        or "UNKNOWN"
    )
    generated_at = timestamps.get("orchestrated_at_utc") or NA
    executive_overview = summary_block.get("executive_overview") or NA

    fund_raw = orchestration_result.get("fundamental_analysis")
    tech_raw = orchestration_result.get("technical_analysis")
    news_raw = orchestration_result.get("news_and_sentiment")
    risk_raw = orchestration_result.get("risk_analysis")
    fcst_raw = orchestration_result.get("technical_forecast")
    da_res = orchestration_result.get("devils_advocate")

    fund_sum = summary_block.get("fundamental") or {}
    tech_sum = summary_block.get("technical") or {}
    news_sum = summary_block.get("news_sentiment") or {}
    risk_sum = summary_block.get("risk_analysis") or {}
    fcst_sum = summary_block.get("forecast") or {}

    lines: List[str] = [
        f"# Unified Stock Research Report: {company_name} ({normalized_symbol}, {resolved_market})",
        "",
        f"- **Generated UTC:** {generated_at}",
        f"- **Analysis Period:** {_fmt(analysis_period)}",
        f"- **Orchestration Status:** {overall_status}",
        f"- **Workflow Engine:** {_fmt(summary_block.get('workflow_engine'))}",
        f"- **Core Agents Succeeded:** {_fmt(summary_block.get('core_agents_succeeded'))}/{_fmt(summary_block.get('core_agents_total'))}",
        "",
        "### Data Classification Legend",
        f"- **{TAG_FACTUAL}:** Direct values, filings, headlines, URLs, and timestamps retrieved from providers.",
        f"- **{TAG_CALCULATED}:** Deterministic financial ratios, technical indicators, volatility, VaR/CVaR, and drawdown statistics.",
        f"- **{TAG_INTERPRETATION}:** Model outputs, sentiment classifications, ML forecasts, profitability tiers, Devil's Advocate findings, and synthesis text.",
        "",
        "## Executive Overview",
        f"{TAG_INTERPRETATION} {executive_overview}",
        "",
        "### Agent Execution Statuses",
        "| Agent | Status | Duration (ms) | Retries | Freshness | Data Source |",
        "| --- | --- | ---: | ---: | --- | --- |",
    ]

    for key in AGENT_ORDER:
        st = agent_statuses.get(key)
        if not isinstance(st, dict):
            continue
        lines.append(
            f"| {AGENT_LABELS.get(key, key)} | {_fmt(st.get('status'))} | "
            f"{_fmt(st.get('duration_ms'))} | {_fmt(st.get('retry_count', 0))} | "
            f"{_fmt(st.get('freshness_status'))} | {_fmt(st.get('data_source'))} |"
        )
    lines.append("")

    # ------------------------------------------------------------------
    # 1. Company Overview
    # ------------------------------------------------------------------
    lines.extend([
        "## 1. Company Overview",
        f"**{TAG_FACTUAL}**",
        f"- **Company Name:** {_fmt(company_blk.get('company_name') or company_name)}",
        f"- **Ticker Symbol:** {_fmt(normalized_symbol)}",
        f"- **Market / Exchange:** {_fmt(resolved_market)}",
        f"- **Sector:** {_fmt(company_blk.get('sector') or fund_sum.get('sector'))}",
        f"- **Industry:** {_fmt(company_blk.get('industry') or fund_sum.get('industry'))}",
        f"- **Currency:** {_fmt(company_blk.get('currency') or fund_sum.get('currency'))}",
        f"- **Website:** {_fmt(company_blk.get('website'))}",
        f"- **Latest Market Price:** {_fmt(fund_sum.get('market_price'))}",
        "",
    ])

    # ------------------------------------------------------------------
    # 2. Fundamental Analysis
    # ------------------------------------------------------------------
    lines.append("## 2. Fundamental Analysis")
    unavail = _agent_status_line(agent_statuses, "fundamental")
    if unavail or not fund_sum.get("available"):
        lines.append(unavail or "**Fundamental Analysis Agent (UNAVAILABLE):** No usable output returned.")
    else:
        analysis = (fund_raw.get("analysis") if isinstance(fund_raw, dict) else None) or {}
        rev_latest = _pick_latest_row(analysis.get("revenue_earnings"))
        prof_latest = _pick_latest_row(analysis.get("profitability"))
        debt_latest = _pick_latest_row(analysis.get("debt_stability"))
        ratio_latest = _pick_latest_row(analysis.get("financial_ratios"))
        dq = analysis.get("data_quality") if isinstance(analysis.get("data_quality"), dict) else {}

        lines.extend([
            f"**{TAG_FACTUAL}**",
            f"- **Sector / Industry:** {_fmt(fund_sum.get('sector'))} / {_fmt(fund_sum.get('industry'))}",
            f"- **Reporting Currency:** {_fmt(fund_sum.get('currency'))}",
            f"- **Latest Market Price:** {_fmt(fund_sum.get('market_price'))}",
            "",
            f"**{TAG_CALCULATED}**",
            f"- **Revenue Growth (YoY):** {_fmt_num(fund_sum.get('revenue_growth_yoy_pct') if fund_sum.get('revenue_growth_yoy_pct') is not None else rev_latest.get('Revenue_Growth_%'), '%')}",
            f"- **Net Profit Margin:** {_fmt_num(fund_sum.get('net_margin_pct') if fund_sum.get('net_margin_pct') is not None else prof_latest.get('Net_Profit_Margin_%'), '%')}",
            f"- **Gross Margin:** {_fmt_num(prof_latest.get('Gross_Profit_Margin_%'), '%')}",
            f"- **Operating Margin:** {_fmt_num(prof_latest.get('Operating_Margin_%'), '%')}",
            f"- **ROE:** {_fmt_num(fund_sum.get('roe_pct') if fund_sum.get('roe_pct') is not None else ratio_latest.get('ROE_%'), '%')}",
            f"- **Debt / Equity Ratio:** {_fmt_num(fund_sum.get('debt_to_equity') if fund_sum.get('debt_to_equity') is not None else debt_latest.get('Debt_to_Equity_Ratio'))}",
            "",
            f"**{TAG_INTERPRETATION}**",
            f"- **Profitability Classification:** {_fmt(fund_sum.get('profitability_classification'))}",
            f"- **Data Quality Status:** {_fmt(fund_sum.get('data_quality_status') or dq.get('status'))}",
        ])
    lines.append("")

    # ------------------------------------------------------------------
    # 3. Technical Analysis
    # ------------------------------------------------------------------
    lines.append("## 3. Technical Analysis")
    unavail = _agent_status_line(agent_statuses, "technical")
    if unavail or not tech_sum.get("available"):
        lines.append(unavail or "**Technical Analysis Agent (UNAVAILABLE):** No usable output returned.")
    else:
        inds = (tech_raw.get("indicators") if isinstance(tech_raw, dict) else None) or {}
        lines.extend([
            f"**{TAG_FACTUAL}**",
            f"- **Latest Bar Date:** {_fmt(tech_sum.get('latest_bar_date'))}",
            f"- **Latest Close:** {_fmt_num(tech_sum.get('latest_close'))}",
            f"- **Freshness Status:** {_fmt(tech_sum.get('freshness_status'))}",
            "",
            f"**{TAG_CALCULATED}**",
            f"- **RSI (14):** {_fmt_num(tech_sum.get('rsi_14') if tech_sum.get('rsi_14') is not None else inds.get('rsi_14'))}",
            f"- **SMA 20 / 50 / 200:** {_fmt_num(inds.get('sma_20'))} / {_fmt_num(inds.get('sma_50'))} / {_fmt_num(inds.get('sma_200'))}",
            f"- **EMA 12 / 26 / 50:** {_fmt_num(inds.get('ema_12'))} / {_fmt_num(inds.get('ema_26'))} / {_fmt_num(inds.get('ema_50'))}",
            f"- **MACD / Signal / Histogram:** {_fmt_num(inds.get('macd'))} / {_fmt_num(inds.get('macd_signal'))} / {_fmt_num(inds.get('macd_histogram'))}",
            f"- **ATR (14):** {_fmt_num(inds.get('atr_14'))}",
            "",
            f"**{TAG_INTERPRETATION}**",
            f"- **Trend Classification:** {_fmt(tech_sum.get('trend'))}",
            f"- **Volatility Regime:** {_fmt(tech_sum.get('volatility_regime'))}",
        ])
    lines.append("")

    # ------------------------------------------------------------------
    # 4. News & Sentiment Analysis
    # ------------------------------------------------------------------
    lines.append("## 4. News & Sentiment Analysis")
    unavail = _agent_status_line(agent_statuses, "news_sentiment")
    if unavail or not news_sum.get("available"):
        lines.append(unavail or "**News & Sentiment Agent (UNAVAILABLE):** No usable output returned.")
    else:
        raw_items = (news_raw.get("items") if isinstance(news_raw, dict) else None) or []
        news_items = [
            it for it in raw_items
            if isinstance(it, dict) and it.get("source_kind") != "official_announcement"
        ]
        official_items = [
            it for it in raw_items
            if isinstance(it, dict) and it.get("source_kind") == "official_announcement"
        ]
        lines.extend([
            f"**{TAG_FACTUAL}**",
            f"- **Classified Items:** {_fmt(news_sum.get('classified_items_count'))} (News: {_fmt(news_sum.get('news_count'))}, Official Announcements: {_fmt(news_sum.get('official_announcements_count'))})",
            f"- **Duplicates Removed:** {_fmt(news_sum.get('duplicates_removed'))}",
            f"- **Freshness Status:** {_fmt(news_sum.get('freshness_status'))}",
            "",
            f"**{TAG_INTERPRETATION}**",
            f"- **Overall Sentiment:** {_fmt(news_sum.get('overall_dominant_label'))} (Score: {_fmt_num(news_sum.get('overall_mean_sentiment_score'), '', 4)}, Mean Confidence: {_fmt_num(news_sum.get('overall_mean_confidence'), '', 4)})",
            f"- **Financial News Sentiment:** {_fmt(news_sum.get('news_dominant_label'))}",
            f"- **Official Announcements Sentiment:** {_fmt(news_sum.get('official_announcements_dominant_label'))}",
            "",
        ])
        lines.extend(_format_news_items_lines(news_items, f"Financial News Headlines {TAG_FACTUAL}"))
        lines.extend(_format_news_items_lines(official_items, f"Official Corporate Announcements {TAG_FACTUAL}"))
    lines.append("")

    # ------------------------------------------------------------------
    # 5. Risk Assessment
    # ------------------------------------------------------------------
    lines.append("## 5. Risk Assessment")
    unavail = _agent_status_line(agent_statuses, "risk_analysis")
    if unavail or not risk_sum.get("available"):
        lines.append(unavail or "**Risk Analysis Agent (UNAVAILABLE):** No usable output returned.")
    else:
        hist = (risk_raw.get("historical_risk_metrics") if isinstance(risk_raw, dict) else None) or {}
        v21 = (risk_raw.get("ml_volatility_21d") if isinstance(risk_raw, dict) else None) or {}
        t5 = (risk_raw.get("tail_risk_5d_5pct") if isinstance(risk_raw, dict) else None) or {}
        factors = (risk_raw.get("risk_factors") if isinstance(risk_raw, dict) else None) or []

        lines.extend([
            f"**{TAG_CALCULATED}**",
            f"- **21d Annualised Volatility:** {_fmt_num(risk_sum.get('vol_21d_ann_pct'), '%')} (Method: {_fmt(risk_sum.get('vol_21d_estimation_type') or v21.get('estimation_type'))})",
            f"- **5d 5% VaR:** {_fmt_num(risk_sum.get('tail_5d_5pct_var_pct'), '%')} (Method: {_fmt(risk_sum.get('tail_5d_estimation_type') or t5.get('estimation_type'))})",
            f"- **5d 5% CVaR:** {_fmt_num(risk_sum.get('tail_5d_5pct_cvar_pct'), '%')}",
            f"- **52w Drawdown:** {_fmt_num(risk_sum.get('drawdown_52w_pct') if risk_sum.get('drawdown_52w_pct') is not None else hist.get('drawdown_52w_pct'), '%')}",
            f"- **60d Downside Beta:** {_fmt_num(risk_sum.get('downside_beta_60d') if risk_sum.get('downside_beta_60d') is not None else hist.get('downside_beta_60d'), '', 3)}",
            "",
            f"**{TAG_INTERPRETATION}**",
            f"- **Overall Risk Classification:** {_fmt(risk_sum.get('overall_risk_level'))}",
        ])
        if factors:
            lines.append("- **Identified Risk Factors:**")
            for rf in factors[:10]:
                if isinstance(rf, dict):
                    lines.append(
                        f"  - {rf.get('factor') or rf.get('label') or rf.get('name') or 'Risk'}: "
                        f"{rf.get('description') or rf.get('detail') or rf.get('level') or NA}"
                    )
                else:
                    lines.append(f"  - {rf}")
        if v21.get("fallback_reason"):
            lines.append(f"- **Volatility Model Fallback:** {v21['fallback_reason']}")
        if t5.get("fallback_reason"):
            lines.append(f"- **Tail Risk Model Fallback:** {t5['fallback_reason']}")
    lines.append("")

    # ------------------------------------------------------------------
    # 6. Forecast Analysis
    # ------------------------------------------------------------------
    lines.append("## 6. Forecast Analysis")
    unavail = _agent_status_line(agent_statuses, "forecast")
    if unavail or not fcst_sum.get("available"):
        lines.append(unavail or "**Forecast Agent (UNAVAILABLE):** No usable output returned.")
    else:
        pts = (fcst_raw.get("forecast_points") if isinstance(fcst_raw, dict) else None) or []
        last_pt = pts[-1] if pts and isinstance(pts[-1], dict) else {}
        lines.extend([
            f"**{TAG_INTERPRETATION}**",
            f"- **Forecast Horizon:** {_fmt(fcst_sum.get('horizon'))}",
            f"- **Target End Date:** {_fmt(fcst_sum.get('forecast_end_date') or last_pt.get('date'))}",
            f"- **Projected Horizon Close:** {_fmt_num(fcst_sum.get('forecast_end_price') if fcst_sum.get('forecast_end_price') is not None else last_pt.get('point_estimate'))}",
            f"- **Expected Return:** {_fmt_num(fcst_sum.get('expected_return_pct'), '%')}",
            f"- **80% Prediction Interval:** {_fmt_num(last_pt.get('lower_80'))} to {_fmt_num(last_pt.get('upper_80'))}",
            f"- **95% Prediction Interval:** {_fmt_num(last_pt.get('lower_95'))} to {_fmt_num(last_pt.get('upper_95'))}",
            f"- **Model Classification:** {_fmt(fcst_sum.get('model_kind'))}",
            f"- **Model Name & Version:** {_fmt(fcst_sum.get('model_name'))} ({_fmt(fcst_sum.get('model_version'))})",
        ])
        if fcst_sum.get("fallback_reason"):
            lines.append(f"- **Fallback Reason:** {fcst_sum['fallback_reason']}")
    lines.append("")

    # ------------------------------------------------------------------
    # 7. Cross-Agent Agreements
    # ------------------------------------------------------------------
    agreements = _derive_cross_agent_agreements(summary_block=summary_block, da_res=da_res)
    lines.extend([
        "## 7. Cross-Agent Agreements",
        f"**{TAG_INTERPRETATION}**",
    ])
    if agreements:
        for ag in agreements:
            lines.append(f"- {ag}")
    else:
        lines.append("- No cross-agent alignment statement could be confirmed from the available outputs.")
    lines.append("")

    # ------------------------------------------------------------------
    # 8. Devil's Advocate Conflicts
    # ------------------------------------------------------------------
    lines.extend([
        "## 8. Devil's Advocate Conflicts",
        f"**{TAG_INTERPRETATION}**",
    ])
    if isinstance(da_res, dict):
        lines.extend([
            f"- **Overall Challenge Level:** {_fmt(da_res.get('overall_challenge_level'))}",
            f"- **Data Completeness Status:** {_fmt(da_res.get('data_completeness_status'))}",
            f"- **Challenge Count:** {_fmt(da_res.get('challenge_count', 0))} (High: {_fmt(da_res.get('high_severity_count', 0))}, Medium: {_fmt(da_res.get('medium_severity_count', 0))})",
        ])
        challenges = da_res.get("challenges") or []
        if challenges:
            lines.append("")
            lines.append("### Triggered Challenges & Evidence")
            for ch in challenges:
                if not isinstance(ch, dict):
                    continue
                rule_id = ch.get("rule_id") or "RULE"
                sev = ch.get("severity") or NA
                explanation = (
                    ch.get("explanation")
                    or ch.get("summary")
                    or ch.get("message")
                    or ch.get("challenge")
                    or NA
                )
                lines.append(f"- **{rule_id} ({sev}):** {explanation}")
                evidence = ch.get("evidence")
                if isinstance(evidence, dict) and evidence:
                    ev_str = ", ".join(f"{k}={v}" for k, v in evidence.items())
                    lines.append(f"  - Evidence: {ev_str}")
                elif isinstance(evidence, list) and evidence:
                    lines.append(f"  - Evidence: {'; '.join(str(x) for x in evidence)}")
                elif isinstance(evidence, str) and evidence:
                    lines.append(f"  - Evidence: {evidence}")
        incomplete_notices = da_res.get("incomplete_data_notices") or []
        if incomplete_notices:
            lines.append("")
            lines.append("### Incomplete Data Notices")
            for notice in incomplete_notices:
                lines.append(f"- {notice}")
    else:
        lines.append("- Devil's Advocate conflict analysis was not available for this run.")
    lines.append("")

    # ------------------------------------------------------------------
    # 9. Supporting Sources & Timestamps
    # ------------------------------------------------------------------
    lines.extend([
        "## 9. Supporting Sources & Timestamps",
        f"**{TAG_FACTUAL}**",
        f"- **Orchestrated At (UTC):** {generated_at}",
        f"- **Earliest Agent Data Timestamp (UTC):** {_fmt(timestamps.get('earliest_agent_data_at_utc'))}",
        "",
    ])
    if data_sources:
        lines.extend([
            "| Agent | Source / Provider | Freshness | Retrieved At (UTC) |",
            "| --- | --- | --- | --- |",
        ])
        for src in data_sources:
            if not isinstance(src, dict):
                continue
            lines.append(
                f"| {_fmt(src.get('agent'))} | {_fmt(src.get('source'))} | "
                f"{_fmt(src.get('freshness_status'))} | {_fmt(src.get('retrieved_at'))} |"
            )
        lines.append("")
    else:
        lines.append("- No provider source metadata returned.")
        lines.append("")

    # Preserve direct article / filing URLs & publication dates in Sources section
    url_rows: List[str] = []
    if isinstance(news_raw, dict):
        for item in news_raw.get("items") or []:
            if not isinstance(item, dict) or not item.get("url"):
                continue
            title = item.get("title") or item.get("headline") or "Reference"
            pub_at = item.get("published_at") or item.get("published_at_utc") or NA
            prov = item.get("source") or NA
            url_rows.append(f"- [{title}]({item['url']}) — {prov} (Published: {pub_at})")
    if url_rows:
        lines.append("### Referenced Article & Filing Links")
        lines.extend(url_rows[:20])
        lines.append("")

    # ------------------------------------------------------------------
    # 10. Missing Data, Limitations & Uncertainty
    # ------------------------------------------------------------------
    lines.append("## 10. Missing Data, Limitations & Uncertainty")
    unavailable_agents = [
        _agent_status_line(agent_statuses, key) for key in AGENT_ORDER
    ]
    unavailable_agents = [x for x in unavailable_agents if x]
    if unavailable_agents:
        lines.append("### Unavailable or Failed Agent Outputs")
        for ua in unavailable_agents:
            lines.append(f"- {ua}")
        lines.append("")

    if errors_list:
        lines.append("### Execution Errors")
        for err in errors_list:
            if isinstance(err, dict):
                lines.append(
                    f"- **{err.get('agent') or 'agent'} ({err.get('status') or 'ERROR'} / "
                    f"{err.get('error_code') or 'ERROR'}):** {err.get('message') or NA}"
                )
            else:
                lines.append(f"- {err}")
        lines.append("")

    if limitations_list:
        lines.append("### Limitations & Uncertainty Disclosures")
        for lim in limitations_list:
            lines.append(f"- {lim}")
        lines.append("")
    else:
        lines.append("- No additional limitations were reported by the specialist agents.")
        lines.append("")

    lines.extend([
        "---",
        f"**Disclaimer:** {disclaimer}",
    ])

    limitations_text = "\n".join(limitations_list) if limitations_list else None
    return {
        "report_content": "\n".join(lines),
        "summary": executive_overview,
        "limitations_text": limitations_text,
    }
