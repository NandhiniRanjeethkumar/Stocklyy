"""
Module 8: AI-Powered Research Report Generation

Combines outputs from all specialized agents (Agents 2–6 orchestrated via LangGraph Module 7)
into one structured, persistent equity research dossier containing:
1. Company Overview
2. Fundamental Analysis
3. Technical Analysis
4. News & Sentiment Summary
5. Risk Assessment (including Max Drawdown / Worst Historical Loss & Counter-Trend Scenarios)
6. Conflicting Findings Across Agents
7. Supporting Source Links & Timestamps
8. Data Limitations & Uncertainty
9. Downloadable Markdown (.md) and PDF (.pdf) Reports

Every section explicitly distinguishes:
- [Factual Data]: Direct exchange quotes, reported financial line items, dates, and retrieved article metadata.
- [Calculated Metric]: Ratios, growth rates, technical indicators, volatility, VaR, drawdown, and composite scores.
- [AI Interpretation]: Synthesized qualitative conclusions, regime classifications, conflict diagnostics, and scenarios.
"""

from datetime import datetime, timezone
from io import BytesIO
from typing import Any, Dict, List, Optional
import uuid
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.supervisor_agent import AGENT_METADATA, run_supervisor_orchestration


def _fmt_val(val: Any, suffix: str = "", prefix: str = "") -> str:
    if val is None or val == "":
        return "Unavailable"
    return f"{prefix}{val}{suffix}"


def _currency_symbol(currency: Optional[str], market: Optional[str]) -> str:
    if currency == "INR" or (market or "").upper() in ("NSE", "BSE"):
        return "INR "
    return "USD "


def _currency_glyph(currency: Optional[str], market: Optional[str]) -> str:
    if currency == "INR" or (market or "").upper() in ("NSE", "BSE"):
        return "₹"
    return "$"


def _build_company_overview(
    ticker: str,
    company_name: str,
    market: str,
    period: str,
    outputs: Dict[str, Any],
) -> Dict[str, Any]:
    fund = outputs.get("fundamental") or {}
    tech = outputs.get("technical") or {}
    mkt = outputs.get("market_data") or {}
    risk = outputs.get("risk_reliability") or {}

    currency = fund.get("currency") or tech.get("currency") or mkt.get("currency") or ("INR" if market in ("NSE", "BSE") else "USD")
    glyph = _currency_glyph(currency, market)
    sector = fund.get("sector") or tech.get("sector") or mkt.get("sector") or "General Equities"
    industry = fund.get("industry") or tech.get("industry") or mkt.get("industry") or "Diversified Operations"
    country = fund.get("country") or ("India" if market in ("NSE", "BSE") else "United States")

    trend_summary = tech.get("trend_summary") or {}
    latest_close = trend_summary.get("latest_close") or mkt.get("latest_close")
    mkt_cap = mkt.get("market_cap")
    sessions = trend_summary.get("trading_sessions") or mkt.get("total_trading_days")
    period_ret = trend_summary.get("period_return_pct") if trend_summary.get("period_return_pct") is not None else mkt.get("period_return_pct")

    return {
        "factual_data": {
            "ticker": ticker,
            "company_name": company_name,
            "exchange": market,
            "country": country,
            "currency": currency,
            "sector": sector,
            "industry": industry,
            "analysis_period": period,
            "reporting_period": fund.get("reporting_period") or "Latest Filing",
            "latest_close": f"{glyph}{latest_close:,.2f}" if latest_close is not None else "Unavailable",
            "trading_sessions": sessions,
            "market_cap": f"{mkt_cap:,} {currency}" if mkt_cap else "Unavailable",
            "date_range": (
                f"{trend_summary.get('start_date') or mkt.get('start_date')} to {trend_summary.get('end_date') or mkt.get('end_date')}"
                if (trend_summary.get("start_date") or mkt.get("start_date"))
                else "Unavailable"
            ),
        },
        "calculated_metrics": {
            "period_return_pct": period_ret,
            "risk_level": risk.get("overall_risk_level"),
            "reliability_grade": risk.get("reliability_grade"),
        },
        "ai_interpretations": (
            f"{company_name} ({ticker}) trades on {market} ({country}) within the {sector} / {industry} industry. "
            f"Over the analyzed {period} window, the stock recorded a "
            f"{f'{period_ret:+.2f}%' if period_ret is not None else 'N/A'} cumulative price return."
        ),
    }


def _build_fundamental_section(
    fund: Optional[Dict[str, Any]],
    unavailable_reason: Optional[str],
) -> Dict[str, Any]:
    if not fund:
        return {
            "available": False,
            "unavailable_reason": unavailable_reason or "Fundamental agent did not execute or failed retrieval.",
            "factual_data": {},
            "calculated_metrics": {},
            "ai_interpretations": "Fundamental analysis is Unavailable; no financial ratios or revenue figures were fabricated.",
        }

    rev = fund.get("revenue_earnings_analysis") or {}
    prof = fund.get("profitability_analysis") or {}
    debt = fund.get("debt_stability_analysis") or {}
    val = fund.get("valuation_analysis") or {}
    hs = fund.get("health_score") or {}
    hist = fund.get("historical_trends") or []
    latest_hist = hist[-1] if hist else {}

    return {
        "available": True,
        "factual_data": {
            "data_source": fund.get("data_source", "Yahoo Finance (yfinance API)"),
            "reporting_period": fund.get("reporting_period", "TTM"),
            "retrieved_at_utc": fund.get("retrieved_at_utc"),
            "latest_revenue_raw": latest_hist.get("revenue"),
            "latest_net_income_raw": latest_hist.get("net_income"),
            "historical_years_count": len(hist),
            "total_debt_raw": debt.get("total_debt"),
            "total_assets_raw": debt.get("total_assets"),
        },
        "calculated_metrics": {
            "health_score": hs.get("score"),
            "health_grade": hs.get("grade"),
            "revenue_growth_yoy_pct": rev.get("revenue_growth_yoy"),
            "earnings_growth_yoy_pct": rev.get("earnings_growth_yoy"),
            "gross_margin_pct": prof.get("gross_margin_pct"),
            "operating_margin_pct": prof.get("operating_margin_pct"),
            "net_margin_pct": prof.get("net_margin_pct"),
            "roe_pct": prof.get("roe_pct"),
            "roa_pct": prof.get("roa_pct"),
            "debt_to_equity": debt.get("debt_to_equity"),
            "current_ratio": debt.get("current_ratio"),
            "pe_ratio": val.get("pe_ratio"),
            "pb_ratio": val.get("pb_ratio"),
        },
        "ai_interpretations": (
            f"Fundamental verdict is '{hs.get('verdict', 'Neutral')}' (Health Score: {hs.get('score', 'N/A')}/100, Grade {hs.get('grade', 'N/A')}). "
            f"Revenue growth is {_fmt_val(rev.get('revenue_growth_yoy'), '% YoY')}, net margin stands at {_fmt_val(prof.get('net_margin_pct'), '%')}, "
            f"and Debt-to-Equity is {_fmt_val(debt.get('debt_to_equity'), 'x')}."
        ),
        "executive_narrative": fund.get("executive_summary"),
    }


