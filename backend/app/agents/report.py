"""Combines all specialized agents into one structured equity research report (Module 8).

Clearly separates:
- [FACTUAL DATA]: raw market prices, company profile metadata, filings, dated headlines & URLs
- [CALCULATED METRICS]: financial ratios, technical indicators, volatility, drawdown, VaR/CVaR
- [AI-GENERATED INTERPRETATION]: agent stances, event investor impact, scenarios & conflict analysis
"""
from __future__ import annotations

from datetime import date, datetime, timezone
import re
from typing import Any
from urllib.parse import urlparse

import pandas as pd

from ..data.prices import PriceData
from ..stocks import PERIOD_DAYS
from .base import AgentResult

STALE_DAYS = 10  # prices older than this (calendar days) trigger the stale-data banner

# Relative importance of each agent; renormalised over the agents that actually ran.
WEIGHTS = {"Technical": 0.30, "Sentiment": 0.25, "Fundamentals": 0.30, "Risk": 0.15}

DISCLAIMER = (
    "This report is generated automatically from third-party historical market and financial data "
    "using fixed analytical rules and statistical models. External data may be delayed, incomplete, "
    "or contain provider discrepancies and cannot be guaranteed 100% accurate. "
    "It is for education and research only and is not financial advice."
)


def combine(results: list[AgentResult]) -> tuple[float | None, str]:
    """Weighted average of the available scores, plus a confidence label."""
    ran = [r for r in results if r.available]
    if not ran:
        return None, "None"
    total = sum(WEIGHTS[r.name] for r in ran)
    overall = sum(WEIGHTS[r.name] * r.score for r in ran) / total
    spread = max(r.score for r in ran) - min(r.score for r in ran)
    if len(ran) >= 4 and spread < 0.6:
        confidence = "High"
    elif len(ran) < 3 or spread > 1.0:
        confidence = "Low"
    else:
        confidence = "Medium"
    return overall, confidence


def verdict(overall: float) -> str:
    if overall > 0.2:
        return "Leaning positive"
    if overall < -0.2:
        return "Leaning negative"
    return "Mixed / neutral"


def _fmt_money(x: float | int | None, sym: str = "$") -> str:
    if x is None:
        return "N/A"
    v = float(x)
    for unit, size in (("T", 1e12), ("B", 1e9), ("M", 1e6)):
        if abs(v) >= size:
            return f"{sym}{v / size:,.2f}{unit}"
    return f"{sym}{v:,.0f}"


def _currency_symbol(market: str, profile: dict[str, Any] | None = None) -> str:
    cur = (profile or {}).get("currency")
    if cur == "INR" or market in ("NSE", "BSE"):
        return "INR "
    return "$"


