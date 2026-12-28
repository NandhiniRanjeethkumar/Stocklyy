/**
 * newsSentimentHelpers.js
 * =======================
 * Pure display/grouping helpers for backend `POST /api/news-sentiment/analyze` payloads.
 * Never performs client-side NLP/FinBERT scoring or invents missing items/events.
 */

const EVENT_RULES = [
  {
    category: "Earnings & Financial Results",
    tone: "earnings",
    secForms: new Set(["10-K", "10-Q", "20-F"]),
    secItems: new Set(["2.02"]),
    keywords: [
      /\bquarterly\s+results?\b/i,
      /\bfinancial\s+results?\b/i,
      /\bearnings\b/i,
      /\bq[1-4]\b.*\b(results?|revenue|profit|eps|guidance)\b/i,
      /\bdividend\b/i,
      /\bresults?\s+of\s+operations\b/i,
    ],
  },
  {
    category: "Acquisitions & Strategic Deals",
    tone: "ma",
    secForms: new Set(),
    secItems: new Set(["1.01", "2.01"]),
    keywords: [
      /\bacquisition\b/i,
      /\bacquires?\b/i,
      /\bmerger\b/i,
      /\bjoint\s+venture\b/i,
      /\bstrategic\s+(partnership|alliance|agreement|collaboration)\b/i,
      /\bdefinitive\s+agreement\b/i,
      /\bstake\s+(acquisition|purchase|sale)\b/i,
    ],
  },
  {
    category: "Regulatory & Exchange Disclosures",
    tone: "regulatory",
    secForms: new Set(["8-K", "6-K", "SC 13D", "DEF 14A"]),
    secItems: new Set(["3.01", "4.02", "5.02", "7.01", "8.01"]),
    keywords: [
      /\bregulation\s+30\b/i,
      /\blodr\b/i,
      /\bsebi\b/i,
      /\bsec\s+filing\b/i,
      /\bform\s+(8-k|6-k|10-k|10-q|20-f)\b/i,
      /\bantitrust\b/i,
      /\bregulatory\b/i,
      /\baction\(s\)\s+taken\s+or\s+orders?\s+passed\b/i,
      /\bdelisting\b/i,
      /\bcompliance\b/i,
    ],
  },
];

export function splitNewsAndAnnouncements(items) {
  const safeItems = Array.isArray(items) ? items : [];
  const financialNews = [];
  const officialAnnouncements = [];

  for (const item of safeItems) {
    if (!item || typeof item !== "object") continue;
    const stype = String(item.source_type || "").toLowerCase();
    if (stype === "official_announcement" || stype === "investor_relations") {
      officialAnnouncements.push(item);
    } else {
      financialNews.push(item);
    }
  }

  return { financialNews, officialAnnouncements };
}

export function extractCorporateEvents(items) {
  const safeItems = Array.isArray(items) ? items : [];
  const events = [];

  for (const item of safeItems) {
    if (!item || typeof item !== "object") continue;
    const title = String(item.title || "");
    const rawText = String(item.raw_text || "");
    const meta = item.metadata && typeof item.metadata === "object" ? item.metadata : {};
    const form = String(meta.form || "").toUpperCase();
    const secItemCodes = String(meta.items || "")
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const subcat = String(meta.subcategory || meta.category || "");
    const combinedText = `${title} ${subcat} ${rawText}`;

    const matchedCategories = [];
    let primaryTone = "regulatory";

    for (const rule of EVENT_RULES) {
      const formHit = form && rule.secForms.has(form);
      const itemCodeHit = secItemCodes.some((c) => rule.secItems.has(c));
      const keywordHit = rule.keywords.some((re) => re.test(combinedText));
      if (formHit || itemCodeHit || keywordHit) {
        matchedCategories.push(rule.category);
        if (matchedCategories.length === 1) {
          primaryTone = rule.tone;
        }
      }
    }

    if (matchedCategories.length > 0) {
      const cleanRaw = rawText.trim();
      events.push({
        item_id: item.item_id,
        category: matchedCategories[0],
        all_categories: matchedCategories,
        tone: primaryTone,
        title: title || cleanRaw.slice(0, 120),
        snippet: cleanRaw && cleanRaw !== title.trim() ? cleanRaw.slice(0, 180) : "",
        source_name: item.publisher || item.source_name || item.source_id,
        source_type: item.source_type,
        published_at_utc: item.published_at_utc,
        url: item.url,
        sentiment: item.sentiment || null,
      });
    }
  }

  return events;
}

