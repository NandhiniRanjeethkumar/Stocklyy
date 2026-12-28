import test from "node:test";
import assert from "node:assert/strict";
import path from "node:path";
import { fileURLToPath } from "node:url";
import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "../..");

const SAMPLE_PARTIAL_RESPONSE = {
  orchestration_status: "PARTIAL_SUCCESS",
  company: {
    company_name: "Reliance Industries Limited",
    normalized_symbol: "RELIANCE.NS",
    market: "NSE",
    currency: "INR",
  },
  timestamps: { orchestrated_at_utc: "2026-12-20T13:38:20Z" },
  agent_statuses: {
    fundamental: { status: "SUCCESS", duration_ms: 400, retry_count: 0, data_source: "Yahoo Finance" },
    technical: { status: "SUCCESS", duration_ms: 210, retry_count: 0, data_source: "Yahoo Finance" },
    news_sentiment: {
      status: "UNAVAILABLE",
      duration_ms: 50,
      retry_count: 0,
      error_code: "NO_NEWS_AVAILABLE",
      error: "All providers unavailable",
    },
    risk_analysis: { status: "SUCCESS", duration_ms: 350, retry_count: 0, data_source: "Yahoo Finance" },
    forecast: { status: "SUCCESS", duration_ms: 290, retry_count: 0, data_source: "Yahoo Finance" },
  },
  combined_summary: {
    workflow_engine: "langgraph",
    core_agents_succeeded: 2,
    core_agents_total: 3,
    executive_overview: "Unified synthesis with partial data.",
    fundamental: {
      available: true,
      sector: "Energy",
      profitability_classification: "Moderately Profitable",
      net_margin_pct: 7.64,
      roe_pct: 8.93,
      revenue_growth_yoy_pct: 9.59,
    },
    technical: {
      available: true,
      latest_bar_date: "2026-12-18",
      latest_close: 1246.0,
      trend: "MIXED",
      rsi_14: 33.38,
      volatility_regime: "LOW_VS_60D",
    },
    news_sentiment: { available: false },
    risk_analysis: {
      available: true,
      overall_risk_level: "LOW",
      vol_21d_ann_pct: 25.44,
      vol_21d_estimation_type: "deterministic_fallback",
      tail_5d_5pct_var_pct: -5.72,
      tail_5d_5pct_cvar_pct: -7.13,
      drawdown_52w_pct: -12.4,
    },
    forecast: {
      available: true,
      horizon: "1w",
      model_kind: "trained_ml",
      forecast_end_price: 1245.98,
      expected_return_pct: 0.0,
      forecast_end_date: "2026-12-25",
    },
    stage_history: [
      "validate_and_plan",
      "dispatch_agents",
      "validate_outputs",
      "evaluate_conflicts",
      "synthesize_report",
    ],
  },
  devils_advocate: {
    overall_challenge_level: "INSUFFICIENT_DATA",
    challenge_count: 0,
    data_completeness_status: "PARTIAL_UPSTREAM_DATA",
    incomplete_data_notices: ["News & Sentiment output unavailable."],
  },
  data_sources: [{ agent: "fundamental", source: "Yahoo Finance", freshness_status: "available" }],
  limitations: ["news_sentiment: No news items retrieved."],
  persistence: {
    persisted: true,
    research_task_id: "f13fcb42-f3ba-46f2-9448-f27687018796",
    persistence_status: "COMPLETED_SAVED",
  },
};

test("authService.orchestrateStockResearch posts normalized payload to /research/orchestrate", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const authMod = await vite.ssrLoadModule("/src/services/authService.js");
    const calls = [];
    const origPost = authMod.default.post;
    authMod.default.post = async (url, payload) => {
      calls.push({ url, payload });
      return { data: { success: true, orchestration_status: "COMPLETED" } };
    };
    try {
      await authMod.orchestrateStockResearch({
        ticker: "reliance.ns",
        market: "nse",
        companyName: "Reliance Industries Limited",
        analysisPeriod: "1y",
        persistHistory: true,
      });
    } finally {
      authMod.default.post = origPost;
    }

    assert.equal(calls.length, 1);
    assert.equal(calls[0].url, "/research/orchestrate");
    assert.equal(calls[0].payload.persist_history, true);
    assert.equal(calls[0].payload.ticker, "RELIANCE.NS");
    assert.equal(calls[0].payload.market, "NSE");
  } finally {
    await vite.close();
  }
});

