
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Clock } from "lucide-react";

import DashboardLayout from "../components/DashboardLayout";
import ForecastDisclaimer from "../components/technical/ForecastDisclaimer";

import {
  downloadResearchReportMarkdown,
  getResearchHistory,
  getResearchReport,
} from "../services/authService";
import { triggerBlobDownload } from "../utils/researchReportMarkdown";
import { downloadPersistedReportPdf } from "../utils/researchReportPdf";
import { getUserActivityHistory } from "../services/technicalService";

const ACTIVITY_LABELS = {
  COMPANY_SEARCHED: "Company Searched",
  ADDED_TO_WATCHLIST: "Added to Watchlist",
  TECHNICAL_ANALYSIS_VIEWED: "Technical Analysis Viewed",
  WATCHLIST_COMPARISON_VIEWED: "Watchlist Comparison Viewed",
};

function History() {
  const navigate = useNavigate();

  const [history, setHistory] = useState([]);
  const [activities, setActivities] = useState([]);
  const [activeTab, setActiveTab] = useState("reports");
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [marketFilter, setMarketFilter] = useState("ALL");
  const [sortOrder, setSortOrder] = useState("newest");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [selectedReport, setSelectedReport] = useState(null);
  const [reportLoading, setReportLoading] = useState(false);
  const [exportingMd, setExportingMd] = useState(false);
  const [exportError, setExportError] = useState("");

  const token = sessionStorage.getItem("access_token");

  const user = JSON.parse(
    sessionStorage.getItem("user") || "null"
  );

  useEffect(() => {
    if (!token || !user) {
      navigate("/login", { replace: true });
      return;
    }

    const fetchHistory = async () => {
      try {
        setLoading(true);
        setError("");

        const [taskData, actData] = await Promise.all([
          getResearchHistory(),
          getUserActivityHistory(50).catch(() => []),
        ]);
        setHistory(Array.isArray(taskData) ? taskData : []);
        setActivities(Array.isArray(actData) ? actData : []);

      } catch (err) {
        if (err.response?.status === 401) {
          sessionStorage.removeItem("access_token");
          sessionStorage.removeItem("user");
          navigate("/login", { replace: true });
          return;
        }

        setError(
          err.response?.data?.detail ||
          "Unable to load your research history."
        );

      } finally {
        setLoading(false);
      }
    };

    fetchHistory();
  }, [navigate, token]);

  const logout = () => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user");
    navigate("/login");
  };

  const formatDate = (date) => {
    if (!date) return "Not available";

    return new Date(date).toLocaleDateString("en-IN", {
      day: "2-digit",
      month: "short",
      year: "numeric",
    });
  };

  const formatRetrievedAt = (date) => {
    if (!date) return "—";

    try {
      const formatted = new Date(date).toLocaleString("en-IN", {
        timeZone: "Asia/Kolkata",
        day: "2-digit",
        month: "short",
        year: "numeric",
        hour: "2-digit",
        minute: "2-digit",
        hour12: true,
      });
      const withUpperAmPm = formatted.replace(/\b(am|pm)\b/i, (m) =>
        m.toUpperCase()
      );
      return `${withUpperAmPm} IST`;
    } catch {
      return "—";
    }
  };

  const getStatusClass = (status) => {
    switch (status) {
      case "COMPLETED":
        return "status-completed";
      case "PROCESSING":
        return "status-processing";
      case "FAILED":
        return "status-failed";
      default:
        return "status-pending";
    }
  };

  const openReport = async (taskId) => {
    try {
      setReportLoading(true);
      setError("");

      const report = await getResearchReport(taskId);
      setSelectedReport(report);

    } catch (err) {
      setError(
        err.response?.data?.detail ||
        "Unable to open research report."
      );

    } finally {
      setReportLoading(false);
    }
  };

  if (!user) return null;

  const filteredHistory = history
    .filter((task) => {
      const q = searchQuery.toLowerCase().trim();
      const matchesQuery =
        !q ||
        task.company_name?.toLowerCase().includes(q) ||
        task.ticker?.toLowerCase().includes(q) ||
        task.market?.toLowerCase().includes(q) ||
        task.status?.toLowerCase().includes(q);
      const matchesStatus =
        statusFilter === "ALL" || task.status === statusFilter;
      const matchesMarket =
        marketFilter === "ALL" ||
        String(task.market || "").toUpperCase() === marketFilter;
      return matchesQuery && matchesStatus && matchesMarket;
    })
    .sort((a, b) => {
      const ta = new Date(a.started_at || 0).getTime();
      const tb = new Date(b.started_at || 0).getTime();
      return sortOrder === "oldest" ? ta - tb : tb - ta;
    });

  const filteredActivities = activities.filter((act) => {
    if (!searchQuery.trim()) return true;
    const q = searchQuery.toLowerCase().trim();
    const label = (ACTIVITY_LABELS[act.activity_type] || act.activity_type || "").toLowerCase();
    return (
      act.company_name?.toLowerCase().includes(q) ||
      act.ticker?.toLowerCase().includes(q) ||
      act.market?.toLowerCase().includes(q) ||
      act.watchlist_name?.toLowerCase().includes(q) ||
      label.includes(q)
    );
  });

  return (
    <DashboardLayout user={user} onLogout={logout}>
      <div className="dashboard-content">

        <div className="dashboard-heading">
          <div>
            <p className="eyebrow">YOUR WORKSPACE</p>
            <h1>Research History</h1>
            <p>
              Separate views for completed AI research reports and tracked stock activity.
            </p>
          </div>
        </div>

        {/* Section Tabs */}
        <div
          role="tablist"
          aria-label="Research History sections"
          style={{
            display: "flex",
            gap: "8px",
            marginBottom: "18px",
            flexWrap: "wrap",
          }}
        >
          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "reports"}
            onClick={() => setActiveTab("reports")}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "8px",
              padding: "9px 16px",
              borderRadius: "8px",
              fontSize: "13px",
              fontWeight: 600,
              cursor: "pointer",
              border:
                activeTab === "reports"
                  ? "1px solid rgba(198, 243, 107, 0.55)"
                  : "1px solid #1f2937",
              background: activeTab === "reports" ? "#c6f36b" : "#0f172a",
              color: activeTab === "reports" ? "#0b1220" : "#cbd5e1",
            }}
          >
            <span>Research Reports</span>
            <span
              style={{
                fontSize: "11px",
                padding: "1px 7px",
                borderRadius: "999px",
                background:
                  activeTab === "reports"
                    ? "rgba(11, 18, 32, 0.14)"
                    : "#1e293b",
                color: activeTab === "reports" ? "#0b1220" : "#94a3b8",
              }}
            >
              {history.length}
            </span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={activeTab === "activity"}
            onClick={() => setActiveTab("activity")}
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: "8px",
              padding: "9px 16px",
              borderRadius: "8px",
              fontSize: "13px",
              fontWeight: 600,
              cursor: "pointer",
              border:
                activeTab === "activity"
                  ? "1px solid rgba(56, 189, 248, 0.55)"
                  : "1px solid #1f2937",
              background:
                activeTab === "activity" ? "rgba(56, 189, 248, 0.16)" : "#0f172a",
              color: activeTab === "activity" ? "#e0f2fe" : "#cbd5e1",
            }}
          >
            <span>Activity Log</span>
            <span
              style={{
                fontSize: "11px",
                padding: "1px 7px",
                borderRadius: "999px",
                background:
                  activeTab === "activity"
                    ? "rgba(56, 189, 248, 0.2)"
                    : "#1e293b",
                color: activeTab === "activity" ? "#bae6fd" : "#94a3b8",
              }}
            >
              {activities.length}
            </span>
          </button>
        </div>

        {(history.length > 0 || activities.length > 0) && (
          <div
            className="history-search-row"
            style={{
              marginBottom: "16px",
              display: "flex",
              gap: "10px",
              flexWrap: "wrap",
              alignItems: "center",
            }}
          >
            <input
              type="search"
              autoComplete="off"
              autoCorrect="off"
              autoCapitalize="off"
              spellCheck="false"
              name="history-search"
              id="history-search"
              style={{ flex: "1 1 240px", minWidth: "200px" }}
              placeholder={
                activeTab === "reports"
                  ? "Search research reports by company name or ticker..."
                  : "Search activity log by company name or ticker..."
              }
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
            />

            {activeTab === "reports" && (
              <>
                <select
                  aria-label="Filter by status"
                  value={statusFilter}
                  onChange={(e) => setStatusFilter(e.target.value)}
                  style={{
                    height: "40px",
                    background: "#0f172a",
                    color: "#e2e8f0",
                    border: "1px solid #1f2937",
                    borderRadius: "8px",
                    padding: "0 10px",
                    fontSize: "13px",
                  }}
                >
                  <option value="ALL">All Statuses</option>
                  <option value="COMPLETED">Completed</option>
                  <option value="PENDING">Pending</option>
                  <option value="PROCESSING">Processing</option>
                  <option value="FAILED">Failed</option>
                </select>

                <select
                  aria-label="Filter by market"
                  value={marketFilter}
                  onChange={(e) => setMarketFilter(e.target.value)}
                  style={{
                    height: "40px",
                    background: "#0f172a",
                    color: "#e2e8f0",
                    border: "1px solid #1f2937",
                    borderRadius: "8px",
                    padding: "0 10px",
                    fontSize: "13px",
                  }}
                >
                  <option value="ALL">All Markets</option>
                  <option value="NSE">NSE</option>
                  <option value="BSE">BSE</option>
                  <option value="NASDAQ">NASDAQ</option>
                  <option value="NYSE">NYSE</option>
                </select>

                <select
                  aria-label="Sort by research date"
                  value={sortOrder}
                  onChange={(e) => setSortOrder(e.target.value)}
                  style={{
                    height: "40px",
                    background: "#0f172a",
                    color: "#e2e8f0",
                    border: "1px solid #1f2937",
                    borderRadius: "8px",
                    padding: "0 10px",
                    fontSize: "13px",
                  }}
                >
                  <option value="newest">Newest First</option>
                  <option value="oldest">Oldest First</option>
                </select>
              </>
            )}
          </div>
        )}

        {activeTab === "reports" && (
        <section className="research-history-section" role="tabpanel" aria-label="Research Reports">
          <div className="section-heading">
            <div>
              <h2>Research Reports</h2>
              <p>
                Your AI multi-agent research tasks and generated reports.
              </p>
            </div>

            <span className="history-count">
              {filteredHistory.length} of {history.length} Reports
            </span>
          </div>

          {loading ? (
            <div className="dashboard-message">
              Loading your research reports...
            </div>
          ) : error ? (
            <div className="dashboard-error">{error}</div>
          ) : history.length === 0 ? (
            <div className="dashboard-message">
              <h3>No research reports yet</h3>
              <p>
                Run a multi-agent analysis in Supervisor Agent to generate your first report.
              </p>
              <button onClick={() => navigate("/dashboard/supervisor")}>
                Open Supervisor Agent
              </button>
            </div>
          ) : filteredHistory.length === 0 ? (
            <div className="dashboard-message">
              <p>No research reports matching "{searchQuery}".</p>
            </div>
          ) : (
            <div className="research-table-wrapper">
              <table className="research-table">
                <thead>
                  <tr>
                    <th>Company</th>
                    <th>Market</th>
                    <th>Analysis Period</th>
                    <th>Research Date</th>
                    <th>Data Retrieved</th>
                    <th>Status</th>
                    <th>Report</th>
                  </tr>
                </thead>

                <tbody>
                  {filteredHistory.map((task) => {
                    const supervisorParams = new URLSearchParams({
                      symbol: task.ticker || "",
                      market: task.market || "NSE",
                      name: task.company_name || task.ticker || "",
                    }).toString();

                    return (
                      <tr key={task.task_id}>
                        <td>
                          <div className="company-cell">
                            <strong>{task.company_name}</strong>
                            <span>{task.ticker}</span>
                          </div>
                        </td>

                        <td>{task.market}</td>
                        <td>{task.analysis_period}</td>
                        <td>{formatDate(task.started_at)}</td>

                        <td>
                          {task.data_retrieved_at ? (
                            <div className="history-retrieval-cell">
                              <Clock size={13} className="history-retrieval-icon" />
                              <span>{formatRetrievedAt(task.data_retrieved_at)}</span>
                            </div>
                          ) : (
                            <span className="history-not-retrieved">Not Available</span>
                          )}
                        </td>

                        <td>
                          <span
                            className={`research-status ${getStatusClass(
                              task.status
                            )}`}
                          >
                            {task.status}
                          </span>
                          {task.status === "PENDING" && (
                            <div
                              style={{
                                marginTop: "4px",
                                fontSize: "11px",
                                color: "#94a3b8",
                                maxWidth: "210px",
                                lineHeight: 1.35,
                              }}
                            >
                              Legacy task placeholder — no report was generated.
                            </div>
                          )}
                        </td>

                        <td>
                          {task.status === "COMPLETED" ? (
                            <button
                              className="report-button"
                              onClick={() => openReport(task.task_id)}
                              disabled={reportLoading}
                            >
                              View Report
                            </button>
                          ) : task.status === "PENDING" ? (
                            <button
                              type="button"
                              className="report-button"
                              style={{
                                background: "#c6f36b",
                                color: "#0b1220",
                                fontWeight: 600,
                              }}
                              onClick={() =>
                                navigate(`/dashboard/supervisor?${supervisorParams}`)
                              }
                            >
                              Run in Supervisor Agent
                            </button>
                          ) : (
                            <span className="report-unavailable">
                              Not available
                            </span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </section>
        )}

        {error && !loading && activeTab === "activity" && (
          <div className="dashboard-error">{error}</div>
        )}

        {/* Recent Stock Activity (Searches, Watchlist Additions, Technical & Comparison Views) */}
        {activeTab === "activity" && (
        <section className="research-history-section" role="tabpanel" aria-label="Activity Log">
          <div className="section-heading">
            <div>
              <h2>Recent Stock Activity</h2>
              <p>
                Tracked company searches, watchlist additions, technical views, and comparisons
                (separate from AI research reports).
              </p>
            </div>

            <span className="history-count">
              {filteredActivities.length} of {activities.length} Events
            </span>
          </div>

          {loading ? (
            <div className="dashboard-message">Loading recent activity...</div>
          ) : activities.length === 0 ? (
            <div className="dashboard-message">
              <p>
                No search or watchlist activity recorded yet. Search a stock or add companies in
                Watchlist to see activity here.
              </p>
            </div>
          ) : filteredActivities.length === 0 ? (
            <div className="dashboard-message">
              <p>No activity events matching "{searchQuery}".</p>
            </div>
          ) : (
            <div className="research-table-wrapper">
              <table className="research-table">
                <thead>
                  <tr>
                    <th>Company</th>
                    <th>Ticker</th>
                    <th>Market</th>
                    <th>Activity</th>
                    <th>Watchlist</th>
                    <th>Date &amp; Time</th>
                  </tr>
                </thead>
                <tbody>
                  {filteredActivities.map((act) => (
                    <tr key={act.activity_id}>
                      <td>
                        <strong>{act.company_name}</strong>
                      </td>
                      <td>{act.ticker}</td>
                      <td>{act.market || "—"}</td>
                      <td>
                        <span className="research-status status-completed">
                          {ACTIVITY_LABELS[act.activity_type] || act.activity_type}
                        </span>
                      </td>
                      <td>{act.watchlist_name || "—"}</td>
                      <td>{formatRetrievedAt(act.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        )}

      </div>

      {selectedReport && (
        <div className="report-modal-overlay">
          <div className="report-modal">

            <button
              className="report-close"
              onClick={() => setSelectedReport(null)}
            >
              ×
            </button>

            <p className="eyebrow">
              STOCKLY RESEARCH REPORT
            </p>

            <h2>Research Report</h2>

            <p className="report-summary">
              {selectedReport.summary}
            </p>

            <div className="report-content">
              {selectedReport.report_content}
            </div>

            {(selectedReport.forecast_status === "AVAILABLE" ||
              (Array.isArray(selectedReport.forecast_points) &&
                selectedReport.forecast_points.length > 0) ||
              /\bforecast(?:ed|ing)?\s+(?:price|estimate|target|range)\b/i.test(
                `${selectedReport.summary || ""} ${selectedReport.report_content || ""}`
              )) && (
              <div style={{ marginTop: "14px" }}>
                <ForecastDisclaimer />
              </div>
            )}

            {selectedReport.limitations && (
              <div className="report-limitations">
                <h4>Limitations</h4>
                <p>{selectedReport.limitations}</p>
              </div>
            )}

            <p className="report-date">
              Created: {formatDate(selectedReport.created_at)}
            </p>

            {exportError && (
              <div className="dashboard-error" style={{ marginTop: "10px" }}>
                {exportError}
              </div>
            )}

            <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "14px" }}>
              <button
                type="button"
                className="research-history-button"
                disabled={exportingMd}
                onClick={async () => {
                  try {
                    setExportingMd(true);
                    setExportError("");
                    const { blob, filename } = await downloadResearchReportMarkdown(
                      selectedReport.task_id
                    );
                    triggerBlobDownload(blob, filename);
                  } catch (err) {
                    if (err.response?.status === 401) {
                      sessionStorage.removeItem("access_token");
                      sessionStorage.removeItem("user");
                      navigate("/login", { replace: true });
                      return;
                    }
                    setExportError(
                      err.response?.data?.detail ||
                        err.message ||
                        "Unable to download Markdown report."
                    );
                  } finally {
                    setExportingMd(false);
                  }
                }}
              >
                {exportingMd ? "Downloading..." : "Download Markdown"}
              </button>

              <button
                type="button"
                className="research-history-button"
                onClick={() => {
                  const matchingTask =
                    history.find((t) => t.task_id === selectedReport.task_id) || null;
                  downloadPersistedReportPdf(selectedReport, matchingTask);
                }}
              >
                Download PDF
              </button>
            </div>

          </div>
        </div>
      )}

    </DashboardLayout>
  );
}

export default History;
