import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Landmark,
  LineChart,
  Newspaper,
  ShieldAlert,
  Sparkles,
  Trash2,
  TrendingUp,
} from "lucide-react";
import DashboardLayout from "../components/DashboardLayout";
import MultiStockForecastComparisonChart from "../components/technical/MultiStockForecastComparisonChart";
import {
  formatPrice,
  formatSignedPct,
  getCurrencySymbol,
} from "../components/technical/formatters";
import {
  addWatchlistCompany,
  compareWatchlist,
  createWatchlist,
  deleteWatchlist,
  extractApiError,
  forecastStockTechnicals,
  listWatchlists,
  recordUserActivity,
  removeWatchlistCompany,
  renameWatchlist,
  searchStocks,
} from "../services/technicalService";
import {
  HISTORICAL_RANGE_OPTIONS,
  mapUiRangeToBackendPeriod,
  needsComparisonBackendFetch,
} from "../utils/comparisonPeriod";
import {
  isCompanyAlreadyInWatchlist,
  MIN_SEARCH_QUERY_LEN,
  normalizeSearchResultsPayload,
} from "../utils/watchlistSearch";
import "./Watchlist.css";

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

export default function Watchlist() {
  const navigate = useNavigate();
  const [session] = useState(() => readSession());

  const [watchlists, setWatchlists] = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [selectedId, setSelectedId] = useState(null);

  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);

  const [renaming, setRenaming] = useState(false);
  const [renameInput, setRenameInput] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);

  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // Search -> Select Company -> Target Watchlist -> Add to Watchlist
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [searchCompletedQuery, setSearchCompletedQuery] = useState("");
  const [pickedCompany, setPickedCompany] = useState(null);
  const [targetWatchlistId, setTargetWatchlistId] = useState("");

  const [manualOpen, setManualOpen] = useState(false);
  const [manualTicker, setManualTicker] = useState("");
  const [manualMarket, setManualMarket] = useState("NSE");
  const [manualCompany, setManualCompany] = useState("");

  const [filterQuery, setFilterQuery] = useState("");
  const [busyKey, setBusyKey] = useState("");
  const [feedback, setFeedback] = useState({ type: "", text: "" });

  // Multi-company selection for forecast comparison graph
  const [selectedCompareTickers, setSelectedCompareTickers] = useState([]);
  const [historicalRange, setHistoricalRange] = useState("1y");
  const [forecastHorizon, setForecastHorizon] = useState("1w");
  const [showComparePanel, setShowComparePanel] = useState(false);
  const [comparison, setComparison] = useState(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState("");
  const [forecastsByTicker, setForecastsByTicker] = useState({});

  const compareAbortRef = useRef(null);
  const compareReqIdRef = useRef(0);
  const forecastReqIdRef = useRef(0);
  const searchAbortRef = useRef(null);
  const searchReqIdRef = useRef(0);
  const comparisonRef = useRef(null);
  const selectedWatchlistRef = useRef(null);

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

  const fetchWatchlists = useCallback(
    async (preferId = null) => {
      setLoadingList(true);
      try {
        const list = await listWatchlists();
        const items = Array.isArray(list) ? list : [];
        setWatchlists(items);
        setSelectedId((prev) => {
          if (preferId && items.some((w) => w.watchlist_id === preferId)) return preferId;
          if (prev && items.some((w) => w.watchlist_id === prev)) return prev;
          return items[0]?.watchlist_id || null;
        });
      } catch (err) {
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) setFeedback({ type: "error", text: info.message });
      } finally {
        setLoadingList(false);
      }
    },
    [handleUnauthorized]
  );

  useEffect(() => {
    if (!session.authenticated) return undefined;
    let active = true;
    listWatchlists()
      .then((list) => {
        if (!active) return;
        const items = Array.isArray(list) ? list : [];
        setWatchlists(items);
        const firstId = items[0]?.watchlist_id || null;
        setSelectedId((prev) =>
          prev && items.some((w) => w.watchlist_id === prev) ? prev : firstId
        );
        setTargetWatchlistId((prev) => prev || firstId || "");
      })
      .catch((err) => {
        if (!active) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) setFeedback({ type: "error", text: info.message });
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, [session.authenticated, handleUnauthorized]);

  // Debounced stock discovery search with cancellation & error/empty states
  useEffect(() => {
    const q = searchQuery.trim();
    if (searchAbortRef.current) {
      searchAbortRef.current.abort();
      searchAbortRef.current = null;
    }
    if (q.length < MIN_SEARCH_QUERY_LEN) {
      return undefined;
    }

    const controller = new AbortController();
    searchAbortRef.current = controller;
    const reqId = ++searchReqIdRef.current;

    const timer = setTimeout(async () => {
      setSearching(true);
      setSearchError("");
      try {
        const data = await searchStocks(q, controller.signal);
        if (reqId !== searchReqIdRef.current) return;
        setSearchResults(normalizeSearchResultsPayload(data));
        setSearchCompletedQuery(q);
      } catch (err) {
        if (reqId !== searchReqIdRef.current) return;
        const info = extractApiError(err, handleUnauthorized);
        if (!info.canceled) {
          setSearchResults([]);
          setSearchCompletedQuery(q);
          setSearchError(info.message || "Unable to search companies right now.");
        }
      } finally {
        if (reqId === searchReqIdRef.current) {
          setSearching(false);
        }
      }
    }, 240);

    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [searchQuery, handleUnauthorized]);

  const trimmedSearchQuery = searchQuery.trim();
  const hasMinSearchLength = trimmedSearchQuery.length >= MIN_SEARCH_QUERY_LEN;
  const displayedSearchResults = hasMinSearchLength ? searchResults : [];
  const showEmptySearchState =
    hasMinSearchLength &&
    !searching &&
    !searchError &&
    searchCompletedQuery === trimmedSearchQuery &&
    displayedSearchResults.length === 0;

  const selectedWatchlist = useMemo(
    () => watchlists.find((w) => w.watchlist_id === selectedId) || null,
    [watchlists, selectedId]
  );

  useEffect(() => {
    comparisonRef.current = comparison;
  }, [comparison]);

  useEffect(() => {
    selectedWatchlistRef.current = selectedWatchlist;
  }, [selectedWatchlist]);

  const effectiveTargetWatchlistId = targetWatchlistId || selectedId || "";
  const effectiveTargetWatchlist = useMemo(
    () =>
      watchlists.find((w) => w.watchlist_id === effectiveTargetWatchlistId) ||
      selectedWatchlist,
    [watchlists, effectiveTargetWatchlistId, selectedWatchlist]
  );

  // Fetch forecasts for selected comparison tickers whenever horizon changes (preserves historical data)
  const fetchSelectedForecasts = useCallback(
    async (tickersToFetch, targetHorizon, itemsOverride = null) => {
      if (!tickersToFetch.length) return;
      const reqId = ++forecastReqIdRef.current;

      const marketByTicker = {};
      const itemSources = [
        ...(Array.isArray(comparisonRef.current?.normalised_series)
          ? comparisonRef.current.normalised_series
          : []),
        ...(Array.isArray(comparisonRef.current?.companies)
          ? comparisonRef.current.companies
          : []),
        ...(Array.isArray(selectedWatchlistRef.current?.items)
          ? selectedWatchlistRef.current.items
          : []),
        ...(Array.isArray(itemsOverride) ? itemsOverride : []),
      ];
      for (const entry of itemSources) {
        if (entry?.ticker && entry?.market) {
          marketByTicker[String(entry.ticker).toUpperCase()] = String(entry.market).toUpperCase();
        }
      }

      setForecastsByTicker((prev) => {
        const next = { ...prev };
        for (const t of tickersToFetch) {
          next[t] = { ...(next[t] || {}), loading: true, error: null };
        }
        return next;
      });

      const results = await Promise.allSettled(
        tickersToFetch.map((t) =>
          forecastStockTechnicals({
            symbol: t,
            market: marketByTicker[String(t).toUpperCase()] || null,
            horizon: targetHorizon,
            period: "2y",
            historyLimit: 252,
          })
        )
      );

      if (reqId !== forecastReqIdRef.current) return;
      const nextState = {};
      tickersToFetch.forEach((ticker, idx) => {
        const outcome = results[idx];
        if (outcome.status === "fulfilled" && outcome.value?.forecast_status === "AVAILABLE") {
          nextState[ticker] = { loading: false, error: null, data: outcome.value };
        } else if (outcome.status === "fulfilled") {
          nextState[ticker] = {
            loading: false,
            error: outcome.value?.error || "Forecast unavailable",
            data: null,
          };
        } else {
          const info = extractApiError(outcome.reason, handleUnauthorized);
          nextState[ticker] = { loading: false, error: info.message, data: null };
        }
      });
      setForecastsByTicker(nextState);
    },
    [handleUnauthorized]
  );

  const runComparison = useCallback(
    async (
      wlObj,
      nextRange,
      tickersList,
      targetHorizon,
      { forceRefresh = false, skipForecasts = false } = {}
    ) => {
      if (!wlObj || !wlObj.watchlist_id) return;
      const uniqueTickers = Array.from(new Set(tickersList));
      if (uniqueTickers.length < 2) {
        setFeedback({
          type: "error",
          text: "Select at least two companies from the watchlist to compare.",
        });
        return;
      }

      const backendPeriod = mapUiRangeToBackendPeriod(nextRange);
      const shouldFetchHistory = needsComparisonBackendFetch({
        existingComparison: comparison,
        watchlistId: wlObj.watchlist_id,
        uiRange: nextRange,
        forceRefresh,
      });

      setShowComparePanel(true);

      let comparePromise = null;
      let reqId = compareReqIdRef.current;
      if (shouldFetchHistory) {
        if (compareAbortRef.current) compareAbortRef.current.abort();
        const controller = new AbortController();
        compareAbortRef.current = controller;
        reqId = ++compareReqIdRef.current;
        setCompareLoading(true);
        setCompareError("");
        comparePromise = compareWatchlist(
          wlObj.watchlist_id,
          { period: backendPeriod, includeIndividualSeries: false },
          controller.signal
        );
      }

      const forecastsPromise = skipForecasts
        ? Promise.resolve()
        : fetchSelectedForecasts(uniqueTickers, targetHorizon, wlObj?.items);

      if (comparePromise) {
        try {
          const data = await comparePromise;
          if (reqId !== compareReqIdRef.current) return;
          setComparison(data);
          recordUserActivity({
            activity_type: "WATCHLIST_COMPARISON_VIEWED",
            company_name: `${wlObj.name} (${uniqueTickers.length} stocks)`,
            ticker: uniqueTickers.join(", ").slice(0, 80),
            watchlist_id: wlObj.watchlist_id,
            watchlist_name: wlObj.name,
          });
        } catch (err) {
          if (reqId !== compareReqIdRef.current) return;
          const rawPayload = err?.response?.data;
          if (rawPayload && rawPayload.comparison_status) {
            setComparison(rawPayload);
          } else {
            const info = extractApiError(err, handleUnauthorized);
            if (!info.canceled) {
              setComparison(null);
              setCompareError(info.message);
            }
          }
        } finally {
          if (reqId === compareReqIdRef.current) {
            setCompareLoading(false);
          }
        }
      }

      await forecastsPromise;
    },
    [comparison, fetchSelectedForecasts, handleUnauthorized]
  );

  const handleHistoricalRangeChange = useCallback(
    (nextRange) => {
      setHistoricalRange(nextRange);
      if (!selectedWatchlist) return;
      const activeTickers =
        selectedCompareTickers.length >= 2
          ? selectedCompareTickers
          : (selectedWatchlist.items || []).map((i) => i.ticker);
      runComparison(selectedWatchlist, nextRange, activeTickers, forecastHorizon, {
        skipForecasts: true,
      });
    },
    [selectedWatchlist, selectedCompareTickers, forecastHorizon, runComparison]
  );

  const quoteByTicker = useMemo(() => {
    if (!comparison || comparison.watchlist_id !== selectedId) return {};
    const out = {};
    for (const ns of comparison.normalised_series || []) {
      out[ns.ticker] = {
        status: "OK",
        price: ns.latest_adjusted_close,
        returnPct: ns.period_return_pct,
        market: ns.market,
        date: ns.latest_valid_date,
      };
    }
    for (const c of comparison.companies || []) {
      if (c.status === "FAILED" && !out[c.ticker]) {
        out[c.ticker] = {
          status: "FAILED",
          error: c.error || "Market data unavailable",
        };
      }
    }
    return out;
  }, [comparison, selectedId]);

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned) {
      setFeedback({ type: "error", text: "Enter a watchlist name." });
      return;
    }
    setCreating(true);
    setFeedback({ type: "", text: "" });
    try {
      const created = await createWatchlist(cleaned);
      setNewName("");
      setComparison(null);
      setShowComparePanel(false);
      setSelectedCompareTickers([]);
      if (created?.watchlist_id) {
        setTargetWatchlistId(created.watchlist_id);
      }
      await fetchWatchlists(created?.watchlist_id);
      setFeedback({ type: "success", text: `Watchlist "${cleaned}" created.` });
    } catch (err) {
      const info = extractApiError(err, handleUnauthorized);
      setFeedback({ type: "error", text: info.message });
    } finally {
      setCreating(false);
    }
  };

  const handleRenameSubmit = async (e) => {
    e.preventDefault();
    if (!selectedWatchlist) return;
    const cleaned = renameInput.trim();
    if (!cleaned) {
      setFeedback({ type: "error", text: "Watchlist name cannot be empty." });
      return;
    }
    setRenameBusy(true);
    setFeedback({ type: "", text: "" });
    try {
      await renameWatchlist(selectedWatchlist.watchlist_id, cleaned);
      setRenaming(false);
      await fetchWatchlists(selectedWatchlist.watchlist_id);
      setFeedback({ type: "success", text: `Watchlist renamed to "${cleaned}".` });
    } catch (err) {
      const info = extractApiError(err, handleUnauthorized);
      setFeedback({ type: "error", text: info.message });
    } finally {
      setRenameBusy(false);
    }
  };

  const handleDeleteWatchlist = async () => {
    if (!selectedWatchlist) return;
    const deletedName = selectedWatchlist.name;
    setDeleteBusy(true);
    setFeedback({ type: "", text: "" });
    try {
      await deleteWatchlist(selectedWatchlist.watchlist_id);
      setConfirmDelete(false);
      setComparison(null);
      setShowComparePanel(false);
      setSelectedCompareTickers([]);
      setSelectedId(null);
      await fetchWatchlists();
      setFeedback({ type: "success", text: `Watchlist "${deletedName}" deleted.` });
    } catch (err) {
      const info = extractApiError(err, handleUnauthorized);
      setFeedback({ type: "error", text: info.message });
    } finally {
      setDeleteBusy(false);
    }
  };

  const handlePickSearchCompany = (stock) => {
    const sym = (stock.ticker || stock.symbol || "").trim().toUpperCase();
    const mkt = (stock.market || stock.exchange || "NSE").trim().toUpperCase();
    const cname = stock.company_name || stock.name || sym;

    setPickedCompany({ ticker: sym, market: mkt, company_name: cname });
    setSearchQuery("");
    setSearchResults([]);
    if (!targetWatchlistId && selectedId) {
      setTargetWatchlistId(selectedId);
    }

    recordUserActivity({
      activity_type: "COMPANY_SEARCHED",
      company_name: cname,
      ticker: sym,
      market: mkt,
    });
  };

  const handleConfirmAddCompany = async (companyObj = pickedCompany, wlIdOverride = null) => {
    const destId = wlIdOverride || effectiveTargetWatchlistId;
    const destWl = watchlists.find((w) => w.watchlist_id === destId);
    if (!destWl || !companyObj) {
      setFeedback({
        type: "error",
        text: "Select or create a watchlist first before adding a company.",
      });
      return;
    }

    const alreadyExists = (destWl.items || []).some(
      (i) =>
        (i.ticker || "").toUpperCase() === companyObj.ticker.toUpperCase() &&
        (i.market || "").toUpperCase() === companyObj.market.toUpperCase()
    );
    if (alreadyExists) {
      setFeedback({
        type: "warning",
        text: `${companyObj.company_name} (${companyObj.ticker}) is already in "${destWl.name}".`,
      });
      return;
    }

    setBusyKey(`add-${companyObj.ticker}`);
    setFeedback({ type: "", text: "" });
    try {
      await addWatchlistCompany(destWl.watchlist_id, {
        ticker: companyObj.ticker,
        market: companyObj.market,
        company_name: companyObj.company_name,
      });

      recordUserActivity({
        activity_type: "ADDED_TO_WATCHLIST",
        company_name: companyObj.company_name,
        ticker: companyObj.ticker,
        market: companyObj.market,
        watchlist_id: destWl.watchlist_id,
        watchlist_name: destWl.name,
      });

      setPickedCompany(null);
      setManualTicker("");
      setManualCompany("");
      setManualOpen(false);
      await fetchWatchlists(destWl.watchlist_id);
      setFeedback({
        type: "success",
        text: `${companyObj.company_name} (${companyObj.ticker}) added to "${destWl.name}".`,
      });
    } catch (err) {
      const info = extractApiError(err, handleUnauthorized);
      setFeedback({ type: "error", text: info.message });
    } finally {
      setBusyKey("");
    }
  };

  const handleRemoveCompany = async (item) => {
    if (!selectedWatchlist) return;
    setBusyKey(`rm-${item.item_id}`);
    setFeedback({ type: "", text: "" });
    try {
      await removeWatchlistCompany(selectedWatchlist.watchlist_id, item.item_id);
      setSelectedCompareTickers((prev) => prev.filter((t) => t !== item.ticker));
      await fetchWatchlists(selectedWatchlist.watchlist_id);
      setFeedback({
        type: "success",
        text: `${item.ticker} removed from "${selectedWatchlist.name}".`,
      });
    } catch (err) {
      const info = extractApiError(err, handleUnauthorized);
      setFeedback({ type: "error", text: info.message });
    } finally {
      setBusyKey("");
    }
  };

  const toggleCompareSelection = (ticker) => {
    const alreadySelected = selectedCompareTickers.includes(ticker);
    const nextTickers = alreadySelected
      ? selectedCompareTickers.filter((t) => t !== ticker)
      : selectedCompareTickers.length >= 10
      ? selectedCompareTickers
      : [...selectedCompareTickers, ticker];

    setSelectedCompareTickers(nextTickers);

    if (
      !alreadySelected &&
      showComparePanel &&
      nextTickers.length >= 2 &&
      forecastsByTicker[ticker]?.data?.metadata?.horizon_code !== forecastHorizon
    ) {
      fetchSelectedForecasts(nextTickers, forecastHorizon, selectedWatchlist?.items);
    }
  };

  const buildAgentParams = (item) =>
    new URLSearchParams({
      symbol: item.ticker,
      market: item.market || "NSE",
      name: item.company_name || item.ticker,
    }).toString();

  const openFundamentalAgent = (item) => {
    navigate(`/dashboard/fundamentals?${buildAgentParams(item)}`);
  };

  const openTechnicalAgent = (item) => {
    navigate(`/dashboard/technical?${buildAgentParams(item)}`);
  };

  const openNewsSentimentAgent = (item) => {
    navigate(`/dashboard/news-sentiment?${buildAgentParams(item)}`);
  };

  const openRiskAgent = (item) => {
    navigate(`/dashboard/risk-analysis?${buildAgentParams(item)}`);
  };

  // No standalone /dashboard/forecast route exists yet; routes to Technical & Forecast view.
  const openForecastAgent = (item) => {
    navigate(`/dashboard/technical?${buildAgentParams(item)}`);
  };

  const openSupervisorAgent = (item) => {
    navigate(`/dashboard/supervisor?${buildAgentParams(item)}`);
  };

  const filteredItems = useMemo(() => {
    const items = selectedWatchlist?.items || [];
    const q = filterQuery.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (it) =>
        (it.company_name || "").toLowerCase().includes(q) ||
        (it.ticker || "").toLowerCase().includes(q) ||
        (it.market || "").toLowerCase().includes(q)
    );
  }, [selectedWatchlist, filterQuery]);

  if (!session.authenticated) return null;

  return (
    <DashboardLayout user={session.user} onLogout={handleUnauthorized}>
      <div className="wl-unified-page">
        {/* Top Header + Create Watchlist */}
        <header className="wl-top-header">
          <div>
            <span className="wl-eyebrow">WORKSPACE / WATCHLISTS &amp; COMPARISON</span>
            <h1>My Watchlists</h1>
            <p>
              Search and add companies to your watchlists, compare multi-company forecast
              trajectories on a Base-100 scale, or open single-stock Technical Analysis.
            </p>
          </div>

          <form onSubmit={handleCreateWatchlist} className="wl-create-inline">
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="New watchlist name..."
              maxLength={120}
              disabled={creating}
              aria-label="New watchlist name"
            />
            <button type="submit" className="wl-btn-lime" disabled={creating}>
              {creating ? "Creating..." : "+ Create Watchlist"}
            </button>
          </form>
        </header>

        {/* Search -> Select -> Choose Watchlist -> Add to Watchlist Bar */}
        <section className="wl-panel-card wl-search-panel" aria-label="Search and add company">
          <div className="wl-panel-head">
            <div>
              <h2>Search &amp; Add Company</h2>
              <span className="wl-muted">
                Find a stock, select it, pick a target watchlist, and click Add to Watchlist.
              </span>
            </div>
            <button
              type="button"
              className="wl-link-btn"
              onClick={() => setManualOpen((v) => !v)}
            >
              {manualOpen ? "Hide manual ticker" : "+ Enter ticker directly"}
            </button>
          </div>

          <div className="wl-add-bar">
            <div className="wl-search-wrap">
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  const val = e.target.value;
                  setSearchQuery(val);
                  if (val.trim().length < MIN_SEARCH_QUERY_LEN) {
                    setSearchResults([]);
                    setSearchError("");
                    setSearchCompletedQuery("");
                    setSearching(false);
                  }
                }}
                placeholder="Search company or ticker (e.g. Reliance, TCS, INFY, AAPL)..."
                aria-label="Search companies"
                autoComplete="off"
              />
              {searching ? (
                <span className="wl-search-status" aria-live="polite">
                  Searching...
                </span>
              ) : (
                searchQuery.length > 0 && (
                  <button
                    type="button"
                    className="wl-search-clear"
                    aria-label="Clear company search"
                    onClick={() => {
                      setSearchQuery("");
                      setSearchResults([]);
                      setSearchError("");
                      setSearchCompletedQuery("");
                      setSearching(false);
                    }}
                  >
                    ✕
                  </button>
                )
              )}

              {hasMinSearchLength &&
                (displayedSearchResults.length > 0 || searchError || showEmptySearchState) && (
                  <div className="wl-dropdown" role="listbox" aria-label="Matching companies">
                    {searchError ? (
                      <div className="wl-dropdown-error" role="alert">
                        <strong>Search Unavailable:</strong> {searchError}
                      </div>
                    ) : displayedSearchResults.length > 0 ? (
                      displayedSearchResults.map((s, idx) => {
                        const alreadyInTarget = isCompanyAlreadyInWatchlist(
                          effectiveTargetWatchlist,
                          s
                        );
                        return (
                          <button
                            key={`${s.ticker}-${s.market}-${idx}`}
                            type="button"
                            className="wl-dropdown-row"
                            style={{
                              background: "transparent",
                              border: "none",
                              color: "inherit",
                              cursor: "pointer",
                              width: "100%",
                              textAlign: "left",
                            }}
                            onClick={() => {
                              setSearchError("");
                              setSearchCompletedQuery("");
                              handlePickSearchCompany(s);
                            }}
                          >
                            <div>
                              <strong>{s.company_name}</strong>
                              <div className="wl-muted">
                                {s.ticker} · {s.market}
                                {s.exchange && s.exchange !== s.market ? ` (${s.exchange})` : ""}
                                {s.sector ? ` · ${s.sector}` : ""}
                              </div>
                            </div>
                            {alreadyInTarget ? (
                              <span className="wl-added-tag">In Watchlist</span>
                            ) : (
                              <span className="wl-btn-ghost">Select</span>
                            )}
                          </button>
                        );
                      })
                    ) : (
                      <div className="wl-dropdown-empty">
                        No matching companies found for &ldquo;{trimmedSearchQuery}&rdquo; across NSE,
                        BSE, NASDAQ, or NYSE. Try full name/ticker or use{" "}
                        <strong>+ Enter ticker directly</strong>.
                      </div>
                    )}
                  </div>
                )}
            </div>
          </div>

          {trimmedSearchQuery.length === 1 && (
            <div className="wl-muted" style={{ marginTop: "6px" }}>
              Type at least 2 characters to search companies across NSE, BSE, NASDAQ, and NYSE.
            </div>
          )}

          {/* Selected Company Confirmation Bar */}
          {pickedCompany && (
            <div
              className="wl-banner info"
              style={{
                marginTop: "12px",
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                gap: "12px",
                flexWrap: "wrap",
              }}
            >
              <div>
                <strong>Selected:</strong> {pickedCompany.company_name} ({pickedCompany.ticker} ·{" "}
                {pickedCompany.market})
              </div>
              <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                <select
                  className="wl-input"
                  style={{ minWidth: "180px", padding: "7px 10px" }}
                  value={effectiveTargetWatchlistId}
                  onChange={(e) => setTargetWatchlistId(e.target.value)}
                  aria-label="Target watchlist"
                >
                  {watchlists.length === 0 ? (
                    <option value="">Create a watchlist first</option>
                  ) : (
                    watchlists.map((w) => (
                      <option key={w.watchlist_id} value={w.watchlist_id}>
                        {w.name} ({w.item_count})
                      </option>
                    ))
                  )}
                </select>
                <button
                  type="button"
                  className="wl-btn-lime"
                  disabled={!effectiveTargetWatchlistId || busyKey === `add-${pickedCompany.ticker}`}
                  onClick={() => handleConfirmAddCompany()}
                >
                  {busyKey === `add-${pickedCompany.ticker}` ? "Adding..." : "Add to Watchlist"}
                </button>
                <button
                  type="button"
                  className="wl-btn-ghost"
                  onClick={() => setPickedCompany(null)}
                >
                  Clear
                </button>
              </div>
            </div>
          )}

          {manualOpen && (
            <div className="wl-manual-grid">
              <input
                type="text"
                className="wl-input"
                placeholder="Ticker (e.g. RELIANCE.NS or AAPL)"
                value={manualTicker}
                onChange={(e) => setManualTicker(e.target.value)}
              />
              <select value={manualMarket} onChange={(e) => setManualMarket(e.target.value)}>
                <option value="NSE">NSE</option>
                <option value="BSE">BSE</option>
                <option value="NASDAQ">NASDAQ</option>
                <option value="NYSE">NYSE</option>
              </select>
              <input
                type="text"
                className="wl-input"
                placeholder="Company name"
                value={manualCompany}
                onChange={(e) => setManualCompany(e.target.value)}
              />
              <button
                type="button"
                className="wl-btn-lime"
                disabled={
                  Boolean(busyKey) ||
                  !manualTicker.trim() ||
                  !manualCompany.trim() ||
                  !effectiveTargetWatchlistId
                }
                onClick={() =>
                  handleConfirmAddCompany({
                    ticker: manualTicker.trim().toUpperCase(),
                    market: manualMarket,
                    company_name: manualCompany.trim(),
                  })
                }
              >
                Add to Watchlist
              </button>
            </div>
          )}
        </section>

        {feedback.text && (
          <div className={`wl-banner ${feedback.type || "info"}`} role="status">
            {feedback.text}
          </div>
        )}

        <div className="wl-grid-shell">
          {/* Watchlist Selector Sidebar */}
          <aside className="wl-sidebar-card" aria-label="Watchlist selector">
            <div className="wl-sidebar-head">
              <h2>Watchlists ({watchlists.length})</h2>
              <button
                type="button"
                className="wl-link-btn"
                onClick={() => fetchWatchlists(selectedId)}
                disabled={loadingList}
              >
                Refresh
              </button>
            </div>

            {loadingList ? (
              <p className="wl-muted">Loading watchlists...</p>
            ) : watchlists.length === 0 ? (
              <div className="wl-empty-box">
                No watchlists yet. Create your first watchlist above.
              </div>
            ) : (
              <div className="wl-list-stack">
                {watchlists.map((wl) => {
                  const active = wl.watchlist_id === selectedId;
                  return (
                    <button
                      key={wl.watchlist_id}
                      type="button"
                      className={`wl-selector-item ${active ? "active" : ""}`}
                      onClick={() => {
                        setSelectedId(wl.watchlist_id);
                        setTargetWatchlistId(wl.watchlist_id);
                        setRenaming(false);
                        setConfirmDelete(false);
                        setShowComparePanel(false);
                        setComparison(null);
                        setForecastsByTicker({});
                        setCompareError("");
                        setSelectedCompareTickers([]);
                        setFilterQuery("");
                      }}
                    >
                      <div className="wl-selector-top">
                        <strong>{wl.name}</strong>
                        <span className={`wl-count-pill ${wl.supports_comparison ? "ready" : ""}`}>
                          {wl.item_count}
                        </span>
                      </div>
                      <span className="wl-selector-meta">
                        {wl.supports_comparison
                          ? "Ready to compare"
                          : "Add 2+ stocks to compare"}
                      </span>
                    </button>
                  );
                })}
              </div>
            )}
          </aside>

          {/* Main Column */}
          <div className="wl-main-col">
            {!selectedWatchlist ? (
              <div className="wl-panel-card">
                <div className="wl-empty-box">
                  <h3>Select or create a watchlist</h3>
                  <p>
                    Use <strong>+ Create Watchlist</strong> above to add companies and run
                    multi-stock comparisons or Technical Analysis.
                  </p>
                </div>
              </div>
            ) : (
              <>
                {/* Selected Watchlist Header + Selection Controls */}
                <section className="wl-panel-card">
                  <div className="wl-toolbar">
                    {renaming ? (
                      <form onSubmit={handleRenameSubmit} className="wl-create-inline">
                        <input
                          type="text"
                          value={renameInput}
                          onChange={(e) => setRenameInput(e.target.value)}
                          maxLength={120}
                          autoFocus
                          aria-label="Rename watchlist input"
                        />
                        <button type="submit" className="wl-btn-lime" disabled={renameBusy}>
                          {renameBusy ? "Saving..." : "Save Name"}
                        </button>
                        <button
                          type="button"
                          className="wl-btn-ghost"
                          onClick={() => setRenaming(false)}
                        >
                          Cancel
                        </button>
                      </form>
                    ) : (
                      <div className="wl-title-group">
                        <span className="wl-eyebrow">ACTIVE WATCHLIST</span>
                        <h2>{selectedWatchlist.name}</h2>
                        <span className="wl-muted">
                          {selectedWatchlist.item_count}{" "}
                          {selectedWatchlist.item_count === 1 ? "company" : "companies"} saved ·{" "}
                          {selectedCompareTickers.length} selected for graph comparison
                        </span>
                      </div>
                    )}

                    {!renaming && (
                      <div className="wl-toolbar-actions">
                        <button
                          type="button"
                          className="wl-btn-lime"
                          disabled={
                            compareLoading ||
                            (selectedWatchlist.items || []).length < 2
                          }
                          onClick={() => {
                            const toCompare =
                              selectedCompareTickers.length >= 2
                                ? selectedCompareTickers
                                : (selectedWatchlist.items || []).map((i) => i.ticker);
                            if (selectedCompareTickers.length < 2) {
                              setSelectedCompareTickers(Array.from(new Set(toCompare)));
                            }
                            runComparison(
                              selectedWatchlist,
                              historicalRange,
                              toCompare,
                              forecastHorizon,
                              { forceRefresh: true }
                            );
                          }}
                        >
                          {compareLoading
                            ? "Loading Graph..."
                            : selectedCompareTickers.length >= 2
                            ? `Compare Selected (${selectedCompareTickers.length})`
                            : "Compare Watchlist"}
                        </button>

                        <button
                          type="button"
                          className="wl-btn-ghost"
                          onClick={() => {
                            setRenaming(true);
                            setRenameInput(selectedWatchlist.name);
                          }}
                        >
                          Rename
                        </button>

                        {!confirmDelete ? (
                          <button
                            type="button"
                            className="wl-btn-danger-ghost"
                            onClick={() => setConfirmDelete(true)}
                          >
                            Delete
                          </button>
                        ) : (
                          <>
                            <button
                              type="button"
                              className="wl-btn-danger"
                              disabled={deleteBusy}
                              onClick={handleDeleteWatchlist}
                            >
                              {deleteBusy ? "Deleting..." : "Confirm Delete"}
                            </button>
                            <button
                              type="button"
                              className="wl-btn-ghost"
                              onClick={() => setConfirmDelete(false)}
                            >
                              Cancel
                            </button>
                          </>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Selected Comparison Chips */}
                  {(selectedWatchlist.items || []).length > 0 && (
                    <div
                      style={{
                        marginTop: "14px",
                        display: "flex",
                        flexWrap: "wrap",
                        gap: "8px",
                        alignItems: "center",
                      }}
                    >
                      <span className="wl-muted">Selected on graph:</span>
                      {selectedCompareTickers.length === 0 ? (
                        <span className="wl-muted">
                          Select 2+ companies below or click Compare Watchlist.
                        </span>
                      ) : (
                        selectedCompareTickers.map((t) => (
                          <button
                            key={t}
                            type="button"
                            className="ta-pill-btn active-lime"
                            onClick={() => toggleCompareSelection(t)}
                            title={`Remove ${t} from comparison`}
                          >
                            {t} ×
                          </button>
                        ))
                      )}
                      {selectedCompareTickers.length > 0 && (
                        <button
                          type="button"
                          className="wl-link-btn"
                          onClick={() => setSelectedCompareTickers([])}
                        >
                          Clear selection
                        </button>
                      )}
                    </div>
                  )}
                </section>

                {/* Unified Base-100 Multi-Company Historical + Forecast Comparison Graph */}
                {showComparePanel && (
                  <section
                    className="wl-panel-card"
                    aria-label="Multi-company historical and forecast comparison graph"
                  >
                    <div className="wl-panel-head">
                      <div>
                        <span className="wl-eyebrow">MULTI-COMPANY COMPARISON · BASE 100</span>
                        <h3>{selectedWatchlist.name} — Historical &amp; Probabilistic Forecasts</h3>
                      </div>

                      <div className="ta-pill-row" role="group" aria-label="Historical display range">
                        <span className="wl-muted" style={{ marginRight: "4px" }}>
                          Historical:
                        </span>
                        {HISTORICAL_RANGE_OPTIONS.map((opt) => (
                          <button
                            key={opt.id}
                            type="button"
                            className={`ta-pill-btn ${
                              historicalRange === opt.id ? "active-lime" : ""
                            }`}
                            onClick={() => handleHistoricalRangeChange(opt.id)}
                          >
                            {opt.label}
                          </button>
                        ))}
                        <button
                          type="button"
                          className="wl-btn-ghost"
                          onClick={() => setShowComparePanel(false)}
                        >
                          Close
                        </button>
                      </div>
                    </div>

                    {compareLoading ? (
                      <div className="wl-empty-box">
                        Loading normalised historical prices &amp; forecast intervals...
                      </div>
                    ) : compareError ? (
                      <div className="wl-banner error">{compareError}</div>
                    ) : comparison ? (
                      <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
                        {comparison.message && (
                          <div
                            className={`wl-banner ${
                              comparison.comparison_status === "ALL_COMPANIES_FAILED"
                                ? "error"
                                : comparison.failed_count > 0 || !comparison.comparison_ready
                                ? "warning"
                                : "info"
                            }`}
                          >
                            {comparison.message}
                          </div>
                        )}

                        {(() => {
                          const failedSelected = (comparison.companies || []).filter(
                            (c) =>
                              c.status === "FAILED" &&
                              (!selectedCompareTickers.length ||
                                selectedCompareTickers.includes(c.ticker))
                          );
                          const validSelectedCount = (comparison.normalised_series || []).filter(
                            (ns) =>
                              !selectedCompareTickers.length ||
                              selectedCompareTickers.includes(ns.ticker)
                          ).length;

                          return (
                            <>
                              {failedSelected.length > 0 && (
                                <div className="wl-banner warning" role="alert">
                                  <strong>Unavailable Company Data:</strong>{" "}
                                  {failedSelected
                                    .map(
                                      (fc) =>
                                        `${fc.ticker} (${fc.market || "—"}): ${fc.error || fc.error_code || "Historical market data unavailable"}`
                                    )
                                    .join(" | ")}
                                </div>
                              )}

                              {comparison.comparison_ready && validSelectedCount >= 2 ? (
                                <MultiStockForecastComparisonChart
                                  comparison={comparison}
                                  selectedTickers={selectedCompareTickers}
                                  forecastsByTicker={forecastsByTicker}
                                  horizon={forecastHorizon}
                                  onHorizonChange={(nextH) => {
                                    setForecastHorizon(nextH);
                                    fetchSelectedForecasts(
                                      selectedCompareTickers,
                                      nextH,
                                      selectedWatchlist?.items
                                    );
                                  }}
                                  historicalRange={historicalRange}
                                  onHistoricalRangeChange={handleHistoricalRangeChange}
                                  showRangeControls={false}
                                />
                              ) : (
                                <div className="wl-empty-box">
                                  At least two selected companies with valid market history are
                                  required for comparison.
                                </div>
                              )}
                            </>
                          );
                        })()}
                      </div>
                    ) : null}
                  </section>
                )}

                {/* Saved Companies Table (Start Research button removed per Task 12.32 Phase 3) */}
                <section className="wl-panel-card">
                  <div className="wl-panel-head">
                    <div>
                      <h3>Saved Companies ({selectedWatchlist.items?.length || 0})</h3>
                      <span className="wl-muted">
                        Select companies for comparison or open single-stock Technical Analysis.
                      </span>
                    </div>
                  </div>

                  {(selectedWatchlist.items || []).length > 0 && (
                    <div className="wl-filter-row">
                      <input
                        type="search"
                        value={filterQuery}
                        onChange={(e) => setFilterQuery(e.target.value)}
                        placeholder="Filter saved companies..."
                      />
                    </div>
                  )}

                  {(selectedWatchlist.items || []).length === 0 ? (
                    <div className="wl-empty-box">
                      No companies in <strong>{selectedWatchlist.name}</strong> yet. Search above to
                      add stocks.
                    </div>
                  ) : filteredItems.length === 0 ? (
                    <div className="wl-empty-box">No companies match "{filterQuery}".</div>
                  ) : (
                    <div className="wl-table-scroll">
                      <table className="wl-clean-table">
                        <thead>
                          <tr>
                            <th>Compare</th>
                            <th>Company</th>
                            <th>Ticker</th>
                            <th>Market</th>
                            <th>Price / Movement</th>
                            <th>Actions</th>
                          </tr>
                        </thead>
                        <tbody>
                          {filteredItems.map((item) => {
                            const quote = quoteByTicker[item.ticker];
                            const ccy = getCurrencySymbol(item.market);
                            const isChecked = selectedCompareTickers.includes(item.ticker);
                            return (
                              <tr key={item.item_id}>
                                <td>
                                  <input
                                    type="checkbox"
                                    checked={isChecked}
                                    onChange={() => toggleCompareSelection(item.ticker)}
                                    aria-label={`Select ${item.ticker} for comparison`}
                                  />
                                </td>
                                <td>
                                  <strong>{item.company_name}</strong>
                                </td>
                                <td>{item.ticker}</td>
                                <td>
                                  <span className="wl-market-pill">{item.market}</span>
                                </td>
                                <td>
                                  {quote?.status === "OK" ? (
                                    <div>
                                      <strong>
                                        {ccy}
                                        {formatPrice(quote.price, quote.market)}
                                      </strong>{" "}
                                      <span
                                        className={
                                          Number(quote.returnPct) >= 0 ? "wl-pos" : "wl-neg"
                                        }
                                      >
                                        ({formatSignedPct(quote.returnPct)})
                                      </span>
                                      <div className="wl-muted">As of {quote.date}</div>
                                    </div>
                                  ) : quote?.status === "FAILED" ? (
                                    <span className="wl-muted" title={quote.error}>
                                      Data unavailable
                                    </span>
                                  ) : (
                                    <span className="wl-muted">—</span>
                                  )}
                                </td>
                                <td>
                                  <div className="wl-actions-cell">
                                    <div className="wl-agent-icons" role="group" aria-label={`AI Agents for ${item.ticker}`}>
                                      <button
                                        type="button"
                                        className="wl-agent-icon-btn"
                                        data-tooltip="Fundamental Analysis"
                                        title="Fundamental Analysis"
                                        aria-label={`Fundamental Analysis for ${item.ticker}`}
                                        onClick={() => openFundamentalAgent(item)}
                                      >
                                        <Landmark size={16} strokeWidth={1.9} aria-hidden="true" />
                                      </button>
                                      <button
                                        type="button"
                                        className="wl-agent-icon-btn"
                                        data-tooltip="Technical Analysis"
                                        title="Technical Analysis"
                                        aria-label={`Technical Analysis for ${item.ticker}`}
                                        onClick={() => openTechnicalAgent(item)}
                                      >
                                        <LineChart size={16} strokeWidth={1.9} aria-hidden="true" />
                                      </button>
                                      <button
                                        type="button"
                                        className="wl-agent-icon-btn"
                                        data-tooltip="News & Sentiment"
                                        title="News & Sentiment"
                                        aria-label={`News & Sentiment for ${item.ticker}`}
                                        onClick={() => openNewsSentimentAgent(item)}
                                      >
                                        <Newspaper size={16} strokeWidth={1.9} aria-hidden="true" />
                                      </button>
                                      <button
                                        type="button"
                                        className="wl-agent-icon-btn"
                                        data-tooltip="Risk Analysis"
                                        title="Risk Analysis"
                                        aria-label={`Risk Analysis for ${item.ticker}`}
                                        onClick={() => openRiskAgent(item)}
                                      >
                                        <ShieldAlert size={16} strokeWidth={1.9} aria-hidden="true" />
                                      </button>
                                      <button
                                        type="button"
                                        className="wl-agent-icon-btn forecast"
                                        data-tooltip="Forecast Agent"
                                        title="Forecast Agent (Technical & Forecast view)"
                                        aria-label={`Forecast Agent for ${item.ticker}`}
                                        onClick={() => openForecastAgent(item)}
                                      >
                                        <TrendingUp size={16} strokeWidth={1.9} aria-hidden="true" />
                                      </button>
                                    </div>

                                    <button
                                      type="button"
                                      className="wl-research-btn"
                                      title="Run Complete Research in Supervisor Agent"
                                      aria-label={`Run Complete Research for ${item.ticker}`}
                                      onClick={() => openSupervisorAgent(item)}
                                    >
                                      <Sparkles size={14} strokeWidth={2.1} aria-hidden="true" />
                                      <span>Run Complete Research</span>
                                    </button>

                                    <button
                                      type="button"
                                      className="wl-remove-icon-btn"
                                      title={`Remove ${item.ticker}`}
                                      aria-label={`Remove ${item.ticker}`}
                                      disabled={busyKey === `rm-${item.item_id}`}
                                      onClick={() => handleRemoveCompany(item)}
                                    >
                                      <Trash2 size={15} strokeWidth={1.9} aria-hidden="true" />
                                    </button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  )}
                </section>
              </>
            )}
          </div>
        </div>
      </div>
    </DashboardLayout>
  );
}
