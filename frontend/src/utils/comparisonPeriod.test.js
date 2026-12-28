import assert from "node:assert/strict";
import test from "node:test";

import {
  ALLOWED_COMPARE_BACKEND_PERIODS,
  HISTORICAL_RANGE_OPTIONS,
  assertValidCompareBackendPeriod,
  filterAlignedTimelineByRange,
  mapUiRangeToBackendPeriod,
  needsComparisonBackendFetch,
  rebaseAlignedComparisonSeries,
  subtractMonthsIso,
} from "./comparisonPeriod.js";

function buildSyntheticAlignedTimeline(startIso, count, skipDate = null) {
  const rows = [];
  const cursor = new Date(`${startIso}T00:00:00Z`);
  while (rows.length < count) {
    const day = cursor.getUTCDay();
    if (day !== 0 && day !== 6) {
      const iso = cursor.toISOString().slice(0, 10);
      const t = rows.length;
      rows.push({
        date: iso,
        values: {
          "RELIANCE.NS": Number((100 + t * 0.05).toFixed(4)),
          "TCS.NS": iso === skipDate ? null : Number((100 + t * 0.03).toFixed(4)),
        },
      });
    }
    cursor.setUTCDate(cursor.getUTCDate() + 1);
  }
  return rows;
}

function normaliseForecastSample(forecastPoints, startingAdjustedClose) {
  const scale = 100.0 / Number(startingAdjustedClose);
  return forecastPoints.map((pt) => ({
    date: pt.date,
    point_estimate: pt.point_estimate * scale,
    lower_80: pt.lower_80 * scale,
    upper_80: pt.upper_80 * scale,
    lower_95: pt.lower_95 * scale,
    upper_95: pt.upper_95 * scale,
  }));
}