def _build_technical_section(
    tech: Optional[Dict[str, Any]],
    unavailable_reason: Optional[str],
) -> Dict[str, Any]:
    if not tech:
        return {
            "available": False,
            "unavailable_reason": unavailable_reason or "Technical agent did not execute or failed retrieval.",
            "factual_data": {},
            "calculated_metrics": {},
            "ai_interpretations": "Technical analysis is Unavailable; no indicator signals or price projections were fabricated.",
        }

    ts = tech.get("trend_summary") or {}
    ind = tech.get("indicators_snapshot") or {}
    vol = tech.get("volatility_metrics") or {}
    fc = tech.get("forecast") or {}

    fc_summary = "ML forecast disabled or unavailable."
    if fc.get("available") and fc.get("projections"):
        last_proj = fc["projections"][-1]
        fc_summary = (
            f"{len(fc['projections'])}-session projection ends near {last_proj.get('predicted_close')} "
            f"(model holdout accuracy: {fc.get('validation_accuracy_pct', 'N/A')}%)."
        )

    return {
        "available": True,
        "factual_data": {
            "data_source": tech.get("data_source", "Yahoo Finance (yfinance API)"),
            "retrieved_at_utc": tech.get("retrieved_at_utc"),
            "window": f"{ts.get('start_date')} to {ts.get('end_date')}",
            "trading_sessions": ts.get("trading_sessions"),
            "latest_close": ts.get("latest_close"),
        },
        "calculated_metrics": {
            "technical_score": tech.get("technical_score"),
            "period_return_pct": ts.get("period_return_pct"),
            "sma_20": ind.get("sma_20"),
            "sma_50": ind.get("sma_50"),
            "sma_200": ind.get("sma_200"),
            "ema_12": ind.get("ema_12"),
            "ema_26": ind.get("ema_26"),
            "rsi_14": ind.get("rsi_14"),
            "macd": ind.get("macd"),
            "macd_signal": ind.get("macd_signal"),
            "annualized_volatility_20d_pct": vol.get("annualized_volatility_20d_pct"),
            "max_drawdown_pct": vol.get("max_drawdown_pct"),
            "forecast_summary": fc_summary,
        },
        "ai_interpretations": (
            f"Indicator model classifies the short-term technical stance as '{tech.get('overall_signal')}' "
            f"(Score: {tech.get('technical_score')}/100, RSI Zone: {tech.get('rsi_zone', 'N/A')}), operating inside a "
            f"'{ts.get('trend_regime', 'N/A')}' period regime. Note: Technical indicators describe historical behavior and do not guarantee future returns."
        ),
        "conditions_detected": tech.get("conditions_detected") or [],
    }


def _build_news_section(
    news: Optional[Dict[str, Any]],
    unavailable_reason: Optional[str],
) -> Dict[str, Any]:
    if not news:
        return {
            "available": False,
            "unavailable_reason": unavailable_reason or "News & Sentiment agent failed or returned 0 verifiable articles.",
            "factual_data": {"article_count": 0, "articles": []},
            "calculated_metrics": {},
            "ai_interpretations": "News & sentiment coverage is Unavailable; zero headlines or sentiment scores were invented.",
        }

    bd = news.get("sentiment_breakdown") or {}
    conf = news.get("conflicts_and_uncertainties") or {}

    return {
        "available": True,
        "factual_data": {
            "data_sources": news.get("data_sources", "Yahoo Finance & Permitted Financial Feeds"),
            "retrieved_at_utc": news.get("retrieved_at_utc"),
            "article_count": news.get("article_count", 0),
            "official_announcements_count": len(news.get("official_announcements") or []),
            "publishers": sorted(list({a.get("publisher", "Unknown") for a in (news.get("articles") or []) if a.get("publisher")})),
        },
        "calculated_metrics": {
            "sentiment_score": news.get("sentiment_score"),
            "positive_count": bd.get("positive_count"),
            "negative_count": bd.get("negative_count"),
            "neutral_count": bd.get("neutral_count"),
            "positive_pct": bd.get("positive_pct"),
            "negative_pct": bd.get("negative_pct"),
        },
        "ai_interpretations": (
            f"Classified overall media sentiment as '{news.get('overall_sentiment')}' (Score: {news.get('sentiment_score')}) "
            f"across {news.get('article_count', 0)} verified article(s). "
            + ("Conflicting media narratives were flagged across sources." if conf.get("has_conflicting_reports") else "No directional media contradiction detected.")
        ),
        "event_summaries": news.get("event_summaries") or [],
        "official_announcements": news.get("official_announcements") or [],
    }


