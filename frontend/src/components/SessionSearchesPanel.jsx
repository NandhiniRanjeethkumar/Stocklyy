import React from 'react';
import { getCurrencySymbol } from '../utils/formatters';

export default function SessionSearchesPanel({
  sessionSearches,
  watchlistToast,
  watchlistMenuKey,
  setWatchlistMenuKey,
  watchlistNames,
  newWatchlistName,
  setNewWatchlistName,
  fetchWatchlistNames,
  handleAddToWatchlist,
  onSelectTicker
}) {
  return (
    <div className="stockens-card" style={{ padding: '1rem 1.25rem', marginBottom: '1.5rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.75rem' }}>
        <div style={{ fontSize: '0.9rem', fontWeight: 800, color: 'var(--text-main)' }}>
          This Session's Searches
        </div>
        {watchlistToast && (
          <span style={{ fontSize: '0.78rem', fontWeight: 700, color: '#059669' }}>
            ✓ {watchlistToast}
          </span>
        )}
      </div>

      {sessionSearches.length === 0 ? (
        <p style={{ margin: 0, fontSize: '0.84rem', color: 'var(--text-faint)' }}>
          No tickers searched in this session yet.
        </p>
      ) : (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '0.7rem' }}>
          {sessionSearches.map((item) => {
            const cardKey = `${item.ticker}::${item.market}`;
            const menuOpen = watchlistMenuKey === cardKey;
            return (
              <div
                key={cardKey}
                style={{
                  position: 'relative',
                  background: 'var(--bg-subtle)',
                  border: '1px solid var(--border-soft)',
                  borderRadius: '10px',
                  padding: '0.75rem 0.9rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  alignItems: 'center',
                  gap: '0.5rem'
                }}
              >
                <div
                  onClick={() => onSelectTicker(item.ticker, item.market)}
                  style={{ cursor: 'pointer', minWidth: 0 }}
                >
                  <div style={{ fontSize: '0.92rem', fontWeight: 800, color: 'var(--text-main)' }}>
                    {item.ticker}
                  </div>
                  <div style={{ fontSize: '0.74rem', color: 'var(--text-faint)' }}>
                    {item.market}
                    {item.price != null ? ` · ${getCurrencySymbol(item.market)}${Number(item.price).toFixed(2)}` : ''}
                  </div>
                </div>

                <button
                  type="button"
                  onClick={() => {
                    setWatchlistMenuKey(menuOpen ? null : cardKey);
                    if (!menuOpen) fetchWatchlistNames();
                  }}
                  style={{
                    padding: '0.32rem 0.6rem',
                    borderRadius: '6px',
                    border: '1px solid var(--border-soft)',
                    background: 'var(--bg-surface)',
                    color: 'var(--brand-primary)',
                    fontSize: '0.74rem',
                    fontWeight: 700,
                    cursor: 'pointer',
                    whiteSpace: 'nowrap'
                  }}
                >
                  + Watchlist
                </button>

                {menuOpen && (
                  <div
                    style={{
                      position: 'absolute',
                      top: 'calc(100% + 6px)',
                      right: 0,
                      width: '210px',
                      zIndex: 50,
                      background: 'var(--bg-surface)',
                      border: '1px solid var(--border-soft)',
                      borderRadius: '10px',
                      padding: '0.55rem',
                      boxShadow: '0 10px 24px rgba(15, 23, 42, 0.18)'
                    }}
                  >
                    <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-faint)', marginBottom: '0.35rem', padding: '0 0.25rem' }}>
                      Save {item.ticker} to...
                    </div>

                    <div style={{ display: 'flex', flexDirection: 'column', gap: '0.2rem', maxHeight: '130px', overflowY: 'auto' }}>
                      {watchlistNames.map((name) => (
                        <button
                          key={name}
                          type="button"
                          onClick={() => handleAddToWatchlist(item, name)}
                          style={{
                            textAlign: 'left',
                            padding: '0.38rem 0.5rem',
                            borderRadius: '6px',
                            border: 'none',
                            background: 'transparent',
                            color: 'var(--text-main)',
                            fontSize: '0.79rem',
                            fontWeight: 600,
                            cursor: 'pointer'
                          }}
                        >
                          {name}
                        </button>
                      ))}
                    </div>

                    <div style={{ borderTop: '1px solid var(--border-soft)', marginTop: '0.4rem', paddingTop: '0.4rem', display: 'flex', gap: '0.3rem' }}>
                      <input
                        type="text"
                        value={newWatchlistName}
                        onChange={(e) => setNewWatchlistName(e.target.value)}
                        placeholder="New watchlist..."
                        style={{
                          flex: 1,
                          minWidth: 0,
                          padding: '0.3rem 0.45rem',
                          borderRadius: '6px',
                          border: '1px solid var(--border-soft)',
                          fontSize: '0.75rem'
                        }}
                      />
                      <button
                        type="button"
                        onClick={() => {
                          if (newWatchlistName.trim()) {
                            handleAddToWatchlist(item, newWatchlistName);
                          }
                        }}
                        style={{
                          padding: '0.3rem 0.5rem',
                          borderRadius: '6px',
                          border: 'none',
                          background: 'var(--brand-primary)',
                          color: '#ffffff',
                          fontSize: '0.74rem',
                          fontWeight: 700,
                          cursor: 'pointer'
                        }}
                      >
                        Add
                      </button>
                    </div>
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}