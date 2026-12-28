/**
 * technicalService.js
 * ===================
 * Dedicated frontend service for the Technical Analysis Agent (`POST /api/technical/analyze`)
 * and user-owned multi-watchlists + comparison (`/api/watchlists/*`).
 *
 * Reuses the shared Axios instance (`API`) with automatic JWT Bearer injection.
 */

import API, { searchStocks as searchStocksRequest } from "./authService";
import { assertValidCompareBackendPeriod } from "../utils/comparisonPeriod";

export { searchStocksRequest as searchStocks };

export const ANALYSIS_PERIODS = [
  { value: "1y", label: "1Y (Warm-up 200+)" },
  { value: "2y", label: "2Y (Recommended)" },
  { value: "5y", label: "5Y (Long History)" },
];

export const ALLOWED_MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];

/**
 * Normalize Axios error payloads cleanly without exposing raw stack traces.
 */
export function extractApiError(err, onUnauthorized) {
  if (err?.name === "CanceledError" || err?.code === "ERR_CANCELED") {
    return { canceled: true, status: 0, code: "CANCELED", message: "" };
  }

  const status = err?.response?.status || 0;
  const data = err?.response?.data;

  if (status === 401) {
    if (typeof onUnauthorized === "function") {
      onUnauthorized();
    }
    return {
      canceled: false,
      status: 401,
      code: "UNAUTHORIZED",
      message: "Your session has expired. Please sign in again.",
    };
  }

  if (status === 403) {
    return {
      canceled: false,
      status: 403,
      code: "FORBIDDEN",
      message: "You do not have permission to access this resource.",
    };
  }

  let message = "Unable to complete request. Please try again.";
  let code = data?.error_code || (status >= 500 ? "SERVER_ERROR" : "REQUEST_ERROR");

  if (data) {
    if (typeof data.error === "string" && data.error.trim()) {
      message = data.error.trim();
    } else if (typeof data.detail === "string" && data.detail.trim()) {
      message = data.detail.trim();
    } else if (Array.isArray(data.detail) && data.detail.length > 0) {
      message = data.detail
        .map((item) => item?.msg || item?.message || "Invalid input.")
        .join(" ");
    } else if (typeof data.message === "string" && data.message.trim()) {
      message = data.message.trim();
    }
  } else if (err?.message && !err.message.toLowerCase().includes("network error")) {
    message = err.message;
  } else if (!err?.response) {
    message = "Unable to reach the backend API server. Verify it is running and retry.";
  }

  return { canceled: false, status, code, message };
}

/**
 * Execute non-ML Technical Analysis + optional historical chart series.
 */
export async function analyzeStockTechnicals(
  { symbol, market = null, period = "2y", includeSeries = true, seriesLimit = null },
  signal
) {
  const payload = {
    symbol: (symbol || "").trim().toUpperCase(),
    period: (period || "2y").trim().toLowerCase(),
    include_series: Boolean(includeSeries),
  };
  if (market && market.trim()) {
    payload.market = market.trim().toUpperCase();
  }
  if (seriesLimit !== null && seriesLimit !== undefined) {
    payload.series_limit = Number(seriesLimit);
  }

  const response = await API.post("/api/technical/analyze", payload, { signal });
  return response.data;
}

/**
 * Generate Phase-E-approved statistical stock forecast with 80% & 95% prediction intervals.
 */
export async function forecastStockTechnicals(
  { symbol, market = null, horizon = "1w", period = "2y", historyLimit = 252 },
  signal
) {
  const payload = {
    symbol: (symbol || "").trim().toUpperCase(),
    horizon: (horizon || "1w").trim().toLowerCase(),
    period: (period || "2y").trim().toLowerCase(),
  };
  if (market && market.trim()) {
    payload.market = market.trim().toUpperCase();
  }
  if (historyLimit !== null && historyLimit !== undefined) {
    payload.history_limit = Number(historyLimit);
  }
  const response = await API.post("/api/technical/forecast", payload, { signal });
  return response.data;
}

// ── MULTI-WATCHLIST CRUD & COMPARISON APIs ─────────────────────────────────

export async function listWatchlists(signal) {
  const response = await API.get("/api/watchlists", { signal });
  return response.data;
}

