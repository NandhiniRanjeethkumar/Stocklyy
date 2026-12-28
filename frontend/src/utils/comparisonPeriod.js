/**
 * comparisonPeriod.js
 * ===================
 * Canonical separation between user-facing historical display ranges (`3M`, `6M`, `1Y`, `All`)
 * and strict backend API comparison lookback periods (`1y`, `2y`, `5y`) for Task 12.33.
 */

export const ALLOWED_COMPARE_BACKEND_PERIODS = ["1y", "2y", "5y"];

export const HISTORICAL_RANGE_OPTIONS = [
  { id: "3m", label: "3M", backendPeriod: "1y", months: 3 },
  { id: "6m", label: "6M", backendPeriod: "1y", months: 6 },
  { id: "1y", label: "1Y", backendPeriod: "1y", months: 12 },
  { id: "all", label: "All", backendPeriod: "5y", months: null },
];

const RANGE_BY_KEY = new Map(
  HISTORICAL_RANGE_OPTIONS.flatMap((opt) => [
    [opt.id.toLowerCase(), opt],
    [opt.label.toLowerCase(), opt],
  ])
);

/**
 * Normalize a UI range selection (`3M`, `6M`, `1Y`, `All` or ids `3m`/`6m`/`1y`/`all`).
 * Rejects unsupported inputs explicitly so malformed strings like `6mo` cannot pass silently.
 */
export function getHistoricalRangeOption(uiRange = "1y") {
  const cleaned = String(uiRange || "").trim().toLowerCase();
  const match = RANGE_BY_KEY.get(cleaned);
  if (!match) {
    throw new RangeError(
      `Unsupported historical display range '${cleaned}'. Choose from: 3M, 6M, 1Y, All.`
    );
  }
  return match;
}

/**
 * Map a UI historical range selection (`3M`, `6M`, `1Y`, `All`) to a supported backend
 * `/api/watchlists/{id}/compare` period (`1y`, `2y`, `5y`).
 */
export function mapUiRangeToBackendPeriod(uiRange = "1y") {
  return getHistoricalRangeOption(uiRange).backendPeriod;
}

/**
 * Strict frontend guard ensuring only backend-supported periods (`1y`, `2y`, `5y`) are
 * ever sent to `/api/watchlists/{id}/compare`.
 */
export function assertValidCompareBackendPeriod(period) {
  const cleaned = String(period || "").trim().toLowerCase();
  if (!ALLOWED_COMPARE_BACKEND_PERIODS.includes(cleaned)) {
    throw new RangeError(
      `Invalid comparison period '${cleaned}'. Choose from: ${ALLOWED_COMPARE_BACKEND_PERIODS.join(", ")}.`
    );
  }
  return cleaned;
}

/**
 * Determine whether switching historical display range requires fetching a different
 * backend lookback period (`1y` vs `5y`) without ever resetting or refetching forecasts.
 */
export function needsComparisonBackendFetch({
  existingComparison,
  watchlistId,
  uiRange,
  forceRefresh = false,
}) {
  const targetBackendPeriod = mapUiRangeToBackendPeriod(uiRange);
  if (forceRefresh) return true;
  if (!existingComparison) return true;
  if (existingComparison.watchlist_id !== watchlistId) return true;
  const currentPeriod = String(existingComparison.period || "").trim().toLowerCase();
  return currentPeriod !== targetBackendPeriod;
}

/**
 * Pure UTC ISO calendar date subtraction (`YYYY-MM-DD`) clamping month-end days safely.
 */
export function subtractMonthsIso(isoDateStr, months) {
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(isoDateStr || "").trim());
  if (!match) {
    throw new RangeError(`Invalid ISO date string '${isoDateStr}'. Expected YYYY-MM-DD.`);
  }
  const year = Number(match[1]);
  const monthIdx = Number(match[2]) - 1;
  const day = Number(match[3]);

  const totalMonths = year * 12 + monthIdx - Number(months);
  const targetYear = Math.floor(totalMonths / 12);
  const targetMonthIdx = ((totalMonths % 12) + 12) % 12;
  const maxDayInMonth = new Date(Date.UTC(targetYear, targetMonthIdx + 1, 0)).getUTCDate();
  const clampedDay = Math.min(day, maxDayInMonth);

  const mm = String(targetMonthIdx + 1).padStart(2, "0");
  const dd = String(clampedDay).padStart(2, "0");
  return `${targetYear}-${mm}-${dd}`;
}

