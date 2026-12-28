import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import DashboardLayout from "../components/DashboardLayout";
import RiskAnalysisPanel from "../components/risk/RiskAnalysisPanel";
import { searchStocks } from "../services/authService";
import {
  analyzeStockRisk,
  RISK_HORIZON_OPTIONS,
  RISK_LOOKBACK_PERIODS,
  runCrossAgentRiskCheck,
} from "../services/riskService";
import { extractApiError } from "../services/technicalService";
import { getRiskLevelMeta } from "../utils/riskAnalysisHelpers";
import "./TechnicalAnalysis.css";
import "./RiskAnalysis.css";

const QUICK_STOCKS = [
  { symbol: "RELIANCE.NS", market: "NSE", company_name: "Reliance Industries Ltd" },
  { symbol: "TCS.NS", market: "NSE", company_name: "Tata Consultancy Services Ltd" },
  { symbol: "INFY.NS", market: "NSE", company_name: "Infosys Ltd" },
  { symbol: "HDFCBANK.NS", market: "NSE", company_name: "HDFC Bank Ltd" },
  { symbol: "AAPL", market: "NASDAQ", company_name: "Apple Inc." },
];

function inferMarketFromSymbol(symbol, explicitMarket) {
  if (explicitMarket) return explicitMarket.trim().toUpperCase();
  const upper = (symbol || "").trim().toUpperCase();
  if (upper.endsWith(".NS")) return "NSE";
  if (upper.endsWith(".BO")) return "BSE";
  return "NSE";
}

function readStoredSession() {
  const token = sessionStorage.getItem("access_token");
  const rawUser = sessionStorage.getItem("user");
  if (!token) return { authenticated: false, user: null };
  try {
    return { authenticated: true, user: rawUser ? JSON.parse(rawUser) : null };
  } catch {
    return { authenticated: true, user: null };
  }
}

