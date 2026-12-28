import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  addWatchlistCompany,
  compareWatchlist,
  createWatchlist,
  deleteWatchlist,
  extractApiError,
  listWatchlists,
  removeWatchlistCompany,
  renameWatchlist,
  searchStocks,
} from "../../services/technicalService";
import {
  filterAlignedTimelineByRange,
  HISTORICAL_RANGE_OPTIONS,
  mapUiRangeToBackendPeriod,
  rebaseAlignedComparisonSeries,
} from "../../utils/comparisonPeriod";
import {
  isCompanyAlreadyInWatchlist,
  MIN_SEARCH_QUERY_LEN,
  normalizeSearchResultsPayload,
} from "../../utils/watchlistSearch";
import {
  buildPolylineSegments,
  formatNum,
  formatPrice,
  formatSignedPct,
  getCurrencySymbol,
} from "./formatters";
import TechnicalChartsStack from "./TechnicalChartsStack";

const SERIES_PALETTE = [
  "#C6F36B",
  "#38BDF8",
  "#F59E0B",
  "#A78BFA",
  "#34D399",
  "#FB7185",
  "#FB923C",
  "#60A5FA",
];

const CHART_PAD = { top: 20, right: 64, bottom: 28, left: 16 };
const CHART_W = 860;
const CHART_H = 310;

