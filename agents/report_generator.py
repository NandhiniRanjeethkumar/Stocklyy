from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)
from reportlab.platypus.flowables import Flowable

OPTIONAL_SECTIONS = (
    "company_overview",
    "technical",
    "fundamental",
    "news",
    "risk",
    "conflicts",
    "supervisor_gb",
    "execution_audit",
    "raw_payloads",
)
LOCKED_SECTIONS = (
    "sources_and_timestamps",
    "limitations_and_uncertainty",
)

DEFAULT_AGENT_SOURCES: dict[str, str] = {
    "company_overview": "Issuer Profile Registry + NSE/Exchange Metadata",
    "technical": "Yahoo Finance Live OHLCV (yfinance) + Indicator Pipeline",
    "fundamental": "Yahoo Finance Financial Statements (yfinance)",
    "news": "Aggregated Equities News & Headline Feed (Timestamped)",
    "risk": "Return Distribution, Drawdown & Volatility Engine",
    "supervisor_gb": "nse_gb_clf_model.joblib + Feature/Scaler Artifacts",
}

COMPANY_PROFILES: dict[str, dict[str, str]] = {
    "TCS": {
        "name": "Tata Consultancy Services Ltd.",
        "sector": "IT Services & Consulting",
        "hq": "Mumbai, Maharashtra, India",
        "indices": "NIFTY 50, BSE SENSEX",
        "summary": (
            "Global IT services, consulting, and enterprise solutions provider operating across "
            "BFSI, retail, manufacturing, life sciences, and communications."
        ),
    },
    "INFY": {
        "name": "Infosys Ltd.",
        "sector": "IT Services & Digital Transformation",
        "hq": "Bengaluru, Karnataka, India",
        "indices": "NIFTY 50, BSE SENSEX",
        "summary": (
            "Digital services and consulting firm focused on cloud platforms, AI modernization, "
            "and enterprise operations."
        ),
    },
    "RELIANCE": {
        "name": "Reliance Industries Ltd.",
        "sector": "Energy, Petrochemicals, Retail & Telecom",
        "hq": "Mumbai, Maharashtra, India",
        "indices": "NIFTY 50, BSE SENSEX",
        "summary": (
            "Diversified Indian conglomerate spanning O2C, Jio digital services, omnichannel retail, "
            "and new-energy manufacturing."
        ),
    },
}


def _make_canvas_cls(ticker: str, market: str, generated_at: str):
    from reportlab.pdfgen import canvas

    class ReportCanvas(canvas.Canvas):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            self._saved_page_states: list[dict[str, Any]] = []

        def showPage(self) -> None:
            self._saved_page_states.append(dict(self.__dict__))
            self._startPage()

        def save(self) -> None:
            num_pages = len(self._saved_page_states)
            for state in self._saved_page_states:
                self.__dict__.update(state)
                self._draw_header_footer(num_pages)
                super().showPage()
            super().save()

        def _draw_header_footer(self, page_count: int) -> None:
            page_num = self._pageNumber
            width, height = A4
            margin = 34

            self.saveState()
            self.setStrokeColor(colors.HexColor("#cbd5e1"))
            self.setLineWidth(0.6)
            self.line(margin, height - 28, width - margin, height - 28)
            self.setFont("Helvetica-Bold", 8)
            self.setFillColor(colors.HexColor("#334155"))
            self.drawString(margin, height - 22, f"EQUITY RESEARCH REPORT — {ticker} ({market})")
            self.setFont("Helvetica", 8)
            self.setFillColor(colors.HexColor("#64748b"))
            self.drawRightString(width - margin, height - 22, "Gradient Boost Supervisor Synthesis")

            self.line(margin, 28, width - margin, 28)
            self.setFont("Helvetica", 8)
            self.setFillColor(colors.HexColor("#64748b"))
            self.drawString(margin, 16, f"Generated UTC: {generated_at[:19]}Z")
            self.drawRightString(width - margin, 16, f"Page {page_num} of {page_count}")
            self.restoreState()

    return ReportCanvas


