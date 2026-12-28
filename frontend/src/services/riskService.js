/**
 * riskService.js
 * ==============
 * Dedicated frontend API client for the Risk Analysis Agent:
 *   - POST /api/risk/analyze (primary independent Risk Analysis & Devil's Advocate endpoint)
 *   - POST /research/orchestrate (optional live cross-agent evaluation feeding Fundamental,
 *     Technical, Forecast & News outputs into the Devil's Advocate engine without persisting history)
 *
 * Reuses the shared Axios instance (`API`) with automatic JWT Bearer injection.
 */

import API from "./authService";

export const RISK_HORIZON_OPTIONS = [
  { value: "1w", label: "1W (5 Sessions)" },
  { value: "1m", label: "1M (21 Sessions)" },
];

export const RISK_LOOKBACK_PERIODS = [
  { value: "1y", label: "1Y" },
  { value: "2y", label: "2Y (ML Min 260+)" },
  { value: "5y", label: "5Y" },
];

/**
 * Run independent quantitative risk analysis, promoted NSE ML volatility/tail inference,
 * deterministic fallbacks, and Devil's Advocate checks via POST /api/risk/analyze.
 */
export async function analyzeStockRisk(
  {
    symbol,
    market = null,
    horizon = "1m",
    period = "2y",
    upstreamOutputs = null,
  },
  signal
) {
  const payload = {
    symbol: String(symbol || "").trim().toUpperCase(),
    horizon: horizon === "1w" ? "1w" : "1m",
    period: (period || "2y").trim().toLowerCase(),
  };
  if (market && String(market).trim()) {
    payload.market = String(market).trim().toUpperCase();
  }
  if (upstreamOutputs && typeof upstreamOutputs === "object") {
    payload.upstream_outputs = upstreamOutputs;
  }

  const response = await API.post("/api/risk/analyze", payload, { signal });
  return response.data;
}

/**
 * Invoke the Central Multi-Agent Orchestrator non-persistently to collect live
 * Fundamental, Technical, Forecast, News & Sentiment, and Risk Agent outputs together
 * for full cross-agent Devil's Advocate evaluation.
 */
export async function runCrossAgentRiskCheck(
  { symbol, market = null, horizon = "1m", period = "2y" },
  signal
) {
  const payload = {
    ticker: String(symbol || "").trim().toUpperCase(),
    analysis_period: (period || "2y").trim().toLowerCase(),
    forecast_horizon: horizon === "1w" ? "1w" : "1m",
    include_technical_series: false,
    include_forecast: true,
    include_news_items: false,
    include_risk: true,
    persist_history: false,
  };
  if (market && String(market).trim()) {
    payload.market = String(market).trim().toUpperCase();
  }

  const response = await API.post("/research/orchestrate", payload, { signal });
  return response.data;
}
