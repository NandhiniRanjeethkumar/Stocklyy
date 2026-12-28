/**
 * watchlistSearch.js
 * ==================
 * Shared pure helpers for Watchlist company discovery search normalization,
 * duplicate detection, and query validation across Watchlist components.
 */

export const MIN_SEARCH_QUERY_LEN = 2;

const SUPPORTED_MARKETS = new Set(["NSE", "BSE", "NASDAQ", "NYSE"]);

/**
 * Normalise a `/stocks/search` result item reliably whether the caller expects
 * `ticker` (backend contract) or `symbol` (legacy field alias).
 */
export function normalizeSearchResultItem(rawItem) {
  if (!rawItem || typeof rawItem !== "object") return null;
  const rawTicker = String(rawItem.ticker || rawItem.symbol || "").trim().toUpperCase();
  if (!rawTicker) return null;

  let market = String(rawItem.market || "").trim().toUpperCase();
  if (!SUPPORTED_MARKETS.has(market)) {
    if (rawTicker.endsWith(".BO")) {
      market = "BSE";
    } else if (rawTicker.endsWith(".NS")) {
      market = "NSE";
    } else {
      const ex = String(rawItem.exchange || "").trim().toUpperCase();
      if (ex === "BOMBAY" || ex === "BSE") market = "BSE";
      else if (ex === "NASDAQ" || ex === "NYSE" || ex === "NSE") market = ex;
      else market = "NSE";
    }
  }

  let ticker = rawTicker;
  if (market === "NSE") {
    if (ticker.endsWith(".BO")) ticker = ticker.slice(0, -3);
    if (!ticker.endsWith(".NS")) ticker = `${ticker}.NS`;
  } else if (market === "BSE") {
    if (ticker.endsWith(".NS")) ticker = ticker.slice(0, -3);
    if (!ticker.endsWith(".BO")) ticker = `${ticker}.BO`;
  } else if (market === "NASDAQ" || market === "NYSE") {
    if (ticker.endsWith(".NS") || ticker.endsWith(".BO")) {
      ticker = ticker.slice(0, -3);
    }
    ticker = ticker.split(".")[0];
  }

  const companyName = String(rawItem.company_name || rawItem.name || ticker).trim() || ticker;
  const exchange = String(rawItem.exchange || market).trim() || market;
  const sector = String(rawItem.sector || "").trim();

  return {
    ticker,
    market,
    company_name: companyName,
    exchange,
    sector,
  };
}

/**
 * Filter & deduplicate `/stocks/search` API payload results by `(ticker, market)`.
 */
export function normalizeSearchResultsPayload(payload) {
  const rawList = Array.isArray(payload?.results) ? payload.results : [];
  const seen = new Set();
  const normalized = [];

  for (const raw of rawList) {
    const item = normalizeSearchResultItem(raw);
    if (!item) continue;
    const key = `${item.ticker}::${item.market}`;
    if (seen.has(key)) continue;
    seen.add(key);
    normalized.push(item);
  }
  return normalized;
}

/**
 * Check whether a normalized company candidate already exists in the target watchlist.
 */
export function isCompanyAlreadyInWatchlist(watchlistObj, candidate) {
  if (!watchlistObj || !Array.isArray(watchlistObj.items) || !candidate) return false;
  const norm = normalizeSearchResultItem(candidate);
  if (!norm) return false;
  return watchlistObj.items.some(
    (it) =>
      String(it.ticker || "").trim().toUpperCase() === norm.ticker &&
      String(it.market || "").trim().toUpperCase() === norm.market
  );
}
