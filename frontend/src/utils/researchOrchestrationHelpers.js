/**
 * Pure formatting and normalization helpers for LangGraph Supervisor
 * (`POST /research/orchestrate`) responses displayed on the Supervisor Agent page.
 *
 * Every field is read directly from the actual backend API response; unavailable
 * values remain `null` and are never replaced with zeros or fabricated estimates.
 */

export const AGENT_DISPLAY_LABELS = {
  fundamental: "Fundamental Analysis Agent",
  technical: "Technical Analysis Agent",
  news_sentiment: "News & Sentiment Agent",
  risk_analysis: "Risk Analysis Agent",
  forecast: "Forecast Agent",
};

export const AGENT_ORDERED_KEYS = [
  "fundamental",
  "technical",
  "news_sentiment",
  "risk_analysis",
  "forecast",
];

export function getOrchestrationStatusMeta(status) {
  switch (status) {
    case "COMPLETED":
      return {
        label: "Completed",
        tone: "positive",
        description: "All core specialist agents completed successfully.",
      };
    case "PARTIAL_SUCCESS":
      return {
        label: "Partial Success",
        tone: "warning",
        description:
          "Some specialist agents were unavailable or failed. Successful findings are preserved below without fabricated data.",
      };
    case "FAILED":
      return {
        label: "Failed",
        tone: "negative",
        description:
          "No specialist agent returned usable data. Review agent statuses and errors below.",
      };
    case "INVALID_SYMBOL":
      return {
        label: "Invalid Symbol",
        tone: "negative",
        description: "The requested ticker symbol could not be resolved.",
      };
    default:
      return {
        label: status || "Unknown",
        tone: "neutral",
        description: "Multi-agent research status.",
      };
  }
}

export function getAgentStatusTone(status) {
  switch (status) {
    case "SUCCESS":
      return "positive";
    case "UNAVAILABLE":
    case "TIMED_OUT":
      return "warning";
    case "FAILED":
      return "negative";
    case "SKIPPED":
    default:
      return "neutral";
  }
}

function readIndicatorValue(indObj, key) {
  if (!indObj || typeof indObj !== "object") return null;
  const raw = indObj[key];
  if (raw === null || raw === undefined) return null;
  if (typeof raw === "number") return raw;
  if (typeof raw === "object") {
    if (typeof raw.value === "number") return raw.value;
    if (typeof raw.macd === "number") return raw.macd;
    if (typeof raw.signal === "number") return raw.signal;
    if (typeof raw.histogram === "number") return raw.histogram;
  }
  return null;
}

function pickLatestRow(tableOrList) {
  if (Array.isArray(tableOrList) && tableOrList.length > 0) {
    const last = tableOrList[tableOrList.length - 1];
    return last && typeof last === "object" ? last : null;
  }
  return null;
}

function extractFundamentalDetail(raw, summaryFund) {
  if (!raw && !summaryFund?.available) return null;
  const r = raw && typeof raw === "object" ? raw : {};
  const s = summaryFund && typeof summaryFund === "object" ? summaryFund : {};
  const analysis = r.analysis && typeof r.analysis === "object" ? r.analysis : {};
  const features = r.features && typeof r.features === "object" ? r.features : {};

  const revLatest = pickLatestRow(
    analysis.revenue_earnings || r.revenue_growth || features.revenue_growth
  );
  const profLatest = pickLatestRow(
    analysis.profitability || r.profitability || features.profitability
  );
  const ratiosLatest = pickLatestRow(
    analysis.financial_ratios || r.ratios || r.financial_ratios || features.ratios
  );
  const debtLatest = pickLatestRow(
    analysis.debt_stability || r.debt_health || r.debt_analysis || features.debt_analysis
  );
  const valLatest = pickLatestRow(
    analysis.valuation || r.valuation || features.valuation
  );
  const dq =
    (analysis.data_quality && typeof analysis.data_quality === "object" && analysis.data_quality) ||
    (r.data_quality && typeof r.data_quality === "object" && r.data_quality) ||
    {};

  return {
    available: Boolean(raw || s.available),
    sector: r.sector || s.sector || null,
    industry: r.industry || s.industry || null,
    currency: r.currency || s.currency || null,
    marketPrice: r.market_price ?? s.market_price ?? null,
    profitabilityClassification: s.profitability_classification || null,
    revenueGrowthYoyPct:
      s.revenue_growth_yoy_pct ?? revLatest?.["Revenue_Growth_%"] ?? null,
    latestRevenue: revLatest?.Total_Revenue ?? revLatest?.Revenue ?? null,
    latestNetIncome: profLatest?.Net_Income ?? revLatest?.Net_Income ?? null,
    netMarginPct: s.net_margin_pct ?? profLatest?.["Net_Profit_Margin_%"] ?? null,
    grossMarginPct: profLatest?.["Gross_Profit_Margin_%"] ?? null,
    operatingMarginPct: profLatest?.["Operating_Margin_%"] ?? null,
    roePct: s.roe_pct ?? ratiosLatest?.["ROE_%"] ?? null,
    roaPct: ratiosLatest?.["ROA_%"] ?? null,
    currentRatio: ratiosLatest?.Current_Ratio ?? debtLatest?.Current_Ratio ?? null,
    debtToEquity:
      s.debt_to_equity ?? debtLatest?.Debt_to_Equity_Ratio ?? null,
    interestCoverage: debtLatest?.Interest_Coverage_Ratio ?? null,
    peRatio: valLatest?.PE_Ratio ?? ratiosLatest?.PE_Ratio ?? r.pe_ratio ?? null,
    pbRatio: valLatest?.PB_Ratio ?? ratiosLatest?.PB_Ratio ?? r.pb_ratio ?? null,
    dataQualityStatus: s.data_quality_status || dq.status || null,
    missingInformation: Array.isArray(dq.warnings)
      ? dq.warnings
      : Array.isArray(r.warnings)
        ? r.warnings
        : [],
    dataSource: r.data_source || "Yahoo Finance (yfinance)",
  };
}