test("extractOrchestrationViewModel builds concise summary and handles partial data honestly", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { extractOrchestrationViewModel } = await vite.ssrLoadModule(
      "/src/utils/researchOrchestrationHelpers.js"
    );

    assert.equal(extractOrchestrationViewModel(null), null);

    const vm = extractOrchestrationViewModel(SAMPLE_PARTIAL_RESPONSE);
    assert.equal(vm.orchestrationStatus, "PARTIAL_SUCCESS");
    assert.equal(vm.fundamental.profitabilityClassification, "Moderately Profitable");
    assert.equal(vm.newsSentiment, null);
    assert.match(vm.conciseSummary, /partial coverage/i);
    assert.doesNotMatch(vm.conciseSummary, /\b(Buy|Sell|Hold)\b/);
    assert.ok(vm.conciseSummary.length < 420);
  } finally {
    await vite.close();
  }
});

test("OrchestrationResultPanel renders 5 clean cards, concise summary, collapsed details and honest partial state", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { default: OrchestrationResultPanel } = await vite.ssrLoadModule(
      "/src/components/research/OrchestrationResultPanel.jsx"
    );

    const html = renderToStaticMarkup(
      React.createElement(OrchestrationResultPanel, {
        result: SAMPLE_PARTIAL_RESPONSE,
        loading: false,
        error: "",
        analysisPeriod: "1y",
        onViewHistory: () => {},
      })
    );

    // 5 specialist agent cards in exact order with 3+2 grid positioning classes
    const posClasses = [
      "sup-card-pos-fundamental",
      "sup-card-pos-technical",
      "sup-card-pos-news_sentiment",
      "sup-card-pos-risk_analysis",
      "sup-card-pos-forecast",
    ];
    let lastPos = -1;
    for (const cls of posClasses) {
      const idx = html.indexOf(cls);
      assert.ok(idx > lastPos, `Expected '${cls}' after index ${lastPos}, got ${idx}`);
      lastPos = idx;
    }

    // Entire cards are clickable buttons, unselected by default, with hint
    assert.match(html, /<button type="button" class="sup-card sup-card-pos-fundamental "/);
    assert.match(html, /aria-pressed="false"/);
    assert.match(html, /Click to explore/);
    assert.doesNotMatch(html, /data-testid="selected-agent-detail"/);

    // Real data values inside cards
    assert.match(html, /Moderately Profitable/);
    assert.match(html, /8\.93%/);
    assert.match(html, /MIXED/);
    assert.match(html, /LOW/);
    assert.match(html, /25\.44%/);

    // Honest partial / unavailable handling
    assert.match(html, /PARTIAL_SUCCESS/);
    assert.match(html, /UNAVAILABLE/);
    assert.match(html, /All providers unavailable/);

    // Concise Supervisor summary & collapsed details
    assert.match(html, /Supervisor Intelligence Summary/);
    assert.match(html, /INSUFFICIENT_DATA/);
    assert.match(html, /View Full Report/);
    assert.match(html, /Download Markdown/);
    assert.match(html, /Download PDF/);
    assert.match(html, /Print Report/);
    assert.match(html, /data-testid="summary-missing-data"/);
    assert.doesNotMatch(html, /data-testid="summary-missing-data"[^>]*open/);
    assert.match(html, /Missing Data &amp; Limitations/);
    assert.match(html, /Partially Available/);
    assert.match(html, /Not Available/);
    assert.match(html, /Reason not provided/);
    assert.match(html, /<details class="sup-details-accordion/);
    assert.doesNotMatch(html, /<details class="sup-details-accordion[^>]*open/);
    assert.match(html, /Saved to Research History/);
  } finally {
    await vite.close();
  }
});