export function formatSentimentLabel(label) {
  const norm = String(label || "UNAVAILABLE").trim().toUpperCase();
  if (norm === "POSITIVE") return "Positive";
  if (norm === "NEGATIVE") return "Negative";
  if (norm === "NEUTRAL") return "Neutral";
  return "Unavailable";
}

export function getSentimentToneClass(label) {
  const norm = String(label || "").trim().toUpperCase();
  if (norm === "POSITIVE") return "pos";
  if (norm === "NEGATIVE") return "neg";
  if (norm === "NEUTRAL") return "neu";
  return "unavail";
}

export function formatUtcTimestamp(isoStr) {
  if (!isoStr) return "Date unavailable";
  const d = new Date(isoStr);
  if (Number.isNaN(d.getTime())) return String(isoStr);
  const yyyy = d.getUTCFullYear();
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(d.getUTCDate()).padStart(2, "0");
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const min = String(d.getUTCMinutes()).padStart(2, "0");
  return `${yyyy}-${mm}-${dd} ${hh}:${min} UTC`;
}

export function formatConfidencePct(conf) {
  if (conf === null || conf === undefined || Number.isNaN(Number(conf))) return "—";
  return `${(Number(conf) * 100).toFixed(1)}%`;
}

export function formatSentimentScore(score) {
  if (score === null || score === undefined || Number.isNaN(Number(score))) return "—";
  const n = Number(score);
  return `${n > 0 ? "+" : ""}${n.toFixed(2)}`;
}

export const SENTIMENT_FILTER_OPTIONS = [
  { value: "ALL", label: "All" },
  { value: "POSITIVE", label: "Positive" },
  { value: "NEUTRAL", label: "Neutral" },
  { value: "NEGATIVE", label: "Negative" },
];

export function filterItemsBySentiment(items, filterValue = "ALL") {
  const safeItems = Array.isArray(items) ? items : [];
  const normalized = String(filterValue || "ALL").trim().toUpperCase();
  if (!normalized || normalized === "ALL") {
    return safeItems;
  }
  return safeItems.filter(
    (item) => String(item?.sentiment?.label || "").trim().toUpperCase() === normalized
  );
}

export function buildConciseSentimentSummary(payload) {
  if (!payload || payload.sentiment_status !== "AVAILABLE") {
    const meta = payload?.metadata || {};
    const statuses = Array.isArray(payload?.provider_statuses) ? payload.provider_statuses : [];
    const unavailableNames = statuses
      .filter((p) => ["UNAVAILABLE", "STALE", "RATE_LIMITED", "ERROR"].includes(p.status))
      .map((p) => `${p.provider_name || p.provider_id} (${p.status})`);
    return unavailableNames.length > 0
      ? `No live articles or official announcements were retrieved for ${meta.symbol || "this stock"} within ${meta.window_days || 30} days. Provider status: ${unavailableNames.join(", ")}.`
      : "No financial news or official announcements were available from enabled providers in this lookback window.";
  }

  const meta = payload.metadata || {};
  const summary = payload.summary || {};
  const overall = summary.overall || {};
  const news = summary.news || {};
  const official = summary.official_announcements || {};

  const total = overall.count || 0;
  const breakdown = `${overall.positive_count || 0} positive · ${overall.neutral_count || 0} neutral · ${overall.negative_count || 0} negative`;
  const scopeParts = [];
  if (news.count > 0) scopeParts.push(`${news.count} news`);
  if (official.count > 0) scopeParts.push(`${official.count} official`);
  const scope = scopeParts.length > 0 ? ` (${scopeParts.join(", ")})` : "";

  return `${formatSentimentLabel(overall.dominant_label)} overall across ${total} item${total === 1 ? "" : "s"}${scope} over the last ${meta.window_days || 30} days — ${breakdown}.`;
}