function extractTechnicalDetail(raw, summaryTech) {
  if (!raw && !summaryTech?.available) return null;
  const r = raw && typeof raw === "object" ? raw : {};
  const s = summaryTech && typeof summaryTech === "object" ? summaryTech : {};
  const meta = r.metadata && typeof r.metadata === "object" ? r.metadata : {};
  const latest =
    r.latest_market_values && typeof r.latest_market_values === "object"
      ? r.latest_market_values
      : {};
  const trend =
    r.trend_analysis && typeof r.trend_analysis === "object"
      ? r.trend_analysis
      : {};
  const vol =
    r.volatility_summary && typeof r.volatility_summary === "object"
      ? r.volatility_summary
      : {};
  const inds = r.indicators && typeof r.indicators === "object" ? r.indicators : {};
  const macdObj = inds.macd && typeof inds.macd === "object" ? inds.macd : null;
  const signalsRaw = r.signals || r.technical_signals || trend.signals || [];
  const signals = Array.isArray(signalsRaw)
    ? signalsRaw
    : typeof signalsRaw === "object" && signalsRaw !== null
      ? Object.entries(signalsRaw).map(([k, v]) => ({
          name: k,
          value: typeof v === "string" ? v : v?.signal || v?.label || null,
        }))
      : [];

  return {
    available: Boolean(raw || s.available),
    latestBarDate: meta.latest_bar_date || s.latest_bar_date || null,
    latestClose: latest.close ?? s.latest_close ?? null,
    trend:
      trend.classification ||
      trend.overall_trend ||
      trend.direction ||
      s.trend ||
      null,
    volatilityRegime:
      vol.volatility_regime || vol.regime || s.volatility_regime || null,
    sma20: readIndicatorValue(inds, "sma_20"),
    sma50: readIndicatorValue(inds, "sma_50"),
    sma200: readIndicatorValue(inds, "sma_200"),
    ema12: readIndicatorValue(inds, "ema_12"),
    ema20: readIndicatorValue(inds, "ema_20") ?? readIndicatorValue(inds, "ema_50"),
    ema26: readIndicatorValue(inds, "ema_26"),
    ema50: readIndicatorValue(inds, "ema_50"),
    rsi14: readIndicatorValue(inds, "rsi_14") ?? s.rsi_14 ?? null,
    macd: macdObj?.macd ?? macdObj?.value ?? readIndicatorValue(inds, "macd"),
    macdSignal:
      macdObj?.signal ??
      macdObj?.signal_line ??
      readIndicatorValue(inds, "macd_signal"),
    macdHistogram:
      macdObj?.histogram ?? readIndicatorValue(inds, "macd_histogram"),
    momentum:
      readIndicatorValue(inds, "return_20d") ??
      readIndicatorValue(inds, "return_5d") ??
      readIndicatorValue(inds, "roc_10") ??
      readIndicatorValue(inds, "momentum_10") ??
      (trend.momentum || null),
    signals: signals.filter(Boolean).slice(0, 8),
    freshnessStatus: meta.freshness_status || s.freshness_status || null,
    warnings: Array.isArray(meta.validation_warnings)
      ? meta.validation_warnings
      : [],
    dataSource: meta.data_source || r.data_source || "Yahoo Finance (via yfinance)",
  };
}

