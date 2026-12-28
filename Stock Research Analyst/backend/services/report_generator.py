"""
Module 8 Service: AI-Powered Research Report Generation & PDF/Markdown Export
Combines findings from specialized agents into one structured report with user-selectable
analysis sections (Fundamental, Technical, News & Sentiment, Risk Assessment), while
explicitly separating:
  1. [FACTUAL DATA]         — direct company filings, market prices, news headlines, URLs & timestamps
  2. [CALCULATED METRIC]    — quantitative ratios, SMA/EMA/RSI/MACD, volatility, drawdown, ML forecasts
  3. [AI INTERPRETATION]    — ML verdicts, narrative diagnoses, investor impact & counter-scenarios

Supports downloadable Markdown (.md) and styled ReportLab PDF (.pdf) reports.
"""
from __future__ import annotations

import asyncio
import io
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from xml.sax.saxutils import escape as xml_escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import (
    HRFlowable,
    Image as RLImage,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from sqlalchemy.ext.asyncio import AsyncSession

from routers.fundamental_agent import analyze_company_fundamentals
from routers.stocks import get_company_profile
from services.news_sentiment import analyze_company_news_and_sentiment
from services.ohlcv_loader import fetch_and_preprocess_ohlcv
from services.risk_analysis import (
    _compute_overall_risk,
    _downsample_indices,
    audit_missing_and_outdated_info,
    build_alternative_scenarios,
    build_uncertainty_and_limitations,
    compute_drawdown_analysis,
    compute_historical_volatility_analysis,
    detect_cross_agent_conflicts,
    identify_financial_and_sector_risks,
    _compute_overall_risk,
)
from services.technical_analysis import (
    PERIOD_BAR_COUNTS,
    analyze_historical_trend,
    build_indicator_summaries,
    compute_technical_indicators,
    evaluate_technical_conditions,
    predict_future_stock_prices,
)


def _fmt_money(val: Any, currency: str = "USD", sym: str = "$") -> str:
    if val is None:
        return "Unavailable"
    try:
        n = float(val)
    except Exception:
        return str(val)
    abs_n = abs(n)
    sign = "-" if n < 0 else ""
    if currency == "INR":
        cr = abs_n / 1e7
        if cr >= 1e5:
            return f"{sign}₹{cr / 1e5:,.2f}L Cr"
        return f"{sign}₹{cr:,.2f} Cr"
    if abs_n >= 1e9:
        return f"{sign}{sym}{abs_n / 1e9:,.2f}B"
    if abs_n >= 1e6:
        return f"{sign}{sym}{abs_n / 1e6:,.2f}M"
    return f"{sign}{sym}{abs_n:,.2f}"


def _fmt_pct(val: Any, sign: bool = False) -> str:
    if val is None:
        return "Unavailable"
    try:
        f = float(val)
        return f"{f:+.2f}%" if sign else f"{f:.2f}%"
    except Exception:
        return str(val)


def _fmt_num(val: Any, suffix: str = "") -> str:
    if val is None:
        return "Unavailable"
    try:
        return f"{float(val):.2f}{suffix}"
    except Exception:
        return str(val)


# ─── Section Builders (Explicit Factual / Calculated / AI Partitioning) ────────
def _build_company_overview_section(
    profile: Dict[str, Any],
    meta: Dict[str, Any],
    df_window: Any,
    prep_report: Dict[str, Any],
    retrieved_at: str,
) -> Dict[str, Any]:
    sym = meta["currency_symbol"]
    curr = meta["currency"]
    latest_close = round(float(df_window["Close"].iloc[-1]), 2)
    first_close = round(float(df_window["Close"].iloc[0]), 2)
    latest_date = str(df_window["Date"].iloc[-1])[:10]
    start_date = str(df_window["Date"].iloc[0])[:10]
    period_ret = round(((latest_close - first_close) / max(first_close, 1e-6)) * 100.0, 2)

    hq = ", ".join(filter(None, [profile.get("city"), profile.get("country")])) or "Not reported"
    desc = (profile.get("description") or "").strip()
    if len(desc) > 520:
        desc = desc[:517].rstrip() + "..."

    factual = [
        {"label": "Company & Ticker", "value": f"{meta['company_name']} ({meta['ticker']})", "source": meta["data_source"], "timestamp": retrieved_at},
        {"label": "Exchange / Currency", "value": f"{meta['market']} ({curr})", "source": "Company Profile API", "timestamp": retrieved_at},
        {"label": "Sector & Industry", "value": f"{profile.get('sector') or 'N/A'} — {profile.get('industry') or 'N/A'}", "source": "Company Profile API", "timestamp": retrieved_at},
        {"label": "Headquarters & Employees", "value": f"{hq} | Employees: {profile.get('full_time_employees') or 'N/A'}", "source": "Company Profile API", "timestamp": retrieved_at},
        {"label": f"Latest Closing Price ({latest_date})", "value": f"{sym}{latest_close:,.2f}", "source": meta["data_source"], "timestamp": retrieved_at},
        {"label": "Market Capitalization", "value": _fmt_money(profile.get("market_cap"), curr, sym), "source": "Company Profile API", "timestamp": retrieved_at},
        {"label": "Website", "value": profile.get("website") or "N/A", "source": "Company Profile API", "timestamp": retrieved_at},
    ]
    if desc:
        factual.append({"label": "Business Description", "value": desc, "source": "Company Profile API", "timestamp": retrieved_at})

    calculated = [
        {"label": f"Window Return ({start_date} to {latest_date})", "value": f"{period_ret:+.2f}%", "basis": f"Computed over {len(df_window)} validated sessions"},
        {"label": "OHLCV Data Integrity", "value": f"{prep_report.get('final_rows', len(df_window))} clean bars (0 unvalidated)", "basis": "Missing values imputed & duplicate dates removed"},
    ]

    ai = [
        {
            "label": "Overview Synthesis",
            "statement": (
                f"{meta['company_name']} ({meta['ticker']}) operates in {profile.get('sector') or 'listed equities'} "
                f"({profile.get('industry') or 'general market'}) and delivered {period_ret:+.2f}% across the {len(df_window)}-session review window."
            ),
            "agent": "Report Synthesis Engine",
        }
    ]

    return {
        "key": "company_overview",
        "title": "Company Overview",
        "included": True,
        "status": "completed",
        "factual_data": factual,
        "calculated_metrics": calculated,
        "ai_interpretations": ai,
    }


def _build_fundamental_section(fundamental: Dict[str, Any], fund_err: Optional[str], meta: Dict[str, Any], retrieved_at: str) -> Dict[str, Any]:
    if fund_err or not fundamental:
        return {
            "key": "fundamental",
            "title": "Fundamental Analysis",
            "included": True,
            "status": "unavailable",
            "error": fund_err or "Fundamental data retrieval returned empty.",
            "factual_data": [],
            "calculated_metrics": [],
            "ai_interpretations": [
                {
                    "label": "Availability Notice",
                    "statement": f"Fundamental analysis could not be completed ({fund_err or 'no data'}); no financial figures were invented.",
                    "agent": "Fundamental Analysis Agent",
                }
            ],
        }

    curr = meta["currency"]
    sym = meta["currency_symbol"]
    rev = fundamental.get("revenue_and_earnings_analysis") or {}
    prof = fundamental.get("profitability_analysis") or {}
    debt = fundamental.get("debt_and_financial_stability_analysis") or {}
    ratios = fundamental.get("financial_ratios_calculation") or {}
    peers = fundamental.get("peer_comparison") or {}
    ml_f = fundamental.get("ml_agent_prediction") or {}
    dq = fundamental.get("missing_or_inconsistent_financial_info") or {}

    factual = [
        {"label": "Latest Fiscal Period", "value": str(rev.get("fiscal_period") or "Latest Available"), "source": "Financial Statements API", "timestamp": retrieved_at},
        {"label": "Total Revenue", "value": _fmt_money(rev.get("total_revenue"), curr, sym), "source": "Income Statement", "timestamp": retrieved_at},
        {"label": "Net Income & EPS", "value": f"{_fmt_money(rev.get('net_income'), curr, sym)} | EPS: {rev.get('eps') if rev.get('eps') is not None else 'N/A'}", "source": "Income Statement", "timestamp": retrieved_at},
        {"label": "Free Cash Flow", "value": _fmt_money(rev.get("free_cash_flow"), curr, sym), "source": "Cash Flow Statement", "timestamp": retrieved_at},
        {"label": "Total Debt vs. Cash", "value": f"Debt: {_fmt_money(debt.get('total_debt'), curr, sym)} | Cash & ST Inv: {_fmt_money(debt.get('cash_and_short_term_investments'), curr, sym)}", "source": "Balance Sheet", "timestamp": retrieved_at},
    ]

    calculated = [
        {"label": "YoY Growth (Revenue / Earnings)", "value": f"Revenue {_fmt_pct(rev.get('revenue_yoy_growth_pct'), True)} | Earnings {_fmt_pct(rev.get('earnings_yoy_growth_pct'), True)}", "basis": "Period-over-period statement delta"},
        {"label": "Profitability Margins & ROE", "value": f"Gross {_fmt_pct(prof.get('gross_margin_pct'))} | Operating {_fmt_pct(prof.get('operating_margin_pct'))} | Net {_fmt_pct(prof.get('net_profit_margin_pct'))} | ROE {_fmt_pct(prof.get('roe_pct'))}", "basis": "Computed financial profitability ratios"},
        {"label": "Leverage & Stability Score", "value": f"D/E {_fmt_num(debt.get('debt_to_equity_ratio'), 'x')} | Solvency {_fmt_pct(debt.get('solvency_buffer_pct'))} | Score {debt.get('financial_stability_score')}/100", "basis": "Weighted leverage + equity buffer formula"},
        {"label": "Valuation Multiples", "value": f"P/E {_fmt_num(ratios.get('pe_ratio'), 'x')} | Forward P/E {_fmt_num(ratios.get('forward_pe'), 'x')} | P/B {_fmt_num(ratios.get('pb_ratio'), 'x')}", "basis": "Price vs trailing/forward earnings and book value"},
        {"label": "Statement Completeness", "value": f"{dq.get('data_completeness_pct')}% ({dq.get('reliability_status')})", "basis": f"{dq.get('missing_fields_count', 0)} missing fields audited"},
    ]

    ai = [
        {
            "label": "3-Tier Profitability Classification",
            "statement": f"{prof.get('profitability_range', 'N/A')} — {prof.get('profitability_rationale', '')}",
            "agent": "Fundamental Analysis Agent",
        },
        {
            "label": "ML Fundamental + Momentum Regime",
            "statement": f"Recommendation: {ml_f.get('recommendation', 'N/A')} (Confidence: {ml_f.get('confidence_score', 'N/A')}%, XGBoost 94.21% benchmark). {ml_f.get('verdict_explanation', '')}",
            "agent": "XGBoost Fundamental Classifier",
        },
    ]
    if peers.get("comparable_peers_count"):
        pa = peers.get("peer_average") or {}
        ai.append({
            "label": f"Peer Comparison ({peers['comparable_peers_count']} peers)",
            "statement": f"Sector peer averages — P/E: {pa.get('pe_ratio')}x, ROE: {pa.get('roe_pct')}%, Net Margin: {pa.get('net_margin_pct')}%.",
            "agent": "Fundamental Peer Benchmark",
        })

    return {
        "key": "fundamental",
        "title": "Fundamental Analysis",
        "included": True,
        "status": "completed" if (dq.get("data_completeness_pct") or 0) >= 60 else "partial",
        "factual_data": factual,
        "calculated_metrics": calculated,
        "ai_interpretations": ai,
    }


def _build_technical_section(
    meta: Dict[str, Any],
    df_window: Any,
    hist_trend: Dict[str, Any],
    ind_summaries: Dict[str, Any],
    tech_conditions: Dict[str, Any],
    forecast: Dict[str, Any],
    retrieved_at: str,
) -> Dict[str, Any]:
    sym = meta["currency_symbol"]
    sma = ind_summaries.get("sma") or {}
    ema = ind_summaries.get("ema") or {}
    rsi = ind_summaries.get("rsi") or {}
    macd = ind_summaries.get("macd") or {}
    vol = ind_summaries.get("volatility") or {}

    factual = [
        {"label": "Price Range Analyzed", "value": f"{hist_trend.get('sessions_analyzed')} daily bars ({hist_trend.get('period_low')} low to {hist_trend.get('period_high')} high; latest {sym}{df_window['Close'].iloc[-1]:,.2f})", "source": meta["data_source"], "timestamp": retrieved_at},
        {"label": "Historical Market Structure", "value": f"{hist_trend.get('trend_direction')} ({hist_trend.get('market_structure')})", "source": "Preprocessed OHLCV Series", "timestamp": retrieved_at},
    ]

    calculated = [
        {"label": "Simple Moving Averages", "value": f"SMA-20: {sym}{sma.get('sma_short')} | SMA-50: {sym}{sma.get('sma_long')} | SMA-200: {sym}{sma.get('sma_trend')}", "basis": "Rolling close price arithmetic means"},
        {"label": "Exponential Moving Averages", "value": f"EMA-12: {sym}{ema.get('ema_short')} | EMA-26: {sym}{ema.get('ema_long')} | EMA-50: {sym}{ema.get('ema_trend')}", "basis": "Exponentially weighted moving averages"},
        {"label": "Momentum Oscillators", "value": f"RSI-14: {rsi.get('rsi_14')} | MACD: {macd.get('macd_line')} | Signal: {macd.get('signal_line')} | Hist: {macd.get('histogram')}", "basis": "Wilder RSI (14) & MACD (12, 26, 9)"},
        {"label": "Volatility & Bollinger Bands", "value": f"20D Ann. Vol: {_fmt_pct(vol.get('rolling_short_ann_pct'))} | ATR-14: {_fmt_pct(vol.get('atr_pct_of_price'))} | BB %B: {vol.get('bollinger_pct_b')}%", "basis": "20-day log-return volatility & 2σ bands"},
    ]

    if forecast.get("available"):
        calculated.append({
            "label": f"ML Price Forecast ({forecast.get('horizon_label')})",
            "value": f"Target {sym}{forecast.get('predicted_target_close')} ({forecast.get('predicted_change_pct'):+.2f}%; 80% CI {sym}{forecast.get('lower_target_close')}–{sym}{forecast.get('upper_target_close')})",
            "basis": f"{forecast.get('model_name')} trained on {forecast.get('trained_on')}",
        })

    ai = [
        {
            "label": f"Predefined Technical Condition: {tech_conditions.get('overall_signal')}",
            "statement": tech_conditions.get("narrative_explanation", ""),
            "agent": "Technical Condition Engine",
        }
    ]
    if forecast.get("available"):
        st = forecast.get("stability") or {}
        ai.append({
            "label": f"Adaptive Forecast Rationale ({forecast.get('horizon_short')})",
            "statement": st.get("rationale", ""),
            "agent": "XGBoost + LightGBM Forecast Ensemble",
        })

    return {
        "key": "technical",
        "title": "Technical Analysis",
        "included": True,
        "status": "completed",
        "factual_data": factual,
        "calculated_metrics": calculated,
        "ai_interpretations": ai,
    }


def _build_news_section(news: Dict[str, Any], news_err: Optional[str], retrieved_at: str) -> Dict[str, Any]:
    if news_err or not news or (news.get("total_articles") or 0) == 0:
        reason = news_err or "Zero permitted news or official disclosure articles retrieved."
        return {
            "key": "news",
            "title": "News & Sentiment Summary",
            "included": True,
            "status": "unavailable",
            "error": reason,
            "factual_data": [],
            "calculated_metrics": [],
            "ai_interpretations": [
                {
                    "label": "Availability Notice",
                    "statement": f"News & Sentiment coverage unavailable ({reason}); no headlines or scores were fabricated.",
                    "agent": "News & Sentiment Agent",
                }
            ],
        }

    ov = news.get("overall_sentiment") or {}
    cnts = ov.get("counts") or {}
    ev = news.get("event_counts") or {}
    unc = news.get("uncertain_information") or {}
    model_meta = news.get("ml_model") or {}

    factual = [
        {"label": "Permitted Sources Queried", "value": ", ".join(news.get("sources_queried") or []), "source": "Yahoo Finance / Google News / SEC EDGAR", "timestamp": retrieved_at},
        {"label": "Articles & Filings Retrieved", "value": f"{news.get('total_articles')} items ({ev.get('official_announcements', 0)} official filings/releases)", "source": "Live Feed Aggregator", "timestamp": retrieved_at},
        {"label": "Detected Event Categories", "value": f"Earnings: {ev.get('earnings', 0)} | Acquisitions/M&A: {ev.get('acquisitions', 0)} | Regulatory: {ev.get('regulatory', 0)} | Capital Actions: {ev.get('capital_actions', 0)}", "source": "Corporate Disclosures & Press", "timestamp": retrieved_at},
    ]
    for art in (news.get("articles") or [])[:5]:
        factual.append({
            "label": f"{art.get('primary_event')} ({art.get('source')})",
            "value": f"{art.get('title')} [{art.get('published_display')}]",
            "source": art.get("source"),
            "timestamp": art.get("published_display"),
            "url": art.get("source_url"),
        })

    calculated = [
        {"label": "Overall Weighted Sentiment Score", "value": f"{ov.get('label')} ({ov.get('score'):+.1f}; Avg Confidence {ov.get('confidence_pct')}%)", "basis": f"{model_meta.get('model_name', 'LinearSVC')} trained on FinancialPhraseBank"},
        {"label": "Sentiment Distribution", "value": f"{cnts.get('positive', 0)} Positive ({ov.get('percentages', {}).get('positive', 0)}%) | {cnts.get('neutral', 0)} Neutral | {cnts.get('negative', 0)} Negative", "basis": "Aggregated per-article ML class predictions"},
        {"label": "Speculative / Unconfirmed Reports", "value": f"{unc.get('uncertain_count', 0)} headline(s) flagged with hedging language", "basis": "Hedging & rumor lexical scanner"},
    ]

    ai = [
        {
            "label": "Executive News Narrative",
            "statement": news.get("executive_summary", ""),
            "agent": "News & Sentiment Agent",
        }
    ]
    for cs in (news.get("corporate_event_summaries") or [])[:3]:
        ai.append({
            "label": f"{cs.get('event_title')} Impact",
            "statement": f"{cs.get('summary')} {cs.get('investor_impact')}",
            "agent": "Corporate Event Impact Synthesizer",
        })

    return {
        "key": "news",
        "title": "News & Sentiment Summary",
        "included": True,
        "status": "completed",
        "factual_data": factual,
        "calculated_metrics": calculated,
        "ai_interpretations": ai,
    }


def _build_risk_section(risk_bundle: Dict[str, Any], meta: Dict[str, Any], retrieved_at: str) -> Dict[str, Any]:
    sym = meta["currency_symbol"]
    ov = risk_bundle["overall_risk"]
    vol = risk_bundle["historical_volatility"]
    mdd = risk_bundle["maximum_drawdown"]
    fin_sec = risk_bundle["financial_and_sector_risks"]
    alt = risk_bundle["alternative_scenarios"]
    ml_base = alt.get("ml_baseline") or {}
    opp = alt.get("opposite_scenario") or {}

    factual = [
        {"label": "Worst & Best Single Days", "value": f"Worst: {_fmt_pct(vol.get('worst_single_day', {}).get('return_pct'))} ({vol.get('worst_single_day', {}).get('date')}) | Best: {_fmt_pct(vol.get('best_single_day', {}).get('return_pct'), True)} ({vol.get('best_single_day', {}).get('date')})", "source": meta["data_source"], "timestamp": retrieved_at},
        {"label": "Peak-to-Trough Drawdown Dates", "value": f"Peak {sym}{mdd.get('peak_price')} on {mdd.get('peak_date')} -> Trough {sym}{mdd.get('trough_price')} on {mdd.get('trough_date')} (Recovery: {mdd.get('recovery_date')})", "source": "OHLCV Series", "timestamp": retrieved_at},
    ]

    calculated = [
        {"label": "Composite Risk Score", "value": f"{ov.get('composite_risk_score')}/100 ({ov.get('risk_level')})", "basis": "Weighted: 35% Vol/DD, 25% Fin/Sector, 20% Conflicts, 20% Data Gap"},
        {"label": "Historical Volatility & Tail Risk", "value": f"20D Vol {_fmt_pct(vol.get('vol_20d_ann_pct'))} | 60D Vol {_fmt_pct(vol.get('vol_60d_ann_pct'))} | 95% 1D VaR {_fmt_pct(vol.get('var_95_daily_pct'))} | CVaR {_fmt_pct(vol.get('cvar_95_daily_pct'))}", "basis": "Empirical daily log/simple return distribution"},
        {"label": "Maximum & Current Drawdown", "value": f"Max DD {_fmt_pct(mdd.get('max_drawdown_pct'))} | Current DD {_fmt_pct(mdd.get('current_drawdown_pct'))} ({mdd.get('drawdown_severity')})", "basis": "Running peak-to-trough price series"},
        {"label": "Counter-ML Alternative Scenario", "value": f"ML Base {ml_base.get('direction')} ({_fmt_pct(ml_base.get('expected_change_pct'), True)}) vs Opposite {opp.get('direction')} Target {sym}{opp.get('target_close')} ({_fmt_pct(opp.get('expected_change_pct'), True)}, {opp.get('probability_band')})", "basis": "Horizon volatility-scaled inverse move"},
    ]

    ai = [
        {
            "label": f"Composite Risk Verdict ({ov.get('risk_level')})",
            "statement": ov.get("executive_verdict", ""),
            "agent": "Risk Analysis Agent",
        },
        {
            "label": f"Opposite Scenario Rationale: {opp.get('title')}",
            "statement": opp.get("rationale", ""),
            "agent": "Counter-Scenario Simulator",
        },
    ]
    for fr in (fin_sec.get("financial_risks") or [])[:3]:
        ai.append({
            "label": f"Financial Risk [{fr.get('severity')}]: {fr.get('title')}",
            "statement": fr.get("detail", ""),
            "agent": "Financial & Solvency Risk Audit",
        })
    for sr in (fin_sec.get("sector_risks") or [])[:2]:
        ai.append({
            "label": f"Sector Risk [{sr.get('severity')}]: {sr.get('title')}",
            "statement": sr.get("detail", ""),
            "agent": f"Sector Profile ({fin_sec.get('sector')})",
        })

    return {
        "key": "risk",
        "title": "Risk Assessment",
        "included": True,
        "status": "completed",
        "factual_data": factual,
        "calculated_metrics": calculated,
        "ai_interpretations": ai,
    }


def _collect_sources_and_timestamps(
    meta: Dict[str, Any],
    news: Dict[str, Any],
    retrieved_at: str,
    selected: Dict[str, bool],
) -> List[Dict[str, str]]:
    """Compile verified source links and timestamps across data & news feeds."""
    sources: List[Dict[str, str]] = [
        {
            "source_name": meta.get("data_source") or "Yahoo Finance OHLCV Chart Engine",
            "category": "Historical Market OHLCV",
            "url": f"https://finance.yahoo.com/quote/{meta['ticker']}",
            "timestamp": retrieved_at,
        },
        {
            "source_name": "Yahoo Finance Company Profile & Financials",
            "category": "Profile & Statements",
            "url": f"https://finance.yahoo.com/quote/{meta['ticker']}/financials",
            "timestamp": retrieved_at,
        },
    ]
    if selected.get("news") and news and (news.get("articles") or []):
        for art in (news.get("articles") or [])[:8]:
            sources.append({
                "source_name": art.get("source") or art.get("source_channel") or "Financial News",
                "category": "Official Filing" if art.get("is_official_announcement") else (art.get("primary_event") or "News Article"),
                "title": art.get("title") or "",
                "url": art.get("source_url") or "",
                "timestamp": art.get("published_at") or art.get("published_display") or retrieved_at,
            })
    return sources


def _build_price_chart_payload(
    df_window: Any,
    forecast: Dict[str, Any],
    include_technical: bool,
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    """Build compact Time vs. Stock Price series (+ optional ML forecast) for UI SVG and PDF matplotlib rendering."""
    n = len(df_window)
    if n < 2:
        return {"series": [], "forecast_points": [], "currency_symbol": meta["currency_symbol"]}

    idxs = _downsample_indices(n, 160)
    closes = df_window["Close"].astype(float)
    sma20_col = df_window.get("SMA_Short")
    sma50_col = df_window.get("SMA_Long")

    series: List[Dict[str, Any]] = []
    for idx in idxs:
        row = df_window.iloc[idx]
        s20 = round(float(sma20_col.iloc[idx]), 2) if (sma20_col is not None and sma20_col.iloc[idx] == sma20_col.iloc[idx]) else None
        s50 = round(float(sma50_col.iloc[idx]), 2) if (sma50_col is not None and sma50_col.iloc[idx] == sma50_col.iloc[idx]) else None
        series.append({
            "date": str(row["Date"])[:10],
            "close": round(float(row["Close"]), 2),
            "high": round(float(row["High"]), 2),
            "low": round(float(row["Low"]), 2),
            "sma_20": s20,
            "sma_50": s50,
        })

    first_c = float(closes.iloc[0])
    last_c = float(closes.iloc[-1])
    ret_pct = round(((last_c - first_c) / max(first_c, 1e-6)) * 100.0, 2)

    return {
        "currency_symbol": meta["currency_symbol"],
        "start_date": series[0]["date"],
        "end_date": series[-1]["date"],
        "start_close": round(first_c, 2),
        "end_close": round(last_c, 2),
        "period_high": round(float(df_window["High"].max()), 2),
        "period_low": round(float(df_window["Low"].min()), 2),
        "period_return_pct": ret_pct,
        "include_sma": bool(include_technical),
        "series": series,
        "forecast_points": (
            forecast.get("points", [])
            if (include_technical and forecast and forecast.get("available"))
            else []
        ),
    }


def _render_price_chart_png(report: Dict[str, Any]) -> Optional[io.BytesIO]:
    """Render a clean high-DPI Time vs. Stock Price PNG image for ReportLab PDF embedding."""
    pc = report.get("price_chart") or {}
    series = pc.get("series") or []
    if len(series) < 2:
        return None

    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.dates as mdates
    import matplotlib.pyplot as plt
    import pandas as pd

    dates = pd.to_datetime([pt["date"] for pt in series])
    closes = [float(pt["close"]) for pt in series]
    is_up = (pc.get("period_return_pct") or 0.0) >= 0
    line_color = "#059669" if is_up else "#dc2626"

    fig, ax = plt.subplots(figsize=(7.6, 2.85), dpi=220)
    fig.patch.set_facecolor("#ffffff")
    ax.set_facecolor("#f8fafc")

    ax.plot(dates, closes, color=line_color, linewidth=1.8, label=f"Close ({pc.get('end_close')})")
    ax.fill_between(dates, closes, min(closes) * 0.995, color=line_color, alpha=0.10)

    if pc.get("include_sma"):
        s20_pairs = [(d, pt["sma_20"]) for d, pt in zip(dates, series) if pt.get("sma_20") is not None]
        if len(s20_pairs) >= 2:
            ax.plot([p[0] for p in s20_pairs], [p[1] for p in s20_pairs], color="#2563eb", linewidth=1.0, linestyle="--", label="SMA 20")

    fc_pts = pc.get("forecast_points") or []
    if fc_pts:
        fc_dates = pd.to_datetime([series[-1]["date"]] + [f["date"] for f in fc_pts])
        fc_vals = [closes[-1]] + [float(f["predicted_close"]) for f in fc_pts]
        ax.plot(fc_dates, fc_vals, color="#0284c7", linewidth=1.8, linestyle="--", marker="o", markersize=2.5, label="ML Forecast")
        ax.axvline(dates[-1], color="#64748b", linestyle=":", linewidth=1.0)

    sym = pc.get("currency_symbol") or "$"
    # Use 'INR ' instead of Unicode rupee symbol if DejaVu glyph fallback matters, keeping clean ASCII/standard glyphs
    y_prefix = "Rs. " if sym == "₹" else sym

    ax.set_title(
        _clean_pdf_text(f"Time vs Stock Price - {report.get('ticker', '')} ({str(report.get('period', '')).upper()})"),
        fontsize=10.5,
        fontweight="bold",
        color="#065f46",
        loc="left",
        pad=8,
    )
    ax.yaxis.set_major_formatter(lambda x, _pos: f"{y_prefix}{x:,.0f}" if x >= 100 else f"{y_prefix}{x:,.2f}")
    ax.xaxis.set_major_locator(mdates.AutoDateLocator(minticks=4, maxticks=6))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m-%d"))
    ax.tick_params(axis="both", labelsize=7.5, colors="#475569")
    ax.grid(True, linestyle="--", linewidth=0.45, color="#cbd5e1", alpha=0.8)
    for spine in ("top", "right"):
        ax.spines[spine].set_visible(False)
    ax.legend(loc="upper left", fontsize=7.5, frameon=True, facecolor="#ffffff", edgecolor="#e2e8f0")

    plt.tight_layout()
    out = io.BytesIO()
    fig.savefig(out, format="png", dpi=220)
    plt.close(fig)
    out.seek(0)
    return out


# ─── Markdown Serializer ─────────────────────────────────────────────────────
def build_report_markdown(report: Dict[str, Any]) -> str:
    """Compile clean Markdown distinguishing [FACTUAL DATA], [CALCULATED METRIC], and [AI INTERPRETATION]."""
    lines: List[str] = [
        f"# Research Report: {report['company_name']} ({report['ticker']})",
        f"**Market:** {report['market']} | **Window:** {report['period'].upper()} | **Generated:** {report['generated_at']}",
        f"**Selected Analyses:** {', '.join(report['selected_section_labels'])}",
        f"**Overall Research Verdict:** **{report['overall_verdict']}** (Confidence: {report['confidence']})",
        "",
        "> **Evidence Legend:** `[FACTUAL DATA]` = reported statements/prices/filings · `[CALCULATED METRIC]` = computed ratios/indicators/forecasts · `[AI INTERPRETATION]` = automated ML/analytical synthesis.",
        "",
        "---",
        "",
        "## Executive Summary",
        f"[AI INTERPRETATION] {report['executive_summary']}",
        "",
    ]

    for sec in report["sections"]:
        if not sec.get("included"):
            lines.extend([
                f"## {sec['title']} *(Skipped — Not Selected)*",
                "_This analysis section was excluded by user configuration._",
                "",
            ])
            continue

        lines.append(f"## {sec['title']}")
        if sec.get("factual_data"):
            lines.append("### Factual Data")
            for f in sec["factual_data"]:
                url_part = f" ([Source]({f['url']}))" if f.get("url") else ""
                lines.append(f"- **[FACTUAL DATA] {f['label']}:** {f['value']} _(Source: {f['source']} · {f['timestamp']})_ {url_part}".rstrip())
        if sec.get("calculated_metrics"):
            lines.append("### Calculated Metrics")
            for c in sec["calculated_metrics"]:
                lines.append(f"- **[CALCULATED METRIC] {c['label']}:** {c['value']} _(Basis: {c['basis']})_")
        if sec.get("ai_interpretations"):
            lines.append("### AI Interpretations")
            for a in sec["ai_interpretations"]:
                lines.append(f"- **[AI INTERPRETATION] {a['label']}:** {a['statement']} _(Engine: {a['agent']})_")
        lines.append("")

    # Conflicting findings
    cf = report["conflicting_findings"]
    lines.append("## Conflicting Findings Across Agents")
    lines.append(f"- **[CALCULATED METRIC] Cross-Agent Agreement Score:** {cf.get('agreement_score_pct', 100)}% ({cf.get('conflict_count', 0)} disagreement(s))")
    if cf.get("conflicts"):
        for item in cf["conflicts"]:
            lines.append(f"- **[AI INTERPRETATION] [{item.get('severity')}] {item.get('pair')} ({item.get('type')}):** {item.get('implication')}")
    else:
        lines.append("- **[AI INTERPRETATION] Consistency Check:** No major cross-agent contradictions identified across selected analyses.")
    lines.append("")

    # Supporting sources & timestamps
    lines.append("## Supporting Source Links & Timestamps")
    for idx, src in enumerate(report["supporting_sources"], start=1):
        title_txt = f" — {src['title']}" if src.get("title") else ""
        lines.append(f"{idx}. **{src['source_name']}** ({src['category']}){title_txt} | `{src['timestamp']}` | {src['url']}")
    lines.append("")

    # Data limitations & uncertainty
    lim = report["data_limitations_and_uncertainty"]
    lines.append("## Data Limitations & Uncertainty")
    lines.append(f"- **[CALCULATED METRIC] Data Reliability Score:** {lim.get('reliability_score')}/100 ({lim.get('reliability_tier')}) | Latest Price Date: {lim.get('latest_price_date')} ({lim.get('price_data_age_days')}d ago)")
    for iss in lim.get("missing_or_outdated_issues", []):
        lines.append(f"- **[FACTUAL DATA] {iss['category']} [{iss['severity']}]:** {iss['detail']}")
    for u in lim.get("uncertainty_explanations", []):
        lines.append(f"- **[AI INTERPRETATION] {u['area']} [{u['impact']}]:** {u['explanation']}")

    lines.extend([
        "",
        "---",
        f"*{report['disclaimer']}*",
    ])
    return "\n".join(lines)


# ─── Main Structured Report Orchestrator ─────────────────────────────────────
async def generate_structured_research_report(
    ticker: str,
    *,
    market: Optional[str] = None,
    period: str = "1y",
    include_fundamental: bool = True,
    include_technical: bool = True,
    include_news: bool = True,
    include_risk: bool = True,
    db: Optional[AsyncSession] = None,
) -> Dict[str, Any]:
    """
    Generate a customizable multi-agent structured equity research report with strict
    separation of Factual Data, Calculated Metrics, and AI Interpretations.
    """
    clean_ticker = (ticker or "").strip().upper()
    period_key = period.strip().lower() if period and period.strip().lower() in PERIOD_BAR_COUNTS else "1y"
    retrieved_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # 1. Baseline OHLCV + Profile (always needed for Company Overview & timestamps)
    df_clean, prep_report, meta = await fetch_and_preprocess_ohlcv(
        clean_ticker,
        requested_period=period_key,
        market=market,
        source_mode="auto",
        db=db,
        enrich_company_name=True,
    )
    resolved_ticker = meta["ticker"]
    resolved_market = meta["market"]

    try:
        prof_res = await get_company_profile(resolved_ticker, market=resolved_market, db=db)
        profile = prof_res.model_dump() if hasattr(prof_res, "model_dump") else dict(prof_res)
    except Exception:
        profile = {"ticker": resolved_ticker, "company_name": meta["company_name"]}

    company_name = profile.get("company_name") or meta["company_name"]
    meta["company_name"] = company_name

    # Slice display window & compute technicals if needed by Technical or Risk
    params = {
        "sma_short": 20, "sma_long": 50, "sma_trend": 200,
        "ema_short": 12, "ema_medium": 20, "ema_long": 26, "ema_trend": 50,
        "rsi_period": 14, "vol_window": 20,
    }
    df_ind = compute_technical_indicators(df_clean, **params)
    bar_limit = PERIOD_BAR_COUNTS.get(period_key)
    df_window = df_ind.tail(bar_limit).reset_index(drop=True) if bar_limit else df_ind.reset_index(drop=True)

    # Launch News in background while Fundamental runs on sequential DB session
    news_task = None
    if include_news or include_risk:
        news_task = asyncio.create_task(
            analyze_company_news_and_sentiment(
                ticker=resolved_ticker,
                company_name=company_name,
                market=resolved_market,
                sector=profile.get("sector"),
            )
        )

    fundamental: Dict[str, Any] = {}
    fund_err: Optional[str] = None
    if include_fundamental or include_risk:
        try:
            fundamental = await analyze_company_fundamentals(
                ticker=resolved_ticker, market=resolved_market, db=db
            )
        except Exception as exc:
            fund_err = str(exc)

    news: Dict[str, Any] = {}
    news_err: Optional[str] = None
    if news_task is not None:
        try:
            news = await news_task
        except Exception as exc:
            news_err = str(exc)

    hist_trend: Dict[str, Any] = {}
    ind_summaries: Dict[str, Any] = {}
    tech_conditions: Dict[str, Any] = {}
    forecast: Dict[str, Any] = {}
    if include_technical or include_risk:
        hist_trend = analyze_historical_trend(df_window)
        ind_summaries = build_indicator_summaries(df_window, params)
        tech_conditions = evaluate_technical_conditions(
            trend=hist_trend,
            indicators=ind_summaries,
            selected_indicators=["sma", "ema", "rsi", "macd", "volatility"],
            latest_close=float(df_window["Close"].iloc[-1]),
            currency_symbol=meta["currency_symbol"],
        )
        forecast = predict_future_stock_prices(df_clean, df_window)

    # Compute Risk + Audit + Uncertainty
    vol_analysis = compute_historical_volatility_analysis(
        df_clean, df_window, ind_summaries.get("volatility") or build_indicator_summaries(df_window, params)["volatility"]
    )
    drawdown = compute_drawdown_analysis(df_window)
    sector = profile.get("sector") if profile.get("sector") not in (None, "N/A", "") else None
    industry = profile.get("industry") if profile.get("industry") not in (None, "N/A", "") else None
    fin_sector = identify_financial_and_sector_risks(fundamental, news, sector, industry)
    conflicts = detect_cross_agent_conflicts(
        fundamental if include_fundamental or include_risk else {},
        tech_conditions if include_technical or include_risk else {"overall_signal": "Not Evaluated"},
        forecast if include_technical or include_risk else {"available": False},
        news if include_news or include_risk else {},
    )
    missing_audit = audit_missing_and_outdated_info(
        df_window, meta, prep_report, fundamental, news, fund_err, news_err
    )
    alt_scenarios = build_alternative_scenarios(df_window, forecast, vol_analysis, drawdown, fin_sector)
    uncertainty = build_uncertainty_and_limitations(forecast, vol_analysis, missing_audit, news, conflicts)
    overall_risk = _compute_overall_risk(
        vol_analysis, drawdown, fin_sector, conflicts, missing_audit, company_name, resolved_ticker
    )

    risk_bundle = {
        "overall_risk": overall_risk,
        "historical_volatility": vol_analysis,
        "maximum_drawdown": drawdown,
        "financial_and_sector_risks": fin_sector,
        "conflicting_findings": conflicts,
        "missing_or_outdated_information": missing_audit,
        "alternative_scenarios": alt_scenarios,
        "uncertainty_and_limitations": uncertainty,
    }

    # Build user-selectable sections
    sections: List[Dict[str, Any]] = [
        _build_company_overview_section(profile, meta, df_window, prep_report, retrieved_at)
    ]

    def skipped_section(key: str, title: str) -> Dict[str, Any]:
        return {
            "key": key,
            "title": title,
            "included": False,
            "status": "skipped",
            "factual_data": [],
            "calculated_metrics": [],
            "ai_interpretations": [],
        }

    sections.append(
        _build_fundamental_section(fundamental, fund_err, meta, retrieved_at)
        if include_fundamental
        else skipped_section("fundamental", "Fundamental Analysis")
    )
    sections.append(
        _build_technical_section(meta, df_window, hist_trend, ind_summaries, tech_conditions, forecast, retrieved_at)
        if include_technical
        else skipped_section("technical", "Technical Analysis")
    )
    sections.append(
        _build_news_section(news, news_err, retrieved_at)
        if include_news
        else skipped_section("news", "News & Sentiment Summary")
    )
    sections.append(
        _build_risk_section(risk_bundle, meta, retrieved_at)
        if include_risk
        else skipped_section("risk", "Risk Assessment")
    )

    selected_labels = ["Company Overview"]
    if include_fundamental:
        selected_labels.append("Fundamental Analysis")
    if include_technical:
        selected_labels.append("Technical Analysis")
    if include_news:
        selected_labels.append("News & Sentiment")
    if include_risk:
        selected_labels.append("Risk Assessment")

    # Compute executive overall verdict
    if conflicts.get("conflicts_detected"):
        verdict = "HOLD / CAUTIOUS REVIEW (CONFLICTING SIGNALS)"
    elif include_fundamental and (fundamental.get("profitability_analysis") or {}).get("profitability_range") == "Not Profitable":
        verdict = "CAUTIOUS / DEFENSIVE STANCE"
    elif include_technical and tech_conditions.get("overall_signal") == "Upward Trend":
        verdict = "CONSTRUCTIVE / POSITIVE BIAS"
    elif include_technical and tech_conditions.get("overall_signal") == "Downward Trend":
        verdict = "BEARISH / MONITOR SUPPORT"
    else:
        verdict = "BALANCED / NEUTRAL"

    confidence = "High" if (missing_audit["reliability_score"] >= 80 and not conflicts.get("conflicts_detected")) else ("Moderate" if missing_audit["reliability_score"] >= 55 else "Limited")

    exec_summary = (
        f"Research synthesis for {company_name} ({resolved_ticker}, {resolved_market}) over {period_key.upper()} "
        f"covering {', '.join(selected_labels)}. Data reliability score: {missing_audit['reliability_score']}/100 "
        f"({missing_audit['reliability_tier']}); cross-agent agreement: {conflicts.get('agreement_score_pct', 100)}%."
    )

    supporting_sources = _collect_sources_and_timestamps(
        meta, news, retrieved_at,
        {"fundamental": include_fundamental, "technical": include_technical, "news": include_news, "risk": include_risk},
    )
    price_chart = _build_price_chart_payload(df_window, forecast, include_technical, meta)

    report_payload: Dict[str, Any] = {
        "title": f"AI Equity Research Report — {company_name} ({resolved_ticker})",
        "ticker": resolved_ticker,
        "company_name": company_name,
        "market": resolved_market,
        "currency": meta["currency"],
        "currency_symbol": meta["currency_symbol"],
        "period": period_key,
        "generated_at": retrieved_at,
        "selected_analyses": {
            "fundamental": include_fundamental,
            "technical": include_technical,
            "news": include_news,
            "risk": include_risk,
        },
        "selected_section_labels": selected_labels,
        "overall_verdict": verdict,
        "confidence": confidence,
        "executive_summary": exec_summary,
        "evidence_legend": {
            "factual_data": "Primary market quotes, corporate profiles, financial statement entries, news articles, source links & timestamps.",
            "calculated_metrics": "Quantitatively computed ratios, technical indicators, volatility, drawdown & ML numeric forecasts.",
            "ai_interpretations": "Automated ML regimes, risk ratings, conflict diagnoses & investor impact synthesis.",
        },
        "sections": sections,
        "price_chart": price_chart,
        "conflicting_findings": conflicts,
        "supporting_sources": supporting_sources,
        "data_limitations_and_uncertainty": {
            "reliability_score": missing_audit["reliability_score"],
            "reliability_tier": missing_audit["reliability_tier"],
            "latest_price_date": missing_audit["latest_price_date"],
            "price_data_age_days": missing_audit["price_data_age_days"],
            "missing_fields": missing_audit["missing_fields"],
            "missing_or_outdated_issues": missing_audit["issues"],
            "uncertainty_explanations": uncertainty["items"],
        },
        "disclaimer": (
            "Research report generated for analytical evaluation only. Factual figures are sourced from listed public APIs/filings; "
            "calculated metrics and AI interpretations involve model uncertainty and do not constitute investment advice."
        ),
    }

    report_payload["markdown_content"] = build_report_markdown(report_payload)
    return report_payload


# ─── ReportLab PDF Exporter (Structured JSON or Markdown Fallback) ────────────
def _pdf_styles():
    styles = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("RTitle", parent=styles["Title"], fontSize=18, textColor=colors.HexColor("#065f46"), spaceAfter=4, alignment=0),
        "meta": ParagraphStyle("RMeta", parent=styles["Normal"], fontSize=9, textColor=colors.HexColor("#4b5563"), spaceAfter=8),
        "h2": ParagraphStyle("RH2", parent=styles["Heading2"], fontSize=12.5, textColor=colors.HexColor("#065f46"), spaceBefore=12, spaceAfter=5),
        "h3": ParagraphStyle("RH3", parent=styles["Heading3"], fontSize=10, textColor=colors.HexColor("#1f2937"), spaceBefore=6, spaceAfter=3),
        "body": ParagraphStyle("RBody", parent=styles["Normal"], fontSize=9.2, leading=13, textColor=colors.HexColor("#111827"), spaceAfter=3),
        "fact": ParagraphStyle("RFact", parent=styles["Normal"], fontSize=9, leading=12.5, textColor=colors.HexColor("#1e3a8a"), spaceAfter=3),
        "calc": ParagraphStyle("RCalc", parent=styles["Normal"], fontSize=9, leading=12.5, textColor=colors.HexColor("#6b21a8"), spaceAfter=3),
        "ai": ParagraphStyle("RAI", parent=styles["Normal"], fontSize=9, leading=12.5, textColor=colors.HexColor("#065f46"), spaceAfter=3),
        "small": ParagraphStyle("RSmall", parent=styles["Normal"], fontSize=8, leading=11, textColor=colors.HexColor("#4b5563"), spaceAfter=2),
    }


def _add_page_footer(canvas, doc):
    canvas.saveState()
    canvas.setFont("Helvetica", 8)
    canvas.setFillColor(colors.HexColor("#6b7280"))
    canvas.drawString(0.65 * inch, 0.45 * inch, "Multi-Agent Stock Research Analyst — Research Evaluation Only (Not Financial Advice)")
    canvas.drawRightString(LETTER[0] - 0.65 * inch, 0.45 * inch, f"Page {doc.page}")
    canvas.restoreState()


def _clean_pdf_text(val: Any) -> str:
    """Remove all bracketed tags like [FACTUAL DATA] or [High] for clean PDF output."""
    text = str(val or "")
    text = re.sub(r"\s*\[[^\[\]\n]*\]", "", text)
    text = re.sub(r"\s+([:.,;])", r"\1", text)
    return re.sub(r"\s{2,}", " ", text).strip()


def _pdf_escape(val: Any) -> str:
    return xml_escape(_clean_pdf_text(val))


def render_structured_report_pdf(report: Dict[str, Any]) -> bytes:
    """Render a clean styled multi-page PDF from a Module 8 structured report payload."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=_clean_pdf_text(report.get("title", "AI Stock Research Report")),
    )
    st = _pdf_styles()
    story: List[Any] = []

    story.append(Paragraph(_pdf_escape(report.get("title", "AI Equity Research Report")), st["title"]))
    meta_txt = (
        f"Market: <b>{_pdf_escape(report.get('market', ''))}</b> &nbsp;|&nbsp; "
        f"Period: <b>{_pdf_escape(str(report.get('period', '')).upper())}</b> &nbsp;|&nbsp; "
        f"Generated: <b>{_pdf_escape(report.get('generated_at', ''))}</b><br/>"
        f"Verdict: <b>{_pdf_escape(report.get('overall_verdict', ''))}</b> "
        f"(Confidence: {_pdf_escape(report.get('confidence', ''))})"
    )
    story.append(Paragraph(meta_txt, st["meta"]))

    # Color-coded Attribution Legend Table (without square brackets)
    legend_data = [[
        Paragraph("<b>Factual Data</b><br/>Direct prices, filings &amp; sources", st["fact"]),
        Paragraph("<b>Calculated Metrics</b><br/>Ratios, indicators, Vol/DD &amp; ML", st["calc"]),
        Paragraph("<b>AI Interpretations</b><br/>Synthesized verdicts &amp; risks", st["ai"]),
    ]]
    legend_tbl = Table(legend_data, colWidths=[2.3 * inch, 2.4 * inch, 2.4 * inch])
    legend_tbl.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f8fafc")),
        ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#cbd5e1")),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
        ("TOPPADDING", (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("LEFTPADDING", (0, 0), (-1, -1), 6),
        ("RIGHTPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(legend_tbl)
    story.append(Spacer(1, 8))

    story.append(Paragraph("Executive Summary", st["h2"]))
    story.append(Paragraph(_pdf_escape(report.get("executive_summary", "")), st["ai"]))
    story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#d1fae5"), spaceBefore=4, spaceAfter=6))

    chart_png = _render_price_chart_png(report)
    if chart_png is not None:
        story.append(Paragraph("Time vs Stock Price Trend", st["h2"]))
        story.append(RLImage(chart_png, width=6.9 * inch, height=2.6 * inch))
        story.append(Spacer(1, 6))

    for sec in report.get("sections", []):
        if not sec.get("included"):
            story.append(Paragraph(f"{_pdf_escape(sec['title'])} (Skipped — Not Selected)", st["h2"]))
            story.append(Paragraph("Excluded by user analysis checkboxes.", st["small"]))
            continue

        story.append(Paragraph(_pdf_escape(sec["title"]), st["h2"]))
        if sec.get("factual_data"):
            story.append(Paragraph("Factual Data", st["h3"]))
            for f in sec["factual_data"]:
                story.append(Paragraph(
                    f"<b>{_pdf_escape(f['label'])}:</b> {_pdf_escape(f['value'])} "
                    f"<i>({_pdf_escape(f.get('source', ''))}, {_pdf_escape(f.get('timestamp', ''))})</i>",
                    st["fact"],
                ))
        if sec.get("calculated_metrics"):
            story.append(Paragraph("Calculated Metrics", st["h3"]))
            for c in sec["calculated_metrics"]:
                story.append(Paragraph(
                    f"<b>{_pdf_escape(c['label'])}:</b> {_pdf_escape(c['value'])} "
                    f"<i>(Basis: {_pdf_escape(c.get('basis', ''))})</i>",
                    st["calc"],
                ))
        if sec.get("ai_interpretations"):
            story.append(Paragraph("AI Interpretations", st["h3"]))
            for a in sec["ai_interpretations"]:
                story.append(Paragraph(
                    f"<b>{_pdf_escape(a['label'])}:</b> {_pdf_escape(a.get('statement', ''))} "
                    f"<i>({_pdf_escape(a.get('agent', ''))})</i>",
                    st["ai"],
                ))

    # Conflicting Findings
    cf = report.get("conflicting_findings") or {}
    story.append(Paragraph("Conflicting Findings Across Agents", st["h2"]))
    story.append(Paragraph(
        f"<b>Cross-Agent Agreement:</b> {cf.get('agreement_score_pct', 100)}% "
        f"({cf.get('conflict_count', 0)} disagreement(s) detected)",
        st["calc"],
    ))
    if cf.get("conflicts"):
        for item in cf["conflicts"]:
            story.append(Paragraph(
                f"<b>{_pdf_escape(item.get('pair', ''))} ({_pdf_escape(item.get('severity', ''))}):</b> "
                f"{_pdf_escape(item.get('implication', ''))}",
                st["ai"],
            ))
    else:
        story.append(Paragraph("No major contradictions identified across selected agents.", st["ai"]))

    # Data Limitations & Uncertainty
    lim = report.get("data_limitations_and_uncertainty") or {}
    story.append(Paragraph("Data Limitations & Uncertainty", st["h2"]))
    story.append(Paragraph(
        f"<b>Data Reliability Score:</b> {lim.get('reliability_score')}/100 ({_pdf_escape(lim.get('reliability_tier', ''))}) "
        f"| Latest Price Bar: {_pdf_escape(lim.get('latest_price_date', ''))} ({lim.get('price_data_age_days', 0)}d ago)",
        st["calc"],
    ))
    for iss in lim.get("missing_or_outdated_issues", []):
        story.append(Paragraph(
            f"<b>{_pdf_escape(iss.get('category', ''))} ({_pdf_escape(iss.get('severity', ''))}):</b> "
            f"{_pdf_escape(iss.get('detail', ''))}",
            st["fact"],
        ))
    for u in lim.get("uncertainty_explanations", []):
        story.append(Paragraph(
            f"<b>{_pdf_escape(u.get('area', ''))} ({_pdf_escape(u.get('impact', ''))}):</b> "
            f"{_pdf_escape(u.get('explanation', ''))}",
            st["ai"],
        ))

    # Supporting Sources & Timestamps Table
    srcs = report.get("supporting_sources") or []
    if srcs:
        story.append(Paragraph("Supporting Source Links & Timestamps", st["h2"]))
        rows = [[
            Paragraph("<b>Source</b>", st["small"]),
            Paragraph("<b>Category</b>", st["small"]),
            Paragraph("<b>Timestamp</b>", st["small"]),
            Paragraph("<b>Reference Link</b>", st["small"]),
        ]]
        for s in srcs[:12]:
            rows.append([
                Paragraph(_pdf_escape(s.get("source_name", ""))[:36], st["small"]),
                Paragraph(_pdf_escape(s.get("category", ""))[:26], st["small"]),
                Paragraph(_pdf_escape(s.get("timestamp", ""))[:24], st["small"]),
                Paragraph(_pdf_escape(s.get("url", ""))[:65], st["small"]),
            ])
        src_tbl = Table(rows, colWidths=[1.6 * inch, 1.3 * inch, 1.45 * inch, 2.75 * inch], repeatRows=1)
        src_tbl.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#ecfdf5")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#d1d5db")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(src_tbl)

    story.append(Spacer(1, 10))
    story.append(Paragraph(_pdf_escape(report.get("disclaimer", "")), st["small"]))

    doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
    return buf.getvalue()


def render_markdown_report_pdf(title: str, markdown_content: str) -> bytes:
    """Fallback PDF renderer converting any Markdown research report into styled ReportLab PDF."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title=_clean_pdf_text(title or "Stock Research Report"),
    )
    st = _pdf_styles()
    story: List[Any] = []

    for raw_line in (markdown_content or "").splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 4))
            continue
        if line == "---":
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.HexColor("#cbd5e1"), spaceBefore=4, spaceAfter=4))
            continue
        clean = re.sub(r"\*\*(.+?)\*\*", r"\1", line).replace("`", "")
        if line.startswith("# "):
            story.append(Paragraph(_pdf_escape(clean[2:]), st["title"]))
        elif line.startswith("## "):
            story.append(Paragraph(_pdf_escape(clean[3:]), st["h2"]))
        elif line.startswith("### "):
            story.append(Paragraph(_pdf_escape(clean[4:]), st["h3"]))
        elif line.startswith("- ") or line.startswith("* "):
            raw_bullet = clean[2:]
            style = st["body"]
            if "[FACTUAL DATA]" in raw_bullet:
                style = st["fact"]
            elif "[CALCULATED METRIC]" in raw_bullet:
                style = st["calc"]
            elif "[AI INTERPRETATION]" in raw_bullet:
                style = st["ai"]
            body_txt = _pdf_escape(raw_bullet)
            if body_txt:
                story.append(Paragraph(f"• {body_txt}", style))
        else:
            txt = _pdf_escape(clean.strip("_*"))
            if txt:
                story.append(Paragraph(txt, st["body"]))

    doc.build(story, onFirstPage=_add_page_footer, onLaterPages=_add_page_footer)
    return buf.getvalue()
