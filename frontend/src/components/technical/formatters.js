/**
 * formatters.js
 * =============
 * Display formatting and SVG segment helpers for Technical Analysis UI.
 * Pure presentation helpers only — zero financial indicator calculations.
 */

export function getCurrencySymbol(market) {
  return market === "NASDAQ" || market === "NYSE" ? "$" : "₹";
}

export function formatPrice(val, market = "NSE") {
  if (val === undefined || val === null || Number.isNaN(Number(val))) return "—";
  const locale = market === "NASDAQ" || market === "NYSE" ? "en-US" : "en-IN";
  return Number(val).toLocaleString(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
}

export function formatDecimalAsPct(val, includeSign = false, decimals = 2) {
  if (val === undefined || val === null || Number.isNaN(Number(val))) return "—";
  const pct = Number(val) * 100.0;
  const sign = includeSign && pct > 0 ? "+" : "";
  return `${sign}${pct.toFixed(decimals)}%`;
}

export function formatSignedPct(val, decimals = 2) {
  if (val === undefined || val === null || Number.isNaN(Number(val))) return "—";
  const num = Number(val);
  const sign = num > 0 ? "+" : "";
  return `${sign}${num.toFixed(decimals)}%`;
}

export function formatNum(val, decimals = 2) {
  if (val === undefined || val === null || Number.isNaN(Number(val))) return "—";
  return Number(val).toFixed(decimals);
}

/**
 * Split a sparse series of `(x, yOrNull)` into contiguous valid SVG polyline strings
 * so `null` warm-up or missing holiday points never interpolate across gaps or drop to zero.
 */
export function buildPolylineSegments(coords) {
  const segments = [];
  let current = [];
  for (const pt of coords) {
    if (pt && pt.y !== null && pt.y !== undefined && !Number.isNaN(pt.y)) {
      current.push(`${pt.x.toFixed(2)},${pt.y.toFixed(2)}`);
    } else if (current.length > 0) {
      segments.push(current.join(" "));
      current = [];
    }
  }
  if (current.length > 0) {
    segments.push(current.join(" "));
  }
  return segments;
}
