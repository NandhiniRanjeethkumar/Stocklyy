import { useState } from "react";
import { NavLink } from "react-router-dom";
import {
  BarChart3,
  Building2,
  ChevronUp,
  Clock,
  FileText,
  LayoutGrid,
  LogOut,
  Network,
  Newspaper,
  Settings,
  ShieldAlert,
  Star,
  TrendingUp,
} from "lucide-react";

function DashboardLayout({ user, onLogout, children }) {
  const [accountOpen, setAccountOpen] = useState(false);

  const workspaceNavigation = [
    { name: "Overview", path: "/dashboard", icon: <LayoutGrid size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Watchlist", path: "/dashboard/watchlist", icon: <Star size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Markets", path: "/dashboard/markets", icon: <BarChart3 size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Research", path: "/dashboard/research", icon: <FileText size={17} strokeWidth={1.8} aria-hidden="true" /> },
  ];

  // Existing functional agent routes in exact Stockly workflow order.
  // Note: Forecast Agent does not yet have a standalone route in App.jsx.
  const agentNavigation = [
    { name: "Supervisor Agent", path: "/dashboard/supervisor", icon: <Network size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Fundamental Analysis Agent", path: "/dashboard/fundamentals", icon: <Building2 size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Technical Analysis Agent", path: "/dashboard/technical", icon: <TrendingUp size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "News & Sentiment Agent", path: "/dashboard/news-sentiment", icon: <Newspaper size={17} strokeWidth={1.8} aria-hidden="true" /> },
    { name: "Risk Analysis Agent", path: "/dashboard/risk-analysis", icon: <ShieldAlert size={17} strokeWidth={1.8} aria-hidden="true" /> },
  ];

  const recordsNavigation = [
    { name: "Research History", path: "/dashboard/history", icon: <Clock size={17} strokeWidth={1.8} aria-hidden="true" /> },
  ];

  const renderLink = (item) => (
    <NavLink
      key={item.name}
      to={item.path}
      end={item.path === "/dashboard"}
      title={item.name}
      aria-label={item.name}
      className={({ isActive }) =>
        `sidebar-link ${isActive ? "active" : ""}`
      }
    >
      <span className="sidebar-icon">{item.icon}</span>
      <span>{item.name}</span>
    </NavLink>
  );

  const handleLogoutClick = () => {
    setAccountOpen(false);
    if (onLogout) onLogout();
  };

  return (
    <div className="terminal-layout">
      <aside className="terminal-sidebar">
        <div className="sidebar-brand">
          Stock<span>ly</span>
        </div>

        <div className="sidebar-divider" />

        <nav className="sidebar-navigation" aria-label="Primary workspace navigation">
          <p className="sidebar-section-label">WORKSPACE</p>
          {workspaceNavigation.map(renderLink)}

          <p className="sidebar-section-label" style={{ marginTop: "14px" }}>AI AGENTS</p>
          {agentNavigation.map(renderLink)}

          <p className="sidebar-section-label" style={{ marginTop: "14px" }}>RECORDS</p>
          {recordsNavigation.map(renderLink)}
        </nav>

        <div className="sidebar-bottom">
          <NavLink
            to="/dashboard/settings"
            title="Settings"
            aria-label="Settings"
            className={({ isActive }) =>
              `sidebar-link ${isActive ? "active" : ""}`
            }
          >
            <span className="sidebar-icon">
              <Settings size={17} strokeWidth={1.8} aria-hidden="true" />
            </span>
            <span>Settings</span>
          </NavLink>

          <div className="sidebar-divider" />

          <div className="sidebar-account-wrap">
            {accountOpen && (
              <div className="sidebar-account-menu" role="menu">
                <button
                  type="button"
                  role="menuitem"
                  className="sidebar-menu-item"
                  onClick={handleLogoutClick}
                >
                  <LogOut size={15} strokeWidth={1.8} aria-hidden="true" />
                  <span>Logout</span>
                </button>
              </div>
            )}

            <button
              type="button"
              className="sidebar-user-trigger"
              aria-expanded={accountOpen}
              aria-haspopup="menu"
              title="Account menu"
              onClick={() => setAccountOpen((prev) => !prev)}
            >
              <div className="sidebar-avatar">
                {user?.full_name?.charAt(0).toUpperCase() || "U"}
              </div>

              <div className="sidebar-user-info">
                <strong>{user?.full_name || "User"}</strong>
                <span>Research Workspace</span>
              </div>

              <ChevronUp
                size={15}
                className={`sidebar-user-chevron ${accountOpen ? "open" : ""}`}
                aria-hidden="true"
              />
            </button>
          </div>
        </div>
      </aside>

      <div className="terminal-main">
        <header className="terminal-topbar">
          <span>STOCKLY / WORKSPACE</span>
          <span className="terminal-user-name">
            {user?.full_name}
          </span>
        </header>

        <main className="terminal-content">
          {children}
        </main>
      </div>
    </div>
  );
}

export default DashboardLayout;