def _build_risk_section(
    risk: Optional[Dict[str, Any]],
    unavailable_reason: Optional[str],
) -> Dict[str, Any]:
    if not risk:
        return {
            "available": False,
            "unavailable_reason": unavailable_reason or "Risk & Reliability agent was not executed or failed.",
            "factual_data": {},
            "calculated_metrics": {},
            "ai_interpretations": "Risk assessment is Unavailable.",
            "alternative_scenarios": [],
        }

    vol_dd = risk.get("volatility_drawdown") or {}
    fs = risk.get("financial_sector_risks") or {}

    return {
        "available": True,
        "factual_data": {
            "sector": fs.get("sector"),
            "peak_date": vol_dd.get("peak_date"),
            "peak_price": vol_dd.get("peak_price"),
            "trough_date": vol_dd.get("trough_date"),
            "trough_price": vol_dd.get("trough_price"),
            "sessions_analyzed": vol_dd.get("sessions_analyzed"),
            "retrieved_at_utc": risk.get("retrieved_at_utc"),
        },
        "calculated_metrics": {
            "overall_risk_level": risk.get("overall_risk_level"),
            "risk_score": risk.get("risk_score"),
            "reliability_score": risk.get("reliability_score"),
            "reliability_grade": risk.get("reliability_grade"),
            "annualized_volatility_20d_pct": vol_dd.get("annualized_volatility_20d_pct"),
            "downside_deviation_ann_pct": vol_dd.get("downside_deviation_ann_pct"),
            "var_95_daily_pct": vol_dd.get("var_95_daily_pct"),
            "max_drawdown_pct": vol_dd.get("max_drawdown_pct"),
            "recovery_needed_pct": vol_dd.get("recovery_needed_pct"),
            "benchmark_max_loss_amount": vol_dd.get("benchmark_max_loss_amount"),
            "benchmark_capital": vol_dd.get("benchmark_capital"),
        },
        "ai_interpretations": (
            f"Overall risk is assessed as '{risk.get('overall_risk_level')}' ({risk.get('risk_score')}/100) with "
            f"Findings Reliability Grade {risk.get('reliability_grade')} ({risk.get('reliability_score')}/100). "
            f"{vol_dd.get('max_loss_explanation', '')}"
        ),
        "financial_risks": fs.get("financial_risks") or [],
        "sector_risks": fs.get("sector_risks") or [],
        "alternative_scenarios": risk.get("alternative_scenarios") or [],
    }


def _collect_sources_and_timestamps(
    orchestration_data: Dict[str, Any],
    outputs: Dict[str, Any],
    unavailable: Dict[str, str],
) -> Dict[str, Any]:
    """Builds verifiable source citations (links + dates) and per-agent retrieval timestamps."""
    agent_timestamps: List[Dict[str, Any]] = []
    val_report = orchestration_data.get("validation_report") or {}
    statuses = orchestration_data.get("step_statuses") or {}

    source_labels = {
        "market_data": "Yahoo Finance OHLCV (yfinance API)",
        "fundamental": "Yahoo Finance Filings & Financials (yfinance API)",
        "technical": "Yahoo Finance OHLCV + Trained LSTM/Ridge Sequence Model",
        "news_sentiment": "Yahoo Finance News + Financial RSS / SEC Feeds + Financial PhraseBank NLP",
        "risk_reliability": "Cross-Agent Telemetry Synthesis (Agents 3, 4 & 5)",
    }

    for key, status_val in statuses.items():
        agent_out = outputs.get(key) or {}
        ts = agent_out.get("retrieved_at_utc") or orchestration_data.get("retrieved_at_utc")
        val_info = val_report.get(key) or {}
        agent_timestamps.append({
            "agent_key": key,
            "agent_name": AGENT_METADATA.get(key, {}).get("name", key),
            "status": status_val,
            "attempts": val_info.get("attempts", 1),
            "data_source": agent_out.get("data_source") or agent_out.get("data_sources") or source_labels.get(key, "Internal Service"),
            "retrieved_at_utc": ts,
            "notes": unavailable.get(key) or val_info.get("notes") or "Verified",
        })

    citations: List[Dict[str, Any]] = []
    news = outputs.get("news_sentiment") or {}
    seen_urls = set()
    for art in (news.get("articles") or [])[:20]:
        url = art.get("url") or ""
        if not url or url in seen_urls:
            continue
        seen_urls.add(url)
        citations.append({
            "title": art.get("title") or "Financial News Article",
            "publisher": art.get("publisher") or "Financial Feed",
            "published_at": art.get("published_at_display") or art.get("published_at") or "N/A",
            "url": url,
            "sentiment": art.get("sentiment") or "Neutral",
            "event_category": art.get("event_category") or "General Market Commentary",
        })

    return {
        "report_generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "agent_timestamps": agent_timestamps,
        "citations": citations,
        "citation_count": len(citations),
    }


def _collect_limitations_and_uncertainty(
    outputs: Dict[str, Any],
    unavailable: Dict[str, str],
) -> Dict[str, Any]:
    fund = outputs.get("fundamental") or {}
    risk = outputs.get("risk_reliability") or {}

    missing_disclosures = (fund.get("missing_data_audit") or {}).get("missing_items") or []
    risk_missing = (risk.get("missing_outdated_audit") or {}).get("issues") or []
    situational_limits = risk.get("uncertainty_limitations") or []

    unavailable_items = [
        {"agent": AGENT_METADATA.get(k, {}).get("name", k), "reason": v}
        for k, v in unavailable.items()
    ]

    return {
        "unavailable_agents": unavailable_items,
        "missing_financial_disclosures": missing_disclosures,
        "cross_agent_data_gaps": risk_missing,
        "situational_and_model_limitations": situational_limits,
        "disclaimer": (
            "Disclaimer: This is not guaranteed data; it is an AI-generated report based on past market data and historical predictions. "
            "Factual data reflects public exchange/news records, calculated metrics follow analytical formulas, and AI interpretations "
            "or scenarios are not guaranteed outcomes or financial advice."
        ),
    }


