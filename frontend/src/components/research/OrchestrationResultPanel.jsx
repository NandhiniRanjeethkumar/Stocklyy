import { useState } from "react";
import {
  ChevronRight,
  Download,
  FileCode2,
  FileText,
  Landmark,
  LineChart,
  Newspaper,
  Printer,
  ShieldAlert,
  TrendingUp,
  X,
} from "lucide-react";
import { downloadResearchReportMarkdown } from "../../services/authService";
import { extractOrchestrationViewModel } from "../../utils/researchOrchestrationHelpers";
import {
  downloadResearchReportMarkdownFile,
  triggerBlobDownload,
} from "../../utils/researchReportMarkdown";
import { downloadResearchReportPdf } from "../../utils/researchReportPdf";
import FullResearchReportModal from "./FullResearchReportModal";

const NOT_AVAILABLE_LABEL = "Not Available";

function renderMaybeValue(value) {
  if (
    value === null ||
    value === undefined ||
    value === "" ||
    value === NOT_AVAILABLE_LABEL
  ) {
    return <span className="sup-not-available">{NOT_AVAILABLE_LABEL}</span>;
  }
  return value;
}

function fmtNum(val, suffix = "", decimals = 2) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return NOT_AVAILABLE_LABEL;
  }
  return `${Number(val).toFixed(decimals)}${suffix}`;
}

function fmtMoney(val, currency = null) {
  if (val === null || val === undefined || val === "" || Number.isNaN(Number(val))) {
    return NOT_AVAILABLE_LABEL;
  }
  const prefix = currency === "USD" ? "$" : currency === "INR" ? "₹" : "";
  return `${prefix}${Number(val).toLocaleString(currency === "USD" ? "en-US" : "en-IN", {
    maximumFractionDigits: 2,
  })}`;
}

function fmtDate(iso) {
  if (!iso) return "Date not provided";
  try {
    return new Date(iso).toLocaleString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  } catch {
    return String(iso);
  }
}

function getDaTone(level) {
  if (level === "ALIGNED_NO_MAJOR_CONFLICT") return "positive";
  if (level === "SIGNIFICANT_CONFLICT" || level === "HIGH") return "negative";
  if (level === "MODERATE_CONFLICT" || level === "MEDIUM") return "warning";
  return "neutral";
}

function AgentCard({
  agentKey,
  testId,
  icon,
  title,
  statusObj,
  availability,
  headline,
  metrics = [],
  unavailableText,
  selected,
  onSelect,
}) {
  const status = statusObj?.status || "UNAVAILABLE";
  const tone = statusObj?.tone || "neutral";
  const isAvailable = status === "SUCCESS";

  return (
    <button
      type="button"
      className={`sup-card sup-card-pos-${agentKey} ${selected ? "selected" : ""}`}
      data-testid={testId}
      aria-pressed={selected}
      onClick={() => onSelect(agentKey)}
    >
      <div className="sup-card-top">
        <div className="sup-card-title">
          <span className="sup-card-icon">{icon}</span>
          <h3>{title}</h3>
        </div>
        <span className={`sup-pill ${tone}`}>{status}</span>
      </div>

      {isAvailable ? (
        <>
          <div className="sup-card-headline">{renderMaybeValue(headline)}</div>
          <div className="sup-card-metrics">
            {metrics.map(([label, value]) => (
              <div key={label} className="sup-card-metric">
                <span>{label}</span>
                <strong>{renderMaybeValue(value)}</strong>
              </div>
            ))}
          </div>
          {availability?.status === "Partially Available" && (
            <div className="sup-card-avail-note">
              <span className="sup-avail-pill partial">Partially Available</span>
              <span>{availability.missingMetrics.length} required field(s) missing</span>
            </div>
          )}
        </>
      ) : (
        <div className="sup-card-unavail">
          <span className="sup-avail-pill unavailable" style={{ marginBottom: "6px" }}>
            Not Available
          </span>
          <div>
            {unavailableText ||
              statusObj?.error ||
              "Agent output was not returned for this run. Reason not provided."}
          </div>
        </div>
      )}

      <div className="sup-card-hint">
        <span>{selected ? "Selected · click to collapse" : "Click to explore"}</span>
        <ChevronRight size={13} aria-hidden="true" />
      </div>
    </button>
  );
}

