import assert from "node:assert/strict";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "..", "..");

function buildSamplePayload() {
  return {
    success: true,
    sentiment_status: "AVAILABLE",
    disclaimer: "Non-advice disclaimer text.",
    metadata: {
      symbol: "RELIANCE.NS",
      company_name: "Reliance Industries Limited",
      market: "NSE",
      window_days: 30,
      retrieved_at_utc: "2026-12-08T12:00:00Z",
      freshness_status: "fresh",
      duplicates_removed: 2,
      classified_items_count: 5,
    },
    model: {
      model_version: "news-sentiment-v1.0",
      license: "Apache-2.0",
      sha256_verified: true,
    },
    summary: {
      overall: {
        count: 5,
        positive_count: 2,
        neutral_count: 2,
        negative_count: 1,
        positive_pct: 40,
        neutral_pct: 40,
        negative_pct: 20,
        mean_confidence: 0.86,
        mean_sentiment_score: 0.28,
        dominant_label: "POSITIVE",
      },
      news: { count: 3, dominant_label: "POSITIVE" },
      official_announcements: { count: 2, dominant_label: "NEUTRAL" },
    },
    provider_statuses: [
      {
        provider_id: "yahoo_finance_news",
        provider_name: "Yahoo Finance News",
        status: "AVAILABLE",
        permission_tier: "research_non_commercial",
        item_count: 3,
      },
      {
        provider_id: "finnhub_company_news",
        provider_name: "Finnhub Company News API",
        status: "CREDENTIALS_REQUIRED",
        permission_tier: "credentials_required_personal_or_commercial_license",
        item_count: 0,
      },
    ],
    items: [
      {
        item_id: "news-pos",
        source_id: "yahoo_finance_news",
        source_name: "Yahoo Finance News",
        source_type: "news",
        publisher: "TechCrunch",
        title: "Reliance expands strategic partnership in enterprise AI",
        raw_text: "Excerpt should stay hidden in minimal card.",
        url: "https://example.com/news-pos",
        published_at_utc: "2026-12-08T10:00:00Z",
        sentiment: { label: "POSITIVE", confidence: 0.88, sentiment_score: 0.76 },
      },
      {
        item_id: "news-neu",
        source_id: "yahoo_finance_news",
        source_name: "Yahoo Finance News",
        source_type: "news",
        publisher: "Reuters",
        title: "Reliance trades steady ahead of monthly refining data",
        raw_text: "Neutral news excerpt.",
        url: "https://example.com/news-neu",
        published_at_utc: "2026-12-07T14:00:00Z",
        sentiment: { label: "NEUTRAL", confidence: 0.79, sentiment_score: 0.04 },
      },
      {
        item_id: "news-neg",
        source_id: "yahoo_finance_news",
        source_name: "Yahoo Finance News",
        source_type: "news",
        publisher: "Bloomberg",
        title: "Reliance faces regulatory penalty investigation in retail unit",
        raw_text: "Negative news excerpt.",
        url: "https://example.com/news-neg",
        published_at_utc: "2026-12-06T09:00:00Z",
        sentiment: { label: "NEGATIVE", confidence: 0.91, sentiment_score: -0.78 },
      },
      {
        item_id: "ann-pos",
        source_id: "nse_announcements",
        source_name: "NSE India Corporate Announcements",
        source_type: "official_announcement",
        publisher: "National Stock Exchange of India (NSE)",
        title: "Quarterly earnings release shows strong revenue growth",
        raw_text: "Official earnings snippet for corporate event evidence.",
        url: "https://nsearchives.nseindia.com/earnings.pdf",
        published_at_utc: "2026-12-08T08:00:00Z",
        sentiment: { label: "POSITIVE", confidence: 0.85, sentiment_score: 0.65 },
      },
      {
        item_id: "ann-neu",
        source_id: "nse_announcements",
        source_name: "NSE India Corporate Announcements",
        source_type: "official_announcement",
        publisher: "National Stock Exchange of India (NSE)",
        title: "Notice of board meeting schedule for next month",
        raw_text: "Board notice text.",
        url: "https://nsearchives.nseindia.com/notice.pdf",
        published_at_utc: "2026-12-05T08:00:00Z",
        sentiment: { label: "NEUTRAL", confidence: 0.82, sentiment_score: 0.05 },
      },
    ],
  };
}

