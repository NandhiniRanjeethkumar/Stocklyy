/**
 * riskAnalysisHelpers.js
 * ======================
 * Pure formatting, provenance-badge, and chart-series builders strictly grounded
 * in actual `POST /api/risk/analyze` response fields.
 * Never fabricates missing values or substitutes 0 for unavailable metrics.
 */

export function isFiniteNumber(value) {
  if (value === null || value === undefined || value === "") return false;
  const num = Number(value);
  return Number.isFinite(num);
}

export function formatPercentValue(value, decimals = 2, signed = false) {
  if (!isFiniteNumber(value)) return "Unavailable";
  const num = Number(value);
  const fixed = num.toFixed(decimals);
  if (signed && num > 0) return `+${fixed}%`;
  return `${fixed}%`;
}

export function formatScalarValue(value, decimals = 2, suffix = "") {
  if (!isFiniteNumber(value)) return "Unavailable";
  const num = Number(value);
  const formatted = decimals === 0 ? String(Math.round(num)) : num.toFixed(decimals);
  return suffix ? `${formatted}${suffix}` : formatted;
}

export function formatUtcTimestamp(rawIso) {
  if (!rawIso || typeof rawIso !== "string") return "Unavailable";
  const dt = new Date(rawIso);
  if (Number.isNaN(dt.getTime())) return rawIso;
  return dt.toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZoneName: "short",
  });
}

export function getRiskLevelMeta(level) {
  const clean = String(level || "").trim().toUpperCase();
  switch (clean) {
    case "LOW":
      return { label: "LOW RISK", tone: "low", color: "#22c55e" };
    case "MODERATE":
      return { label: "MODERATE RISK", tone: "moderate", color: "#38bdf8" };
    case "ELEVATED":
      return { label: "ELEVATED RISK", tone: "elevated", color: "#f59e0b" };
    case "HIGH":
      return { label: "HIGH RISK", tone: "high", color: "#fb7185" };
    case "CRITICAL":
      return { label: "CRITICAL RISK", tone: "critical", color: "#ef4444" };
    default:
      return { label: "UNAVAILABLE", tone: "unavailable", color: "#8aa0bc" };
  }
}

export function getEstimationProvenance(estimationType, mlEligible = false, shaVerified = false) {
  const kind = String(estimationType || "").trim().toLowerCase();
  if (kind === "trained_ml" || mlEligible) {
    return {
      kind: "trained_ml",
      label: shaVerified ? "Trained ML · SHA256 Verified" : "Trained ML",
      tone: "ml",
    };
  }
  if (kind === "deterministic_fallback") {
    return {
      kind: "deterministic_fallback",
      label: "Deterministic Fallback",
      tone: "fallback",
    };
  }
  if (kind === "deterministic_calculation") {
    return {
      kind: "deterministic_calculation",
      label: "Deterministic Calculation",
      tone: "det",
    };
  }
  if (kind === "descriptive_historical_frequency") {
    return {
      kind: "descriptive_historical_frequency",
      label: "Historical Empirical Rate",
      tone: "det",
    };
  }
  return {
    kind: "unavailable",
    label: "Unavailable",
    tone: "unavailable",
  };
}

export function getChallengeSeverityMeta(levelOrSeverity) {
  const clean = String(levelOrSeverity || "").trim().toUpperCase();
  if (clean === "HIGH" || clean === "SEVERE_CONTRADICTION") {
    return { label: clean.replace(/_/g, " "), tone: "high" };
  }
  if (clean === "MEDIUM" || clean === "ELEVATED_CAUTION" || clean === "MODERATE_CAUTION") {
    return { label: clean.replace(/_/g, " "), tone: "medium" };
  }
  if (clean === "LOW" || clean === "ALIGNED_NO_MAJOR_CONFLICT") {
    return { label: clean.replace(/_/g, " "), tone: "aligned" };
  }
  return { label: clean ? clean.replace(/_/g, " ") : "UNAVAILABLE", tone: "unavailable" };
}

