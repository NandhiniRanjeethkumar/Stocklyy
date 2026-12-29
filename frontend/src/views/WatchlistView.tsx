import React from "react";
import { IconTrash } from "../components/Icons";
import type { StockSearchResult, WatchlistItem } from "../types";

interface WatchlistViewProps {
  watchlist: WatchlistItem[];
  onSelectStock: (stock: StockSearchResult) => void;
  onRemoveItem: (id: number) => void;
}

export function WatchlistView({
  watchlist,
  onSelectStock,
  onRemoveItem,
}: WatchlistViewProps) {
  return (
    <div className="watchlist-tab-view">
      <div className="view-intro-bar">
        <h2 className="view-main-title">Saved Watchlist Portfolio</h2>
        <p className="view-main-subtitle">
          Your saved stocks across NSE, BSE, NASDAQ, and NYSE exchanges.
        </p>
      </div>

      {watchlist.length === 0 ? (
        <div className="empty-portfolio-state">
          <h3>Your watchlist is currently empty.</h3>
          <p>Search for any company and click the star icon to save it for tracking.</p>
        </div>
      ) : (
        <div className="watchlist-grid">
          {watchlist.map((item) => (
            <div
              key={item.id}
              className="watchlist-card-large"
              onClick={() =>
                onSelectStock({
                  ticker: item.ticker,
                  market: item.market,
                  company_name: item.company_name,
                })
              }
            >
              <div className="card-top">
                <span className="card-ticker">{item.ticker}</span>
                <span className={`market-pill market-${item.market.toLowerCase()}`}>
                  {item.market}
                </span>
              </div>
              <div className="card-company">{item.company_name}</div>
              <div className="card-footer-row">
                <span className="view-link">Analyze Stock →</span>
                <button
                  type="button"
                  className="btn-trash-card"
                  onClick={(e) => {
                    e.stopPropagation();
                    onRemoveItem(item.id);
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
