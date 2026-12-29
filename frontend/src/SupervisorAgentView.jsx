import React, { useMemo, useState } from "react";

const ALL_AGENTS = ["technical", "fundamental", "news", "risk"];

const OPTIONAL_REPORT_SECTIONS = [
  { id: "company_overview", label: "Company Overview" },
  { id: "technical", label: "Technical" },
  { id: "fundamental", label: "Fundamental" },
  { id: "news", label: "News" },
  { id: "risk", label: "Risk" },
  { id: "conflicts", label: "Conflicts" },
  { id: "supervisor_gb", label: "Supervisor GB" },
  { id: "execution_audit", label: "Execution & Retry Audit" },
  { id: "raw_payloads", label: "Agent Payload Appendix" },
];

const LOCKED_REPORT_SECTIONS = [
  "Sources & Timestamps",
  "Data Limitations & Uncertainty",
];

const DEFAULT_AGENT_SOURCES = {
  technical: "NSE OHLCV Dataset (Stock_<TICKER>.xlsx) + Indicator Pipeline",
  fundamental: "NSE Financial Statements + Live Statement Backfill",
  news: "Aggregated Equities News & Headline Feed (Timestamped)",
  risk: "Return Distribution, Drawdown & Volatility Engine",
  supervisor_gb: "nse_gb_clf_model.joblib + Supporting Metadata Artifacts",
};

const COMPANY_PROFILES = {
  TCS: {
    name: "Tata Consultancy Services Ltd.",
    sector: "IT Services & Consulting",
    hq: "Mumbai, Maharashtra, India",
    indices: "NIFTY 50, BSE SENSEX",
    summary:
      "Global IT services, consulting, and business solutions provider operating across BFSI, retail, manufacturing, life sciences, and communications.",
  },
  INFY: {
    name: "Infosys Ltd.",
    sector: "IT Services & Digital Transformation",
    hq: "Bengaluru, Karnataka, India",
    indices: "NIFTY 50, BSE SENSEX",
    summary:
      "Next-generation digital services and consulting firm focused on cloud, AI platforms, core modernization, and enterprise operations.",
  },
  RELIANCE: {
    name: "Reliance Industries Ltd.",
    sector: "Energy, Petrochemicals, Retail & Telecom",
    hq: "Mumbai, Maharashtra, India",
    indices: "NIFTY 50, BSE SENSEX",
    summary:
      "Diversified Indian conglomerate spanning O2C, Jio digital services, omnichannel retail, and new energy manufacturing.",
  },
};

function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function resolveAgentSource(agent, payload = {}, ticker = "TCS", market = "NSE") {
  const explicit =
    payload?.source ||
    payload?.data_source ||
    payload?.source_name ||
    payload?.provider ||
    payload?.dataset;
  const stamp = payload?.as_of_date || payload?.timestamp || payload?.fetched_at || "";
  const base =
    explicit ||
    (DEFAULT_AGENT_SOURCES[agent] || "Supervisor Orchestrator Internal Store").replace(
      "<TICKER>",
      ticker
    );
  return stamp ? `${base} (${market}) · as of ${stamp}` : `${base} (${market})`;
}

