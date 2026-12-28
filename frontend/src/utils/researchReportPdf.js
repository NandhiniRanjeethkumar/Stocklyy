import { jsPDF } from "jspdf";

// Stockly institutional colour palette (RGB tuples)
const COLORS = {
  navy: [11, 27, 53],        // #0B1B35
  navyMid: [20, 43, 77],     // #142B4D
  blue: [29, 78, 216],       // #1D4ED8
  cyan: [14, 165, 233],      // #0EA5E9
  lime: [132, 204, 22],      // #84CC16
  limeDark: [63, 98, 18],    // #3F6212
  green: [34, 197, 94],      // #22C55E
  amber: [217, 119, 6],      // #D97706
  red: [220, 38, 38],        // #DC2626
  body: [51, 51, 51],        // #333333
  muted: [91, 100, 114],     // #5B6472
  slate: [100, 116, 139],    // #64748B
  border: [203, 213, 225],   // #CBD5E1
  surface: [244, 247, 251],  // #F4F7FB
  surfaceAlt: [238, 242, 247], // #EEF2F7
  white: [255, 255, 255],
};

const NA = "Not Available";
const TAG_FACTUAL = "[Retrieved Factual Data]";
const TAG_CALCULATED = "[Calculated Metrics]";
const TAG_INTERPRETATION = "[AI-Generated / Model Interpretations]";

function safeNum(val, suffix = "", decimals = 2) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return NA;
  }
  return `${Number(val).toFixed(decimals)}${suffix}`;
}

function safeMoney(val, currency = null) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return NA;
  }
  const prefix = currency === "USD" ? "USD " : currency === "INR" ? "INR " : "";
  return `${prefix}${Number(val).toLocaleString("en-US", {
    maximumFractionDigits: 2,
  })}`;
}

function safeShortDate(iso) {
  if (!iso) return NA;
  const s = String(iso);
  return s.length >= 10 ? s.slice(0, 10) : s;
}

function truncateUrl(url, maxLen = 78) {
  const s = String(url || "");
  if (s.length <= maxLen) return s;
  return `${s.slice(0, maxLen - 3)}...`;
}

function getToneColor(text) {
  const t = String(text || "").toUpperCase();
  if (t.includes("HIGHLY") || t.includes("BULL") || t.includes("POSITIVE") || t.includes("LOW") || t.includes("UPWARD") || t.includes("ALIGNED")) {
    return COLORS.green;
  }
  if (t.includes("BEAR") || t.includes("NEGATIVE") || t.includes("HIGH") || t.includes("DOWNWARD") || t.includes("SIGNIFICANT")) {
    return COLORS.red;
  }
  if (t.includes("MODERATE") || t.includes("MIXED") || t.includes("PARTIAL") || t.includes("FALLBACK")) {
    return COLORS.amber;
  }
  return COLORS.blue;
}

/** Draw a compact vector line chart of real historical close prices. */
function drawHistoricalPriceChart(doc, x, y, w, h, series, currency) {
  const pts = (Array.isArray(series) ? series : [])
    .map((p) => ({
      date: p?.date || "",
      close: Number(p?.close ?? p?.point_estimate ?? p?.price),
    }))
    .filter((p) => Number.isFinite(p.close));

  if (pts.length < 2) return false;

  const padL = 44;
  const padR = 12;
  const padT = 18;
  const padB = 20;
  const plotX = x + padL;
  const plotY = y + padT;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const vals = pts.map((p) => p.close);
  const minV = Math.min(...vals);
  const maxV = Math.max(...vals);
  const span = maxV - minV || 1;

  // Card frame
  doc.setFillColor(...COLORS.surface);
  doc.setDrawColor(...COLORS.border);
  doc.setLineWidth(0.5);
  doc.roundedRect(x, y, w, h, 4, 4, "FD");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.2);
  doc.setTextColor(...COLORS.navyMid);
  doc.text(`Historical Close Price (${pts.length} real observations) ${TAG_FACTUAL}`, x + 10, y + 11.5);

  // Gridlines + Y labels
  doc.setFont("helvetica", "normal");
  doc.setFontSize(6.8);
  doc.setTextColor(...COLORS.muted);
  for (let i = 0; i <= 2; i += 1) {
    const gy = plotY + (plotH * i) / 2;
    const gv = maxV - (span * i) / 2;
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.35);
    doc.line(plotX, gy, plotX + plotW, gy);
    doc.text(gv.toFixed(0), x + 6, gy + 2.2);
  }

  // Price polyline
  doc.setDrawColor(...COLORS.blue);
  doc.setLineWidth(1.3);
  for (let i = 1; i < pts.length; i += 1) {
    const x1 = plotX + ((i - 1) / (pts.length - 1)) * plotW;
    const y1 = plotY + ((maxV - pts[i - 1].close) / span) * plotH;
    const x2 = plotX + (i / (pts.length - 1)) * plotW;
    const y2 = plotY + ((maxV - pts[i].close) / span) * plotH;
    doc.line(x1, y1, x2, y2);
  }

  // X boundary labels
  doc.setFontSize(6.8);
  doc.setTextColor(...COLORS.muted);
  if (pts[0].date) doc.text(safeShortDate(pts[0].date), plotX, y + h - 6);
  const endLbl = `${safeShortDate(pts[pts.length - 1].date)} (${safeMoney(pts[pts.length - 1].close, currency)})`;
  doc.text(endLbl, plotX + plotW, y + h - 6, { align: "right" });
  return true;
}