def build_report(
    task,
    prices: PriceData,
    results: list[AgentResult],
    *,
    profile: dict[str, Any] | None = None,
    profile_meta: dict[str, Any] | None = None,
    conflicts: list[dict[str, Any]] | None = None,
    data_gaps: list[dict[str, Any]] | None = None,
) -> str:
    days = PERIOD_DAYS.get(task.analysis_period, "?")
    overall, confidence = combine(results)
    ran = [r for r in results if r.available]
    by_name = {r.name: r for r in results}
    sym = _currency_symbol(task.market, profile)
    generated_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    # A view built on old prices must not read like a current one.
    age = (pd.Timestamp.today().normalize() - prices.last_date).days
    stale = age > STALE_DAYS
    if stale:
        confidence = "Low"

    lines: list[str] = [
        f"# RESEARCH REPORT: {task.company_name} ({task.ticker})",
        "",
        f"- **Market:** {task.market}   |   **Analysis period:** {task.analysis_period} (~{days} days)   |   **Generated:** {date.today():%Y-%m-%d} ({generated_utc})",
        f"- **Price Data Window:** {prices.symbol} · {len(prices.frame)} sessions · latest price date `{prices.last_date:%Y-%m-%d}` (retrieved `{prices.retrieved_at}`)",
        "",
        "> **Information Classification Legend:** `[FACTUAL DATA]` = verified external quotes, filings, dates & source URLs · "
        "`[CALCULATED METRICS]` = formulas, ratios, indicators & volatility stats · "
        "`[AI-GENERATED INTERPRETATION]` = automated agent stances, investor-impact takeaways & scenario narratives.",
    ]

    if stale:
        lines.extend(
            [
                "",
                f"*** STALE DATA: the newest price is from {prices.last_date:%Y-%m-%d} ({age:,} days ago). This report describes "
                "that date, not today. Connect to the internet for live prices. ***",
            ]
        )

    overall_line = (
        f"## OVERALL VIEW: {verdict(overall)}  (score {overall:+.2f} on a -1 to +1 scale, confidence: {confidence})"
        if overall is not None
        else "## OVERALL VIEW: Unavailable (confidence: None)"
    )
    lines.extend(
        [
            "",
            overall_line,
            f"- `[AI-GENERATED INTERPRETATION]` Based on {len(ran)} of {len(results)} agents. Weights: "
            + ", ".join(f"{k} {int(v * 100)}%" for k, v in WEIGHTS.items())
            + ".",
        ]
    )
    if ran:
        best = max(ran, key=lambda r: r.score)
        worst = min(ran, key=lambda r: r.score)
        if best is not worst:
            lines.append(
                f"- `[AI-GENERATED INTERPRETATION]` Strongest signal: **{best.name}** ({best.score:+.2f}). Weakest: **{worst.name}** ({worst.score:+.2f})."
            )

    # ------------------------------------------------------------------
    # 1. Company Overview
    # ------------------------------------------------------------------
    lines.extend(["", "## COMPANY OVERVIEW", "### [FACTUAL DATA] Company Profile & Listing Metadata"])
    lines.append(f"- **Company Name:** {(profile or {}).get('name') or task.company_name}")
    lines.append(f"- **Ticker / Exchange Listing:** {task.ticker} ({task.market} · {prices.symbol})")
    if profile:
        if profile.get("sector") or profile.get("industry"):
            lines.append(f"- **Sector / Industry:** {profile.get('sector') or 'N/A'} / {profile.get('industry') or 'N/A'}")
        if profile.get("country") or profile.get("exchange"):
            lines.append(f"- **Headquarters / Exchange:** {profile.get('country') or 'N/A'} · {profile.get('exchange') or task.market}")
        if profile.get("market_cap") is not None or profile.get("employees") is not None:
            emp = f"{int(profile['employees']):,}" if profile.get("employees") else "N/A"
            lines.append(f"- **Market Capitalisation:** {_fmt_money(profile.get('market_cap'), sym)} · **Employees:** {emp}")
        if profile.get("website"):
            lines.append(f"- **Website:** {profile['website']}")
        if profile.get("summary"):
            lines.append(f"- **Business Description:** {str(profile['summary'])[:500]}")
    else:
        lines.append("- *Detailed profile metadata (sector, industry, description) was unavailable during this run.*")

    # ------------------------------------------------------------------
    # 2. Fundamental Analysis
    # ------------------------------------------------------------------
    fund_r = by_name.get("Fundamentals")
    if fund_r:
        score_tag = f" ({fund_r.score:+.2f})" if fund_r.available else ""
        lines.extend(["", f"## FUNDAMENTALS AGENT: {fund_r.label}{score_tag}"])
        if not fund_r.available:
            for w in fund_r.warnings:
                lines.append(f"  ! {w}")
        else:
            fa = (fund_r.metrics or {}).get("analysis") or {}
            lines.append("### [FACTUAL DATA] Reported Financial Facts")
            if fa.get("as_of"):
                lines.append(f"- **Fiscal Period End:** {fa['as_of']}")
            if fund_r.sources:
                lines.append(f"- **Sources:** {', '.join(fund_r.sources)}")
            for pt in fund_r.points:
                if any(k in pt.lower() for k in ("revenue:", "market cap", "fiscal")):
                    lines.append(f"  - {pt}")

            lines.append("### [CALCULATED METRICS] Financial Ratios & Trends")
            if fa.get("ratios"):
                for ratio in fa["ratios"][:8]:
                    lines.append(f"  - **{ratio.get('name')}:** {ratio.get('formatted')} ({ratio.get('formula')})")
            else:
                for pt in fund_r.points:
                    lines.append(f"  - {pt}")

            lines.append("### [AI-GENERATED INTERPRETATION] Fundamental Stance & Peer Context")
            lines.append(f"  - Overall fundamental assessment: **{fund_r.label}** (score `{fund_r.score:+.2f}`).")
            for pt in fund_r.points:
                if "trend" in pt.lower() or "peer comparison" in pt.lower():
                    lines.append(f"  - {pt}")
            for w in fund_r.warnings:
                lines.append(f"  ! {w}")

    # ------------------------------------------------------------------
    # 3. Technical Analysis
    # ------------------------------------------------------------------
    tech_r = by_name.get("Technical")
    if tech_r:
        score_tag = f" ({tech_r.score:+.2f})" if tech_r.available else ""
        lines.extend(["", f"## TECHNICAL AGENT: {tech_r.label}{score_tag}"])
        if not tech_r.available:
            for w in tech_r.warnings:
                lines.append(f"  ! {w}")
        else:
            ta = (tech_r.metrics or {}).get("analysis") or {}
            ind = ta.get("indicators") or tech_r.metrics or {}
            tm = ta.get("trend_metrics") or {}
            lines.append("### [FACTUAL DATA] Price Window Observations")
            lines.append(
                f"  - Latest close ({prices.last_date:%Y-%m-%d}): `{sym}{float(prices.frame['close'].iloc[-1]):,.2f}`"
                + (
                    f" | Window return: `{(tm['period_return'] * 100):+.2f}%`"
                    if tm.get("period_return") is not None
                    else ""
                )
            )
            lines.append("### [CALCULATED METRICS] Technical Indicators & Statistical Models")
            sma_parts = [
                f"SMA20={ind['sma20']:.2f}" if ind.get("sma20") is not None else None,
                f"SMA50={ind['sma50']:.2f}" if ind.get("sma50") is not None else None,
                f"SMA200={ind['sma200']:.2f}" if ind.get("sma200") is not None else None,
                f"RSI14={ind['rsi14']:.1f}" if ind.get("rsi14") is not None else None,
                f"MACD={ind['macd']:.2f}" if ind.get("macd") is not None else None,
            ]
            clean_sma = [p for p in sma_parts if p]
            if clean_sma:
                lines.append(f"  - Indicators: {', '.join(clean_sma)}")
            if ta.get("ml_probabilities"):
                mp = ta["ml_probabilities"]
                lines.append(
                    f"  - ML Regime Probabilities ({mp.get('horizon_days', 20)}D): Upward {(mp['upward'] * 100):.1f}%, Mixed {(mp['mixed'] * 100):.1f}%, Downward {(mp['downward'] * 100):.1f}%"
                )
            if ta.get("ml_trajectory"):
                mt = ta["ml_trajectory"]
                lines.append(
                    f"  - Projected {mt.get('horizon_days', 20)}D Trajectory: `{sym}{mt['projected_end_close']:.2f}` ({mt['projected_return'] * 100:+.2f}% statistical extrapolation)"
                )

            lines.append("### [AI-GENERATED INTERPRETATION] Trend Signal & Condition Rules")
            for pt in tech_r.points:
                lines.append(f"  - {pt}")
            for w in tech_r.warnings:
                lines.append(f"  ! {w}")

    # ------------------------------------------------------------------
    # 4. News & Sentiment Summary
    # ------------------------------------------------------------------
    sent_r = by_name.get("Sentiment")
    if sent_r:
        score_tag = f" ({sent_r.score:+.2f})" if sent_r.available else ""
        lines.extend(["", f"## SENTIMENT AGENT: {sent_r.label}{score_tag}"])
        if not sent_r.available:
            for w in sent_r.warnings:
                lines.append(f"  ! {w}")
        else:
            sa = (sent_r.metrics or {}).get("analysis") or {}
            counts = sa.get("counts") or {}
            dr = sa.get("date_range") or {}
            lines.append("### [FACTUAL DATA] News & Official Announcements Coverage")
            if counts:
                lines.append(
                    f"  - Analysed {counts.get('total', 0)} articles ({dr.get('start', '—')} to {dr.get('end', '—')}): "
                    f"{counts.get('positive', 0)} positive, {counts.get('neutral', 0)} neutral, {counts.get('negative', 0)} negative."
                )
            articles = sa.get("articles") or []
            for art in articles[:5]:
                url_part = f" — [Source]({art['url']})" if art.get("url") else ""
                lines.append(f"  - `{art.get('date', '')}` ({art.get('publisher', 'News')}): {art.get('title', '')}{url_part}")

            lines.append("### [CALCULATED METRICS] Sentiment Score")
            lines.append(
                f"  - Net sentiment score: `{sent_r.score:+.2f}` (method: {sa.get('scoring_method', 'classifier')})"
            )

            lines.append("### [AI-GENERATED INTERPRETATION] Corporate Events & Investor Impact")
            events = sa.get("corporate_events") or []
            if events:
                for ev in events[:4]:
                    lines.append(
                        f"  - **[{ev.get('category_label', 'Event')}] {ev.get('title', '')}** ({ev.get('sentiment', 'neutral')}): {ev.get('investor_impact', '')}"
                    )
            else:
                for pt in sent_r.points:
                    lines.append(f"  - {pt}")
            for w in sent_r.warnings:
                lines.append(f"  ! {w}")

    # ------------------------------------------------------------------
    # 5. Risk Assessment
    # ------------------------------------------------------------------
    risk_r = by_name.get("Risk")
    if risk_r:
        score_tag = f" ({risk_r.score:+.2f})" if risk_r.available else ""
        lines.extend(["", f"## RISK AGENT: {risk_r.label}{score_tag}"])
        if not risk_r.available:
            for w in risk_r.warnings:
                lines.append(f"  ! {w}")
        else:
            rm = risk_r.metrics or {}
            ra = rm.get("analysis") or {}
            lines.append("### [CALCULATED METRICS] Volatility, Drawdown, VaR & Beta")
            lines.append(
                f"  - Annualised Vol: `{(rm.get('annual_volatility', 0) * 100):.1f}%` (20D: `{(rm.get('rolling_20d_volatility', 0) * 100):.1f}%`, 60D: `{(rm.get('rolling_60d_volatility', 0) * 100):.1f}%`) | "
                f"Max Drawdown: `{(rm.get('max_drawdown', 0) * 100):.1f}%` ({rm.get('drawdown_peak_date', '—')} -> {rm.get('drawdown_trough_date', '—')})"
            )
            lines.append(
                f"  - 1D 95% VaR: `-{(rm.get('var95_1d', 0) * 100):.2f}%` | 95% CVaR: `-{(rm.get('cvar95_1d', 0) * 100):.2f}%` | "
                f"Downside Dev: `{(rm.get('downside_deviation', 0) * 100):.2f}%`"
                + (f" | Beta: `{rm['beta']:.2f}`" if rm.get("beta") is not None else "")
            )
            for pt in risk_r.points:
                lines.append(f"  - {pt}")

            lines.append("### [AI-GENERATED INTERPRETATION] Financial/Sector Risks & Scenarios")
            for fr in (ra.get("financial_sector_risks") or [])[:5]:
                lines.append(f"  - **[{str(fr.get('severity', '')).upper()}] {fr.get('title')}:** {fr.get('detail')}")
            for sc in ra.get("scenarios") or []:
                lines.append(
                    f"  - **{sc.get('name')} ({sc.get('horizon_days')}D):** {sc.get('expected_return_low', 0) * 100:+.1f}% to {sc.get('expected_return_high', 0) * 100:+.1f}% — {sc.get('summary')}"
                )
            for w in risk_r.warnings:
                lines.append(f"  ! {w}")

    # ------------------------------------------------------------------
    # 6. Conflicting Findings
    # ------------------------------------------------------------------
    all_conflicts: list[tuple[str, str, str]] = []
    for c in conflicts or []:
        all_conflicts.append((", ".join(c.get("agents") or ["Agents"]), str(c.get("title", "Conflict")), str(c.get("detail", ""))))
    if not all_conflicts and risk_r and risk_r.available:
        for c in ((risk_r.metrics or {}).get("analysis") or {}).get("cross_agent_conflicts") or []:
            all_conflicts.append((", ".join(c.get("agents") or ["Risk"]), str(c.get("title", "Conflict")), str(c.get("detail", ""))))
    if sent_r and sent_r.available:
        for mc in ((sent_r.metrics or {}).get("analysis") or {}).get("conflicts_and_uncertainties") or []:
            all_conflicts.append(("Sentiment", str(mc.get("title", "Media Conflict")), str(mc.get("detail", ""))))

    lines.extend(["", "## CONFLICTING FINDINGS"])
    if all_conflicts:
        for scope, title, detail in all_conflicts:
            lines.append(f"- `[AI-GENERATED INTERPRETATION]` **[{scope}] {title}:** {detail}")
    else:
        lines.append("- `[AI-GENERATED INTERPRETATION]` No major cross-agent or media contradictions detected.")

    # ------------------------------------------------------------------
    # 7. Supporting Source Links & Timestamps (keeps DATA SOURCES header)
    # ------------------------------------------------------------------
    lines.extend(["", "## DATA SOURCES & SUPPORTING TIMESTAMPS"])
    lines.append(
        f"- `[FACTUAL DATA]` **Price History ({prices.symbol}):** {prices.source} · retrieved `{prices.retrieved_at}` · "
        f"{'cached' if prices.from_cache else 'live/fresh'} · latest bar `{prices.last_date:%Y-%m-%d}`"
    )
    if profile_meta:
        lines.append(
            f"- `[FACTUAL DATA]` **Company Profile:** {profile_meta.get('source', 'Profile feed')} · retrieved `{profile_meta.get('retrieved_at', 'N/A')}`"
        )
    sources_seen: set[str] = set()
    for r in results:
        for s in r.sources:
            if s not in sources_seen:
                sources_seen.add(s)
                lines.append(f"- `[FACTUAL DATA]` **{r.name} Source:** {s}")
    if sent_r and sent_r.available:
        sa = (sent_r.metrics or {}).get("analysis") or {}
        urls_seen: set[str] = set()
        for art in sa.get("articles") or []:
            url = art.get("url")
            if url and url not in urls_seen:
                urls_seen.add(url)
                lines.append(
                    f"- `[FACTUAL DATA]` **Supporting Link ({art.get('date', '')} · {art.get('publisher', '')}):** [{art.get('title', 'Link')}]({url})"
                )
            if len(urls_seen) >= 8:
                break

    # ------------------------------------------------------------------
    # 8. Data Limitations & Uncertainty
    # ------------------------------------------------------------------
    lines.extend(["", "## DATA LIMITATIONS & UNCERTAINTY"])
    if risk_r and risk_r.available:
        ra = (risk_r.metrics or {}).get("analysis") or {}
        rel = ra.get("reliability")
        if rel:
            lines.append(
                f"- `[AI-GENERATED INTERPRETATION]` **Overall Research Reliability ({rel.get('grade')} · {rel.get('score', 0):.2f}):** {rel.get('summary')}"
            )
        gaps = data_gaps if data_gaps is not None else (ra.get("data_gaps") or [])
        for g in gaps:
            lines.append(f"- `[FACTUAL DATA]` **[{str(g.get('area', '')).upper()}] {g.get('title', 'Data Gap')}:** {g.get('detail', '')}")
        for lim in ra.get("limitations") or []:
            lines.append(f"- {lim}")
    if stale:
        lines.append(f"- **Stale Price Warning:** Latest price bar is {age:,} days old ({prices.last_date:%Y-%m-%d}).")
    lines.append(f"- **Disclaimer:** {DISCLAIMER}")

    return "\n".join(lines)


