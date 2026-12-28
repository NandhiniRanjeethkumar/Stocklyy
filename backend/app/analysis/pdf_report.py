"""Professional tabular multi-page PDF generator with vector graphs & pie charts (Module 8)."""
from __future__ import annotations

import math
import re
from typing import Any

from fpdf import FPDF, XPos, YPos
from fpdf.fonts import FontFace

# Replace Unicode symbols unsupported by standard PDF core fonts (Helvetica/Courier)
_CHAR_MAP = str.maketrans(
    {
        "—": "--",
        "–": "-",
        "→": "->",
        "←": "<-",
        "↔": "<->",
        "•": "-",
        "·": "|",
        "₹": "INR ",
        "€": "EUR ",
        "£": "GBP ",
        "¥": "JPY ",
        "“": '"',
        "”": '"',
        "‘": "'",
        "’": "'",
        "…": "...",
        "✓": "[OK]",
        "✗": "[X]",
        "⚠": "[!]",
        "↗": "",
        "\u00a0": " ",
    }
)


def _latin1_safe(text: str) -> str:
    cleaned = (text or "").translate(_CHAR_MAP)
    return cleaned.encode("latin-1", "replace").decode("latin-1")


class _ResearchPDF(FPDF):
    def __init__(self, doc_title: str) -> None:
        super().__init__(orientation="P", unit="mm", format="A4")
        self.doc_title = _latin1_safe(doc_title)
        self.set_auto_page_break(auto=True, margin=16)
        self.set_margins(14, 16, 14)

    def header(self) -> None:
        if self.page_no() == 1:
            return
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(0, 6, self.doc_title, align="L", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
        self.ln(1)

    def footer(self) -> None:
        self.set_y(-12)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(100, 116, 139)
        self.cell(
            0,
            6,
            f"Multi-Agent Stock Research Analyst  |  Page {self.page_no()}/{{nb}}",
            align="C",
        )


def _strip_md_inline(line: str) -> str:
    line = re.sub(r"\[([^\]]+)\]\((https?://[^\)]+)\)", r"\1 (\2)", line)
    line = line.replace("**", "").replace("__", "").replace("`", "")
    return _latin1_safe(line)


# ---------------------------------------------------------------------------
# Extract fallback chart values directly from Markdown text when omitted
# ---------------------------------------------------------------------------


def _extract_charts_from_markdown(content: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    text = content or ""

    scores: dict[str, float] = {}
    for agent, key in (
        ("TECHNICAL AGENT", "Technical"),
        ("Technical Analysis Agent", "Technical"),
        ("FUNDAMENTALS AGENT", "Fundamentals"),
        ("Fundamental Analysis Agent", "Fundamentals"),
        ("SENTIMENT AGENT", "Sentiment"),
        ("News & Sentiment Analysis Agent", "Sentiment"),
        ("RISK AGENT", "Risk"),
        ("Risk Analysis Agent", "Risk"),
    ):
        m = re.search(rf"{re.escape(agent)}[^\n]*?\(\s*(?:Score:\s*)?([+-]?\d+\.\d+)\s*\)", text, re.I)
        if m:
            try:
                scores[key] = max(-1.0, min(1.0, float(m.group(1))))
            except ValueError:
                pass
    if scores:
        out["agent_scores"] = scores

    m_sent = re.search(r"(\d+)\s+positive,\s*(\d+)\s+neutral,\s*(\d+)\s+negative", text, re.I)
    if m_sent:
        out["sentiment_counts"] = {
            "positive": int(m_sent.group(1)),
            "neutral": int(m_sent.group(2)),
            "negative": int(m_sent.group(3)),
        }

    m_ml = re.search(
        r"Upward\s+(\d+(?:\.\d+)?)%[,\s|]+Mixed\s+(\d+(?:\.\d+)?)%[,\s|]+Downward\s+(\d+(?:\.\d+)?)%",
        text,
        re.I,
    )
    if m_ml:
        out["ml_probabilities"] = {
            "upward": float(m_ml.group(1)) / 100.0,
            "mixed": float(m_ml.group(2)) / 100.0,
            "downward": float(m_ml.group(3)) / 100.0,
        }

    return out


# ---------------------------------------------------------------------------
# Vector Chart Drawing Helpers (Price Line, Pie/Donut, Bar, Drawdown Area)
# ---------------------------------------------------------------------------


def _draw_pie_chart(
    pdf: FPDF,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    slices: list[tuple[str, float, tuple[int, int, int]]],
) -> None:
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(x, y, w, h, style="FD")

    pdf.set_xy(x + 3, y + 2.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(w - 6, 4.5, _latin1_safe(title))

    total = sum(max(0.0, float(v)) for _, v, _ in slices)
    cx = x + 21
    cy = y + h * 0.57
    radius = min(15.0, h * 0.34)

    if total <= 0:
        pdf.set_xy(x + 4, cy - 3)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(w - 8, 5, "No breakdown data available")
        return

    start_angle = -math.pi / 2.0
    for _, val, rgb in slices:
        v = max(0.0, float(val))
        if v <= 0:
            continue
        frac = v / total
        sweep = frac * 2.0 * math.pi
        steps = max(12, int(round(frac * 64)))
        pts: list[tuple[float, float]] = [(cx, cy)]
        for i in range(steps + 1):
            ang = start_angle + sweep * (i / steps)
            pts.append((cx + radius * math.cos(ang), cy + radius * math.sin(ang)))
        pdf.set_fill_color(*rgb)
        pdf.set_draw_color(248, 250, 252)
        pdf.polygon(pts, style="FD")
        start_angle += sweep

    inner_r = radius * 0.48
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(248, 250, 252)
    pdf.ellipse(cx - inner_r, cy - inner_r, inner_r * 2, inner_r * 2, style="FD")

    lx = x + 41
    ly = y + 12
    for label, val, rgb in slices:
        v = max(0.0, float(val))
        pct = (v / total) * 100.0
        pdf.set_fill_color(*rgb)
        pdf.rect(lx, ly + 1.1, 2.8, 2.8, style="F")
        pdf.set_xy(lx + 4.2, ly)
        pdf.set_font("Helvetica", "", 7.8)
        pdf.set_text_color(30, 41, 59)
        val_txt = f"{int(round(v))}" if abs(v - round(v)) < 1e-6 and v >= 1 else f"{v:.2f}"
        pdf.cell(w - 46, 4.8, _latin1_safe(f"{label}: {pct:.1f}% ({val_txt})"))
        ly += 6.2


def _draw_agent_scores_bar_chart(
    pdf: FPDF,
    x: float,
    y: float,
    w: float,
    h: float,
    scores: dict[str, float],
) -> None:
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(x, y, w, h, style="FD")

    pdf.set_xy(x + 3, y + 2.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(w - 6, 4.5, "Specialist Agent Scores (-1.0 Bearish to +1.0 Bullish)")

    if not scores:
        pdf.set_xy(x + 4, y + h * 0.5)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(w - 8, 5, "No agent scores available")
        return

    bar_x0 = x + 28
    bar_w = w - 42
    mid_x = bar_x0 + bar_w / 2.0
    row_y = y + 11.5
    row_h = min(8.2, (h - 14) / max(1, len(scores)))

    pdf.set_draw_color(148, 163, 184)
    pdf.line(mid_x, row_y - 1.5, mid_x, row_y + len(scores) * row_h - 1.5)

    for agent in ("Technical", "Fundamentals", "Sentiment", "Risk"):
        if agent not in scores:
            continue
        sc = max(-1.0, min(1.0, float(scores[agent])))
        pdf.set_xy(x + 3, row_y)
        pdf.set_font("Helvetica", "B", 7.6)
        pdf.set_text_color(30, 41, 59)
        pdf.cell(24, 4.5, agent)

        pdf.set_fill_color(226, 232, 240)
        pdf.rect(bar_x0, row_y + 0.8, bar_w, 3.2, style="F")

        fill_w = max(1.0, abs(sc) * (bar_w / 2.0))
        if sc >= 0:
            pdf.set_fill_color(16, 185, 129)
            pdf.rect(mid_x, row_y + 0.8, fill_w, 3.2, style="F")
        else:
            pdf.set_fill_color(244, 63, 94)
            pdf.rect(mid_x - fill_w, row_y + 0.8, fill_w, 3.2, style="F")

        pdf.set_xy(bar_x0 + bar_w + 1.5, row_y)
        pdf.set_font("Courier", "B", 7.5)
        pdf.set_text_color(15, 23, 42)
        pdf.cell(12, 4.5, f"{sc:+.2f}")
        row_y += row_h


def _draw_line_series_chart(
    pdf: FPDF,
    x: float,
    y: float,
    w: float,
    h: float,
    title: str,
    points: list[tuple[str, float]],
    line_rgb: tuple[int, int, int],
    fill_rgb: tuple[int, int, int],
    is_pct: bool = False,
) -> None:
    pdf.set_fill_color(248, 250, 252)
    pdf.set_draw_color(226, 232, 240)
    pdf.rect(x, y, w, h, style="FD")

    pdf.set_xy(x + 3, y + 2.5)
    pdf.set_font("Helvetica", "B", 8.5)
    pdf.set_text_color(15, 23, 42)
    pdf.cell(w - 6, 4.5, _latin1_safe(title))

    if len(points) < 2:
        pdf.set_xy(x + 4, y + h * 0.5)
        pdf.set_font("Helvetica", "I", 8)
        pdf.set_text_color(100, 116, 139)
        pdf.cell(w - 8, 5, "Insufficient series points to plot chart")
        return

    px0 = x + 13
    py0 = y + 9.5
    pw = w - 16.5
    ph = h - 16.0

    vals = [float(v) for _, v in points]
    min_v = min(vals)
    max_v = max(vals)
    if is_pct:
        max_v = max(0.0, max_v)
        min_v = min(min_v, -0.02)
    span = max(1e-6, max_v - min_v)

    pdf.set_draw_color(226, 232, 240)
    pdf.set_font("Courier", "", 6.5)
    pdf.set_text_color(100, 116, 139)
    for frac, val in ((0.0, max_v), (0.5, (max_v + min_v) / 2.0), (1.0, min_v)):
        gy = py0 + frac * ph
        pdf.line(px0, gy, px0 + pw, gy)
        lbl = f"{val * 100:.0f}%" if is_pct else f"{val:,.0f}"
        pdf.set_xy(x + 1, gy - 2)
        pdf.cell(11, 4, lbl, align="R")

    coords: list[tuple[float, float]] = []
    n = len(points)
    for idx, (_, val) in enumerate(points):
        cx = px0 + (idx / max(1, n - 1)) * pw
        cy = py0 + (1.0 - (float(val) - min_v) / span) * ph
        coords.append((cx, cy))

    base_y = py0 if is_pct else (py0 + ph)
    poly_pts = [(coords[0][0], base_y), *coords, (coords[-1][0], base_y)]
    pdf.set_fill_color(*fill_rgb)
    pdf.set_draw_color(*fill_rgb)
    pdf.polygon(poly_pts, style="F")

    pdf.set_draw_color(*line_rgb)
    pdf.set_line_width(0.45)
    for i in range(len(coords) - 1):
        pdf.line(coords[i][0], coords[i][1], coords[i + 1][0], coords[i + 1][1])
    pdf.set_line_width(0.2)

    pdf.set_font("Courier", "", 6.5)
    pdf.set_text_color(100, 116, 139)
    pdf.set_xy(px0, y + h - 5.2)
    pdf.cell(pw * 0.5, 4, _latin1_safe(points[0][0]), align="L")
    pdf.set_xy(px0 + pw * 0.5, y + h - 5.2)
    last_val = points[-1][1]
    end_txt = f"{points[-1][0]} ({last_val * 100:.1f}%)" if is_pct else f"{points[-1][0]} ({last_val:,.2f})"
    pdf.cell(pw * 0.5, 4, _latin1_safe(end_txt), align="R")


def _render_charts_dashboard(pdf: FPDF, charts_data: dict[str, Any]) -> None:
    scores = charts_data.get("agent_scores") or {}
    sent_counts = charts_data.get("sentiment_counts") or {}
    ml_probs = charts_data.get("ml_probabilities") or {}
    price_pts_raw = charts_data.get("price_series") or []
    dd_pts_raw = charts_data.get("drawdown_series") or []

    has_price = len(price_pts_raw) >= 2
    has_dd = len(dd_pts_raw) >= 2
    has_sent = sum(max(0, int(sent_counts.get(k, 0))) for k in ("positive", "neutral", "negative")) > 0
    has_scores = len(scores) > 0
    has_ml = sum(float(ml_probs.get(k, 0)) for k in ("upward", "mixed", "downward")) > 0

    if not any((has_price, has_dd, has_sent, has_scores, has_ml)):
        return

    pdf.ln(1.5)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(5, 150, 105)
    pdf.cell(0, 6, "VISUAL ANALYTICS & SUMMARY CHARTS", new_x=XPos.LMARGIN, new_y=YPos.NEXT)
    y_rule = pdf.get_y()
    pdf.set_draw_color(209, 250, 229)
    pdf.line(14, y_rule, 196, y_rule)
    pdf.ln(2.5)

    card_w = 88.0
    card_h = 45.0
    left_x = 14.0
    right_x = 108.0

    if has_price or has_scores:
        row_y = pdf.get_y()
        if row_y + card_h > 274:
            pdf.add_page()
            row_y = pdf.get_y()
        if has_price:
            pts = [(str(p["date"]), float(p["close"])) for p in price_pts_raw if p.get("close") is not None]
            _draw_line_series_chart(
                pdf,
                left_x,
                row_y,
                card_w if has_scores else 182.0,
                card_h,
                "Historical Price Trajectory",
                pts,
                line_rgb=(16, 185, 129),
                fill_rgb=(209, 250, 229),
                is_pct=False,
            )
        if has_scores:
            _draw_agent_scores_bar_chart(
                pdf,
                right_x if has_price else left_x,
                row_y,
                card_w if has_price else 182.0,
                card_h,
                scores,
            )
        pdf.set_y(row_y + card_h + 3.5)

    if has_ml:
        pie2_title = "ML 20-Day Regime Probabilities"
        pie2_slices = [
            ("Upward", float(ml_probs.get("upward", 0)), (16, 185, 129)),
            ("Mixed", float(ml_probs.get("mixed", 0)), (245, 158, 11)),
            ("Downward", float(ml_probs.get("downward", 0)), (244, 63, 94)),
        ]
    else:
        pie2_title = "Multi-Agent Research Weights"
        pie2_slices = [
            ("Technical", 30.0, (16, 185, 129)),
            ("Fundamentals", 30.0, (56, 189, 248)),
            ("Sentiment", 25.0, (168, 85, 247)),
            ("Risk", 15.0, (245, 158, 11)),
        ]

    row_y = pdf.get_y()
    if row_y + card_h > 274:
        pdf.add_page()
        row_y = pdf.get_y()
    if has_sent:
        sent_slices = [
            ("Positive", float(sent_counts.get("positive", 0)), (16, 185, 129)),
            ("Neutral", float(sent_counts.get("neutral", 0)), (148, 163, 184)),
            ("Negative", float(sent_counts.get("negative", 0)), (244, 63, 94)),
        ]
        _draw_pie_chart(pdf, left_x, row_y, card_w, card_h, "News Sentiment Breakdown", sent_slices)
        _draw_pie_chart(pdf, right_x, row_y, card_w, card_h, pie2_title, pie2_slices)
    else:
        _draw_pie_chart(pdf, left_x, row_y, card_w if has_dd else 182.0, card_h, pie2_title, pie2_slices)
        if has_dd:
            dd_pts = [(str(p["date"]), float(p["drawdown"])) for p in dd_pts_raw if p.get("drawdown") is not None]
            _draw_line_series_chart(
                pdf,
                right_x,
                row_y,
                card_w,
                card_h,
                "Underwater Drawdown Curve",
                dd_pts,
                line_rgb=(244, 63, 94),
                fill_rgb=(254, 226, 226),
                is_pct=True,
            )
    pdf.set_y(row_y + card_h + 3.5)

    if has_dd and has_sent:
        row_y = pdf.get_y()
        if row_y + card_h > 274:
            pdf.add_page()
            row_y = pdf.get_y()
        dd_pts = [(str(p["date"]), float(p["drawdown"])) for p in dd_pts_raw if p.get("drawdown") is not None]
        _draw_line_series_chart(
            pdf,
            left_x,
            row_y,
            182.0,
            card_h,
            "Underwater Drawdown Curve (% Below Peak)",
            dd_pts,
            line_rgb=(244, 63, 94),
            fill_rgb=(254, 226, 226),
            is_pct=True,
        )
        pdf.set_y(row_y + card_h + 3.5)


# ---------------------------------------------------------------------------
# Professional Tabular Section Rendering
# ---------------------------------------------------------------------------

_HEAD_STYLE = FontFace(emphasis="BOLD", color=(248, 250, 252), fill_color=(15, 23, 42))


def _render_styled_table(
    pdf: FPDF,
    headers: list[str],
    rows: list[list[str]],
    col_widths: tuple[float, ...],
) -> None:
    if not rows:
        return
    if pdf.get_y() > 256:
        pdf.add_page()

    pdf.set_font("Helvetica", size=8.4)
    pdf.set_text_color(15, 23, 42)
    pdf.set_draw_color(203, 213, 225)
    with pdf.table(
        col_widths=col_widths,
        line_height=4.6,
        padding=(1.6, 2.0),
        first_row_as_headings=True,
        headings_style=_HEAD_STYLE,
        cell_fill_color=(248, 250, 252),
        cell_fill_mode="ROWS",
        borders_layout="ALL",
    ) as table:
        table.row([_latin1_safe(h) for h in headers])
        for row in rows:
            padded = [_latin1_safe(c) for c in row[: len(headers)]]
            while len(padded) < len(headers):
                padded.append("")
            table.row(padded)
    pdf.ln(3.0)


def _render_section_heading(pdf: FPDF, heading: str) -> None:
    if pdf.get_y() > 260:
        pdf.add_page()
    pdf.ln(1.8)
    pdf.set_font("Helvetica", "B", 10.5)
    pdf.set_text_color(5, 150, 105)
    pdf.multi_cell(0, 5.8, _strip_md_inline(heading))
    y = pdf.get_y()
    pdf.set_draw_color(209, 250, 229)
    pdf.line(14, y, 196, y)
    pdf.ln(2.0)


def _detect_classification(text: str, default_type: str) -> tuple[str, str]:
    clean = text
    detected = default_type
    for tag, label in (
        ("[FACTUAL DATA]", "Factual"),
        ("[CALCULATED METRICS]", "Calculated"),
        ("[AI-GENERATED INTERPRETATION]", "AI Interp."),
    ):
        if tag in clean:
            detected = label
            clean = clean.replace(f"`{tag}`", "").replace(tag, "").strip()
    return detected, clean


def _split_bullet_row(raw_text: str, default_type: str, default_metric: str) -> list[str]:
    is_warn = raw_text.lstrip().startswith("!")
    cleaned = raw_text.strip()
    if cleaned.startswith(("- ", "* ", "! ")):
        cleaned = cleaned[2:].strip()

    classification, body = _detect_classification(cleaned, default_type)
    if is_warn and classification == "—":
        classification = "Warning"

    plain = _strip_md_inline(body)

    # Split "Metric: Value" or "[Category] Title: Detail" cleanly (without breaking URLs like https://)
    m_colon = re.match(r"^([^:\n]{2,56}?):\s+(.+)$", plain)
    if m_colon and not m_colon.group(1).lower().startswith(("http", "https")):
        metric = m_colon.group(1).strip()
        detail = m_colon.group(2).strip()
    else:
        metric = "Warning / Alert" if is_warn else (default_metric or "Finding")
        detail = plain

    return [metric, classification, detail]


def _default_type_from_subheading(sub: str) -> tuple[str, str]:
    up = sub.upper()
    if "[FACTUAL DATA]" in up:
        return "Factual", "Reported Fact"
    if "[CALCULATED METRICS]" in up:
        return "Calculated", "Computed Metric"
    if "[AI-GENERATED INTERPRETATION]" in up:
        return "AI Interp.", "Assessment"
    return "Analysis", re.sub(r"\[[^\]]+\]\s*", "", sub).strip()[:40] or "Detail"


def _parse_and_render_tabular_body(pdf: FPDF, content: str, charts_data: dict[str, Any]) -> None:
    lines = (content or "").splitlines()
    sections: list[tuple[str, list[str]]] = []
    current_heading = "REPORT OVERVIEW"
    current_lines: list[str] = []

    for raw in lines:
        s = raw.strip()
        if s.startswith("## "):
            if current_lines:
                sections.append((current_heading, current_lines))
            current_heading = s[3:].strip()
            current_lines = []
        else:
            current_lines.append(raw)
    if current_lines:
        sections.append((current_heading, current_lines))

    charts_rendered = False

    for sec_idx, (heading, sec_lines) in enumerate(sections):
        # Collect quotes/warnings and table rows per section
        default_type = "Analysis"
        default_metric = "Item"
        rows: list[list[str]] = []
        quotes: list[str] = []
        stale_alerts: list[str] = []
        md_pipe_rows: list[list[str]] = []

        for raw in sec_lines:
            s = raw.strip()
            if not s or s == "---" or s.startswith("```"):
                continue
            if s.startswith("# "):
                # Document title already placed in top banner; skip duplicate H1 line
                continue
            if s.startswith("*** "):
                stale_alerts.append(_strip_md_inline(s))
                continue
            if s.startswith("> "):
                quotes.append(_strip_md_inline(s[2:]))
                continue
            if s.startswith("### "):
                default_type, default_metric = _default_type_from_subheading(s[4:].strip())
                continue
            if s.startswith("|") and s.endswith("|"):
                cells = [c.strip() for c in s.strip("|").split("|")]
                if all(re.fullmatch(r":?-{2,}:?", c or "-") for c in cells):
                    continue
                md_pipe_rows.append([_strip_md_inline(c) for c in cells])
                continue
            if s.startswith(("- ", "* ", "! ")) or raw.startswith(("  - ", "  ! ")):
                rows.append(_split_bullet_row(s, default_type, default_metric))
                continue
            # Plain narrative sentence
            classification, body = _detect_classification(s, default_type)
            rows.append([default_metric, classification, _strip_md_inline(body)])

        # Render Metadata Overview Table first, then Visual Analytics Charts
        if sec_idx == 0:
            if stale_alerts:
                for alert in stale_alerts:
                    pdf.set_fill_color(254, 226, 226)
                    pdf.set_text_color(185, 28, 28)
                    pdf.set_font("Helvetica", "B", 8.5)
                    pdf.multi_cell(0, 5.0, alert, fill=True)
                    pdf.ln(1.5)
            if rows:
                _render_styled_table(
                    pdf,
                    headers=["Report Parameter", "Type", "Details"],
                    rows=rows,
                    col_widths=(44.0, 24.0, 114.0),
                )
            if quotes:
                pdf.set_font("Helvetica", "I", 8.2)
                pdf.set_text_color(71, 85, 105)
                for q in quotes:
                    pdf.multi_cell(0, 4.4, q)
                pdf.ln(1.5)

            _render_charts_dashboard(pdf, charts_data)
            charts_rendered = True
            continue

        _render_section_heading(pdf, heading)

        if stale_alerts:
            for alert in stale_alerts:
                pdf.set_fill_color(254, 226, 226)
                pdf.set_text_color(185, 28, 28)
                pdf.set_font("Helvetica", "B", 8.5)
                pdf.multi_cell(0, 5.0, alert, fill=True)
                pdf.ln(1.5)

        if md_pipe_rows and len(md_pipe_rows) >= 2:
            n_cols = len(md_pipe_rows[0])
            w_each = round(182.0 / max(1, n_cols), 2)
            _render_styled_table(
                pdf,
                headers=md_pipe_rows[0],
                rows=md_pipe_rows[1:],
                col_widths=tuple([w_each] * n_cols),
            )

        if rows:
            # Choose section-appropriate column headers so every agent reads clearly
            h_up = heading.upper()
            if "EXECUTIVE SUMMARY" in h_up or "OVERALL VIEW" in h_up:
                col_headers = ["Agent / Summary", "Type", "Score & Verdict"]
            elif "COMPANY OVERVIEW" in h_up:
                col_headers = ["Company Attribute", "Type", "Value"]
            elif "FUNDAMENTAL" in h_up:
                col_headers = ["Fundamental Metric / Check", "Type", "Value & Interpretation"]
            elif "TECHNICAL" in h_up:
                col_headers = ["Technical Indicator / Rule", "Type", "Value & Signal"]
            elif "SENTIMENT" in h_up or "NEWS" in h_up:
                col_headers = ["Date / News Dimension", "Type", "Headline, Source & Impact"]
            elif "RISK" in h_up:
                col_headers = ["Risk Metric / Scenario", "Type", "Value & Assessment"]
            elif "CONFLICT" in h_up:
                col_headers = ["Agents / Scope", "Type", "Conflicting Finding"]
            elif "SOURCE" in h_up:
                col_headers = ["Feed / Provider", "Type", "Timestamp & Source Link"]
            elif "LIMITATION" in h_up or "UNCERTAINTY" in h_up:
                col_headers = ["Limitation / Gap", "Type", "Explanation & Caveat"]
            else:
                col_headers = ["Item / Parameter", "Type", "Details"]

            _render_styled_table(
                pdf,
                headers=col_headers,
                rows=rows,
                col_widths=(48.0, 24.0, 110.0),
            )

        # If this is the Risk section and we have structured Drawdown Episodes, add a dedicated 4-col table!
        if "RISK" in heading.upper() and charts_data.get("drawdown_episodes"):
            ep_rows = [
                [
                    str(ep.get("peak_date", "—")),
                    str(ep.get("trough_date", "—")),
                    str(ep.get("recovery_date", "—")),
                    f"{float(ep.get('drawdown', 0)) * 100:.2f}%",
                ]
                for ep in charts_data["drawdown_episodes"]
            ]
            _render_styled_table(
                pdf,
                headers=["Peak Date", "Trough Date", "Recovery Date", "Max Drawdown"],
                rows=ep_rows,
                col_widths=(45.5, 45.5, 48.0, 43.0),
            )

        if quotes:
            pdf.set_font("Helvetica", "I", 8.2)
            pdf.set_text_color(71, 85, 105)
            for q in quotes:
                pdf.multi_cell(0, 4.4, q)
            pdf.ln(1.5)

    if not charts_rendered:
        _render_charts_dashboard(pdf, charts_data)


def markdown_to_pdf_bytes(
    title: str,
    content: str,
    charts_data: dict[str, Any] | None = None,
) -> bytes:
    """Render a structured tabular PDF research report with embedded vector charts & pie charts."""
    pdf = _ResearchPDF(title)
    pdf.alias_nb_pages()
    pdf.add_page()

    # Top Dark Navy Title Banner + Emerald Accent Bar
    pdf.set_fill_color(15, 23, 42)
    pdf.set_text_color(248, 250, 252)
    pdf.set_font("Helvetica", "B", 13.5)
    pdf.multi_cell(0, 8.5, _latin1_safe(title), fill=True)
    y_acc = pdf.get_y()
    pdf.set_fill_color(16, 185, 129)
    pdf.rect(14, y_acc, 182, 1.2, style="F")
    pdf.ln(4.0)

    merged_charts = _extract_charts_from_markdown(content)
    if charts_data:
        for k, v in charts_data.items():
            if v is not None:
                merged_charts[k] = v

    _parse_and_render_tabular_body(pdf, content, merged_charts)

    raw = pdf.output()
    return bytes(raw)