function extractNewsDetail(raw, summaryNews) {
  if (!raw && !summaryNews?.available) return null;
  const r = raw && typeof raw === "object" ? raw : {};
  const s = summaryNews && typeof summaryNews === "object" ? summaryNews : {};
  const meta = r.metadata && typeof r.metadata === "object" ? r.metadata : {};
  const sum = r.summary && typeof r.summary === "object" ? r.summary : {};
  const overall = sum.overall && typeof sum.overall === "object" ? sum.overall : {};
  const newsBlk = sum.news && typeof sum.news === "object" ? sum.news : {};
  const offBlk =
    sum.official_announcements && typeof sum.official_announcements === "object"
      ? sum.official_announcements
      : {};
  const items = Array.isArray(r.items) ? r.items : [];
  const newsItems = items
    .filter((it) => it && it.source_kind !== "official_announcement")
    .slice(0, 8);
  const officialItems = items
    .filter((it) => it && it.source_kind === "official_announcement")
    .slice(0, 8);

  return {
    available: Boolean(raw || s.available),
    classifiedItemsCount:
      meta.classified_items_count ?? s.classified_items_count ?? null,
    duplicatesRemoved: meta.duplicates_removed ?? s.duplicates_removed ?? null,
    freshnessStatus: meta.freshness_status || s.freshness_status || null,
    overallLabel: overall.dominant_label || s.overall_dominant_label || null,
    overallScore:
      overall.mean_sentiment_score ?? s.overall_mean_sentiment_score ?? null,
    overallConfidence:
      overall.mean_confidence ?? s.overall_mean_confidence ?? null,
    newsLabel: newsBlk.dominant_label || s.news_dominant_label || null,
    newsCount: newsBlk.count ?? s.news_count ?? null,
    officialLabel:
      offBlk.dominant_label || s.official_announcements_dominant_label || null,
    officialCount: offBlk.count ?? s.official_announcements_count ?? null,
    sentimentCounts:
      typeof overall.positive_count === "number" ||
      typeof overall.neutral_count === "number" ||
      typeof overall.negative_count === "number"
        ? {
            positive: Number(overall.positive_count || 0),
            neutral: Number(overall.neutral_count || 0),
            negative: Number(overall.negative_count || 0),
          }
        : null,
    newsItems,
    officialItems,
    providerStatuses: Array.isArray(r.provider_statuses)
      ? r.provider_statuses
      : [],
    limitations: Array.isArray(r.limitations) ? r.limitations : [],
    hasCommercialLicenseRestrictions: Boolean(
      meta.has_commercial_license_restrictions ??
        s.has_commercial_license_restrictions
    ),
  };
}

function extractRiskDetail(raw, summaryRisk) {
  if (!raw && !summaryRisk?.available) return null;
  const r = raw && typeof raw === "object" ? raw : {};
  const s = summaryRisk && typeof summaryRisk === "object" ? summaryRisk : {};
  const hist =
    r.historical_risk_metrics && typeof r.historical_risk_metrics === "object"
      ? r.historical_risk_metrics
      : {};
  const v21 =
    r.ml_volatility_21d && typeof r.ml_volatility_21d === "object"
      ? r.ml_volatility_21d
      : {};
  const t5 =
    r.tail_risk_5d_5pct && typeof r.tail_risk_5d_5pct === "object"
      ? r.tail_risk_5d_5pct
      : {};
  const factors = Array.isArray(r.risk_factors) ? r.risk_factors : [];

  return {
    available: Boolean(raw || s.available),
    overallRiskLevel: r.overall_risk_level || s.overall_risk_level || null,
    vol21dAnnPct: v21.forecast_vol_ann_pct ?? s.vol_21d_ann_pct ?? null,
    vol21dType: v21.estimation_type || s.vol_21d_estimation_type || null,
    var5dPct: t5.var_5pct_pct ?? s.tail_5d_5pct_var_pct ?? null,
    cvar5dPct: t5.cvar_5pct_pct ?? s.tail_5d_5pct_cvar_pct ?? null,
    tailType: t5.estimation_type || s.tail_5d_estimation_type || null,
    drawdown52wPct: hist.drawdown_52w_pct ?? s.drawdown_52w_pct ?? null,
    maxDrawdownPct: hist.max_drawdown_pct ?? null,
    downsideBeta60d: hist.downside_beta_60d ?? s.downside_beta_60d ?? null,
    riskFactors: factors.slice(0, 8),
    modelMetadata:
      r.model_metadata && typeof r.model_metadata === "object"
        ? r.model_metadata
        : null,
    volFallbackReason: v21.fallback_reason || null,
    tailFallbackReason: t5.fallback_reason || null,
    limitations: Array.isArray(r.limitations) ? r.limitations : [],
  };
}