def _escape(text: Any) -> str:
    s = str(text if text is not None else "")
    return (
        s.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _human_label(key: str) -> str:
    return str(key).replace("_", " ").replace("-", " ").strip().title()


def _humanize_gb_label(raw_label: Any) -> str:
    s = str(raw_label if raw_label is not None else "").strip().lower()
    if s in {"1", "1.0", "up", "upward", "bullish", "buy", "positive"}:
        return "Bullish / Upward"
    if s in {"0", "0.0", "down", "downward", "bearish", "sell", "negative"}:
        return "Bearish / Downward"
    if not s or s == "none":
        return "Unavailable"
    return str(raw_label).strip().title()


def _format_scalar(val: Any) -> str:
    if val is None:
        return "—"
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        return f"{val:,.4f}".rstrip("0").rstrip(".")
    if isinstance(val, int):
        return f"{val:,}"
    return str(val)


def _extract_article_url(item: dict[str, Any]) -> str:
    for key in ("url", "link", "source_url", "article_url", "href"):
        val = item.get(key)
        if isinstance(val, str) and val.strip().startswith(("http://", "https://")):
            return val.strip()
    return ""


def _flatten_dict(obj: dict[str, Any], prefix: str = "") -> list[tuple[str, str]]:
    rows: list[tuple[str, str]] = []
    for k, v in obj.items():
        label = f"{prefix} · {_human_label(k)}" if prefix else _human_label(k)
        if isinstance(v, dict):
            rows.extend(_flatten_dict(v, label))
        elif isinstance(v, list):
            if not v:
                rows.append((label, "None"))
            elif all(not isinstance(x, (dict, list)) for x in v):
                rows.append((label, ", ".join(_format_scalar(x) for x in v)))
            else:
                rows.append((label, f"{len(v)} structured records (see periodic table below)"))
        else:
            rows.append((label, _format_scalar(v)))
    return rows


def _resolve_source(agent: str, payload: dict[str, Any], ticker: str, market: str) -> str:
    explicit = (
        payload.get("source")
        or payload.get("data_source")
        or payload.get("source_name")
        or payload.get("provider")
        or payload.get("dataset")
    )
    stamp = payload.get("as_of_date") or payload.get("timestamp") or payload.get("fetched_at")
    base = explicit or DEFAULT_AGENT_SOURCES.get(
        agent, "Supervisor Orchestrator Internal Store"
    ).replace("<TICKER>", ticker)
    return f"{base} ({market}) · as of {stamp}" if stamp else f"{base} ({market})"


def normalize_selected_sections(sections: list[str] | None) -> list[str]:
    if sections is None:
        chosen = [s for s in OPTIONAL_SECTIONS if s != "raw_payloads"]
    else:
        requested = set(sections)
        chosen = [s for s in OPTIONAL_SECTIONS if s in requested]
    return chosen + list(LOCKED_SECTIONS)


def _extract_report_stance(report: dict[str, Any] | None) -> str | None:
    if not isinstance(report, dict):
        return None
    for key in ("stance", "rating", "signal", "verdict", "recommendation"):
        val = report.get(key)
        if val:
            return str(val).strip().upper()
    gb = report.get("supervisor_prediction")
    if isinstance(gb, dict) and gb.get("prediction") is not None:
        return _humanize_gb_label(gb["prediction"]).upper()
    return None


def detect_report_conflicts(
    supervisor_result: dict[str, Any],
    prior_reports: list[dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    conflicts: list[dict[str, Any]] = []
    current_gb = supervisor_result.get("supervisor_prediction")
    current_stance = (
        _humanize_gb_label(current_gb.get("prediction")).upper()
        if isinstance(current_gb, dict) and current_gb.get("prediction") is not None
        else None
    )

    for idx, prior in enumerate(prior_reports or []):
        if not isinstance(prior, dict):
            continue
        prior_id = prior.get("report_id") or prior.get("id") or f"prior_report_{idx + 1}"
        prior_stance = _extract_report_stance(prior)
        if current_stance and prior_stance and current_stance != prior_stance:
            conflicts.append(
                {
                    "reports": ["current_report", str(prior_id)],
                    "severity": "medium",
                    "summary": (
                        f"Report stance shifted from {prior_stance} ({prior_id}) "
                        f"to {current_stance} (current_report)."
                    ),
                }
            )

        prior_ready = prior.get("report_ready")
        curr_ready = bool(supervisor_result.get("report_ready"))
        if isinstance(prior_ready, bool) and prior_ready != curr_ready:
            conflicts.append(
                {
                    "reports": ["current_report", str(prior_id)],
                    "severity": "low",
                    "summary": (
                        f"Report readiness changed from {prior_ready} ({prior_id}) "
                        f"to {curr_ready} (current_report)."
                    ),
                }
            )

    return conflicts


def _build_company_overview(
    ticker: str,
    market: str,
    supervisor_result: dict[str, Any],
    outputs: dict[str, Any],
) -> dict[str, Any]:
    raw = supervisor_result.get("company_overview")
    if not isinstance(raw, dict):
        raw = outputs.get("company_overview") if isinstance(outputs.get("company_overview"), dict) else {}
    preset = COMPANY_PROFILES.get(ticker, {})
    overview = {
        "name": raw.get("name") or preset.get("name") or f"{ticker} Equity Issuer",
        "sector": raw.get("sector") or preset.get("sector") or "Listed Equity / Multi-Sector",
        "hq": raw.get("hq") or preset.get("hq") or f"{market} Listed Jurisdiction",
        "indices": raw.get("indices") or preset.get("indices") or market,
        "summary": raw.get("summary")
        or preset.get("summary")
        or f"Equity overview for {ticker} on {market}.",
    }
    overview["source"] = raw.get("source") or _resolve_source("company_overview", raw, ticker, market)
    return overview


def synthesize_gb_narrative(
    ticker: str,
    market: str,
    supervisor_result: dict[str, Any],
    company_overview: dict[str, Any],
) -> dict[str, Any]:
    outputs = supervisor_result.get("outputs") if isinstance(supervisor_result.get("outputs"), dict) else {}
    pred = supervisor_result.get("supervisor_prediction")
    pred = pred if isinstance(pred, dict) else {}
    conflicts = supervisor_result.get("conflicts") or []
    report_conflicts = supervisor_result.get("report_conflicts") or []

    tech = outputs.get("technical") if isinstance(outputs.get("technical"), dict) else {}
    fund = outputs.get("fundamental") if isinstance(outputs.get("fundamental"), dict) else {}
    news = outputs.get("news") if isinstance(outputs.get("news"), dict) else {}
    risk = outputs.get("risk") if isinstance(outputs.get("risk"), dict) else {}

    raw_label = pred.get("prediction") if pred.get("prediction") is not None else pred.get("label")
    label = _humanize_gb_label(raw_label)
    conf = pred.get("confidence")
    conf_text = f"{float(conf) * 100:.1f}%" if isinstance(conf, (int, float)) else "N/A"

    trend = tech.get("trend_signal") or tech.get("signal") or "mixed momentum"
    latest_close = _format_scalar(tech.get("latest_close"))
    news_sent = news.get("overall_sentiment") or news.get("sentiment") or "Neutral"
    news_prob = news.get("gb_upward_probability_pct")
    news_prob_text = f"{_format_scalar(news_prob)}%" if news_prob is not None else "N/A"
    articles = news.get("articles") if isinstance(news.get("articles"), list) else []
    risk_posture = risk.get("overall_risk_level") or risk.get("risk_level") or "unrated"
    risk_score = _format_scalar(risk.get("risk_score"))
    risk_rel = _format_scalar(risk.get("signal_reliability"))
    fund_takeaway = fund.get("investment_takeaway") if isinstance(fund.get("investment_takeaway"), dict) else {}
    fund_stance = fund_takeaway.get("stance") or fund.get("summary") or "baseline filings"
    fund_detail = fund_takeaway.get("one_liner") or fund_takeaway.get("action_guidance") or ""

    executive_summary = (
        f"{company_overview['name']} ({ticker}, {market}) is evaluated under a Gradient Boost "
        f"supervisor stance of {label} (model confidence: {conf_text}). Across the four core "
        f"research pillars, technical indicators reflect {trend} with the latest close at {latest_close}; "
        f"fundamental filings point to {fund_stance}; recent news flow across {len(articles)} tracked "
        f"article(s) registers {news_sent} sentiment (estimated upward probability: {news_prob_text}); "
        f"and the risk engine classifies current exposure as {risk_posture} (risk score: {risk_score}/100, "
        f"signal reliability: {risk_rel})."
    )

    gb_synthesis = (
        pred.get("rationale")
        or pred.get("summary")
        or (
            f"The Gradient Boost classifier (nse_gb_clf_model) integrates cross-agent signals including "
            f"price momentum persistence, moving-average alignment, financial quality indicators, news "
            f"headline sentiment probabilities, and historical volatility/drawdown structure. In this run, "
            f"the model outputs a {label} stance with {conf_text} confidence. "
            f"{(fund_detail + ' ') if fund_detail else ''}"
            f"Investors should weigh this probabilistic score alongside the deterministic tables, "
            f"scenario projections, and linked primary sources below rather than treating any single "
            f"indicator as a standalone guarantee."
        )
    )

    action_notes = [
        (
            f"Technical Pillar — {trend}: Latest close is {latest_close}. Monitor moving-average "
            f"alignment (SMA/EMA) and momentum oscillators (RSI/MACD) for confirmation or exhaustion."
        ),
        (
            f"Fundamental Pillar — {fund_stance}: Evaluated using filings as of "
            f"{_format_scalar(fund.get('as_of_date'))}. {fund_detail}".strip()
        ),
        (
            f"News & Sentiment Pillar — {news_sent}: Score {_format_scalar(news.get('sentiment_score'))} "
            f"with upward probability {news_prob_text} across {len(articles)} headline(s). "
            f"Direct article links are provided in the News Coverage Log and Sources section."
        ),
        (
            f"Risk & Volatility Pillar — {risk_posture}: Composite risk score {risk_score}/100 with "
            f"reliability rated '{risk_rel}'. Position sizing should reflect drawdown tolerance and "
            f"current volatility regime."
        ),
    ]

    conflict_summary = (
        f"Detected {len(conflicts)} live agent conflict(s) and {len(report_conflicts)} historical "
        f"report shift(s). Disagreements between bullish momentum or sentiment signals and elevated "
        f"risk or fundamental warnings should be treated as reasons for tighter risk management "
        f"rather than ignored."
        if (conflicts or report_conflicts)
        else "No live agent contradictions or prior-report stance shifts were flagged in this run."
    )

    return {
        "label": str(label),
        "confidence": conf_text,
        "executive_summary": executive_summary,
        "gb_synthesis": str(gb_synthesis),
        "conflict_summary": conflict_summary,
        "action_notes": action_notes,
    }


def _collect_article_links(outputs: dict[str, Any]) -> list[dict[str, str]]:
    news = outputs.get("news") if isinstance(outputs.get("news"), dict) else {}
    links: list[dict[str, str]] = []
    seen: set[str] = set()
    for bucket_name in ("articles", "corporate_events", "company_announcements"):
        items = news.get(bucket_name)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            url = _extract_article_url(item)
            if not url or url in seen:
                continue
            seen.add(url)
            title = str(item.get("title") or item.get("headline") or "Source Article").strip()
            publisher = str(item.get("publisher") or item.get("source") or "").strip()
            published = str(item.get("published_at") or "")[:16]
            links.append(
                {
                    "title": title,
                    "url": url,
                    "publisher": publisher,
                    "published_at": published,
                }
            )
    return links


def build_report_payload(
    ticker: str,
    market: str,
    supervisor_result: dict[str, Any],
    selected_sections: list[str] | None = None,
    prior_reports: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    ticker_norm = ticker.strip().upper()
    market_norm = market.strip().upper()
    sections = normalize_selected_sections(selected_sections)

    outputs = supervisor_result.get("outputs") if isinstance(supervisor_result.get("outputs"), dict) else {}
    errors = supervisor_result.get("errors") if isinstance(supervisor_result.get("errors"), dict) else {}
    retries = supervisor_result.get("retry_counts") if isinstance(supervisor_result.get("retry_counts"), dict) else {}
    progress = supervisor_result.get("progress") if isinstance(supervisor_result.get("progress"), dict) else {}
    plan = supervisor_result.get("plan") if isinstance(supervisor_result.get("plan"), list) else []
    validation = supervisor_result.get("validation") if isinstance(supervisor_result.get("validation"), dict) else {}
    output_table = supervisor_result.get("output_table") if isinstance(supervisor_result.get("output_table"), list) else []
    live_conflicts = supervisor_result.get("conflicts") if isinstance(supervisor_result.get("conflicts"), list) else []
    gb_pred = supervisor_result.get("supervisor_prediction")

    report_conflicts = supervisor_result.get("report_conflicts")
    if not isinstance(report_conflicts, list):
        report_conflicts = detect_report_conflicts(supervisor_result, prior_reports)

    company_overview = _build_company_overview(ticker_norm, market_norm, supervisor_result, outputs)
    narrative = synthesize_gb_narrative(ticker_norm, market_norm, supervisor_result, company_overview)
    article_links = _collect_article_links(outputs)
    generated_at = datetime.now(timezone.utc).isoformat()

    provided_registry = supervisor_result.get("source_registry")
    source_registry: dict[str, str] = {}
    if isinstance(provided_registry, dict):
        source_registry.update({str(k): str(v) for k, v in provided_registry.items()})
    for agent_name in ("company_overview", "technical", "fundamental", "news", "risk", "supervisor_gb"):
        if agent_name not in source_registry:
            payload = outputs.get(agent_name) if isinstance(outputs.get(agent_name), dict) else {}
            source_registry[agent_name] = _resolve_source(agent_name, payload, ticker_norm, market_norm)

    source_links: list[str] = [f"{k}: {v}" for k, v in source_registry.items()]
    limitations: list[str] = []
    for agent_name, status in progress.items():
        if not str(agent_name).startswith("_") and status != "completed":
            limitations.append(f"Agent '{agent_name}' status is '{status}' (no fabricated values used).")
    for agent_name, err in errors.items():
        limitations.append(f"Agent '{agent_name}' error: {err}")
    if not gb_pred:
        limitations.append(
            "Supervisor Gradient Boost (nse_gb_clf_model) prediction was unavailable or missing required features."
        )
    if live_conflicts:
        limitations.append(f"{len(live_conflicts)} live cross-agent conflict(s) detected during orchestration.")
    if report_conflicts:
        limitations.append(f"{len(report_conflicts)} cross-report conflict(s) detected; verify report revisions before acting.")
    limitations.append(
        "Point-in-time analytics from live Yahoo Finance feeds may lag intraday market quotes."
    )

    return {
        "ticker": ticker_norm,
        "market": market_norm,
        "generated_at_utc": generated_at,
        "report_ready": bool(supervisor_result.get("report_ready")),
        "included_sections": sections,
        "locked_sections": list(LOCKED_SECTIONS),
        "company_overview": company_overview,
        "narrative": narrative,
        "article_links": article_links,
        "plan": plan,
        "progress": progress,
        "retries": retries,
        "errors": errors,
        "validation": validation,
        "output_table": output_table,
        "live_conflicts": live_conflicts,
        "report_conflicts": report_conflicts,
        "source_registry": source_registry,
        "sections": {
            "company_overview": company_overview if "company_overview" in sections else None,
            "technical": outputs.get("technical") if "technical" in sections else None,
            "fundamental": outputs.get("fundamental") if "fundamental" in sections else None,
            "news": outputs.get("news") if "news" in sections else None,
            "risk": outputs.get("risk") if "risk" in sections else None,
            "conflicts": {"live": live_conflicts, "historical": report_conflicts} if "conflicts" in sections else None,
            "supervisor_gb": gb_pred if "supervisor_gb" in sections else None,
            "execution_audit": {
                "plan": plan,
                "progress": progress,
                "retries": retries,
                "errors": errors,
                "validation": validation,
            }
            if "execution_audit" in sections
            else None,
            "raw_payloads": None,
            "sources_and_timestamps": {
                "generated_at_utc": generated_at,
                "retries": retries,
                "sources": source_links,
                "article_links": article_links,
            },
            "limitations_and_uncertainty": {
                "items": limitations or ["Standard market, model, and data-latency uncertainty applies."],
            },
        },
    }


def _styled_table(
    headers: list[str],
    rows: list[list[Any]],
    col_widths: list[float],
    styles_dict: dict[str, ParagraphStyle],
    font_size: float = 8.2,
    raw_html_cols: set[int] | None = None,
) -> Table:
    cell_style = ParagraphStyle(
        f"Cell_{font_size}",
        parent=styles_dict["body"],
        fontSize=font_size,
        leading=font_size * 1.32,
        spaceAfter=0,
    )
    html_cols = raw_html_cols or set()
    data = [[Paragraph(f"<b>{_escape(h)}</b>", styles_dict["bold"]) for h in headers]]
    for r in rows:
        data.append(
            [
                Paragraph(str(c) if idx in html_cols else _escape(c), cell_style)
                for idx, c in enumerate(r)
            ]
        )

    tbl = Table(data, colWidths=col_widths, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f8fafc")]),
                ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor("#cbd5e1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    return tbl


def _append_agent_tables(
    story: list[Flowable],
    agent: str,
    payload: dict[str, Any],
    avail_w: float,
    styles_dict: dict[str, ParagraphStyle],
) -> None:
    story.append(Paragraph(f"{_human_label(agent)} — Structured Breakdown", styles_dict["h3"]))

    periodic_keys = (
        "chart_series",
        "peers",
        "corporate_events",
        "company_announcements",
        "articles",
        "alternative_scenarios",
        "financial_and_sector_risks",
        "conflicting_findings",
    )
    scalar_and_dict = {k: v for k, v in payload.items() if k not in periodic_keys and k != "agent"}

    flat_rows = _flatten_dict(scalar_and_dict)
    if flat_rows:
        story.append(
            _styled_table(
                ["Metric / Attribute", "Value"],
                flat_rows,
                [175, avail_w - 175],
                styles_dict,
                font_size=8.2,
            )
        )
        story.append(Spacer(1, 8))

    series = payload.get("chart_series")
    if isinstance(series, list) and series:
        recent = series[-40:]
        story.append(
            Paragraph(
                f"Periodic Technical Series (Showing last {len(recent)} of {len(series)} sessions)",
                styles_dict["h3"],
            )
        )
        rows = [
            [
                r.get("date", ""),
                _format_scalar(r.get("close")),
                _format_scalar(r.get("sma_20")),
                _format_scalar(r.get("sma_50")),
                _format_scalar(r.get("ema_20")),
                _format_scalar(r.get("rsi_14")),
                _format_scalar(r.get("macd")),
                _format_scalar(r.get("macd_hist")),
            ]
            for r in recent
            if isinstance(r, dict)
        ]
        widths = [64, 56, 56, 56, 56, 48, 56, avail_w - 382]
        story.append(
            _styled_table(
                ["Date", "Close", "SMA 20", "SMA 50", "EMA 20", "RSI 14", "MACD", "Hist"],
                rows,
                widths,
                styles_dict,
                font_size=7.4,
            )
        )
        story.append(Spacer(1, 8))

    peer_block = payload.get("peer_comparison")
    peers = peer_block.get("peers") if isinstance(peer_block, dict) else None
    if isinstance(peers, list) and peers:
        story.append(Paragraph("Periodic Peer Comparison Snapshot", styles_dict["h3"]))
        rows = [
            [
                p.get("peer_symbol", ""),
                p.get("as_of_date", ""),
                _format_scalar(p.get("latest_close")),
                _format_scalar(p.get("change_vs_prev_close_pct")),
                _format_scalar(p.get("deliverable_pct")),
            ]
            for p in peers
            if isinstance(p, dict)
        ]
        story.append(
            _styled_table(
                ["Peer", "As Of", "Close", "Chg %", "Deliverable %"],
                rows,
                [115, 85, 95, 85, avail_w - 370],
                styles_dict,
                font_size=7.8,
            )
        )
        story.append(Spacer(1, 8))

    events = (payload.get("corporate_events") or []) + (payload.get("company_announcements") or [])
    if isinstance(events, list) and events:
        story.append(Paragraph("Corporate Events & Announcements", styles_dict["h3"]))
        rows = []
        for e in events[:20]:
            if not isinstance(e, dict):
                continue
            headline = _escape(e.get("headline") or e.get("title") or "")
            url = _extract_article_url(e)
            headline_html = (
                f'{headline} <a href="{_escape(url)}" color="#4f46e5">[Link]</a>'
                if url
                else headline
            )
            rows.append(
                [
                    str(e.get("published_at", ""))[:16],
                    e.get("category") or e.get("event_type") or "Update",
                    e.get("sentiment", ""),
                    headline_html,
                ]
            )
        story.append(
            _styled_table(
                ["Date", "Category", "Sentiment", "Headline"],
                rows,
                [88, 98, 62, avail_w - 248],
                styles_dict,
                font_size=7.8,
                raw_html_cols={3},
            )
        )
        story.append(Spacer(1, 8))

    articles = payload.get("articles")
    if isinstance(articles, list) and articles:
        story.append(Paragraph("News Coverage Log", styles_dict["h3"]))
        rows = []
        for a in articles[:25]:
            if not isinstance(a, dict):
                continue
            title = _escape(a.get("title", ""))
            summary = _escape(a.get("summary", ""))
            url = _extract_article_url(a)
            body_html = f"<b>{title}</b>" + (f" — {summary}" if summary else "")
            if url:
                body_html += f' <a href="{_escape(url)}" color="#4f46e5">[Read Article]</a>'
            rows.append(
                [
                    str(a.get("published_at", ""))[:16],
                    a.get("publisher", ""),
                    a.get("sentiment", ""),
                    body_html,
                ]
            )
        story.append(
            _styled_table(
                ["Date", "Publisher", "Sentiment", "Headline & Summary"],
                rows,
                [84, 86, 62, avail_w - 232],
                styles_dict,
                font_size=7.6,
                raw_html_cols={3},
            )
        )
        story.append(Spacer(1, 8))

    scenarios = payload.get("alternative_scenarios")
    if isinstance(scenarios, list) and scenarios:
        story.append(Paragraph("30-Day Scenario Projections", styles_dict["h3"]))
        rows = [
            [
                s.get("scenario", ""),
                s.get("probability_est", ""),
                s.get("projected_move", ""),
                s.get("trigger", ""),
            ]
            for s in scenarios
            if isinstance(s, dict)
        ]
        story.append(
            _styled_table(
                ["Scenario", "Prob.", "Projected Move", "Trigger"],
                rows,
                [115, 55, 95, avail_w - 265],
                styles_dict,
                font_size=7.8,
            )
        )
        story.append(Spacer(1, 8))

    findings = (payload.get("financial_and_sector_risks") or []) + (payload.get("conflicting_findings") or [])
    if isinstance(findings, list) and findings:
        story.append(Paragraph("Risk & Conflict Findings", styles_dict["h3"]))
        rows = [
            [
                f.get("type") or f.get("pair") or "Finding",
                f.get("severity", ""),
                f.get("detail") or f.get("summary") or "",
            ]
            for f in findings
            if isinstance(f, dict)
        ]
        story.append(
            _styled_table(
                ["Category", "Severity", "Details"],
                rows,
                [135, 65, avail_w - 200],
                styles_dict,
                font_size=7.8,
            )
        )
        story.append(Spacer(1, 8))


def render_report_pdf(report: dict[str, Any]) -> bytes:
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=34,
        rightMargin=34,
        topMargin=42,
        bottomMargin=42,
        title=f"{report.get('ticker', 'REPORT')} Equity Research Report",
    )

    base = getSampleStyleSheet()
    styles_dict = {
        "title": ParagraphStyle(
            "ReportTitle",
            parent=base["Heading1"],
            fontSize=19,
            leading=24,
            textColor=colors.HexColor("#0f172a"),
            spaceAfter=4,
        ),
        "subtitle": ParagraphStyle(
            "ReportSubtitle",
            parent=base["Normal"],
            fontSize=9,
            leading=13,
            textColor=colors.HexColor("#475569"),
            spaceAfter=10,
        ),
        "h2": ParagraphStyle(
            "SectionHeading",
            parent=base["Heading2"],
            fontSize=13,
            leading=17,
            textColor=colors.HexColor("#0f172a"),
            spaceBefore=12,
            spaceAfter=6,
        ),
        "h3": ParagraphStyle(
            "SubHeading",
            parent=base["Heading3"],
            fontSize=10.5,
            leading=14,
            textColor=colors.HexColor("#334155"),
            spaceBefore=8,
            spaceAfter=4,
        ),
        "body": ParagraphStyle(
            "BodyTextCustom",
            parent=base["Normal"],
            fontSize=8.8,
            leading=12.5,
            textColor=colors.HexColor("#1e293b"),
            spaceAfter=5,
        ),
        "bold": ParagraphStyle(
            "HeaderBold",
            parent=base["Normal"],
            fontSize=8.4,
            leading=11.5,
            textColor=colors.white,
        ),
    }

    ticker = str(report.get("ticker", "TICKER"))
    market = str(report.get("market", "NSE"))
    generated_at = str(report.get("generated_at_utc") or datetime.now(timezone.utc).isoformat())
    included = list(report.get("included_sections") or [])
    sec = report.get("sections") or {}
    narrative = report.get("narrative") or {}
    overview = report.get("company_overview") or {}
    table_rows = report.get("output_table") or []
    avail_w = A4[0] - 68

    story: list[Flowable] = [
        Paragraph(f"Equity Research Report — {_escape(ticker)} ({_escape(market)})", styles_dict["title"]),
        Paragraph(
            f"Generated (UTC): {_escape(generated_at)} &nbsp;|&nbsp; "
            f"Ready: <b>{_escape(report.get('report_ready'))}</b> &nbsp;|&nbsp; "
            f"GB Stance: <b>{_escape(narrative.get('label', 'N/A'))}</b> "
            f"({_escape(narrative.get('confidence', 'N/A'))})",
            styles_dict["subtitle"],
        ),
        HRFlowable(width="100%", thickness=1.2, color=colors.HexColor("#4f46e5")),
        Spacer(1, 8),
        Paragraph("Executive Summary & Gradient Boost Synthesis", styles_dict["h2"]),
        Paragraph(_escape(narrative.get("executive_summary", "")), styles_dict["body"]),
        Paragraph(_escape(narrative.get("gb_synthesis", "")), styles_dict["body"]),
        Paragraph(_escape(narrative.get("conflict_summary", "")), styles_dict["body"]),
    ]

    completed = sum(1 for r in table_rows if isinstance(r, dict) and r.get("status") == "completed")
    valid_cnt = sum(1 for r in table_rows if isinstance(r, dict) and r.get("valid"))
    retries_sum = sum(int(v or 0) for v in (report.get("retries") or {}).values())
    kpi_tbl = Table(
        [
            [
                Paragraph(f"<b>Agents</b><br/>{len(table_rows)}", styles_dict["body"]),
                Paragraph(f"<b>Completed</b><br/>{completed}/{len(table_rows)}", styles_dict["body"]),
                Paragraph(f"<b>Schema Valid</b><br/>{valid_cnt}/{len(table_rows)}", styles_dict["body"]),
                Paragraph(f"<b>Total Retries</b><br/>{retries_sum}", styles_dict["body"]),
                Paragraph(f"<b>Sections</b><br/>{len(included)}", styles_dict["body"]),
            ]
        ],
        colWidths=[avail_w / 5] * 5,
    )
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f1f5f9")),
                ("BOX", (0, 0), (-1, -1), 0.7, colors.HexColor("#94a3b8")),
                ("INNERGRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#cbd5e1")),
                ("TOPPADDING", (0, 0), (-1, -1), 7),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
            ]
        )
    )
    story += [Spacer(1, 6), kpi_tbl, Spacer(1, 8)]

    for note in narrative.get("action_notes") or []:
        story.append(Paragraph(f"• {_escape(note)}", styles_dict["body"]))

    if sec.get("company_overview"):
        story.append(Paragraph("Company Overview", styles_dict["h2"]))
        story.append(
            _styled_table(
                ["Field", "Details"],
                [
                    ["Issuer", f"{overview.get('name', ticker)} ({ticker} / {market})"],
                    ["Sector", overview.get("sector", "N/A")],
                    ["Headquarters", overview.get("hq", "N/A")],
                    ["Benchmark Indices", overview.get("indices", "N/A")],
                    ["Business Profile", overview.get("summary", "N/A")],
                    ["Source Attribution", overview.get("source", "N/A")],
                ],
                [135, avail_w - 135],
                styles_dict,
            )
        )

    if sec.get("supervisor_gb") is not None:
        story.append(Paragraph("Supervisor Gradient Boost Model Output", styles_dict["h2"]))
        gb_obj = sec["supervisor_gb"]
        if isinstance(gb_obj, dict):
            gb_display = dict(gb_obj)
            if "prediction" in gb_display:
                gb_display["prediction"] = _humanize_gb_label(gb_display["prediction"])
            story.append(
                _styled_table(
                    ["Metric / Field", "Value"],
                    _flatten_dict(gb_display),
                    [165, avail_w - 165],
                    styles_dict,
                )
            )
        else:
            story.append(Paragraph(_escape(gb_obj), styles_dict["body"]))

    if sec.get("conflicts") is not None:
        story.append(Paragraph("Conflicts & Historical Shifts", styles_dict["h2"]))
        c_obj = sec["conflicts"]
        live_c = c_obj.get("live") if isinstance(c_obj, dict) else []
        hist_c = c_obj.get("historical") if isinstance(c_obj, dict) else []
        if not live_c and not hist_c:
            story.append(Paragraph("No live or historical conflicts detected.", styles_dict["body"]))
        conflict_rows = [
            ["Live", item.get("severity", "info"), ", ".join(item.get("agents") or []), item.get("summary", "")]
            for item in (live_c or [])
            if isinstance(item, dict)
        ] + [
            ["Historical", item.get("severity", "info"), ", ".join(item.get("reports") or []), item.get("summary", "")]
            for item in (hist_c or [])
            if isinstance(item, dict)
        ]
        if conflict_rows:
            story.append(
                _styled_table(
                    ["Type", "Severity", "Scope", "Summary"],
                    conflict_rows,
                    [72, 65, 115, avail_w - 252],
                    styles_dict,
                )
            )

    agent_keys = [k for k in ("technical", "fundamental", "news", "risk") if isinstance(sec.get(k), dict)]
    if agent_keys:
        story.append(PageBreak())
        story.append(Paragraph("Agent Analytics, Predictions & Periodic Tables", styles_dict["h2"]))
        if table_rows:
            story.append(
                _styled_table(
                    ["Agent", "Status", "Valid", "Signal", "Source"],
                    [
                        [
                            r.get("agent", ""),
                            r.get("status", ""),
                            "Yes" if r.get("valid") else "No",
                            r.get("primary_signal", ""),
                            r.get("source", "—"),
                        ]
                        for r in table_rows
                        if isinstance(r, dict)
                    ],
                    [74, 68, 44, 122, avail_w - 308],
                    styles_dict,
                )
            )
            story.append(Spacer(1, 10))
        for agent in agent_keys:
            _append_agent_tables(story, agent, sec[agent], avail_w, styles_dict)

    if sec.get("execution_audit") is not None:
        story.append(PageBreak())
        story.append(Paragraph("Execution Plan, Progress & Retry Audit", styles_dict["h2"]))
        audit = sec["execution_audit"]
        plan_items = audit.get("plan") or []
        if plan_items:
            story.append(
                _styled_table(
                    ["Step", "Orchestration Action"],
                    [[str(i), step] for i, step in enumerate(plan_items, start=1)],
                    [55, avail_w - 55],
                    styles_dict,
                )
            )
            story.append(Spacer(1, 8))
        story.append(
            _styled_table(
                ["Audit Dimension", "Details"],
                _flatten_dict(
                    {
                        "progress": audit.get("progress") or {},
                        "retry_counts": audit.get("retries") or {},
                        "errors": audit.get("errors") or {},
                        "validation": audit.get("validation") or {},
                    }
                ),
                [165, avail_w - 165],
                styles_dict,
            )
        )

    story.append(PageBreak())
    story.append(Paragraph("Sources & Timestamps (Locked)", styles_dict["h2"]))
    src = sec.get("sources_and_timestamps") or {}
    story.append(
        Paragraph(
            f"Generated UTC: {_escape(src.get('generated_at_utc', generated_at))} &nbsp;|&nbsp; "
            f"Retries: {_escape(json.dumps(src.get('retries') or {}, default=str))}",
            styles_dict["body"],
        )
    )
    for item in src.get("sources") or ["No explicit source URLs attached by agents."]:
        story.append(Paragraph(f"• {_escape(item)}", styles_dict["body"]))

    art_links = src.get("article_links") or report.get("article_links") or []
    if art_links:
        story.append(Spacer(1, 8))
        story.append(Paragraph("Referenced News & Event Articles", styles_dict["h3"]))
        for link in art_links[:25]:
            title = _escape(link.get("title", "Article"))
            url = _escape(link.get("url", ""))
            pub = _escape(link.get("publisher", ""))
            dt = _escape(link.get("published_at", ""))
            meta = f" ({', '.join(x for x in (pub, dt) if x)})" if (pub or dt) else ""
            story.append(
                Paragraph(
                    f'• <a href="{url}" color="#4f46e5">{title}</a>{meta}',
                    styles_dict["body"],
                )
            )

    story.append(Spacer(1, 12))
    story.append(Paragraph("Data Limitations & Uncertainty (Locked)", styles_dict["h2"]))
    lim_items = (sec.get("limitations_and_uncertainty") or {}).get("items") or [
        "Standard market, model, and data-latency uncertainty applies."
    ]
    for item in lim_items:
        story.append(Paragraph(f"• {_escape(item)}", styles_dict["body"]))

    canvas_cls = _make_canvas_cls(ticker, market, generated_at)
    doc.build(story, canvasmaker=canvas_cls)
    return buf.getvalue()


def render_report_markdown(report: dict[str, Any]) -> str:
    ticker = report.get("ticker", "TICKER")
    market = report.get("market", "NSE")
    generated_at = report.get("generated_at_utc", "")
    narrative = report.get("narrative") or {}
    overview = report.get("company_overview") or {}
    sec = report.get("sections") or {}

    lines = [
        f"# Equity Research Report — {ticker} ({market})",
        f"*Generated (UTC): {generated_at} | Stance: **{narrative.get('label', 'N/A')}** ({narrative.get('confidence', 'N/A')})*",
        "",
        "## Executive Summary",
        narrative.get("executive_summary", ""),
        "",
        narrative.get("gb_synthesis", ""),
        "",
        "### Key Pillar Highlights",
    ]
    for note in narrative.get("action_notes") or []:
        lines.append(f"- {note}")

    if sec.get("company_overview"):
        lines += [
            "",
            "## Company Overview",
            f"- **Issuer:** {overview.get('name', ticker)}",
            f"- **Sector:** {overview.get('sector', 'N/A')}",
            f"- **Headquarters:** {overview.get('hq', 'N/A')}",
            f"- **Indices:** {overview.get('indices', 'N/A')}",
            f"- **Profile:** {overview.get('summary', 'N/A')}",
        ]

    if sec.get("conflicts"):
        lines += ["", "## Conflicts & Historical Shifts", narrative.get("conflict_summary", "")]

    src = sec.get("sources_and_timestamps") or {}
    lines += ["", "## Sources & Timestamps"]
    for item in src.get("sources") or []:
        lines.append(f"- {item}")

    art_links = src.get("article_links") or report.get("article_links") or []
    if art_links:
        lines += ["", "### Referenced News & Event Articles"]
        for link in art_links[:25]:
            title = link.get("title", "Article")
            url = link.get("url", "")
            meta = ", ".join(x for x in (link.get("publisher", ""), link.get("published_at", "")) if x)
            suffix = f" ({meta})" if meta else ""
            lines.append(f"- [{title}]({url}){suffix}")

    lim = (sec.get("limitations_and_uncertainty") or {}).get("items") or []
    lines += ["", "## Data Limitations & Uncertainty"]
    for item in lim:
        lines.append(f"- {item}")

    return "\n".join(lines) + "\n"