test("dataAvailability detects missing fields, preserves exact backend reasons and never invents reasons", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { extractOrchestrationViewModel } = await vite.ssrLoadModule(
      "/src/utils/researchOrchestrationHelpers.js"
    );

    const payload = {
      ...SAMPLE_PARTIAL_RESPONSE,
      limitations: [
        "risk_analysis: ML volatility ensemble bypassed (INSUFFICIENT_HISTORY); deterministic 30d EWMA reported instead.",
        "risk_analysis: Downside probability ML models remain unpromoted (NO USEFUL ML CHAMPION in Task 15.3).",
      ],
    };
    const vm = extractOrchestrationViewModel(payload);

    assert.equal(vm.dataAvailability.news_sentiment.status, "Not Available");
    assert.equal(vm.dataAvailability.news_sentiment.agentAvailable, false);
    assert.equal(vm.dataAvailability.news_sentiment.unavailableReason, "All providers unavailable");

    // In SAMPLE_PARTIAL_RESPONSE all 5 required risk fields are present, so completeness
    // is Available while modelAvailability honestly reports Deterministic Fallback.
    assert.equal(vm.dataAvailability.risk_analysis.status, "Available");
    assert.equal(vm.dataAvailability.risk_analysis.modelAvailability.label, "Deterministic Fallback");
    assert.equal(vm.dataAvailability.risk_analysis.modelNotGenerated.length, 2);

    // Optional fields like P/E Ratio do not falsely trigger Partially Available.
    assert.equal(vm.dataAvailability.fundamental.missingMetrics.some((m) => m.label === "P/E Ratio"), false);
    const peOptional = vm.dataAvailability.fundamental.optionalMissingMetrics.find(
      (m) => m.label === "P/E Ratio"
    );
    assert.ok(peOptional, "Expected P/E Ratio to be listed as optional missing");
    assert.equal(peOptional.reason, "Reason not provided");

    // Original null values remain null (never turned into zero)
    assert.equal(vm.fundamental.peRatio, null);
    assert.equal(vm.newsSentiment, null);
  } finally {
    await vite.close();
  }
});

test("FullResearchReportModal and PDF generator produce valid institutional report output", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { extractOrchestrationViewModel } = await vite.ssrLoadModule(
      "/src/utils/researchOrchestrationHelpers.js"
    );
    const { default: FullResearchReportModal } = await vite.ssrLoadModule(
      "/src/components/research/FullResearchReportModal.jsx"
    );
    const { buildResearchReportPdfDoc, buildPersistedReportPdfDoc } = await vite.ssrLoadModule(
      "/src/utils/researchReportPdf.js"
    );
    const { buildResearchReportMarkdown } = await vite.ssrLoadModule(
      "/src/utils/researchReportMarkdown.js"
    );
    const authMod = await vite.ssrLoadModule("/src/services/authService.js");

    const vm = extractOrchestrationViewModel({
      ...SAMPLE_PARTIAL_RESPONSE,
      news_and_sentiment: {
        summary: { overall: { positive_count: 5, neutral_count: 11, negative_count: 3 } },
        items: [
          {
            title: "Audit Headline",
            url: "https://example.com/audit-news",
            source: "Example Wire",
            published_at: "2026-12-20T09:00:00Z",
            source_kind: "news",
            sentiment_label: "POSITIVE",
          },
        ],
      },
      technical_forecast: {
        historical_actuals: [
          { date: "2026-12-16", close: 1230.0 },
          { date: "2026-12-17", close: 1240.0 },
          { date: "2026-12-18", close: 1246.0 },
        ],
        forecast_points: [
          { step: 1, date: "2026-12-21", point_estimate: 1247.0, lower_80: 1220, upper_80: 1274, lower_95: 1200, upper_95: 1295 },
          { step: 5, date: "2026-12-25", point_estimate: 1245.98, lower_80: 1192, upper_80: 1303, lower_95: 1149, upper_95: 1351 },
        ],
      },
      data_sources: [
        {
          agent: "fundamental",
          source: "Yahoo Finance",
          freshness_status: "available",
          retrieved_at: "2026-12-20T13:38:15Z",
        },
      ],
    });
    const modalHtml = renderToStaticMarkup(
      React.createElement(FullResearchReportModal, {
        vm,
        analysisPeriod: "1y",
        onClose: () => {},
        onDownloadPdf: () => {},
        onDownloadMarkdown: () => {},
        onPrint: () => {},
      })
    );

    assert.match(modalHtml, /Institutional Equity Research Report/);
    assert.match(modalHtml, /Reliance Industries Limited/);
    assert.match(modalHtml, /Company Overview/);
    assert.match(modalHtml, /Consolidated Supervisor Conclusion/);
    assert.match(modalHtml, /Download Markdown/);
    assert.match(modalHtml, /Download PDF/);
    assert.match(modalHtml, /Print Report/);
    assert.match(modalHtml, /\[Retrieved Factual Data\]/);
    assert.match(modalHtml, /\[Calculated Metrics\]/);
    assert.match(modalHtml, /\[AI-Generated \/ Model Interpretations\]/);
    assert.match(modalHtml, /2026-12-20T13:38:15Z/);

    const md = buildResearchReportMarkdown(vm, "1y");
    assert.match(md, /## 1\. Company Overview/);
    assert.match(md, /## 9\. Supporting Sources & Timestamps/);
    assert.match(md, /\[Retrieved Factual Data\]/);
    assert.match(md, /\[Calculated Metrics\]/);
    assert.match(md, /\[AI-Generated \/ Model Interpretations\]/);
    assert.match(md, /2026-12-20T13:38:15Z/);
    assert.match(md, /Not Available/);

    const doc = buildResearchReportPdfDoc(vm, "1y");
    const pdfStr = doc.output();
    assert.ok(pdfStr.startsWith("%PDF-"), "Expected valid PDF header");
    assert.ok(pdfStr.length > 3000, "Expected rich multi-section institutional PDF output");
    assert.match(pdfStr, /Page 1 of /);
    assert.match(pdfStr, /1\. Executive Summary/);
    assert.match(pdfStr, /2\. Fundamental Analysis/);
    assert.match(pdfStr, /3\. Technical Analysis/);
    assert.match(pdfStr, /5\. Risk Analysis/);
    assert.match(pdfStr, /6\. Forecast Analysis/);
    assert.match(pdfStr, /example\.com\/audit-news/);

    const savedDoc = buildPersistedReportPdfDoc(
      {
        task_id: "f13fcb42-f3ba-46f2-9448-f27687018796",
        summary: "Saved summary",
        report_content: md,
        limitations: "Sample limitation",
        created_at: "2026-12-20T13:40:00Z",
      },
      { company_name: "Reliance Industries Limited", ticker: "RELIANCE.NS", market: "NSE", analysis_period: "1y" }
    );
    assert.ok(savedDoc.output().startsWith("%PDF-"), "Expected valid persisted PDF header");

    // Verify authenticated Markdown download client calls exact backend endpoint
    const getCalls = [];
    const origGet = authMod.default.get;
    authMod.default.get = async (url, config) => {
      getCalls.push({ url, config });
      return {
        data: new Blob(["# report"], { type: "text/markdown" }),
        headers: { "content-disposition": 'attachment; filename="RELIANCE.NS_research_report_f13fcb42.md"' },
      };
    };
    try {
      const dl = await authMod.downloadResearchReportMarkdown("f13fcb42-f3ba-46f2-9448-f27687018796");
      assert.equal(getCalls.length, 1);
      assert.equal(getCalls[0].url, "/research/f13fcb42-f3ba-46f2-9448-f27687018796/report/markdown");
      assert.equal(getCalls[0].config.responseType, "blob");
      assert.equal(dl.filename, "RELIANCE.NS_research_report_f13fcb42.md");
    } finally {
      authMod.default.get = origGet;
    }
  } finally {
    await vite.close();
  }
});