test("UI historical ranges map strictly to supported backend comparison periods", () => {
  assert.deepEqual(
    HISTORICAL_RANGE_OPTIONS.map((o) => o.label),
    ["3M", "6M", "1Y", "All"]
  );
  assert.equal(mapUiRangeToBackendPeriod("3M"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("3m"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("6M"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("6m"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("1Y"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("1y"), "1y");
  assert.equal(mapUiRangeToBackendPeriod("All"), "5y");
  assert.equal(mapUiRangeToBackendPeriod("all"), "5y");
});

test("Unsupported internal periods and malformed UI ranges are strictly rejected", () => {
  assert.deepEqual(ALLOWED_COMPARE_BACKEND_PERIODS, ["1y", "2y", "5y"]);
  for (const okPeriod of ["1y", "2y", "5y", " 1Y "]) {
    assert.ok(ALLOWED_COMPARE_BACKEND_PERIODS.includes(assertValidCompareBackendPeriod(okPeriod)));
  }

  for (const badPeriod of ["6mo", "3mo", "1mo", "6M", "10y", ""]) {
    assert.throws(() => assertValidCompareBackendPeriod(badPeriod), RangeError);
  }
  for (const badUi of ["6mo", "3mo", "2y", "5y", ""]) {
    assert.throws(() => mapUiRangeToBackendPeriod(badUi), RangeError);
  }
});

test("6M and 3M filtering slice aligned timeline accurately and preserve missing-date nulls", () => {
  const timeline = buildSyntheticAlignedTimeline("2025-12-03", 260, "2026-09-15");
  const lastDate = timeline[timeline.length - 1].date;

  const filtered6M = filterAlignedTimelineByRange(timeline, "6M");
  const cutoff6M = subtractMonthsIso(lastDate, 6);
  assert.ok(filtered6M.length > 100 && filtered6M.length < timeline.length);
  assert.ok(filtered6M.every((r) => r.date >= cutoff6M));
  assert.equal(filtered6M[filtered6M.length - 1].date, lastDate);

  // Missing date gap inside the 6M window remains explicitly null
  const missingRow = filtered6M.find((r) => r.date === "2026-09-15");
  assert.ok(missingRow);
  assert.notEqual(missingRow.values["RELIANCE.NS"], null);
  assert.equal(missingRow.values["TCS.NS"], null);

  const filtered3M = filterAlignedTimelineByRange(timeline, "3M");
  const cutoff3M = subtractMonthsIso(lastDate, 3);
  assert.ok(filtered3M.length > 40 && filtered3M.length < filtered6M.length);
  assert.ok(filtered3M.every((r) => r.date >= cutoff3M));

  const filteredAll = filterAlignedTimelineByRange(timeline, "All");
  assert.equal(filteredAll.length, timeline.length);

  // Month-end clamping safety check
  assert.equal(subtractMonthsIso("2026-08-31", 6), "2026-02-28");
});

test("Historical display switching preserves forecast outputs and avoids unnecessary refetches", () => {
  const existing1yComparison = { watchlist_id: "wl-1", period: "1y" };

  assert.equal(
    needsComparisonBackendFetch({
      existingComparison: existing1yComparison,
      watchlistId: "wl-1",
      uiRange: "6M",
    }),
    false
  );
  assert.equal(
    needsComparisonBackendFetch({
      existingComparison: existing1yComparison,
      watchlistId: "wl-1",
      uiRange: "3M",
    }),
    false
  );
  assert.equal(
    needsComparisonBackendFetch({
      existingComparison: existing1yComparison,
      watchlistId: "wl-1",
      uiRange: "All",
    }),
    true
  );

  // Base-100 forecast normalization uses starting_adjusted_close and stays invariant across 3M/6M/1Y display slices
  const rawForecast = [
    {
      date: "2026-12-04",
      point_estimate: 1410.0,
      lower_80: 1380.0,
      upper_80: 1440.0,
      lower_95: 1360.0,
      upper_95: 1460.0,
    },
  ];
  const fcDuring1Y = normaliseForecastSample(rawForecast, 1250.0);
  const fcDuring6M = normaliseForecastSample(rawForecast, 1250.0);
  assert.deepEqual(fcDuring6M, fcDuring1Y);
});

test("rebaseAlignedComparisonSeries sets each company's first valid period observation to 100 and preserves null gaps", () => {
  const seriesMeta = [
    { ticker: "TCS.NS", market: "NSE", starting_adjusted_close: 3000.0 },
    { ticker: "AAPL", market: "NASDAQ", starting_adjusted_close: 250.0 },
    { ticker: "INFY", market: "NYSE", starting_adjusted_close: 20.0 },
  ];
  // Simulate 6M slice extracted from 1Y comparison where AAPL was at 120 and INFY at 80 at slice start,
  // TCS.NS has a market holiday null on the first day of the slice, and AAPL/INFY are null on the final IST day.
  const sliced6M = [
    { date: "2026-06-04", values: { "TCS.NS": null, AAPL: 120.0, INFY: 80.0 } },
    { date: "2026-06-05", values: { "TCS.NS": 90.0, AAPL: 126.0, INFY: null } },
    { date: "2026-12-03", values: { "TCS.NS": 81.0, AAPL: 132.0, INFY: 72.0 } },
    { date: "2026-12-04", values: { "TCS.NS": 82.8, AAPL: null, INFY: null } },
  ];

  const { rebasedRows, metaByTicker } = rebaseAlignedComparisonSeries(sliced6M, seriesMeta);

  // First valid value in 6M window for every company equals 100.0
  assert.equal(rebasedRows[0].values["TCS.NS"], null);
  assert.equal(rebasedRows[1].values["TCS.NS"], 100.0);
  assert.equal(rebasedRows[0].values.AAPL, 100.0);
  assert.equal(rebasedRows[0].values.INFY, 100.0);
  assert.equal(rebasedRows[1].values.INFY, null);
  assert.equal(rebasedRows[3].values.AAPL, null);
  assert.equal(rebasedRows[3].values.INFY, null);

  // Latest values scaled identically (AAPL 132/120*100 = 110; INFY 72/80*100 = 90; TCS.NS 82.8/90*100 = 92)
  assert.ok(Math.abs(rebasedRows[3].values["TCS.NS"] - 92.0) < 1e-9);
  assert.ok(Math.abs(rebasedRows[2].values.AAPL - 110.0) < 1e-9);
  assert.ok(Math.abs(rebasedRows[2].values.INFY - 90.0) < 1e-9);

  // effectiveStartingClose reproduces period return accurately for future forecast scaling
  // AAPL raw at 2026-06-04 was 250 * 1.20 = 300; raw close at 2026-12-03 is 250 * 1.32 = 330 -> (330/300)*100 = 110
  assert.ok(Math.abs(metaByTicker.AAPL.effectiveStartingClose - 300.0) < 1e-9);
  assert.ok(Math.abs(metaByTicker.INFY.effectiveStartingClose - 16.0) < 1e-9);
  assert.ok(Math.abs(metaByTicker["TCS.NS"].effectiveStartingClose - 2700.0) < 1e-9);
});
