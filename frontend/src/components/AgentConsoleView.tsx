import React, { useEffect, useState } from "react";
import { IconAlertTriangle, IconCheck, IconChevronDown, IconCpu, IconDownload, IconRefresh, IconSearch, IconShield } from "./Icons";
import { InteractiveChart } from "./InteractiveChart";
import { StructuredReportView } from "./StructuredReportView";
import { marketApi, researchApi } from "../api";
import {
  extractSingleAgentReportMarkdown,
  safeFileStem,
  triggerBinaryDownload,
  triggerBlobDownload,
  type SpecialistAgentName,
} from "../utils/reportExport";
import type {
  MLTrajectory,
  ResearchChartResponse,
  ResearchTask,
  StockSearchResult,
  TechnicalChartPoint,
} from "../types";

interface AgentConsoleViewProps {
  currentStock: StockSearchResult | null;
  defaultPeriod?: string;
  tasks: ResearchTask[];
  onRefreshTasks: () => void;
  onSelectTask?: (task: ResearchTask) => void;
}

type DemoMode = "live" | "recoverable_price_glitch" | "missing_news_feed";

const QUICK_PROMPTS: Array<{ label: string; prompt: string }> = [
  {
    label: "Reliance Full Checkup (1Y)",
    prompt: "Run comprehensive research and risk analysis for Reliance Industries over 1y",
  },
  {
    label: "Apple Due Diligence",
    prompt: "Conduct full equity due diligence, valuation & risk audit for Apple over 1y",
  },
  {
    label: "TCS Tech & News (6M)",
    prompt: "Analyze technical momentum, earnings news & risks for TCS over 6m",
  },
  {
    label: "NVIDIA Risk Audit",
    prompt: "Run volatility, drawdown, and cross-agent conflict check for NVIDIA over 1y",
  },
];