/** Draw a vector doughnut chart for Positive / Neutral / Negative sentiment counts. */
function drawSentimentDoughnut(doc, cx, cy, outerR, innerR, counts) {
  const pos = Number(counts?.positive || 0);
  const neu = Number(counts?.neutral || 0);
  const neg = Number(counts?.negative || 0);
  const total = pos + neu + neg;
  if (total <= 0) return false;

  const slices = [
    { label: "Positive", value: pos, color: COLORS.green },
    { label: "Neutral", value: neu, color: COLORS.slate },
    { label: "Negative", value: neg, color: COLORS.red },
  ].filter((s) => s.value > 0);

  let startAngle = -Math.PI / 2;
  const stepsPerRad = 18;
  for (const sl of slices) {
    const sweep = (sl.value / total) * Math.PI * 2;
    const steps = Math.max(4, Math.ceil(sweep * stepsPerRad));
    doc.setFillColor(...sl.color);
    for (let i = 0; i < steps; i += 1) {
      const a0 = startAngle + (sweep * i) / steps;
      const a1 = startAngle + (sweep * (i + 1)) / steps;
      const x1 = cx + Math.cos(a0) * outerR;
      const y1 = cy + Math.sin(a0) * outerR;
      const x2 = cx + Math.cos(a1) * outerR;
      const y2 = cy + Math.sin(a1) * outerR;
      doc.triangle(cx, cy, x1, y1, x2, y2, "F");
    }
    startAngle += sweep;
  }

  // Hollow inner ring
  doc.setFillColor(...COLORS.white);
  doc.circle(cx, cy, innerR, "F");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(10);
  doc.setTextColor(...COLORS.navy);
  doc.text(String(total), cx, cy + 2, { align: "center" });
  doc.setFont("helvetica", "normal");
  doc.setFontSize(6);
  doc.setTextColor(...COLORS.muted);
  doc.text("ITEMS", cx, cy + 9, { align: "center" });
  return true;
}

/** Draw historical actuals + dashed forecast trajectory with 80% & 95% bands. */
function drawForecastChart(doc, x, y, w, h, historical, forecastPts, currency) {
  const hist = (Array.isArray(historical) ? historical : [])
    .slice(-30)
    .map((p) => ({
      date: p?.date || "",
      val: Number(p?.close ?? p?.actual ?? p?.price),
    }))
    .filter((p) => Number.isFinite(p.val));

  const fcst = (Array.isArray(forecastPts) ? forecastPts : [])
    .map((p) => ({
      date: p?.date || "",
      val: Number(p?.point_estimate ?? p?.predicted_price),
      l80: Number(p?.lower_80),
      u80: Number(p?.upper_80),
      l95: Number(p?.lower_95),
      u95: Number(p?.upper_95),
    }))
    .filter((p) => Number.isFinite(p.val));

  if (fcst.length === 0) return false;

  const allVals = [
    ...hist.map((p) => p.val),
    ...fcst.flatMap((p) =>
      [p.val, p.l80, p.u80, p.l95, p.u95].filter((v) => Number.isFinite(v))
    ),
  ];
  const minV = Math.min(...allVals);
  const maxV = Math.max(...allVals);
  const span = maxV - minV || 1;
  const totalCount = Math.max(2, hist.length + fcst.length);

  const padL = 44;
  const padR = 12;
  const padT = 18;
  const padB = 22;
  const plotX = x + padL;
  const plotY = y + padT;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const xAt = (idx) => plotX + (idx / (totalCount - 1)) * plotW;
  const yAt = (val) => plotY + ((maxV - val) / span) * plotH;

  // Frame
  doc.setFillColor(...COLORS.surface);
  doc.setDrawColor(...COLORS.border);
  doc.setLineWidth(0.5);
  doc.roundedRect(x, y, w, h, 4, 4, "FD");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.2);
  doc.setTextColor(...COLORS.navyMid);
  doc.text(`Actual vs. Forecast Trajectory with Uncertainty Bands ${TAG_INTERPRETATION}`, x + 10, y + 11.5);

  // Horizontal grid
  doc.setFont("helvetica", "normal");
  doc.setFontSize(6.6);
  doc.setTextColor(...COLORS.muted);
  for (let i = 0; i <= 2; i += 1) {
    const gy = plotY + (plotH * i) / 2;
    const gv = maxV - (span * i) / 2;
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.35);
    doc.line(plotX, gy, plotX + plotW, gy);
    doc.text(gv.toFixed(0), x + 6, gy + 2.2);
  }

  // Forecast cutoff divider
  const cutoffIdx = Math.max(0, hist.length - 1);
  if (hist.length > 0) {
    doc.setDrawColor(...COLORS.slate);
    doc.setLineWidth(0.5);
    if (doc.setLineDashPattern) doc.setLineDashPattern([2, 2], 0);
    doc.line(xAt(cutoffIdx), plotY, xAt(cutoffIdx), plotY + plotH);
    if (doc.setLineDashPattern) doc.setLineDashPattern([], 0);
  }

  // Draw shaded 95% & 80% uncertainty bands
  const drawBand = (lowKey, highKey, fillRgb) => {
    doc.setFillColor(...fillRgb);
    for (let i = 0; i < fcst.length - 1; i += 1) {
      const a = fcst[i];
      const b = fcst[i + 1];
      if (
        !Number.isFinite(a[lowKey]) ||
        !Number.isFinite(a[highKey]) ||
        !Number.isFinite(b[lowKey]) ||
        !Number.isFinite(b[highKey])
      ) {
        continue;
      }
      const x1 = xAt(hist.length + i);
      const x2 = xAt(hist.length + i + 1);
      doc.triangle(x1, yAt(a[highKey]), x2, yAt(b[highKey]), x2, yAt(b[lowKey]), "F");
      doc.triangle(x1, yAt(a[highKey]), x2, yAt(b[lowKey]), x1, yAt(a[lowKey]), "F");
    }
  };
  drawBand("l95", "u95", [219, 234, 254]); // soft blue 95%
  drawBand("l80", "u80", [191, 219, 254]); // deeper blue 80%

  // Historical actual line (solid navy/blue)
  doc.setDrawColor(...COLORS.navy);
  doc.setLineWidth(1.3);
  for (let i = 1; i < hist.length; i += 1) {
    doc.line(xAt(i - 1), yAt(hist[i - 1].val), xAt(i), yAt(hist[i].val));
  }

  // Forecast estimate line (dashed cyan/blue)
  doc.setDrawColor(...COLORS.blue);
  doc.setLineWidth(1.3);
  if (doc.setLineDashPattern) doc.setLineDashPattern([3, 2], 0);
  if (hist.length > 0) {
    doc.line(
      xAt(hist.length - 1),
      yAt(hist[hist.length - 1].val),
      xAt(hist.length),
      yAt(fcst[0].val)
    );
  }
  for (let i = 1; i < fcst.length; i += 1) {
    doc.line(
      xAt(hist.length + i - 1),
      yAt(fcst[i - 1].val),
      xAt(hist.length + i),
      yAt(fcst[i].val)
    );
  }
  if (doc.setLineDashPattern) doc.setLineDashPattern([], 0);

  // Legend
  const ly = y + h - 7;
  doc.setFontSize(6.6);
  doc.setTextColor(...COLORS.navy);
  doc.text("— Actual Close", plotX, ly);
  doc.setTextColor(...COLORS.blue);
  doc.text("-- Forecast Estimate", plotX + 66, ly);
  doc.setTextColor(...COLORS.muted);
  doc.text("Shaded: 80% / 95% conformal bands", plotX + 148, ly);
  const last = fcst[fcst.length - 1];
  doc.text(
    `End: ${safeShortDate(last.date)} (${safeMoney(last.val, currency)})`,
    plotX + plotW,
    ly,
    { align: "right" }
  );
  return true;
}

