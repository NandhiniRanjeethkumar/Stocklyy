import React from 'react';
import { Clock, RefreshCw } from 'lucide-react';

export default function ResearchHistoryTab({
  history,
  reportHistory,
  expandedHistoryCard,
  setExpandedHistoryCard,
  onRefresh
}) {
  const groupedReports = reportHistory.reduce((acc, r) => {
    const key = `${r.ticker}::${r.market}`;
    if (!acc[key]) acc[key] = { ticker: r.ticker, market: r.market, count: 0, latest: r.created_at };
    acc[key].count += 1;
    if (r.created_at && (!acc[key].latest || r.created_at > acc[key].latest)) {
      acc[key].latest = r.created_at;
    }
    return acc;
  }, {});
  const groupedList = Object.values(groupedReports).sort((a, b) => b.count - a.count);

  const getSpan = (items, dateKey) => {
    const dates = items
      .map((i) => i[dateKey])
      .filter(Boolean)
      .map((d) => new Date(d))
      .filter((d) => !Number.isNaN(d.getTime()))
      .sort((a, b) => a - b);
    if (!dates.length) return 'No records yet';
    const fmt = (d) => d.toLocaleDateString(undefined, { month: 'short', day: 'numeric', year: 'numeric' });
    return dates.length === 1 ? fmt(dates[0]) : `${fmt(dates[0])} – ${fmt(dates[dates.length - 1])}`;
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: '1.15rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
          <Clock size={20} color="var(--brand-primary)" />
          <h2 style={{ margin: 0, fontSize: '1.3rem', fontWeight: 800, color: 'var(--text-main)' }}>Research History</h2>
        </div>
        <button
          type="button"
          onClick={onRefresh}
          style={{ padding: '0.45rem 0.85rem', background: 'var(--bg-surface)', color: 'var(--text-main)', border: '1px solid var(--border-soft)', borderRadius: '8px', cursor: 'pointer', fontSize: '0.82rem', fontWeight: 700, display: 'inline-flex', alignItems: 'center', gap: '0.35rem' }}
        >
          <RefreshCw size={13} />
          <span>Refresh</span>
        </button>
      </div>

      {/* 2 Summary Cards */}
      <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '1rem' }}>
        <button
          type="button"
          onClick={() => setExpandedHistoryCard((prev) => (prev === 'reports' ? null : 'reports'))}
          className="stockens-card"
          style={{
            padding: '1.35rem',
            textAlign: 'left',
            cursor: 'pointer',
            border: expandedHistoryCard === 'reports' ? '2px solid var(--brand-primary)' : '1px solid var(--border-soft)',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            minHeight: '132px'
          }}
        >
          <div>
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--brand-primary)', textTransform: 'uppercase', letterSpacing: '0.03em' }}>
              Saved Reports
            </div>
            <div style={{ fontSize: '1.9rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>
              {reportHistory.length}
            </div>
            <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              Across {groupedList.length} {groupedList.length === 1 ? 'ticker' : 'tickers'} · Click to {expandedHistoryCard === 'reports' ? 'collapse' : 'expand'}
            </div>
          </div>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.85rem' }}>
            Span: {getSpan(reportHistory, 'created_at')}
          </div>
        </button>

        <button
          type="button"
          onClick={() => setExpandedHistoryCard((prev) => (prev === 'searches' ? null : 'searches'))}
          className="stockens-card"
          style={{
            padding: '1.35rem',
            textAlign: 'left',
            cursor: 'pointer',
            border: expandedHistoryCard === 'searches' ? '2px solid var(--brand-primary)' : '1px solid var(--border-soft)',
            display: 'flex',
            flexDirection: 'column',
            justifyContent: 'space-between',
            minHeight: '132px'
          }}
        >
          <div>
            <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--accent-mint)', textTransform: 'uppercase', letterSpacing: '0.03em' }}>
              Ticker Searches
            </div>
            <div style={{ fontSize: '1.9rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>
              {history.length}
            </div>
            <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>
              Total logged queries · Click to {expandedHistoryCard === 'searches' ? 'collapse' : 'expand'}
            </div>
          </div>
          <div style={{ fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.85rem' }}>
            Span: {getSpan(history, 'created_at')}
          </div>
        </button>
      </div>

      {/* Expanded Saved Reports (Grouped by Ticker) */}
      {expandedHistoryCard === 'reports' && (
        <div className="stockens-card" style={{ padding: '1.25rem' }}>
          <h3 style={{ margin: '0 0 0.85rem 0', fontSize: '1rem', fontWeight: 800 }}>Saved Reports by Ticker</h3>
          {groupedList.length === 0 ? (
            <p style={{ color: 'var(--text-faint)', margin: 0, fontSize: '0.88rem' }}>No saved reports yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem' }}>
              {groupedList.map((g) => (
                <div key={`${g.ticker}-${g.market}`} style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', padding: '0.75rem 1rem', borderRadius: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <div>
                    <strong>{g.ticker}</strong> <span style={{ color: 'var(--text-faint)', fontSize: '0.84rem' }}>({g.market})</span>
                  </div>
                  <span style={{ fontSize: '0.8rem', fontWeight: 700, padding: '0.2rem 0.65rem', borderRadius: '999px', background: 'var(--brand-soft)', color: 'var(--brand-primary)' }}>
                    {g.count} {g.count === 1 ? 'report' : 'reports'}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Expanded Full Search History */}
      {expandedHistoryCard === 'searches' && (
        <div className="stockens-card" style={{ padding: '1.25rem' }}>
          <h3 style={{ margin: '0 0 0.85rem 0', fontSize: '1rem', fontWeight: 800 }}>Full Search Log</h3>
          {history.length === 0 ? (
            <p style={{ color: 'var(--text-faint)', margin: 0, fontSize: '0.88rem' }}>No searches logged yet.</p>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.5rem', maxHeight: '420px', overflowY: 'auto' }}>
              {history.map((item) => (
                <div key={item.id} style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', padding: '0.7rem 0.95rem', borderRadius: '10px', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem' }}>
                  <div style={{ fontSize: '0.88rem' }}>
                    <strong>{item.ticker}</strong> <span style={{ color: 'var(--text-faint)' }}>({item.market}) · {item.requested_period}</span>
                  </div>
                  <span style={{ fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px', background: item.status === 'Completed' ? 'var(--accent-mint-soft)' : '#fef2f2', color: item.status === 'Completed' ? 'var(--accent-mint)' : '#dc2626' }}>
                    {item.status}
                  </span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
}