export async function createWatchlist(name) {
  const response = await API.post("/api/watchlists", { name: (name || "").trim() });
  return response.data;
}

export async function getWatchlistDetail(watchlistId, signal) {
  const response = await API.get(`/api/watchlists/${watchlistId}`, { signal });
  return response.data;
}

export async function renameWatchlist(watchlistId, name) {
  const response = await API.patch(`/api/watchlists/${watchlistId}`, {
    name: (name || "").trim(),
  });
  return response.data;
}

export async function deleteWatchlist(watchlistId) {
  const response = await API.delete(`/api/watchlists/${watchlistId}`);
  return response.data;
}

export async function addWatchlistCompany(watchlistId, { ticker, market = null, company_name }) {
  const payload = {
    ticker: (ticker || "").trim().toUpperCase(),
    company_name: (company_name || "").trim(),
  };
  if (market && market.trim()) {
    payload.market = market.trim().toUpperCase();
  }
  const response = await API.post(`/api/watchlists/${watchlistId}/items`, payload);
  return response.data;
}

export async function removeWatchlistCompany(watchlistId, itemId) {
  const response = await API.delete(`/api/watchlists/${watchlistId}/items/${itemId}`);
  return response.data;
}

export async function compareWatchlist(
  watchlistId,
  { period = "1y", seriesLimit = null, includeIndividualSeries = true } = {},
  signal
) {
  const validPeriod = assertValidCompareBackendPeriod(period || "1y");
  const params = {
    period: validPeriod,
    include_individual_series: Boolean(includeIndividualSeries),
  };
  if (seriesLimit !== null && seriesLimit !== undefined) {
    params.series_limit = Number(seriesLimit);
  }
  const response = await API.get(`/api/watchlists/${watchlistId}/compare`, {
    params,
    signal,
  });
  return response.data;
}

// ── RESEARCH ACTIVITY HISTORY TRACKING ────────────────────────────────────

export async function recordUserActivity({
  activity_type,
  company_name,
  ticker,
  market = null,
  watchlist_id = null,
  watchlist_name = null,
}) {
  try {
    const response = await API.post("/research/activity", {
      activity_type,
      company_name: (company_name || ticker || "Unknown").trim(),
      ticker: (ticker || "").trim().toUpperCase(),
      market: market ? market.trim().toUpperCase() : null,
      watchlist_id: watchlist_id || null,
      watchlist_name: watchlist_name ? watchlist_name.trim() : null,
    });
    return response.data;
  } catch {
    // Non-blocking audit logging: never disrupt core user actions if activity logging fails
    return null;
  }
}

export async function getUserActivityHistory(limit = 50, signal) {
  const response = await API.get("/research/activity", {
    params: { limit },
    signal,
  });
  return response.data;
}

/**
 * Normalise a backend forecast trajectory and its 80%/95% bounds onto the exact
 * Base-100 scale anchored by `startingAdjustedClose` (`(val / start) * 100.0`).
 */
export function normaliseForecastToBase100(forecast, startingAdjustedClose) {
  if (
    !forecast ||
    forecast.forecast_status !== "AVAILABLE" ||
    !Array.isArray(forecast.forecast_points) ||
    !startingAdjustedClose ||
    startingAdjustedClose <= 0
  ) {
    return null;
  }
  const scale = 100.0 / Number(startingAdjustedClose);
  const cutoffNormalised =
    forecast.summary_projection?.cutoff_close != null
      ? Number(forecast.summary_projection.cutoff_close) * scale
      : null;

  const points = forecast.forecast_points.map((pt) => ({
    step: pt.step,
    date: pt.date,
    point_estimate: Number(pt.point_estimate) * scale,
    lower_80: Number(pt.lower_80) * scale,
    upper_80: Number(pt.upper_80) * scale,
    lower_95: Number(pt.lower_95) * scale,
    upper_95: Number(pt.upper_95) * scale,
  }));

  return {
    cutoff_normalised: cutoffNormalised,
    points,
    expected_pct_change: forecast.summary_projection?.expected_pct_change,
    horizon_code: forecast.horizon_code,
    horizon_trading_sessions: forecast.horizon_trading_sessions,
  };
}