/**
 * Compute exact FinBERT Positive / Neutral / Negative counts and balanced integer
 * percentages (summing to 100 when total > 0, or null when total === 0).
 */
export function computeSentimentBreakdown(items, summaryFallback = null) {
  const safeItems = Array.isArray(items) ? items : [];
  let positiveCount = 0;
  let neutralCount = 0;
  let negativeCount = 0;

  for (const item of safeItems) {
    const label = String(item?.sentiment?.label || "").trim().toUpperCase();
    if (label === "POSITIVE") positiveCount += 1;
    else if (label === "NEUTRAL") neutralCount += 1;
    else if (label === "NEGATIVE") negativeCount += 1;
  }

  let total = positiveCount + neutralCount + negativeCount;

  // Fallback to backend summary block only if items array was omitted (e.g., include_items=false)
  if (total === 0 && safeItems.length === 0 && summaryFallback && typeof summaryFallback === "object") {
    positiveCount = Math.max(0, Number(summaryFallback.positive_count) || 0);
    neutralCount = Math.max(0, Number(summaryFallback.neutral_count) || 0);
    negativeCount = Math.max(0, Number(summaryFallback.negative_count) || 0);
    total = positiveCount + neutralCount + negativeCount;
  }

  const rawCounts = [positiveCount, neutralCount, negativeCount];
  let pcts = [null, null, null];

  if (total > 0) {
    const exact = rawCounts.map((c) => (c * 100) / total);
    const floors = exact.map((val) => Math.floor(val));
    let remainder = 100 - floors.reduce((acc, v) => acc + v, 0);

    const order = [0, 1, 2].sort((a, b) => {
      const diff = (exact[b] - floors[b]) - (exact[a] - floors[a]);
      if (Math.abs(diff) > 1e-9) return diff;
      if (rawCounts[b] !== rawCounts[a]) return rawCounts[b] - rawCounts[a];
      return a - b;
    });

    for (let i = 0; i < remainder; i += 1) {
      floors[order[i % 3]] += 1;
    }
    pcts = floors;
  }

  const segments = [
    {
      key: "POSITIVE",
      label: "Positive",
      color: "#22c55e",
      count: positiveCount,
      pct: pcts[0],
      ratio: total > 0 ? positiveCount / total : 0,
    },
    {
      key: "NEUTRAL",
      label: "Neutral",
      color: "#38bdf8",
      count: neutralCount,
      pct: pcts[1],
      ratio: total > 0 ? neutralCount / total : 0,
    },
    {
      key: "NEGATIVE",
      label: "Negative",
      color: "#ef4444",
      count: negativeCount,
      pct: pcts[2],
      ratio: total > 0 ? negativeCount / total : 0,
    },
  ];

  return {
    total,
    positiveCount,
    neutralCount,
    negativeCount,
    segments,
  };
}

/**
 * Toggle or apply a sentiment filter when clicking a chart slice or legend item.
 */
export function resolveNextSentimentFilter(currentFilter, clickedKey, total = 0) {
  if (!total || total <= 0) return currentFilter || "ALL";
  const current = String(currentFilter || "ALL").trim().toUpperCase();
  const next = String(clickedKey || "ALL").trim().toUpperCase();
  if (!["POSITIVE", "NEUTRAL", "NEGATIVE"].includes(next)) return "ALL";
  return current === next ? "ALL" : next;
}
