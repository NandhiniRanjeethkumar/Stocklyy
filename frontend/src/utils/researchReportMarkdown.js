/**
 * Canonical frontend Markdown research report builder (Task 15.4).
 * Reuses the exact `extractOrchestrationViewModel` object shared by
 * FullResearchReportModal and researchReportPdf so exports stay consistent.
 */

const NA = "Not Available";
export const TAG_FACTUAL = "[Retrieved Factual Data]";
export const TAG_CALCULATED = "[Calculated Metrics]";
export const TAG_INTERPRETATION = "[AI-Generated / Model Interpretations]";

function fmt(val, suffix = "") {
  if (val === null || val === undefined || val === "") return NA;
  return `${val}${suffix}`;
}

function fmtNum(val, suffix = "", decimals = 2) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return NA;
  }
  return `${Number(val).toFixed(decimals)}${suffix}`;
}

function sanitizeFilename(raw) {
  return String(raw || "STOCK").replace(/[^A-Za-z0-9._-]+/g, "_");
}

export function buildResearchReportMarkdown(vm, analysisPeriod = "") {
  if (!vm || typeof vm !== "object") {
    throw new Error("Cannot export report: orchestration view model is unavailable.");
  }

  const lines = [
    `# Unified Stock Research Report: ${vm.company.companyName || vm.company.ticker || "Equity"} (${vm.company.ticker || NA}, ${vm.company.market || NA})`,
    "",
    `- **Generated UTC:** ${fmt(vm.generatedAtUtc)}`,
    `- **Analysis Period:** ${fmt(analysisPeriod)}`,
    `- **Orchestration Status:** ${fmt(vm.orchestrationStatus)}`,
    `- **Workflow Engine:** ${fmt(vm.workflowEngine)}`,
    "",
    "### Data Classification Legend",
    `- **${TAG_FACTUAL}:** Direct values, filings, headlines, URLs, and timestamps retrieved from providers.`,
    `- **${TAG_CALCULATED}:** Deterministic ratios, technical indicators, volatility, VaR/CVaR, and drawdown statistics.`,
    `- **${TAG_INTERPRETATION}:** Model outputs, sentiment classifications, ML forecasts, and Devil's Advocate findings.`,
    "",
    "## Executive Summary",
    `${TAG_INTERPRETATION} ${vm.conciseSummary || vm.executiveOverview || NA}`,
    "",
    "## 1. Company Overview",
    `**${TAG_FACTUAL}**`,
    `- **Company Name:** ${fmt(vm.company.companyName)}`,
    `- **Ticker:** ${fmt(vm.company.ticker)}`,
    `- **Market:** ${fmt(vm.company.market)}`,
    `- **Sector / Industry:** ${fmt(vm.company.sector)} / ${fmt(vm.company.industry)}`,
    `- **Currency:** ${fmt(vm.company.currency)}`,
    "",
    "## 2. Fundamental Analysis",
  ];

  if (vm.fundamental?.available) {
    lines.push(
      `**${TAG_CALCULATED}**`,
      `- **ROE:** ${fmtNum(vm.fundamental.roePct, "%")} | **Net Margin:** ${fmtNum(vm.fundamental.netMarginPct, "%")} | **Revenue Growth (YoY):** ${fmtNum(vm.fundamental.revenueGrowthYoyPct, "%")} | **Debt/Equity:** ${fmtNum(vm.fundamental.debtToEquity)}`,
      `**${TAG_INTERPRETATION}**`,
      `- **Profitability Classification:** ${fmt(vm.fundamental.profitabilityClassification)}`,
      `- **Data Quality:** ${fmt(vm.fundamental.dataQualityStatus)}`
    );
  } else {
    lines.push(
      `- **Not Available:** ${vm.agentStatusMap?.fundamental?.error || "Fundamental output unavailable."}`
    );
  }

  lines.push("", "## 3. Technical Analysis");
  if (vm.technical?.available) {
    lines.push(
      `**${TAG_FACTUAL}**`,
      `- **Latest Bar Date:** ${fmt(vm.technical.latestBarDate)} | **Close:** ${fmtNum(vm.technical.latestClose)}`,
      `**${TAG_CALCULATED}**`,
      `- **RSI (14):** ${fmtNum(vm.technical.rsi14)} | **SMA 20/50/200:** ${fmtNum(vm.technical.sma20)} / ${fmtNum(vm.technical.sma50)} / ${fmtNum(vm.technical.sma200)} | **MACD:** ${fmtNum(vm.technical.macd)}`,
      `**${TAG_INTERPRETATION}**`,
      `- **Trend:** ${fmt(vm.technical.trend)} | **Volatility Regime:** ${fmt(vm.technical.volatilityRegime)}`
    );
  } else {
    lines.push(
      `- **Not Available:** ${vm.agentStatusMap?.technical?.error || "Technical output unavailable."}`
    );
  }

  lines.push("", "## 4. News & Sentiment Analysis");
  if (vm.newsSentiment?.available) {
    lines.push(
      `**${TAG_FACTUAL}**`,
      `- **Classified Items:** ${fmt(vm.newsSentiment.classifiedItemsCount)} (News: ${fmt(vm.newsSentiment.newsCount)}, Official Filings: ${fmt(vm.newsSentiment.officialCount)})`,
      `**${TAG_INTERPRETATION}**`,
      `- **Overall Sentiment:** ${fmt(vm.newsSentiment.overallLabel)} (Score: ${fmtNum(vm.newsSentiment.overallScore, "", 4)}, Confidence: ${fmtNum(vm.newsSentiment.overallConfidence, "", 4)})`
    );
    const allItems = [
      ...(vm.newsSentiment.newsItems || []),
      ...(vm.newsSentiment.officialItems || []),
    ];
    for (const it of allItems.slice(0, 12)) {
      const title = it.title || it.headline || NA;
      const link = it.url ? `[${title}](${it.url})` : title;
      lines.push(
        `- ${link} — ${it.source || NA} | Published: ${it.published_at || NA} | Sentiment: ${it.sentiment_label || NA}`
      );
    }
  } else {
    lines.push(
      `- **Not Available:** ${vm.agentStatusMap?.news_sentiment?.error || "News & Sentiment output unavailable."}`
    );
  }

  lines.push("", "## 5. Risk Assessment");
  if (vm.riskAnalysis?.available) {
    lines.push(
      `**${TAG_CALCULATED}**`,
      `- **21d Volatility:** ${fmtNum(vm.riskAnalysis.vol21dAnnPct, "%")} (${fmt(vm.riskAnalysis.vol21dType)}) | **5d 5% VaR/CVaR:** ${fmtNum(vm.riskAnalysis.var5dPct, "%")} / ${fmtNum(vm.riskAnalysis.cvar5dPct, "%")} | **52w Drawdown:** ${fmtNum(vm.riskAnalysis.drawdown52wPct, "%")}`,
      `**${TAG_INTERPRETATION}**`,
      `- **Overall Risk Level:** ${fmt(vm.riskAnalysis.overallRiskLevel)}`
    );
  } else {
    lines.push(
      `- **Not Available:** ${vm.agentStatusMap?.risk_analysis?.error || "Risk Analysis output unavailable."}`
    );
  }

  lines.push("", "## 6. Forecast Analysis");
  if (vm.forecast?.available) {
    lines.push(
      `**${TAG_INTERPRETATION}**`,
      `- **Horizon:** ${fmt(vm.forecast.horizon)} | **Target Date:** ${fmt(vm.forecast.forecastEndDate)} | **Projected Price:** ${fmtNum(vm.forecast.forecastEndPrice)} (${fmtNum(vm.forecast.expectedReturnPct, "%")})`,
      `- **Uncertainty Band:** ${fmtNum(vm.forecast.lowerBound)} to ${fmtNum(vm.forecast.upperBound)}`,
      `- **Model:** ${fmt(vm.forecast.modelName || vm.forecast.modelKind)}`
    );
  } else {
    lines.push(
      `- **Not Available:** ${vm.agentStatusMap?.forecast?.error || "Forecast output unavailable."}`
    );
  }

  lines.push("", "## 7. Cross-Agent Agreements", `**${TAG_INTERPRETATION}**`);
  if (vm.agreements?.length) {
    for (const a of vm.agreements) lines.push(`- ${a}`);
  } else {
    lines.push("- No cross-agent alignment confirmed from available outputs.");
  }

  lines.push("", "## 8. Devil's Advocate Conflicts", `**${TAG_INTERPRETATION}**`);
  const daLevel =
    vm.devilsAdvocateRaw?.overall_challenge_level ||
    vm.devilsAdvocate?.overall_challenge_level ||
    "INSUFFICIENT_DATA";
  const daComp =
    vm.devilsAdvocateRaw?.data_completeness_status ||
    vm.devilsAdvocate?.data_completeness_status ||
    NA;
  lines.push(`- **Status:** ${daLevel} | **Completeness:** ${daComp}`);
  for (const ch of vm.conflicts || []) {
    lines.push(
      `- **${ch.rule_id || "RULE"} (${ch.severity || NA}):** ${ch.explanation || ch.summary || ch.message || NA}`
    );
  }
  for (const n of vm.incompleteNotices || []) {
    lines.push(`- Incomplete notice: ${n}`);
  }

  lines.push("", "## 9. Supporting Sources & Timestamps", `**${TAG_FACTUAL}**`);
  if (vm.dataSources?.length) {
    for (const src of vm.dataSources) {
      lines.push(
        `- **${src.agent || "source"}:** ${src.source || NA} (Freshness: ${src.freshness_status || NA}, Retrieved: ${src.retrieved_at || NA})`
      );
    }
  } else {
    lines.push("- No source metadata returned.");
  }

  lines.push("", "## 10. Missing Data, Limitations & Uncertainty");
  if (vm.limitations?.length) {
    for (const lim of vm.limitations) lines.push(`- ${lim}`);
  } else {
    lines.push("- No additional limitations reported.");
  }

  lines.push(
    "",
    "---",
    `**Disclaimer:** ${vm.disclaimer || "Informational research synthesis only; not investment advice. No Buy, Sell, or Hold recommendation is issued."}`
  );

  return lines.join("\n");
}

export function triggerBlobDownload(blob, filename) {
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}

export function downloadResearchReportMarkdownFile(vm, analysisPeriod = "") {
  const md = buildResearchReportMarkdown(vm, analysisPeriod);
  const safeTicker = sanitizeFilename(vm?.company?.ticker || "STOCK");
  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  triggerBlobDownload(blob, `${safeTicker}_Supervisor_Research_Report.md`);
}