export function buildVolatilityChartSeries(riskData) {
  if (!riskData || typeof riskData !== "object") return [];
  const hist = riskData.historical_risk_metrics || {};
  const det = riskData.deterministic_fallbacks || {};
  const v5 = det.volatility_5d || {};
  const v21 = riskData.ml_volatility_21d || {};

  const candidates = [
    {
      key: "rv_20d",
      label: "20d RV",
      value: hist.rv_20d_ann_pct,
      source: "Historical Realised",
      kind: "deterministic_calculation",
    },
    {
      key: "rv_60d",
      label: "60d RV",
      value: hist.rv_60d_ann_pct,
      source: "Historical Realised",
      kind: "deterministic_calculation",
    },
    {
      key: "rv_252d",
      label: "252d RV",
      value: hist.rv_252d_ann_pct,
      source: "Historical Realised",
      kind: "deterministic_calculation",
    },
    {
      key: "ewma_30",
      label: "30d EWMA",
      value: hist.ewma_30_ann_pct,
      source: "Causal EWMA",
      kind: "deterministic_calculation",
    },
    {
      key: "downside_20d",
      label: "20d Downside",
      value: hist.downside_semivol_20d_ann_pct,
      source: "Downside Semivol",
      kind: "deterministic_calculation",
    },
    {
      key: "v5_det",
      label: "5d Forecast",
      value: v5.forecast_vol_ann_pct,
      source: v5.method_name || "5d Deterministic",
      kind: v5.estimation_type || "deterministic_calculation",
    },
    {
      key: "v21_ml",
      label: "21d Forecast",
      value: v21.forecast_vol_ann_pct,
      source: v21.method_name || "21d Forecast",
      kind: v21.estimation_type || "unavailable",
    },
    {
      key: "vix",
      label: hist.vix_symbol || "Market VIX",
      value: hist.vix_level,
      source: "Implied Benchmark VIX",
      kind: "deterministic_calculation",
    },
  ];

  return candidates
    .filter((item) => isFiniteNumber(item.value))
    .map((item) => ({
      ...item,
      value: Number(item.value),
    }));
}

export function buildDrawdownChartSeries(riskData) {
  if (!riskData || typeof riskData !== "object") return [];
  const hist = riskData.historical_risk_metrics || {};
  const dd21 = riskData.deterministic_fallbacks?.drawdown_21d || {};

  const candidates = [
    {
      key: "dd_52w",
      label: "Current 52w DD",
      value: hist.drawdown_52w_pct,
      kind: "deterministic_calculation",
    },
    {
      key: "dd21_med",
      label: "21d Median DD",
      value: dd21.historical_median_drawdown_pct,
      kind: dd21.estimation_type || "deterministic_calculation",
    },
    {
      key: "dd21_p10",
      label: "21d 10th-Pct DD",
      value: dd21.historical_p10_drawdown_pct,
      kind: dd21.estimation_type || "deterministic_calculation",
    },
    {
      key: "dd21_p05",
      label: "21d 5th-Pct DD",
      value: dd21.historical_p05_drawdown_pct,
      kind: dd21.estimation_type || "deterministic_calculation",
    },
    {
      key: "dd21_worst",
      label: "21d Worst Obs.",
      value: dd21.worst_observed_21d_drawdown_pct,
      kind: dd21.estimation_type || "deterministic_calculation",
    },
    {
      key: "hist_max_dd",
      label: "Hist. Max DD",
      value: hist.hist_max_drawdown_to_date_pct,
      kind: "deterministic_calculation",
    },
  ];

  return candidates
    .filter((item) => isFiniteNumber(item.value))
    .map((item) => ({
      ...item,
      value: Number(item.value),
    }));
}

export function buildTailRiskComparisonSeries(riskData) {
  if (!riskData || typeof riskData !== "object") return [];
  const tail5Promoted = riskData.tail_risk_5d_5pct || {};
  const tailDet = riskData.deterministic_fallbacks?.tail_risk_estimates || {};

  const rows = [];

  if (isFiniteNumber(tail5Promoted.var_5pct_pct) || isFiniteNumber(tail5Promoted.cvar_5pct_pct)) {
    rows.push({
      key: "h5_5pct_primary",
      label: "5d · 5% Tail",
      methodName: tail5Promoted.method_name || "5d 5% Tail Risk",
      estimationType: tail5Promoted.estimation_type || "unavailable",
      mlEligible: Boolean(tail5Promoted.ml_eligible),
      varPct: isFiniteNumber(tail5Promoted.var_5pct_pct) ? Number(tail5Promoted.var_5pct_pct) : null,
      cvarPct: isFiniteNumber(tail5Promoted.cvar_5pct_pct) ? Number(tail5Promoted.cvar_5pct_pct) : null,
      histSimVarPct: isFiniteNumber(tailDet.h5_5pct?.historical_sim_var_pct)
        ? Number(tailDet.h5_5pct.historical_sim_var_pct)
        : null,
      histSimCvarPct: isFiniteNumber(tailDet.h5_5pct?.historical_sim_cvar_pct)
        ? Number(tailDet.h5_5pct.historical_sim_cvar_pct)
        : null,
    });
  }

  const detSpecs = [
    { key: "h5_10pct", label: "5d · 10% Tail", entry: tailDet.h5_10pct },
    { key: "h21_5pct", label: "21d · 5% Tail", entry: tailDet.h21_5pct },
    { key: "h21_10pct", label: "21d · 10% Tail", entry: tailDet.h21_10pct },
  ];

  for (const spec of detSpecs) {
    const e = spec.entry;
    if (!e || (!isFiniteNumber(e.var_pct) && !isFiniteNumber(e.cvar_pct))) continue;
    rows.push({
      key: spec.key,
      label: spec.label,
      methodName: e.method_name || "Deterministic Tail Estimator",
      estimationType: e.estimation_type || "deterministic_calculation",
      mlEligible: false,
      varPct: isFiniteNumber(e.var_pct) ? Number(e.var_pct) : null,
      cvarPct: isFiniteNumber(e.cvar_pct) ? Number(e.cvar_pct) : null,
      histSimVarPct: isFiniteNumber(e.historical_sim_var_pct) ? Number(e.historical_sim_var_pct) : null,
      histSimCvarPct: isFiniteNumber(e.historical_sim_cvar_pct) ? Number(e.historical_sim_cvar_pct) : null,
    });
  }

  return rows;
}

