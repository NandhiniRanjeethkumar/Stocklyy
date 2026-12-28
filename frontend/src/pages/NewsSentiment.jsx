import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import DashboardLayout from "../components/DashboardLayout";
import NewsSentimentPanel from "../components/news/NewsSentimentPanel";
import { searchStocks } from "../services/authService";
import { analyzeNewsSentiment, NEWS_WINDOW_OPTIONS } from "../services/newsSentimentService";
import { extractApiError, recordUserActivity } from "../services/technicalService";
import {
  formatSentimentLabel,
  getSentimentToneClass,
} from "../utils/newsSentimentHelpers";
import "./TechnicalAnalysis.css";
import "./Watchlist.css";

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

export default function NewsSentiment() {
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
  const [windowDays, setWindowDays] = useState(30);

  // Stock search & exchange selector
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [manualMarket, setManualMarket] = useState(initialStock.market || "NSE");

  // Backend News & Sentiment state
  const [newsData, setNewsData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");

  const cacheRef = useRef({});
  const abortRef = useRef(null);
  const reqIdRef = useRef(0);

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

  const fetchNewsSentiment = useCallback(
    async (stock, targetWindowDays, forceRefresh = false) => {
      if (!session.authenticated || !stock?.symbol) return;

      const resolvedMarket = inferMarketFromSymbol(stock.symbol, stock.market);
      const cacheKey = `${stock.symbol.toUpperCase()}::${resolvedMarket}::${targetWindowDays}`;

      if (!forceRefresh && cacheRef.current[cacheKey]) {
        setNewsData(cacheRef.current[cacheKey]);
        setErrorMsg("");
        setLoading(false);
        return;
      }

      if (abortRef.current) abortRef.current.abort();
      const controller = new AbortController();
      abortRef.current = controller;
      const reqId = ++reqIdRef.current;

      setLoading(true);
      setErrorMsg("");
      setNewsData(null);

      try {
        const res = await analyzeNewsSentiment(
          {
            symbol: stock.symbol,
            market: resolvedMarket,
            windowDays: targetWindowDays,
            maxItemsPerSource: 15,
            includeIrDiscovery: true,
          },
          controller.signal
        );
        if (reqId !== reqIdRef.current) return;
        cacheRef.current[cacheKey] = res;
        setNewsData(res);
      } catch (err) {
        if (reqId !== reqIdRef.current) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) {
          setNewsData(null);
          setErrorMsg(info.message || "Unable to retrieve news & sentiment analysis right now.");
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
    fetchNewsSentiment(selectedStock, windowDays, false);
    return () => {
      if (abortRef.current) abortRef.current.abort();
    };
  }, [selectedStock, windowDays, fetchNewsSentiment]);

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

  const meta = newsData?.metadata || {};
  const overall = newsData?.summary?.overall || {};
  const activeMarket = meta.market || selectedStock.market || "NSE";
  const overallLabel = overall.dominant_label || "UNAVAILABLE";
  const overallTone = getSentimentToneClass(overallLabel);

  const panelSelectedStock = {
    ticker: selectedStock.symbol,
    market: activeMarket,
    company_name: meta.company_name || selectedStock.company_name,
  };

  return (
    <DashboardLayout user={session.user} onLogout={handleUnauthorized}>
      <div className="ta-page">
        {/* Header Matching TechnicalAnalysis Page Layout + Back to Watchlist */}
        <header className="ta-header-card ta-simple-header">
          <div className="ta-nav-strip">
            <button
              type="button"
              className="ta-back-link"
              onClick={() => navigate("/dashboard/watchlist")}
            >
              ← Back to Watchlist
            </button>

            <div className="ta-pill-row" role="group" aria-label="News lookback window">
              <span className="ta-control-label">WINDOW</span>
              {NEWS_WINDOW_OPTIONS.map((opt) => (
                <button
                  key={opt.days}
                  type="button"
                  className={`ta-pill-btn ${windowDays === opt.days ? "active-lime" : ""}`}
                  disabled={loading}
                  onClick={() => setWindowDays(opt.days)}
                >
                  {opt.label}
                </button>
              ))}
              <button
                type="button"
                className="ta-btn-ghost"
                disabled={loading}
                onClick={() => fetchNewsSentiment(selectedStock, windowDays, true)}
              >
                {loading ? "Analyzing..." : "Refresh"}
              </button>
            </div>
          </div>

          <div className="ta-header-top">
            <div>
              <p className="ta-eyebrow">STOCKLY NEWS &amp; SENTIMENT AGENT · FINBERT NLP</p>
              <h1>
                {meta.company_name || selectedStock.company_name}{" "}
                <span className="ta-symbol-sub">({meta.symbol || selectedStock.symbol})</span>
              </h1>
              <p className="ta-lead">
                FinBERT sentiment across financial news and official exchange filings.
              </p>
            </div>

            <div className="ta-hero-price-box">
              <span className="ta-market-tag">{activeMarket}</span>
              {newsData ? (
                <>
                  <div className="ta-hero-price" style={{ fontSize: "20px", marginTop: "4px" }}>
                    <span className={`ns-sent-pill lg ${overallTone}`}>
                      {formatSentimentLabel(overallLabel)}
                    </span>
                  </div>
                  <span className="ta-muted">
                    {overall.count ?? 0} item{overall.count === 1 ? "" : "s"}
                  </span>
                </>
              ) : (
                <span className="ta-muted" style={{ marginTop: "4px" }}>
                  {loading ? "Analyzing live feeds..." : "Ready"}
                </span>
              )}
            </div>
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
                  placeholder="Switch company or ticker (e.g. RELIANCE.NS, TCS.NS, AAPL, INFY)..."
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

        {/* Dedicated News & Sentiment Body reusing NewsSentimentPanel */}
        <NewsSentimentPanel
          key={`${panelSelectedStock.ticker}::${panelSelectedStock.market}::${windowDays}`}
          selectedStock={panelSelectedStock}
          windowDays={windowDays}
          data={newsData}
          loading={loading}
          error={errorMsg}
          hideHeader={true}
          onWindowChange={setWindowDays}
          onRefresh={() => fetchNewsSentiment(selectedStock, windowDays, true)}
        />
      </div>
    </DashboardLayout>
  );
}