/**
 * Filter aligned historical comparison rows to the requested UI window (`3M`, `6M`, `1Y`, `All`)
 * without fabricating missing observations or altering Base-100 forecast anchors.
 */
export function filterAlignedTimelineByRange(alignedTimeline, uiRange = "1y") {
  if (!Array.isArray(alignedTimeline) || alignedTimeline.length === 0) {
    return [];
  }
  const option = getHistoricalRangeOption(uiRange);
  if (option.months === null) {
    return alignedTimeline;
  }

  let latestDate = null;
  for (let i = alignedTimeline.length - 1; i >= 0; i -= 1) {
    const d = alignedTimeline[i]?.date;
    if (typeof d === "string" && /^\d{4}-\d{2}-\d{2}$/.test(d)) {
      latestDate = d;
      break;
    }
  }
  if (!latestDate) {
    return alignedTimeline;
  }

  const cutoffDate = subtractMonthsIso(latestDate, option.months);
  return alignedTimeline.filter(
    (row) => row && typeof row.date === "string" && row.date >= cutoffDate
  );
}

/**
 * Re-normalise a sliced aligned historical timeline so each company's FIRST valid
 * observation within the selected historical period equals exact 100.0.
 * - Preserves `null` gaps strictly (never fabricates or forward-fills missing prices).
 * - Derives `effectiveStartingClose` in raw currency units so backend forecasts convert
 *   onto the exact same period-specific Base-100 scale.
 */
export function rebaseAlignedComparisonSeries(histRows, seriesMeta = []) {
  const rows = Array.isArray(histRows) ? histRows : [];
  const metaList = Array.isArray(seriesMeta) ? seriesMeta : [];
  const metaByTicker = {};
  const scaleByTicker = {};

  for (const ns of metaList) {
    const ticker = ns?.ticker;
    if (!ticker) continue;

    let firstValidIdx = -1;
    let firstValidDate = null;
    let firstRawNorm = null;
    let lastValidIdx = -1;
    let lastValidDate = null;
    let lastRawNorm = null;
    let obsCount = 0;

    for (let i = 0; i < rows.length; i += 1) {
      const raw = rows[i]?.values?.[ticker];
      const num = raw !== null && raw !== undefined ? Number(raw) : NaN;
      if (!Number.isFinite(num) || num <= 0) continue;

      obsCount += 1;
      if (firstValidIdx === -1) {
        firstValidIdx = i;
        firstValidDate = rows[i].date;
        firstRawNorm = num;
      }
      lastValidIdx = i;
      lastValidDate = rows[i].date;
      lastRawNorm = num;
    }

    const scale = firstRawNorm && firstRawNorm > 0 ? 100.0 / firstRawNorm : 1.0;
    scaleByTicker[ticker] = scale;

    const startAdj =
      ns.starting_adjusted_close !== null &&
      ns.starting_adjusted_close !== undefined &&
      Number.isFinite(Number(ns.starting_adjusted_close))
        ? Number(ns.starting_adjusted_close)
        : null;
    const effectiveStartingClose =
      startAdj !== null && firstRawNorm && firstRawNorm > 0
        ? (startAdj * firstRawNorm) / 100.0
        : startAdj;

    const lastRebased =
      lastRawNorm !== null && firstRawNorm && firstRawNorm > 0
        ? lastRawNorm * scale
        : null;

    metaByTicker[ticker] = {
      firstValidIdx,
      firstValidDate,
      firstValidNorm: firstRawNorm !== null ? 100.0 : null,
      lastValidIdx,
      lastValidDate,
      lastValidNorm: lastRebased,
      observationCount: obsCount,
      effectiveStartingClose,
      periodReturnPct:
        lastRebased !== null
          ? ((lastRebased / 100.0) - 1.0) * 100.0
          : ns.period_return_pct ?? null,
    };
  }

  const rebasedRows = rows.map((row) => {
    const nextValues = {};
    for (const ns of metaList) {
      const ticker = ns?.ticker;
      if (!ticker) continue;
      const raw = row?.values?.[ticker];
      const num = raw !== null && raw !== undefined ? Number(raw) : NaN;
      nextValues[ticker] =
        Number.isFinite(num) && num > 0 ? num * (scaleByTicker[ticker] ?? 1.0) : null;
    }
    return {
      date: row.date,
      values: nextValues,
    };
  });

  return { rebasedRows, metaByTicker };
}