export function getRiskCurrencySymbol(currency, market) {
  const curr = String(currency || "").trim().toUpperCase();
  if (curr === "USD") return "$";
  if (curr === "INR") return "₹";
  const mkt = String(market || "").trim().toUpperCase();
  return mkt === "NASDAQ" || mkt === "NYSE" ? "$" : "₹";
}

export function formatCurrencyPrice(value, currency, market, decimals = 2) {
  if (!isFiniteNumber(value)) return "Unavailable";
  const num = Number(value);
  const symbol = getRiskCurrencySymbol(currency, market);
  const locale = symbol === "$" ? "en-US" : "en-IN";
  return `${symbol}${num.toLocaleString(locale, {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  })}`;
}

export function formatCurrencyPriceDelta(currentValue, baseValue, currency, market, decimals = 2) {
  if (!isFiniteNumber(currentValue) || !isFiniteNumber(baseValue)) return "Unavailable";
  const delta = Number(currentValue) - Number(baseValue);
  const absFormatted = formatCurrencyPrice(Math.abs(delta), currency, market, decimals);
  if (delta > 0) return `+${absFormatted}`;
  if (delta < 0) return `-${absFormatted}`;
  return absFormatted;
}

export function buildScenarioSeriesEnvelope(series, visibleKeys) {
  if (!Array.isArray(series) || !series.length || !Array.isArray(visibleKeys) || !visibleKeys.length) {
    return null;
  }
  const fieldByKey = {
    bull: "bull_price",
    base: "base_price",
    bear: "bear_price",
  };
  let minY = Infinity;
  let maxY = -Infinity;
  for (const pt of series) {
    if (!pt) continue;
    for (const key of visibleKeys) {
      const field = fieldByKey[key];
      if (!field) continue;
      const val = pt[field];
      if (isFiniteNumber(val)) {
        const num = Number(val);
        if (num < minY) minY = num;
        if (num > maxY) maxY = num;
      }
    }
  }
  if (!Number.isFinite(minY) || !Number.isFinite(maxY)) return null;
  const span = maxY - minY || Math.max(Math.abs(maxY) * 0.05, 1);
  const padY = span * 0.12;
  const paddedMin = Math.max(0, minY - padY);
  const paddedMax = maxY + padY;
  return {
    rawMin: minY,
    rawMax: maxY,
    minY: paddedMin,
    maxY: paddedMax,
    range: paddedMax - paddedMin || 1,
  };
}

export function resolveCalloutLabelPositions(markers, minGap = 24, minY = 0, maxY = 300) {
  if (!Array.isArray(markers) || !markers.length) return [];
  const sorted = markers.map((m) => ({ ...m, labelY: m.y })).sort((a, b) => a.y - b.y);
  for (let i = 1; i < sorted.length; i += 1) {
    if (sorted[i].labelY - sorted[i - 1].labelY < minGap) {
      sorted[i].labelY = sorted[i - 1].labelY + minGap;
    }
  }
  if (sorted[sorted.length - 1].labelY > maxY) {
    sorted[sorted.length - 1].labelY = maxY;
    for (let i = sorted.length - 2; i >= 0; i -= 1) {
      if (sorted[i + 1].labelY - sorted[i].labelY < minGap) {
        sorted[i].labelY = sorted[i + 1].labelY - minGap;
      }
    }
  }
  if (sorted[0].labelY < minY) {
    sorted[0].labelY = minY;
    for (let i = 1; i < sorted.length; i += 1) {
      if (sorted[i].labelY - sorted[i - 1].labelY < minGap) {
        sorted[i].labelY = Math.min(maxY, sorted[i - 1].labelY + minGap);
      }
    }
  }
  return sorted;
}

