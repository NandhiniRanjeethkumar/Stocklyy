/**
 * newsSentimentService.js
 * =======================
 * Frontend API client for the authenticated News & Sentiment Agent routes:
 *   - POST /api/news-sentiment/analyze
 *   - GET  /api/news-sentiment/providers
 *
 * Reuses the shared Axios instance (`API`) with automatic JWT Bearer injection.
 */

import API from "./authService";

export const NEWS_WINDOW_OPTIONS = [
  { days: 7, label: "7D" },
  { days: 30, label: "30D" },
  { days: 90, label: "90D" },
];

/**
 * Retrieve live financial news, official announcements, and FinBERT sentiment
 * classifications for a target stock from the backend API.
 */
export async function analyzeNewsSentiment(
  {
    symbol,
    market = null,
    windowDays = 30,
    maxItemsPerSource = 15,
    includeIrDiscovery = true,
    includeItems = true,
  },
  signal
) {
  const payload = {
    symbol: String(symbol || "").trim().toUpperCase(),
    window_days: Number(windowDays) || 30,
    max_items_per_source: Number(maxItemsPerSource) || 15,
    include_ir_discovery: Boolean(includeIrDiscovery),
    include_items: Boolean(includeItems),
  };
  if (market && String(market).trim()) {
    payload.market = String(market).trim().toUpperCase();
  }

  const response = await API.post("/api/news-sentiment/analyze", payload, { signal });
  return response.data;
}

/**
 * Retrieve configured provider permissions & licensing metadata.
 */
export async function listNewsProviders(signal) {
  const response = await API.get("/api/news-sentiment/providers", { signal });
  return response.data;
}