function ComparisonChartSVG({ comparison, historicalRange = "1y" }) {
  const rawAlignedTimeline = useMemo(
    () =>
      filterAlignedTimelineByRange(
        Array.isArray(comparison?.aligned_timeline) ? comparison.aligned_timeline : [],
        historicalRange
      ),
    [comparison, historicalRange]
  );
  const normalisedSeries = useMemo(
    () => (Array.isArray(comparison?.normalised_series) ? comparison.normalised_series : []),
    [comparison]
  );

  const { rebasedRows: alignedTimeline, metaByTicker: rebasedMetaByTicker } = useMemo(
    () => rebaseAlignedComparisonSeries(rawAlignedTimeline, normalisedSeries),
    [rawAlignedTimeline, normalisedSeries]
  );

  const [hiddenTickers, setHiddenTickers] = useState([]);
  const [hoverIdx, setHoverIdx] = useState(null);

  const visibleSeries = useMemo(
    () => normalisedSeries.filter((s) => !hiddenTickers.includes(s.ticker)),
    [normalisedSeries, hiddenTickers]
  );

  const geometry = useMemo(() => {
    const dates = alignedTimeline.map((r) => r.date);
    const n = dates.length;
    if (n === 0 || visibleSeries.length === 0) return null;

    const plotW = CHART_W - CHART_PAD.left - CHART_PAD.right;
    const plotH = CHART_H - CHART_PAD.top - CHART_PAD.bottom;
    const xAt = (i) =>
      n <= 1 ? CHART_PAD.left + plotW / 2 : CHART_PAD.left + (i / (n - 1)) * plotW;

    const allVals = [100.0];
    for (const row of alignedTimeline) {
      for (const s of visibleSeries) {
        const val = row.values?.[s.ticker];
        if (val !== null && val !== undefined && !Number.isNaN(val)) {
          allVals.push(Number(val));
        }
      }
    }

    let minV = Math.min(...allVals);
    let maxV = Math.max(...allVals);
    const span = Math.max(maxV - minV, 2.0);
    minV -= span * 0.08;
    maxV += span * 0.08;

    const yAt = (v) => CHART_PAD.top + ((maxV - v) / (maxV - minV)) * plotH;
    const baseLineY = yAt(100.0);

    const seriesLines = visibleSeries.map((ns) => {
      const colorIdx = normalisedSeries.findIndex((item) => item.ticker === ns.ticker);
      const color = SERIES_PALETTE[(colorIdx >= 0 ? colorIdx : 0) % SERIES_PALETTE.length];
      const coords = alignedTimeline.map((row, idx) => {
        const val = row.values?.[ns.ticker];
        return {
          x: xAt(idx),
          y: val !== null && val !== undefined ? yAt(Number(val)) : null,
        };
      });
      return {
        ticker: ns.ticker,
        color,
        segments: buildPolylineSegments(coords),
      };
    });

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => {
      const val = maxV - f * (maxV - minV);
      return { y: CHART_PAD.top + f * plotH, val };
    });

    const xTickIndices =
      n <= 1
        ? [0]
        : Array.from(new Set([0, Math.floor((n - 1) * 0.25), Math.floor((n - 1) * 0.5), Math.floor((n - 1) * 0.75), n - 1]));

    return {
      n,
      dates,
      xAt,
      yAt,
      baseLineY,
      seriesLines,
      yTicks,
      xTickIndices,
      plotW,
    };
  }, [alignedTimeline, normalisedSeries, visibleSeries]);

  const toggleTicker = (ticker) => {
    setHiddenTickers((prev) =>
      prev.includes(ticker) ? prev.filter((t) => t !== ticker) : [...prev, ticker]
    );
  };

  if (!geometry) {
    return (
      <div className="ta-empty-card">
        No aligned comparison series visible. Enable at least one company in the legend above.
      </div>
    );
  }

  const activeIdx =
    hoverIdx !== null && hoverIdx >= 0 && hoverIdx < geometry.n ? hoverIdx : geometry.n - 1;
  const activeRow = alignedTimeline[activeIdx];
  const activeDate = activeRow?.date;

  const handleMouseMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * CHART_W;
    const rel = (svgX - CHART_PAD.left) / geometry.plotW;
    const idx = Math.round(Math.max(0, Math.min(1, rel)) * (geometry.n - 1));
    setHoverIdx(idx);
  };

  return (
    <div className="ta-chart-card">
      <div className="ta-chart-card-head">
        <div>
          <h3>Base-100 Normalised Comparison Chart</h3>
          <p className="ta-chart-sub">
            Common Base 100.0 at each company&apos;s first valid observation ·{" "}
            {comparison?.normalisation_metadata?.price_basis || "Adjusted closes"} · Missing holiday
            dates remain blank gaps
          </p>
        </div>
        <div className="ta-pill-row">
          {normalisedSeries.map((ns, idx) => {
            const color = SERIES_PALETTE[idx % SERIES_PALETTE.length];
            const isHidden = hiddenTickers.includes(ns.ticker);
            const periodRet =
              rebasedMetaByTicker[ns.ticker]?.periodReturnPct ?? ns.period_return_pct;
            return (
              <button
                key={ns.item_id || ns.ticker}
                type="button"
                className={`ta-pill-btn ${!isHidden ? "active" : ""}`}
                onClick={() => toggleTicker(ns.ticker)}
                title="Toggle series visibility"
              >
                <span className="ta-dot" style={{ background: color }} />
                {ns.ticker} ({formatSignedPct(periodRet)})
              </button>
            );
          })}
        </div>
      </div>

      {/* Hover bar */}
      <div className="ta-hover-strip">
        <span>
          Date: <strong>{activeDate || "—"}</strong>
        </span>
        {normalisedSeries.map((ns, idx) => {
          const color = SERIES_PALETTE[idx % SERIES_PALETTE.length];
          const val = activeRow?.values?.[ns.ticker];
          const rebasedPct = val !== null && val !== undefined ? Number(val) - 100.0 : null;
          return (
            <span key={ns.ticker} style={{ color }}>
              {ns.ticker}:{" "}
              <strong>
                {val !== null && val !== undefined ? formatNum(val, 2) : "Market closed"}
              </strong>
              {rebasedPct !== null ? ` (${formatSignedPct(rebasedPct)})` : ""}
            </span>
          );
        })}
      </div>

      <svg
        viewBox={`0 0 ${CHART_W} ${CHART_H}`}
        className="ta-svg"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverIdx(null)}
        role="img"
        aria-label="Multi-company Base-100 normalised price comparison chart"
      >
        {geometry.yTicks.map((t, idx) => (
          <g key={idx}>
            <line
              x1={CHART_PAD.left}
              x2={CHART_W - CHART_PAD.right}
              y1={t.y}
              y2={t.y}
              stroke="#1C2C45"
              strokeWidth="1"
            />
            <text
              x={CHART_W - CHART_PAD.right + 6}
              y={t.y + 4}
              fill="#7A93B4"
              fontSize="10"
              fontFamily="JetBrains Mono, monospace"
            >
              {t.val.toFixed(1)}
            </text>
          </g>
        ))}

        {/* Reference Base 100 line */}
        <line
          x1={CHART_PAD.left}
          x2={CHART_W - CHART_PAD.right}
          y1={geometry.baseLineY}
          y2={geometry.baseLineY}
          stroke="#476082"
          strokeWidth="1"
          strokeDasharray="4 4"
        />

        {geometry.seriesLines.map((line) =>
          line.segments.map((pts, sIdx) => (
            <polyline
              key={`${line.ticker}-${sIdx}`}
              fill="none"
              stroke={line.color}
              strokeWidth="2.1"
              points={pts}
            />
          ))
        )}

        {hoverIdx !== null && (
          <>
            <line
              x1={geometry.xAt(activeIdx)}
              x2={geometry.xAt(activeIdx)}
              y1={CHART_PAD.top}
              y2={CHART_H - CHART_PAD.bottom}
              stroke="#C6F36B"
              strokeOpacity="0.45"
              strokeDasharray="3 3"
            />
            {visibleSeries.map((ns) => {
              const colorIdx = normalisedSeries.findIndex((i) => i.ticker === ns.ticker);
              const color = SERIES_PALETTE[(colorIdx >= 0 ? colorIdx : 0) % SERIES_PALETTE.length];
              const val = activeRow?.values?.[ns.ticker];
              if (val === null || val === undefined) return null;
              return (
                <circle
                  key={`pt-${ns.ticker}`}
                  cx={geometry.xAt(activeIdx)}
                  cy={geometry.yAt(Number(val))}
                  r="4"
                  fill={color}
                  stroke="#080E1C"
                  strokeWidth="1.5"
                />
              );
            })}
          </>
        )}

        {geometry.xTickIndices.map((idx) => (
          <text
            key={`xt-${idx}`}
            x={geometry.xAt(idx)}
            y={CHART_H - 8}
            fill="#647D9E"
            fontSize="10"
            textAnchor="middle"
            fontFamily="JetBrains Mono, monospace"
          >
            {geometry.dates[idx]}
          </text>
        ))}
      </svg>

      <div className="ta-muted ta-top-gap">
        {comparison?.normalisation_metadata?.scale_separation_note}
      </div>
    </div>
  );
}

