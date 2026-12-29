import React from "react";
import { IconActivity, IconBarChart, IconCpu, IconSearch, IconShield } from "../components/Icons";
import { StockSearch } from "../components/StockSearch";
import type { AgentWorkspaceTab, StockSearchResult, UserPreferences } from "../types";

interface DiscoveryHomeViewProps {
  activeAgentView: AgentWorkspaceTab;
  agentLabels: Record<AgentWorkspaceTab, string>;
  onResetAgentView: () => void;
  onSelectStock: (stock: StockSearchResult) => void;
  preferences: UserPreferences | null;
  period: string;
  searchHistoryCount: number;
  onOpenSearchHistory: () => void;
}

export function DiscoveryHomeView({
  activeAgentView,
  agentLabels,
  onResetAgentView,
  onSelectStock,
  preferences,
  period,
  searchHistoryCount,
  onOpenSearchHistory,
}: DiscoveryHomeViewProps) {
  return (
    <div className="research-tab-view">
      <div className="web-discovery-hero">
        <span className="discovery-eyebrow">Web Equity Intelligence Workspace</span>
        {activeAgentView !== "overview" && (
          <div className="discovery-target-agent-pill">
            <span>
              Direct Agent Mode: <strong>{agentLabels[activeAgentView]}</strong> — select a stock below to open this agent directly
            </span>
            <button type="button" className="btn-link-inline" onClick={onResetAgentView}>
              Reset to Overview
            </button>
          </div>
        )}
        <h2 className="discovery-title">Search Any Listed Company to Begin Research</h2>
        <p className="discovery-subtitle">
          Connects to live Yahoo Finance &amp; SEC EDGAR feeds across{" "}
          <strong>NSE</strong>, <strong>BSE</strong>, <strong>NASDAQ</strong>, and{" "}
          <strong>NYSE</strong>. Company charts, ratios, and technical conditions appear
          only after you search and select a stock.
        </p>

        <div className="discovery-search-box">
          <StockSearch onSelectStock={onSelectStock} selectedStock={null} />
        </div>

        <div className="discovery-meta-note">
          <span>
            Default preference: {preferences?.market || "NASDAQ"} · {period}
          </span>
          {searchHistoryCount > 0 && (
            <button type="button" className="btn-link-inline" onClick={onOpenSearchHistory}>
              View Search History ({searchHistoryCount}) →
            </button>
          )}
        </div>
      </div>

      <div className="discovery-capabilities-grid">
        <div className="discovery-cap-card">
          <div className="cap-icon-wrap">
            <IconSearch size={18} />
          </div>
          <h3>Live Web Market Feeds</h3>
          <p>
            Searches built-in and live Yahoo Finance listings, pulls daily OHLCV bars,
            records UTC retrieval timestamps, and validates gaps, duplicates, or outliers.
          </p>
        </div>

        <div className="discovery-cap-card">
          <div className="cap-icon-wrap">
            <IconActivity size={18} />
          </div>
          <h3>Technical Analysis Agent</h3>
          <p>
            Computes SMA (20/50/200), EMA (12/26/50), RSI (14), MACD, and historical
            volatility with interactive charts and upward/downward/mixed trend signals.
          </p>
        </div>

        <div className="discovery-cap-card">
          <div className="cap-icon-wrap">
            <IconBarChart size={18} />
          </div>
          <h3>Fundamental Analysis Agent</h3>
          <p>
            Evaluates revenue growth, profitability margins, ROE, debt stability, P/E &amp;
            P/B ratios, multi-year trends, peer medians, and accounting consistency.
          </p>
        </div>

        <div className="discovery-cap-card">
          <div className="cap-icon-wrap">
            <IconCpu size={18} />
          </div>
          <h3>Multi-Agent Research &amp; Export</h3>
          <p>
            Combines Technical, Fundamental, Sentiment, and Risk agents into downloadable
            `.MD`, `.TXT`, and tabular PDF research reports with charts.
          </p>
        </div>
      </div>

      <div className="technical-disclaimer-bar">
        <IconShield size={15} />
        <span>
          External market prices, company filings, and news feeds may be delayed, incomplete,
          or contain provider discrepancies and cannot be guaranteed 100% accurate. Technical
          indicators describe historical conditions and should not be treated as guaranteed predictions.
        </span>
      </div>
    </div>
  );
}