export function AgentConsoleView({
  currentStock,
  defaultPeriod = "1 year",
  tasks,
  onRefreshTasks,
  onSelectTask,
}: AgentConsoleViewProps) {
  const [submitting, setSubmitting] = useState(false);
  const [promptText, setPromptText] = useState(
    currentStock
      ? `Run comprehensive research and risk analysis for ${currentStock.company_name} (${currentStock.ticker}) over ${defaultPeriod === "6 months" ? "6m" : "1y"}`
      : "Run comprehensive research and risk analysis for Reliance Industries over 1y"
  );
  const [tickerOverride, setTickerOverride] = useState("");
  const [maxRetries, setMaxRetries] = useState<number>(2);
  const [demoMode, setDemoMode] = useState<DemoMode>("live");
  const [saveHistory, setSaveHistory] = useState<boolean>(true);
  const [orchestrateError, setOrchestrateError] = useState<string | null>(null);

  const [selectedTaskId, setSelectedTaskId] = useState<number | null>(tasks[0]?.id ?? null);
  const [ephemeralTask, setEphemeralTask] = useState<ResearchTask | null>(null);
  const [taskDetail, setTaskDetail] = useState<ResearchTask | null>(null);
  const [chartData, setChartData] = useState<ResearchChartResponse | null>(null);
  const [chartPeriod, setChartPeriod] = useState<string | null>(null);
  const [overrideChartRows, setOverrideChartRows] = useState<TechnicalChartPoint[] | null>(null);
  const [overrideTrajectory, setOverrideTrajectory] = useState<MLTrajectory | null>(null);
  const [loadingChart, setLoadingChart] = useState(false);
  const [chartError, setChartError] = useState<string | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [reportAgentScope, setReportAgentScope] = useState<"ALL" | SpecialistAgentName>("ALL");
  const [deckCollapsed, setDeckCollapsed] = useState<boolean>(false);
  const [advancedOpen, setAdvancedOpen] = useState<boolean>(false);
  const [historyExpanded, setHistoryExpanded] = useState<boolean>(false);
  const [orchestrationExpanded, setOrchestrationExpanded] = useState<boolean>(false);

  useEffect(() => {
    setOrchestrationExpanded(false);
  }, [selectedTaskId]);

  // Sync prompt suggestion when user selects a different stock in Stock Research
  useEffect(() => {
    if (currentStock) {
      setPromptText(
        `Run comprehensive research and risk analysis for ${currentStock.company_name} (${currentStock.ticker}) over ${defaultPeriod}`
      );
      setTickerOverride(currentStock.ticker);
    }
  }, [currentStock?.ticker, currentStock?.company_name, defaultPeriod]);

  useEffect(() => {
    if (selectedTaskId == null && !ephemeralTask && tasks.length > 0) {
      setSelectedTaskId(tasks[0].id);
    }
  }, [tasks, selectedTaskId, ephemeralTask]);

  const activeSummary =
    selectedTaskId === 0
      ? ephemeralTask
      : tasks.find((t) => t.id === selectedTaskId) || taskDetail || null;

  useEffect(() => {
    setReportAgentScope("ALL");
    if (selectedTaskId == null || selectedTaskId === 0) {
      if (selectedTaskId === 0 && ephemeralTask) {
        setTaskDetail(ephemeralTask);
      } else {
        setTaskDetail(null);
        setChartData(null);
      }
      return;
    }

    let active = true;
    setLoadingDetail(true);
    setOverrideChartRows(null);
    setOverrideTrajectory(null);
    setChartError(null);

    const fetchDetail = () =>
      researchApi
        .get(selectedTaskId)
        .then((detail) => {
          if (!active) return;
          setTaskDetail(detail);
          setChartPeriod(detail.analysis_period);
          if (detail.status === "completed") {
            return researchApi
              .chart(detail.id)
              .then((c) => {
                if (active) setChartData(c);
              })
              .catch(() => {
                if (active) setChartData(null);
              });
          }
          setChartData(null);
          return undefined;
        })
        .catch(() => {
          if (active) {
            setTaskDetail(null);
            setChartData(null);
          }
        })
        .finally(() => {
          if (active) setLoadingDetail(false);
        });

    fetchDetail();

    const isRunning = activeSummary?.status === "pending" || activeSummary?.status === "processing";
    const interval = isRunning ? setInterval(fetchDetail, 1500) : null;

    return () => {
      active = false;
      if (interval) clearInterval(interval);
    };
  }, [selectedTaskId, activeSummary?.status, ephemeralTask]);

  const handleChartPeriodChange = async (newPeriod: string) => {
    const task = taskDetail && taskDetail.id === selectedTaskId ? taskDetail : activeSummary;
    if (!task) return;
    setChartPeriod(newPeriod);
    setChartError(null);

    if (newPeriod === task.analysis_period && chartData) {
      setOverrideChartRows(null);
      setOverrideTrajectory(null);
      return;
    }

    setLoadingChart(true);
    try {
      const res = await marketApi.getTechnical(task.market, task.ticker, newPeriod);
      setOverrideChartRows(res.rows);
      setOverrideTrajectory(res.analysis?.ml_trajectory || null);
    } catch (err: any) {
      setChartError(err?.message || "Failed to load chart data for the selected period.");
    } finally {
      setLoadingChart(false);
    }
  };

  const handleRunOrchestration = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    const cleaned = promptText.trim();
    if (!cleaned) return;
    setSubmitting(true);
    setOrchestrateError(null);
    try {
      const result = await researchApi.orchestrate({
        prompt: cleaned,
        ticker_override: tickerOverride.trim() || undefined,
        max_retries: maxRetries,
        demo_mode: demoMode,
        save_history: saveHistory,
      });
      if (saveHistory && result.id > 0) {
        setEphemeralTask(null);
        setSelectedTaskId(result.id);
        setTaskDetail(result);
        onRefreshTasks();
      } else {
        setEphemeralTask(result);
        setSelectedTaskId(0);
        setTaskDetail(result);
      }
    } catch (err: any) {
      setOrchestrateError(err?.message || "Failed to launch LangGraph Supervisor orchestration.");
    } finally {
      setSubmitting(false);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "completed":
        return <span className="task-status-pill completed">Completed</span>;
      case "processing":
      case "pending":
        return (
          <span className="task-status-pill processing">
            <span className="spinner-dot" /> Analyzing…
          </span>
        );
      case "failed":
        return <span className="task-status-pill failed">Failed</span>;
      default:
        return <span className="task-status-pill">{status}</span>;
    }
  };

  const displayedTask =
    selectedTaskId === 0
      ? ephemeralTask
      : taskDetail && taskDetail.id === selectedTaskId
      ? taskDetail
      : activeSummary;

  const totalCount = tasks.length;
  const completedCount = tasks.filter((t) => t.status === "completed").length;
  const processingCount = tasks.filter((t) => t.status === "processing" || t.status === "pending").length;
  const failedCount = tasks.filter((t) => t.status === "failed").length;

  return (
    <div className="agent-console-container">
      {/* Summary Strip */}
      <div className="supervisor-kpi-strip">
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Total Reports</span>
          <strong className="kpi-value">{totalCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Completed</span>
          <strong className="kpi-value val-pos">{completedCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">In Progress</span>
          <strong className="kpi-value">{processingCount}</strong>
        </div>
        <div className="supervisor-kpi-card">
          <span className="kpi-label">Needs Review</span>
          <strong className="kpi-value val-neg">{failedCount}</strong>
        </div>
      </div>

      {/* AI Research Assistant Deck */}
      <section
        className={`supervisor-command-deck ${deckCollapsed ? "collapsed" : ""}`}
        aria-label="AI Research Assistant"
      >
        <div className="supervisor-deck-header">
          <div>
            <div className="supervisor-title-group">
              <IconCpu size={18} className="engine-icon" />
              <h2 className="agent-console-title">AI Research Assistant</h2>
              <span className="nav-badge-status">LangGraph Supervisor</span>
            </div>
            {!deckCollapsed && (
              <p className="ai-assistant-subtitle">
                Ask in plain English — the LangGraph Supervisor plans steps, runs specialist agents, and builds your report.
              </p>
            )}
          </div>
          <div className="supervisor-deck-actions">
            <button
              type="button"
              className="btn-collapse-toggle"
              onClick={() => setDeckCollapsed((prev) => !prev)}
              aria-expanded={!deckCollapsed}
              title={deckCollapsed ? "Expand prompt box" : "Minimize prompt box"}
            >
              <span>{deckCollapsed ? "New Research" : "Minimize"}</span>
              <IconChevronDown size={14} className={`export-caret ${!deckCollapsed ? "open" : ""}`} />
            </button>
            <button
              type="button"
              className="btn-refresh-tasks"
              onClick={onRefreshTasks}
              title="Refresh saved reports"
            >
              <IconRefresh size={16} />
            </button>
          </div>
        </div>

        {deckCollapsed ? (
          <div className="supervisor-collapsed-bar">
            <span className="supervisor-collapsed-prompt" title={promptText}>
              <strong>Query:</strong> {promptText}
            </span>
            <button
              type="button"
              className="btn-trigger-research compact"
              disabled={submitting || !promptText.trim()}
              onClick={() => handleRunOrchestration()}
            >
              <IconCpu size={14} />
              <span>{submitting ? "Researching…" : "Run"}</span>
            </button>
          </div>
        ) : (
          <>
            <form className="supervisor-prompt-form" onSubmit={handleRunOrchestration}>
              <div className="supervisor-prompt-row">
                <div className="supervisor-prompt-input-wrap">
                  <IconSearch size={16} className="prompt-search-icon" />
                  <input
                    type="text"
                    className="supervisor-prompt-input"
                    value={promptText}
                    onChange={(e) => setPromptText(e.target.value)}
                    placeholder="Ask for a company analysis, e.g. Full checkup for Apple over 1 year…"
                    aria-label="Research request"
                    maxLength={500}
                  />
                </div>
                <button type="submit" className="btn-trigger-research" disabled={submitting || !promptText.trim()}>
                  <IconCpu size={16} />
                  <span>{submitting ? "Researching…" : "Start Research"}</span>
                </button>
              </div>

              <div className="supervisor-deck-subrow">
                <div className="supervisor-quick-presets">
                  <span className="strip-label">Try an example:</span>
                  {QUICK_PROMPTS.map((qp) => (
                    <button
                      key={qp.label}
                      type="button"
                      className="quick-preset-btn"
                      onClick={() => {
                        setPromptText(qp.prompt);
                        setTickerOverride("");
                      }}
                    >
                      {qp.label}
                    </button>
                  ))}
                </div>

                <button
                  type="button"
                  className="btn-collapse-toggle"
                  onClick={() => setAdvancedOpen((prev) => !prev)}
                  aria-expanded={advancedOpen}
                >
                  <span>Advanced Options</span>
                  <IconChevronDown size={13} className={`export-caret ${advancedOpen ? "open" : ""}`} />
                </button>
              </div>

              {advancedOpen && (
                <div className="supervisor-controls-grid">
                  <label className="supervisor-control-field">
                    <span>Ticker Override (Optional)</span>
                    <input
                      type="text"
                      value={tickerOverride}
                      onChange={(e) => setTickerOverride(e.target.value)}
                      placeholder="Auto-detect (or e.g. AAPL)"
                      maxLength={20}
                    />
                  </label>

                  <label className="supervisor-control-field">
                    <span>Max Retries on Failure</span>
                    <select
                      value={maxRetries}
                      onChange={(e) => setMaxRetries(Number(e.target.value))}
                    >
                      <option value={0}>0 Retries (Fail Fast)</option>
                      <option value={1}>1 Retry</option>
                      <option value={2}>2 Retries (Default)</option>
                      <option value={3}>3 Retries</option>
                    </select>
                  </label>

                  <label className="supervisor-control-field">
                    <span>Simulation / Demo Mode</span>
                    <select
                      value={demoMode}
                      onChange={(e) => setDemoMode(e.target.value as DemoMode)}
                    >
                      <option value="live">Live Data (Normal Mode)</option>
                      <option value="recoverable_price_glitch">Demo: Price Glitch Recovery</option>
                      <option value="missing_news_feed">Demo: Missing News Handling</option>
                    </select>
                  </label>

                  <label className="supervisor-checkbox-field">
                    <input
                      type="checkbox"
                      checked={saveHistory}
                      onChange={(e) => setSaveHistory(e.target.checked)}
                    />
                    <span>Save to Past Reports</span>
                  </label>
                </div>
              )}
            </form>

            {orchestrateError && (
              <div className="report-failed-notice">{orchestrateError}</div>
            )}
          </>
        )}
      </section>

      {/* Spacious Single-Column Past Reports Switcher + Full-Width Report Viewer */}
      <div className="agent-tasks-single-view">
        <div className="past-reports-bar">
          <div className="past-reports-bar-left">
            <span className="past-reports-label">Past Reports ({tasks.length})</span>
            {tasks.length > 0 && (
              <select
                className="past-reports-select"
                value={selectedTaskId ?? ""}
                aria-label="Select a past research report"
                onChange={(e) => {
                  const id = Number(e.target.value);
                  setSelectedTaskId(id);
                  const found = tasks.find((t) => t.id === id);
                  if (found && onSelectTask) onSelectTask(found);
                }}
              >
                {tasks.map((task) => (
                  <option key={task.id} value={task.id}>
                    {task.ticker} ({task.market}) — {task.company_name} · {task.analysis_period} ·{" "}
                    {task.status === "completed" ? "Completed" : task.status}
                  </option>
                ))}
              </select>
            )}
          </div>

          {tasks.length > 0 && (
            <button
              type="button"
              className="btn-collapse-toggle"
              onClick={() => setHistoryExpanded((prev) => !prev)}
              aria-expanded={historyExpanded}
            >
              <span>{historyExpanded ? "Hide Report Cards" : `Browse All (${tasks.length})`}</span>
              <IconChevronDown size={13} className={`export-caret ${historyExpanded ? "open" : ""}`} />
            </button>
          )}
        </div>

        {historyExpanded && tasks.length > 0 && (
          <div className="past-reports-grid">
            {tasks.map((task) => {
              const isSelected = selectedTaskId === task.id;
              return (
                <button
                  type="button"
                  key={task.id}
                  className={`task-row-item ${isSelected ? "selected" : ""}`}
                  onClick={() => {
                    setSelectedTaskId(task.id);
                    setHistoryExpanded(false);
                    if (onSelectTask) onSelectTask(task);
                  }}
                >
                  <div className="task-row-top">
                    <strong className="task-ticker">{task.ticker}</strong>
                    <span className={`task-market-badge market-${task.market.toLowerCase()}`}>
                      {task.market}
                    </span>
                    {getStatusBadge(task.status)}
                  </div>
                  <div className="task-row-name">{task.company_name}</div>
                  <div className="task-row-date">
                    {task.analysis_period} ·{" "}
                    {new Date(task.created_at).toLocaleDateString(undefined, {
                      month: "short",
                      day: "numeric",
                      hour: "2-digit",
                      minute: "2-digit",
                    })}
                  </div>
                </button>
              );
            })}
          </div>
        )}

        {/* Full-Width Report Viewer */}
        <div className="task-report-viewer-panel">
          {displayedTask ? (
            <div>
              <div className="viewer-header">
                <div>
                  <h3 className="viewer-title">
                    {displayedTask.company_name} ({displayedTask.ticker})
                  </h3>
                  <span className="viewer-subtitle">
                    Exchange: {displayedTask.market} · Timeframe: {displayedTask.analysis_period} · Created:{" "}
                    {new Date(displayedTask.created_at).toLocaleString()}
                  </span>
                </div>
                {getStatusBadge(displayedTask.status)}
              </div>

              {displayedTask.status === "failed" && (
                <div className="report-failed-notice">
                  <strong>Analysis Interrupted:</strong> {displayedTask.error || "Unknown error occurred."}
                </div>
              )}

              {(displayedTask.status === "processing" || displayedTask.status === "pending") && (
                <div className="report-processing-state">
                  <div className="processing-spinner" />
                  <h4>AI Agents Preparing Your Research Report</h4>
                  <p>
                    {displayedTask.orchestration?.current_step
                      ? `Working on: ${displayedTask.orchestration.current_step.replace(/_/g, " ")} (${displayedTask.orchestration.progress_pct}% complete)`
                      : "Gathering market data, ratios, news sentiment, and risk metrics…"}
                  </p>
                </div>
              )}

              {displayedTask.orchestration && (() => {
                const orch = displayedTask.orchestration;
                const isCompleted = displayedTask.status === "completed";
                const showDetails = orchestrationExpanded || !isCompleted;
                const completedSteps = orch.plan.filter((s) => s.status === "completed").length;
                const conflictCount = orch.conflicts?.length ?? 0;
                const retryCount = orch.retry_log?.length ?? 0;

                return (
                  <section className="supervisor-orchestration-card" aria-label="Research Progress and Agent Summaries">
                    <div className="supervisor-card-top">
                      <div className="supervisor-title-group">
                        <IconCpu size={16} />
                        <h4 className="supervisor-card-title">
                          Supervisor Execution ({orch.graph_engine})
                        </h4>
                      </div>
                      <div className="supervisor-card-top-right">
                        {isCompleted && (
                          <span className="supervisor-summary-pill">
                            {completedSteps}/{orch.plan.length} Steps
                            {orch.validation?.confidence ? ` · ${orch.validation.confidence} Confidence` : ""}
                            {orch.metrics ? ` · ${orch.metrics.duration_ms.toFixed(0)}ms · $${orch.metrics.estimated_cost_usd.toFixed(2)}` : ""}
                            {conflictCount > 0 ? ` · ${conflictCount} Conflict${conflictCount > 1 ? "s" : ""}` : ""}
                            {retryCount > 0 ? ` · ${retryCount} Retr${retryCount > 1 ? "ies" : "y"}` : ""}
                          </span>
                        )}
                        <div className="supervisor-progress-pill">
                          <span>{orch.progress_pct}% Complete</span>
                        </div>
                        {isCompleted && (
                          <button
                            type="button"
                            className="btn-collapse-toggle"
                            onClick={() => setOrchestrationExpanded((prev) => !prev)}
                            aria-expanded={showDetails}
                          >
                            <span>{showDetails ? "Hide Timeline" : "Timeline & Validation"}</span>
                            <IconChevronDown size={13} className={`export-caret ${showDetails ? "open" : ""}`} />
                          </button>
                        )}
                      </div>
                    </div>

                    <div className="supervisor-progress-track" aria-hidden="true">
                      <div
                        className="supervisor-progress-fill"
                        style={{ width: `${orch.progress_pct}%` }}
                      />
                    </div>

                    {showDetails && (
                      <>
                        {orch.understood_request && (
                          <div className="supervisor-request-box">
                            <div className="supervisor-request-meta">
                              <span className="condition-indicator-tag">
                                Intent: {orch.understood_request.intent.replace(/_/g, " ")}
                              </span>
                              <span className="supervisor-focus-label">
                                Focus: {orch.understood_request.focus_agents.join(" → ")}
                              </span>
                              {orch.max_retries != null && (
                                <span className="supervisor-focus-label">
                                  Retry Limit: {orch.max_retries}
                                </span>
                              )}
                            </div>
                            <p className="supervisor-user-query">
                              {orch.understood_request.user_query}
                            </p>
                          </div>
                        )}

                        {orch.plan.length > 0 && (
                          <div className="supervisor-plan-grid">
                            {orch.plan.map((step) => (
                              <div key={step.step_id} className={`supervisor-step-item status-${step.status}`}>
                                <div className="supervisor-step-head">
                                  <span className="supervisor-step-title">{step.title}</span>
                                  <span className={`supervisor-step-badge status-${step.status}`}>
                                    {step.status.replace(/_/g, " ")}
                                  </span>
                                </div>
                                <div className="supervisor-step-agent">
                                  Assigned: {step.assigned_agent}
                                  {step.attempts && step.attempts > 1 ? ` · Attempts: ${step.attempts}/${step.max_attempts}` : ""}
                                </div>
                                {step.output_summary && (
                                  <div className="supervisor-step-summary">{step.output_summary}</div>
                                )}
                              </div>
                            ))}
                          </div>
                        )}

                        {/* Retry Events Log */}
                        {(orch.retry_log?.length ?? 0) > 0 && (
                          <div className="supervisor-subbox">
                            <h5 className="supervisor-subbox-title">Retry &amp; Recovery Events</h5>
                            <ul className="supervisor-validation-checks">
                              {orch.retry_log!.map((r, idx) => (
                                <li key={idx} className={r.outcome === "recovered" ? "passed" : "failed"}>
                                  {r.outcome === "recovered" ? <IconCheck size={13} /> : <IconAlertTriangle size={13} />}
                                  <span>
                                    <strong>[{r.agent}] Attempt {r.attempt}/{r.max_retries + 1} ({r.outcome.toUpperCase()}):</strong>{" "}
                                    {r.reason}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* Incomplete / Failed Retrieval Handling */}
                        {(orch.incomplete_outputs?.length ?? 0) > 0 && (
                          <div className="supervisor-subbox warn">
                            <h5 className="supervisor-subbox-title">Handled Retrieval Failures &amp; Incomplete Outputs</h5>
                            <ul className="supervisor-validation-checks">
                              {orch.incomplete_outputs!.map((inc, idx) => (
                                <li key={idx} className="failed">
                                  <IconAlertTriangle size={13} />
                                  <span>
                                    <strong>[{inc.agent}] {inc.reason}</strong> — {inc.handled_by}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}

                        {/* Identified Conflicting Findings */}
                        {(orch.conflicts?.length ?? 0) > 0 && (
                          <div className="supervisor-subbox warn">
                            <h5 className="supervisor-subbox-title">Conflicting Findings Identified</h5>
                            <ul className="supervisor-validation-checks">
                              {orch.conflicts!.map((c, idx) => (
                                <li key={idx} className="failed">
                                  <IconAlertTriangle size={13} />
                                  <span>
                                    <strong>[{c.agents.join(" vs ")}] {c.title}:</strong> {c.detail}
                                  </span>
                                </li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </>
                    )}

                    {Object.keys(orch.agent_outputs || {}).length > 0 && (
                      <div className="supervisor-outputs-row">
                        {Object.values(orch.agent_outputs).map((ao) => {
                          const agentKey = ao.agent as SpecialistAgentName;
                          const canDownload =
                            isCompleted &&
                            Boolean(displayedTask.report) &&
                            (agentKey === "Technical" ||
                              agentKey === "Fundamentals" ||
                              agentKey === "Sentiment" ||
                              agentKey === "Risk");
                          return (
                            <div key={ao.agent} className="supervisor-output-chip">
                              <div className="supervisor-output-head">
                                <strong>{ao.agent}</strong>
                                <span className={`supervisor-valid-tag ${ao.validated ? "ok" : "warn"}`}>
                                  {ao.validated ? "Validated ✓" : "Check Flags"}
                                </span>
                              </div>
                              <span className="supervisor-output-label">
                                {ao.label}
                                {ao.score != null ? ` (${ao.score >= 0 ? "+" : ""}${ao.score.toFixed(2)})` : ""}
                              </span>
                              {canDownload && (
                                <div className="agent-card-downloads">
                                  <button
                                    type="button"
                                    className={`btn-mini-download ${reportAgentScope === agentKey ? "active" : ""}`}
                                    onClick={() => setReportAgentScope(agentKey)}
                                    title={`Preview only ${agentKey} Agent report below`}
                                  >
                                    View Only
                                  </button>
                                  {displayedTask.id > 0 ? (
                                    <a
                                      className="btn-mini-download"
                                      href={researchApi.downloadUrl(displayedTask.id, "pdf", agentKey)}
                                      download={`${safeFileStem(displayedTask.ticker)}_${agentKey.toLowerCase()}_agent_report_${displayedTask.id}.pdf`}
                                      title={`Download ${agentKey} Agent PDF`}
                                    >
                                      .PDF
                                    </a>
                                  ) : (
                                    <button
                                      type="button"
                                      className="btn-mini-download"
                                      onClick={async () => {
                                        try {
                                          const md = extractSingleAgentReportMarkdown(
                                            displayedTask.report || "",
                                            agentKey,
                                            displayedTask
                                          );
                                          const filename = `${safeFileStem(displayedTask.ticker)}_${agentKey.toLowerCase()}_agent_report_live.pdf`;
                                          const blob = await researchApi.exportPdfBlob({
                                            title: `${displayedTask.company_name} (${displayedTask.ticker}) - ${agentKey} Agent Report`,
                                            markdown: md,
                                            filename,
                                            charts_data:
                                              ao.score != null ? { agent_scores: { [agentKey]: Number(ao.score) } } : undefined,
                                          });
                                          triggerBinaryDownload(filename, blob);
                                        } catch (err: any) {
                                          alert(err?.message || "Failed to generate agent PDF.");
                                        }
                                      }}
                                    >
                                      .PDF
                                    </button>
                                  )}
                                  <button
                                    type="button"
                                    className="btn-mini-download"
                                    onClick={() => {
                                      const md = extractSingleAgentReportMarkdown(
                                        displayedTask.report || "",
                                        agentKey,
                                        displayedTask
                                      );
                                      triggerBlobDownload(
                                        `${safeFileStem(displayedTask.ticker)}_${agentKey.toLowerCase()}_agent_report_${displayedTask.id || "live"}.md`,
                                        md,
                                        "text/markdown;charset=utf-8"
                                      );
                                    }}
                                    title={`Download ${agentKey} Agent Markdown`}
                                  >
                                    .MD
                                  </button>
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {showDetails && orch.validation && (
                      <div
                        className={`supervisor-validation-box status-${orch.validation.overall_status}`}
                      >
                        <div className="supervisor-validation-head">
                          <div className="supervisor-title-group">
                            <IconShield size={15} />
                            <strong>
                              Validation &amp; Final Trigger:{" "}
                              {orch.validation.overall_status.replace(/_/g, " ").toUpperCase()}
                            </strong>
                          </div>
                          <span>
                            {orch.validation.verdict} (Confidence:{" "}
                            {orch.validation.confidence})
                          </span>
                        </div>
                        {orch.validation.trigger_reason && (
                          <div className="supervisor-trigger-note">
                            {orch.validation.trigger_reason}
                          </div>
                        )}
                        <ul className="supervisor-validation-checks">
                          {orch.validation.checks.map((chk) => (
                            <li key={chk.id} className={chk.passed ? "passed" : "failed"}>
                              {chk.passed ? <IconCheck size={13} /> : <IconAlertTriangle size={13} />}
                              <span>
                                <strong>{chk.label}:</strong> {chk.detail}
                              </span>
                            </li>
                          ))}
                        </ul>
                      </div>
                    )}
                  </section>
                );
              })()}

              {displayedTask.status === "completed" && (
                <div className="report-completed-content">
                  {loadingDetail && !displayedTask.report ? (
                    <p className="loading-text">Loading full multi-agent report and charts…</p>
                  ) : (
                    <>
                      {(overrideChartRows || (chartData && chartData.rows.length > 1)) && (
                        <InteractiveChart
                          rows={overrideChartRows || chartData?.rows || []}
                          technicalRows={overrideChartRows || chartData?.rows}
                          mlTrajectory={overrideTrajectory ?? chartData?.ml_trajectory ?? null}
                          market={displayedTask.market}
                          period={chartPeriod || displayedTask.analysis_period}
                          onPeriodChange={handleChartPeriodChange}
                          loading={loadingChart}
                          error={chartError}
                        />
                      )}

                      {displayedTask.report ? (
                        (() => {
                          const scopedReport =
                            reportAgentScope === "ALL"
                              ? displayedTask.report
                              : extractSingleAgentReportMarkdown(
                                  displayedTask.report,
                                  reportAgentScope,
                                  displayedTask
                                );
                          const scopeAgentParam = reportAgentScope === "ALL" ? undefined : reportAgentScope;
                          const scopeSuffix =
                            reportAgentScope === "ALL"
                              ? "research"
                              : `${reportAgentScope.toLowerCase()}_agent`;
                          const idLabel = displayedTask.id || "live";
                          const scopedOrchestration =
                            reportAgentScope === "ALL" || !displayedTask.orchestration
                              ? displayedTask.orchestration
                              : {
                                  ...displayedTask.orchestration,
                                  agent_outputs: displayedTask.orchestration.agent_outputs?.[reportAgentScope]
                                    ? {
                                        [reportAgentScope]:
                                          displayedTask.orchestration.agent_outputs[reportAgentScope],
                                      }
                                    : {},
                                };

                          return (
                            <div className="research-report-text-box">
                              <div className="report-box-header">
                                <div className="report-header-left-group">
                                  <span>
                                    {reportAgentScope === "ALL"
                                      ? "Structured Multi-Agent Research Report"
                                      : `${reportAgentScope} Agent Research Report`}
                                  </span>
                                  <select
                                    className="report-scope-select"
                                    value={reportAgentScope}
                                    onChange={(e) =>
                                      setReportAgentScope(e.target.value as "ALL" | SpecialistAgentName)
                                    }
                                    aria-label="Filter report scope by specialist agent"
                                  >
                                    <option value="ALL">All Agents (Full Report)</option>
                                    <option value="Technical">Technical Agent Only</option>
                                    <option value="Fundamentals">Fundamentals Agent Only</option>
                                    <option value="Sentiment">Sentiment Agent Only</option>
                                    <option value="Risk">Risk Agent Only</option>
                                  </select>
                                </div>
                                <div className="report-download-actions">
                                  {displayedTask.id > 0 ? (
                                    <a
                                      className="btn-download-report"
                                      href={researchApi.downloadUrl(
                                        displayedTask.id,
                                        "pdf",
                                        scopeAgentParam
                                      )}
                                      download={`${safeFileStem(displayedTask.ticker)}_${scopeSuffix}_report_${displayedTask.id}.pdf`}
                                    >
                                      <IconDownload size={14} />
                                      <span>Download .PDF</span>
                                    </a>
                                  ) : (
                                    <button
                                      type="button"
                                      className="btn-download-report"
                                      onClick={async () => {
                                        try {
                                          const filename = `${safeFileStem(displayedTask.ticker)}_${scopeSuffix}_report_${idLabel}.pdf`;
                                          const scores: Record<string, number> = {};
                                          if (scopedOrchestration?.agent_outputs) {
                                            for (const [k, v] of Object.entries(
                                              scopedOrchestration.agent_outputs
                                            )) {
                                              if (v?.score != null) scores[k] = Number(v.score);
                                            }
                                          }
                                          const blob = await researchApi.exportPdfBlob({
                                            title: `${displayedTask.company_name} (${displayedTask.ticker}) - ${
                                              scopeAgentParam
                                                ? `${scopeAgentParam} Agent Report`
                                                : "Multi-Agent Research Report"
                                            }`,
                                            markdown: scopedReport,
                                            filename,
                                            charts_data:
                                              Object.keys(scores).length > 0
                                                ? { agent_scores: scores }
                                                : undefined,
                                          });
                                          triggerBinaryDownload(filename, blob);
                                        } catch (err: any) {
                                          alert(err?.message || "Failed to generate PDF.");
                                        }
                                      }}
                                    >
                                      <IconDownload size={14} />
                                      <span>Download .PDF</span>
                                    </button>
                                  )}
                                  <button
                                    type="button"
                                    className="btn-download-report"
                                    onClick={() => {
                                      triggerBlobDownload(
                                        `${safeFileStem(displayedTask.ticker)}_${scopeSuffix}_report_${idLabel}.md`,
                                        scopedReport,
                                        "text/markdown;charset=utf-8"
                                      );
                                    }}
                                  >
                                    <IconDownload size={14} />
                                    <span>Download .MD</span>
                                  </button>
                                  {displayedTask.id > 0 && (
                                    <a
                                      className="btn-download-report secondary"
                                      href={researchApi.downloadUrl(
                                        displayedTask.id,
                                        "txt",
                                        scopeAgentParam
                                      )}
                                      download={`${safeFileStem(displayedTask.ticker)}_${scopeSuffix}_report_${displayedTask.id}.txt`}
                                    >
                                      <IconDownload size={14} />
                                      <span>Download .TXT</span>
                                    </a>
                                  )}
                                </div>
                              </div>
                              <StructuredReportView
                                report={scopedReport}
                                orchestration={scopedOrchestration}
                                priceRows={
                                  reportAgentScope === "ALL" || reportAgentScope === "Technical"
                                    ? overrideChartRows || chartData?.rows
                                    : undefined
                                }
                                mlProbabilities={
                                  reportAgentScope === "ALL" || reportAgentScope === "Technical"
                                    ? chartData?.ml_probabilities ?? null
                                    : null
                                }
                                currencySymbol={
                                  displayedTask.market === "NSE" || displayedTask.market === "BSE" ? "₹" : "$"
                                }
                              />
                              <div className="technical-disclaimer-bar">
                                <span>
                                  Note: Reports rely on external market, financial, and news feeds that may
                                  be delayed or incomplete and cannot be guaranteed 100% accurate.
                                </span>
                              </div>
                            </div>
                          );
                        })()
                      ) : (
                        <p className="no-agents-fallback">
                          Report completed, but full text was not returned.
                        </p>
                      )}
                    </>
                  )}
                </div>
              )}
            </div>
          ) : (
            <div className="viewer-empty-state">
              <IconCpu size={36} className="empty-cpu-icon" />
              <h3>Start Your First AI Stock Research Report</h3>
              <p>
                Ask a plain-English question above or pick one of the examples. Our research team will check
                financial health, price trends, news sentiment, and risks, then compile an easy-to-read report.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