/**
 * Multi-Watchlist CRUD (Task 12.25) + Base-100 Comparison & Per-Company Technical Drilldown (Task 12.26).
 */
export default function WatchlistsSection({
  onUnauthorized,
  onInspectInOverview,
}) {
  const [historicalRange, setHistoricalRange] = useState("1y");
  const [watchlists, setWatchlists] = useState([]);
  const [loadingList, setLoadingList] = useState(true);
  const [listError, setListError] = useState("");

  const [selectedId, setSelectedId] = useState(null);

  // Create Watchlist
  const [newName, setNewName] = useState("");
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState("");

  // Rename Watchlist
  const [renaming, setRenaming] = useState(false);
  const [renameInput, setRenameInput] = useState("");
  const [renameBusy, setRenameBusy] = useState(false);
  const [renameError, setRenameError] = useState("");

  // Delete Watchlist confirmation
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [deleteBusy, setDeleteBusy] = useState(false);

  // Company Search & Add
  const [searchQuery, setSearchQuery] = useState("");
  const [searchResults, setSearchResults] = useState([]);
  const [searching, setSearching] = useState(false);
  const [searchError, setSearchError] = useState("");
  const [searchCompletedQuery, setSearchCompletedQuery] = useState("");
  const [manualOpen, setManualOpen] = useState(false);
  const [manualTicker, setManualTicker] = useState("");
  const [manualMarket, setManualMarket] = useState("NSE");
  const [manualCompany, setManualCompany] = useState("");
  const [companyMutationBusy, setCompanyMutationBusy] = useState(false);
  const [companyError, setCompanyError] = useState("");

  // Comparison state
  const [comparison, setComparison] = useState(null);
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState("");
  const [drilldownTicker, setDrilldownTicker] = useState(null);

  const compareAbortRef = useRef(null);
  const compareReqIdRef = useRef(0);
  const searchAbortRef = useRef(null);
  const searchReqIdRef = useRef(0);

  const selectedWatchlist = useMemo(
    () => watchlists.find((w) => w.watchlist_id === selectedId) || null,
    [watchlists, selectedId]
  );

  const fetchWatchlists = useCallback(
    async (preferId = null) => {
      setLoadingList(true);
      setListError("");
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
        const info = extractApiError(err, onUnauthorized);
        if (!info.canceled) setListError(info.message);
      } finally {
        setLoadingList(false);
      }
    },
    [onUnauthorized]
  );

  useEffect(() => {
    let active = true;
    listWatchlists()
      .then((list) => {
        if (!active) return;
        const items = Array.isArray(list) ? list : [];
        setWatchlists(items);
        setSelectedId((prev) => {
          if (prev && items.some((w) => w.watchlist_id === prev)) return prev;
          return items[0]?.watchlist_id || null;
        });
      })
      .catch((err) => {
        if (!active) return;
        const info = extractApiError(err, onUnauthorized);
        if (!info.canceled) setListError(info.message);
      })
      .finally(() => {
        if (active) setLoadingList(false);
      });
    return () => {
      active = false;
    };
  }, [onUnauthorized]);

  // Stock search dropdown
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
        const res = await searchStocks(q, controller.signal);
        if (reqId !== searchReqIdRef.current) return;
        setSearchResults(normalizeSearchResultsPayload(res));
        setSearchCompletedQuery(q);
      } catch (err) {
        if (reqId !== searchReqIdRef.current) return;
        const info = extractApiError(err, onUnauthorized);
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
  }, [searchQuery, onUnauthorized]);

  const trimmedSearchQuery = searchQuery.trim();
  const hasMinSearchLength = trimmedSearchQuery.length >= MIN_SEARCH_QUERY_LEN;
  const displayedSearchResults = hasMinSearchLength ? searchResults : [];
  const showEmptySearchState =
    hasMinSearchLength &&
    !searching &&
    !searchError &&
    searchCompletedQuery === trimmedSearchQuery &&
    displayedSearchResults.length === 0;

  const backendPeriod = useMemo(
    () => mapUiRangeToBackendPeriod(historicalRange),
    [historicalRange]
  );

  // Trigger Base-100 comparison whenever selectedWatchlist (its ID or item_count) or backendPeriod changes
  const itemCount = selectedWatchlist?.item_count ?? 0;
  const runComparison = useCallback(
    async (wlId, compPeriod) => {
      if (!wlId) {
        setComparison(null);
        setCompareError("");
        return;
      }
      if (compareAbortRef.current) {
        compareAbortRef.current.abort();
      }
      const controller = new AbortController();
      compareAbortRef.current = controller;
      const reqId = ++compareReqIdRef.current;

      setCompareLoading(true);
      setCompareError("");
      setDrilldownTicker(null);

      try {
        const data = await compareWatchlist(
          wlId,
          { period: mapUiRangeToBackendPeriod(compPeriod), includeIndividualSeries: true },
          controller.signal
        );
        if (reqId !== compareReqIdRef.current) return;
        setComparison(data);
        const firstOk = (data?.companies || []).find((c) => c.status === "OK");
        setDrilldownTicker(firstOk?.ticker || null);
      } catch (err) {
        if (reqId !== compareReqIdRef.current) return;
        // Preserve structured ALL_COMPANIES_FAILED JSON payload if backend returned 400/404/502
        const rawPayload = err?.response?.data;
        if (rawPayload && rawPayload.comparison_status) {
          setComparison(rawPayload);
          setCompareError("");
        } else {
          const info = extractApiError(err, onUnauthorized);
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
    },
    [onUnauthorized]
  );

  useEffect(() => {
    if (!selectedId) {
      return undefined;
    }
    const timer = setTimeout(() => {
      runComparison(selectedId, backendPeriod);
    }, 0);
    return () => {
      clearTimeout(timer);
      if (compareAbortRef.current) compareAbortRef.current.abort();
    };
  }, [selectedId, itemCount, backendPeriod, runComparison]);

  const handleCreateWatchlist = async (e) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned) {
      setCreateError("Enter a watchlist name.");
      return;
    }
    setCreating(true);
    setCreateError("");
    try {
      const created = await createWatchlist(cleaned);
      setNewName("");
      await fetchWatchlists(created?.watchlist_id);
    } catch (err) {
      const info = extractApiError(err, onUnauthorized);
      setCreateError(info.message);
    } finally {
      setCreating(false);
    }
  };

  const handleRenameSubmit = async (e) => {
    e.preventDefault();
    if (!selectedWatchlist) return;
    const cleaned = renameInput.trim();
    if (!cleaned) {
      setRenameError("Watchlist name cannot be empty.");
      return;
    }
    setRenameBusy(true);
    setRenameError("");
    try {
      await renameWatchlist(selectedWatchlist.watchlist_id, cleaned);
      setRenaming(false);
      await fetchWatchlists(selectedWatchlist.watchlist_id);
    } catch (err) {
      const info = extractApiError(err, onUnauthorized);
      setRenameError(info.message);
    } finally {
      setRenameBusy(false);
    }
  };

  const handleDeleteWatchlist = async () => {
    if (!selectedWatchlist) return;
    setDeleteBusy(true);
    try {
      await deleteWatchlist(selectedWatchlist.watchlist_id);
      setConfirmDelete(false);
      setSelectedId(null);
      await fetchWatchlists();
    } catch (err) {
      const info = extractApiError(err, onUnauthorized);
      setListError(info.message);
    } finally {
      setDeleteBusy(false);
    }
  };

  const handleAddCompany = async ({ ticker, market, company_name }) => {
    if (!selectedWatchlist) return;
    setCompanyMutationBusy(true);
    setCompanyError("");
    try {
      await addWatchlistCompany(selectedWatchlist.watchlist_id, {
        ticker,
        market,
        company_name,
      });
      setSearchQuery("");
      setSearchResults([]);
      setManualTicker("");
      setManualCompany("");
      setManualOpen(false);
      await fetchWatchlists(selectedWatchlist.watchlist_id);
    } catch (err) {
      const info = extractApiError(err, onUnauthorized);
      setCompanyError(info.message);
    } finally {
      setCompanyMutationBusy(false);
    }
  };

  const handleRemoveCompany = async (itemId) => {
    if (!selectedWatchlist) return;
    setCompanyMutationBusy(true);
    setCompanyError("");
    try {
      await removeWatchlistCompany(selectedWatchlist.watchlist_id, itemId);
      await fetchWatchlists(selectedWatchlist.watchlist_id);
    } catch (err) {
      const info = extractApiError(err, onUnauthorized);
      setCompanyError(info.message);
    } finally {
      setCompanyMutationBusy(false);
    }
  };

  const drilldownCompany = useMemo(() => {
    const companies = comparison?.companies || [];
    return companies.find((c) => c.ticker === drilldownTicker && c.status === "OK") || null;
  }, [comparison, drilldownTicker]);

  return (
    <div className="ta-watchlists-layout">
      {/* Left column: Watchlist Selector + Create + Company Management */}
      <aside className="ta-wl-sidebar">
        <div className="ta-section-card">
          <p className="ta-eyebrow">TASK 12.25 · PERSONAL WATCHLISTS</p>
          <h3>Create Watchlist</h3>
          <form onSubmit={handleCreateWatchlist} className="ta-wl-create-form">
            <input
              type="text"
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              placeholder="e.g. Indian IT Leaders"
              maxLength={120}
              disabled={creating}
            />
            <button type="submit" className="ta-btn-lime" disabled={creating}>
              {creating ? "Creating…" : "Create"}
            </button>
          </form>
          {createError && <p className="ta-err-inline">{createError}</p>}
        </div>

        <div className="ta-section-card">
          <div className="ta-wl-list-head">
            <h3>My Watchlists ({watchlists.length})</h3>
            <button
              type="button"
              className="ta-link-btn"
              onClick={() => fetchWatchlists(selectedId)}
              disabled={loadingList}
            >
              Refresh
            </button>
          </div>

          {listError && <div className="ta-alert-banner error">{listError}</div>}

          {loadingList ? (
            <p className="ta-muted">Loading watchlists…</p>
          ) : watchlists.length === 0 ? (
            <div className="ta-empty-mini">
              You have no watchlists yet. Create your first watchlist above to add 2+ companies and
              compare performance.
            </div>
          ) : (
            <div className="ta-wl-cards">
              {watchlists.map((wl) => {
                const active = wl.watchlist_id === selectedId;
                return (
                  <button
                    key={wl.watchlist_id}
                    type="button"
                    className={`ta-wl-card-btn ${active ? "active" : ""}`}
                    onClick={() => {
                      setSelectedId(wl.watchlist_id);
                      setRenaming(false);
                      setConfirmDelete(false);
                      setCompanyError("");
                    }}
                  >
                    <div className="ta-wl-card-top">
                      <strong>{wl.name}</strong>
                      <span
                        className={`ta-wl-ready-tag ${
                          wl.supports_comparison ? "ready" : "pending"
                        }`}
                      >
                        {wl.item_count} {wl.item_count === 1 ? "stock" : "stocks"}
                      </span>
                    </div>
                    <span className="ta-wl-card-sub">
                      {wl.supports_comparison
                        ? "Ready for Base-100 comparison"
                        : "Add 2+ companies to compare"}
                    </span>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </aside>

      {/* Main Column: Active Watchlist Editor + Comparison Chart + Per-Company Technical Drilldown */}
      <div className="ta-wl-main">
        {!selectedWatchlist ? (
          <div className="ta-empty-card">
            Select or create a watchlist to manage companies and run multi-stock comparisons.
          </div>
        ) : (
          <>
            {/* Active Watchlist Header + Rename / Delete */}
            <div className="ta-section-card">
              <div className="ta-wl-active-head">
                {renaming ? (
                  <form onSubmit={handleRenameSubmit} className="ta-wl-rename-form">
                    <input
                      type="text"
                      value={renameInput}
                      onChange={(e) => setRenameInput(e.target.value)}
                      maxLength={120}
                      autoFocus
                    />
                    <button type="submit" className="ta-btn-lime" disabled={renameBusy}>
                      {renameBusy ? "Saving…" : "Save"}
                    </button>
                    <button
                      type="button"
                      className="ta-btn-ghost"
                      onClick={() => {
                        setRenaming(false);
                        setRenameError("");
                      }}
                    >
                      Cancel
                    </button>
                    {renameError && <span className="ta-err-inline">{renameError}</span>}
                  </form>
                ) : (
                  <div>
                    <p className="ta-eyebrow">SELECTED WATCHLIST</p>
                    <div className="ta-wl-title-row">
                      <h2>{selectedWatchlist.name}</h2>
                      <span
                        className={`ta-wl-ready-tag ${
                          selectedWatchlist.supports_comparison ? "ready" : "pending"
                        }`}
                      >
                        {selectedWatchlist.supports_comparison
                          ? "Comparison Ready"
                          : `Need ${Math.max(0, 2 - selectedWatchlist.item_count)} more company`}
                      </span>
                    </div>
                  </div>
                )}

                {!renaming && (
                  <div className="ta-wl-actions">
                    <div className="ta-pill-row">
                      {HISTORICAL_RANGE_OPTIONS.map((opt) => (
                        <button
                          key={opt.id}
                          type="button"
                          className={`ta-pill-btn ${historicalRange === opt.id ? "active-lime" : ""}`}
                          onClick={() => setHistoricalRange(opt.id)}
                        >
                          {opt.label}
                        </button>
                      ))}
                    </div>
                    <button
                      type="button"
                      className="ta-btn-ghost"
                      onClick={() => {
                        setRenaming(true);
                        setRenameInput(selectedWatchlist.name);
                        setRenameError("");
                      }}
                    >
                      Rename
                    </button>
                    {!confirmDelete ? (
                      <button
                        type="button"
                        className="ta-btn-danger-ghost"
                        onClick={() => setConfirmDelete(true)}
                      >
                        Delete
                      </button>
                    ) : (
                      <div className="ta-confirm-delete-row">
                        <span>Confirm delete?</span>
                        <button
                          type="button"
                          className="ta-btn-danger"
                          disabled={deleteBusy}
                          onClick={handleDeleteWatchlist}
                        >
                          {deleteBusy ? "Deleting…" : "Yes, Delete"}
                        </button>
                        <button
                          type="button"
                          className="ta-btn-ghost"
                          onClick={() => setConfirmDelete(false)}
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Add Company Search */}
              <div className="ta-wl-add-section">
                <div className="ta-wl-search-wrap">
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
                    placeholder="Search company or ticker to add (e.g. TCS, INFY, AAPL, RELIANCE)…"
                    disabled={companyMutationBusy}
                    autoComplete="off"
                  />
                  {searching && <span className="ta-search-status">Searching…</span>}
                  {hasMinSearchLength &&
                    (displayedSearchResults.length > 0 || searchError || showEmptySearchState) && (
                      <div className="ta-search-dropdown" role="listbox">
                        {searchError ? (
                          <div className="ta-search-option" role="alert">
                            <span className="ta-neg-txt">{searchError}</span>
                          </div>
                        ) : displayedSearchResults.length > 0 ? (
                          displayedSearchResults.map((s) => {
                            const alreadyAdded = isCompanyAlreadyInWatchlist(selectedWatchlist, s);
                            return (
                              <button
                                key={`${s.market}-${s.ticker}`}
                                type="button"
                                className="ta-search-option"
                                disabled={companyMutationBusy || alreadyAdded}
                                onClick={() =>
                                  handleAddCompany({
                                    ticker: s.ticker,
                                    market: s.market,
                                    company_name: s.company_name,
                                  })
                                }
                              >
                                <div>
                                  <strong>{s.ticker}</strong>
                                  <span className="ta-muted"> · {s.company_name}</span>
                                </div>
                                <span className="ta-rel-tag">
                                  {alreadyAdded ? `Added · ${s.market}` : s.market}
                                </span>
                              </button>
                            );
                          })
                        ) : (
                          <div className="ta-search-option">
                            <span className="ta-muted">
                              No matching companies found for &ldquo;{trimmedSearchQuery}&rdquo;.
                            </span>
                          </div>
                        )}
                      </div>
                    )}
                </div>

                <button
                  type="button"
                  className="ta-link-btn"
                  onClick={() => setManualOpen((v) => !v)}
                >
                  {manualOpen ? "Hide manual ticker entry" : "+ Enter ticker directly"}
                </button>
              </div>

              {manualOpen && (
                <div className="ta-manual-add-row">
                  <input
                    type="text"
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
                    placeholder="Company name (e.g. Reliance Industries Ltd)"
                    value={manualCompany}
                    onChange={(e) => setManualCompany(e.target.value)}
                  />
                  <button
                    type="button"
                    className="ta-btn-lime"
                    disabled={companyMutationBusy || !manualTicker.trim() || !manualCompany.trim()}
                    onClick={() =>
                      handleAddCompany({
                        ticker: manualTicker.trim(),
                        market: manualMarket,
                        company_name: manualCompany.trim(),
                      })
                    }
                  >
                    Add
                  </button>
                </div>
              )}

              {companyError && <div className="ta-alert-banner error ta-top-gap">{companyError}</div>}

              {/* Stored Watchlist Items */}
              <div className="ta-wl-items-chips">
                {(selectedWatchlist.items || []).length === 0 ? (
                  <p className="ta-muted">
                    No companies in this watchlist yet. Search above to add stocks.
                  </p>
                ) : (
                  (selectedWatchlist.items || []).map((it) => (
                    <div key={it.item_id} className="ta-wl-item-chip">
                      <div>
                        <strong>{it.ticker}</strong>
                        <span className="ta-muted"> · {it.company_name}</span>
                        <span className="ta-rel-tag">{it.market}</span>
                      </div>
                      <button
                        type="button"
                        className="ta-chip-remove"
                        disabled={companyMutationBusy}
                        onClick={() => handleRemoveCompany(it.item_id)}
                        title={`Remove ${it.ticker}`}
                        aria-label={`Remove ${it.ticker}`}
                      >
                        ×
                      </button>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* Comparison Output / Status States */}
            {compareLoading ? (
              <div className="ta-section-card ta-loading-card">
                Loading Base-100 comparison and per-company technical series for{" "}
                <strong>{selectedWatchlist.name}</strong>…
              </div>
            ) : compareError ? (
              <div className="ta-section-card">
                <div className="ta-alert-banner error">{compareError}</div>
                <button
                  type="button"
                  className="ta-btn-lime ta-top-gap"
                  onClick={() => runComparison(selectedWatchlist.watchlist_id, historicalRange)}
                >
                  Retry Comparison
                </button>
              </div>
            ) : comparison ? (
              <>
                {comparison.message && (
                  <div
                    className={`ta-alert-banner ${
                      comparison.comparison_status === "ALL_COMPANIES_FAILED"
                        ? "error"
                        : comparison.failed_count > 0 || !comparison.comparison_ready
                        ? "warning"
                        : "info"
                    }`}
                  >
                    <strong>{comparison.comparison_status}:</strong> {comparison.message}
                  </div>
                )}

                {/* Failed Companies List */}
                {(comparison.companies || []).some((c) => c.status === "FAILED") && (
                  <div className="ta-section-card">
                    <h3>Provider / Data Failures</h3>
                    <div className="ta-failed-list">
                      {(comparison.companies || [])
                        .filter((c) => c.status === "FAILED")
                        .map((fc) => (
                          <div key={fc.item_id || fc.ticker} className="ta-failed-row">
                            <strong>
                              {fc.ticker} ({fc.market})
                            </strong>
                            <span className="ta-rel-tag">{fc.error_code || "ERROR"}</span>
                            <span className="ta-muted">{fc.error}</span>
                          </div>
                        ))}
                    </div>
                  </div>
                )}

                {/* Base-100 Comparison Chart (only when >= 2 succeeded or series ready) */}
                {comparison.comparison_ready && (comparison.normalised_series || []).length >= 2 && (
                  <ComparisonChartSVG
                    comparison={comparison}
                    historicalRange={historicalRange}
                  />
                )}

                {/* Summary Comparison Table (Strict scale separation: Normalised Index vs Raw Price) */}
                {(comparison.normalised_series || []).length > 0 && (
                  <div className="ta-section-card">
                    <div className="ta-section-head">
                      <h3>Watchlist Performance &amp; Drilldown</h3>
                      <button
                        type="button"
                        className="ta-btn-ghost"
                        onClick={() => runComparison(selectedWatchlist.watchlist_id, historicalRange)}
                      >
                        Refresh Live Data
                      </button>
                    </div>
                    <div className="ta-table-wrap">
                      <table className="ta-compare-table">
                        <thead>
                          <tr>
                            <th>Company</th>
                            <th>Market</th>
                            <th>Start Date</th>
                            <th>Latest Raw Close</th>
                            <th>Base-100 Return</th>
                            <th>Missing Dates</th>
                            <th>Technical Detail</th>
                          </tr>
                        </thead>
                        <tbody>
                          {(comparison.normalised_series || []).map((ns, idx) => {
                            const color = SERIES_PALETTE[idx % SERIES_PALETTE.length];
                            const sym = getCurrencySymbol(ns.market);
                            const isDrill = drilldownTicker === ns.ticker;
                            return (
                              <tr key={ns.item_id || ns.ticker} className={isDrill ? "selected" : ""}>
                                <td>
                                  <span className="ta-dot" style={{ background: color }} />{" "}
                                  <strong>{ns.ticker}</strong>
                                  <div className="ta-muted">{ns.company_name}</div>
                                </td>
                                <td>{ns.market}</td>
                                <td>{ns.first_valid_date}</td>
                                <td>
                                  {sym}
                                  {formatPrice(ns.latest_adjusted_close, ns.market)}
                                </td>
                                <td
                                  className={
                                    Number(ns.period_return_pct) >= 0 ? "ta-pos-txt" : "ta-neg-txt"
                                  }
                                >
                                  {formatSignedPct(ns.period_return_pct)}
                                </td>
                                <td>{ns.missing_timeline_dates_count}</td>
                                <td>
                                  <div className="ta-pill-row">
                                    <button
                                      type="button"
                                      className={`ta-pill-btn ${isDrill ? "active-lime" : ""}`}
                                      onClick={() => setDrilldownTicker(ns.ticker)}
                                    >
                                      {isDrill ? "Viewing Charts" : "View Charts"}
                                    </button>
                                    {onInspectInOverview && (
                                      <button
                                        type="button"
                                        className="ta-link-btn"
                                        onClick={() =>
                                          onInspectInOverview({
                                            symbol: ns.ticker,
                                            market: ns.market,
                                            company_name: ns.company_name,
                                          })
                                        }
                                      >
                                        Open in Overview ↗
                                      </button>
                                    )}
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {/* Isolated Per-Company Technical Chart Drilldown (Raw Currency Axes) */}
                {drilldownCompany?.technical_analysis && (
                  <div className="ta-drilldown-wrap">
                    <div className="ta-drilldown-banner">
                      <div>
                        <p className="ta-eyebrow">ISOLATED PER-COMPANY DRILLDOWN · RAW PRICE SCALE</p>
                        <h3>
                          {drilldownCompany.ticker} — {drilldownCompany.company_name} (
                          {drilldownCompany.market})
                        </h3>
                      </div>
                      <span className="ta-muted">
                        Displayed on its own raw {getCurrencySymbol(drilldownCompany.market)} price &amp;
                        indicator axes (never mixed with Base-100 scale)
                      </span>
                    </div>
                    <TechnicalChartsStack
                      key={drilldownCompany.ticker}
                      analysis={drilldownCompany.technical_analysis}
                      defaultOverlays={["sma_20", "sma_50"]}
                      defaultPanels={["rsi", "macd"]}
                    />
                  </div>
                )}
              </>
            ) : null}
          </>
        )}
      </div>
    </div>
  );
}