test("DashboardLayout sidebar follows Stockly agent workflow order", async () => {
  const { MemoryRouter } = await import("react-router-dom");
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { default: DashboardLayout } = await vite.ssrLoadModule(
      "/src/components/DashboardLayout.jsx"
    );
    const html = renderToStaticMarkup(
      React.createElement(
        MemoryRouter,
        { initialEntries: ["/dashboard/supervisor"] },
        React.createElement(
          DashboardLayout,
          { user: { full_name: "Nandhini R" }, onLogout: () => {} },
          React.createElement("div", null, "Content")
        )
      )
    );

    const orderedLabels = [
      "Overview",
      "Watchlist",
      "Markets",
      "Research",
      "Supervisor Agent",
      "Fundamental Analysis Agent",
      "Technical Analysis Agent",
      "News &amp; Sentiment Agent",
      "Risk Analysis Agent",
      "Research History",
      "Settings",
    ];
    let lastIdx = -1;
    for (const label of orderedLabels) {
      const idx = html.indexOf(`<span>${label}</span>`);
      assert.ok(idx > lastIdx, `Expected '${label}' after index ${lastIdx}, got ${idx}`);
      lastIdx = idx;
    }
    assert.match(
      html,
      /class="sidebar-link active"[^>]*href="\/dashboard\/supervisor"|href="\/dashboard\/supervisor"[^>]*class="sidebar-link active"/
    );
  } finally {
    await vite.close();
  }
});