_AGENT_HEADINGS = {
    "Technical": "TECHNICAL AGENT",
    "Fundamentals": "FUNDAMENTALS AGENT",
    "Sentiment": "SENTIMENT AGENT",
    "Risk": "RISK AGENT",
}


def extract_agent_report_markdown(
    report: str,
    agent: str,
    *,
    company_name: str = "",
    ticker: str = "",
    market: str = "",
    analysis_period: str = "",
    agent_output: dict[str, Any] | None = None,
) -> str:
    """Extract a standalone single-agent Markdown report from the full multi-agent report."""
    target_key = _AGENT_HEADINGS.get(agent)
    if not target_key:
        raise ValueError(f"Unsupported agent filter: {agent}")

    raw_lines = (report or "").splitlines()
    # Split Markdown ## sections (also fallback to uppercase AGENT: headings for legacy text reports)
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    cur_head: str | None = None
    cur_body: list[str] = []

    for line in raw_lines:
        s = line.strip()
        is_md_h2 = s.startswith("## ")
        is_legacy_h = not is_md_h2 and any(
            s.startswith(f"{h}:") for h in (*_AGENT_HEADINGS.values(), "OVERALL VIEW")
        )
        if is_md_h2 or is_legacy_h:
            if cur_head is not None:
                sections.append((cur_head, cur_body))
            cur_head = s[3:].strip() if is_md_h2 else s
            cur_body = []
        else:
            if cur_head is None:
                preamble.append(line)
            else:
                cur_body.append(line)
    if cur_head is not None:
        sections.append((cur_head, cur_body))

    title_label = f"{company_name} ({ticker})" if company_name and ticker else (ticker or "Stock")
    out: list[str] = [
        f"# {title_label} — {agent} Agent Research Report",
        "",
        f"- **Market:** {market or '—'} | **Analysis Period:** {analysis_period or '—'} | **Report Scope:** `{agent} Agent Only`",
    ]
    for pl in preamble:
        ps = pl.strip()
        if ps.startswith("- **Price Data Window:**") or ps.startswith("Data window:") or ps.startswith("*** STALE DATA"):
            out.append(ps)
        elif ps.startswith("> **Information Classification Legend:**"):
            out.append("")
            out.append(ps)

    matched_sec = next(
        ((h, b) for h, b in sections if h.upper().startswith(target_key)),
        None,
    )
    if matched_sec is not None:
        h, b = matched_sec
        out.extend(["", f"## {h}"])
        out.extend(b)
    elif agent_output:
        score = agent_output.get("score")
        score_txt = f" ({score:+.2f})" if score is not None else ""
        out.extend(["", f"## {target_key}: {agent_output.get('label', 'Summary')}{score_txt}"])
        for pt in agent_output.get("summary_points") or []:
            out.append(f"- {pt}")
        for w in agent_output.get("warnings") or []:
            out.append(f"! {w}")

    if agent == "Risk":
        conf_sec = next(((h, b) for h, b in sections if "CONFLICTING FINDINGS" in h.upper()), None)
        if conf_sec:
            out.extend(["", f"## {conf_sec[0]}"])
            out.extend(conf_sec[1])

    src_sec = next(((h, b) for h, b in sections if "DATA SOURCES" in h.upper()), None)
    if src_sec:
        filtered_src = [
            ln
            for ln in src_sec[1]
            if f"**{agent} Source:**" in ln
            or "**Price History" in ln
            or (agent == "Sentiment" and "**Supporting Link" in ln)
        ]
        if filtered_src:
            out.extend(["", "## DATA SOURCES & SUPPORTING TIMESTAMPS"])
            out.extend(filtered_src)

    out.extend(["", "## DATA LIMITATIONS & UNCERTAINTY", f"- **Disclaimer:** {DISCLAIMER}"])
    return "\n".join(out)