export function formatAgentName(agentId) {
  const clean = String(agentId || "").trim().toLowerCase();
  const map = {
    fundamental: "Fundamental",
    technical: "Technical",
    forecast: "Forecast",
    news: "News & Sentiment",
    news_sentiment: "News & Sentiment",
    sentiment: "News & Sentiment",
    risk: "Risk",
  };
  if (map[clean]) return map[clean];
  if (!clean) return "Unknown";
  return clean.charAt(0).toUpperCase() + clean.slice(1).replace(/_/g, " ");
}

export function buildCrossAgentConflictSummary(riskData) {
  const da = riskData && typeof riskData === "object" ? riskData.devils_advocate : null;
  const completeness = String(da?.data_completeness_status || "UNAVAILABLE").trim().toUpperCase();
  const challenges = Array.isArray(da?.challenges) ? da.challenges : [];
  const challengeCount = isFiniteNumber(da?.challenge_count) ? Number(da.challenge_count) : challenges.length;
  const highCount = isFiniteNumber(da?.high_severity_count)
    ? Number(da.high_severity_count)
    : challenges.filter((c) => String(c?.severity || "").toUpperCase() === "HIGH").length;
  const mediumCount = isFiniteNumber(da?.medium_severity_count)
    ? Number(da.medium_severity_count)
    : challenges.filter((c) => String(c?.severity || "").toUpperCase() === "MEDIUM").length;
  const notices = Array.isArray(da?.incomplete_data_notices)
    ? da.incomplete_data_notices.filter((msg) => typeof msg === "string" && msg.trim().length > 0)
    : [];
  const overallRaw = String(da?.overall_challenge_level || "").trim().toUpperCase();
  const hasCompleteUpstream = completeness === "COMPLETE";

  const agentSet = new Set();
  for (const ch of challenges) {
    if (Array.isArray(ch?.conflicting_agents)) {
      for (const ag of ch.conflicting_agents) {
        if (ag) agentSet.add(formatAgentName(ag));
      }
    }
    if (ch?.affected_agent) {
      agentSet.add(formatAgentName(ch.affected_agent));
    }
  }
  const conflictingAgents = Array.from(agentSet);

  const hasConflict = challengeCount > 0;
  let statusLabel = "Insufficient Upstream Data";
  let tone = "insufficient";
  let explanation = "";

  if (hasConflict) {
    if (
      highCount >= 1 ||
      mediumCount >= 2 ||
      overallRaw === "SEVERE_CONTRADICTION" ||
      overallRaw === "ELEVATED_CAUTION"
    ) {
      statusLabel = "Significant Conflict";
      tone = "significant";
    } else {
      statusLabel = "Moderate Conflict";
      tone = "moderate";
    }
    const lead = challenges[0];
    if (lead) {
      const parts = [];
      if (lead.risk_counter_evidence) parts.push(lead.risk_counter_evidence);
      if (lead.explanation) parts.push(lead.explanation);
      explanation = parts.join(" ");
    } else {
      explanation = `${challengeCount} evidence-backed contradiction${challengeCount === 1 ? "" : "s"} identified against measured risk indicators.`;
    }
  } else if (hasCompleteUpstream) {
    statusLabel = "No Major Conflict Detected";
    tone = "aligned";
    explanation =
      "All required upstream agents supplied data and no evidence-backed contradictions were triggered against measured risk metrics.";
  } else {
    statusLabel = "Insufficient Upstream Data";
    tone = "insufficient";
    if (completeness === "NO_UPSTREAM_AGENTS") {
      explanation =
        "No upstream agent outputs (Fundamental, Technical, Forecast, or News) were supplied. A no-conflict result cannot be asserted from standalone risk metrics alone.";
    } else if (completeness === "PARTIAL_UPSTREAM_DATA") {
      explanation =
        "One or more required upstream agents did not supply complete data. Run a full cross-agent check before treating the outlook as conflict-free.";
    } else {
      explanation =
        "Cross-agent conflict evaluation is unavailable because required upstream agent data is missing.";
    }
  }

  return {
    completeness,
    hasCompleteUpstream,
    hasConflict,
    isNoConflictAllowed: hasCompleteUpstream && !hasConflict,
    statusLabel,
    tone,
    challengeCount,
    highCount,
    mediumCount,
    conflictingAgents,
    explanation,
    additionalChallengeCount: Math.max(0, challenges.length - 1),
    notices,
    evaluatedAtUtc: da?.evaluated_at_utc || null,
  };
}