def _build_evidence_classification(
    overview: Dict[str, Any],
    fundamental: Dict[str, Any],
    technical: Dict[str, Any],
    news: Dict[str, Any],
    risk: Dict[str, Any],
    conflicts: Dict[str, Any],
) -> Dict[str, Any]:
    """Explicit three-tier provenance ledger distinguishing Factual Data, Calculated Metrics, and AI Interpretations."""
    ov_f = overview["factual_data"]
    f_calc = fundamental.get("calculated_metrics") or {}
    t_calc = technical.get("calculated_metrics") or {}
    r_calc = risk.get("calculated_metrics") or {}

    factual_items = [
        f"Asset Identity: {ov_f.get('company_name')} ({ov_f.get('ticker')}) on {ov_f.get('exchange')} ({ov_f.get('country')})",
        f"Latest Verified Close: {ov_f.get('latest_close')} across {ov_f.get('trading_sessions') or 'N/A'} trading sessions ({ov_f.get('date_range')})",
        f"Fundamental Filing Scope: {ov_f.get('reporting_period')} | Sector: {ov_f.get('sector')} ({ov_f.get('industry')})",
        (
            f"News Coverage Retrieved: {news['factual_data'].get('article_count', 0)} verified article(s) with timestamps and URLs"
            if news.get("available")
            else "News Coverage: Unavailable (0 fabricated articles)"
        ),
    ]
    if risk.get("available") and risk["factual_data"].get("peak_date"):
        rf = risk["factual_data"]
        factual_items.append(
            f"Observed Period Peak & Trough: {rf.get('peak_price')} on {rf.get('peak_date')} -> {rf.get('trough_price')} on {rf.get('trough_date')}"
        )

    calculated_items = []
    if overview["calculated_metrics"].get("period_return_pct") is not None:
        calculated_items.append(f"Cumulative Period Return: {overview['calculated_metrics']['period_return_pct']:+.2f}%")
    if fundamental.get("available"):
        calculated_items.append(
            f"Fundamental Ratios: Health Score {f_calc.get('health_score')}/100 | Rev YoY {_fmt_val(f_calc.get('revenue_growth_yoy_pct'), '%')} | "
            f"Net Margin {_fmt_val(f_calc.get('net_margin_pct'), '%')} | ROE {_fmt_val(f_calc.get('roe_pct'), '%')} | "
            f"D/E {_fmt_val(f_calc.get('debt_to_equity'), 'x')} | P/E {_fmt_val(f_calc.get('pe_ratio'), 'x')}"
        )
    if technical.get("available"):
        calculated_items.append(
            f"Technical Indicators: Score {t_calc.get('technical_score')}/100 | RSI-14={_fmt_val(t_calc.get('rsi_14'))} | "
            f"SMA-20={_fmt_val(t_calc.get('sma_20'))} | SMA-50={_fmt_val(t_calc.get('sma_50'))} | MACD={_fmt_val(t_calc.get('macd'))}"
        )
    if news.get("available"):
        nc = news.get("calculated_metrics") or {}
        calculated_items.append(
            f"Sentiment Score: {nc.get('sentiment_score')} (Pos: {nc.get('positive_count')}, Neg: {nc.get('negative_count')}, Neu: {nc.get('neutral_count')})"
        )
    if risk.get("available"):
        calculated_items.append(
            f"Risk & Loss Math: Risk Score {r_calc.get('risk_score')}/100 | Reliability {r_calc.get('reliability_score')}/100 (Grade {r_calc.get('reliability_grade')}) | "
            f"Max Drawdown {r_calc.get('max_drawdown_pct')}% (Break-even needed: +{_fmt_val(r_calc.get('recovery_needed_pct'), '%')}) | 95% Daily VaR {r_calc.get('var_95_daily_pct')}%"
        )

    ai_items = [
        overview["ai_interpretations"],
        fundamental["ai_interpretations"],
        technical["ai_interpretations"],
        news["ai_interpretations"],
        risk["ai_interpretations"],
        f"Cross-Agent Conflict Synthesis: {conflicts.get('alignment_status', 'Unknown')} ({conflicts.get('conflict_count', 0)} conflict(s) detected).",
    ]

    return {
        "legend": {
            "factual_data": "Direct exchange prices, financial statement disclosures, dates, and external URLs without modification.",
            "calculated_metrics": "Deterministic formulas applied to factual data (ratios, moving averages, volatility, drawdown, VaR, scores).",
            "ai_interpretations": "Synthesized qualitative assessments, trend/conflict diagnoses, and alternative stress scenarios.",
        },
        "factual_data": factual_items,
        "calculated_metrics": calculated_items,
        "ai_interpretations": ai_items,
    }