_MD_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_BARE_URL_RE = re.compile(r"https?://[^\s)>\]]+", re.I)


def verify_citations_and_sources(report_text: str, results: list[AgentResult]) -> dict[str, Any]:
    """Validate source links (http/https + valid domain), timestamps, and factual/AI separation."""
    text = report_text or ""
    raw_urls: list[str] = []
    for _, url in _MD_LINK_RE.findall(text):
        raw_urls.append(url.strip())
    for url in _BARE_URL_RE.findall(text):
        if url.strip() not in raw_urls:
            raw_urls.append(url.strip())

    # Also check article URLs from Sentiment metrics if present
    for r in results:
        if r.name == "Sentiment" and r.available:
            sa = (r.metrics or {}).get("analysis") or {}
            for art in sa.get("articles") or []:
                u = (art.get("url") or "").strip()
                if u and u not in raw_urls:
                    raw_urls.append(u)

    valid_urls: list[str] = []
    invalid_urls: list[str] = []
    for url in raw_urls:
        parsed = urlparse(url)
        if parsed.scheme.lower() in {"http", "https"} and bool(parsed.netloc):
            valid_urls.append(url)
        else:
            invalid_urls.append(url)

    factual_count = text.count("[FACTUAL DATA]")
    calculated_count = text.count("[CALCULATED METRICS]")
    ai_count = text.count("[AI-GENERATED INTERPRETATION]")
    has_timestamp = "retrieved `" in text.lower() or "retrieved_at" in text.lower()
    has_sources_section = "## DATA SOURCES" in text.upper()
    declared_sources = sum(len(r.sources or []) for r in results if r.available)

    passed = (
        len(invalid_urls) == 0
        and has_sources_section
        and has_timestamp
        and factual_count >= 1
        and calculated_count >= 1
        and ai_count >= 1
        and declared_sources >= 1
    )
    return {
        "passed": passed,
        "total_urls": len(raw_urls),
        "valid_urls": len(valid_urls),
        "invalid_urls": invalid_urls,
        "declared_sources": declared_sources,
        "has_timestamp": has_timestamp,
        "has_sources_section": has_sources_section,
        "factual_tags": factual_count,
        "calculated_tags": calculated_count,
        "ai_tags": ai_count,
    }
