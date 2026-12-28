import React, { useMemo, useState } from "react";
import SentimentDoughnutChart from "./SentimentDoughnutChart";
import {
  SENTIMENT_FILTER_OPTIONS,
  buildConciseSentimentSummary,
  computeSentimentBreakdown,
  extractCorporateEvents,
  filterItemsBySentiment,
  formatConfidencePct,
  formatSentimentLabel,
  formatSentimentScore,
  formatUtcTimestamp,
  splitNewsAndAnnouncements,
} from "../../utils/newsSentimentHelpers";

function getToneClass(label) {
  const norm = String(label || "UNAVAILABLE").trim().toUpperCase();
  if (norm === "POSITIVE") return "positive";
  if (norm === "NEGATIVE") return "negative";
  if (norm === "NEUTRAL") return "neutral";
  return "unavailable";
}

function getProviderStatusInfo(status) {
  const norm = String(status || "UNAVAILABLE").trim().toUpperCase();
  switch (norm) {
    case "AVAILABLE":
      return { text: "Available", tone: "available" };
    case "EMPTY":
      return { text: "No Items", tone: "empty" };
    case "CREDENTIALS_REQUIRED":
      return { text: "Key Required", tone: "credentials" };
    case "RATE_LIMITED":
      return { text: "Rate Limited", tone: "warning" };
    case "STALE":
      return { text: "Stale", tone: "warning" };
    case "ERROR":
      return { text: "Error", tone: "error" };
    default:
      return { text: "Unavailable", tone: "unavailable" };
  }
}

function formatPermissionTier(tier) {
  const raw = String(tier || "").trim();
  if (!raw) return "Standard";
  return raw.replace(/_/g, " ");
}

function SentimentFilterBar({ value, onChange, sectionLabel, items }) {
  const counts = useMemo(() => {
    const map = { ALL: items.length, POSITIVE: 0, NEUTRAL: 0, NEGATIVE: 0 };
    for (const item of items) {
      const lbl = String(item?.sentiment?.label || "").trim().toUpperCase();
      if (lbl in map) map[lbl] += 1;
    }
    return map;
  }, [items]);

  return (
    <div className="ns-filter-bar" role="group" aria-label={`Filter ${sectionLabel} by sentiment`}>
      {SENTIMENT_FILTER_OPTIONS.map((opt) => {
        const active = value === opt.value;
        const tone = opt.value === "ALL" ? "all" : getToneClass(opt.value);
        return (
          <button
            key={opt.value}
            type="button"
            aria-pressed={active}
            className={`ns-filter-pill ${tone} ${active ? "active" : ""}`}
            onClick={() => onChange(opt.value)}
          >
            <span>{opt.label}</span>
            <span className="ns-filter-count">{counts[opt.value] ?? 0}</span>
          </button>
        );
      })}
    </div>
  );
}

function NewsArticleCard({ item }) {
  const sentiment = item?.sentiment || {};
  const label = sentiment.label || "UNAVAILABLE";
  const tone = getToneClass(label);
  const publisher = item?.publisher || item?.source_name || "Source";

  return (
    <article className="ns-article-card">
      <div className="ns-article-main">
        <div className="ns-article-top-row">
          <h4 className="ns-article-headline">{item?.title || "Untitled release"}</h4>
          <span className={`ns-sent-pill sm ${tone}`}>{formatSentimentLabel(label)}</span>
        </div>

        <div className="ns-article-meta-row">
          <span className="ns-article-publisher">{publisher}</span>
          <span className="ns-dot" aria-hidden="true">·</span>
          <time className="ns-article-date" dateTime={item?.published_at_utc || ""}>
            {formatUtcTimestamp(item?.published_at_utc)}
          </time>
          {item?.url ? (
            <>
              <span className="ns-dot" aria-hidden="true">·</span>
              <a
                href={item.url}
                target="_blank"
                rel="noopener noreferrer"
                className="ns-source-link"
              >
                Original source ↗
              </a>
            </>
          ) : null}
        </div>
      </div>
    </article>
  );
}