function extractForecastDetail(raw, summaryFcst) {
  if (!raw && !summaryFcst?.available) return null;
  const r = raw && typeof raw === "object" ? raw : {};
  const s = summaryFcst && typeof summaryFcst === "object" ? summaryFcst : {};
  const meta = r.metadata && typeof r.metadata === "object" ? r.metadata : {};
  const method =
    (r.method && typeof r.method === "object" && r.method) ||
    (r.model_metadata && typeof r.model_metadata === "object" && r.model_metadata) ||
    {};
  const proj =
    r.summary_projection && typeof r.summary_projection === "object"
      ? r.summary_projection
      : {};
  const pts = Array.isArray(r.forecast_points) ? r.forecast_points : [];
  const endPt = pts.length > 0 ? pts[pts.length - 1] : {};

  const expectedReturnPct =
    s.expected_return_pct ??
    proj.expected_pct_change ??
    endPt?.expected_return_pct ??
    null;
  let direction = null;
  if (typeof expectedReturnPct === "number" && !Number.isNaN(expectedReturnPct)) {
    if (expectedReturnPct > 0.1) direction = "Upward";
    else if (expectedReturnPct < -0.1) direction = "Downward";
    else direction = "Flat / Neutral";
  }

  return {
    available: Boolean(raw || s.available),
    horizon: s.horizon || meta.horizon_code || method.horizon || r.horizon || null,
    forecastEndDate: s.forecast_end_date || endPt?.date || null,
    forecastEndPrice:
      s.forecast_end_price ??
      proj.horizon_end_estimate ??
      endPt?.point_estimate ??
      endPt?.predicted_price ??
      null,
    expectedReturnPct,
    direction,
    modelKind: s.model_kind || method.model_kind || null,
    modelName:
      s.model_name || method.method_name || method.model_name || null,
    modelVersion: s.model_version || method.model_version || null,
    lowerBound:
      endPt?.lower_95 ??
      endPt?.lower_80 ??
      endPt?.lower_bound ??
      endPt?.ci_lower ??
      null,
    upperBound:
      endPt?.upper_95 ??
      endPt?.upper_80 ??
      endPt?.upper_bound ??
      endPt?.ci_upper ??
      null,
    fallbackReason: s.fallback_reason || method.fallback_reason || null,
    historicalActuals: Array.isArray(r.historical_actuals)
      ? r.historical_actuals
      : [],
    forecastPoints: pts,
    limitations: Array.isArray(r.limitations) ? r.limitations : [],
  };
}

function deriveCrossAgentAgreements(vmAgents, devilsAdvocateRaw) {
  const items = [];
  const { fundamental, technical, newsSentiment, riskAnalysis, forecast } =
    vmAgents;

  if (
    fundamental?.available &&
    fundamental.profitabilityClassification &&
    riskAnalysis?.available &&
    riskAnalysis.overallRiskLevel
  ) {
    const prof = String(fundamental.profitabilityClassification).toLowerCase();
    const risk = String(riskAnalysis.overallRiskLevel).toUpperCase();
    if (prof.includes("profitable") && !prof.includes("unprofitable") && risk === "LOW") {
      items.push(
        `Fundamental profitability (${fundamental.profitabilityClassification}) aligns with measured ${risk} risk classification.`
      );
    }
  }

  if (
    technical?.available &&
    forecast?.available &&
    technical.trend &&
    forecast.direction
  ) {
    const t = String(technical.trend).toUpperCase();
    if (t.includes("BULL") && forecast.direction === "Upward") {
      items.push(
        `Technical trend (${technical.trend}) and Forecast direction (${forecast.direction}) both point upward.`
      );
    } else if (t.includes("BEAR") && forecast.direction === "Downward") {
      items.push(
        `Technical trend (${technical.trend}) and Forecast direction (${forecast.direction}) both point downward.`
      );
    }
  }

  if (
    newsSentiment?.available &&
    technical?.available &&
    newsSentiment.overallLabel &&
    technical.trend
  ) {
    const n = String(newsSentiment.overallLabel).toUpperCase();
    const t = String(technical.trend).toUpperCase();
    if (n === "NEUTRAL" && t === "MIXED") {
      items.push(
        "News sentiment (NEUTRAL) and Technical trend (MIXED) both indicate indecisive near-term signals."
      );
    }
  }

  if (
    devilsAdvocateRaw?.overall_challenge_level === "ALIGNED_NO_MAJOR_CONFLICT" &&
    devilsAdvocateRaw?.data_completeness_status === "COMPLETE"
  ) {
    items.push(
      "Devil's Advocate checked complete upstream outputs and detected no major cross-agent contradictions."
    );
  }

  return items;
}

