import React from "react";
import { IconTrash } from "../components/Icons";
import type { SearchHistoryEntry, StockSearchResult } from "../types";

interface SearchHistoryViewProps {
  searchHistory: SearchHistoryEntry[];
  onSelectStock: (stock: StockSearchResult) => void;
  onRemoveItem: (market: string, ticker: string) => void;
  onClearAll: () => void;
}

export function SearchHistoryView({
  searchHistory,
  onSelectStock,
  onRemoveItem,
  onClearAll,
}: SearchHistoryViewProps) {
  return (
    <div className="search-history-tab-view">
      <div className="view-intro-bar view-intro-flex">
        <div>
          <h2 className="view-main-title">Search History</h2>
          <p className="view-main-subtitle">
            Companies you have searched and inspected in this workspace. Click any entry to reopen its full analysis.
          </p>
        </div>
        {searchHistory.length > 0 && (
          <button type="button" className="btn-trash-card" onClick={onClearAll}>
            <IconTrash size={14} /> Clear All History
          </button>
        )}
      </div>

      {searchHistory.length === 0 ? (
        <div className="empty-portfolio-state">
          <h3>No search history yet.</h3>
          <p>Use the search bar above to look up any company by name or ticker symbol.</p>
        </div>
      ) : (
        <div className="watchlist-grid">
          {searchHistory.map((item) => (
            <div
              key={`${item.market}:${item.ticker}`}
              className="watchlist-card-large"
              onClick={() => onSelectStock(item)}
            >
              <div className="card-top">
                <span className="card-ticker">{item.ticker}</span>
                <span className={`market-pill market-${item.market.toLowerCase()}`}>
                  {item.market}
                </span>
              </div>
              <div className="card-company">{item.company_name}</div>
              <div className="history-searched-at">
                Searched {new Date(item.searched_at).toLocaleString()}
              </div>
              <div className="card-footer-row">
                <span className="view-link">Open Analysis →</span>
                <button
                  type="button"
                  className="btn-trash-card"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemoveItem(item.market, item.ticker);
                  }}
                >
                  <IconTrash size={13} /> Remove
                </button>
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