export default function RiskAnalysis() {
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const [session] = useState(() => readStoredSession());

  const initialStock = (() => {
    const qSymbol = (searchParams.get("symbol") || "").trim().toUpperCase();
    const qMarket = (searchParams.get("market") || "").trim().toUpperCase();
    const qName = (searchParams.get("name") || "").trim();
    if (qSymbol) {
      return {
        symbol: qSymbol,
        market: inferMarketFromSymbol(qSymbol, qMarket),
        company_name: qName || qSymbol,
      };
    }
    return QUICK_STOCKS[0];
  })();

  const [selectedStock, setSelectedStock] = useState(initialStock);
  const [horizon, setHorizon] = useState("1m");
  const [period, setPeriod] = useState("2y");

  // Search & exchange selector
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [manualMarket, setManualMarket] = useState(initialStock.market || "NSE");

  // Risk API & optional cross-agent Devil's Advocate state
  const [riskData, setRiskData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [crossAgentLoading, setCrossAgentLoading] = useState(false);
  const [crossAgentError, setCrossAgentError] = useState("");

  const cacheRef = useRef({});
  const abortRef = useRef(null);
  const crossAbortRef = useRef(null);
  const reqIdRef = useRef(0);
  const crossReqIdRef = useRef(0);

  const handleUnauthorized = useCallback(() => {
    sessionStorage.removeItem("access_token");
    sessionStorage.removeItem("user");
    navigate("/login", { replace: true });
  }, [navigate]);

  useEffect(() => {
    if (!session.authenticated) {
      navigate("/login", { replace: true });
    }
  }, [session.authenticated, navigate]);

  const fetchRiskAnalysis = useCallback(
    async (stock, targetHorizon, targetPeriod, forceRefresh = false) => {
      if (!session.authenticated || !stock?.symbol) return;

      const resolvedMarket = inferMarketFromSymbol(stock.symbol, stock.market);
      const cacheKey = `${stock.symbol.toUpperCase()}::${resolvedMarket}::${targetHorizon}::${targetPeriod}`;

      if (abortRef.current) abortRef.current.abort();
      if (crossAbortRef.current) crossAbortRef.current.abort();
      crossReqIdRef.current += 1;
      setCrossAgentLoading(false);

      if (!forceRefresh && cacheRef.current[cacheKey]) {
        reqIdRef.current += 1;
        setRiskData(cacheRef.current[cacheKey]);
        setErrorMsg("");
        setCrossAgentError("");
        setLoading(false);
        return;
      }

      const controller = new AbortController();
      abortRef.current = controller;
      const reqId = ++reqIdRef.current;

      setLoading(true);
      setErrorMsg("");
      setCrossAgentError("");
      setRiskData(null);

      try {
        const res = await analyzeStockRisk(
          {
            symbol: stock.symbol,
            market: resolvedMarket,
            horizon: targetHorizon,
            period: targetPeriod,
          },
          controller.signal
        );
        if (reqId !== reqIdRef.current) return;
        cacheRef.current[cacheKey] = res;
        setRiskData(res);
      } catch (err) {
        if (reqId !== reqIdRef.current) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) {
          setRiskData(null);
          setErrorMsg(info.message || "Unable to retrieve Risk Analysis right now.");
        }
      } finally {
        if (reqId === reqIdRef.current) {
          setLoading(false);
        }
      }
    },
    [session.authenticated, handleUnauthorized]
  );

  useEffect(() => {
    fetchRiskAnalysis(selectedStock, horizon, period, false);
    return () => {
      if (abortRef.current) abortRef.current.abort();
      if (crossAbortRef.current) crossAbortRef.current.abort();
    };
  }, [selectedStock, horizon, period, fetchRiskAnalysis]);

  const handleRunCrossAgentCheck = async () => {
    if (!session.authenticated || !selectedStock?.symbol) return;
    if (crossAbortRef.current) crossAbortRef.current.abort();
    const controller = new AbortController();
    crossAbortRef.current = controller;
    const crossReqId = ++crossReqIdRef.current;
    const activeReqId = reqIdRef.current;

    const resolvedMarket = inferMarketFromSymbol(selectedStock.symbol, selectedStock.market);
    const cacheKey = `${selectedStock.symbol.toUpperCase()}::${resolvedMarket}::${horizon}::${period}`;
    setCrossAgentLoading(true);
    setCrossAgentError("");

    try {
      const orch = await runCrossAgentRiskCheck(
        {
          symbol: selectedStock.symbol,
          market: resolvedMarket,
          horizon,
          period,
        },
        controller.signal
      );

      if (crossReqId !== crossReqIdRef.current || activeReqId !== reqIdRef.current) return;

      if (orch?.risk_analysis && orch.risk_analysis.success) {
        const enriched = {
          ...orch.risk_analysis,
          devils_advocate: orch.devils_advocate || orch.risk_analysis.devils_advocate,
        };
        cacheRef.current[cacheKey] = enriched;
        setRiskData(enriched);
      } else if (orch?.devils_advocate) {
        setRiskData((prev) => {
          if (!prev) return prev;
          const updated = { ...prev, devils_advocate: orch.devils_advocate };
          cacheRef.current[cacheKey] = updated;
          return updated;
        });
      } else {
        setCrossAgentError("Cross-agent check returned no usable Risk/Devil's Advocate update.");
      }
    } catch (err) {
      if (crossReqId !== crossReqIdRef.current || activeReqId !== reqIdRef.current) return;
      const info = extractApiError(err, handleUnauthorized);
      if (!info.canceled) {
        setCrossAgentError(info.message || "Cross-agent check failed.");
      }
    } finally {
      if (crossReqId === crossReqIdRef.current && activeReqId === reqIdRef.current) {
        setCrossAgentLoading(false);
      }
    }
  };

  // Debounced stock search dropdown
  useEffect(() => {
    const q = searchQuery.trim();
    if (q.length < 2) return undefined;
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const data = await searchStocks(q);
        setSearchResults(Array.isArray(data?.results) ? data.results : []);
      } catch {
        setSearchResults([]);
      } finally {
        setSearching(false);
      }
    }, 240);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const displayedSearchResults = searchQuery.trim().length >= 2 ? searchResults : [];

  const handleSelectStock = (stock) => {
    const rawSym = stock.ticker || stock.symbol;
    const market = inferMarketFromSymbol(rawSym, stock.market);
    const next = {
      symbol: rawSym.trim().toUpperCase(),
      market,
      company_name: stock.company_name || stock.name || rawSym,
    };
    setSelectedStock(next);
    setManualMarket(market);
    setSearchParams({ symbol: next.symbol, market: next.market, name: next.company_name });
    setSearchQuery("");
    setSearchResults([]);
  };

  const handleManualSubmit = (e) => {
    e.preventDefault();
    const cleaned = searchQuery.trim().toUpperCase();
    if (!cleaned) return;
    handleSelectStock({
      symbol: cleaned,
      market: inferMarketFromSymbol(cleaned, manualMarket),
      company_name: cleaned,
    });
  };

  if (!session.authenticated) return null;

  const meta = riskData?.metadata || {};
  const activeMarket = meta.market || selectedStock.market || "NSE";
  const riskMeta = getRiskLevelMeta(riskData?.overall_risk_level);

  return (
    <DashboardLayout user={session.user} onLogout={handleUnauthorized}>
      <div className="rx-page">
        <header className="rx-header">
          <div className="rx-header-top">
            <div className="rx-identity">
              <div className="rx-title-line">
                <h1>{meta.company_name || selectedStock.company_name}</h1>
                <span className="rx-ticker-tag">{meta.symbol || selectedStock.symbol}</span>
                <span className="rx-market-chip">{activeMarket}</span>
                {riskData && (
                  <span className={`rx-risk-pill ${riskMeta.tone}`}>
                    <i className="rx-status-dot" />
                    {riskMeta.label}
                  </span>
                )}
              </div>
              <div className="rx-meta-line">
                <button
                  type="button"
                  className="rx-back-link"
                  onClick={() => navigate("/dashboard")}
                >
                  &larr; Dashboard
                </button>
                {riskData && meta.latest_bar_date && (
                  <>
                    <span className="rx-meta-sep">&middot;</span>
                    <span>Updated {meta.latest_bar_date}</span>
                  </>
                )}
              </div>
            </div>

            <form onSubmit={handleManualSubmit} className="rx-search-group">
              <div className="rx-search-wrap">
                <input
                  id="risk-stock-search"
                  name="riskStockSearch"
                  type="text"
                  value={searchQuery}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSearchQuery(val);
                    if (val.trim().length < 2) setSearchResults([]);
                  }}
                  placeholder="Search ticker (e.g. RELIANCE.NS, AAPL)..."
                  aria-label="Search stock symbol"
                />
                {searching && <span className="rx-search-status">Searching...</span>}
                {displayedSearchResults.length > 0 && (
                  <div className="rx-search-dropdown">
                    {displayedSearchResults.map((s) => {
                      const sym = s.ticker || s.symbol;
                      const mkt = s.market || s.exchange || "NSE";
                      return (
                        <button
                          key={`${mkt}-${sym}`}
                          type="button"
                          className="rx-search-option"
                          onClick={() => handleSelectStock({ ...s, symbol: sym, market: mkt })}
                        >
                          <span className="rx-opt-main">
                            <strong>{sym}</strong>
                            <span className="rx-opt-name">{s.company_name || s.name}</span>
                          </span>
                          <span className="rx-opt-mkt">{mkt}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
              <select
                id="risk-market-select"
                name="riskMarket"
                value={manualMarket}
                onChange={(e) => setManualMarket(e.target.value)}
                aria-label="Exchange override"
              >
                <option value="NSE">NSE</option>
                <option value="BSE">BSE</option>
                <option value="NASDAQ">NASDAQ</option>
                <option value="NYSE">NYSE</option>
              </select>
              <button
                type="submit"
                className="rx-btn-primary"
                disabled={!searchQuery.trim() || loading}
              >
                Analyze
              </button>
            </form>
          </div>

          <div className="rx-header-controls">
            <div className="rx-pill-tabs" role="tablist" aria-label="Quick stock switcher">
              {QUICK_STOCKS.map((q) => {
                const isActive =
                  selectedStock.symbol.toUpperCase() === q.symbol.toUpperCase() &&
                  selectedStock.market === q.market;
                return (
                  <button
                    key={`${q.market}-${q.symbol}`}
                    type="button"
                    role="tab"
                    aria-selected={isActive}
                    className={`rx-pill-tab ${isActive ? "active" : ""}`}
                    onClick={() => handleSelectStock(q)}
                  >
                    {q.symbol}
                  </button>
                );
              })}
            </div>

            <div className="rx-seg-group" role="group" aria-label="Risk analysis horizon and lookback controls">
              <div className="rx-segmented" aria-label="Forecast horizon">
                <span className="rx-seg-label">HORIZON</span>
                {RISK_HORIZON_OPTIONS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    className={`rx-seg-btn ${horizon === opt.value ? "active" : ""}`}
                    disabled={loading}
                    onClick={() => setHorizon(opt.value)}
                    title={opt.label}
                  >
                    {opt.value.toUpperCase()}
                  </button>
                ))}
              </div>

              <div className="rx-segmented" aria-label="Historical lookback">
                <span className="rx-seg-label">LOOKBACK</span>
                {RISK_LOOKBACK_PERIODS.map((opt) => (
                  <button
                    key={opt.value}
                    type="button"
                    className={`rx-seg-btn ${period === opt.value ? "active" : ""}`}
                    disabled={loading}
                    onClick={() => setPeriod(opt.value)}
                    title={opt.label}
                  >
                    {opt.value.toUpperCase()}
                  </button>
                ))}
              </div>

              <button
                type="button"
                className="rx-btn-secondary"
                disabled={loading}
                onClick={() => fetchRiskAnalysis(selectedStock, horizon, period, true)}
              >
                {loading ? "Refreshing..." : "Refresh"}
              </button>
            </div>
          </div>
        </header>

        <RiskAnalysisPanel
          data={riskData}
          loading={loading}
          error={errorMsg}
          crossAgentLoading={crossAgentLoading}
          crossAgentError={crossAgentError}
          onRunCrossAgentCheck={handleRunCrossAgentCheck}
          onRetry={() => fetchRiskAnalysis(selectedStock, horizon, period, true)}
        />
      </div>
    </DashboardLayout>
  );
}
