import assert from "node:assert/strict";
import test from "node:test";

import {
  isCompanyAlreadyInWatchlist,
  normalizeSearchResultItem,
  normalizeSearchResultsPayload,
} from "./watchlistSearch.js";

test("normalizeSearchResultItem supports ticker and legacy symbol payloads across NSE, BSE, NASDAQ, NYSE", () => {
  assert.deepEqual(
    normalizeSearchResultItem({
      ticker: "TCS.NS",
      market: "NSE",
      company_name: "Tata Consultancy Services Limited",
      exchange: "NSE",
      sector: "Technology",
    }),
    {
      ticker: "TCS.NS",
      market: "NSE",
      company_name: "Tata Consultancy Services Limited",
      exchange: "NSE",
      sector: "Technology",
    }
  );

  // Legacy/alias symbol field still normalizes cleanly
  assert.deepEqual(
    normalizeSearchResultItem({
      symbol: "aapl",
      market: "nasdaq",
      name: "Apple Inc.",
    }),
    {
      ticker: "AAPL",
      market: "NASDAQ",
      company_name: "Apple Inc.",
      exchange: "NASDAQ",
      sector: "",
    }
  );

  // BSE suffix and US bare ticker normalization
  assert.equal(
    normalizeSearchResultItem({ ticker: "RELIANCE", market: "BSE", company_name: "Reliance" }).ticker,
    "RELIANCE.BO"
  );
  assert.equal(
    normalizeSearchResultItem({ ticker: "INFY", market: "NYSE", company_name: "Infosys ADR" }).ticker,
    "INFY"
  );
});

test("normalizeSearchResultsPayload deduplicates and preserves valid results", () => {
  const payload = {
    success: true,
    results: [
      { ticker: "INFY", market: "NYSE", company_name: "Infosys Limited" },
      { ticker: "INFY", market: "NYSE", company_name: "Duplicate" },
      { ticker: "INFY.NS", market: "NSE", company_name: "Infosys Limited" },
      { company_name: "Missing symbol row" },
    ],
  };

  const out = normalizeSearchResultsPayload(payload);
  assert.equal(out.length, 2);
  assert.deepEqual(
    out.map((r) => [r.ticker, r.market]),
    [
      ["INFY", "NYSE"],
      ["INFY.NS", "NSE"],
    ]
  );
});

test("isCompanyAlreadyInWatchlist detects exact (ticker, market) duplicates safely", () => {
  const wl = {
    watchlist_id: "wl-1",
    items: [
      { ticker: "TCS.NS", market: "NSE", company_name: "TCS" },
      { ticker: "INFY", market: "NYSE", company_name: "Infosys ADR" },
    ],
  };

  assert.equal(isCompanyAlreadyInWatchlist(wl, { ticker: "TCS.NS", market: "NSE" }), true);
  assert.equal(isCompanyAlreadyInWatchlist(wl, { ticker: "INFY", market: "NYSE" }), true);
  assert.equal(isCompanyAlreadyInWatchlist(wl, { ticker: "INFY.NS", market: "NSE" }), false);
  assert.equal(isCompanyAlreadyInWatchlist(wl, { ticker: "AAPL", market: "NASDAQ" }), false);
});
