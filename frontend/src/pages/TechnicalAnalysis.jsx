import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import DashboardLayout from "../components/DashboardLayout";
import MainStockForecastChart from "../components/technical/MainStockForecastChart";
import TechnicalInsightsCards from "../components/technical/TechnicalInsightsCards";
import { formatPrice, getCurrencySymbol } from "../components/technical/formatters";
import { searchStocks } from "../services/authService";
import {
  analyzeStockTechnicals,
  extractApiError,
  forecastStockTechnicals,
  recordUserActivity,
} from "../services/technicalService";
import "./TechnicalAnalysis.css";

const QUICK_STOCKS = [
  { symbol: "RELIANCE.NS", market: "NSE", company_name: "Reliance Industries Ltd" },
  { symbol: "TCS.NS", market: "NSE", company_name: "Tata Consultancy Services Ltd" },
  { symbol: "INFY.NS", market: "NSE", company_name: "Infosys Ltd" },
  { symbol: "HDFCBANK.NS", market: "NSE", company_name: "HDFC Bank Ltd" },
  { symbol: "AAPL", market: "NASDAQ", company_name: "Apple Inc." },
];

const LOOKBACK_PERIODS = ["1y", "2y", "5y"];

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

export default function TechnicalAnalysis() {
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
  const [period, setPeriod] = useState("2y");
  const [horizon, setHorizon] = useState("1w");

  // Search & Direct Symbol Entry
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [manualMarket, setManualMarket] = useState(initialStock.market || "NSE");

  // Backend Analysis State
  const [analysis, setAnalysis] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorInfo, setErrorInfo] = useState(null);

  // Backend Probabilistic Forecast State (independent from historical series so switching 1W/1M preserves historical)
  const [forecast, setForecast] = useState(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [forecastError, setForecastError] = useState(null);

  const analysisCacheRef = useRef({});
  const forecastCacheRef = useRef({});
  const abortRef = useRef(null);
  const forecastAbortRef = useRef(null);
  const requestIdRef = useRef(0);
  const forecastReqIdRef = useRef(0);
  const loggedViewKeyRef = useRef("");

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

  const fetchAnalysis = useCallback(
    async (stock, targetPeriod, forceRefresh = false) => {
      if (!session.authenticated || !stock?.symbol) return;

      const resolvedMarket = inferMarketFromSymbol(stock.symbol, stock.market);
      const cacheKey = `${stock.symbol.toUpperCase()}::${resolvedMarket}::${targetPeriod}`;
      if (!forceRefresh && analysisCacheRef.current[cacheKey]) {
        setAnalysis(analysisCacheRef.current[cacheKey]);
        setErrorInfo(null);
        setLoading(false);
        return;
      }

      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      const reqId = ++requestIdRef.current;

      setLoading(true);
      setErrorInfo(null);

      try {
        const res = await analyzeStockTechnicals(
          {
            symbol: stock.symbol,
            market: resolvedMarket,
            period: targetPeriod,
            includeSeries: true,
          },
          controller.signal
        );
        if (reqId !== requestIdRef.current) return;
        analysisCacheRef.current[cacheKey] = res;
        setAnalysis(res);
        const viewKey = `${res?.metadata?.symbol || stock.symbol}::${res?.metadata?.market || resolvedMarket}`;
        if (loggedViewKeyRef.current !== viewKey) {
          loggedViewKeyRef.current = viewKey;
          recordUserActivity({
            activity_type: "TECHNICAL_ANALYSIS_VIEWED",
            company_name: res?.metadata?.company_name || stock.company_name,
            ticker: res?.metadata?.symbol || stock.symbol,
            market: res?.metadata?.market || resolvedMarket,
          });
        }
      } catch (err) {
        if (reqId !== requestIdRef.current) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) {
          setAnalysis(null);
          setErrorInfo(info);
        }
      } finally {
        if (reqId === requestIdRef.current) {
          setLoading(false);
        }
      }
    },
    [session.authenticated, handleUnauthorized]
  );

  const fetchForecast = useCallback(
    async (stock, targetHorizon, targetPeriod, forceRefresh = false) => {
      if (!session.authenticated || !stock?.symbol) return;

      const resolvedMarket = inferMarketFromSymbol(stock.symbol, stock.market);
      // Forecast fit requires >=252 bars for 1m; use at least 2y when caller picked 1y
      const fitPeriod = targetPeriod === "1y" ? "2y" : targetPeriod;
      const cacheKey = `${stock.symbol.toUpperCase()}::${resolvedMarket}::${fitPeriod}::${targetHorizon}`;
      if (!forceRefresh && forecastCacheRef.current[cacheKey]) {
        setForecast(forecastCacheRef.current[cacheKey]);
        setForecastError(null);
        setForecastLoading(false);
        return;
      }

      if (forecastAbortRef.current) forecastAbortRef.current.abort();
      const controller = new AbortController();
      forecastAbortRef.current = controller;
      const reqId = ++forecastReqIdRef.current;

      setForecastLoading(true);
      setForecastError(null);
      setForecast((prev) =>
        prev?.metadata?.symbol?.toUpperCase() === stock.symbol.toUpperCase() ? prev : null
      );

      try {
        const res = await forecastStockTechnicals(
          {
            symbol: stock.symbol,
            market: resolvedMarket,
            horizon: targetHorizon,
            period: fitPeriod,
            historyLimit: 252,
          },
          controller.signal
        );
        if (reqId !== forecastReqIdRef.current) return;
        forecastCacheRef.current[cacheKey] = res;
        setForecast(res);
      } catch (err) {
        if (reqId !== forecastReqIdRef.current) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) {
          setForecast(null);
          setForecastError(info.message);
        }
      } finally {
        if (reqId === forecastReqIdRef.current) {
          setForecastLoading(false);
        }
      }
    },
    [session.authenticated, handleUnauthorized]
  );

  useEffect(() => {
    fetchAnalysis(selectedStock, period, false);
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [selectedStock, period, fetchAnalysis]);

  useEffect(() => {
    fetchForecast(selectedStock, horizon, period, false);
    return () => {
      if (forecastAbortRef.current) forecastAbortRef.current.abort();
    };
  }, [selectedStock, horizon, period, fetchForecast]);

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

  const handleSelectStock = (stock, fromSearch = false) => {
    const rawSym = stock.ticker || stock.symbol;
    const market = inferMarketFromSymbol(rawSym, stock.market);
    const next = {
      symbol: rawSym.trim().toUpperCase(),
      market,
      company_name: stock.company_name || stock.name || rawSym,
    };
    if (fromSearch) {
      recordUserActivity({
        activity_type: "COMPANY_SEARCHED",
        company_name: next.company_name,
        ticker: next.symbol,
        market: next.market,
      });
    }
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

  const meta = analysis?.metadata;
  const latest = analysis?.latest_market_values;
  const activeMarket = meta?.market || selectedStock.market || "NSE";
  const ccy = getCurrencySymbol(activeMarket);

  return (
    <DashboardLayout user={session.user} onLogout={handleUnauthorized}>
      <div className="ta-page">
        {/* Clean Simplified Header + Back to Watchlist */}
        <header className="ta-header-card ta-simple-header">
          <div className="ta-nav-strip">
            <button
              type="button"
              className="ta-back-link"
              onClick={() => navigate("/dashboard/watchlist")}
            >
              ← Back to Watchlist
            </button>
            <div className="ta-pill-row">
              <span className="ta-control-label">HISTORY</span>
              {LOOKBACK_PERIODS.map((p) => (
                <button
                  key={p}
                  type="button"
                  className={`ta-pill-btn ${period === p ? "active-lime" : ""}`}
                  onClick={() => setPeriod(p)}
                >
                  {p.toUpperCase()}
                </button>
              ))}
              <button
                type="button"
                className="ta-btn-ghost"
                onClick={() => {
                  fetchAnalysis(selectedStock, period, true);
                  fetchForecast(selectedStock, horizon, period, true);
                }}
                disabled={loading || forecastLoading}
              >
                {loading || forecastLoading ? "Loading..." : "Refresh"}
              </button>
            </div>
          </div>

          <div className="ta-header-top">
            <div>
              <p className="ta-eyebrow">STOCKLY TECHNICAL &amp; FORECAST AGENT</p>
              <h1>
                {meta?.company_name || selectedStock.company_name}{" "}
                <span className="ta-symbol-sub">({meta?.symbol || selectedStock.symbol})</span>
              </h1>
              <p className="ta-lead">
                Continuous adjusted historical price trajectory, expanding 80% / 95% probabilistic
                forecast intervals, and plain-English technical insights.
              </p>
            </div>

            {latest && (
              <div className="ta-hero-price-box">
                <span className="ta-market-tag">{activeMarket}</span>
                <div className="ta-hero-price">
                  {ccy}
                  {formatPrice(latest.close, activeMarket)}
                </div>
                <span className="ta-muted">
                  Latest bar: {latest.date} · {meta?.freshness_status || "verified"}
                </span>
              </div>
            )}
          </div>

          {/* Search & Quick Switch */}
          <div className="ta-search-bar-row" style={{ paddingBottom: "18px" }}>
            <form onSubmit={handleManualSubmit} className="ta-search-form">
              <div className="ta-search-input-wrap">
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => {
                    const val = e.target.value;
                    setSearchQuery(val);
                    if (val.trim().length < 2) setSearchResults([]);
                  }}
                  placeholder="Switch company or ticker (e.g. RELIANCE.NS, TCS.NS, AAPL)..."
                  aria-label="Search stock symbol"
                />
                {searching && <span className="ta-search-status">Searching...</span>}
                {displayedSearchResults.length > 0 && (
                  <div className="ta-search-dropdown">
                    {displayedSearchResults.map((s) => {
                      const sym = s.ticker || s.symbol;
                      const mkt = s.market || s.exchange || "NSE";
                      return (
                        <button
                          key={`${mkt}-${sym}`}
                          type="button"
                          className="ta-search-option"
                          onClick={() => handleSelectStock({ ...s, symbol: sym, market: mkt }, true)}
                        >
                          <div>
                            <strong>{sym}</strong>
                            <span className="ta-muted"> · {s.company_name || s.name}</span>
                          </div>
                          <span className="ta-rel-tag">{mkt}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
              <select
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
                className="ta-btn-lime"
                disabled={!searchQuery.trim() || loading}
              >
                Analyze
              </button>
            </form>

            <div className="ta-quick-chips">
              {QUICK_STOCKS.map((q) => {
                const isActive =
                  selectedStock.symbol.toUpperCase() === q.symbol.toUpperCase() &&
                  selectedStock.market === q.market;
                return (
                  <button
                    key={`${q.market}-${q.symbol}`}
                    type="button"
                    className={`ta-pill-btn ${isActive ? "active" : ""}`}
                    onClick={() => handleSelectStock(q)}
                  >
                    {q.symbol}
                  </button>
                );
              })}
            </div>
          </div>
        </header>

        {/* Loading / Honest Error States */}
        {loading && !analysis && (
          <div className="ta-section-card ta-loading-card">
            Retrieving verified historical market data for <strong>{selectedStock.symbol}</strong>...
          </div>
        )}

        {errorInfo && (
          <div className="ta-section-card">
            <div className="ta-alert-banner error">
              <strong>
                {errorInfo.code === "PROVIDER_ERROR" || errorInfo.status === 502
                  ? "Market Data Provider Unavailable:"
                  : "Unable to Complete Analysis:"}
              </strong>{" "}
              {errorInfo.message}
            </div>
            <p className="ta-muted ta-top-gap">
              No fallback or mock prices are shown when live provider verification fails.
            </p>
            <button
              type="button"
              className="ta-btn-lime ta-top-gap"
              onClick={() => {
                fetchAnalysis(selectedStock, period, true);
                fetchForecast(selectedStock, horizon, period, true);
              }}
            >
              Retry Request
            </button>
          </div>
        )}

        {/* Validation Warnings (e.g. Task 12.28 trailing NaN row safely excluded) */}
        {analysis &&
          Array.isArray(meta?.validation_warnings) &&
          meta.validation_warnings.length > 0 && (
            <div className="ta-alert-banner warning">
              <strong>Data Quality Notice:</strong> {meta.validation_warnings.join(" | ")}
            </div>
          )}

        {/* Single Continuous Historical + Probabilistic Forecast Graph */}
        {analysis && (
          <>
            <MainStockForecastChart
              key={`${meta?.symbol}-${period}`}
              analysis={analysis}
              forecast={forecast}
              forecastLoading={forecastLoading}
              forecastError={forecastError}
              horizon={horizon}
              onHorizonChange={setHorizon}
            />

            {/* Plain-English Insights + Forecast Metrics + Collapsible View Technical Details */}
            <TechnicalInsightsCards
              analysis={analysis}
              forecast={forecast}
              horizon={horizon}
            />
          </>
        )}
      </div>
    </DashboardLayout>
  );
}