export function build90DayScenarioStressViewModel(riskData) {
  const defaultDisclaimer =
    "Illustrative Parametric Stress paths only (Non-ML). Stockly does NOT have a trained or validated " +
    "90-day ML price model. Projections illustrate potential dispersion under historical drift and " +
    "conditional volatility assumptions and do NOT guarantee future performance.";

  if (!riskData || typeof riskData !== "object") {
    return {
      available: false,
      label: "Illustrative Parametric Stress – Non-ML",
      reason: "Risk analysis payload unavailable.",
      disclaimer: defaultDisclaimer,
    };
  }

  const s90 = riskData.scenario_stress_90d;
  const meta = riskData.metadata || {};
  const symbol = meta.symbol || "";
  const market = meta.market || "NSE";
  const currency = (s90 && s90.currency) || meta.currency || (market === "NASDAQ" || market === "NYSE" ? "USD" : "INR");

  if (!s90 || !s90.available || !Array.isArray(s90.series) || s90.series.length < 2) {
    return {
      available: false,
      symbol,
      label: s90?.label || "Illustrative Parametric Stress – Non-ML",
      currency,
      market,
      reason:
        s90?.reason ||
        "90-day illustrative stress paths are unavailable for the selected symbol or lookback window.",
      disclaimer: s90?.disclaimer || defaultDisclaimer,
    };
  }

  const validSeries = s90.series
    .filter(
      (pt) =>
        pt &&
        typeof pt.date === "string" &&
        isFiniteNumber(pt.bull_price) &&
        isFiniteNumber(pt.base_price) &&
        isFiniteNumber(pt.bear_price)
    )
    .map((pt, idx) => ({
      session_index: isFiniteNumber(pt.session_index) ? Number(pt.session_index) : idx,
      date: pt.date,
      bull_price: Number(pt.bull_price),
      base_price: Number(pt.base_price),
      bear_price: Number(pt.bear_price),
    }));

  if (validSeries.length < 2) {
    return {
      available: false,
      symbol,
      label: s90.label || "Illustrative Parametric Stress – Non-ML",
      currency,
      market,
      reason: "Insufficient finite scenario path points returned by API.",
      disclaimer: s90.disclaimer || defaultDisclaimer,
    };
  }

  const resolvedBasePrice = isFiniteNumber(s90.base_price) ? Number(s90.base_price) : validSeries[0].base_price;
  const rawScen = s90.scenarios || {};
  const normalizeCard = (key, fallbackLabel, tone) => {
    const item = rawScen[key] || {};
    const endPrice = isFiniteNumber(item.ending_price) ? Number(item.ending_price) : null;
    const pctChange = isFiniteNumber(item.pct_change) ? Number(item.pct_change) : null;
    const priceDelta =
      endPrice !== null && isFiniteNumber(resolvedBasePrice) ? endPrice - resolvedBasePrice : null;
    return {
      key,
      tone,
      id: item.id || `${key}_case`,
      label: item.label || fallbackLabel,
      subtitle: item.subtitle || "",
      ending_price: endPrice,
      pct_change: pctChange,
      price_delta: priceDelta,
      methodology_note: item.methodology_note || "",
    };
  };

  return {
    available: true,
    symbol,
    estimation_type: s90.estimation_type || "illustrative_parametric_stress",
    ml_model_backed: Boolean(s90.ml_model_backed),
    label: s90.label || "Illustrative Parametric Stress – Non-ML",
    horizon_calendar_days: isFiniteNumber(s90.horizon_calendar_days) ? Number(s90.horizon_calendar_days) : 90,
    horizon_trading_sessions: isFiniteNumber(s90.horizon_trading_sessions)
      ? Number(s90.horizon_trading_sessions)
      : validSeries.length - 1,
    currency,
    market,
    base_date: s90.base_date || validSeries[0].date,
    base_price: resolvedBasePrice,
    volatility_basis: s90.volatility_basis || "Conditional Volatility",
    drift_basis: s90.drift_basis || "M1 Shrunk Drift",
    cards: [
      normalizeCard("bull", "Bull Case (Upside)", "bull"),
      normalizeCard("base", "Base Case (Expected Drift)", "base"),
      normalizeCard("bear", "Bear Case (Downside Stress Shock)", "bear"),
    ],
    series: validSeries,
    assumptions: s90.assumptions || {},
    disclaimer: s90.disclaimer || defaultDisclaimer,
  };
}