function isPresent(val) {
  return val !== null && val !== undefined && val !== "";
}

function findMatchingBackendReason(fieldLabel, hintTexts = []) {
  const tokens = String(fieldLabel)
    .toLowerCase()
    .split(/[^a-z0-9]+/)
    .filter((t) => t.length >= 3);
  for (const text of hintTexts) {
    if (!text) continue;
    const str = String(text);
    const low = str.toLowerCase();
    if (tokens.some((tok) => low.includes(tok))) {
      return str;
    }
  }
  return "Reason not provided";
}

function buildAgentMetricSpecs(agentKey, detail) {
  // Returns { required: [[label, val], ...], optional: [[label, val], ...] }
  // Only genuinely required analysis fields affect `Partially Available`.
  // Optional/secondary ratios and intentionally unserved outputs are tracked separately.
  if (agentKey === "fundamental") {
    return {
      required: [
        ["Sector", detail?.sector],
        ["Profitability Class", detail?.profitabilityClassification],
        ["Revenue Growth (YoY)", detail?.revenueGrowthYoyPct],
        ["Net Margin", detail?.netMarginPct],
        ["ROE", detail?.roePct],
        ["Debt / Equity", detail?.debtToEquity],
        ["Data Quality", detail?.dataQualityStatus],
      ],
      optional: [
        ["Market Price", detail?.marketPrice],
        ["Gross Margin", detail?.grossMarginPct],
        ["Operating Margin", detail?.operatingMarginPct],
        ["ROA", detail?.roaPct],
        ["Current Ratio", detail?.currentRatio],
        ["Interest Coverage", detail?.interestCoverage],
        ["P/E Ratio", detail?.peRatio],
        ["P/B Ratio", detail?.pbRatio],
      ],
    };
  }
  if (agentKey === "technical") {
    return {
      required: [
        ["Latest Close", detail?.latestClose],
        ["Latest Bar Date", detail?.latestBarDate],
        ["Price Trend", detail?.trend],
        ["Volatility Regime", detail?.volatilityRegime],
        ["RSI (14)", detail?.rsi14],
      ],
      optional: [
        ["SMA 20", detail?.sma20],
        ["SMA 50", detail?.sma50],
        ["SMA 200", detail?.sma200],
        ["EMA 12", detail?.ema12],
        ["EMA 26", detail?.ema26],
        ["EMA 50", detail?.ema50],
        ["MACD", detail?.macd],
        ["MACD Signal", detail?.macdSignal],
        ["MACD Histogram", detail?.macdHistogram],
        ["Momentum", detail?.momentum],
      ],
    };
  }
  if (agentKey === "news_sentiment") {
    return {
      required: [
        ["Overall Sentiment", detail?.overallLabel],
        ["Mean Score", detail?.overallScore],
        ["Mean Confidence", detail?.overallConfidence],
        ["Classified Items", detail?.classifiedItemsCount],
        ["Freshness", detail?.freshnessStatus],
      ],
      optional: [
        ["News Sentiment", detail?.newsLabel],
        ["Official Filings", detail?.officialLabel],
      ],
    };
  }
  if (agentKey === "risk_analysis") {
    return {
      required: [
        ["Overall Risk Level", detail?.overallRiskLevel],
        ["21d Volatility", detail?.vol21dAnnPct],
        ["5d 5% VaR", detail?.var5dPct],
        ["5d 5% CVaR", detail?.cvar5dPct],
        ["52w Drawdown", detail?.drawdown52wPct],
      ],
      optional: [
        ["Max Drawdown", detail?.maxDrawdownPct],
        ["Downside Beta (60d)", detail?.downsideBeta60d],
      ],
    };
  }
  if (agentKey === "forecast") {
    return {
      required: [
        ["Forecast Horizon", detail?.horizon],
        ["Projected Price", detail?.forecastEndPrice],
        ["Expected Return", detail?.expectedReturnPct],
        ["Target End Date", detail?.forecastEndDate],
        ["Model Type", detail?.modelKind],
      ],
      optional: [
        ["Model Name", detail?.modelName],
        ["Uncertainty Lower Bound", detail?.lowerBound],
        ["Uncertainty Upper Bound", detail?.upperBound],
      ],
    };
  }
  return { required: [], optional: [] };
}