def render_markdown_report(report: Dict[str, Any]) -> str:
    """Renders the unified report into a clean, structured Markdown document with provenance labels."""
    ov = report["company_overview"]
    ov_f = ov["factual_data"]
    fund = report["fundamental_section"]
    tech = report["technical_section"]
    news = report["news_sentiment_section"]
    risk = report["risk_assessment_section"]
    conf = report["conflicting_findings"]
    src = report["sources_and_timestamps"]
    lim = report["limitations_uncertainty"]
    ev = report["evidence_classification"]

    lines: List[str] = [
        f"# Equity Research Report: {report['company_name']} ({report['ticker']} • {report['market']})",
        "",
        f"- **Report ID**: `{report.get('report_id', 'draft')}`",
        f"- **Orchestration Status**: `{report['status']}` | **Analysis Horizon**: `{report['period']}`",
        f"- **Generated (UTC)**: `{src['report_generated_at_utc']}`",
        "",
        f"> **IMPORTANT DISCLAIMER**: {lim['disclaimer']}",
        "",
        "### Evidentiary Provenance Legend",
        f"- **[Factual Data]**: {ev['legend']['factual_data']}",
        f"- **[Calculated Metric]**: {ev['legend']['calculated_metrics']}",
        f"- **[AI Interpretation]**: {ev['legend']['ai_interpretations']}",
        "",
        "---",
        "",
        "## 1. Company Overview",
        "- **[Factual Data]**",
        f"  - Company: {ov_f['company_name']} (`{ov_f['ticker']}`) | Exchange: {ov_f['exchange']} ({ov_f['country']})",
        f"  - Sector / Industry: {ov_f['sector']} / {ov_f['industry']}",
        f"  - Latest Close Price: {ov_f['latest_close']} | Trading Window: {ov_f['date_range']} ({ov_f.get('trading_sessions') or 'N/A'} sessions)",
        f"  - Market Cap: {ov_f['market_cap']} | Filing Period: {ov_f['reporting_period']}",
        "- **[Calculated Metric]**",
        f"  - Cumulative Period Return: {_fmt_val(ov['calculated_metrics'].get('period_return_pct'), '%')}",
        "- **[AI Interpretation]**",
        f"  - {ov['ai_interpretations']}",
        "",
        "## 2. Fundamental Analysis",
    ]

    if fund["available"]:
        fc = fund["calculated_metrics"]
        ff = fund["factual_data"]
        lines.extend([
            f"- **[Factual Data]**: Source `{ff.get('data_source')}`, Period `{ff.get('reporting_period')}`, Historical Years Available: {ff.get('historical_years_count')}",
            "- **[Calculated Metric]**:",
            "  | Metric | Value |",
            "  |---|---|",
            f"  | Fundamental Health Score | {_fmt_val(fc.get('health_score'), '/100')} (Grade {fc.get('health_grade') or 'N/A'}) |",
            f"  | Revenue Growth (YoY) | {_fmt_val(fc.get('revenue_growth_yoy_pct'), '%')} |",
            f"  | Earnings Growth (YoY) | {_fmt_val(fc.get('earnings_growth_yoy_pct'), '%')} |",
            f"  | Gross / Operating / Net Margin | {_fmt_val(fc.get('gross_margin_pct'), '%')} / {_fmt_val(fc.get('operating_margin_pct'), '%')} / {_fmt_val(fc.get('net_margin_pct'), '%')} |",
            f"  | Return on Equity (ROE) / ROA | {_fmt_val(fc.get('roe_pct'), '%')} / {_fmt_val(fc.get('roa_pct'), '%')} |",
            f"  | Debt-to-Equity / Current Ratio | {_fmt_val(fc.get('debt_to_equity'), 'x')} / {_fmt_val(fc.get('current_ratio'), 'x')} |",
            f"  | Trailing P/E / P/B Ratio | {_fmt_val(fc.get('pe_ratio'), 'x')} / {_fmt_val(fc.get('pb_ratio'), 'x')} |",
            f"- **[AI Interpretation]**: {fund['ai_interpretations']}",
        ])
    else:
        lines.append(f"- **Status: Unavailable** — {fund.get('unavailable_reason')}")

    lines.extend(["", "## 3. Technical Analysis"])
    if tech["available"]:
        tc = tech["calculated_metrics"]
        tf = tech["factual_data"]
        lines.extend([
            f"- **[Factual Data]**: Source `{tf.get('data_source')}`, Window `{tf.get('window')}` ({tf.get('trading_sessions')} sessions), Latest Close: {tf.get('latest_close')}",
            "- **[Calculated Metric]**:",
            f"  - Technical Score: {_fmt_val(tc.get('technical_score'), '/100')} | Period Return: {_fmt_val(tc.get('period_return_pct'), '%')}",
            f"  - Moving Averages: SMA-20={_fmt_val(tc.get('sma_20'))}, SMA-50={_fmt_val(tc.get('sma_50'))}, SMA-200={_fmt_val(tc.get('sma_200'))}, EMA-12={_fmt_val(tc.get('ema_12'))}, EMA-26={_fmt_val(tc.get('ema_26'))}",
            f"  - Oscillators & Vol: RSI-14={_fmt_val(tc.get('rsi_14'))}, MACD={_fmt_val(tc.get('macd'))} (Signal {_fmt_val(tc.get('macd_signal'))}), 20d Ann. Vol={_fmt_val(tc.get('annualized_volatility_20d_pct'), '%')}",
            f"  - Sequence Forecast Note: {tc.get('forecast_summary')}",
            f"- **[AI Interpretation]**: {tech['ai_interpretations']}",
        ])
    else:
        lines.append(f"- **Status: Unavailable** — {tech.get('unavailable_reason')}")

    lines.extend(["", "## 4. News & Sentiment Summary"])
    if news["available"]:
        nf = news["factual_data"]
        nc = news["calculated_metrics"]
        lines.extend([
            f"- **[Factual Data]**: Retrieved `{nf.get('article_count')}` verified article(s) and `{nf.get('official_announcements_count')}` official announcement(s) from `{nf.get('data_sources')}`.",
            f"- **[Calculated Metric]**: Sentiment Score `{nc.get('sentiment_score')}` (Positive: {nc.get('positive_count')}, Negative: {nc.get('negative_count')}, Neutral: {nc.get('neutral_count')})",
            f"- **[AI Interpretation]**: {news['ai_interpretations']}",
        ])
    else:
        lines.append(f"- **Status: Unavailable** — {news.get('unavailable_reason')}")

    lines.extend(["", "## 5. Risk Assessment & Alternative Scenarios"])
    if risk["available"]:
        rf = risk["factual_data"]
        rc = risk["calculated_metrics"]
        lines.extend([
            f"- **[Factual Data]**: Period Peak `{_fmt_val(rf.get('peak_price'))}` ({rf.get('peak_date') or 'N/A'}) -> Trough `{_fmt_val(rf.get('trough_price'))}` ({rf.get('trough_date') or 'N/A'})",
            "- **[Calculated Metric]**:",
            f"  - Risk Level: `{rc.get('overall_risk_level')}` ({rc.get('risk_score')}/100) | Findings Reliability: `Grade {rc.get('reliability_grade')}` ({rc.get('reliability_score')}/100)",
            f"  - **Maximum Drawdown (Worst Historical Loss)**: `{_fmt_val(rc.get('max_drawdown_pct'), '%')}` (Break-even gain required: `+{_fmt_val(rc.get('recovery_needed_pct'), '%')}`)",
            f"  - Empirical 95% Daily VaR: `{_fmt_val(rc.get('var_95_daily_pct'), '%')}` | Downside Deviation: `{_fmt_val(rc.get('downside_deviation_ann_pct'), '%')}`",
            f"- **[AI Interpretation]**: {risk['ai_interpretations']}",
            "- **Alternative Scenarios & Situation Limitations**:",
        ])
        for sc in risk.get("alternative_scenarios") or []:
            lines.append(f"  - **{sc.get('scenario')}** [{sc.get('scenario_role', '')}]: {sc.get('estimated_return_range')} ({sc.get('implied_price_range')})")
            for slim in (sc.get("situation_limitations") or [])[:2]:
                lines.append(f"    - *Limitation*: {slim}")
    else:
        lines.append(f"- **Status: Unavailable** — {risk.get('unavailable_reason')}")

    lines.extend([
        "",
        "## 6. Conflicting Findings",
        f"- **[AI Interpretation]**: Alignment Status: `{conf.get('alignment_status', 'Unknown')}` ({conf.get('conflict_count', 0)} conflict(s) detected)",
    ])
    for c in conf.get("conflicts") or []:
        lines.append(f"- **{c['pair']} ({c['severity']})**: {c['headline']} — {c['explanation']}")
    if not conf.get("conflicts"):
        lines.append("- No material directional disagreements detected across completed agents.")

    lines.extend([
        "",
        "## 7. Supporting Source Links & Timestamps",
        "| Agent | Status | Source | Retrieved (UTC) |",
        "|---|---|---|---|",
    ])
    for row in src["agent_timestamps"]:
        lines.append(f"| {row['agent_name']} | {row['status']} | {row['data_source']} | {row.get('retrieved_at_utc') or 'N/A'} |")

    lines.append("")
    if src["citations"]:
        lines.append("### Verified News & Filing Citations")
        for cit in src["citations"]:
            lines.append(f"- [{cit['title']}]({cit['url']}) — *{cit['publisher']}* ({cit['published_at']}) | Sentiment: `{cit['sentiment']}` | Category: `{cit['event_category']}`")
    else:
        lines.append("- No external article links available for this run.")

    lines.extend(["", "## 8. Data Limitations & Uncertainty"])
    for ua in lim.get("unavailable_agents") or []:
        lines.append(f"- **Unavailable Agent — {ua['agent']}**: {ua['reason']}")
    for gap in lim.get("missing_financial_disclosures") or []:
        lines.append(f"- **Missing Financial Disclosure ({gap.get('metric')})**: {gap.get('reason')}")
    for sl in lim.get("situational_and_model_limitations") or []:
        lines.append(f"- **{sl.get('area')}**: {sl.get('detail')}")
    lines.extend(["", f"> {lim['disclaimer']}"])

    return "\n".join(lines)


