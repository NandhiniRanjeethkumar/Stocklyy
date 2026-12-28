import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import DashboardLayout from "../components/DashboardLayout";
import OrchestrationResultPanel from "../components/research/OrchestrationResultPanel";
import {
  orchestrateStockResearch,
  searchStocks,
} from "../services/authService";
import "./SupervisorAgent.css";

const MARKETS = ["NSE", "BSE", "NASDAQ", "NYSE"];
const PERIODS = ["1mo", "3mo", "6mo", "1y", "2y", "5y"];

function readSession() {
  const token = sessionStorage.getItem("access_token");
  const rawUser = sessionStorage.getItem("user");
  if (!token) return { authenticated: false, user: null };
  try {
    return { authenticated: true, user: rawUser ? JSON.parse(rawUser) : null };
  } catch {
    return { authenticated: true, user: null };
  }
}

export default function SupervisorAgent() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const [session] = useState(() => readSession());

  const querySymbol = (searchParams.get("symbol") || "").trim().toUpperCase();
  const queryMarket = (searchParams.get("market") || "").trim().toUpperCase();
  const queryName = (searchParams.get("name") || "").trim();
  const queryPeriod = (searchParams.get("period") || "").trim().toLowerCase();

  const storageKey = `stockly_supervisor_${session.user?.user_id || session.user?.email || "current"}`;
  const [saved] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem(storageKey) || "{}");
    } catch {
      return {};
    }
  });

  const [searchQuery, setSearchQuery] = useState(
    querySymbol || saved.ticker || ""
  );
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);

  const [selectedTicker, setSelectedTicker] = useState(
    querySymbol || saved.ticker || ""
  );
  const [selectedCompany, setSelectedCompany] = useState(
    queryName || saved.companyName || ""
  );
  const [market, setMarket] = useState(
    MARKETS.includes(queryMarket)
      ? queryMarket
      : MARKETS.includes(saved.market)
        ? saved.market
        : "NSE"
  );
  const [analysisPeriod, setAnalysisPeriod] = useState(
    PERIODS.includes(queryPeriod) ? queryPeriod : saved.analysisPeriod || "1y"
  );
  const [forecastHorizon, setForecastHorizon] = useState(
    saved.forecastHorizon || "1w"
  );

  const [loading, setLoading] = useState(false);
  const [statusMessage, setStatusMessage] = useState("");
  const [error, setError] = useState("");
  const [result, setResult] = useState(
    querySymbol && saved.ticker && saved.ticker !== querySymbol
      ? null
      : saved.result || null
  );
  const [panelResetKey, setPanelResetKey] = useState(0);

  const orchestrationAbortRef = useRef(null);
  const requestSeqRef = useRef(0);

  // Central reset handler: clears current page workspace & temporary sessionStorage
  // without touching authentication or saved PostgreSQL Research History.
  const clearWorkspace = useCallback(() => {
    requestSeqRef.current += 1;
    if (orchestrationAbortRef.current) {
      orchestrationAbortRef.current.abort();
      orchestrationAbortRef.current = null;
    }
    setSearchQuery("");
    setSearchResults([]);
    setSearching(false);
    setSelectedTicker("");
    setSelectedCompany("");
    setResult(null);
    setLoading(false);
    setStatusMessage("");
    setError("");
    setPanelResetKey((prev) => prev + 1);
    try {
      sessionStorage.removeItem(storageKey);
    } catch {
      // Ignore storage errors cleanly
    }
  }, [storageKey]);

  // Abort any in-flight orchestration on unmount
  useEffect(() => {
    return () => {
      requestSeqRef.current += 1;
      if (orchestrationAbortRef.current) {
        orchestrationAbortRef.current.abort();
      }
    };
  }, []);

  useEffect(() => {
    if (!session.authenticated) {
      navigate("/login", { replace: true });
    }
  }, [session.authenticated, navigate]);

  // Sync prefill if user navigates here from Watchlist with new query params
  useEffect(() => {
    if (!querySymbol) return;
    requestSeqRef.current += 1;
    if (orchestrationAbortRef.current) {
      orchestrationAbortRef.current.abort();
      orchestrationAbortRef.current = null;
    }
    setSelectedTicker(querySymbol);
    setSearchQuery(querySymbol);
    setSelectedCompany(queryName || "");
    if (MARKETS.includes(queryMarket)) setMarket(queryMarket);
    if (PERIODS.includes(queryPeriod)) setAnalysisPeriod(queryPeriod);
    setSearchResults([]);
    setResult(null);
    setLoading(false);
    setError("");
    setPanelResetKey((prev) => prev + 1);
    setStatusMessage(
      `Ready to run complete multi-agent research for ${queryName || querySymbol} (${querySymbol}${queryMarket ? ` · ${queryMarket}` : ""}).`
    );
  }, [querySymbol, queryMarket, queryName, queryPeriod]);

  // Persist Supervisor Agent state in sessionStorage (remove when cleared/empty)
  useEffect(() => {
    if (!session.authenticated) return;
    try {
      if (!selectedTicker && !result) {
        sessionStorage.removeItem(storageKey);
        return;
      }
      sessionStorage.setItem(
        storageKey,
        JSON.stringify({
          ticker: selectedTicker,
          companyName: selectedCompany,
          market,
          analysisPeriod,
          forecastHorizon,
          result,
        })
      );
    } catch {
      // Ignore storage quota errors cleanly
    }
  }, [
    session.authenticated,
    storageKey,
    selectedTicker,
    selectedCompany,
    market,
    analysisPeriod,
    forecastHorizon,
    result,
  ]);

  const logout = () => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user");
    navigate("/login", { replace: true });
  };

  const handleSearch = async () => {
    const q = searchQuery.trim();
    if (q.length < 2) {
      setError("Enter at least 2 characters to search companies or tickers.");
      return;
    }

    try {
      setSearching(true);
      setError("");
      setStatusMessage("");
      const res = await searchStocks(q);
      const list = Array.isArray(res?.results) ? res.results : [];
      setSearchResults(list);
      if (list.length === 0) {
        setStatusMessage("No matching NSE, BSE, NASDAQ or NYSE companies found.");
      }
    } catch (err) {
      if (err.response?.status === 401) {
        logout();
        return;
      }
      setError(err.response?.data?.detail || "Unable to search stocks.");
    } finally {
      setSearching(false);
    }
  };

  const handleSelectStock = (stock) => {
    const nextTicker = String(stock.ticker || "").trim().toUpperCase();
    const nextMarket = String(stock.market || "NSE").trim().toUpperCase();
    requestSeqRef.current += 1;
    if (orchestrationAbortRef.current) {
      orchestrationAbortRef.current.abort();
      orchestrationAbortRef.current = null;
    }
    setSelectedTicker(nextTicker);
    setSelectedCompany(stock.company_name || nextTicker);
    if (MARKETS.includes(nextMarket)) setMarket(nextMarket);
    setSearchQuery(nextTicker);
    setSearchResults([]);
    setResult(null);
    setLoading(false);
    setError("");
    setPanelResetKey((prev) => prev + 1);
    setStatusMessage(
      `Selected ${stock.company_name || nextTicker} (${nextTicker} · ${nextMarket}). Click Start Research to run all five agents.`
    );
  };

  const handleStartResearch = async () => {
    const tickerToRun = (selectedTicker || searchQuery).trim().toUpperCase();
    if (!tickerToRun) {
      setError("Select a company or enter a ticker symbol before starting research.");
      return;
    }

    // Cancel any previous in-flight orchestration and invalidate stale responses
    if (orchestrationAbortRef.current) {
      orchestrationAbortRef.current.abort();
    }
    const controller = new AbortController();
    orchestrationAbortRef.current = controller;
    const reqId = ++requestSeqRef.current;

    // Clear previous company results immediately so stale data is never shown while loading
    setResult(null);
    setPanelResetKey((prev) => prev + 1);
    setLoading(true);
    setError("");
    setStatusMessage(
      `Orchestrating Fundamental, Technical, News & Sentiment, Risk, and Forecast agents for ${tickerToRun}...`
    );

    try {
      const response = await orchestrateStockResearch(
        {
          ticker: tickerToRun,
          market,
          companyName: selectedCompany || null,
          analysisPeriod,
          includeForecast: true,
          forecastHorizon,
          includeNewsItems: true,
          includeRisk: true,
          persistHistory: true,
        },
        controller.signal
      );

      // Guard against stale response from an earlier request or cleared workspace
      if (reqId !== requestSeqRef.current) return;

      setSelectedTicker(tickerToRun);
      setResult(response);

      if (response?.orchestration_status === "COMPLETED") {
        setStatusMessage(
          `Complete multi-agent research finished for ${tickerToRun}.${
            response?.persistence?.persisted
              ? " Saved to Research History."
              : ""
          }`
        );
      } else if (response?.orchestration_status === "PARTIAL_SUCCESS") {
        setStatusMessage(
          `Orchestration finished with PARTIAL_SUCCESS for ${tickerToRun}. Some specialist agents were unavailable; available findings are displayed below.`
        );
      } else {
        setStatusMessage("");
        setError(
          response?.error ||
            "Multi-agent orchestration failed to return usable findings."
        );
      }
    } catch (err) {
      if (
        err?.name === "CanceledError" ||
        err?.name === "AbortError" ||
        err?.code === "ERR_CANCELED" ||
        reqId !== requestSeqRef.current
      ) {
        return;
      }

      if (err.response?.status === 401) {
        logout();
        return;
      }

      const structured = err.response?.data;
      if (
        structured &&
        typeof structured === "object" &&
        structured.agent_statuses
      ) {
        setResult(structured);
      }

      const msg =
        structured?.error ||
        structured?.detail ||
        err.message ||
        "Unable to run multi-agent orchestration.";
      setError(msg);
      setStatusMessage("");
    } finally {
      if (reqId === requestSeqRef.current) {
        setLoading(false);
        orchestrationAbortRef.current = null;
      }
    }
  };

  if (!session.authenticated) return null;

  return (
    <DashboardLayout user={session.user} onLogout={logout}>
      <div className="research-page">
        {/* Header */}
        <div className="research-heading sup-workspace-header sup-no-print">
          <div>
            <span className="research-eyebrow">
              LANGGRAPH MULTI-AGENT ORCHESTRATION
            </span>
            <h1>Supervisor Agent</h1>
            <p>
              Central AI research dashboard coordinating the Fundamental, Technical,
              News &amp; Sentiment, Risk Analysis, and Forecast agents into a single
              evidence-backed institutional equity research report.
            </p>
          </div>
        </div>

        {/* Control Bar */}
        <section className="research-panel sup-no-print">
          <div className="sup-control-bar">
            <div className="sup-field">
              <label htmlFor="supervisor-search">Company / Ticker</label>
              <div className="sup-search-row">
                <input
                  id="supervisor-search"
                  type="search"
                  autoComplete="off"
                  spellCheck="false"
                  placeholder="RELIANCE.NS, TCS.NS, AAPL, MSFT..."
                  value={searchQuery}
                  onChange={(e) => {
                    const val = e.target.value;
                    if (!val.trim()) {
                      clearWorkspace();
                      return;
                    }
                    setSearchQuery(val);
                  }}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") handleSearch();
                  }}
                />
                {searchQuery && (
                  <button
                    type="button"
                    className="sup-btn-secondary"
                    aria-label="Clear company and research results"
                    title="Clear company and research results"
                    onClick={clearWorkspace}
                  >
                    ×
                  </button>
                )}
                <button
                  type="button"
                  className="sup-btn-secondary"
                  onClick={handleSearch}
                  disabled={searching}
                >
                  {searching ? "Searching..." : "Search"}
                </button>
              </div>
            </div>

            <div className="sup-field">
              <label htmlFor="supervisor-market">Market</label>
              <select
                id="supervisor-market"
                value={market}
                onChange={(e) => setMarket(e.target.value)}
              >
                {MARKETS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>

            <div className="sup-field">
              <label htmlFor="supervisor-period">Analysis Period</label>
              <select
                id="supervisor-period"
                value={analysisPeriod}
                onChange={(e) => setAnalysisPeriod(e.target.value)}
              >
                <option value="1mo">1 Month</option>
                <option value="3mo">3 Months</option>
                <option value="6mo">6 Months</option>
                <option value="1y">1 Year</option>
                <option value="2y">2 Years</option>
                <option value="5y">5 Years</option>
              </select>
            </div>

            <div className="sup-field">
              <label htmlFor="supervisor-horizon">Forecast Horizon</label>
              <select
                id="supervisor-horizon"
                value={forecastHorizon}
                onChange={(e) => setForecastHorizon(e.target.value)}
              >
                <option value="1w">1 Week</option>
                <option value="1m">1 Month</option>
              </select>
            </div>

            <button
              type="button"
              className="sup-btn-primary"
              onClick={handleStartResearch}
              disabled={loading || !(selectedTicker || searchQuery.trim())}
            >
              {loading ? "Running Agents..." : "Start Research"}
            </button>
          </div>

          {/* Search Results */}
          {searchResults.length > 0 && (
            <div className="research-results" style={{ marginTop: "14px" }}>
              <h3>Matching Companies</h3>
              {searchResults.map((stock) => (
                <div
                  className="research-stock-result"
                  key={`${stock.ticker}-${stock.market}`}
                >
                  <div>
                    <strong>{stock.company_name}</strong>
                    <p>
                      {stock.ticker} · {stock.market}
                    </p>
                    <small>{stock.sector || "Sector unavailable"}</small>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleSelectStock(stock)}
                  >
                    Select
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Selected Stock Banner */}
          {(selectedTicker || selectedCompany) && (
            <div className="research-selected-stock" style={{ marginTop: "14px" }}>
              <div>
                <span>TARGET SECURITY</span>
                <h3>{selectedCompany || selectedTicker}</h3>
                <p>
                  {selectedTicker} · {market} · Period: {analysisPeriod} · Forecast:{" "}
                  {forecastHorizon}
                </p>
              </div>
            </div>
          )}

          {statusMessage && (
            <p className="research-success" style={{ marginTop: "12px" }}>
              {statusMessage}
            </p>
          )}
          {error && !result && (
            <p className="research-error" style={{ marginTop: "12px" }}>
              {error}
            </p>
          )}
        </section>

        {/* Main Output: Combined Research Result + Five Specialist Agent Results */}
        <OrchestrationResultPanel
          key={`${selectedTicker}-${panelResetKey}`}
          result={result}
          loading={loading}
          error={result ? error : ""}
          analysisPeriod={analysisPeriod}
          onViewHistory={() => navigate("/dashboard/history")}
        />

        {/* Research History */}
        <section className="research-panel sup-no-print">
          <h2>Research History</h2>
          <p>
            Review previously completed Supervisor Agent runs and saved equity research reports.
          </p>
          <button
            type="button"
            className="research-history-button"
            onClick={() => navigate("/dashboard/history")}
          >
            View Research History
          </button>
        </section>
      </div>
    </DashboardLayout>
  );
}
