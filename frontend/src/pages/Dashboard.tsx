import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { researchApi } from "../api";
import { useAuth } from "../auth";
import { AgentConsoleView } from "../components/AgentConsoleView";
import { FundamentalTrends } from "../components/FundamentalTrends";
import {
  IconChevronDown,
  IconChevronLeft,
  IconChevronRight,
  IconDownload,
  IconPrinter,
  IconShield,
  IconStar,
} from "../components/Icons";
import { InteractiveChart } from "../components/InteractiveChart";
import { KeyRatiosGrid } from "../components/KeyRatiosGrid";
import { MarketDataDetails } from "../components/MarketDataDetails";
import { NewsSentimentPanel } from "../components/NewsSentimentPanel";
import { ReportVisualCharts } from "../components/ReportVisualCharts";
import { RiskAnalysisPanel } from "../components/RiskAnalysisPanel";
import { Sidebar } from "../components/Sidebar";
import { StockHeader } from "../components/StockHeader";
import { StockSearch } from "../components/StockSearch";
import { TechnicalAnalysisPanel } from "../components/TechnicalAnalysisPanel";
import { ThemeToggle } from "../components/ThemeToggle";
import { PanelErrorBoundary } from "../components/ui/PanelErrorBoundary";
import { SkeletonCard } from "../components/ui/SkeletonCard";
import { UserSettingsView } from "../components/UserSettingsView";
import { WatchlistSidebar } from "../components/WatchlistSidebar";
import { useSearchHistory } from "../hooks/useSearchHistory";
import { useStockResearch } from "../hooks/useStockResearch";
import { useWorkspaceData } from "../hooks/useWorkspaceData";
import type {
  ActiveNavTab,
  AgentWorkspaceTab,
  Market,
  StockSearchResult,
} from "../types";
import {
  buildDashboardReportMarkdown,
  safeFileStem,
  triggerBinaryDownload,
  triggerBlobDownload,
} from "../utils/reportExport";
import { DiscoveryHomeView } from "../views/DiscoveryHomeView";
import { SearchHistoryView } from "../views/SearchHistoryView";
import { WatchlistView } from "../views/WatchlistView";

const VALID_TABS = new Set<ActiveNavTab>([
  "research",
  "watchlist",
  "history",
  "agents",
  "settings",
]);
const VALID_AGENT_VIEWS = new Set<AgentWorkspaceTab>([
  "overview",
  "fundamentals",
  "technical",
  "risk",
  "sentiment",
  "data",
]);
const VALID_MARKETS = new Set<Market>(["NSE", "BSE", "NASDAQ", "NYSE"]);

const AGENT_WORKSPACE_LABELS: Record<AgentWorkspaceTab, string> = {
  overview: "Overview",
  fundamentals: "Fundamental Agent",
  technical: "Technical Agent",
  risk: "Risk Agent",
  sentiment: "Sentiment Agent",
  data: "Market Data & Logs",
};