export default function NewsSentimentPanel({
  selectedStock,
  windowDays = 30,
  data = null,
  loading = false,
  error = "",
  hideHeader = false,
  onWindowChange,
  onRefresh,
  initialNewsFilter = "ALL",
  initialAnnouncementFilter = "ALL",
  defaultEventsExpanded = false,
  defaultMoreDetailsOpen = false,
}) {
  const [newsFilter, setNewsFilter] = useState(initialNewsFilter);
  const [announcementFilter, setAnnouncementFilter] = useState(initialAnnouncementFilter);
  const [eventsExpanded, setEventsExpanded] = useState(defaultEventsExpanded);
  const [moreDetailsOpen, setMoreDetailsOpen] = useState(defaultMoreDetailsOpen);

  const activeData = data && typeof data === "object" ? data : null;
  const meta = activeData?.metadata || {};
  const modelMeta = activeData?.model || {};
  const summary = activeData?.summary || {};
  const overall = summary?.overall || {};
  const providerStatuses = Array.isArray(activeData?.provider_statuses)
    ? activeData.provider_statuses
    : [];
  const items = useMemo(
    () => (Array.isArray(activeData?.items) ? activeData.items : []),
    [activeData]
  );

  const { financialNews, officialAnnouncements } = useMemo(
    () => splitNewsAndAnnouncements(items),
    [items]
  );

  const filteredNews = useMemo(
    () => filterItemsBySentiment(financialNews, newsFilter),
    [financialNews, newsFilter]
  );

  const filteredAnnouncements = useMemo(
    () => filterItemsBySentiment(officialAnnouncements, announcementFilter),
    [officialAnnouncements, announcementFilter]
  );

  const newsBreakdown = useMemo(
    () => computeSentimentBreakdown(financialNews, activeData?.summary?.news || null),
    [financialNews, activeData]
  );

  const officialBreakdown = useMemo(
    () =>
      computeSentimentBreakdown(
        officialAnnouncements,
        activeData?.summary?.official_announcements || null
      ),
    [officialAnnouncements, activeData]
  );

  const corporateEvents = useMemo(() => extractCorporateEvents(items), [items]);

  const overallLabel =
    activeData?.sentiment_status === "AVAILABLE"
      ? overall.dominant_label || "NEUTRAL"
      : "UNAVAILABLE";
  const overallTone = getToneClass(overallLabel);
  const conciseSummary = useMemo(() => buildConciseSentimentSummary(activeData), [activeData]);

  const tickerLabel = meta.symbol || selectedStock?.ticker || selectedStock?.symbol || "";
  const companyLabel = meta.company_name || selectedStock?.company_name || "";

  return (
    <section className="ns-panel" aria-label="News and Sentiment Analysis">
      {/* Compact Controls Toolbar */}
      <div className="ns-toolbar">
        {!hideHeader ? (
          <div className="ns-toolbar-title">
            <span className="wl-eyebrow">NEWS &amp; SENTIMENT</span>
            <h2>
              {companyLabel || tickerLabel}
              {companyLabel && tickerLabel ? (
                <span className="ns-ticker-sub"> ({tickerLabel})</span>
              ) : null}
            </h2>
          </div>
        ) : (
          <div className="ns-toolbar-label">
            <span className="wl-eyebrow">LIVE FEED WINDOW</span>
          </div>
        )}

        <div className="ns-controls">
          <div className="ns-window-group" role="group" aria-label="Lookback window">
            {[7, 30, 90].map((days) => (
              <button
                key={days}
                type="button"
                className={`ns-window-btn ${windowDays === days ? "active" : ""}`}
                disabled={loading}
                onClick={() => onWindowChange && onWindowChange(days)}
              >
                {days}D
              </button>
            ))}
          </div>
          <button
            type="button"
            className="ns-refresh-btn"
            disabled={loading}
            onClick={() => onRefresh && onRefresh()}
          >
            {loading ? "Refreshing..." : "Refresh"}
          </button>
        </div>
      </div>

      {/* Loading & Error States */}
      {loading && !activeData ? (
        <div className="ns-state-banner loading" role="status">
          Fetching live news, exchange announcements, and FinBERT classifications...
        </div>
      ) : null}

      {error ? (
        <div className="ns-state-banner error" role="alert">
          <span>{error}</span>
          {onRefresh ? (
            <button type="button" className="ns-retry-btn" onClick={onRefresh}>
              Retry
            </button>
          ) : null}
        </div>
      ) : null}

      {activeData ? (
        <div className="ns-content">
          {/* Primary Overall Sentiment + Concise Summary */}
          <div className="ns-overview-strip">
            <div className="ns-overview-head">
              <div className="ns-overview-badge-group">
                <span className="wl-eyebrow">OVERALL SENTIMENT</span>
                <span className={`ns-sent-pill lg ${overallTone}`}>
                  {formatSentimentLabel(overallLabel)}
                </span>
              </div>
              {loading ? <span className="ns-updating-tag">Updating...</span> : null}
            </div>
            <p className="ns-summary-line">{conciseSummary}</p>
          </div>

          {/* Side-by-Side Sentiment Doughnut Analytics */}
          <div className="ns-charts-grid" aria-label="Sentiment Visual Analytics">
            <SentimentDoughnutChart
              title="Financial News Sentiment"
              breakdown={newsBreakdown}
              activeFilter={newsFilter}
              onSelectFilter={setNewsFilter}
            />
            <SentimentDoughnutChart
              title="Official Announcements Sentiment"
              breakdown={officialBreakdown}
              activeFilter={announcementFilter}
              onSelectFilter={setAnnouncementFilter}
            />
          </div>

          {activeData.sentiment_status === "UNAVAILABLE" && items.length === 0 ? (
            <div className="ns-empty-block">
              <h3>No Live News or Official Announcements</h3>
              <p>
                No verified articles or company filings were available for{" "}
                <strong>{tickerLabel || "this stock"}</strong> in the last {windowDays} days.
              </p>
            </div>
          ) : (
            <>
              {/* Independent Financial News & Official Announcements Sections */}
              <div className="ns-feeds-grid">
                <section className="ns-feed-section" aria-label="Financial News">
                  <div className="ns-section-head">
                    <div className="ns-section-title-row">
                      <h3>Financial News ({filteredNews.length})</h3>
                      {newsFilter !== "ALL" && financialNews.length > 0 ? (
                        <span className="ns-filtered-of">of {financialNews.length}</span>
                      ) : null}
                    </div>
                    <SentimentFilterBar
                      value={newsFilter}
                      onChange={setNewsFilter}
                      sectionLabel="Financial News"
                      items={financialNews}
                    />
                  </div>

                  {financialNews.length === 0 ? (
                    <div className="ns-empty-inline">
                      No financial news articles available in the last {windowDays} days.
                    </div>
                  ) : filteredNews.length === 0 ? (
                    <div className="ns-empty-inline">
                      <span>
                        No {formatSentimentLabel(newsFilter).toLowerCase()} financial news articles in
                        the last {windowDays} days.
                      </span>
                      <button
                        type="button"
                        className="ns-reset-filter-btn"
                        onClick={() => setNewsFilter("ALL")}
                      >
                        Show all ({financialNews.length})
                      </button>
                    </div>
                  ) : (
                    <div className="ns-feed-list">
                      {filteredNews.map((item) => (
                        <NewsArticleCard key={item.item_id} item={item} />
                      ))}
                    </div>
                  )}
                </section>

                <section className="ns-feed-section" aria-label="Official Announcements">
                  <div className="ns-section-head">
                    <div className="ns-section-title-row">
                      <h3>Official Announcements ({filteredAnnouncements.length})</h3>
                      {announcementFilter !== "ALL" && officialAnnouncements.length > 0 ? (
                        <span className="ns-filtered-of">of {officialAnnouncements.length}</span>
                      ) : null}
                    </div>
                    <SentimentFilterBar
                      value={announcementFilter}
                      onChange={setAnnouncementFilter}
                      sectionLabel="Official Announcements"
                      items={officialAnnouncements}
                    />
                  </div>

                  {officialAnnouncements.length === 0 ? (
                    <div className="ns-empty-inline">
                      No official exchange or corporate announcements available in the last{" "}
                      {windowDays} days.
                    </div>
                  ) : filteredAnnouncements.length === 0 ? (
                    <div className="ns-empty-inline">
                      <span>
                        No {formatSentimentLabel(announcementFilter).toLowerCase()} official
                        announcements in the last {windowDays} days.
                      </span>
                      <button
                        type="button"
                        className="ns-reset-filter-btn"
                        onClick={() => setAnnouncementFilter("ALL")}
                      >
                        Show all ({officialAnnouncements.length})
                      </button>
                    </div>
                  ) : (
                    <div className="ns-feed-list">
                      {filteredAnnouncements.map((item) => (
                        <NewsArticleCard key={item.item_id} item={item} />
                      ))}
                    </div>
                  )}
                </section>
              </div>

              {/* Compact Expandable Corporate Events */}
              <div className="ns-accordion">
                <button
                  type="button"
                  className="ns-accordion-trigger"
                  aria-expanded={eventsExpanded}
                  onClick={() => setEventsExpanded((prev) => !prev)}
                >
                  <span className="ns-accordion-title">
                    Corporate Events <span className="ns-count-badge">{corporateEvents.length}</span>
                  </span>
                  <span className="ns-accordion-chevron" aria-hidden="true">
                    {eventsExpanded ? "▾ Hide" : "▸ Expand"}
                  </span>
                </button>

                {eventsExpanded ? (
                  <div className="ns-accordion-body">
                    {corporateEvents.length === 0 ? (
                      <p className="ns-empty-inline">
                        No corporate events detected in the retrieved items.
                      </p>
                    ) : (
                      <div className="ns-events-list">
                        {corporateEvents.map((ev) => {
                          const tone = getToneClass(ev.sentiment?.label);
                          return (
                            <div key={ev.item_id} className="ns-event-row">
                              <div className="ns-event-row-top">
                                <span className="ns-event-category">{ev.category}</span>
                                <span className={`ns-sent-pill sm ${tone}`}>
                                  {formatSentimentLabel(ev.sentiment?.label)}
                                </span>
                              </div>
                              <p className="ns-event-title">{ev.title}</p>
                              {ev.snippet && ev.snippet !== ev.title ? (
                                <p className="ns-event-evidence">{ev.snippet}</p>
                              ) : null}
                              <div className="ns-article-meta-row">
                                <span className="ns-article-publisher">
                                  {ev.source_name || "Official Source"}
                                </span>
                                <span className="ns-dot" aria-hidden="true">·</span>
                                <span className="ns-article-date">
                                  {formatUtcTimestamp(ev.published_at_utc)}
                                </span>
                                {ev.url ? (
                                  <>
                                    <span className="ns-dot" aria-hidden="true">·</span>
                                    <a
                                      href={ev.url}
                                      target="_blank"
                                      rel="noopener noreferrer"
                                      className="ns-source-link"
                                    >
                                      Source ↗
                                    </a>
                                  </>
                                ) : null}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            </>
          )}

          {/* Collapsed-by-default More Details */}
          <div className="ns-accordion">
            <button
              type="button"
              className="ns-accordion-trigger"
              aria-expanded={moreDetailsOpen}
              onClick={() => setMoreDetailsOpen((prev) => !prev)}
            >
              <span className="ns-accordion-title">More Details</span>
              <span className="ns-accordion-chevron" aria-hidden="true">
                {moreDetailsOpen ? "▾ Hide" : "▸ Expand"}
              </span>
            </button>

            {moreDetailsOpen ? (
              <div className="ns-accordion-body ns-more-details-grid">
                {/* Detailed Sentiment Distribution */}
                <div className="ns-detail-section">
                  <h4>Sentiment Distribution &amp; Confidence</h4>
                  <div className="ns-detail-metrics">
                    <div className="ns-detail-kv">
                      <span>Positive</span>
                      <strong>
                        {overall.positive_count ?? 0} ({Math.round(overall.positive_pct || 0)}%)
                      </strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Neutral</span>
                      <strong>
                        {overall.neutral_count ?? 0} ({Math.round(overall.neutral_pct || 0)}%)
                      </strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Negative</span>
                      <strong>
                        {overall.negative_count ?? 0} ({Math.round(overall.negative_pct || 0)}%)
                      </strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Mean Confidence</span>
                      <strong>{formatConfidencePct(overall.mean_confidence)}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Mean Score</span>
                      <strong>{formatSentimentScore(overall.mean_sentiment_score)}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Duplicates Merged</span>
                      <strong>{meta.duplicates_removed ?? 0}</strong>
                    </div>
                  </div>
                </div>

                {/* Model & Retrieval Provenance */}
                <div className="ns-detail-section">
                  <h4>Model &amp; Retrieval Metadata</h4>
                  <div className="ns-detail-metrics">
                    <div className="ns-detail-kv">
                      <span>Model Version</span>
                      <strong>{modelMeta.model_version || "news-sentiment-v1.0"}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>License</span>
                      <strong>{modelMeta.license || "Apache-2.0"}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Integrity</span>
                      <strong>{modelMeta.sha256_verified ? "SHA256 verified" : "Unverified"}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Retrieved At</span>
                      <strong>{formatUtcTimestamp(meta.retrieved_at_utc)}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Freshness</span>
                      <strong>{meta.freshness_status || "verified"}</strong>
                    </div>
                    <div className="ns-detail-kv">
                      <span>Classified Items</span>
                      <strong>{meta.classified_items_count ?? items.length}</strong>
                    </div>
                  </div>
                </div>

                {/* Provider Availability & Licensing */}
                {providerStatuses.length > 0 ? (
                  <div className="ns-detail-section ns-detail-full">
                    <h4>Provider Availability &amp; Licensing</h4>
                    <div className="ns-provider-list">
                      {providerStatuses.map((p) => {
                        const info = getProviderStatusInfo(p.status);
                        return (
                          <div
                            key={p.provider_id || p.provider_name}
                            className={`ns-provider-row ${info.tone}`}
                          >
                            <div className="ns-provider-left">
                              <strong>{p.provider_name || p.provider_id}</strong>
                              <span className="ns-provider-tier">
                                License tier: {formatPermissionTier(p.permission_tier)}
                              </span>
                            </div>
                            <div className="ns-provider-right">
                              <span className={`ns-provider-badge ${info.tone}`}>{info.text}</span>
                              {typeof p.item_count === "number" ? (
                                <span className="ns-provider-count">{p.item_count} items</span>
                              ) : null}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                ) : null}

                {activeData.disclaimer ? (
                  <p className="ns-detail-disclaimer ns-detail-full">{activeData.disclaimer}</p>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>
      ) : null}
    </section>
  );
}
