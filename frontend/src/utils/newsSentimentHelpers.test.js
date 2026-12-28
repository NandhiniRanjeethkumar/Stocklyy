import assert from "node:assert/strict";
import test from "node:test";
import {
  SENTIMENT_FILTER_OPTIONS,
  buildConciseSentimentSummary,
  computeSentimentBreakdown,
  extractCorporateEvents,
  filterItemsBySentiment,
  formatConfidencePct,
  formatSentimentLabel,
  formatUtcTimestamp,
  resolveNextSentimentFilter,
  splitNewsAndAnnouncements,
} from "./newsSentimentHelpers.js";

test("splitNewsAndAnnouncements cleanly separates media news from official filings and IR", () => {
  const items = [
    { item_id: "1", source_type: "news", title: "Market story" },
    { item_id: "2", source_type: "official_announcement", title: "NSE Reg 30 filing" },
    { item_id: "3", source_type: "investor_relations", title: "Apple Newsroom release" },
  ];
  const { financialNews, officialAnnouncements } = splitNewsAndAnnouncements(items);
  assert.equal(financialNews.length, 1);
  assert.equal(officialAnnouncements.length, 2);
  assert.equal(financialNews[0].item_id, "1");
  assert.deepEqual(
    officialAnnouncements.map((x) => x.item_id),
    ["2", "3"]
  );
});

test("extractCorporateEvents identifies earnings, acquisitions, and regulatory filings when present", () => {
  const items = [
    {
      item_id: "sec1",
      source_type: "official_announcement",
      source_id: "sec_edgar",
      title: "Apple Inc. filed Form 8-K — EARNINGS RELEASE",
      raw_text: "Items disclosed: Item 2.02: Results of Operations and Financial Condition",
      metadata: { form: "8-K", items: "2.02,9.01" },
      url: "https://www.sec.gov/Archives/edgar/1",
      published_at_utc: "2026-12-08T16:00:00Z",
      sentiment: { label: "POSITIVE", confidence: 0.91 },
    },
    {
      item_id: "ma1",
      source_type: "news",
      source_id: "yahoo_finance_news",
      title: "Company announces strategic acquisition of cloud unit",
      raw_text: "Signed definitive agreement for $480m.",
      metadata: {},
      url: "https://example.com/ma",
      published_at_utc: "2026-12-07T12:00:00Z",
      sentiment: { label: "POSITIVE", confidence: 0.82 },
    },
    {
      item_id: "other1",
      source_type: "news",
      source_id: "yahoo_finance_news",
      title: "Broader market closes slightly higher Tuesday",
      raw_text: "Index ticks up modestly.",
      metadata: {},
      url: "https://example.com/mkt",
      published_at_utc: "2026-12-06T12:00:00Z",
      sentiment: { label: "NEUTRAL", confidence: 0.77 },
    },
  ];
  const events = extractCorporateEvents(items);
  assert.equal(events.length, 2);
  assert.equal(events[0].category, "Earnings & Financial Results");
  assert.equal(events[1].category, "Acquisitions & Strategic Deals");
});

test("buildConciseSentimentSummary handles unavailable state without inventing items", () => {
  const msg = buildConciseSentimentSummary({
    sentiment_status: "UNAVAILABLE",
    metadata: { symbol: "INFY", window_days: 30 },
    provider_statuses: [
      { provider_id: "yahoo_finance_news", provider_name: "Yahoo Finance", status: "UNAVAILABLE" },
    ],
  });
  assert.match(msg, /No live articles or official announcements/i);
  assert.match(msg, /Yahoo Finance \(UNAVAILABLE\)/);
  assert.equal(formatSentimentLabel("POSITIVE"), "Positive");
  assert.equal(formatConfidencePct(0.8315), "83.2%");
  assert.equal(formatUtcTimestamp("2026-12-08T06:00:39Z"), "2026-12-08 06:00 UTC");
});


test("SENTIMENT_FILTER_OPTIONS and filterItemsBySentiment support All, Positive, Neutral, and Negative", () => {
  assert.deepEqual(
    SENTIMENT_FILTER_OPTIONS.map((opt) => opt.label),
    ["All", "Positive", "Neutral", "Negative"]
  );

  const items = [
    { item_id: "p1", sentiment: { label: "POSITIVE" } },
    { item_id: "n1", sentiment: { label: "NEUTRAL" } },
    { item_id: "g1", sentiment: { label: "NEGATIVE" } },
    { item_id: "p2", sentiment: { label: "POSITIVE" } },
  ];

  assert.equal(filterItemsBySentiment(items, "ALL").length, 4);
  assert.deepEqual(
    filterItemsBySentiment(items, "POSITIVE").map((x) => x.item_id),
    ["p1", "p2"]
  );
  assert.deepEqual(
    filterItemsBySentiment(items, "NEUTRAL").map((x) => x.item_id),
    ["n1"]
  );
  assert.deepEqual(
    filterItemsBySentiment(items, "NEGATIVE").map((x) => x.item_id),
    ["g1"]
  );
  assert.deepEqual(filterItemsBySentiment(items, "INVALID"), []);
});


test("computeSentimentBreakdown computes exact counts, balanced 100% totals, colors, and safe zero handling", () => {
  // Balanced thirds: 1 Pos, 1 Neu, 1 Neg -> sums to 100
  const thirds = computeSentimentBreakdown([
    { sentiment: { label: "POSITIVE" } },
    { sentiment: { label: "NEUTRAL" } },
    { sentiment: { label: "NEGATIVE" } },
  ]);
  assert.equal(thirds.total, 3);
  assert.equal(
    thirds.segments.reduce((acc, s) => acc + s.pct, 0),
    100
  );
  assert.deepEqual(
    thirds.segments.map((s) => s.color),
    ["#22c55e", "#38bdf8", "#ef4444"]
  );

  // Real AAPL official split: 5 Pos, 8 Neu, 1 Neg = 14 -> 36%, 57%, 7% -> sum 100
  const aaplOfficial = computeSentimentBreakdown([
    ...Array.from({ length: 5 }, () => ({ sentiment: { label: "POSITIVE" } })),
    ...Array.from({ length: 8 }, () => ({ sentiment: { label: "NEUTRAL" } })),
    { sentiment: { label: "NEGATIVE" } },
  ]);
  assert.equal(aaplOfficial.total, 14);
  assert.deepEqual(
    aaplOfficial.segments.map((s) => s.pct),
    [36, 57, 7]
  );
  assert.equal(
    aaplOfficial.segments.reduce((acc, s) => acc + s.pct, 0),
    100
  );

  // Zero items -> null pcts so no misleading 0% distribution is displayed
  const empty = computeSentimentBreakdown([]);
  assert.equal(empty.total, 0);
  assert.deepEqual(
    empty.segments.map((s) => s.pct),
    [null, null, null]
  );
  assert.deepEqual(
    empty.segments.map((s) => s.ratio),
    [0, 0, 0]
  );
});

test("resolveNextSentimentFilter toggles active selection cleanly and preserves zero-item guard", () => {
  assert.equal(resolveNextSentimentFilter("ALL", "POSITIVE", 5), "POSITIVE");
  assert.equal(resolveNextSentimentFilter("POSITIVE", "POSITIVE", 5), "ALL");
  assert.equal(resolveNextSentimentFilter("POSITIVE", "NEGATIVE", 5), "NEGATIVE");
  assert.equal(resolveNextSentimentFilter("ALL", "POSITIVE", 0), "ALL");
});
