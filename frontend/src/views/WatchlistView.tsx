import React, { useMemo, useState } from "react";
import { customWatchlistsApi } from "../api";
import { IconCheck, IconTrash, IconTrendingUp } from "../components/Icons";
import { StockComparisonPanel } from "../components/StockComparisonPanel";
import { StockSearch } from "../components/StockSearch";
import type {
  CustomWatchlist,
  Market,
  StockComparisonResponse,
  StockSearchResult,
  WatchlistItem,
} from "../types";

interface WatchlistViewProps {
  watchlist: WatchlistItem[];
  customWatchlists: CustomWatchlist[];
  onSelectStock: (stock: StockSearchResult) => void;
  onRemoveItem: (id: number) => void;
  onCreateCustomWatchlist: (name: string, description?: string) => Promise<CustomWatchlist>;
  onRenameCustomWatchlist: (id: number, name: string, description?: string) => Promise<CustomWatchlist>;
  onDeleteCustomWatchlist: (id: number) => Promise<void>;
  onAddStockToCustomWatchlist: (
    watchlistId: number,
    stock: { ticker: string; market: Market }
  ) => Promise<any>;
  onRemoveStockFromCustomWatchlist: (watchlistId: number, itemId: number) => Promise<void>;
}

type ActiveListKey = "default" | number;