test("NewsSentimentPanel renders simplified layout, minimal cards, filter bars, and collapsed accordions by default", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });

  try {
    const { default: NewsSentimentPanel } = await vite.ssrLoadModule(
      "/src/components/news/NewsSentimentPanel.jsx"
    );

    const payload = buildSamplePayload();
    const html = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: {
          ticker: "RELIANCE.NS",
          market: "NSE",
          company_name: "Reliance Industries Limited",
        },
        windowDays: 30,
        data: payload,
        loading: false,
        error: "",
        hideHeader: true,
        onWindowChange: () => {},
        onRefresh: () => {},
      })
    );

    // Overall sentiment & concise summary
    assert.match(html, /OVERALL SENTIMENT/);
    assert.match(html, /Positive overall across 5 items/);

    // Independent filter bars rendered in both sections
    assert.match(html, /aria-label="Filter Financial News by sentiment"/);
    assert.match(html, /aria-label="Filter Official Announcements by sentiment"/);
    assert.match(html, /Financial News \(3\)/);
    assert.match(html, /Official Announcements \(2\)/);

    // Minimal cards keep headline, publisher, date, sentiment label, and clickable link
    assert.match(html, /Reliance expands strategic partnership in enterprise AI/);
    assert.match(html, /TechCrunch/);
    assert.match(html, /2026-12-08 10:00 UTC/);
    assert.match(html, /https:\/\/example\.com\/news-pos/);
    assert.match(html, /https:\/\/nsearchives\.nseindia\.com\/earnings\.pdf/);

    // Clutter removed from cards
    assert.doesNotMatch(html, /Excerpt should stay hidden in minimal card/);
    assert.doesNotMatch(html, /Score \+0\.76/);

    // Corporate Events & More Details collapsed by default
    assert.match(html, /Corporate Events/);
    assert.match(html, /More Details/);
    assert.doesNotMatch(html, /Official earnings snippet for corporate event evidence/);
    assert.doesNotMatch(html, /Finnhub Company News API/);
    assert.doesNotMatch(html, /Non-advice disclaimer text/);
  } finally {
    await vite.close();
  }
});

test("NewsSentimentPanel applies independent filters for Financial News and Official Announcements including empty state", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });

  try {
    const { default: NewsSentimentPanel } = await vite.ssrLoadModule(
      "/src/components/news/NewsSentimentPanel.jsx"
    );

    const payload = buildSamplePayload();

    // Test 1: Financial News = NEGATIVE while Official Announcements = POSITIVE
    const htmlIndependent = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: { ticker: "RELIANCE.NS", market: "NSE" },
        windowDays: 30,
        data: payload,
        hideHeader: true,
        initialNewsFilter: "NEGATIVE",
        initialAnnouncementFilter: "POSITIVE",
      })
    );
    assert.match(htmlIndependent, /Financial News \(1\)/);
    assert.match(htmlIndependent, /of 3/);
    assert.match(htmlIndependent, /Reliance faces regulatory penalty investigation in retail unit/);
    assert.doesNotMatch(htmlIndependent, /Reliance expands strategic partnership in enterprise AI/);

    assert.match(htmlIndependent, /Official Announcements \(1\)/);
    assert.match(htmlIndependent, /Quarterly earnings release shows strong revenue growth/);
    assert.doesNotMatch(htmlIndependent, /Notice of board meeting schedule for next month/);

    // Test 2: Financial News = NEUTRAL while Official Announcements = NEGATIVE (empty result)
    const htmlEmptyAnnouncements = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: { ticker: "RELIANCE.NS", market: "NSE" },
        windowDays: 30,
        data: payload,
        hideHeader: true,
        initialNewsFilter: "NEUTRAL",
        initialAnnouncementFilter: "NEGATIVE",
      })
    );
    assert.match(htmlEmptyAnnouncements, /Financial News \(1\)/);
    assert.match(htmlEmptyAnnouncements, /Reliance trades steady ahead of monthly refining data/);
    assert.match(htmlEmptyAnnouncements, /Official Announcements \(0\)/);
    assert.match(
      htmlEmptyAnnouncements,
      /No negative official announcements in the last 30 days\./
    );
    assert.match(htmlEmptyAnnouncements, /Show all \(2\)/);

    // Test 3: Expanded Corporate Events & More Details show evidence, providers, model metadata & distribution
    const htmlExpanded = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: { ticker: "RELIANCE.NS", market: "NSE" },
        windowDays: 30,
        data: payload,
        hideHeader: true,
        defaultEventsExpanded: true,
        defaultMoreDetailsOpen: true,
      })
    );
    assert.match(htmlExpanded, /Official earnings snippet for corporate event evidence/);
    assert.match(htmlExpanded, /Yahoo Finance News/);
    assert.match(htmlExpanded, /Finnhub Company News API/);
    assert.match(htmlExpanded, /Key Required/);
    assert.match(htmlExpanded, /news-sentiment-v1\.0/);
    assert.match(htmlExpanded, /SHA256 verified/);
    assert.match(htmlExpanded, /2026-12-08 12:00 UTC/);
    assert.match(htmlExpanded, /Non-advice disclaimer text/);
  } finally {
    await vite.close();
  }
});


