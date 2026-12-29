import React, { useEffect, useState, useCallback } from "react";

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

export default function ReportGenerationView({
  supervisorResult,
  ticker = "TCS",
  market = "NSE",
  apiBaseUrl = "http://localhost:8001",
  token = "",
  onGoToSupervisor,
}) {
  const [selectedSections, setSelectedSections] = useState(
    OPTIONAL_REPORT_SECTIONS.map((s) => s.id)
  );
  const [preview, setPreview] = useState(null);
  const [previewLoading, setPreviewLoading] = useState(false);
  const [downloadLoading, setDownloadLoading] = useState(false);
  const [priorReportsCount, setPriorReportsCount] = useState(null);
  const [msg, setMsg] = useState("");
  const [error, setError] = useState("");

  const reportReady = Boolean(supervisorResult?.report_ready);
  const normalizedTicker = (
    supervisorResult?.request?.ticker || ticker || "TCS"
  )
    .trim()
    .toUpperCase();
  const normalizedMarket = (
    supervisorResult?.request?.market || market || "NSE"
  )
    .trim()
    .toUpperCase();

  const fetchPriorReportsCount = useCallback(async () => {
    if (!normalizedTicker) return;
    try {
      const headers = {};
      if (token) headers.Authorization = `Bearer ${token}`;

      const res = await fetch(`${apiBaseUrl}/reports/history`, { headers });
      if (!res.ok) return;

      const rows = await res.json();
      const oneYearAgo = new Date();
      oneYearAgo.setFullYear(oneYearAgo.getFullYear() - 1);

      const matches = (Array.isArray(rows) ? rows : []).filter((r) => {
        const sameTicker = (r.ticker || "").trim().toUpperCase() === normalizedTicker;
        const sameMarket =
          !r.market || r.market.trim().toUpperCase() === normalizedMarket;
        const withinYear = !r.created_at || new Date(r.created_at) >= oneYearAgo;
        return sameTicker && sameMarket && withinYear;
      });

      setPriorReportsCount(matches.length);
    } catch {
      setPriorReportsCount(null);
    }
  }, [apiBaseUrl, token, normalizedTicker, normalizedMarket]);

  useEffect(() => {
    fetchPriorReportsCount();
  }, [fetchPriorReportsCount]);

  function toggleSection(id) {
    setSelectedSections((prev) =>
      prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]
    );
  }

  useEffect(() => {
    if (!reportReady || !supervisorResult) {
      setPreview(null);
      return;
    }

    let cancelled = false;
    async function loadPreview() {
      setPreviewLoading(true);
      setError("");
      try {
        const headers = { "Content-Type": "application/json" };
        if (token) headers.Authorization = `Bearer ${token}`;

        const res = await fetch(`${apiBaseUrl}/orchestrate/report/preview`, {
          method: "POST",
          headers,
          body: JSON.stringify({
            ticker: normalizedTicker,
            market: normalizedMarket,
            supervisor_result: supervisorResult,
            selected_sections: selectedSections,
            prior_reports: supervisorResult?.prior_reports || [],
          }),
        });

        if (!res.ok) return;
        const data = await res.json();
        if (!cancelled) setPreview(data);
      } catch {
        // Preview is optional; PDF download still works directly
      } finally {
        if (!cancelled) setPreviewLoading(false);
      }
    }

    loadPreview();
    return () => {
      cancelled = true;
    };
  }, [
    reportReady,
    supervisorResult,
    normalizedTicker,
    normalizedMarket,
    apiBaseUrl,
    token,
    selectedSections,
  ]);

  async function handleDownloadPdf() {
    if (!reportReady || !supervisorResult) return;
    setDownloadLoading(true);
    setMsg("");
    setError("");
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;

      const res = await fetch(`${apiBaseUrl}/orchestrate/report`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ticker: normalizedTicker,
          market: normalizedMarket,
          supervisor_result: supervisorResult,
          selected_sections: selectedSections,
          prior_reports: supervisorResult?.prior_reports || [],
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Could not generate PDF report.");
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report_${normalizedTicker}_${normalizedMarket}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      setMsg("PDF report downloaded successfully.");
      fetchPriorReportsCount();
    } catch (err) {
      setError(err.message || "Unexpected error generating report.");
    } finally {
      setDownloadLoading(false);
    }
  }

  async function handleDownloadMarkdown() {
    if (!reportReady || !supervisorResult) return;
    setDownloadLoading(true);
    setMsg("");
    setError("");
    try {
      const headers = { "Content-Type": "application/json" };
      if (token) headers.Authorization = `Bearer ${token}`;

      const res = await fetch(`${apiBaseUrl}/orchestrate/report/markdown`, {
        method: "POST",
        headers,
        body: JSON.stringify({
          ticker: normalizedTicker,
          market: normalizedMarket,
          supervisor_result: supervisorResult,
          selected_sections: selectedSections,
          prior_reports: supervisorResult?.prior_reports || [],
        }),
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => ({}));
        throw new Error(errData.detail || "Could not generate Markdown report.");
      }

      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `report_${normalizedTicker}_${normalizedMarket}.md`;
      a.click();
      URL.revokeObjectURL(url);
      setMsg("Markdown report downloaded successfully.");
      fetchPriorReportsCount();
    } catch (err) {
      setError(err.message || "Unexpected error generating Markdown report.");
    } finally {
      setDownloadLoading(false);
    }
  }

  // Empty state if Supervisor hasn't run yet
  if (!supervisorResult) {
    return (
      <section
        className="stockens-card"
        style={{ padding: "2rem", marginBottom: "2rem", borderRadius: "16px", textAlign: "center" }}
      >
        <div style={{ fontSize: "2rem", marginBottom: "0.5rem" }}>📄</div>
        <h3 style={{ margin: "0 0 0.4rem", fontSize: "1.15rem", fontWeight: 800 }}>
          Report Generation Agent
        </h3>
        <p style={{ margin: "0 auto 1.25rem", maxWidth: "460px", fontSize: "0.88rem", opacity: 0.75 }}>
          Reports are synthesized from the Supervisor Agent&apos;s validated outputs. Run the Supervisor Agent first to unlock section toggles, executive preview, and PDF export.
        </p>
        {typeof onGoToSupervisor === "function" && (
          <button
            type="button"
            onClick={onGoToSupervisor}
            style={{
              padding: "0.6rem 1.2rem",
              borderRadius: "10px",
              border: "none",
              background: "linear-gradient(135deg, #4f46e5, #6366f1)",
              color: "#fff",
              fontWeight: 700,
              cursor: "pointer",
            }}
          >
            🎛️ Go to Supervisor Agent
          </button>
        )}
      </section>
    );
  }

  const narrative = preview?.narrative || {};
  const company = preview?.company_overview || {};
  const rows = supervisorResult?.output_table || [];
  const completed = rows.filter((r) => r.status === "completed").length;

  return (
    <section
      className="stockens-card"
      style={{ padding: "1.5rem", marginBottom: "2rem", borderRadius: "16px" }}
    >
      {/* Header */}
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
            <span style={{ fontSize: "1.25rem" }}>📄</span>
            <h3 style={{ margin: 0, fontSize: "1.15rem", fontWeight: 800 }}>
              Report Generation — {normalizedTicker} ({normalizedMarket})
            </h3>
            <span
              style={{
                fontSize: "0.72rem",
                fontWeight: 700,
                padding: "0.2rem 0.55rem",
                borderRadius: "999px",
                background: reportReady ? "#dcfce7" : "#fee2e2",
                color: reportReady ? "#166534" : "#991b1b",
              }}
            >
              {reportReady ? "Ready" : "Incomplete"}
            </span>
          </div>
          <p style={{ margin: "0.3rem 0 0", fontSize: "0.82rem", color: "var(--text-muted, #64748b)" }}>
            Supervisor run: {completed}/{rows.length} agents completed
            {priorReportsCount !== null && (
              <>
                {" · "}
                <span style={{ fontWeight: 600 }}>
                  {priorReportsCount === 0
                    ? `No prior reports for ${normalizedTicker} in the last 1 year`
                    : `${priorReportsCount} prior ${priorReportsCount === 1 ? "report" : "reports"} for ${normalizedTicker} in the last 1 year`}
                </span>
              </>
            )}
          </p>
        </div>

        <div style={{ display: "flex", gap: "0.5rem", flexWrap: "wrap" }}>
          <button
            type="button"
            onClick={handleDownloadPdf}
            disabled={!reportReady || downloadLoading}
            style={{
              padding: "0.55rem 1.05rem",
              borderRadius: "10px",
              border: "none",
              background: "#111827",
              color: "#fff",
              fontWeight: 700,
              fontSize: "0.83rem",
              cursor: !reportReady || downloadLoading ? "not-allowed" : "pointer",
              opacity: !reportReady || downloadLoading ? 0.55 : 1,
            }}
          >
            {downloadLoading ? "Generating…" : "Download PDF"}
          </button>

          <button
            type="button"
            onClick={handleDownloadMarkdown}
            disabled={!reportReady || downloadLoading}
            style={{
              padding: "0.55rem 0.95rem",
              borderRadius: "10px",
              border: "1px solid var(--border-soft)",
              background: "var(--bg-subtle)",
              color: "var(--text-main)",
              fontWeight: 700,
              fontSize: "0.83rem",
              cursor: !reportReady || downloadLoading ? "not-allowed" : "pointer",
              opacity: !reportReady || downloadLoading ? 0.55 : 1,
            }}
          >
            Download .md
          </button>
        </div>
      </div>

      {msg && (
        <div
          style={{
            padding: "0.7rem 0.95rem",
            borderRadius: "10px",
            background: "#dcfce7",
            color: "#166534",
            fontSize: "0.84rem",
            marginBottom: "1rem",
          }}
        >
          {msg}
        </div>
      )}
      {error && (
        <div
          style={{
            padding: "0.7rem 0.95rem",
            borderRadius: "10px",
            background: "#fef2f2",
            color: "#991b1b",
            fontSize: "0.84rem",
            marginBottom: "1rem",
          }}
        >
          {error}
        </div>
      )}

      {/* Section Toggles */}
      <div
        style={{
          border: "1px solid var(--border-soft)",
          borderRadius: "12px",
          padding: "1rem",
          background: "var(--bg-subtle)",
          marginBottom: "1.25rem",
        }}
      >
        <div style={{ fontWeight: 800, fontSize: "0.85rem", marginBottom: "0.6rem" }}>
          Select Report Sections
        </div>
        <div style={{ display: "flex", flexWrap: "wrap", gap: "0.85rem", fontSize: "0.82rem" }}>
          {OPTIONAL_REPORT_SECTIONS.map((sec) => (
            <label key={sec.id} style={{ cursor: "pointer" }}>
              <input
                type="checkbox"
                checked={selectedSections.includes(sec.id)}
                onChange={() => toggleSection(sec.id)}
              />{" "}
              {sec.label}
            </label>
          ))}
          {LOCKED_REPORT_SECTIONS.map((label) => (
            <label key={label} style={{ opacity: 0.65, cursor: "not-allowed" }}>
              <input type="checkbox" checked disabled /> {label} (Locked)
            </label>
          ))}
        </div>
      </div>

      {/* Live Executive Preview */}
      {previewLoading ? (
        <div style={{ fontSize: "0.85rem", opacity: 0.7 }}>Loading report preview…</div>
      ) : preview ? (
        <div style={{ display: "flex", flexDirection: "column", gap: "1rem" }}>
          <div
            style={{
              border: "1px solid var(--border-soft)",
              borderRadius: "12px",
              padding: "1.1rem",
              background: "var(--bg-subtle)",
            }}
          >
            <div style={{ fontWeight: 800, fontSize: "0.92rem", marginBottom: "0.4rem" }}>
              Executive Summary & GB Synthesis
            </div>
            <p style={{ margin: "0 0 0.5rem", fontSize: "0.86rem", lineHeight: 1.55 }}>
              {narrative.executive_summary}
            </p>
            <p style={{ margin: 0, fontSize: "0.82rem", opacity: 0.8, lineHeight: 1.5 }}>
              {narrative.gb_synthesis}
            </p>
            {narrative.action_notes?.length > 0 && (
              <ul style={{ margin: "0.7rem 0 0", paddingLeft: "1.2rem", fontSize: "0.82rem", lineHeight: 1.5 }}>
                {narrative.action_notes.map((note, idx) => (
                  <li key={idx}>{note}</li>
                ))}
              </ul>
            )}
          </div>

          {company?.name && selectedSections.includes("company_overview") && (
            <div
              style={{
                border: "1px solid var(--border-soft)",
                borderRadius: "12px",
                padding: "1rem",
                background: "var(--bg-subtle)",
                fontSize: "0.84rem",
              }}
            >
              <strong>{company.name}</strong> · {company.sector} · {company.hq}
              <p style={{ margin: "0.35rem 0 0", opacity: 0.85 }}>{company.summary}</p>
            </div>
          )}
        </div>
      ) : null}
    </section>
  );
}