export function WatchlistView({
  watchlist,
  customWatchlists,
  onSelectStock,
  onRemoveItem,
  onCreateCustomWatchlist,
  onRenameCustomWatchlist,
  onDeleteCustomWatchlist,
  onAddStockToCustomWatchlist,
  onRemoveStockFromCustomWatchlist,
}: WatchlistViewProps) {
  const [activeListKey, setActiveListKey] = useState<ActiveListKey>("default");
  const [creating, setCreating] = useState(false);
  const [newName, setNewName] = useState("");
  const [newDesc, setNewDesc] = useState("");
  const [formBusy, setFormBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const [renaming, setRenaming] = useState(false);
  const [editName, setEditName] = useState("");
  const [editDesc, setEditDesc] = useState("");

  const [actionError, setActionError] = useState<string | null>(null);
  const [selectedKeys, setSelectedKeys] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);
  const [comparePeriod, setComparePeriod] = useState("6 months");
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState<string | null>(null);
  const [compareResult, setCompareResult] = useState<StockComparisonResponse | null>(null);

  const activeCustomList = useMemo(
    () =>
      typeof activeListKey === "number"
        ? customWatchlists.find((w) => w.id === activeListKey) || null
        : null,
    [activeListKey, customWatchlists]
  );

  const displayedItems = useMemo(() => {
    if (activeListKey === "default") {
      return watchlist.map((w) => ({
        id: w.id,
        ticker: w.ticker,
        market: w.market,
        company_name: w.company_name,
        key: `${w.market}:${w.ticker}`,
      }));
    }
    return (activeCustomList?.items || []).map((w) => ({
      id: w.id,
      ticker: w.ticker,
      market: w.market,
      company_name: w.company_name,
      key: `${w.market}:${w.ticker}`,
    }));
  }, [activeListKey, activeCustomList, watchlist]);

  const handleSwitchList = (nextKey: ActiveListKey) => {
    setActiveListKey(nextKey);
    setRenaming(false);
    setActionError(null);
    setSelectedKeys([]);
    setCompareOpen(false);
    setCompareResult(null);
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = newName.trim();
    if (!cleaned) {
      setFormError("Enter a watchlist name.");
      return;
    }
    setFormBusy(true);
    setFormError(null);
    try {
      const created = await onCreateCustomWatchlist(cleaned, newDesc.trim() || undefined);
      setNewName("");
      setNewDesc("");
      setCreating(false);
      handleSwitchList(created.id);
    } catch (err: any) {
      setFormError(err?.message || "Could not create watchlist.");
    } finally {
      setFormBusy(false);
    }
  };

  const handleRenameSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeCustomList) return;
    const cleaned = editName.trim();
    if (!cleaned) return;
    setFormBusy(true);
    setActionError(null);
    try {
      await onRenameCustomWatchlist(activeCustomList.id, cleaned, editDesc.trim() || undefined);
      setRenaming(false);
    } catch (err: any) {
      setActionError(err?.message || "Could not rename watchlist.");
    } finally {
      setFormBusy(false);
    }
  };

  const handleDeleteList = async () => {
    if (!activeCustomList) return;
    setActionError(null);
    try {
      await onDeleteCustomWatchlist(activeCustomList.id);
      handleSwitchList("default");
    } catch (err: any) {
      setActionError(err?.message || "Failed to delete watchlist.");
    }
  };

  const handleAddStockToActive = async (stock: StockSearchResult) => {
    if (!activeCustomList) return;
    setActionError(null);
    try {
      await onAddStockToCustomWatchlist(activeCustomList.id, {
        ticker: stock.ticker,
        market: stock.market,
      });
    } catch (err: any) {
      setActionError(err?.message || "Could not add stock to watchlist.");
    }
  };

  const toggleSelectForCompare = (key: string) => {
    setSelectedKeys((prev) => {
      if (prev.includes(key)) return prev.filter((k) => k !== key);
      if (prev.length >= 5) return prev;
      return [...prev, key];
    });
  };

  const runComparison = async (itemsToCompare: Array<{ ticker: string; market: Market }>, periodToUse: string) => {
    setCompareOpen(true);
    setCompareLoading(true);
    setCompareError(null);
    try {
      const data = await customWatchlistsApi.compare(itemsToCompare, periodToUse);
      setCompareResult(data);
    } catch (err: any) {
      setCompareError(err?.message || "Failed to run side-by-side comparison.");
    } finally {
      setCompareLoading(false);
    }
  };

  const handleCompareSelected = () => {
    const chosen = displayedItems
      .filter((item) => selectedKeys.includes(item.key))
      .map((item) => ({ ticker: item.ticker, market: item.market }));
    if (chosen.length < 2) return;
    runComparison(chosen, comparePeriod);
  };

  const handleCompareTopInList = () => {
    const top = displayedItems.slice(0, 4);
    if (top.length < 2) return;
    setSelectedKeys(top.map((i) => i.key));
    runComparison(
      top.map((i) => ({ ticker: i.ticker, market: i.market })),
      comparePeriod
    );
  };

  const handleComparePeriodChange = (nextPeriod: string) => {
    setComparePeriod(nextPeriod);
    const chosen = displayedItems
      .filter((item) => selectedKeys.includes(item.key))
      .map((item) => ({ ticker: item.ticker, market: item.market }));
    const targets = chosen.length >= 2 ? chosen : displayedItems.slice(0, 4).map((i) => ({ ticker: i.ticker, market: i.market }));
    if (targets.length >= 2) {
      runComparison(targets, nextPeriod);
    }
  };

  return (
    <div className="watchlist-tab-view">
      <div className="view-intro-bar view-intro-flex">
        <div>
          <h2 className="view-main-title">Watchlists &amp; Multi-Company Comparison</h2>
          <p className="view-main-subtitle">
            Organize custom watchlists across NSE, BSE, NASDAQ, and NYSE, and compare 2–5 stocks side by side.
          </p>
        </div>
        <button
          type="button"
          className="btn btn-primary watchlist-create-btn"
          onClick={() => {
            setCreating((prev) => !prev);
            setFormError(null);
          }}
        >
          {creating ? "Cancel" : "+ New Custom Watchlist"}
        </button>
      </div>

      {creating && (
        <form className="watchlist-create-card" onSubmit={handleCreateSubmit}>
          <div className="watchlist-form-fields">
            <input
              type="text"
              className="watchlist-text-input"
              placeholder="Watchlist name (e.g. Tech Leaders, NIFTY Core)"
              maxLength={60}
              value={newName}
              onChange={(e) => setNewName(e.target.value)}
              autoFocus
            />
            <input
              type="text"
              className="watchlist-text-input"
              placeholder="Optional description (e.g. High-margin AI & Cloud compounders)"
              maxLength={200}
              value={newDesc}
              onChange={(e) => setNewDesc(e.target.value)}
            />
            <button type="submit" className="btn btn-primary" disabled={formBusy}>
              {formBusy ? "Creating…" : "Create Watchlist"}
            </button>
          </div>
          {formError && <div className="watchlist-inline-error">{formError}</div>}
        </form>
      )}

      <div className="custom-watchlists-bar" role="tablist" aria-label="Watchlist Folders">
        <button
          type="button"
          role="tab"
          aria-selected={activeListKey === "default"}
          className={`watchlist-folder-pill ${activeListKey === "default" ? "active" : ""}`}
          onClick={() => handleSwitchList("default")}
        >
          <span>Starred Watchlist</span>
          <span className="folder-count">{watchlist.length}</span>
        </button>

        {customWatchlists.map((wl) => (
          <button
            key={wl.id}
            type="button"
            role="tab"
            aria-selected={activeListKey === wl.id}
            className={`watchlist-folder-pill ${activeListKey === wl.id ? "active" : ""}`}
            onClick={() => handleSwitchList(wl.id)}
          >
            <span>{wl.name}</span>
            <span className="folder-count">{wl.items.length}</span>
          </button>
        ))}
      </div>

      {activeCustomList && (
        <div className="custom-watchlist-toolbar-card">
          <div className="custom-watchlist-meta-row">
            {!renaming ? (
              <div className="custom-watchlist-title-info">
                <h3>{activeCustomList.name}</h3>
                {activeCustomList.description && <p>{activeCustomList.description}</p>}
              </div>
            ) : (
              <form className="watchlist-rename-form" onSubmit={handleRenameSubmit}>
                <input
                  type="text"
                  className="watchlist-text-input"
                  value={editName}
                  maxLength={60}
                  onChange={(e) => setEditName(e.target.value)}
                />
                <input
                  type="text"
                  className="watchlist-text-input"
                  value={editDesc}
                  maxLength={200}
                  placeholder="Optional description"
                  onChange={(e) => setEditDesc(e.target.value)}
                />
                <button type="submit" className="btn btn-primary" disabled={formBusy}>
                  Save
                </button>
                <button type="button" className="btn btn-secondary" onClick={() => setRenaming(false)}>
                  Cancel
                </button>
              </form>
            )}

            {!renaming && (
              <div className="custom-watchlist-actions">
                <button
                  type="button"
                  className="btn btn-secondary watchlist-sm-btn"
                  onClick={() => {
                    setEditName(activeCustomList.name);
                    setEditDesc(activeCustomList.description || "");
                    setRenaming(true);
                  }}
                >
                  Rename
                </button>
                <button type="button" className="btn-trash-card" onClick={handleDeleteList}>
                  <IconTrash size={13} /> Delete Watchlist
                </button>
              </div>
            )}
          </div>

          <div className="custom-watchlist-add-row">
            <div className="custom-watchlist-search-wrap">
              <StockSearch
                onSelectStock={handleAddStockToActive}
                selectedStock={null}
              />
            </div>
            {watchlist.length > 0 && (
              <div className="quick-import-starred">
                <span className="quick-import-label">Quick add from starred:</span>
                <div className="quick-import-chips">
                  {watchlist
                    .filter(
                      (s) =>
                        !activeCustomList.items.some(
                          (item) => item.ticker === s.ticker && item.market === s.market
                        )
                    )
                    .slice(0, 6)
                    .map((s) => (
                      <button
                        key={s.id}
                        type="button"
                        className="quick-import-chip"
                        onClick={() =>
                          handleAddStockToActive({
                            ticker: s.ticker,
                            market: s.market,
                            company_name: s.company_name,
                          })
                        }
                      >
                        + {s.ticker}
                      </button>
                    ))}
                </div>
              </div>
            )}
          </div>
          {actionError && <div className="watchlist-inline-error">{actionError}</div>}
        </div>
      )}

      {displayedItems.length >= 2 && (
        <div className="compare-action-bar">
          <div className="compare-action-copy">
            <strong>Compare Stocks Side by Side</strong>
            <span>
              {selectedKeys.length >= 2
                ? `${selectedKeys.length} stocks selected (max 5)`
                : "Select 2–5 stocks below, or quick-compare this watchlist."}
            </span>
          </div>
          <div className="compare-action-btns">
            {selectedKeys.length > 0 && (
              <button
                type="button"
                className="btn btn-secondary watchlist-sm-btn"
                onClick={() => setSelectedKeys([])}
              >
                Clear ({selectedKeys.length})
              </button>
            )}
            <button
              type="button"
              className="btn btn-primary watchlist-sm-btn"
              disabled={selectedKeys.length < 2 || compareLoading}
              onClick={handleCompareSelected}
            >
              <IconTrendingUp size={15} /> Compare Selected ({selectedKeys.length})
            </button>
            <button
              type="button"
              className="btn btn-secondary watchlist-sm-btn"
              disabled={compareLoading}
              onClick={handleCompareTopInList}
            >
              Compare Top {Math.min(4, displayedItems.length)}
            </button>
          </div>
        </div>
      )}

      {compareOpen && (
        <StockComparisonPanel
          comparison={compareResult}
          loading={compareLoading}
          error={compareError}
          period={comparePeriod}
          onPeriodChange={handleComparePeriodChange}
          onSelectStock={onSelectStock}
          onClose={() => setCompareOpen(false)}
        />
      )}

      {displayedItems.length === 0 ? (
        <div className="empty-portfolio-state">
          <h3>
            {activeCustomList
              ? `"${activeCustomList.name}" has no stocks yet.`
              : "Your starred watchlist is currently empty."}
          </h3>
          <p>
            {activeCustomList
              ? "Use the search bar or quick-add chips above to add companies and compare them."
              : "Search for any company and click the star icon to save it, or create a custom watchlist above."}
          </p>
        </div>
      ) : (
        <div className="watchlist-grid">
          {displayedItems.map((item) => {
            const isSelected = selectedKeys.includes(item.key);
            return (
              <div
                key={`${activeListKey}:${item.id}`}
                className={`watchlist-card-large ${isSelected ? "selected-for-compare" : ""}`}
                onClick={() =>
                  onSelectStock({
                    ticker: item.ticker,
                    market: item.market,
                    company_name: item.company_name,
                  })
                }
              >
                <div className="card-top">
                  <div className="card-identity-inline">
                    <span className="card-ticker">{item.ticker}</span>
                    <span className={`market-pill market-${item.market.toLowerCase()}`}>
                      {item.market}
                    </span>
                  </div>
                  {displayedItems.length >= 2 && (
                    <button
                      type="button"
                      className={`compare-select-chip ${isSelected ? "selected" : ""}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        toggleSelectForCompare(item.key);
                      }}
                      title={isSelected ? "Remove from comparison" : "Select to compare"}
                    >
                      {isSelected && <IconCheck size={12} />}
                      <span>{isSelected ? "Selected" : "Compare"}</span>
                    </button>
                  )}
                </div>
                <div className="card-company">{item.company_name}</div>
                <div className="card-footer-row">
                  <span className="view-link">Analyze Stock →</span>
                  <button
                    type="button"
                    className="btn-trash-card"
                    onClick={(e) => {
                      e.stopPropagation();
                      if (activeCustomList) {
                        onRemoveStockFromCustomWatchlist(activeCustomList.id, item.id);
                      } else {
                        onRemoveItem(item.id);
                      }
                    }}
                  >
                    <IconTrash size={13} /> Remove
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