function DetailKvGrid({ items }) {
  return (
    <div className="sup-detail-kv-grid">
      {items.map(([label, value]) => (
        <div key={label} className="sup-detail-kv">
          <span>{label}</span>
          <strong>{renderMaybeValue(value)}</strong>
        </div>
      ))}
    </div>
  );
}

function DataAvailabilitySection({ availability, statusObj }) {
  if (!availability) return null;

  return (
    <div className="sup-avail-box" data-testid="agent-data-availability">
      <div className="sup-avail-head">
        <h4>Data Availability &amp; Model Status</h4>
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
          <span className={`sup-pill ${statusObj?.tone || "neutral"}`}>
            Execution: {statusObj?.status || "UNAVAILABLE"}
          </span>
          <span className={`sup-avail-pill ${availability.tone}`}>
            Completeness: {availability.status}
          </span>
          {availability.modelAvailability && (
            <span className={`sup-avail-pill ${availability.modelAvailability.tone}`}>
              Model: {availability.modelAvailability.label}
            </span>
          )}
        </div>
      </div>

      <div className="sup-avail-grid">
        <div>
          <span className="sup-avail-sublabel">
            Available Metrics ({availability.availableMetrics.length})
          </span>
          {availability.availableMetrics.length > 0 ? (
            <p className="sup-avail-text">
              {availability.availableMetrics.join(", ")}
            </p>
          ) : (
            <p className="sup-avail-text sup-not-available">
              None returned by this agent.
            </p>
          )}
        </div>

        <div>
          <span className="sup-avail-sublabel">
            Missing Required Fields ({availability.missingMetrics.length})
          </span>
          {availability.missingMetrics.length > 0 ? (
            <ul className="sup-avail-list">
              {availability.missingMetrics.map((m) => (
                <li key={m.label}>
                  <strong>{m.label}:</strong> {m.reason || "Reason not provided"}
                </li>
              ))}
            </ul>
          ) : (
            <p className="sup-avail-text">All required fields are available.</p>
          )}
        </div>
      </div>

      {availability.optionalMissingMetrics?.length > 0 && (
        <div style={{ marginTop: "8px" }}>
          <span className="sup-avail-sublabel">
            Optional Fields Not Returned ({availability.optionalMissingMetrics.length})
          </span>
          <ul className="sup-avail-list">
            {availability.optionalMissingMetrics.map((m) => (
              <li key={m.label}>
                <strong>{m.label}:</strong> {m.reason || "Reason not provided"}
              </li>
            ))}
          </ul>
        </div>
      )}

      {!availability.agentAvailable && (
        <p className="sup-avail-warn">
          Unavailable Agent Output:{" "}
          {availability.unavailableReason || statusObj?.error || "Reason not provided"}
        </p>
      )}

      {availability.missingSource && (
        <p className="sup-avail-warn">
          Source Information: Not Available (Reason not provided)
        </p>
      )}

      {availability.modelNotGenerated?.length > 0 && (
        <div style={{ marginTop: "8px" }}>
          <span className="sup-avail-sublabel">
            Model Outputs Not Generated
          </span>
          <ul className="sup-avail-list">
            {availability.modelNotGenerated.map((msg, i) => (
              <li key={i}>{msg}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function SelectedAgentDetailPanel({ agentKey, vm, onClose }) {
  const statusObj = vm.agentStatusMap[agentKey];
  const availability = vm.dataAvailability?.[agentKey];
  const currency = vm.company.currency;

  const meta = {
    fundamental: { title: "Fundamental Analysis", icon: <Landmark size={18} aria-hidden="true" /> },
    technical: { title: "Technical Analysis", icon: <LineChart size={18} aria-hidden="true" /> },
    news_sentiment: { title: "News & Sentiment", icon: <Newspaper size={18} aria-hidden="true" /> },
    risk_analysis: { title: "Risk Analysis", icon: <ShieldAlert size={18} aria-hidden="true" /> },
    forecast: { title: "Forecast Agent", icon: <TrendingUp size={18} aria-hidden="true" /> },
  }[agentKey];

  if (!meta) return null;

  const status = statusObj?.status || "UNAVAILABLE";
  const tone = statusObj?.tone || "neutral";

  const renderBody = () => {
    if (status !== "SUCCESS") {
      return (
        <div className="sup-card-unavail" style={{ padding: "14px 16px" }}>
          <strong>{meta.title} is {status.toLowerCase()}.</strong>{" "}
          {statusObj?.errorCode ? `[${statusObj.errorCode}] ` : ""}
          {statusObj?.error ||
            "No usable output was returned by this agent. Reason not provided."}
        </div>
      );
    }

    if (agentKey === "fundamental" && vm.fundamental) {
      const f = vm.fundamental;
      return (
        <>
          <DetailKvGrid
            items={[
              ["Sector / Industry", [f.sector, f.industry].filter(Boolean).join(" · ") || NOT_AVAILABLE_LABEL],
              ["Profitability Class", f.profitabilityClassification || NOT_AVAILABLE_LABEL],
              ["Market Price", fmtMoney(f.marketPrice, f.currency || currency)],
              ["Revenue Growth (YoY)", fmtNum(f.revenueGrowthYoyPct, "%")],
              ["Net Margin", fmtNum(f.netMarginPct, "%")],
              ["Gross Margin", fmtNum(f.grossMarginPct, "%")],
              ["Operating Margin", fmtNum(f.operatingMarginPct, "%")],
              ["ROE", fmtNum(f.roePct, "%")],
              ["ROA", fmtNum(f.roaPct, "%")],
              ["Debt / Equity", fmtNum(f.debtToEquity)],
              ["Current Ratio", fmtNum(f.currentRatio)],
              ["Interest Coverage", fmtNum(f.interestCoverage)],
              ["P/E Ratio", fmtNum(f.peRatio)],
              ["P/B Ratio", fmtNum(f.pbRatio)],
              ["Data Quality", f.dataQualityStatus || NOT_AVAILABLE_LABEL],
            ]}
          />
          {f.missingInformation?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Provider Notes &amp; Warnings</h4>
              <ul>
                {f.missingInformation.map((w, i) => (
                  <li key={i}>{String(w)}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      );
    }

    if (agentKey === "technical" && vm.technical) {
      const t = vm.technical;
      return (
        <>
          <DetailKvGrid
            items={[
              ["Latest Close", fmtMoney(t.latestClose, currency)],
              ["Latest Bar Date", t.latestBarDate || NOT_AVAILABLE_LABEL],
              ["Price Trend", t.trend || NOT_AVAILABLE_LABEL],
              ["Volatility Regime", t.volatilityRegime || NOT_AVAILABLE_LABEL],
              ["RSI (14)", fmtNum(t.rsi14)],
              ["SMA 20", fmtNum(t.sma20)],
              ["SMA 50", fmtNum(t.sma50)],
              ["SMA 200", fmtNum(t.sma200)],
              ["EMA 12", fmtNum(t.ema12)],
              ["EMA 20", fmtNum(t.ema20)],
              ["EMA 26", fmtNum(t.ema26)],
              ["MACD", fmtNum(t.macd)],
              ["MACD Signal", fmtNum(t.macdSignal)],
              ["MACD Histogram", fmtNum(t.macdHistogram)],
              [
                "Momentum",
                typeof t.momentum === "number"
                  ? fmtNum(t.momentum, "%")
                  : t.momentum || NOT_AVAILABLE_LABEL,
              ],
            ]}
          />
          {t.signals?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Technical Signals</h4>
              <ul>
                {t.signals.map((sig, i) => (
                  <li key={i}>
                    {typeof sig === "string"
                      ? sig
                      : `${sig.name || sig.indicator || "Signal"}: ${sig.value || sig.signal || NOT_AVAILABLE_LABEL}`}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {t.warnings?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Data Warnings</h4>
              <ul>
                {t.warnings.map((w, i) => (
                  <li key={i}>{String(w)}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      );
    }

    if (agentKey === "news_sentiment" && vm.newsSentiment) {
      const n = vm.newsSentiment;
      return (
        <>
          <DetailKvGrid
            items={[
              ["Overall Sentiment", n.overallLabel || NOT_AVAILABLE_LABEL],
              ["Mean Score", fmtNum(n.overallScore, "", 4)],
              ["Mean Confidence", fmtNum(n.overallConfidence, "", 4)],
              ["Classified Items", n.classifiedItemsCount ?? NOT_AVAILABLE_LABEL],
              ["News Sentiment", n.newsLabel ? `${n.newsLabel} (${n.newsCount ?? 0})` : NOT_AVAILABLE_LABEL],
              ["Official Filings", n.officialLabel ? `${n.officialLabel} (${n.officialCount ?? 0})` : NOT_AVAILABLE_LABEL],
              ["Duplicates Removed", n.duplicatesRemoved ?? NOT_AVAILABLE_LABEL],
              ["Freshness", n.freshnessStatus || NOT_AVAILABLE_LABEL],
            ]}
          />

          {n.newsItems?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Financial News Headlines</h4>
              <div className="sup-detail-news-grid">
                {n.newsItems.map((it, i) => (
                  <div key={it.id || i} className="sup-detail-news-item">
                    {it.url ? (
                      <a href={it.url} target="_blank" rel="noreferrer">
                        {it.title || it.headline || "Headline"}
                      </a>
                    ) : (
                      <strong>{it.title || it.headline || "Headline"}</strong>
                    )}
                    <div className="sup-detail-news-meta">
                      {it.source || "Source not provided"} · {fmtDate(it.published_at)} ·{" "}
                      Sentiment: {it.sentiment_label || NOT_AVAILABLE_LABEL}
                      {it.confidence !== undefined && it.confidence !== null
                        ? ` (${fmtNum(it.confidence, "", 2)})`
                        : ""}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {n.officialItems?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Corporate Announcements</h4>
              <div className="sup-detail-news-grid">
                {n.officialItems.map((it, i) => (
                  <div key={it.id || i} className="sup-detail-news-item">
                    {it.url ? (
                      <a href={it.url} target="_blank" rel="noreferrer">
                        {it.title || it.headline || "Announcement"}
                      </a>
                    ) : (
                      <strong>{it.title || it.headline || "Announcement"}</strong>
                    )}
                    <div className="sup-detail-news-meta">
                      {it.source || "Exchange filing"} · {fmtDate(it.published_at)} ·{" "}
                      Sentiment: {it.sentiment_label || NOT_AVAILABLE_LABEL}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {n.limitations?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Limitations</h4>
              <ul>
                {n.limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      );
    }

    if (agentKey === "risk_analysis" && vm.riskAnalysis) {
      const r = vm.riskAnalysis;
      return (
        <>
          <DetailKvGrid
            items={[
              ["Overall Risk Level", r.overallRiskLevel || NOT_AVAILABLE_LABEL],
              ["21d Volatility (Ann.)", fmtNum(r.vol21dAnnPct, "%")],
              ["Volatility Method", r.vol21dType || NOT_AVAILABLE_LABEL],
              ["5d 5% VaR", fmtNum(r.var5dPct, "%")],
              ["5d 5% CVaR", fmtNum(r.cvar5dPct, "%")],
              ["Tail Method", r.tailType || NOT_AVAILABLE_LABEL],
              ["52w Drawdown", fmtNum(r.drawdown52wPct, "%")],
              ["Max Drawdown", fmtNum(r.maxDrawdownPct, "%")],
              ["Downside Beta (60d)", fmtNum(r.downsideBeta60d)],
            ]}
          />
          {r.riskFactors?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Downside Risk Factors</h4>
              <ul>
                {r.riskFactors.map((rf, i) => (
                  <li key={i}>
                    {typeof rf === "string"
                      ? rf
                      : `${rf.factor || rf.label || rf.name || "Risk"}: ${rf.description || rf.detail || rf.level || NOT_AVAILABLE_LABEL}`}
                  </li>
                ))}
              </ul>
            </div>
          )}
          {r.limitations?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Model Limitations</h4>
              <ul>
                {r.limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      );
    }

    if (agentKey === "forecast" && vm.forecast) {
      const fc = vm.forecast;
      return (
        <>
          <DetailKvGrid
            items={[
              ["Forecast Horizon", fc.horizon || NOT_AVAILABLE_LABEL],
              ["Projected Price", fmtMoney(fc.forecastEndPrice, currency)],
              ["Expected Return", fmtNum(fc.expectedReturnPct, "%")],
              ["Forecast Direction", fc.direction || NOT_AVAILABLE_LABEL],
              ["Target End Date", fc.forecastEndDate || NOT_AVAILABLE_LABEL],
              ["Model Type", fc.modelKind || NOT_AVAILABLE_LABEL],
              ["Model Name", fc.modelName || NOT_AVAILABLE_LABEL],
              ["Model Version", fc.modelVersion || NOT_AVAILABLE_LABEL],
              [
                "Uncertainty Band",
                fc.lowerBound !== null || fc.upperBound !== null
                  ? `${fmtMoney(fc.lowerBound, currency)} – ${fmtMoney(fc.upperBound, currency)}`
                  : NOT_AVAILABLE_LABEL,
              ],
            ]}
          />
          {fc.fallbackReason && (
            <div className="sup-detail-block">
              <h4>Fallback Notice</h4>
              <p>{fc.fallbackReason}</p>
            </div>
          )}
          {fc.limitations?.length > 0 && (
            <div className="sup-detail-block">
              <h4>Uncertainty &amp; Limitations</h4>
              <ul>
                {fc.limitations.map((lim, i) => (
                  <li key={i}>{lim}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      );
    }

    return null;
  };

  return (
    <section
      className="sup-detail-panel"
      data-testid="selected-agent-detail"
      aria-label={`${meta.title} detailed analysis`}
    >
      <div className="sup-detail-panel-head">
        <div className="sup-detail-panel-title">
          <span className="sup-card-icon">{meta.icon}</span>
          <div>
            <h3>{meta.title} — Detailed Findings</h3>
            <div className="sup-detail-panel-meta">
              Duration:{" "}
              {statusObj?.durationMs !== null && statusObj?.durationMs !== undefined
                ? `${statusObj.durationMs} ms`
                : NOT_AVAILABLE_LABEL}{" "}
              · Retries: {statusObj?.retryCount ?? 0} · Source:{" "}
              {statusObj?.dataSource || NOT_AVAILABLE_LABEL}
            </div>
          </div>
        </div>

        <div className="sup-report-actions">
          {availability && (
            <span className={`sup-avail-pill ${availability.tone}`}>
              {availability.status}
            </span>
          )}
          <span className={`sup-pill ${tone}`}>{status}</span>
          <button
            type="button"
            className="sup-btn-secondary"
            onClick={onClose}
            aria-label={`Close ${meta.title} details`}
          >
            <X size={14} aria-hidden="true" />
            <span>Close</span>
          </button>
        </div>
      </div>

      {renderBody()}

      <DataAvailabilitySection availability={availability} statusObj={statusObj} />
    </section>
  );
}

export default function OrchestrationResultPanel({
  result,
  loading = false,
  error = "",
  analysisPeriod = "",
  onViewHistory,
}) {
  const [selectedAgent, setSelectedAgent] = useState(null);
  const [showFullReport, setShowFullReport] = useState(false);
  const [downloadingMd, setDownloadingMd] = useState(false);
  const [exportError, setExportError] = useState("");

  if (!loading && !error && !result) {
    return null;
  }

  const vm = extractOrchestrationViewModel(result);

  const handleSelectAgent = (key) => {
    setSelectedAgent((prev) => (prev === key ? null : key));
  };

  const handlePrint = () => {
    if (typeof window !== "undefined" && typeof window.print === "function") {
      window.print();
    }
  };

  const handleDownloadPdf = () => {
    setExportError("");
    if (vm) {
      downloadResearchReportPdf(vm, analysisPeriod);
    }
  };

  const handleDownloadMarkdown = async () => {
    if (!vm) return;
    setExportError("");
    if (vm.persistence?.persisted && vm.persistence?.taskId) {
      try {
        setDownloadingMd(true);
        const { blob, filename } = await downloadResearchReportMarkdown(
          vm.persistence.taskId
        );
        triggerBlobDownload(blob, filename);
      } catch (err) {
        const msg =
          err?.response?.status === 401
            ? "Authentication required. Please sign in again to download the saved report."
            : err?.response?.data?.detail ||
              err?.message ||
              "Unable to download Markdown report.";
        setExportError(msg);
      } finally {
        setDownloadingMd(false);
      }
      return;
    }

    // Live / non-persisted orchestration response: export directly from canonical view model
    downloadResearchReportMarkdownFile(vm, analysisPeriod);
  };

  const daLevel =
    vm?.devilsAdvocateRaw?.overall_challenge_level ||
    vm?.devilsAdvocate?.overall_challenge_level ||
    "INSUFFICIENT_DATA";
  const daCompleteness =
    vm?.devilsAdvocateRaw?.data_completeness_status ||
    vm?.devilsAdvocate?.data_completeness_status ||
    NOT_AVAILABLE_LABEL;

  const totalMissingFields = (vm?.missingDataOverview || []).reduce(
    (sum, item) => sum + item.missingMetrics.length,
    0
  );

  return (
    <div data-testid="orchestration-panel" className="sup-results-wrap">
      {loading && (
        <section className="research-panel">
          <div className="cp-loading-state">
            <div className="cp-spinner" />
            <p>
              Running Supervisor Agent across Fundamental, Technical, News &amp;
              Sentiment, Risk, and Forecast agents...
            </p>
          </div>
        </section>
      )}

      {error && (
        <section className="research-panel">
          <p className="research-error">{error}</p>
        </section>
      )}

      {vm && (
        <>
          {/* Compact Top Action Bar */}
          <div className="sup-results-bar sup-no-print">
            <div className="sup-results-identity">
              <strong>
                {vm.company.companyName || vm.company.ticker || "Research Run"}
              </strong>
              {vm.company.ticker && (
                <span className="sup-muted-tag">{vm.company.ticker}</span>
              )}
              {vm.company.market && (
                <span className="sup-muted-tag">{vm.company.market}</span>
              )}
              <span className={`sup-pill ${vm.statusMeta.tone}`}>
                {vm.orchestrationStatus}
              </span>
            </div>

            <div className="sup-report-actions">
              <button
                type="button"
                className="sup-btn-secondary"
                onClick={() => setShowFullReport(true)}
              >
                <FileText size={14} aria-hidden="true" />
                <span>View Full Report</span>
              </button>
              <button
                type="button"
                className="sup-btn-secondary"
                disabled={downloadingMd}
                onClick={handleDownloadMarkdown}
              >
                <FileCode2 size={14} aria-hidden="true" />
                <span>{downloadingMd ? "Downloading..." : "Download Markdown"}</span>
              </button>
              <button
                type="button"
                className="sup-btn-secondary"
                onClick={handleDownloadPdf}
              >
                <Download size={14} aria-hidden="true" />
                <span>Download PDF</span>
              </button>
              <button
                type="button"
                className="sup-btn-secondary"
                onClick={handlePrint}
              >
                <Printer size={14} aria-hidden="true" />
                <span>Print Report</span>
              </button>
            </div>
          </div>

          {exportError && !showFullReport && (
            <div className="sup-partial-banner" role="alert">
              {exportError}
            </div>
          )}

          {vm.orchestrationStatus === "PARTIAL_SUCCESS" && (
            <div className="sup-partial-banner" role="status">
              Partial coverage ({vm.coreSucceeded ?? 0}/{vm.coreTotal ?? 3} core
              agents succeeded). Unavailable agents are clearly marked without
              fabricated values.
            </div>
          )}

          {/* Balanced 3 + 2 Full-Width Interactive Specialist Agent Cards */}
          <section
            className="sup-cards-grid"
            aria-label="Specialist Agent Cards"
          >
            <AgentCard
              agentKey="fundamental"
              testId="agent-fundamental"
              icon={<Landmark size={16} aria-hidden="true" />}
              title="Fundamental Analysis"
              statusObj={vm.agentStatusMap.fundamental}
              availability={vm.dataAvailability?.fundamental}
              headline={vm.fundamental?.profitabilityClassification}
              metrics={[
                ["ROE", fmtNum(vm.fundamental?.roePct, "%")],
                ["Rev Growth", fmtNum(vm.fundamental?.revenueGrowthYoyPct, "%")],
                ["Net Margin", fmtNum(vm.fundamental?.netMarginPct, "%")],
              ]}
              selected={selectedAgent === "fundamental"}
              onSelect={handleSelectAgent}
            />

            <AgentCard
              agentKey="technical"
              testId="agent-technical"
              icon={<LineChart size={16} aria-hidden="true" />}
              title="Technical Analysis"
              statusObj={vm.agentStatusMap.technical}
              availability={vm.dataAvailability?.technical}
              headline={vm.technical?.trend}
              metrics={[
                ["RSI (14)", fmtNum(vm.technical?.rsi14)],
                ["Close", fmtMoney(vm.technical?.latestClose, vm.company.currency)],
                ["Volatility", vm.technical?.volatilityRegime],
              ]}
              selected={selectedAgent === "technical"}
              onSelect={handleSelectAgent}
            />

            <AgentCard
              agentKey="news_sentiment"
              testId="agent-news"
              icon={<Newspaper size={16} aria-hidden="true" />}
              title="News & Sentiment"
              statusObj={vm.agentStatusMap.news_sentiment}
              availability={vm.dataAvailability?.news_sentiment}
              headline={vm.newsSentiment?.overallLabel}
              metrics={[
                ["Score", fmtNum(vm.newsSentiment?.overallScore, "", 4)],
                ["Items", vm.newsSentiment?.classifiedItemsCount],
                ["Confidence", fmtNum(vm.newsSentiment?.overallConfidence, "", 2)],
              ]}
              selected={selectedAgent === "news_sentiment"}
              onSelect={handleSelectAgent}
            />

            <AgentCard
              agentKey="risk_analysis"
              testId="agent-risk"
              icon={<ShieldAlert size={16} aria-hidden="true" />}
              title="Risk Analysis"
              statusObj={vm.agentStatusMap.risk_analysis}
              availability={vm.dataAvailability?.risk_analysis}
              headline={vm.riskAnalysis?.overallRiskLevel}
              metrics={[
                ["21d Vol", fmtNum(vm.riskAnalysis?.vol21dAnnPct, "%")],
                ["5d VaR", fmtNum(vm.riskAnalysis?.var5dPct, "%")],
                ["52w DD", fmtNum(vm.riskAnalysis?.drawdown52wPct, "%")],
              ]}
              selected={selectedAgent === "risk_analysis"}
              onSelect={handleSelectAgent}
            />

            <AgentCard
              agentKey="forecast"
              testId="agent-forecast"
              icon={<TrendingUp size={16} aria-hidden="true" />}
              title="Forecast Agent"
              statusObj={vm.agentStatusMap.forecast}
              availability={vm.dataAvailability?.forecast}
              headline={fmtMoney(vm.forecast?.forecastEndPrice, vm.company.currency)}
              metrics={[
                ["Horizon", vm.forecast?.horizon],
                ["Projected Chg", fmtNum(vm.forecast?.expectedReturnPct, "%")],
                ["Direction", vm.forecast?.direction],
              ]}
              selected={selectedAgent === "forecast"}
              onSelect={handleSelectAgent}
            />
          </section>

          {/* Selected Agent Detailed Panel (below the 3+2 grid) */}
          {selectedAgent && (
            <SelectedAgentDetailPanel
              agentKey={selectedAgent}
              vm={vm}
              onClose={() => setSelectedAgent(null)}
            />
          )}

          {/* Concise Supervisor Intelligence Summary */}
          <section
            className="sup-summary-card"
            data-testid="supervisor-intelligence-summary"
          >
            <div className="sup-summary-head">
              <div>
                <span className="sup-report-eyebrow">Consolidated Synthesis</span>
                <h2>Supervisor Intelligence Summary</h2>
              </div>
              <span className={`sup-pill ${getDaTone(daLevel)}`}>
                Devil&apos;s Advocate: {daLevel}
              </span>
            </div>

            <p className="sup-summary-text">{vm.conciseSummary}</p>

            {(vm.agreements.length > 0 || vm.conflicts.length > 0) && (
              <div className="sup-summary-cols">
                {vm.agreements.length > 0 && (
                  <div className="sup-summary-sub">
                    <strong>Cross-Agent Agreements</strong>
                    <ul>
                      {vm.agreements.slice(0, 3).map((item, idx) => (
                        <li key={idx}>{item}</li>
                      ))}
                    </ul>
                  </div>
                )}

                {vm.conflicts.length > 0 && (
                  <div className="sup-summary-sub conflicts">
                    <strong>Conflicts Flagged</strong>
                    <ul>
                      {vm.conflicts.slice(0, 3).map((ch, idx) => (
                        <li key={ch.rule_id || idx}>
                          {ch.summary || ch.explanation || ch.rule_id}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {/* Collapsible Missing Data & Limitations across agents */}
            {(vm.missingDataOverview?.length > 0 || vm.limitations.length > 0) && (
              <details
                className="sup-summary-missing-details"
                data-testid="summary-missing-data"
              >
                <summary>
                  <span>Missing Data &amp; Limitations</span>
                  <span className="sup-accordion-hint">
                    {totalMissingFields} missing field(s) · {vm.limitations.length}{" "}
                    limitation(s)
                  </span>
                </summary>
                <div className="sup-summary-missing-body">
                  {vm.missingDataOverview?.map((entry) => (
                    <div key={entry.key} className="sup-missing-agent-group">
                      <div className="sup-missing-agent-head">
                        <strong>{entry.label}</strong>
                        <span className={`sup-avail-pill ${entry.tone}`}>
                          {entry.status}
                        </span>
                      </div>
                      {!entry.agentAvailable ? (
                        <p className="sup-avail-text">
                          Agent unavailable: {entry.unavailableReason || "Reason not provided"}
                        </p>
                      ) : (
                        <>
                          {entry.missingMetrics.length > 0 && (
                            <ul className="sup-avail-list">
                              {entry.missingMetrics.map((m) => (
                                <li key={m.label}>
                                  <strong>{m.label}:</strong>{" "}
                                  {m.reason || "Reason not provided"}
                                </li>
                              ))}
                            </ul>
                          )}
                          {entry.modelNotGenerated.length > 0 && (
                            <ul className="sup-avail-list">
                              {entry.modelNotGenerated.map((msg, i) => (
                                <li key={i}>{msg}</li>
                              ))}
                            </ul>
                          )}
                        </>
                      )}
                    </div>
                  ))}

                  {vm.limitations.length > 0 && (
                    <div className="sup-missing-agent-group">
                      <strong>Backend Limitations</strong>
                      <ul className="sup-avail-list">
                        {vm.limitations.map((lim, i) => (
                          <li key={i}>{lim}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </details>
            )}

            <div className="sup-summary-foot">
              <span>
                No Buy, Sell, or Hold recommendation is generated.
                {vm.persistence.persisted ? " · Saved to Research History" : ""}
              </span>
              {onViewHistory && vm.persistence.persisted && (
                <button
                  type="button"
                  className="sup-link-btn"
                  onClick={onViewHistory}
                >
                  Open Saved Report
                </button>
              )}
            </div>
          </section>

          {/* Technical, Source, Limitation & Devil's Advocate Details (Collapsed by default) */}
          <details className="sup-details-accordion sup-no-print">
            <summary>
              <span>Technical Details, Sources &amp; Limitations</span>
              <span className="sup-accordion-hint">
                {vm.limitations.length} limitations · {vm.dataSources.length} sources
              </span>
            </summary>

            <div className="sup-accordion-body">
              <div className="sup-accordion-grid">
                <div>
                  <h4>Execution &amp; Workflow</h4>
                  <p>
                    Engine: {vm.workflowEngine || NOT_AVAILABLE_LABEL} · Stage trace:{" "}
                    {vm.stageHistory.length > 0
                      ? vm.stageHistory.join(" → ")
                      : NOT_AVAILABLE_LABEL}
                  </p>
                  <ul>
                    {vm.agentList.map((a) => (
                      <li key={a.key}>
                        {a.label}: {a.status} (
                        {a.durationMs !== null
                          ? `${a.durationMs} ms`
                          : NOT_AVAILABLE_LABEL}
                        , {a.retryCount} retries)
                      </li>
                    ))}
                  </ul>
                </div>

                <div>
                  <h4>Data Sources</h4>
                  {vm.dataSources.length > 0 ? (
                    <ul>
                      {vm.dataSources.map((src, idx) => (
                        <li key={idx}>
                          {src.agent || "source"}: {src.source || NOT_AVAILABLE_LABEL}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p>No source metadata returned.</p>
                  )}
                </div>

                <div>
                  <h4>Devil&apos;s Advocate Evidence</h4>
                  <p>
                    Status: {daLevel} · Completeness: {daCompleteness} ·
                    Challenges:{" "}
                    {vm.devilsAdvocateRaw?.challenge_count ??
                      vm.devilsAdvocate?.challenge_count ??
                      0}
                  </p>
                  {vm.incompleteNotices.length > 0 && (
                    <ul>
                      {vm.incompleteNotices.map((n, i) => (
                        <li key={i}>{n}</li>
                      ))}
                    </ul>
                  )}
                </div>

                <div>
                  <h4>Limitations &amp; Missing Info</h4>
                  {vm.limitations.length > 0 ? (
                    <ul>
                      {vm.limitations.map((lim, idx) => (
                        <li key={idx}>{lim}</li>
                      ))}
                    </ul>
                  ) : (
                    <p>No additional limitations reported.</p>
                  )}
                </div>
              </div>
            </div>
          </details>

          {showFullReport && (
            <FullResearchReportModal
              vm={vm}
              analysisPeriod={analysisPeriod}
              onClose={() => setShowFullReport(false)}
              onDownloadPdf={handleDownloadPdf}
              onDownloadMarkdown={handleDownloadMarkdown}
              downloadingMarkdown={downloadingMd}
              exportError={exportError}
              onPrint={handlePrint}
            />
          )}
        </>
      )}
    </div>
  );
}