function formatDetailsCell(details) {
  if (!details || details === "—") return "—";
  if (typeof details === "object") {
    return details.one_liner || JSON.stringify(details);
  }
  const trimmed = String(details).trim();
  if (trimmed.startsWith("{") && trimmed.includes("one_liner")) {
    const match = trimmed.match(/['"]one_liner['"]\s*:\s*['"](.+?)['"](?:,|})/);
    if (match?.[1]) return match[1];
  }
  return trimmed;
}

function summarizePayloadEntries(payload) {
  if (!payload || typeof payload !== "object") return "No structured payload";
  const entries = Object.entries(payload).filter(
    ([k]) => !["raw", "articles", "history"].includes(k)
  );
  if (!entries.length) return "Empty payload";
  return entries
    .slice(0, 8)
    .map(([k, v]) => {
      const rendered =
        typeof v === "object" && v !== null ? JSON.stringify(v).slice(0, 90) : String(v);
      return `${k}: ${rendered}`;
    })
    .join(" | ");
}

function StatusBadge({ status }) {
  const normalized = (status || "pending").toLowerCase();
  const palette =
    normalized === "completed"
      ? { bg: "#dcfce7", fg: "#166534", border: "#86efac" }
      : normalized.includes("cache") || normalized.includes("partial")
      ? { bg: "#fef9c3", fg: "#854d0e", border: "#fde047" }
      : { bg: "#fee2e2", fg: "#991b1b", border: "#fca5a5" };

  return (
    <span
      style={{
        display: "inline-flex",
        alignItems: "center",
        padding: "0.2rem 0.55rem",
        borderRadius: "999px",
        fontSize: "0.75rem",
        fontWeight: 700,
        background: palette.bg,
        color: palette.fg,
        border: `1px solid ${palette.border}`,
        textTransform: "capitalize",
      }}
    >
      {status || "pending"}
    </span>
  );
}

export default function SupervisorAgentView({
  defaultTicker = "TCS",
  defaultMarket = "NSE",
  apiBaseUrl = "http://localhost:8001",
  token = "",
  onOutputsReady,
  onResultReady,
  onOpenReport,
}) {
  const [ticker, setTicker] = useState(defaultTicker);
  const [market, setMarket] = useState(defaultMarket);
  const [selectedAgents, setSelectedAgents] = useState(ALL_AGENTS);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);
  const [inspectedAgent, setInspectedAgent] = useState(null);
  const [copied, setCopied] = useState(false);
  const [tableExpanded, setTableExpanded] = useState(true);
  const [reportLoading, setReportLoading] = useState(false);
  const [reportMsg, setReportMsg] = useState("");
  const [reportSections, setReportSections] = useState(
    OPTIONAL_REPORT_SECTIONS.map((s) => s.id)
  );

  function toggleAgent(agent) {
    setSelectedAgents((prev) => {
      if (prev.includes(agent)) {
        return prev.length > 1 ? prev.filter((a) => a !== agent) : prev;
      }
      return [...prev, agent];
    });
  }

  function toggleReportSection(sectionId) {
    setReportSections((prev) =>
      prev.includes(sectionId) ? prev.filter((s) => s !== sectionId) : [...prev, sectionId]
    );
  }

  async function handleRunSupervisor(e) {
    e.preventDefault();
    if (!ticker.trim()) return;

    setLoading(true);
    setError("");
    setInspectedAgent(null);
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;

      const res = await fetch(`${apiBaseUrl}/orchestrate/run`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ticker: ticker.trim().toUpperCase(),
          market: (market || "NSE").trim().toUpperCase(),
          requested_agents: selectedAgents,
        }),
      });

      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Supervisor orchestration failed");
      }

      setResult(data);
      if (typeof onResultReady === "function") {
        onResultReady(data); // <-- ADD THIS
      }
      if (typeof onOutputsReady === "function" && data.outputs) {
        onOutputsReady(data.outputs);
      }
    } catch (err) {
      setError(err.message || "Unexpected error");
    } finally {
      setLoading(false);
    }
  }

  const tableRows = result?.output_table || [];
  const retries = result?.retry_counts || {};
  const errorsMap = result?.errors || {};
  const conflicts = result?.conflicts || [];
  const reportConflicts = result?.report_conflicts || [];
  const reportReady = Boolean(result?.report_ready);
  const supervisorPrediction = result?.supervisor_prediction || null;
  const planSteps = result?.plan || [];
  const progress = result?.progress || {};
  const validation = result?.validation || {};
  const requestInfo = result?.request || {};
  const outputs = result?.outputs || {};

  const normalizedTicker = (requestInfo.ticker || ticker || "TCS").trim().toUpperCase();
  const normalizedMarket = (requestInfo.market || market || "NSE").trim().toUpperCase();

  const companyOverview = useMemo(() => {
    const backendOverview = result?.company_overview || outputs?.company_overview || null;
    const preset = COMPANY_PROFILES[normalizedTicker] || {};
    return {
      name: backendOverview?.name || preset.name || `${normalizedTicker} Equity Issuer`,
      sector: backendOverview?.sector || preset.sector || "Listed Equity / Multi-Sector",
      hq: backendOverview?.hq || preset.hq || `${normalizedMarket} Listed Jurisdiction`,
      indices: backendOverview?.indices || preset.indices || normalizedMarket,
      summary:
        backendOverview?.summary ||
        preset.summary ||
        `Company profile for ${normalizedTicker} on ${normalizedMarket}. Attach a company-overview agent or fundamentals feed for live filings metadata.`,
      source: resolveAgentSource("company_overview", backendOverview || {}, normalizedTicker, normalizedMarket),
    };
  }, [result, outputs, normalizedTicker, normalizedMarket]);

  const enrichedRows = useMemo(() => {
    return tableRows.map((row) => {
      const payload = outputs[row.agent] || {};
      const val = validation[row.agent] || {};
      const explicitSource =
        row.source && row.source !== "—"
          ? row.source
          : resolveAgentSource(row.agent, payload, normalizedTicker, normalizedMarket);
      const confidence =
        payload?.confidence ??
        val?.confidence ??
        (typeof payload?.score === "number" ? `${payload.score}` : "—");
      const asOf =
        payload?.as_of_date ||
        payload?.timestamp ||
        row.as_of_date ||
        new Date().toISOString().slice(0, 10);
      const missingCount =
        row.missing_keys && row.missing_keys !== "None"
          ? row.missing_keys.split(",").filter(Boolean).length
          : 0;

      return {
        ...row,
        source: explicitSource,
        confidence,
        asOf,
        retryCount: retries[row.agent] ?? 0,
        missingCount,
        keyCount: Object.keys(payload).length,
        digest: summarizePayloadEntries(payload),
      };
    });
  }, [tableRows, outputs, validation, retries, normalizedTicker, normalizedMarket]);

  const kpis = useMemo(() => {
    const total = enrichedRows.length;
    const completed = enrichedRows.filter((r) => r.status === "completed").length;
    const validCount = enrichedRows.filter((r) => r.valid).length;
    const missingTotal = enrichedRows.reduce((acc, r) => acc + r.missingCount, 0);
    const totalRetries = Object.values(retries).reduce((acc, n) => acc + (Number(n) || 0), 0);
    return { total, completed, validCount, missingTotal, totalRetries };
  }, [enrichedRows, retries]);

  function handleExportCsv() {
    if (!enrichedRows.length) return;
    const headers = [
      "agent",
      "status",
      "valid",
      "primary_signal",
      "confidence",
      "asOf",
      "retryCount",
      "keyCount",
      "details",
      "digest",
      "missing_keys",
      "source",
    ];
    const escape = (v) => `"${String(v ?? "").replaceAll('"', '""')}"`;
    const csv = [
      headers.join(","),
      ...enrichedRows.map((row) => headers.map((h) => escape(row[h])).join(",")),
    ].join("\n");

    const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `supervisor_${normalizedTicker}_${normalizedMarket}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  }

  async function handleCopyJson() {
    if (!result) return;
    await navigator.clipboard.writeText(JSON.stringify(result, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  }

  async function handleDownloadReport() {
    if (!result || !reportReady) return;
    setReportLoading(true);
    setReportMsg("");
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;

      const enrichedSupervisorResult = {
        ...result,
        company_overview: companyOverview,
        source_registry: Object.fromEntries(
          Object.entries(outputs).map(([k, v]) => [
            k,
            resolveAgentSource(k, v, normalizedTicker, normalizedMarket),
          ])
        ),
      };

      const res = await fetch(`${apiBaseUrl}/orchestrate/report`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ticker: normalizedTicker,
          market: normalizedMarket,
          supervisor_result: enrichedSupervisorResult,
          selected_sections: reportSections,
          prior_reports: result?.prior_reports || [],
        }),
      });

      if (res.ok) {
        const blob = await res.blob();
        const url = URL.createObjectURL(blob);
        const a = document.createElement("a");
        a.href = url;
        a.download = `report_${normalizedTicker}_${normalizedMarket}.pdf`;
        a.click();
        URL.revokeObjectURL(url);
        setReportMsg("PDF downloaded.");
        return;
      }

      const win = window.open("", "_blank", "width=1020,height=820");
      if (!win) throw new Error("Popup blocked — allow popups to export PDF.");

      const includeOverview = reportSections.includes("company_overview");
      const includeConflicts = reportSections.includes("conflicts");
      const includeGb = reportSections.includes("supervisor_gb");
      const includeAudit = reportSections.includes("execution_audit");
      const includePayloads = reportSections.includes("raw_payloads");

      const allowedAgents = new Set(
        ["technical", "fundamental", "news", "risk"].filter((a) => reportSections.includes(a))
      );
      const filteredRows = enrichedRows.filter((r) => allowedAgents.has(r.agent));

      const rowsHtml = filteredRows
        .map(
          (r) =>
            `<tr>
              <td><b>${escapeHtml(r.agent)}</b></td>
              <td>${escapeHtml(r.status)}</td>
              <td>${r.valid ? "Yes" : "No"}</td>
              <td>${escapeHtml(r.primary_signal)}</td>
              <td>${escapeHtml(r.confidence)}</td>
              <td>${escapeHtml(r.asOf)}</td>
              <td>${escapeHtml(r.retryCount)}</td>
              <td>${escapeHtml(formatDetailsCell(r.details))}</td>
              <td>${escapeHtml(r.digest)}</td>
              <td>${escapeHtml(r.source)}</td>
            </tr>`
        )
        .join("");

      const deepDivesHtml = filteredRows
        .map((r) => {
          const payload = outputs[r.agent] || {};
          const items = Object.entries(payload)
            .map(
              ([k, v]) =>
                `<li><b>${escapeHtml(k)}:</b> <code>${escapeHtml(
                  typeof v === "object" ? JSON.stringify(v) : String(v)
                )}</code></li>`
            )
            .join("");
          return `<div class="card">
            <h4>${escapeHtml(r.agent.toUpperCase())} — Deep Dive</h4>
            <p class="meta">Status: ${escapeHtml(r.status)} | Valid: ${r.valid ? "Yes" : "No"} | Missing Keys: ${escapeHtml(r.missing_keys || "None")} | Source: ${escapeHtml(r.source)}</p>
            <ul>${items || "<li>No keys returned.</li>"}</ul>
          </div>`;
        })
        .join("");

      const conflictsHtml = includeConflicts
        ? `
          <div class="section">
            <h2>Cross-Agent & Historical Report Conflicts</h2>
            ${
              conflicts.length
                ? `<h3>Live Agent Conflicts</h3><ul>${conflicts
                    .map(
                      (c) =>
                        `<li><b>${escapeHtml((c.agents || []).join(" vs "))}</b> (${escapeHtml(
                          c.severity || "info"
                        )}): ${escapeHtml(c.summary)}</li>`
                    )
                    .join("")}</ul>`
                : "<p>No live cross-agent conflicts detected.</p>"
            }
            ${
              reportConflicts.length
                ? `<h3>Historical Report Shifts</h3><ul>${reportConflicts
                    .map(
                      (c) =>
                        `<li><b>${escapeHtml((c.reports || []).join(" vs "))}</b> (${escapeHtml(
                          c.severity || "info"
                        )}): ${escapeHtml(c.summary)}</li>`
                    )
                    .join("")}</ul>`
                : "<p>No prior-report stance/readiness shifts recorded.</p>"
            }
          </div>`
        : "";

      const overviewHtml = includeOverview
        ? `<div class="section">
            <h2>Company Overview</h2>
            <table class="kv">
              <tr><th>Issuer</th><td>${escapeHtml(companyOverview.name)} (${escapeHtml(
                normalizedTicker
              )} / ${escapeHtml(normalizedMarket)})</td></tr>
              <tr><th>Sector</th><td>${escapeHtml(companyOverview.sector)}</td></tr>
              <tr><th>Headquarters</th><td>${escapeHtml(companyOverview.hq)}</td></tr>
              <tr><th>Benchmark Indices</th><td>${escapeHtml(companyOverview.indices)}</td></tr>
              <tr><th>Business Profile</th><td>${escapeHtml(companyOverview.summary)}</td></tr>
              <tr><th>Profile Source</th><td>${escapeHtml(companyOverview.source)}</td></tr>
            </table>
          </div>`
        : "";

      const gbHtml = includeGb
        ? `<div class="section">
            <h2>Supervisor Gradient Boosting Assessment</h2>
            ${
              supervisorPrediction
                ? `<p><b>Prediction:</b> ${escapeHtml(supervisorPrediction.prediction)} | <b>Confidence:</b> ${
                    typeof supervisorPrediction.confidence === "number"
                      ? `${Math.round(supervisorPrediction.confidence * 100)}%`
                      : "N/A"
                  }</p>
                   <pre>${escapeHtml(JSON.stringify(supervisorPrediction, null, 2))}</pre>`
                : "<p>No ML supervisor prediction attached to this run.</p>"
            }
          </div>`
        : "";

      const auditHtml = includeAudit
        ? `<div class="section">
            <h2>Execution Plan, Progress & Retry Audit</h2>
            <p><b>Request Scope:</b> ${escapeHtml((requestInfo.requested_agents || []).join(", "))}</p>
            <p><b>Progress Summary:</b> ${escapeHtml(progress._summary || "Tracked")}</p>
            <ol>${planSteps.map((s) => `<li>${escapeHtml(s)}</li>`).join("") || "<li>No plan steps.</li>"}</ol>
            <p><b>Retry Counts:</b> <code>${escapeHtml(JSON.stringify(retries))}</code></p>
            <p><b>Errors Map:</b> <code>${escapeHtml(JSON.stringify(errorsMap))}</code></p>
          </div>`
        : "";

      const payloadsHtml = includePayloads
        ? `<div class="section page-break">
            <h2>Appendix: Structured Agent Payloads & Validation</h2>
            ${deepDivesHtml}
            <h3>Validation Matrix</h3>
            <pre>${escapeHtml(JSON.stringify(validation, null, 2))}</pre>
          </div>`
        : "";

      const sourcesHtml = [
        ...Object.entries(outputs).map(([k, v]) => {
          const src = resolveAgentSource(k, v, normalizedTicker, normalizedMarket);
          return `<li><b>${escapeHtml(k)}:</b> ${escapeHtml(src)}</li>`;
        }),
        ...(includeOverview
          ? [`<li><b>company_overview:</b> ${escapeHtml(companyOverview.source)}</li>`]
          : []),
      ].join("");

      const limitations = [
        ...Object.entries(errorsMap).map(([k, v]) => `Agent error (${k}): ${v}`),
        ...(conflicts.length
          ? [`${conflicts.length} live conflict(s) detected across agents/model.`]
          : []),
        ...(reportConflicts.length
          ? [`${reportConflicts.length} historical conflict(s) detected vs prior reports.`]
          : []),
        "Outputs reflect point-in-time orchestrator state; delayed feeds or static datasets may lag intraday quotes.",
        "Standard market, liquidity, model-drift, and LLM/ML confidence uncertainty applies.",
      ];

      win.document.write(`
        <html><head><title>${escapeHtml(normalizedTicker)} Equity Research Report</title>
        <style>
          body{font-family:system-ui,-apple-system,sans-serif;padding:28px;color:#0f172a;line-height:1.45}
          h1{margin:0 0 6px;font-size:24px}
          h2{margin:0 0 10px;font-size:17px;border-bottom:2px solid #e2e8f0;padding-bottom:4px}
          .kpi-grid{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin:14px 0 20px}
          .kpi{border:1px solid #cbd5e1;border-radius:8px;padding:10px;background:#f8fafc}
          .kpi b{display:block;font-size:18px}
          .section{margin-top:22px}
          .card{border:1px solid #cbd5e1;border-radius:8px;padding:12px;margin-bottom:12px;background:#fff}
          .meta{font-size:12px;color:#475569;margin:4px 0 8px}
          table{width:100%;border-collapse:collapse;margin-top:8px;font-size:11.5px}
          th,td{border:1px solid #cbd5e1;padding:6px 8px;text-align:left;vertical-align:top}
          th{background:#f1f5f9}
          .kv th{width:190px}
          pre{background:#0f172a;color:#e2e8f0;padding:10px;border-radius:8px;font-size:11px;white-space:pre-wrap;word-break:break-word}
          .page-break{page-break-before:always}
        </style>
        </head><body>
          <h1>Comprehensive Equity Research Report — ${escapeHtml(normalizedTicker)} (${escapeHtml(
            normalizedMarket
          )})</h1>
          <p><b>Report Ready:</b> ${reportReady ? "Yes" : "No"} | <b>Included Sections:</b> ${escapeHtml(
            [...reportSections, "sources_and_timestamps", "limitations_and_uncertainty"].join(", ")
          )}</p>

          <div class="kpi-grid">
            <div class="kpi"><span>Agents</span><b>${kpis.total}</b></div>
            <div class="kpi"><span>Completed</span><b>${kpis.completed}/${kpis.total}</b></div>
            <div class="kpi"><span>Schema Valid</span><b>${kpis.validCount}/${kpis.total}</b></div>
            <div class="kpi"><span>Missing Keys</span><b>${kpis.missingTotal}</b></div>
            <div class="kpi"><span>Total Retries</span><b>${kpis.totalRetries}</b></div>
          </div>

          ${overviewHtml}
          ${gbHtml}
          ${conflictsHtml}

          ${
            filteredRows.length
              ? `<div class="section page-break">
                  <h2>Expanded Agent Outputs Matrix</h2>
                  <table>
                    <thead><tr>
                      <th>Agent</th><th>Status</th><th>Valid</th><th>Signal</th><th>Conf.</th><th>As Of</th><th>Retries</th><th>Details</th><th>Digest</th><th>Source</th>
                    </tr></thead>
                    <tbody>${rowsHtml}</tbody>
                  </table>
                </div>`
              : ""
          }

          ${auditHtml}
          ${payloadsHtml}

          <div class="section page-break">
            <h2>Sources & Timestamps (Locked)</h2>
            <p>Generated: ${escapeHtml(new Date().toISOString())} | Retries: <code>${escapeHtml(
              JSON.stringify(retries)
            )}</code></p>
            <ul>${sourcesHtml}</ul>
          </div>

          <div class="section">
            <h2>Data Limitations & Uncertainty (Locked)</h2>
            <ul>${limitations.map((x) => `<li>${escapeHtml(x)}</li>`).join("")}</ul>
          </div>
          <script>window.onload=()=>window.print();</script>
        </body></html>
      `);
      win.document.close();
      setReportMsg("Opened expanded print view (choose Save as PDF).");
    } catch (err) {
      setReportMsg(err.message || "Could not generate report.");
    } finally {
      setReportLoading(false);
    }
  }

  const stages = [
    { id: 1, label: "Understand", done: Boolean(requestInfo.ticker) },
    { id: 2, label: "Plan", done: planSteps.length > 0 },
    { id: 3, label: "Dispatch", done: Object.keys(outputs).length > 0 },
    { id: 4, label: "Track", done: Object.keys(progress).length > 0 },
    { id: 5, label: "Validate", done: enrichedRows.length > 0 },
  ];

  return (
    <section
      className="stockens-card"
      style={{ padding: "1.5rem", marginBottom: "2rem", borderRadius: "16px" }}
    >
      {/* Header + Controls */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "1rem",
          marginBottom: "1.25rem",
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: "0.5rem" }}>
            <span style={{ fontSize: "1.25rem" }}>🎛️</span>
            <h3 style={{ margin: 0, fontSize: "1.15rem", fontWeight: 800 }}>
              Supervisor Agent Desk
            </h3>
            <span
              style={{
                fontSize: "0.72rem",
                fontWeight: 700,
                padding: "0.2rem 0.55rem",
                borderRadius: "999px",
                background: "var(--bg-subtle)",
                border: "1px solid var(--border-soft)",
              }}
            >
              LangGraph
            </span>
          </div>
          <p style={{ margin: "0.25rem 0 0", fontSize: "0.84rem", opacity: 0.75 }}>
            Orchestrates agent dispatch, tracks execution state, attaches explicit sources, and exports full reports.
          </p>
        </div>

        <form
          onSubmit={handleRunSupervisor}
          style={{ display: "flex", flexWrap: "wrap", gap: "0.5rem", alignItems: "center" }}
        >
          <input
            value={ticker}
            onChange={(e) => setTicker(e.target.value)}
            placeholder="Ticker"
            style={{
              width: "110px",
              padding: "0.55rem 0.75rem",
              borderRadius: "10px",
              border: "1px solid var(--border-soft)",
              background: "var(--bg-subtle)",
              color: "var(--text-main)",
              fontWeight: 600,
            }}
          />
          <select
            value={market}
            onChange={(e) => setMarket(e.target.value)}
            style={{
              padding: "0.55rem 0.75rem",
              borderRadius: "10px",
              border: "1px solid var(--border-soft)",
              background: "var(--bg-subtle)",
              color: "var(--text-main)",
              fontWeight: 600,
            }}
          >
            <option value="NSE">NSE</option>
            <option value="BSE">BSE</option>
            <option value="NASDAQ">NASDAQ</option>
            <option value="NYSE">NYSE</option>
          </select>
          <button
            type="submit"
            disabled={loading}
            style={{
              padding: "0.58rem 1.1rem",
              borderRadius: "10px",
              border: "none",
              background: "linear-gradient(135deg, #4f46e5, #6366f1)",
              color: "#fff",
              fontWeight: 700,
              cursor: loading ? "not-allowed" : "pointer",
              opacity: loading ? 0.7 : 1,
            }}
          >
            {loading ? "Orchestrating…" : "Run Supervisor"}
          </button>
        </form>
      </div>

      {/* Agent Dispatch Chips */}
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          gap: "0.45rem",
          alignItems: "center",
          marginBottom: "1.25rem",
        }}
      >
        <span style={{ fontSize: "0.78rem", fontWeight: 700, opacity: 0.7, marginRight: "0.25rem" }}>
          Dispatch Scope:
        </span>
        {ALL_AGENTS.map((agent) => {
          const active = selectedAgents.includes(agent);
          return (
            <button
              key={agent}
              type="button"
              onClick={() => toggleAgent(agent)}
              style={{
                padding: "0.32rem 0.75rem",
                borderRadius: "999px",
                fontSize: "0.78rem",
                fontWeight: 700,
                textTransform: "capitalize",
                cursor: "pointer",
                border: active ? "1px solid #4f46e5" : "1px solid var(--border-soft)",
                background: active ? "rgba(79, 70, 229, 0.12)" : "var(--bg-subtle)",
                color: active ? "#4f46e5" : "var(--text-main)",
              }}
            >
              {active ? "✓ " : "+ "}
              {agent}
            </button>
          );
        })}
      </div>

      {result && (
        <div
          style={{
            display: "flex",
            flexWrap: "wrap",
            justifyContent: "space-between",
            alignItems: "center",
            gap: "0.75rem",
            padding: "0.85rem 1rem",
            borderRadius: "12px",
            marginBottom: "1rem",
            border: reportReady ? "1px solid #86efac" : "1px solid #fca5a5",
            background: reportReady
              ? "rgba(22, 101, 52, 0.08)"
              : "rgba(153, 27, 27, 0.08)",
          }}
        >
          <div style={{ fontSize: "0.86rem" }}>
            <strong>{reportReady ? "✓ Report Ready" : "✕ Blocked / Incomplete"}</strong>
            {supervisorPrediction?.prediction && (
              <span style={{ marginLeft: "0.75rem", opacity: 0.85 }}>
                GB Opinion: <strong>{supervisorPrediction.prediction}</strong>
                {typeof supervisorPrediction.confidence === "number"
                  ? ` (${Math.round(supervisorPrediction.confidence * 100)}%)`
                  : ""}
              </span>
            )}
            {Object.keys(errorsMap).length > 0 && (
              <div style={{ fontSize: "0.78rem", color: "#991b1b", marginTop: "0.2rem" }}>
                Errors:{" "}
                {Object.entries(errorsMap)
                  .map(([k, v]) => `${k}: ${v}`)
                  .join(" | ")}
              </div>
            )}
          </div>

          <button
            type="button"
            onClick={onOpenReport}
            disabled={!reportReady}
            style={{
              padding: "0.48rem 0.95rem",
              borderRadius: "9px",
              border: "none",
              fontWeight: 700,
              fontSize: "0.82rem",
              cursor: reportReady ? "pointer" : "not-allowed",
              opacity: reportReady ? 1 : 0.55,
              background: "#111827",
              color: "#fff",
            }}
          >
            Open Report Builder →
          </button>
        </div>
      )}

      {/* 5-Stage Graph Rail */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fit, minmax(120px, 1fr))",
          gap: "0.5rem",
          marginBottom: "1.25rem",
        }}
      >
        {stages.map((st) => (
          <div
            key={st.id}
            style={{
              padding: "0.6rem 0.75rem",
              borderRadius: "10px",
              border: st.done ? "1px solid rgba(79, 70, 229, 0.35)" : "1px solid var(--border-soft)",
              background: st.done ? "rgba(79, 70, 229, 0.06)" : "var(--bg-subtle)",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
              fontSize: "0.8rem",
              fontWeight: 700,
            }}
          >
            <span>
              {st.id}. {st.label}
            </span>
            <span style={{ color: st.done ? "#16a34a" : "#94a3b8" }}>
              {st.done ? "●" : "○"}
            </span>
          </div>
        ))}
      </div>

      {error && (
        <div
          style={{
            background: "#fef2f2",
            border: "1px solid #fecaca",
            color: "#991b1b",
            padding: "0.8rem 1rem",
            borderRadius: "10px",
            fontSize: "0.85rem",
            marginBottom: "1rem",
          }}
        >
          {error}
        </div>
      )}

      {result && (
        <>
          {/* Company Overview Card (Optional in Report) */}
          <div
            style={{
              border: "1px solid var(--border-soft)",
              borderRadius: "12px",
              padding: "1rem",
              background: "var(--bg-subtle)",
              marginBottom: "1.25rem",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                gap: "0.5rem",
                marginBottom: "0.35rem",
              }}
            >
              <strong style={{ fontSize: "0.92rem" }}>
                Company Overview — {companyOverview.name} ({normalizedTicker} / {normalizedMarket})
              </strong>
              <span style={{ fontSize: "0.75rem", opacity: 0.75 }}>
                {companyOverview.sector} · {companyOverview.indices}
              </span>
            </div>
            <div style={{ fontSize: "0.82rem", opacity: 0.9, lineHeight: 1.5 }}>
              {companyOverview.summary}
            </div>
            <div style={{ fontSize: "0.74rem", opacity: 0.7, marginTop: "0.4rem" }}>
              HQ: {companyOverview.hq} · Source: {companyOverview.source}
            </div>
          </div>

          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(260px, 1fr))",
              gap: "0.85rem",
              marginBottom: "1.25rem",
            }}
          >
            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.4rem" }}>
                Report Readiness & Retries
              </div>
              <div style={{ fontSize: "0.84rem", fontWeight: 700, marginBottom: "0.4rem" }}>
                {reportReady ? "✓ Ready for Report" : "✕ Blocked / Incomplete"}
              </div>
              {Object.keys(retries).length === 0 ? (
                <div style={{ fontSize: "0.78rem", opacity: 0.75 }}>No retries needed.</div>
              ) : (
                Object.entries(retries).map(([ag, count]) => (
                  <div key={ag} style={{ fontSize: "0.78rem" }}>
                    {ag}: {count} retry{count === 1 ? "" : "ies"}
                    {errorsMap[ag] ? ` — ${errorsMap[ag]}` : ""}
                  </div>
                ))
              )}
            </div>

            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.4rem" }}>
                Conflicting Reports
              </div>
              {reportConflicts.length === 0 && conflicts.length === 0 ? (
                <div style={{ fontSize: "0.78rem", opacity: 0.75 }}>
                  No conflicting reports detected.
                </div>
              ) : (
                <>
                  {conflicts.map((c, idx) => (
                    <div key={`live-${idx}`} style={{ fontSize: "0.78rem", marginBottom: "0.3rem" }}>
                      <strong>Agent: {(c.agents || []).join(" vs ")}</strong> ({c.severity || "info"}):{" "}
                      {c.summary}
                    </div>
                  ))}
                  {reportConflicts.map((c, idx) => (
                    <div key={`hist-${idx}`} style={{ fontSize: "0.78rem", marginBottom: "0.3rem" }}>
                      <strong>Report: {(c.reports || []).join(" vs ")}</strong> ({c.severity || "info"}):{" "}
                      {c.summary}
                    </div>
                  ))}
                </>
              )}
            </div>
          </div>

          {/* KPI Strip */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(150px, 1fr))",
              gap: "0.75rem",
              marginBottom: "1.25rem",
            }}
          >
            {[
              { label: "Agents Dispatched", value: kpis.total },
              { label: "Completed", value: `${kpis.completed}/${kpis.total}` },
              { label: "Schema Valid", value: `${kpis.validCount}/${kpis.total}` },
              { label: "Missing Keys", value: kpis.missingTotal },
              { label: "Total Retries", value: kpis.totalRetries },
            ].map((item) => (
              <div
                key={item.label}
                style={{
                  padding: "0.85rem 1rem",
                  borderRadius: "12px",
                  border: "1px solid var(--border-soft)",
                  background: "var(--bg-subtle)",
                }}
              >
                <div style={{ fontSize: "0.74rem", opacity: 0.7, fontWeight: 600 }}>
                  {item.label}
                </div>
                <div style={{ fontSize: "1.25rem", fontWeight: 800, marginTop: "0.2rem" }}>
                  {item.value}
                </div>
              </div>
            ))}
          </div>

          {/* Tasks 1, 2 & 4 Cards */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "repeat(auto-fit, minmax(240px, 1fr))",
              gap: "0.85rem",
              marginBottom: "1.25rem",
            }}
          >
            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Request Understanding
              </div>
              <div style={{ fontSize: "0.84rem" }}>
                Target: <strong>{normalizedTicker}</strong> · <span>{normalizedMarket}</span>
              </div>
              <div style={{ fontSize: "0.78rem", opacity: 0.75, marginTop: "0.35rem" }}>
                Scope: {(requestInfo.requested_agents || selectedAgents).join(", ") || "—"}
              </div>
            </div>

            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Execution Plan
              </div>
              <ol style={{ margin: 0, paddingLeft: "1.15rem", fontSize: "0.8rem", lineHeight: 1.55 }}>
                {planSteps.map((step) => (
                  <li key={step}>{step}</li>
                ))}
              </ol>
            </div>

            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.86rem", marginBottom: "0.45rem" }}>
                Progress Tracker
              </div>
              <div style={{ fontSize: "0.8rem", fontWeight: 700, marginBottom: "0.4rem" }}>
                {progress._summary || "Tracked"}
              </div>
              <div style={{ display: "flex", flexDirection: "column", gap: "0.3rem" }}>
                {Object.entries(progress)
                  .filter(([k]) => !k.startsWith("_"))
                  .map(([agent, status]) => (
                    <div
                      key={agent}
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        fontSize: "0.8rem",
                      }}
                    >
                      <span style={{ textTransform: "capitalize" }}>{agent}</span>
                      <StatusBadge status={status} />
                    </div>
                  ))}
              </div>
            </div>
          </div>

          {/* Task 5: Expanded Scrollable Outputs Table */}
          <div
            style={{
              border: "1px solid var(--border-soft)",
              borderRadius: "12px",
              overflow: "hidden",
            }}
          >
            <div
              style={{
                display: "flex",
                flexWrap: "wrap",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "0.5rem",
                padding: "0.85rem 1rem",
                background: "var(--bg-subtle)",
                borderBottom: "1px solid var(--border-soft)",
              }}
            >
              <div style={{ fontWeight: 800, fontSize: "0.92rem" }}>
                Outputs Summary (Click a row to inspect payload)
              </div>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "0.45rem" }}>
                <button
                  type="button"
                  onClick={() => setTableExpanded((prev) => !prev)}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: "8px",
                    border: "1px solid var(--border-soft)",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontSize: "0.76rem",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  {tableExpanded ? "Compact Columns" : "Expand Columns"}
                </button>
                <button
                  type="button"
                  onClick={handleCopyJson}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: "8px",
                    border: "1px solid var(--border-soft)",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontSize: "0.76rem",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  {copied ? "Copied JSON" : "Copy JSON"}
                </button>
                <button
                  type="button"
                  onClick={handleExportCsv}
                  style={{
                    padding: "0.35rem 0.7rem",
                    borderRadius: "8px",
                    border: "1px solid var(--border-soft)",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontSize: "0.76rem",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Export CSV
                </button>
              </div>
            </div>

            <div style={{ overflow: "auto", maxHeight: "460px" }}>
              <table style={{ width: "100%", borderCollapse: "collapse", fontSize: "0.82rem" }}>
                <thead>
                  <tr
                    style={{
                      textAlign: "left",
                      borderBottom: "1px solid var(--border-soft)",
                      position: "sticky",
                      top: 0,
                      background: "var(--bg-subtle)",
                      zIndex: 1,
                    }}
                  >
                    {(tableExpanded
                      ? [
                          "Agent",
                          "Status",
                          "Valid",
                          "Primary Signal",
                          "Conf.",
                          "As Of",
                          "Retries",
                          "Details",
                          "Payload Digest",
                          "Missing Keys",
                          "Source",
                        ]
                      : ["Agent", "Status", "Valid", "Primary Signal", "Details", "Source"]
                    ).map((h) => (
                      <th
                        key={h}
                        style={{ padding: "0.7rem 0.85rem", fontWeight: 700, whiteSpace: "nowrap" }}
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {enrichedRows.map((row) => {
                    const isSelected = inspectedAgent === row.agent;
                    return (
                      <tr
                        key={row.agent}
                        onClick={() => setInspectedAgent(isSelected ? null : row.agent)}
                        style={{
                          borderTop: "1px solid var(--border-soft)",
                          cursor: "pointer",
                          background: isSelected ? "rgba(79, 70, 229, 0.08)" : "transparent",
                        }}
                      >
                        <td
                          style={{
                            padding: "0.7rem 0.85rem",
                            fontWeight: 700,
                            textTransform: "capitalize",
                          }}
                        >
                          {row.agent}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem" }}>
                          <StatusBadge status={row.status} />
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem", fontWeight: 700 }}>
                          {row.valid ? "✓ Yes" : "✕ No"}
                        </td>
                        <td style={{ padding: "0.7rem 0.85rem", fontWeight: 600 }}>
                          {row.primary_signal}
                        </td>
                        {tableExpanded && (
                          <>
                            <td style={{ padding: "0.7rem 0.85rem", whiteSpace: "nowrap" }}>
                              {row.confidence}
                            </td>
                            <td style={{ padding: "0.7rem 0.85rem", whiteSpace: "nowrap" }}>
                              {row.asOf}
                            </td>
                            <td style={{ padding: "0.7rem 0.85rem" }}>{row.retryCount}</td>
                          </>
                        )}
                        <td style={{ padding: "0.7rem 0.85rem", minWidth: "200px" }}>
                          {formatDetailsCell(row.details)}
                        </td>
                        {tableExpanded && (
                          <td
                            style={{
                              padding: "0.7rem 0.85rem",
                              minWidth: "240px",
                              fontSize: "0.76rem",
                              opacity: 0.88,
                            }}
                          >
                            {row.digest}
                          </td>
                        )}
                        {tableExpanded && (
                          <td style={{ padding: "0.7rem 0.85rem" }}>
                            {row.missing_keys || "None"} ({row.keyCount} keys)
                          </td>
                        )}
                        <td
                          style={{
                            padding: "0.7rem 0.85rem",
                            fontSize: "0.77rem",
                            minWidth: "220px",
                            opacity: 0.88,
                          }}
                        >
                          {row.source}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          {/* Payload Inspector Drawer */}
          {inspectedAgent && (
            <div
              style={{
                marginTop: "1rem",
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: "0.5rem",
                }}
              >
                <strong style={{ textTransform: "capitalize" }}>
                  Payload Inspector — {inspectedAgent}
                </strong>
                <button
                  type="button"
                  onClick={() => setInspectedAgent(null)}
                  style={{
                    border: "none",
                    background: "transparent",
                    color: "var(--text-main)",
                    fontWeight: 700,
                    cursor: "pointer",
                  }}
                >
                  Close ✕
                </button>
              </div>
              <div style={{ fontSize: "0.78rem", opacity: 0.8, marginBottom: "0.35rem" }}>
                Source:{" "}
                {resolveAgentSource(
                  inspectedAgent,
                  outputs[inspectedAgent] || {},
                  normalizedTicker,
                  normalizedMarket
                )}
              </div>
              <div style={{ fontSize: "0.78rem", opacity: 0.8, marginBottom: "0.5rem" }}>
                Validation: {JSON.stringify(validation[inspectedAgent] || {})}
              </div>
              <pre
                style={{
                  margin: 0,
                  maxHeight: "320px",
                  overflow: "auto",
                  fontSize: "0.76rem",
                  padding: "0.75rem",
                  borderRadius: "8px",
                  background: "#0f172a",
                  color: "#e2e8f0",
                }}
              >
                {JSON.stringify(outputs[inspectedAgent] || {}, null, 2)}
              </pre>
            </div>
          )}
        </>
      )}
    </section>
  );
}