/**
 * Build an institutional equity research PDF document from the real
 * Supervisor Agent view model (`extractOrchestrationViewModel`).
 */
export function buildResearchReportPdfDoc(vm, analysisPeriod = "") {
  const doc = new jsPDF({ orientation: "portrait", unit: "pt", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 38;
  const maxWidth = pageWidth - margin * 2;
  let y = 38;

  const ensureSpace = (needed = 40) => {
    if (y + needed > pageHeight - 46) {
      doc.addPage();
      y = 54;
    }
  };

  const addSectionHeading = (title, tag = "") => {
    ensureSpace(36);
    doc.setFont("helvetica", "bold");
    doc.setFontSize(11);
    doc.setTextColor(...COLORS.navyMid);
    doc.text(title, margin, y);
    if (tag) {
      const titleW = doc.getTextWidth(title);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(7.2);
      doc.setTextColor(...COLORS.muted);
      doc.text(tag, margin + titleW + 8, y);
    }
    y += 5;
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.75);
    doc.line(margin, y, pageWidth - margin, y);
    y += 12;
  };

  const addParagraph = (text, fontSize = 8.9, color = COLORS.body, extraGap = 4) => {
    doc.setFont("helvetica", "normal");
    doc.setFontSize(fontSize);
    doc.setTextColor(...color);
    const lines = doc.splitTextToSize(String(text || NA), maxWidth);
    for (const line of lines) {
      ensureSpace(13);
      doc.text(line, margin, y);
      y += fontSize + 3.4;
    }
    y += extraGap;
  };

  const addStyledTable = (headers, rows, colWidths) => {
    const rowH = 16;
    ensureSpace(rowH * 2);

    // Header row
    doc.setFillColor(...COLORS.navy);
    doc.rect(margin, y - 10, maxWidth, rowH, "F");
    doc.setFont("helvetica", "bold");
    doc.setFontSize(8);
    doc.setTextColor(...COLORS.white);
    let cx = margin + 6;
    headers.forEach((h, idx) => {
      doc.text(String(h), cx, y + 1);
      cx += colWidths[idx];
    });
    y += rowH;

    rows.forEach((cells, rIdx) => {
      ensureSpace(rowH + 4);
      doc.setFillColor(...(rIdx % 2 === 0 ? COLORS.surface : COLORS.white));
      doc.setDrawColor(...COLORS.border);
      doc.setLineWidth(0.3);
      doc.rect(margin, y - 10, maxWidth, rowH, "FD");
      let rx = margin + 6;
      cells.forEach((val, cIdx) => {
        const isFirst = cIdx === 0;
        doc.setFont("helvetica", isFirst ? "bold" : "normal");
        doc.setFontSize(8);
        const textColor =
          val === NA ? COLORS.muted : isFirst ? COLORS.navyMid : COLORS.body;
        doc.setTextColor(...textColor);
        const clipped = doc.splitTextToSize(String(val ?? NA), colWidths[cIdx] - 10);
        doc.text(clipped[0] || NA, rx, y + 1);
        rx += colWidths[cIdx];
      });
      y += rowH;
    });
    y += 8;
  };

  // ── 1. REPORT HEADER BANNER ────────────────────────────────────────
  doc.setFillColor(...COLORS.navy);
  doc.rect(0, 0, pageWidth, 92, "F");
  doc.setFillColor(...COLORS.lime);
  doc.rect(0, 92, pageWidth, 3, "F");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.5);
  doc.setTextColor(...COLORS.lime);
  doc.text("STOCKLY  |  INSTITUTIONAL MULTI-AGENT EQUITY RESEARCH REPORT", margin, 26);

  const titleName = vm?.company?.companyName || vm?.company?.ticker || "Equity Report";
  const titleTicker = vm?.company?.ticker ? ` (${vm.company.ticker})` : "";
  doc.setFontSize(17.5);
  doc.setTextColor(...COLORS.white);
  doc.text(`${titleName}${titleTicker}`, margin, 51);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  doc.setTextColor(215, 226, 240);
  const metaParts = [
    vm?.company?.market ? `Exchange: ${vm.company.market}` : null,
    analysisPeriod ? `Period: ${analysisPeriod}` : null,
    vm?.orchestrationStatus ? `Status: ${vm.orchestrationStatus}` : null,
    vm?.generatedAtUtc ? `Report Date: ${safeShortDate(vm.generatedAtUtc)}` : null,
  ].filter(Boolean);
  doc.text(metaParts.join("   |   "), margin, 72);

  y = 116;

  // ── 2. EXECUTIVE SUMMARY + 5 COMPACT KPI CARDS ────────────────────
  addSectionHeading("1. Executive Summary", TAG_INTERPRETATION);

  const kpiCards = [
    ["Profitability", vm?.fundamental?.profitabilityClassification || NA],
    ["Tech Trend", vm?.technical?.trend || NA],
    ["Sentiment", vm?.newsSentiment?.overallLabel || NA],
    ["Risk Level", vm?.riskAnalysis?.overallRiskLevel || NA],
    [
      `Forecast (${vm?.forecast?.horizon || "—"})`,
      vm?.forecast?.available
        ? safeNum(vm.forecast.expectedReturnPct, "%")
        : NA,
    ],
  ];
  const gap = 8;
  const cardW = (maxWidth - gap * 4) / 5;
  const cardH = 44;
  ensureSpace(cardH + 12);
  kpiCards.forEach(([label, val], idx) => {
    const kx = margin + idx * (cardW + gap);
    doc.setFillColor(...COLORS.surface);
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.5);
    doc.roundedRect(kx, y, cardW, cardH, 3, 3, "FD");
    doc.setFillColor(...getToneColor(val));
    doc.rect(kx, y, cardW, 3, "F");

    doc.setFont("helvetica", "bold");
    doc.setFontSize(6.6);
    doc.setTextColor(...COLORS.muted);
    doc.text(label.toUpperCase(), kx + 6, y + 15);

    doc.setFont("helvetica", "bold");
    doc.setFontSize(8.8);
    doc.setTextColor(...(val === NA ? COLORS.muted : COLORS.navy));
    const lines = doc.splitTextToSize(String(val), cardW - 12);
    doc.text(lines[0] || NA, kx + 6, y + 32);
  });
  y += cardH + 14;

  addParagraph(
    vm?.conciseSummary || vm?.executiveOverview || "No consolidated summary returned."
  );

  // ── 3. FUNDAMENTAL ANALYSIS ───────────────────────────────────────
  addSectionHeading("2. Fundamental Analysis", TAG_CALCULATED);
  if (vm?.fundamental?.available) {
    addStyledTable(
      ["Financial Metric", "Value", "Classification"],
      [
        ["Sector / Industry", [vm.fundamental.sector, vm.fundamental.industry].filter(Boolean).join(" / ") || NA, TAG_FACTUAL],
        ["Profitability Class", vm.fundamental.profitabilityClassification || NA, TAG_INTERPRETATION],
        ["ROE", safeNum(vm.fundamental.roePct, "%"), TAG_CALCULATED],
        ["Net Profit Margin", safeNum(vm.fundamental.netMarginPct, "%"), TAG_CALCULATED],
        ["Revenue Growth (YoY)", safeNum(vm.fundamental.revenueGrowthYoyPct, "%"), TAG_CALCULATED],
        ["Debt / Equity", safeNum(vm.fundamental.debtToEquity), TAG_CALCULATED],
        ["Gross / Operating Margin", `${safeNum(vm.fundamental.grossMarginPct, "%")} / ${safeNum(vm.fundamental.operatingMarginPct, "%")}`, TAG_CALCULATED],
        ["P/E / P/B Ratio", `${safeNum(vm.fundamental.peRatio)} / ${safeNum(vm.fundamental.pbRatio)}`, TAG_CALCULATED],
        ["Data Quality", vm.fundamental.dataQualityStatus || NA, TAG_INTERPRETATION],
      ],
      [150, 210, maxWidth - 360]
    );
  } else {
    addParagraph("Fundamental Analysis output was unavailable for this run.", 8.8, COLORS.muted);
  }

  // ── 4. TECHNICAL ANALYSIS ─────────────────────────────────────────
  addSectionHeading("3. Technical Analysis", TAG_CALCULATED);
  if (vm?.technical?.available) {
    const techSeries =
      vm?.technical?.priceSeries?.length >= 2
        ? vm.technical.priceSeries
        : vm?.forecast?.historicalActuals || [];
    if (techSeries.length >= 2) {
      ensureSpace(124);
      if (drawHistoricalPriceChart(doc, margin, y, maxWidth, 112, techSeries, vm.company?.currency)) {
        y += 122;
      }
    }
    addStyledTable(
      ["Indicator", "Value", "Notes"],
      [
        ["Latest Close", safeMoney(vm.technical.latestClose, vm.company?.currency), `Bar date: ${vm.technical.latestBarDate || NA}`],
        ["Price Trend", vm.technical.trend || NA, TAG_INTERPRETATION],
        ["RSI (14)", safeNum(vm.technical.rsi14), "Momentum oscillator"],
        ["SMA 20 / 50 / 200", `${safeNum(vm.technical.sma20)} / ${safeNum(vm.technical.sma50)} / ${safeNum(vm.technical.sma200)}`, "Simple moving averages"],
        ["EMA 12 / 26 / 50", `${safeNum(vm.technical.ema12)} / ${safeNum(vm.technical.ema26)} / ${safeNum(vm.technical.ema50)}`, "Exponential moving averages"],
        ["MACD / Signal", `${safeNum(vm.technical.macd)} / ${safeNum(vm.technical.macdSignal)}`, "Trend-following momentum"],
        ["Volatility Regime", vm.technical.volatilityRegime || NA, TAG_INTERPRETATION],
      ],
      [150, 185, maxWidth - 335]
    );
  } else {
    addParagraph("Technical Analysis output was unavailable for this run.", 8.8, COLORS.muted);
  }

  // ── 5. NEWS & SENTIMENT ───────────────────────────────────────────
  addSectionHeading("4. News & Sentiment Analysis", TAG_INTERPRETATION);
  if (vm?.newsSentiment?.available) {
    const counts = vm.newsSentiment.sentimentCounts;
    const hasChart = counts && counts.positive + counts.neutral + counts.negative > 0;
    if (hasChart) {
      ensureSpace(108);
      doc.setFillColor(...COLORS.surface);
      doc.setDrawColor(...COLORS.border);
      doc.roundedRect(margin, y, maxWidth, 96, 4, 4, "FD");
      drawSentimentDoughnut(doc, margin + 58, y + 48, 34, 20, counts);

      const lx = margin + 120;
      doc.setFont("helvetica", "bold");
      doc.setFontSize(9.5);
      doc.setTextColor(...COLORS.navy);
      doc.text(`Overall Sentiment: ${vm.newsSentiment.overallLabel || NA}`, lx, y + 24);

      doc.setFont("helvetica", "normal");
      doc.setFontSize(8.5);
      doc.setTextColor(...COLORS.body);
      doc.text(
        `Mean Score: ${safeNum(vm.newsSentiment.overallScore, "", 4)}   |   Mean Confidence: ${safeNum(vm.newsSentiment.overallConfidence, "", 4)}`,
        lx,
        y + 40
      );
      doc.setTextColor(...COLORS.green);
      doc.text(`● Positive: ${counts.positive}`, lx, y + 58);
      doc.setTextColor(...COLORS.slate);
      doc.text(`● Neutral: ${counts.neutral}`, lx + 86, y + 58);
      doc.setTextColor(...COLORS.red);
      doc.text(`● Negative: ${counts.negative}`, lx + 168, y + 58);
      doc.setTextColor(...COLORS.muted);
      doc.text(
        `News articles: ${vm.newsSentiment.newsCount ?? 0}   |   Official filings: ${vm.newsSentiment.officialCount ?? 0}`,
        lx,
        y + 76
      );
      y += 108;
    } else {
      addParagraph(
        `Overall: ${vm.newsSentiment.overallLabel || NA} | Score: ${safeNum(vm.newsSentiment.overallScore, "", 4)} | Confidence: ${safeNum(vm.newsSentiment.overallConfidence, "", 4)} | Items: ${vm.newsSentiment.classifiedItemsCount ?? NA}`
      );
    }

    const renderNewsGroup = (items, heading) => {
      if (!items?.length) return;
      ensureSpace(24);
      doc.setFont("helvetica", "bold");
      doc.setFontSize(8.6);
      doc.setTextColor(...COLORS.navyMid);
      doc.text(`${heading} ${TAG_FACTUAL}`, margin, y);
      y += 11;
      for (const it of items.slice(0, 6)) {
        ensureSpace(22);
        const title = it.title || it.headline || "Item";
        doc.setFont("helvetica", "normal");
        doc.setFontSize(8.2);
        if (it.url && typeof doc.textWithLink === "function") {
          doc.setTextColor(...COLORS.blue);
          const clipped = doc.splitTextToSize(`• ${title}`, maxWidth)[0] || title;
          doc.textWithLink(clipped, margin + 4, y, { url: it.url });
        } else {
          doc.setTextColor(...COLORS.body);
          doc.text(doc.splitTextToSize(`• ${title}`, maxWidth)[0] || title, margin + 4, y);
        }
        y += 10;
        doc.setFontSize(7.2);
        doc.setTextColor(...COLORS.muted);
        doc.text(
          `   ${it.source || NA}  |  Published: ${safeShortDate(it.published_at)}  |  Sentiment: ${it.sentiment_label || NA}`,
          margin + 4,
          y
        );
        y += 11;
      }
      y += 3;
    };

    renderNewsGroup(vm.newsSentiment.newsItems, "Financial News Articles");
    renderNewsGroup(vm.newsSentiment.officialItems, "Official Corporate Announcements");
  } else {
    addParagraph("News & Sentiment output was unavailable for this run.", 8.8, COLORS.muted);
  }

  // ── 6. RISK ANALYSIS ──────────────────────────────────────────────
  addSectionHeading("5. Risk Analysis", TAG_CALCULATED);
  if (vm?.riskAnalysis?.available) {
    const riskCards = [
      ["Risk Level", vm.riskAnalysis.overallRiskLevel || NA],
      ["21d Volatility", safeNum(vm.riskAnalysis.vol21dAnnPct, "%")],
      ["5d 5% VaR", safeNum(vm.riskAnalysis.var5dPct, "%")],
      ["5d 5% CVaR", safeNum(vm.riskAnalysis.cvar5dPct, "%")],
      ["52w Drawdown", safeNum(vm.riskAnalysis.drawdown52wPct, "%")],
      ["Downside Beta", safeNum(vm.riskAnalysis.downsideBeta60d, "", 3)],
    ];
    const rg = 6;
    const rw = (maxWidth - rg * 5) / 6;
    ensureSpace(46);
    riskCards.forEach(([lbl, val], idx) => {
      const rx = margin + idx * (rw + rg);
      doc.setFillColor(...COLORS.surface);
      doc.setDrawColor(...COLORS.border);
      doc.roundedRect(rx, y, rw, 38, 3, 3, "FD");
      doc.setFont("helvetica", "bold");
      doc.setFontSize(6.2);
      doc.setTextColor(...COLORS.muted);
      doc.text(lbl.toUpperCase(), rx + 5, y + 13);
      doc.setFontSize(8.8);
      doc.setTextColor(...(val === NA ? COLORS.muted : COLORS.navy));
      doc.text(String(val), rx + 5, y + 28);
    });
    y += 48;

    const methodLine = `Estimation Methods — 21d Volatility: ${vm.riskAnalysis.vol21dType || NA}  |  5d Tail Risk: ${vm.riskAnalysis.tailType || NA}`;
    addParagraph(methodLine, 8, COLORS.muted, 2);
    if (vm.riskAnalysis.volFallbackReason) {
      addParagraph(`Fallback Explanation (Volatility): ${vm.riskAnalysis.volFallbackReason}`, 7.8, COLORS.muted, 2);
    }
    if (vm.riskAnalysis.tailFallbackReason) {
      addParagraph(`Fallback Explanation (Tail Risk): ${vm.riskAnalysis.tailFallbackReason}`, 7.8, COLORS.muted, 2);
    }
    y += 4;
  } else {
    addParagraph("Risk Analysis output was unavailable for this run.", 8.8, COLORS.muted);
  }

  // ── 7. FORECAST ANALYSIS ──────────────────────────────────────────
  addSectionHeading("6. Forecast Analysis", TAG_INTERPRETATION);
  if (vm?.forecast?.available) {
    if (vm.forecast.forecastPoints?.length > 0) {
      ensureSpace(130);
      if (
        drawForecastChart(
          doc,
          margin,
          y,
          maxWidth,
          118,
          vm.forecast.historicalActuals,
          vm.forecast.forecastPoints,
          vm.company?.currency
        )
      ) {
        y += 128;
      }
    }
    addStyledTable(
      ["Forecast Field", "Value", "Note"],
      [
        ["Horizon / Target Date", `${vm.forecast.horizon || NA}  (${vm.forecast.forecastEndDate || NA})`, "Model projection, not actual"],
        ["Projected Close", safeMoney(vm.forecast.forecastEndPrice, vm.company?.currency), `Direction: ${vm.forecast.direction || NA}`],
        ["Expected Return", safeNum(vm.forecast.expectedReturnPct, "%"), "Over forecast horizon"],
        ["Uncertainty Band", `${safeMoney(vm.forecast.lowerBound, vm.company?.currency)} – ${safeMoney(vm.forecast.upperBound, vm.company?.currency)}`, "95% / 80% conformal interval"],
        ["Model", vm.forecast.modelName || vm.forecast.modelKind || NA, vm.forecast.modelVersion || vm.forecast.modelKind || NA],
      ],
      [140, 210, maxWidth - 350]
    );
  } else {
    addParagraph("Forecast output was unavailable for this run.", 8.8, COLORS.muted);
  }

  // ── 8. CROSS-AGENT SYNTHESIS & DEVIL'S ADVOCATE ───────────────────
  addSectionHeading("7. Cross-Agent Synthesis & Devil's Advocate", TAG_INTERPRETATION);
  const daLevel =
    vm?.devilsAdvocateRaw?.overall_challenge_level ||
    vm?.devilsAdvocate?.overall_challenge_level ||
    "INSUFFICIENT_DATA";
  const daComp =
    vm?.devilsAdvocateRaw?.data_completeness_status ||
    vm?.devilsAdvocate?.data_completeness_status ||
    NA;
  addParagraph(
    `Devil's Advocate Status: ${daLevel}   |   Completeness: ${daComp}   |   Challenges: ${
      vm?.devilsAdvocateRaw?.challenge_count ?? vm?.devilsAdvocate?.challenge_count ?? 0
    }`,
    8.6,
    COLORS.navyMid
  );

  if (vm?.agreements?.length) {
    addParagraph("Cross-Agent Agreements:", 8.4, COLORS.limeDark, 1);
    vm.agreements.forEach((ag) => addParagraph(`• ${ag}`, 8.2, COLORS.body, 1));
  }
  if (vm?.conflicts?.length) {
    addParagraph("Disagreements / Conflicts Flagged:", 8.4, COLORS.red, 1);
    vm.conflicts.forEach((ch) =>
      addParagraph(
        `• ${ch.rule_id || "Rule"} (${ch.severity || NA}): ${ch.explanation || ch.summary || ch.message || NA}`,
        8.2,
        COLORS.body,
        1
      )
    );
  } else if (vm?.incompleteNotices?.length) {
    addParagraph("Incomplete Data Notices:", 8.4, COLORS.amber, 1);
    vm.incompleteNotices.forEach((n) => addParagraph(`• ${n}`, 8.2, COLORS.muted, 1));
  }

  // ── 9. SOURCES, METHODOLOGY & CLASSIFICATION LEGEND ───────────────
  addSectionHeading("8. Supporting Sources & Methodology", TAG_FACTUAL);
  if (vm?.dataSources?.length) {
    addStyledTable(
      ["Agent", "Provider / Source", "Freshness", "Retrieved UTC"],
      vm.dataSources.slice(0, 12).map((src) => [
        src.agent || NA,
        src.source || NA,
        src.freshness_status || NA,
        safeShortDate(src.retrieved_at),
      ]),
      [100, 210, 90, maxWidth - 400]
    );
  } else {
    addParagraph("No source metadata returned.", 8.4, COLORS.muted);
  }

  const allUrls = [
    ...(vm?.newsSentiment?.newsItems || []),
    ...(vm?.newsSentiment?.officialItems || []),
  ].filter((it) => it?.url);
  if (allUrls.length > 0) {
    addParagraph("Clickable Source Links:", 8.3, COLORS.navyMid, 1);
    for (const it of allUrls.slice(0, 8)) {
      ensureSpace(14);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(7.6);
      doc.setTextColor(...COLORS.blue);
      const display = `• ${truncateUrl(it.url, 86)}`;
      if (typeof doc.textWithLink === "function") {
        doc.textWithLink(display, margin + 4, y, { url: it.url });
      } else {
        doc.text(display, margin + 4, y);
      }
      y += 11;
    }
    y += 4;
  }

  if (vm?.limitations?.length) {
    addParagraph("Limitations & Missing Data Disclosures:", 8.3, COLORS.navyMid, 1);
    vm.limitations.slice(0, 10).forEach((lim) => addParagraph(`• ${lim}`, 7.8, COLORS.muted, 1));
  }

  // ── 10. DATA CLASSIFICATION & FINAL DISCLAIMER ────────────────────
  ensureSpace(58);
  doc.setFillColor(...COLORS.surfaceAlt);
  doc.setDrawColor(...COLORS.border);
  doc.roundedRect(margin, y, maxWidth, 48, 4, 4, "FD");
  doc.setFont("helvetica", "bold");
  doc.setFontSize(7.6);
  doc.setTextColor(...COLORS.navy);
  doc.text("DATA CLASSIFICATION & DISCLAIMER", margin + 10, y + 13);
  doc.setFont("helvetica", "normal");
  doc.setFontSize(7.2);
  doc.setTextColor(...COLORS.muted);
  doc.text(
    `${TAG_FACTUAL} provider data & links  |  ${TAG_CALCULATED} deterministic math  |  ${TAG_INTERPRETATION} model & AI synthesis.`,
    margin + 10,
    y + 25
  );
  const discLines = doc.splitTextToSize(
    vm?.disclaimer ||
      "Informational research synthesis only; not investment advice. No Buy, Sell, or Hold recommendation is generated.",
    maxWidth - 20
  );
  doc.text(discLines[0] || "", margin + 10, y + 38);

  // Consistent running headers (pages 2+) & footers (all pages)
  const totalPages = doc.getNumberOfPages();
  for (let p = 1; p <= totalPages; p += 1) {
    doc.setPage(p);
    if (p > 1) {
      doc.setFont("helvetica", "bold");
      doc.setFontSize(7.5);
      doc.setTextColor(...COLORS.navyMid);
      doc.text(
        `STOCKLY EQUITY RESEARCH  |  ${vm?.company?.ticker || titleName}`,
        margin,
        24
      );
      doc.setDrawColor(...COLORS.border);
      doc.setLineWidth(0.5);
      doc.line(margin, 30, pageWidth - margin, 30);
    }
    doc.setDrawColor(...COLORS.border);
    doc.setLineWidth(0.4);
    doc.line(margin, pageHeight - 30, pageWidth - margin, pageHeight - 30);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(7.5);
    doc.setTextColor(...COLORS.muted);
    doc.text(
      `Generated ${safeShortDate(vm?.generatedAtUtc)}  ·  Informational Only — Not Investment Advice`,
      margin,
      pageHeight - 18
    );
    doc.text(`Page ${p} of ${totalPages}`, pageWidth - margin, pageHeight - 18, {
      align: "right",
    });
  }

  return doc;
}