test("NewsSentimentPanel renders Financial News and Official Announcements doughnut charts above feeds and handles zero-result states cleanly", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });

  try {
    const { default: NewsSentimentPanel } = await vite.ssrLoadModule(
      "/src/components/news/NewsSentimentPanel.jsx"
    );

    const payload = buildSamplePayload();
    const html = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: { ticker: "RELIANCE.NS", market: "NSE" },
        windowDays: 30,
        data: payload,
        hideHeader: true,
        initialNewsFilter: "NEGATIVE",
      })
    );

    // Both chart titles appear BEFORE the feeds grid
    const chartsIdx = html.indexOf("Sentiment Visual Analytics");
    const newsFeedIdx = html.indexOf("aria-label=\"Financial News\"");
    assert.ok(chartsIdx !== -1 && newsFeedIdx !== -1 && chartsIdx < newsFeedIdx);

    assert.match(html, /Financial News Sentiment/);
    assert.match(html, /Official Announcements Sentiment/);

    // Required semantic colors (#22c55e green, #38bdf8 cyan, #ef4444 red)
    assert.match(html, /#22c55e/);
    assert.match(html, /#38bdf8/);
    assert.match(html, /#ef4444/);

    // SVG tooltips & center totals (3 financial news = 34/33/33; 2 announcements = 50/50)
    assert.match(html, /<title>Positive: 1 \(34%\)<\/title>/);
    assert.match(html, /<title>Neutral: 1 \(33%\)<\/title>/);
    assert.match(html, /<title>Negative: 1 \(33%\)<\/title>/);
    assert.match(html, /<title>Positive: 1 \(50%\)<\/title>/);
    assert.match(html, /<title>Neutral: 1 \(50%\)<\/title>/);

    // Chart active filter synced with News filter bar (Reset button shown for Negative)
    assert.match(html, /Reset \(Negative\)/);

    // Zero-result / unavailable payload -> no misleading 0% shares or NaN%
    const emptyHtml = renderToStaticMarkup(
      React.createElement(NewsSentimentPanel, {
        selectedStock: { ticker: "INFY.NS", market: "NSE" },
        windowDays: 30,
        data: {
          success: true,
          sentiment_status: "UNAVAILABLE",
          metadata: { symbol: "INFY.NS", market: "NSE", window_days: 30 },
          summary: {
            overall: { count: 0, dominant_label: "UNAVAILABLE" },
            news: { count: 0 },
            official_announcements: { count: 0 },
          },
          provider_statuses: [],
          items: [],
        },
        hideHeader: true,
      })
    );

    assert.match(emptyHtml, /Financial News Sentiment/);
    assert.match(emptyHtml, /Official Announcements Sentiment/);
    assert.match(emptyHtml, /No items/);
    assert.match(emptyHtml, /No classified items in this window\./);
    assert.doesNotMatch(emptyHtml, /NaN%/);
  } finally {
    await vite.close();
  }
});