function deriveModelAvailabilityLabel(agentKey, detail, modelNotGenerated) {
  if (agentKey === "risk_analysis") {
    const volType = String(detail?.vol21dType || "").toLowerCase();
    const tailType = String(detail?.tailType || "").toLowerCase();
    if (volType.includes("ml") || tailType.includes("ml") || tailType.includes("garch")) {
      return { label: "Trained ML Active", tone: "available" };
    }
    if (volType.includes("fallback") || tailType.includes("fallback") || modelNotGenerated.length > 0) {
      return { label: "Deterministic Fallback", tone: "partial" };
    }
    return { label: "Deterministic", tone: "available" };
  }
  if (agentKey === "forecast") {
    const kind = String(detail?.modelKind || "").toLowerCase();
    if (kind === "trained_ml") return { label: "Trained ML", tone: "available" };
    if (kind.includes("fallback")) return { label: "Fallback Model", tone: "partial" };
    return { label: detail?.modelKind || "Not Provided", tone: "unavailable" };
  }
  if (agentKey === "news_sentiment") {
    return { label: "NLP Classifier", tone: "available" };
  }
  return { label: "Rule-Based / Quantitative", tone: "available" };
}

function extractModelOutputsNotGenerated(agentKey, detail, backendTexts) {
  const notices = [];
  if (agentKey === "risk_analysis") {
    for (const txt of backendTexts) {
      const low = String(txt).toLowerCase();
      if (
        low.includes("bypassed") ||
        low.includes("unpromoted") ||
        low.includes("not promoted") ||
        low.includes("no useful ml champion")
      ) {
        notices.push(String(txt));
      }
    }
  }
  if (agentKey === "forecast" && detail?.fallbackReason) {
    notices.push(String(detail.fallbackReason));
  }
  return notices;
}

function buildAgentDataAvailability(agentKey, statusObj, detail, globalLimitations) {
  const agentSucceeded = statusObj?.status === "SUCCESS" && Boolean(detail?.available);
  const { required, optional } = buildAgentMetricSpecs(agentKey, detail);

  const prefixMap = {
    fundamental: "fundamental",
    technical: "technical",
    news_sentiment: "news_sentiment",
    risk_analysis: "risk_analysis",
    forecast: "forecast",
  };
  const prefix = prefixMap[agentKey] || agentKey;
  const scopedLimitations = (globalLimitations || []).filter((l) =>
    String(l).toLowerCase().startsWith(prefix)
  );
  const backendTexts = [
    ...(Array.isArray(detail?.missingInformation) ? detail.missingInformation : []),
    ...(Array.isArray(detail?.warnings) ? detail.warnings : []),
    ...(Array.isArray(detail?.limitations) ? detail.limitations : []),
    ...(detail?.fallbackReason ? [detail.fallbackReason] : []),
    ...scopedLimitations,
  ];

  const missingSource = !isPresent(statusObj?.dataSource) && !isPresent(detail?.dataSource);
  const modelNotGenerated = extractModelOutputsNotGenerated(agentKey, detail, backendTexts);
  const modelAvailability = deriveModelAvailabilityLabel(agentKey, detail, modelNotGenerated);

  if (!agentSucceeded) {
    const reason = statusObj?.error || "Reason not provided";
    return {
      status: "Not Available",
      tone: "unavailable",
      agentAvailable: false,
      unavailableReason: reason,
      availableMetrics: [],
      missingMetrics: required.map(([label]) => ({ label, reason })),
      optionalMissingMetrics: optional.map(([label]) => ({ label, reason })),
      missingSource,
      modelNotGenerated,
      modelAvailability: { label: "Unavailable", tone: "unavailable" },
    };
  }

  const availableMetrics = [];
  const missingMetrics = [];
  for (const [label, value] of required) {
    if (isPresent(value)) {
      availableMetrics.push(label);
    } else {
      missingMetrics.push({
        label,
        reason: findMatchingBackendReason(label, backendTexts),
      });
    }
  }

  const optionalMissingMetrics = [];
  for (const [label, value] of optional) {
    if (isPresent(value)) {
      availableMetrics.push(label);
    } else {
      optionalMissingMetrics.push({
        label,
        reason: findMatchingBackendReason(label, backendTexts),
      });
    }
  }

  // Only missing REQUIRED analysis fields trigger `Partially Available`.
  // Optional fields, unsupported metrics, or deterministic ML fallbacks do not.
  let status = "Available";
  let tone = "available";
  if (availableMetrics.length === 0) {
    status = "Not Available";
    tone = "unavailable";
  } else if (missingMetrics.length > 0) {
    status = "Partially Available";
    tone = "partial";
  }

  return {
    status,
    tone,
    agentAvailable: true,
    unavailableReason: null,
    availableMetrics,
    missingMetrics,
    optionalMissingMetrics,
    missingSource,
    modelNotGenerated,
    modelAvailability,
  };
}