export function downloadResearchReportPdf(vm, analysisPeriod = "") {
  const doc = buildResearchReportPdfDoc(vm, analysisPeriod);
  const safeTicker = String(vm?.company?.ticker || "STOCK").replace(/[^A-Za-z0-9._-]/g, "_");
  doc.save(`${safeTicker}_Supervisor_Research_Report.pdf`);
}

/**
 * Build an institutional PDF document from a persisted `ResearchReport` row
 * (Research History), reusing the same palette, running headers, and footers.
 */
export function buildPersistedReportPdfDoc(report, task = null) {
  const doc = new jsPDF({ orientation: "portrait", unit: "pt", format: "a4" });
  const pageWidth = doc.internal.pageSize.getWidth();
  const pageHeight = doc.internal.pageSize.getHeight();
  const margin = 38;
  const maxWidth = pageWidth - margin * 2;
  let y = 38;

  const ensureSpace = (needed = 22) => {
    if (y + needed > pageHeight - 46) {
      doc.addPage();
      y = 54;
    }
  };

  doc.setFillColor(...COLORS.navy);
  doc.rect(0, 0, pageWidth, 84, "F");
  doc.setFillColor(...COLORS.lime);
  doc.rect(0, 84, pageWidth, 3, "F");

  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.5);
  doc.setTextColor(...COLORS.lime);
  doc.text("STOCKLY  |  SAVED INSTITUTIONAL EQUITY RESEARCH REPORT", margin, 26);

  doc.setFontSize(16.5);
  doc.setTextColor(...COLORS.white);
  const title = task?.company_name
    ? `${task.company_name} (${task.ticker || NA})`
    : `Research Report (${String(report?.task_id || "").slice(0, 8)})`;
  doc.text(title, margin, 49);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);
  doc.setTextColor(215, 226, 240);
  const meta = [
    task?.market ? `Exchange: ${task.market}` : null,
    task?.analysis_period ? `Period: ${task.analysis_period}` : null,
    report?.created_at ? `Saved: ${safeShortDate(report.created_at)}` : null,
  ].filter(Boolean);
  doc.text(meta.join("   |   "), margin, 68);

  y = 108;
  const addBlock = (text, isBold = false, size = 8.9, color = COLORS.body) => {
    doc.setFont("helvetica", isBold ? "bold" : "normal");
    doc.setFontSize(size);
    doc.setTextColor(...color);
    const wrapped = doc.splitTextToSize(String(text || ""), maxWidth);
    for (const ln of wrapped) {
      ensureSpace(13);
      doc.text(ln, margin, y);
      y += size + 3.4;
    }
    y += 3;
  };

  if (report?.summary) {
    addBlock("Executive Summary", true, 10.5, COLORS.navyMid);
    addBlock(report.summary);
    y += 4;
  }

  for (const raw of String(report?.report_content || "").split(/\r?\n/)) {
    const line = raw.trim();
    if (!line) {
      y += 4;
      continue;
    }
    if (line.startsWith("#")) {
      addBlock(line.replace(/^#+\s*/, ""), true, 10.2, COLORS.navyMid);
    } else if (line.startsWith("|")) {
      addBlock(line, false, 7.6, COLORS.body);
    } else {
      addBlock(line, false, 8.6, COLORS.body);
    }
  }

  if (report?.limitations) {
    y += 4;
    addBlock("Limitations", true, 10.2, COLORS.navyMid);
    addBlock(report.limitations, false, 8.2, COLORS.muted);
  }

  const totalPages = doc.getNumberOfPages();
  for (let p = 1; p <= totalPages; p += 1) {
    doc.setPage(p);
    if (p > 1) {
      doc.setFont("helvetica", "bold");
      doc.setFontSize(7.5);
      doc.setTextColor(...COLORS.navyMid);
      doc.text(`STOCKLY SAVED REPORT  |  ${task?.ticker || "EQUITY"}`, margin, 24);
      doc.setDrawColor(...COLORS.border);
      doc.line(margin, 30, pageWidth - margin, 30);
    }
    doc.setDrawColor(...COLORS.border);
    doc.line(margin, pageHeight - 30, pageWidth - margin, pageHeight - 30);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(7.5);
    doc.setTextColor(...COLORS.muted);
    doc.text("Informational Only — Not Investment Advice", margin, pageHeight - 18);
    doc.text(`Page ${p} of ${totalPages}`, pageWidth - margin, pageHeight - 18, {
      align: "right",
    });
  }
  return doc;
}

export function downloadPersistedReportPdf(report, task = null) {
  const doc = buildPersistedReportPdfDoc(report, task);
  const safeTicker = String(task?.ticker || "STOCK").replace(/[^A-Za-z0-9._-]+/g, "_");
  const shortId = String(report?.task_id || "report").slice(0, 8);
  doc.save(`${safeTicker}_research_report_${shortId}.pdf`);
}
