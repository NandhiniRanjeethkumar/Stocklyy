import React from "react";
import {
  IconActivity,
  IconChevronLeft,
  IconChevronRight,
  IconCpu,
  IconSearch,
  IconSettings,
  IconStar,
} from "./Icons";
import { CandlestickLogoMark } from "./Logo";
import type { ActiveNavTab, AgentWorkspaceTab } from "../types";

interface SidebarProps {
  activeTab: ActiveNavTab;
  onTabChange: (tab: ActiveNavTab) => void;
  activeAgentView: AgentWorkspaceTab;
  onSelectAgent: (agent: AgentWorkspaceTab) => void;
  watchlistCount: number;
  searchHistoryCount: number;
  collapsed: boolean;
  onToggleCollapse: () => void;
}

const SIDEBAR_AGENTS: Array<{
  id: AgentWorkspaceTab;
  name: string;
}> = [
  { id: "fundamentals", name: "Fundamentals" },
  { id: "technical", name: "Technicals" },
  { id: "risk", name: "Risk Audit" },
  { id: "sentiment", name: "News & Sentiment" },
];

export function Sidebar({
  activeTab,
  onTabChange,
  activeAgentView,
  onSelectAgent,
  watchlistCount,
  searchHistoryCount,
  collapsed,
  onToggleCollapse,
}: SidebarProps) {
  return (
    <aside className={`app-sidebar ${collapsed ? "collapsed" : ""}`}>
      {/* Brand & Collapse Toggle */}
      <div className="sidebar-brand-section">
        <div className="brand-header">
          <div className="brand-header-left">
            <div className="brand-logo-mark">
              <CandlestickLogoMark />
            </div>
            {!collapsed && (
              <div className="brand-meta">
                <h1 className="brand-title">Stock Analyst</h1>
                <span className="brand-subtitle">S&amp;P · NSE · BSE AI</span>
              </div>
            )}
          </div>
          <button
            type="button"
            className="btn-sidebar-collapse"
            onClick={onToggleCollapse}
            aria-label={collapsed ? "Expand navigation sidebar" : "Collapse navigation sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          >
            {collapsed ? <IconChevronRight size={15} /> : <IconChevronLeft size={15} />}
          </button>
        </div>
      </div>

      {/* Navigation Links */}
      <nav className="sidebar-nav" aria-label="Main Navigation">
        <button
          type="button"
          className={`nav-item-btn ${activeTab === "research" ? "active" : ""}`}
          onClick={() => onTabChange("research")}
          title="Stock Research"
        >
          <div className="nav-item-left">
            <IconActivity size={18} className="nav-icon" />
            {!collapsed && <span className="nav-label">Stock Research</span>}
          </div>
          {!collapsed && <span className="nav-badge-live">Live</span>}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "watchlist" ? "active" : ""}`}
          onClick={() => onTabChange("watchlist")}
          title="Saved Watchlist"
        >
          <div className="nav-item-left">
            <IconStar size={18} className="nav-icon" />
            {!collapsed && <span className="nav-label">Saved Watchlist</span>}
          </div>
          {!collapsed && watchlistCount > 0 && <span className="nav-badge-count">{watchlistCount}</span>}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "history" ? "active" : ""}`}
          onClick={() => onTabChange("history")}
          title="Search History"
        >
          <div className="nav-item-left">
            <IconSearch size={18} className="nav-icon" />
            {!collapsed && <span className="nav-label">Search History</span>}
          </div>
          {!collapsed && searchHistoryCount > 0 && (
            <span className="nav-badge-count">{searchHistoryCount}</span>
          )}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "agents" ? "active" : ""}`}
          onClick={() => onTabChange("agents")}
          title="AI Research Assistant (LangGraph Supervisor)"
        >
          <div className="nav-item-left">
            <IconCpu size={18} className="nav-icon" />
            {!collapsed && <span className="nav-label">AI Assistant</span>}
          </div>
          {!collapsed && <span className="nav-badge-status">LangGraph</span>}
        </button>

        <button
          type="button"
          className={`nav-item-btn ${activeTab === "settings" ? "active" : ""}`}
          onClick={() => onTabChange("settings")}
          title="Settings"
        >
          <div className="nav-item-left">
            <IconSettings size={18} className="nav-icon" />
            {!collapsed && <span className="nav-label">Settings</span>}
          </div>
        </button>
      </nav>

      {/* Quick Specialist Shortcuts */}
      {!collapsed && (
        <div className="sidebar-agent-status-card compact">
          <div className="agent-status-header">
            <span className="agent-status-title">Specialist Views</span>
            <span className="agent-status-count">● Online</span>
          </div>

          <ul className="agent-status-list compact">
            {SIDEBAR_AGENTS.map((agent) => {
              const isSelected = activeTab === "research" && activeAgentView === agent.id;
              return (
                <li key={agent.id} className="agent-status-item">
                  <button
                    type="button"
                    className={`agent-status-btn compact ${isSelected ? "active" : ""}`}
                    onClick={() => onSelectAgent(agent.id)}
                    title={`Open ${agent.name} workspace`}
                  >
                    <span className="agent-name">{agent.name}</span>
                    <span className="agent-shortcut-dot" aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
        </div>
      )}
    </aside>
  );
}