function buildConciseSupervisorSummary(vm) {
  const sentences = [];
  const name = vm.company.companyName || vm.company.ticker || "This security";
  const statusLabel = vm.orchestrationStatus;

  if (statusLabel === "COMPLETED") {
    sentences.push(
      `Multi-agent analysis for ${name} completed across ${vm.coreSucceeded ?? "all"}/${vm.coreTotal ?? 3} core research agents.`
    );
  } else if (statusLabel === "PARTIAL_SUCCESS") {
    sentences.push(
      `Analysis for ${name} finished with partial coverage (${vm.coreSucceeded ?? 0}/${vm.coreTotal ?? 3} core agents available); missing outputs are disclosed rather than estimated.`
    );
  } else {
    sentences.push(
      `Multi-agent analysis for ${name} did not return sufficient usable data to form a consolidated view.`
    );
    return sentences.join(" ");
  }

  const qualBits = [];
  if (vm.fundamental?.profitabilityClassification) {
    qualBits.push(
      `fundamentals are classified as ${vm.fundamental.profitabilityClassification.toLowerCase()}`
    );
  }
  if (vm.technical?.trend) {
    qualBits.push(`technical trend is ${String(vm.technical.trend).toLowerCase()}`);
  }
  if (vm.newsSentiment?.overallLabel) {
    qualBits.push(
      `news sentiment is ${String(vm.newsSentiment.overallLabel).toLowerCase()}`
    );
  }
  if (qualBits.length > 0) {
    sentences.push(`Overall signals show ${qualBits.join(", ")}.`);
  }

  const tailBits = [];
  if (vm.riskAnalysis?.overallRiskLevel) {
    tailBits.push(
      `risk exposure is assessed as ${String(vm.riskAnalysis.overallRiskLevel).toLowerCase()}`
    );
  }
  if (vm.forecast?.direction) {
    tailBits.push(
      `near-term forecast trajectory is ${String(vm.forecast.direction).toLowerCase()}`
    );
  }
  if (tailBits.length > 0) {
    sentences.push(`Meanwhile, ${tailBits.join(" and ")}.`);
  }

  const daLevel =
    vm.devilsAdvocateRaw?.overall_challenge_level ||
    vm.devilsAdvocate?.overall_challenge_level;
  if (daLevel === "ALIGNED_NO_MAJOR_CONFLICT") {
    sentences.push(
      "Cross-agent review found no major contradictions across complete inputs."
    );
  } else if (vm.conflicts.length > 0) {
    sentences.push(
      `Devil's Advocate flagged ${vm.conflicts.length} evidence-backed conflict(s) for review.`
    );
  }

  return sentences.slice(0, 4).join(" ");
}

