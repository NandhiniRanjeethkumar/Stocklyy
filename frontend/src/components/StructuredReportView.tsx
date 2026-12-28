import React, { useMemo, useState } from "react";
import {
  extractChartsFromReportAndState,
  ReportVisualCharts,
} from "./ReportVisualCharts";
import type { SupervisorOrchestration } from "../types";

interface StructuredReportViewProps {
  report: string;
  orchestration?: SupervisorOrchestration | null;
  priceRows?: Array<{ date: string; close: number }>;
  mlProbabilities?: { upward: number; mixed: number; downward: number } | null;
  currencySymbol?: string;
}

interface ReportSection {
  heading: string;
  lines: string[];
}

function renderInlineBadgesAndLinks(text: string): React.ReactNode {
  // Split inline markdown links [label](https://...) and epistemic tags [FACTUAL DATA] / [CALCULATED METRICS] / [AI-GENERATED INTERPRETATION]
  const tokenRegex =
    /(\`?\[(?:FACTUAL DATA|CALCULATED METRICS|AI-GENERATED INTERPRETATION)\]\`?|\[[^\]]+\]\(https?:\/\/[^\s)]+\)|\*\*[^*]+\*\*|`[^`]+`)/g;
  const parts = text.split(tokenRegex);

  return parts.map((part, idx) => {
    if (!part) return null;
    const cleanTag = part.replace(/^`|`$/g, "");
    if (cleanTag === "[FACTUAL DATA]") {
      return (
        <span key={idx} className="epistemic-badge factual">
          FACTUAL DATA
        </span>
      );
    }
    if (cleanTag === "[CALCULATED METRICS]") {
      return (
        <span key={idx} className="epistemic-badge calculated">
          CALCULATED METRICS
        </span>
      );
    }
    if (cleanTag === "[AI-GENERATED INTERPRETATION]") {
      return (
        <span key={idx} className="epistemic-badge ai">
          AI INTERPRETATION
        </span>
      );
    }

    const linkMatch = part.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);
    if (linkMatch) {
      return (
        <a
          key={idx}
          href={linkMatch[2]}
          target="_blank"
          rel="noopener noreferrer"
          className="news-source-link"
        >
          {linkMatch[1]} ↗
        </a>
      );
    }

    if (part.startsWith("**") && part.endsWith("**") && part.length > 4) {
      return <strong key={idx}>{part.slice(2, -2)}</strong>;
    }

    if (part.startsWith("`") && part.endsWith("`") && part.length > 2) {
      return (
        <code key={idx} className="report-inline-code">
          {part.slice(1, -1)}
        </code>
      );
    }

    return <React.Fragment key={idx}>{part}</React.Fragment>;
  });
}

export function StructuredReportView({
  report,
  orchestration = null,
  priceRows,
  mlProbabilities = null,
  currencySymbol = "$",
}: StructuredReportViewProps) {
  const [rawMode, setRawMode] = useState(false);

  const chartsData = useMemo(
    () => extractChartsFromReportAndState(report, orchestration, priceRows, mlProbabilities),
    [report, orchestration, priceRows, mlProbabilities]
  );

  const sections = useMemo<ReportSection[]>(() => {
    const out: ReportSection[] = [];
    let current: ReportSection = { heading: "Report Summary", lines: [] };
    for (const rawLine of report.split(/\r?\n/)) {
      const trimmed = rawLine.trim();
      if (trimmed.startsWith("## ")) {
        if (current.lines.length > 0 || out.length > 0) {
          out.push(current);
        }
        current = { heading: trimmed.slice(3).trim(), lines: [] };
      } else {
        current.lines.push(rawLine);
      }
    }
    if (current.lines.length > 0 || out.length === 0) {
      out.push(current);
    }
    return out;
  }, [report]);

  return (
    <div className="structured-report-shell">
      <div className="structured-report-toolbar">
        <div className="epistemic-legend-pills">
          <span className="epistemic-badge factual">FACTUAL DATA</span>
          <span className="epistemic-badge calculated">CALCULATED METRICS</span>
          <span className="epistemic-badge ai">AI INTERPRETATION</span>
        </div>

        <div className="report-mode-toggle">
          <button
            type="button"
            className={`trends-subtab-btn ${!rawMode ? "active" : ""}`}
            onClick={() => setRawMode(false)}
          >
            Structured View
          </button>
          <button
            type="button"
            className={`trends-subtab-btn ${rawMode ? "active" : ""}`}
            onClick={() => setRawMode(true)}
          >
            Raw Markdown
          </button>
        </div>
      </div>

      {rawMode ? (
        <pre className="research-report-pre">{report}</pre>
      ) : (
        <div className="structured-sections-list">
          <ReportVisualCharts data={chartsData} currencySymbol={currencySymbol} />
          {sections.map((sec, sIdx) => (
            <div key={sIdx} className="structured-section-card">
              <h4 className="structured-section-heading">{sec.heading}</h4>
              <div className="structured-section-body">
                {sec.lines.map((line, lIdx) => {
                  const t = line.trim();
                  if (!t || t === "---") return null;
                  if (t.startsWith("# ")) {
                    return (
                      <h3 key={lIdx} className="structured-doc-title">
                        {renderInlineBadgesAndLinks(t.slice(2))}
                      </h3>
                    );
                  }
                  if (t.startsWith("### ")) {
                    return (
                      <h5 key={lIdx} className="structured-subheading">
                        {renderInlineBadgesAndLinks(t.slice(4))}
                      </h5>
                    );
                  }
                  if (t.startsWith("> ")) {
                    return (
                      <blockquote key={lIdx} className="structured-quote">
                        {renderInlineBadgesAndLinks(t.slice(2))}
                      </blockquote>
                    );
                  }
                  if (t.startsWith("*** ")) {
                    return (
                      <div key={lIdx} className="structured-stale-alert">
                        {t}
                      </div>
                    );
                  }
                  if (t.startsWith("- ") || t.startsWith("! ")) {
                    const isWarn = t.startsWith("! ");
                    return (
                      <div key={lIdx} className={`structured-bullet ${isWarn ? "warn" : ""}`}>
                        <span className="bullet-dot">{isWarn ? "!" : "•"}</span>
                        <span>{renderInlineBadgesAndLinks(t.slice(2))}</span>
                      </div>
                    );
                  }
                  return (
                    <p key={lIdx} className="structured-paragraph">
                      {renderInlineBadgesAndLinks(t)}
                    </p>
                  );
                })}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
