import { Download, FileCode2, Printer, X } from "lucide-react";
import {
  TAG_CALCULATED,
  TAG_FACTUAL,
  TAG_INTERPRETATION,
} from "../../utils/researchReportMarkdown";

function fmtNum(val, suffix = "", decimals = 2) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return "Not Available";
  }
  return `${Number(val).toFixed(decimals)}${suffix}`;
}

function fmtMoney(val, currency = null) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return "Not Available";
  }
  const prefix = currency === "USD" ? "$" : currency === "INR" ? "₹" : "";
  return `${prefix}${Number(val).toLocaleString(currency === "USD" ? "en-US" : "en-IN", {
    maximumFractionDigits: 2,
  })}`;
}

function fmtDate(iso) {
  if (!iso) return "Not Available";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    });
  } catch {
    return String(iso);
  }
}

export default function FullResearchReportModal({
  vm,
  analysisPeriod = "",
  onClose,
  onDownloadPdf,
  onDownloadMarkdown,
  downloadingMarkdown = false,
  exportError = "",
  onPrint,
}) {
  if (!vm) return null;

  const refItems = [
    ...(vm.newsSentiment?.newsItems || []),
    ...(vm.newsSentiment?.officialItems || []),
  ];

  return (
    <div
      className="sup-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-label="Full Equity Research Report"
      data-testid="full-report-modal"
    >
      <div className="sup-modal-sheet">
        <div className="sup-modal-toolbar sup-no-print">
          <span className="sup-report-eyebrow">
            Institutional Equity Research Report
          </span>
          <div className="sup-report-actions">
            {onDownloadMarkdown && (
              <button
                type="button"
                className="sup-btn-secondary"
                disabled={downloadingMarkdown}
                onClick={onDownloadMarkdown}
              >
                <FileCode2 size={14} aria-hidden="true" />
                <span>{downloadingMarkdown ? "Downloading..." : "Download Markdown"}</span>
              </button>
            )}
            <button
              type="button"
              className="sup-btn-secondary"
              onClick={onDownloadPdf}
            >
              <Download size={14} aria-hidden="true" />
              <span>Download PDF</span>
            </button>
            <button
              type="button"
              className="sup-btn-secondary"
              onClick={onPrint}
            >
              <Printer size={14} aria-hidden="true" />
              <span>Print Report</span>
            </button>
            <button
              type="button"
              className="sup-btn-secondary"
              onClick={onClose}
              aria-label="Close full report"
            >
              <X size={15} aria-hidden="true" />
              <span>Close</span>
            </button>
          </div>
        </div>

        {exportError && (
          <div style={{ padding: "10px 20px", background: "#fef2f2", color: "#b91c1c", fontSize: "12.5px" }}>
            {exportError}
          </div>
        )}

        <article className="sup-modal-doc">
          <header className="sup-doc-header">
            <div>
              <span className="sup-doc-brand">STOCKLY RESEARCH DESK</span>
              <h2>
                {vm.company.companyName || vm.company.ticker || "Equity Report"}
                {vm.company.ticker ? ` (${vm.company.ticker})` : ""}
              </h2>
              <div className="sup-doc-meta">
                {vm.company.market && <span>Market: {vm.company.market}</span>}
                {analysisPeriod && <span>Period: {analysisPeriod}</span>}
                {vm.generatedAtUtc && <span>Date: {fmtDate(vm.generatedAtUtc)}</span>}
                <span>Status: {vm.orchestrationStatus}</span>
              </div>
              <p className="sup-doc-note" style={{ marginTop: "8px" }}>
                <strong>Data Classification:</strong> {TAG_FACTUAL} provider values/links/timestamps ·{" "}
                {TAG_CALCULATED} deterministic ratios/indicators/risk math ·{" "}
                {TAG_INTERPRETATION} model outputs, forecasts &amp; synthesis.
              </p>
            </div>
          </header>

          <section className="sup-doc-section">
            <h3>Company Overview {TAG_FACTUAL}</h3>
            <p>
              <strong>Company:</strong> {vm.company.companyName || "Not Available"} ·{" "}
              <strong>Ticker:</strong> {vm.company.ticker || "Not Available"} ·{" "}
              <strong>Market:</strong> {vm.company.market || "Not Available"} ·{" "}
              <strong>Sector / Industry:</strong> {vm.company.sector || "Not Available"} /{" "}
              {vm.company.industry || "Not Available"} ·{" "}
              <strong>Currency:</strong> {vm.company.currency || "Not Available"}
            </p>
          </section>

          <section className="sup-doc-section">
            <h3>Executive Summary {TAG_INTERPRETATION}</h3>
            <p>{vm.executiveOverview || vm.conciseSummary || "Not Available"}</p>
          </section>

          <section className="sup-doc-section">
            <h3>Specialist Agent Analysis</h3>
            <table className="sup-doc-table">
              <thead>
                <tr>
                  <th>Agent</th>
                  <th>Status</th>
                  <th>Key Findings</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td><strong>Fundamental Analysis</strong></td>
                  <td>{vm.agentStatusMap.fundamental?.status || "UNAVAILABLE"}</td>
                  <td>
                    {vm.fundamental?.available
                      ? `${TAG_INTERPRETATION} ${vm.fundamental.profitabilityClassification || "Not Available"} · ${TAG_CALCULATED} ROE ${fmtNum(vm.fundamental.roePct, "%")} · Net Margin ${fmtNum(vm.fundamental.netMarginPct, "%")} · Rev Growth ${fmtNum(vm.fundamental.revenueGrowthYoyPct, "%")} · D/E ${fmtNum(vm.fundamental.debtToEquity)}`
                      : "Unavailable for this run."}
                  </td>
                </tr>
                <tr>
                  <td><strong>Technical Analysis</strong></td>
                  <td>{vm.agentStatusMap.technical?.status || "UNAVAILABLE"}</td>
                  <td>
                    {vm.technical?.available
                      ? `${TAG_FACTUAL} Close ${fmtMoney(vm.technical.latestClose, vm.company.currency)} (${vm.technical.latestBarDate || "Not Available"}) · ${TAG_CALCULATED} RSI(14) ${fmtNum(vm.technical.rsi14)} · ${TAG_INTERPRETATION} Trend ${vm.technical.trend || "Not Available"} · Vol Regime ${vm.technical.volatilityRegime || "Not Available"}`
                      : "Unavailable for this run."}
                  </td>
                </tr>
                <tr>
                  <td><strong>News &amp; Sentiment</strong></td>
                  <td>{vm.agentStatusMap.news_sentiment?.status || "UNAVAILABLE"}</td>
                  <td>
                    {vm.newsSentiment?.available
                      ? `${TAG_INTERPRETATION} ${vm.newsSentiment.overallLabel || "Not Available"} · Score ${fmtNum(vm.newsSentiment.overallScore, "", 4)} · Confidence ${fmtNum(vm.newsSentiment.overallConfidence, "", 4)} · ${TAG_FACTUAL} ${vm.newsSentiment.classifiedItemsCount ?? "Not Available"} items (${vm.newsSentiment.newsCount ?? 0} news / ${vm.newsSentiment.officialCount ?? 0} filings)`
                      : "Unavailable for this run."}
                  </td>
                </tr>
                <tr>
                  <td><strong>Risk Analysis</strong></td>
                  <td>{vm.agentStatusMap.risk_analysis?.status || "UNAVAILABLE"}</td>
                  <td>
                    {vm.riskAnalysis?.available
                      ? `${TAG_INTERPRETATION} Level ${vm.riskAnalysis.overallRiskLevel || "Not Available"} · ${TAG_CALCULATED} 21d Vol ${fmtNum(vm.riskAnalysis.vol21dAnnPct, "%")} (${vm.riskAnalysis.vol21dType || "Not Available"}) · 5d VaR ${fmtNum(vm.riskAnalysis.var5dPct, "%")} · CVaR ${fmtNum(vm.riskAnalysis.cvar5dPct, "%")} · 52w DD ${fmtNum(vm.riskAnalysis.drawdown52wPct, "%")}`
                      : "Unavailable for this run."}
                  </td>
                </tr>
                <tr>
                  <td><strong>Forecast Agent</strong></td>
                  <td>{vm.agentStatusMap.forecast?.status || "UNAVAILABLE"}</td>
                  <td>
                    {vm.forecast?.available
                      ? `${TAG_INTERPRETATION} ${vm.forecast.horizon || "Not Available"} · Projected ${fmtMoney(vm.forecast.forecastEndPrice, vm.company.currency)} (${fmtNum(vm.forecast.expectedReturnPct, "%")}) · Band ${fmtMoney(vm.forecast.lowerBound, vm.company.currency)}–${fmtMoney(vm.forecast.upperBound, vm.company.currency)} · ${vm.forecast.modelName || vm.forecast.modelKind || "Not Available"}`
                      : "Unavailable for this run."}
                  </td>
                </tr>
              </tbody>
            </table>
          </section>

          <section className="sup-doc-section">
            <h3>Consolidated Supervisor Conclusion {TAG_INTERPRETATION}</h3>
            <p>{vm.conciseSummary || "Not Available"}</p>
            <p className="sup-doc-note">
              No Buy, Sell, or Hold recommendation or synthetic overall score is generated.
            </p>
          </section>

          <section className="sup-doc-section">
            <h3>Cross-Agent Agreements &amp; Conflicts {TAG_INTERPRETATION}</h3>
            <p>
              <strong>Devil&apos;s Advocate Status:</strong>{" "}
              {vm.devilsAdvocateRaw?.overall_challenge_level ||
                vm.devilsAdvocate?.overall_challenge_level ||
                "INSUFFICIENT_DATA"}{" "}
              (Completeness:{" "}
              {vm.devilsAdvocateRaw?.data_completeness_status ||
                vm.devilsAdvocate?.data_completeness_status ||
                "Not Available"}
              )
            </p>
            {vm.agreements.length > 0 && (
              <ul>
                {vm.agreements.map((a, i) => (
                  <li key={i}>{a}</li>
                ))}
              </ul>
            )}
            {vm.conflicts.length > 0 && (
              <ul>
                {vm.conflicts.map((c, i) => (
                  <li key={c.rule_id || i}>
                    <strong>{c.rule_id || "Conflict"} ({c.severity || "Not Available"}):</strong>{" "}
                    {c.explanation || c.summary || c.message || "Not Available"}
                  </li>
                ))}
              </ul>
            )}
            {vm.incompleteNotices.length > 0 && (
              <ul>
                {vm.incompleteNotices.map((n, i) => (
                  <li key={i}>{n}</li>
                ))}
              </ul>
            )}
          </section>

          <section className="sup-doc-section">
            <h3>Supporting Sources, Timestamps &amp; Limitations {TAG_FACTUAL}</h3>
            {vm.dataSources.length > 0 && (
              <div style={{ marginBottom: "10px" }}>
                <strong>Data Sources</strong>
                <ul>
                  {vm.dataSources.map((src, i) => (
                    <li key={i}>
                      {src.agent || "source"}: {src.source || "Not Available"} (Freshness:{" "}
                      {src.freshness_status || "Not Available"}, Retrieved:{" "}
                      {src.retrieved_at || "Not Available"})
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {refItems.length > 0 && (
              <div style={{ marginBottom: "10px" }}>
                <strong>Referenced Article &amp; Filing Links</strong>
                <ul>
                  {refItems.slice(0, 12).map((it, i) => (
                    <li key={it.id || i}>
                      {it.url ? (
                        <a href={it.url} target="_blank" rel="noreferrer" style={{ color: "#2563eb" }}>
                          {it.title || it.headline || "Source Link"}
                        </a>
                      ) : (
                        <span>{it.title || it.headline || "Headline"}</span>
                      )}{" "}
                      — {it.source || "Not Available"} (Published: {fmtDate(it.published_at)})
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {vm.limitations.length > 0 && (
              <div>
                <strong>Missing Data &amp; Limitations</strong>
                <ul>
                  {vm.limitations.map((lim, i) => (
                    <li key={i}>{lim}</li>
                  ))}
                </ul>
              </div>
            )}
            <p className="sup-doc-note">
              {vm.disclaimer ||
                "Informational research synthesis only; not investment advice."}
            </p>
          </section>
        </article>
      </div>
    </div>
  );
}