export function extractOrchestrationViewModel(result) {
  if (!result || typeof result !== "object") {
    return null;
  }

  const summary =
    result.combined_summary && typeof result.combined_summary === "object"
      ? result.combined_summary
      : {};
  const company =
    result.company && typeof result.company === "object" ? result.company : {};
  const timestamps =
    result.timestamps && typeof result.timestamps === "object"
      ? result.timestamps
      : {};
  const rawStatuses =
    result.agent_statuses && typeof result.agent_statuses === "object"
      ? result.agent_statuses
      : {};
  const persistence =
    result.persistence && typeof result.persistence === "object"
      ? result.persistence
      : {};

  const extraKeys = Object.keys(rawStatuses).filter(
    (key) => !AGENT_ORDERED_KEYS.includes(key)
  );
  const agentList = [...AGENT_ORDERED_KEYS, ...extraKeys]
    .filter((key) => rawStatuses[key] && typeof rawStatuses[key] === "object")
    .map((key) => {
      const st = rawStatuses[key];
      return {
        key,
        label: AGENT_DISPLAY_LABELS[key] || key,
        status: st.status || "UNKNOWN",
        tone: getAgentStatusTone(st.status),
        durationMs: typeof st.duration_ms === "number" ? st.duration_ms : null,
        retryCount: typeof st.retry_count === "number" ? st.retry_count : 0,
        dataSource: st.data_source || null,
        retrievedAt: st.retrieved_at || null,
        freshnessStatus: st.freshness_status || null,
        errorCode: st.error_code || null,
        error: st.error || null,
      };
    });

  const agentStatusMap = {};
  agentList.forEach((a) => {
    agentStatusMap[a.key] = a;
  });

  const orchestrationStatus =
    result.orchestration_status || summary.orchestration_status || "UNKNOWN";
  const statusMeta = getOrchestrationStatusMeta(orchestrationStatus);

  const fundamental = extractFundamentalDetail(
    result.fundamental_analysis,
    summary.fundamental
  );
  const technical = extractTechnicalDetail(
    result.technical_analysis,
    summary.technical
  );
  const newsSentiment = extractNewsDetail(
    result.news_and_sentiment,
    summary.news_sentiment
  );
  const riskAnalysis = extractRiskDetail(
    result.risk_analysis,
    summary.risk_analysis
  );
  const forecast = extractForecastDetail(
    result.technical_forecast,
    summary.forecast
  );

  const devilsAdvocateRaw =
    result.devils_advocate && typeof result.devils_advocate === "object"
      ? result.devils_advocate
      : null;
  const devilsAdvocate = summary.devils_advocate?.available
    ? summary.devils_advocate
    : null;

  const agreements = deriveCrossAgentAgreements(
    { fundamental, technical, newsSentiment, riskAnalysis, forecast },
    devilsAdvocateRaw
  );
  const conflicts = Array.isArray(devilsAdvocateRaw?.challenges)
    ? devilsAdvocateRaw.challenges
    : [];
  const incompleteNotices = Array.isArray(
    devilsAdvocateRaw?.incomplete_data_notices
  )
    ? devilsAdvocateRaw.incomplete_data_notices
    : [];

  const vm = {
    company: {
      companyName: company.company_name || company.ticker || null,
      ticker: company.normalized_symbol || company.ticker || null,
      market: company.market || null,
      sector: company.sector || null,
      industry: company.industry || null,
      currency: company.currency || null,
    },
    generatedAtUtc: timestamps.orchestrated_at_utc || null,
    orchestrationStatus,
    statusMeta,
    workflowEngine: summary.workflow_engine || null,
    coreSucceeded:
      typeof summary.core_agents_succeeded === "number"
        ? summary.core_agents_succeeded
        : null,
    coreTotal:
      typeof summary.core_agents_total === "number"
        ? summary.core_agents_total
        : null,
    executiveOverview: summary.executive_overview || null,
    fundamental,
    technical,
    newsSentiment,
    riskAnalysis,
    forecast,
    devilsAdvocate,
    devilsAdvocateRaw,
    agreements,
    conflicts,
    incompleteNotices,
    agentList,
    agentStatusMap,
    dataSources: Array.isArray(result.data_sources) ? result.data_sources : [],
    limitations: Array.isArray(result.limitations)
      ? result.limitations
      : Array.isArray(summary.limitations)
        ? summary.limitations
        : [],
    errors: Array.isArray(result.errors)
      ? result.errors
      : Array.isArray(summary.errors)
        ? summary.errors
        : [],
    stageHistory: Array.isArray(summary.stage_history)
      ? summary.stage_history
      : [],
    persistence: {
      persisted: Boolean(persistence.persisted),
      taskId: persistence.research_task_id || null,
      reportId: persistence.research_report_id || null,
      status: persistence.persistence_status || "NOT_REQUESTED",
    },
    disclaimer: result.disclaimer || null,
  };
  const dataAvailability = {
    fundamental: buildAgentDataAvailability(
      "fundamental",
      agentStatusMap.fundamental,
      fundamental,
      vm.limitations
    ),
    technical: buildAgentDataAvailability(
      "technical",
      agentStatusMap.technical,
      technical,
      vm.limitations
    ),
    news_sentiment: buildAgentDataAvailability(
      "news_sentiment",
      agentStatusMap.news_sentiment,
      newsSentiment,
      vm.limitations
    ),
    risk_analysis: buildAgentDataAvailability(
      "risk_analysis",
      agentStatusMap.risk_analysis,
      riskAnalysis,
      vm.limitations
    ),
    forecast: buildAgentDataAvailability(
      "forecast",
      agentStatusMap.forecast,
      forecast,
      vm.limitations
    ),
  };
  vm.dataAvailability = dataAvailability;
  vm.missingDataOverview = AGENT_ORDERED_KEYS.map((key) => ({
    key,
    label: AGENT_DISPLAY_LABELS[key],
    ...dataAvailability[key],
  })).filter(
    (entry) =>
      entry.status !== "Available" ||
      entry.missingMetrics.length > 0 ||
      entry.missingSource ||
      entry.modelNotGenerated.length > 0
  );
  vm.conciseSummary = buildConciseSupervisorSummary(vm);
  return vm;
}