export default function Dashboard() {
  const { user, logout } = useAuth();
  const [searchParams, setSearchParams] = useSearchParams();

  // Layout & UI state
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [watchlistOpen, setWatchlistOpen] = useState<boolean>(false);
  const [exportMenuOpen, setExportMenuOpen] = useState<boolean>(false);
  const [exportMenuAlign, setExportMenuAlign] = useState<"left" | "right">("right");
  const [exportingPdf, setExportingPdf] = useState<boolean>(false);
  const exportMenuRef = useRef<HTMLDivElement | null>(null);

  // URL-synced navigation & active research target
  const rawTab = searchParams.get("tab") as ActiveNavTab | null;
  const activeTab: ActiveNavTab = rawTab && VALID_TABS.has(rawTab) ? rawTab : "research";

  const rawAgent = searchParams.get("agent") as AgentWorkspaceTab | null;
  const activeAgentView: AgentWorkspaceTab =
    rawAgent && VALID_AGENT_VIEWS.has(rawAgent) ? rawAgent : "overview";

  const urlPeriod = searchParams.get("period");
  const [defaultPeriod, setDefaultPeriod] = useState<string>("1 year");
  const period = urlPeriod || defaultPeriod;

  const selectedStock: StockSearchResult | null = useMemo(() => {
    const ticker = searchParams.get("ticker");
    const market = searchParams.get("market") as Market | null;
    if (!ticker || !market || !VALID_MARKETS.has(market)) return null;
    return {
      ticker,
      market,
      company_name: searchParams.get("name") || ticker,
    };
  }, [searchParams]);

  const updateParams = useCallback(
    (mutate: (next: URLSearchParams) => void, replace = false) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          mutate(next);
          return next;
        },
        { replace }
      );
    },
    [setSearchParams]
  );

  const setActiveTab = useCallback(
    (tab: ActiveNavTab) => {
      updateParams((next) => next.set("tab", tab));
    },
    [updateParams]
  );

  const setActiveAgentView = useCallback(
    (agent: AgentWorkspaceTab) => {
      updateParams((next) => next.set("agent", agent));
    },
    [updateParams]
  );

  const setPeriod = useCallback(
    (nextPeriod: string) => {
      updateParams((next) => next.set("period", nextPeriod), true);
    },
    [updateParams]
  );

  const clearSelectedStock = useCallback(() => {
    updateParams((next) => {
      next.delete("ticker");
      next.delete("market");
      next.delete("name");
    });
  }, [updateParams]);

  // Domain hooks
  const {
    watchlist,
    customWatchlists,
    tasks,
    retrievals,
    preferences,
    setPreferences,
    watchlistUpdating,
    loadTasks,
    loadRetrievals,
    toggleWatchlistStock,
    removeFromWatchlist,
    createCustomWatchlist,
    renameCustomWatchlist,
    deleteCustomWatchlist,
    addStockToCustomWatchlist,
    removeStockFromCustomWatchlist,
  } = useWorkspaceData(setDefaultPeriod);

  const {
    searchHistory,
    recordSearch,
    removeHistoryItem,
    clearSearchHistory,
  } = useSearchHistory();

  const {
    profile,
    pricesData,
    pricesError,
    technicalData,
    technicalError,
    financials,
    fundamentals,
    riskAnalysis,
    riskError,
    newsSentiment,
    newsError,
    loadingStockData,
    loadingPrices,
    loadingTechnical,
    loadingRisk,
    loadingNews,
  } = useStockResearch(selectedStock, period, loadRetrievals);

  // Close Export Report popover on outside click / Escape
  useEffect(() => {
    if (!exportMenuOpen) return;
    const handleClickOutside = (event: MouseEvent) => {
      if (exportMenuRef.current && !exportMenuRef.current.contains(event.target as Node)) {
        setExportMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setExportMenuOpen(false);
    };
    document.addEventListener("mousedown", handleClickOutside);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handleClickOutside);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [exportMenuOpen]);

  const handleSelectAgent = useCallback(
    (agent: AgentWorkspaceTab) => {
      updateParams((next) => {
        next.set("tab", "research");
        next.set("agent", agent);
      });
    },
    [updateParams]
  );

  const handleSelectStock = useCallback(
    (stock: StockSearchResult) => {
      recordSearch(stock);
      updateParams((next) => {
        next.set("tab", "research");
        next.set("market", stock.market);
        next.set("ticker", stock.ticker);
        next.set("name", stock.company_name);
      });
    },
    [recordSearch, updateParams]
  );

  const isWatchlisted = Boolean(
    selectedStock &&
      watchlist.some(
        (item) =>
          item.ticker.toUpperCase() === selectedStock.ticker.toUpperCase() &&
          item.market === selectedStock.market
      )
  );

  const handleExportPdf = async () => {
    if (!selectedStock) return;
    setExportMenuOpen(false);
    setExportingPdf(true);
    const md = buildDashboardReportMarkdown({
      stock: selectedStock,
      period,
      profile,
      pricesData,
      technical: technicalData?.analysis || null,
      fundamentals,
      risk: riskAnalysis,
      newsSentiment,
    });
    const dateTag = new Date().toISOString().slice(0, 10);
    const filename = `${safeFileStem(selectedStock.ticker)}_full_multi_agent_report_${dateTag}.pdf`;
    const agentScores: Record<string, number> = {};
    if (technicalData?.analysis?.score != null) agentScores.Technical = technicalData.analysis.score;
    if (fundamentals?.score != null) agentScores.Fundamentals = fundamentals.score;
    if (newsSentiment?.score != null) agentScores.Sentiment = newsSentiment.score;
    if (riskAnalysis?.score != null) agentScores.Risk = riskAnalysis.score;

    const priceRows = pricesData?.rows || [];
    const step = Math.max(1, Math.floor(priceRows.length / 160));
    const priceSeries = priceRows
      .filter((_, idx) => idx % step === 0 || idx === priceRows.length - 1)
      .map((r) => ({ date: r.date, close: r.close }));

    try {
      const blob = await researchApi.exportPdfBlob({
        title: `${selectedStock.company_name} (${selectedStock.ticker}) - Multi-Agent Research Report`,
        markdown: md,
        filename,
        charts_data: {
          agent_scores: Object.keys(agentScores).length > 0 ? agentScores : undefined,
          sentiment_counts: newsSentiment?.counts || undefined,
          ml_probabilities: technicalData?.analysis?.ml_probabilities || undefined,
          price_series: priceSeries.length >= 2 ? priceSeries : undefined,
          drawdown_series: riskAnalysis?.drawdown_series || undefined,
          drawdown_episodes: riskAnalysis?.drawdown_episodes || undefined,
        },
      });
      triggerBinaryDownload(filename, blob);
    } catch (err: any) {
      alert(err?.message || "Failed to generate PDF report.");
    } finally {
      setExportingPdf(false);
    }
  };

  const handleExportText = (ext: "md" | "txt") => {
    if (!selectedStock) return;
    setExportMenuOpen(false);
    const content = buildDashboardReportMarkdown({
      stock: selectedStock,
      period,
      profile,
      pricesData,
      technical: technicalData?.analysis || null,
      fundamentals,
      risk: riskAnalysis,
      newsSentiment,
    });
    const dateTag = new Date().toISOString().slice(0, 10);
    triggerBlobDownload(
      `${safeFileStem(selectedStock.ticker)}_full_multi_agent_report_${dateTag}.${ext}`,
      content,
      ext === "md" ? "text/markdown;charset=utf-8" : "text/plain;charset=utf-8"
    );
  };

  return (
    <div className="aegis-dashboard-layout">
      <Sidebar
        activeTab={activeTab}
        onTabChange={setActiveTab}
        activeAgentView={activeAgentView}
        onSelectAgent={handleSelectAgent}
        watchlistCount={watchlist.length}
        searchHistoryCount={searchHistory.length}
        collapsed={sidebarCollapsed}
        onToggleCollapse={() => setSidebarCollapsed((prev) => !prev)}
      />

      <div className="aegis-main-scrollable">
        <header className="aegis-top-header">
          <div className="header-search-flex">
            <StockSearch onSelectStock={handleSelectStock} selectedStock={selectedStock} />
          </div>

          <div className="header-user-actions">
            <button
              type="button"
              className={`btn-toggle-watchlist-panel ${watchlistOpen ? "active" : ""}`}
              onClick={() => setWatchlistOpen((prev) => !prev)}
              aria-expanded={watchlistOpen}
              title={watchlistOpen ? "Close Watchlist panel" : "Open Watchlist panel"}
            >
              <IconStar size={14} fill={watchlistOpen ? "#f59e0b" : "none"} stroke="#f59e0b" />
              <span>Watchlist</span>
              {watchlistOpen ? <IconChevronRight size={14} /> : <IconChevronLeft size={14} />}
            </button>
            <ThemeToggle />
            <div className="user-profile-badge">
              <div className="user-avatar-circle">
                {user?.full_name ? user.full_name[0].toUpperCase() : "U"}
              </div>
              <span className="user-display-name">{user?.full_name}</span>
            </div>
            <button
              type="button"
              className="btn-header-logout"
              onClick={logout}
              title="Sign out of Stock Analyst"
            >
              Sign out
            </button>
          </div>
        </header>

        <main className="aegis-view-content">
          {activeTab === "research" && !selectedStock && (
            <DiscoveryHomeView
              activeAgentView={activeAgentView}
              agentLabels={AGENT_WORKSPACE_LABELS}
              onResetAgentView={() => setActiveAgentView("overview")}
              onSelectStock={handleSelectStock}
              preferences={preferences}
              period={period}
              searchHistoryCount={searchHistory.length}
              onOpenSearchHistory={() => setActiveTab("history")}
            />
          )}

          {activeTab === "research" && selectedStock && (
            <div className="research-tab-view">
              <div className="view-intro-bar view-intro-flex">
                <div>
                  <button type="button" className="btn-back-discovery" onClick={clearSelectedStock}>
                    ← Back to Search Home
                  </button>
                  <h2 className="view-main-title">Stock Research &amp; Multi-Agent Analytics</h2>
                  <p className="view-main-subtitle">
                    Analyze OHLCV market data, fundamental ratios, technical indicators, and multi-agent research reports.
                  </p>
                </div>
                <div className="report-export-toolbar" ref={exportMenuRef}>
                  <div className="report-export-dropdown">
                    <button
                      type="button"
                      className="btn-download-report"
                      aria-haspopup="menu"
                      aria-expanded={exportMenuOpen}
                      disabled={
                        exportingPdf ||
                        (loadingStockData && loadingTechnical && loadingPrices && loadingRisk && loadingNews)
                      }
                      onClick={() => {
                        setExportMenuOpen((prev) => {
                          const next = !prev;
                          if (next && exportMenuRef.current) {
                            const rect = exportMenuRef.current.getBoundingClientRect();
                            const fitsLeftward = rect.right >= 270;
                            const fitsRightward = window.innerWidth - rect.left >= 260;
                            const isOnLeftHalf = rect.left < window.innerWidth * 0.45;
                            setExportMenuAlign(
                              (!fitsLeftward || (isOnLeftHalf && fitsRightward)) ? "left" : "right"
                            );
                          }
                          return next;
                        });
                      }}
                    >
                      <IconDownload size={15} />
                      <span>{exportingPdf ? "Generating PDF…" : "Export Report"}</span>
                      <IconChevronDown size={14} className={`export-caret ${exportMenuOpen ? "open" : ""}`} />
                    </button>

                    {exportMenuOpen && (
                      <div
                        className={`report-export-menu ${exportMenuAlign === "left" ? "align-left" : ""}`}
                        role="menu"
                        aria-label="Export multi-agent report"
                      >
                        <button type="button" role="menuitem" className="report-export-menu-item" onClick={handleExportPdf}>
                          <IconDownload size={14} />
                          <div>
                            <strong>Download PDF (.PDF)</strong>
                            <span>Tabular report with charts &amp; visuals</span>
                          </div>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          className="report-export-menu-item"
                          onClick={() => handleExportText("md")}
                        >
                          <IconDownload size={14} />
                          <div>
                            <strong>Download Markdown (.MD)</strong>
                            <span>Structured multi-agent document</span>
                          </div>
                        </button>
                        <button
                          type="button"
                          role="menuitem"
                          className="report-export-menu-item"
                          onClick={() => handleExportText("txt")}
                        >
                          <IconDownload size={14} />
                          <div>
                            <strong>Download Plain Text (.TXT)</strong>
                            <span>Universal text archive</span>
                          </div>
                        </button>
                        <div className="report-export-divider" />
                        <button
                          type="button"
                          role="menuitem"
                          className="report-export-menu-item"
                          onClick={() => {
                            setExportMenuOpen(false);
                            window.print();
                          }}
                        >
                          <IconPrinter size={14} />
                          <div>
                            <strong>Print Full Report</strong>
                            <span>Browser print / save as PDF</span>
                          </div>
                        </button>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              <StockHeader
                profile={profile}
                ticker={selectedStock.ticker}
                market={selectedStock.market}
                companyName={selectedStock.company_name}
                priceRows={pricesData?.rows || []}
                technicalAnalysis={technicalData?.analysis || null}
                isWatchlisted={isWatchlisted}
                onToggleWatchlist={() => toggleWatchlistStock(selectedStock)}
                watchlistLoading={watchlistUpdating}
                customWatchlists={customWatchlists}
                onToggleCustomWatchlistItem={async (wl) => {
                  const existing = wl.items.find(
                    (i) =>
                      i.ticker.toUpperCase() === selectedStock.ticker.toUpperCase() &&
                      i.market === selectedStock.market
                  );
                  try {
                    if (existing) {
                      await removeStockFromCustomWatchlist(wl.id, existing.id);
                    } else {
                      await addStockToCustomWatchlist(wl.id, {
                        ticker: selectedStock.ticker,
                        market: selectedStock.market,
                      });
                    }
                  } catch (err: any) {
                    alert(err?.message || "Failed to update custom watchlist.");
                  }
                }}
              />

              <div className="technical-disclaimer-bar">
                <IconShield size={15} />
                <span>
                  Market data, financial ratios, and indicators come from third-party sources and
                  cannot be guaranteed 100% accurate or real-time. Verify critical figures against
                  official exchange quotes and company filings before making financial decisions.
                </span>
              </div>

              <div className="agent-workspace-bar" role="tablist" aria-label="Agent Workspaces">
                <div className="agent-workspace-tabs">
                  {(
                    [
                      { id: "overview", label: "Overview" },
                      { id: "fundamentals", label: "Fundamental Agent" },
                      { id: "technical", label: "Technical Agent" },
                      { id: "risk", label: "Risk Agent" },
                      { id: "sentiment", label: "Sentiment Agent" },
                      { id: "data", label: "Market Data & Logs" },
                    ] as Array<{ id: AgentWorkspaceTab; label: string }>
                  ).map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      role="tab"
                      aria-selected={activeAgentView === tab.id}
                      className={`agent-workspace-tab ${activeAgentView === tab.id ? "active" : ""}`}
                      onClick={() => setActiveAgentView(tab.id)}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <span className="agent-workspace-note">
                  Viewing one workspace at a time · Full download &amp; PDF include all 4 agents
                </span>
              </div>

              <div key={activeAgentView} className="screen-only-workspace workspace-panel-animate">
                {activeAgentView === "overview" && (
                  <div className="agent-overview-stack">
                    <div className="agent-summary-hub">
                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Fundamental Agent</span>
                          <span className="agent-hub-badge">
                            {loadingStockData
                              ? "Loading…"
                              : fundamentals
                              ? `${fundamentals.stance} (${fundamentals.score >= 0 ? "+" : ""}${fundamentals.score.toFixed(2)})`
                              : "Unavailable"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {fundamentals?.summary_points?.[0] ||
                            "Financial ratios, revenue & margin trends, peer comparison, and balance-sheet checks."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("fundamentals")}
                        >
                          Open Fundamental Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Technical Agent</span>
                          <span className="agent-hub-badge">
                            {loadingTechnical
                              ? "Loading…"
                              : technicalData?.analysis
                              ? `${technicalData.analysis.trend_signal} (${technicalData.analysis.score >= 0 ? "+" : ""}${technicalData.analysis.score.toFixed(2)})`
                              : technicalError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {technicalData?.analysis?.explanation ||
                            "SMA/EMA moving averages, RSI(14), MACD momentum, ML trajectory, and technical conditions."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("technical")}
                        >
                          Open Technical Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Risk Agent</span>
                          <span className="agent-hub-badge">
                            {loadingRisk
                              ? "Loading…"
                              : riskAnalysis
                              ? `${riskAnalysis.label}${
                                  riskAnalysis.score != null
                                    ? ` (${riskAnalysis.score >= 0 ? "+" : ""}${riskAnalysis.score.toFixed(2)})`
                                    : ""
                                }`
                              : riskError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {riskAnalysis?.summary_points?.[0] ||
                            "Annualised volatility, max drawdown, 1-day 95% VaR, market beta, and VIX / India VIX context."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("risk")}
                        >
                          Open Risk Agent →
                        </button>
                      </div>

                      <div className="agent-hub-card">
                        <div className="agent-hub-top">
                          <span className="agent-hub-eyebrow">Sentiment Agent</span>
                          <span className="agent-hub-badge">
                            {loadingNews
                              ? "Loading…"
                              : newsSentiment
                              ? `${newsSentiment.label} (${newsSentiment.score >= 0 ? "+" : ""}${newsSentiment.score.toFixed(2)})`
                              : newsError
                              ? "Unavailable"
                              : "—"}
                          </span>
                        </div>
                        <p className="agent-hub-desc">
                          {newsSentiment
                            ? `${newsSentiment.counts.total} articles analysed · ${newsSentiment.corporate_events.length} corporate events · ${newsSentiment.conflicts_and_uncertainties.length} conflict checks.`
                            : "Financial news headlines, official SEC/company announcements, event summaries, and conflict flags."}
                        </p>
                        <button
                          type="button"
                          className="agent-hub-open-btn"
                          onClick={() => setActiveAgentView("sentiment")}
                        >
                          Open Sentiment Agent →
                        </button>
                      </div>
                    </div>

                    <PanelErrorBoundary panelName="Price & Technical Chart">
                      {loadingPrices && !pricesData ? (
                        <SkeletonCard title="Loading historical price & indicator chart…" height={260} />
                      ) : (
                        <InteractiveChart
                          rows={pricesData?.rows || []}
                          technicalRows={technicalData?.rows}
                          mlTrajectory={technicalData?.analysis?.ml_trajectory || null}
                          market={selectedStock.market}
                          period={period}
                          onPeriodChange={setPeriod}
                          loading={loadingPrices || loadingTechnical}
                          error={pricesError}
                        />
                      )}
                    </PanelErrorBoundary>
                  </div>
                )}

                {activeAgentView === "technical" && (
                  <div className="agent-single-stack">
                    <PanelErrorBoundary panelName="Interactive Chart">
                      <InteractiveChart
                        rows={pricesData?.rows || []}
                        technicalRows={technicalData?.rows}
                        mlTrajectory={technicalData?.analysis?.ml_trajectory || null}
                        market={selectedStock.market}
                        period={period}
                        onPeriodChange={setPeriod}
                        loading={loadingPrices || loadingTechnical}
                        error={pricesError}
                      />
                    </PanelErrorBoundary>
                    <PanelErrorBoundary panelName="Technical Analysis">
                      {loadingTechnical && !technicalData ? (
                        <SkeletonCard title="Computing moving averages, RSI, MACD & ML regime…" lines={4} />
                      ) : (
                        <TechnicalAnalysisPanel
                          analysis={technicalData?.analysis || null}
                          market={selectedStock.market}
                          loading={loadingTechnical}
                          error={technicalError}
                        />
                      )}
                    </PanelErrorBoundary>
                  </div>
                )}

                {activeAgentView === "fundamentals" && (
                  <div className="agent-single-stack">
                    <PanelErrorBoundary panelName="Key Financial Ratios">
                      <KeyRatiosGrid
                        ratios={fundamentals?.ratios || []}
                        market={selectedStock.market}
                        stance={fundamentals?.stance}
                        score={fundamentals?.score}
                        asOf={fundamentals?.as_of}
                        loading={loadingStockData}
                      />
                    </PanelErrorBoundary>
                    <PanelErrorBoundary panelName="Fundamental Trends">
                      <FundamentalTrends
                        analysis={fundamentals}
                        market={selectedStock.market}
                        loading={loadingStockData}
                      />
                    </PanelErrorBoundary>
                  </div>
                )}

                {activeAgentView === "risk" && (
                  <div className="agent-single-stack">
                    <div className="agent-period-strip">
                      <span className="agent-period-label">Analysis Window:</span>
                      {["3 months", "6 months", "1 year", "3 years"].map((p) => (
                        <button
                          key={p}
                          type="button"
                          className={`period-pill-btn ${period === p ? "active" : ""}`}
                          onClick={() => setPeriod(p)}
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                    <PanelErrorBoundary panelName="Risk Analysis">
                      {loadingRisk && !riskAnalysis ? (
                        <SkeletonCard title="Calculating historical volatility, drawdown, VaR & scenarios…" height={220} />
                      ) : (
                        <RiskAnalysisPanel
                          analysis={riskAnalysis}
                          market={selectedStock.market}
                          period={period}
                          loading={loadingRisk}
                          error={riskError}
                        />
                      )}
                    </PanelErrorBoundary>
                  </div>
                )}

                {activeAgentView === "sentiment" && (
                  <div className="agent-single-stack">
                    <div className="agent-period-strip">
                      <span className="agent-period-label">Coverage Window:</span>
                      {["3 months", "6 months", "1 year", "3 years"].map((p) => (
                        <button
                          key={p}
                          type="button"
                          className={`period-pill-btn ${period === p ? "active" : ""}`}
                          onClick={() => setPeriod(p)}
                        >
                          {p}
                        </button>
                      ))}
                    </div>
                    <PanelErrorBoundary panelName="News & Sentiment">
                      {loadingNews && !newsSentiment ? (
                        <SkeletonCard title="Analyzing recent headlines & corporate announcements…" lines={4} />
                      ) : (
                        <NewsSentimentPanel
                          analysis={newsSentiment}
                          loading={loadingNews}
                          error={newsError}
                        />
                      )}
                    </PanelErrorBoundary>
                  </div>
                )}

                {activeAgentView === "data" && (
                  <div className="agent-single-stack">
                    <PanelErrorBoundary panelName="Market Data & Retrieval Logs">
                      <MarketDataDetails
                        profile={profile}
                        pricesData={pricesData}
                        financials={financials}
                        retrievals={retrievals}
                        onRefreshRetrievals={loadRetrievals}
                        loading={loadingStockData || loadingPrices}
                      />
                    </PanelErrorBoundary>
                  </div>
                )}
              </div>

              <div className="print-only-full-report">
                <ReportVisualCharts
                  currencySymbol={
                    selectedStock.market === "NSE" || selectedStock.market === "BSE" ? "₹" : "$"
                  }
                  data={{
                    agent_scores: {
                      ...(technicalData?.analysis?.score != null ? { Technical: technicalData.analysis.score } : {}),
                      ...(fundamentals?.score != null ? { Fundamentals: fundamentals.score } : {}),
                      ...(newsSentiment?.score != null ? { Sentiment: newsSentiment.score } : {}),
                      ...(riskAnalysis?.score != null ? { Risk: riskAnalysis.score } : {}),
                    },
                    sentiment_counts: newsSentiment?.counts || null,
                    ml_probabilities: technicalData?.analysis?.ml_probabilities || null,
                    price_series: (pricesData?.rows || []).map((r) => ({ date: r.date, close: r.close })),
                    drawdown_series: riskAnalysis?.drawdown_series || [],
                  }}
                />
                <TechnicalAnalysisPanel
                  analysis={technicalData?.analysis || null}
                  market={selectedStock.market}
                  loading={loadingTechnical}
                  error={technicalError}
                />
                <KeyRatiosGrid
                  ratios={fundamentals?.ratios || []}
                  market={selectedStock.market}
                  stance={fundamentals?.stance}
                  score={fundamentals?.score}
                  asOf={fundamentals?.as_of}
                  loading={loadingStockData}
                />
                <FundamentalTrends
                  analysis={fundamentals}
                  market={selectedStock.market}
                  loading={loadingStockData}
                />
                <RiskAnalysisPanel
                  analysis={riskAnalysis}
                  market={selectedStock.market}
                  period={period}
                  loading={loadingRisk}
                  error={riskError}
                />
                <NewsSentimentPanel
                  analysis={newsSentiment}
                  loading={loadingNews}
                  error={newsError}
                />
              </div>
            </div>
          )}

          {activeTab === "watchlist" && (
            <WatchlistView
              watchlist={watchlist}
              customWatchlists={customWatchlists}
              onSelectStock={handleSelectStock}
              onRemoveItem={removeFromWatchlist}
              onCreateCustomWatchlist={createCustomWatchlist}
              onRenameCustomWatchlist={renameCustomWatchlist}
              onDeleteCustomWatchlist={deleteCustomWatchlist}
              onAddStockToCustomWatchlist={addStockToCustomWatchlist}
              onRemoveStockFromCustomWatchlist={removeStockFromCustomWatchlist}
            />
          )}

          {activeTab === "history" && (
            <SearchHistoryView
              searchHistory={searchHistory}
              onSelectStock={handleSelectStock}
              onRemoveItem={removeHistoryItem}
              onClearAll={clearSearchHistory}
            />
          )}

          {activeTab === "agents" && (
            <PanelErrorBoundary panelName="AI Research Assistant (LangGraph)">
              <AgentConsoleView
                currentStock={selectedStock}
                defaultPeriod={period}
                tasks={tasks}
                onRefreshTasks={loadTasks}
                onSelectTask={(task) => {
                  handleSelectStock({
                    ticker: task.ticker,
                    market: task.market,
                    company_name: task.company_name,
                  });
                }}
              />
            </PanelErrorBoundary>
          )}

          {activeTab === "settings" && user && (
            <PanelErrorBoundary panelName="User Settings">
              <UserSettingsView
                user={user}
                preferences={preferences}
                onUpdatePreferences={(updated) => {
                  setPreferences(updated);
                  if (updated.analysis_period) setDefaultPeriod(updated.analysis_period);
                }}
              />
            </PanelErrorBoundary>
          )}
        </main>
      </div>

      <WatchlistSidebar
        isOpen={watchlistOpen}
        onToggleOpen={() => setWatchlistOpen((prev) => !prev)}
        watchlist={watchlist}
        searchHistoryCount={searchHistory.length}
        onOpenSearchHistory={() => setActiveTab("history")}
        onSelectStock={handleSelectStock}
        onRemoveFromWatchlist={removeFromWatchlist}
      />
    </div>
  );
}