def generate_report_pdf_bytes(report: Dict[str, Any]) -> bytes:
    """Renders the unified research report into a structured, multi-page PDF using ReportLab."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        rightMargin=0.6 * inch,
        leftMargin=0.6 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=f"Research Report - {report.get('ticker', '')}",
    )

    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "ReportTitle",
        parent=styles["Heading1"],
        fontSize=17,
        leading=21,
        textColor=colors.HexColor("#0f172a"),
        spaceAfter=6,
    )
    h2_style = ParagraphStyle(
        "SectionH2",
        parent=styles["Heading2"],
        fontSize=12.5,
        leading=16,
        textColor=colors.HexColor("#1e3a8a"),
        spaceBefore=12,
        spaceAfter=5,
    )
    body_style = ParagraphStyle(
        "BodySmall",
        parent=styles["Normal"],
        fontSize=9.2,
        leading=13,
        textColor=colors.HexColor("#1e293b"),
        spaceAfter=4,
    )
    meta_style = ParagraphStyle(
        "MetaSmall",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=11.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=6,
    )

    def _p(text: Any, style=body_style) -> Paragraph:
        return Paragraph(escape(str(text or "")), style)

    def _tag_p(tag: str, color_hex: str, text: Any) -> Paragraph:
        safe = escape(str(text or ""))
        return Paragraph(f'<font color="{color_hex}"><b>[{escape(tag)}]</b></font> {safe}', body_style)

    def _kv_table(rows: List[List[str]]) -> Table:
        table_data = [[_p(r[0]), _p(r[1])] for r in rows]
        tbl = Table(table_data, colWidths=[2.3 * inch, 4.9 * inch])
        tbl.setStyle(
            TableStyle([
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#f1f5f9")),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ])
        )
        return tbl

    ov = report["company_overview"]
    ov_f = ov["factual_data"]
    fund = report["fundamental_section"]
    tech = report["technical_section"]
    news = report["news_sentiment_section"]
    risk = report["risk_assessment_section"]
    conf = report["conflicting_findings"]
    src = report["sources_and_timestamps"]
    lim = report["limitations_uncertainty"]
    ev = report["evidence_classification"]

    story: List[Any] = [
        _p(f"AI-Powered Equity Research Report: {report['company_name']} ({report['ticker']} - {report['market']})", title_style),
        _p(
            f"Report ID: {report.get('report_id', 'draft')} | Status: {report['status']} | "
            f"Window: {report['period']} | Generated UTC: {src['report_generated_at_utc']}",
            meta_style,
        ),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#cbd5e1")),
        Spacer(1, 6),
        _tag_p("Factual Data", "#0369a1", ev["legend"]["factual_data"]),
        _tag_p("Calculated Metric", "#047857", ev["legend"]["calculated_metrics"]),
        _tag_p("AI Interpretation", "#6d28d9", ev["legend"]["ai_interpretations"]),
        Spacer(1, 4),
        _tag_p("DISCLAIMER", "#b45309", lim["disclaimer"]),
    ]

    # 1. Company Overview
    story.append(_p("1. Company Overview", h2_style))
    story.append(_kv_table([
        ["[Factual Data] Asset / Exchange", f"{ov_f['company_name']} ({ov_f['ticker']}) | {ov_f['exchange']} ({ov_f['country']})"],
        ["[Factual Data] Sector / Industry", f"{ov_f['sector']} / {ov_f['industry']}"],
        ["[Factual Data] Latest Close / Window", f"{ov_f['latest_close']} ({ov_f['date_range']}, {ov_f.get('trading_sessions') or 'N/A'} sessions)"],
        ["[Factual Data] Market Cap / Filing", f"{ov_f['market_cap']} | {ov_f['reporting_period']}"],
        ["[Calculated Metric] Cumulative Return", _fmt_val(ov["calculated_metrics"].get("period_return_pct"), "%")],
    ]))
    story.append(Spacer(1, 4))
    story.append(_tag_p("AI Interpretation", "#6d28d9", ov["ai_interpretations"]))

    # 2. Fundamental Analysis
    story.append(_p("2. Fundamental Analysis", h2_style))
    if fund["available"]:
        fc = fund["calculated_metrics"]
        ff = fund["factual_data"]
        story.append(_kv_table([
            ["[Factual Data] Source & Period", f"{ff.get('data_source')} | {ff.get('reporting_period')} ({ff.get('historical_years_count')} annual periods)"],
            ["[Calculated Metric] Health Score", f"{_fmt_val(fc.get('health_score'), '/100')} (Grade {fc.get('health_grade') or 'N/A'})"],
            ["[Calculated Metric] Growth (YoY)", f"Revenue: {_fmt_val(fc.get('revenue_growth_yoy_pct'), '%')} | Earnings: {_fmt_val(fc.get('earnings_growth_yoy_pct'), '%')}"],
            ["[Calculated Metric] Margins", f"Gross: {_fmt_val(fc.get('gross_margin_pct'), '%')} | Op: {_fmt_val(fc.get('operating_margin_pct'), '%')} | Net: {_fmt_val(fc.get('net_margin_pct'), '%')}"],
            ["[Calculated Metric] Capital Returns", f"ROE: {_fmt_val(fc.get('roe_pct'), '%')} | ROA: {_fmt_val(fc.get('roa_pct'), '%')}"],
            ["[Calculated Metric] Stability & Valuation", f"D/E: {_fmt_val(fc.get('debt_to_equity'), 'x')} | Current: {_fmt_val(fc.get('current_ratio'), 'x')} | P/E: {_fmt_val(fc.get('pe_ratio'), 'x')} | P/B: {_fmt_val(fc.get('pb_ratio'), 'x')}"],
        ]))
        story.append(Spacer(1, 4))
        story.append(_tag_p("AI Interpretation", "#6d28d9", fund["ai_interpretations"]))
    else:
        story.append(_tag_p("Unavailable", "#b45309", fund.get("unavailable_reason")))

    # 3. Technical Analysis
    story.append(_p("3. Technical Analysis", h2_style))
    if tech["available"]:
        tc = tech["calculated_metrics"]
        tf = tech["factual_data"]
        story.append(_kv_table([
            ["[Factual Data] Window / Latest Close", f"{tf.get('window')} ({tf.get('trading_sessions')} sessions) | Close: {tf.get('latest_close')}"],
            ["[Calculated Metric] Signal Score / Return", f"{_fmt_val(tc.get('technical_score'), '/100')} | Period Return: {_fmt_val(tc.get('period_return_pct'), '%')}"],
            ["[Calculated Metric] Moving Averages", f"SMA-20={_fmt_val(tc.get('sma_20'))}, SMA-50={_fmt_val(tc.get('sma_50'))}, SMA-200={_fmt_val(tc.get('sma_200'))}, EMA-12={_fmt_val(tc.get('ema_12'))}, EMA-26={_fmt_val(tc.get('ema_26'))}"],
            ["[Calculated Metric] RSI / MACD / Vol", f"RSI-14={_fmt_val(tc.get('rsi_14'))} | MACD={_fmt_val(tc.get('macd'))} | 20d Vol={_fmt_val(tc.get('annualized_volatility_20d_pct'), '%')}"],
            ["[Calculated Metric] ML Forecast", tc.get("forecast_summary")],
        ]))
        story.append(Spacer(1, 4))
        story.append(_tag_p("AI Interpretation", "#6d28d9", tech["ai_interpretations"]))
    else:
        story.append(_tag_p("Unavailable", "#b45309", tech.get("unavailable_reason")))

    # 4. News & Sentiment
    story.append(_p("4. News & Sentiment Summary", h2_style))
    if news["available"]:
        nf = news["factual_data"]
        nc = news["calculated_metrics"]
        story.append(_kv_table([
            ["[Factual Data] Coverage & Sources", f"{nf.get('article_count')} article(s), {nf.get('official_announcements_count')} official release(s) ({nf.get('data_sources')})"],
            ["[Calculated Metric] Sentiment Score", f"{nc.get('sentiment_score')} (Pos: {nc.get('positive_count')}, Neg: {nc.get('negative_count')}, Neu: {nc.get('neutral_count')})"],
        ]))
        story.append(Spacer(1, 4))
        story.append(_tag_p("AI Interpretation", "#6d28d9", news["ai_interpretations"]))
    else:
        story.append(_tag_p("Unavailable", "#b45309", news.get("unavailable_reason")))

    # 5. Risk Assessment & Alternative Scenarios
    story.append(_p("5. Risk Assessment & Alternative Scenarios", h2_style))
    if risk["available"]:
        rf = risk["factual_data"]
        rc = risk["calculated_metrics"]
        story.append(_kv_table([
            ["[Factual Data] Period Peak -> Trough", f"{_fmt_val(rf.get('peak_price'))} ({rf.get('peak_date') or 'N/A'}) -> {_fmt_val(rf.get('trough_price'))} ({rf.get('trough_date') or 'N/A'})"],
            ["[Calculated Metric] Risk & Reliability", f"Risk: {rc.get('overall_risk_level')} ({rc.get('risk_score')}/100) | Reliability: Grade {rc.get('reliability_grade')} ({rc.get('reliability_score')}/100)"],
            ["[Calculated Metric] Max Drawdown (Max Loss)", f"{_fmt_val(rc.get('max_drawdown_pct'), '%')} (Break-even rebound needed: +{_fmt_val(rc.get('recovery_needed_pct'), '%')})"],
            ["[Calculated Metric] 95% Daily VaR / Downside", f"VaR(95%): {_fmt_val(rc.get('var_95_daily_pct'), '%')} | Downside Dev: {_fmt_val(rc.get('downside_deviation_ann_pct'), '%')}"],
        ]))
        story.append(Spacer(1, 4))
        story.append(_tag_p("AI Interpretation", "#6d28d9", risk["ai_interpretations"]))
        for sc in risk.get("alternative_scenarios") or []:
            story.append(_tag_p(
                "AI Scenario",
                "#b91c1c" if sc.get("is_counter_trend_alternate") else "#475569",
                f"{sc.get('scenario')} ({sc.get('scenario_role', '')}): {sc.get('estimated_return_range')} | {sc.get('implied_price_range')}",
            ))
    else:
        story.append(_tag_p("Unavailable", "#b45309", risk.get("unavailable_reason")))

    # 6. Conflicting Findings
    story.append(_p("6. Conflicting Findings Across Agents", h2_style))
    story.append(_tag_p("AI Interpretation", "#6d28d9", f"Alignment: {conf.get('alignment_status', 'Unknown')} ({conf.get('conflict_count', 0)} conflict(s))"))
    for c in conf.get("conflicts") or []:
        story.append(_p(f"- {c['pair']} [{c['severity']}]: {c['headline']} -- {c['explanation']}"))

    # 7. Supporting Source Links & Timestamps
    story.append(_p("7. Supporting Source Links & Timestamps", h2_style))
    ts_rows = [[f"{r['agent_name']} ({r['status']})", f"{r['data_source']} | {r.get('retrieved_at_utc') or 'N/A'}"] for r in src["agent_timestamps"]]
    if ts_rows:
        story.append(_kv_table(ts_rows))
        story.append(Spacer(1, 4))
    for cit in (src["citations"] or [])[:10]:
        story.append(_p(f"- [{cit['published_at']}] {cit['publisher']}: {cit['title']} ({cit['url']})"))

    # 8. Data Limitations & Uncertainty
    story.append(_p("8. Data Limitations & Uncertainty", h2_style))
    for ua in lim.get("unavailable_agents") or []:
        story.append(_p(f"- Unavailable Agent ({ua['agent']}): {ua['reason']}"))
    for gap in (lim.get("missing_financial_disclosures") or [])[:6]:
        story.append(_p(f"- Missing Financial Disclosure ({gap.get('metric')}): {gap.get('reason')}"))
    for sl in lim.get("situational_and_model_limitations") or []:
        story.append(_p(f"- {sl.get('area')}: {sl.get('detail')}"))
    story.append(Spacer(1, 6))
    story.append(_p(lim["disclaimer"], meta_style))

    def _add_page_number(canvas, doc_obj):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(colors.HexColor("#64748b"))
        canvas.drawRightString(7.9 * inch, 0.4 * inch, f"Page {doc_obj.page} | Not guaranteed data - AI-generated based on past predictions")
        canvas.restoreState()

    doc.build(story, onFirstPage=_add_page_number, onLaterPages=_add_page_number)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def generate_unified_research_report(
    ticker: str,
    market: str,
    company_name: Optional[str] = None,
    period: str = "1 Year",
    prompt: Optional[str] = None,
    max_retries: int = 2,
    precomputed_orchestration: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Master entrypoint for Module 8: Generates a unified research report combining all
    specialized agents, explicit evidence provenance (Factual / Calculated / AI Interpretation),
    verifiable source links & timestamps, and downloadable Markdown + PDF exports.
    """
    orch = precomputed_orchestration
    if orch is None:
        orch = run_supervisor_orchestration(
            prompt=prompt,
            ticker=ticker,
            market=market,
            company_name=company_name,
            period=period,
            max_retries=max_retries,
        )

    clean_ticker = orch["ticker"]
    resolved_name = orch.get("company_name") or company_name or clean_ticker
    market_upper = orch["market"]
    valid_period = orch.get("period") or period
    outputs = orch.get("agent_outputs") or {}
    unavailable = orch.get("unavailable_agents") or {}

    overview = _build_company_overview(clean_ticker, resolved_name, market_upper, valid_period, outputs)
    fundamental_sec = _build_fundamental_section(outputs.get("fundamental"), unavailable.get("fundamental"))
    technical_sec = _build_technical_section(outputs.get("technical"), unavailable.get("technical"))
    news_sec = _build_news_section(outputs.get("news_sentiment"), unavailable.get("news_sentiment"))
    risk_sec = _build_risk_section(outputs.get("risk_reliability"), unavailable.get("risk_reliability"))
    conflicts = orch.get("conflicting_findings") or {"alignment_status": "Unknown", "conflict_count": 0, "conflicts": []}
    sources_ts = _collect_sources_and_timestamps(orch, outputs, unavailable)
    limitations = _collect_limitations_and_uncertainty(outputs, unavailable)
    evidence_cls = _build_evidence_classification(
        overview, fundamental_sec, technical_sec, news_sec, risk_sec, conflicts
    )

    executive_takeaway = (
        f"{resolved_name} ({clean_ticker}, {market_upper}) • Status: {orch['status']} | "
        f"Fundamental Score: {fundamental_sec['calculated_metrics'].get('health_score', 'N/A')}/100 | "
        f"Technical: {outputs.get('technical', {}).get('overall_signal', 'Unavailable')} | "
        f"Sentiment: {outputs.get('news_sentiment', {}).get('overall_sentiment', 'Unavailable')} | "
        f"Risk: {risk_sec['calculated_metrics'].get('overall_risk_level', 'Unavailable')} "
        f"(Max Drawdown: {risk_sec['calculated_metrics'].get('max_drawdown_pct', 'N/A')}%)."
    )

    report_id = str(uuid.uuid4())
    report_payload: Dict[str, Any] = {
        "report_id": report_id,
        "supervisor_run_id": orch.get("run_id"),
        "ticker": clean_ticker,
        "company_name": resolved_name,
        "market": market_upper,
        "period": valid_period,
        "status": orch["status"],
        "executive_takeaway": executive_takeaway,
        "company_overview": overview,
        "fundamental_section": fundamental_sec,
        "technical_section": technical_sec,
        "news_sentiment_section": news_sec,
        "risk_assessment_section": risk_sec,
        "conflicting_findings": conflicts,
        "sources_and_timestamps": sources_ts,
        "limitations_uncertainty": limitations,
        "evidence_classification": evidence_cls,
        "retrieved_at_utc": sources_ts["report_generated_at_utc"],
        "retrieved_at_local": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    report_payload["markdown_content"] = render_markdown_report(report_payload)
    return report_payload
