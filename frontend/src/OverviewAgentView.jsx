import React from 'react';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  Legend
} from 'recharts';
import { formatCompact, getCurrencySymbol } from './utils/formatters';

export default function OverviewAgentView({
  activeResult,
  ohlcvData,
  market,
  bioExpanded,
  setBioExpanded
}) {
  if (!activeResult) return null;

  const displayCurrency = getCurrencySymbol(activeResult?.market || market);

  const overviewStats = (() => {
    if (!Array.isArray(ohlcvData) || ohlcvData.length === 0) return null;
    const closes = ohlcvData.map((r) => Number(r.Close)).filter(Number.isFinite);
    const highs = ohlcvData.map((r) => Number(r.High)).filter(Number.isFinite);
    const lows = ohlcvData.map((r) => Number(r.Low)).filter(Number.isFinite);
    const vols = ohlcvData.map((r) => Number(r.Volume)).filter(Number.isFinite);
    if (!closes.length) return null;

    const firstClose = closes[0];
    const lastClose = closes[closes.length - 1];
    const absChange = lastClose - firstClose;
    const pctChange = firstClose > 0 ? (absChange / firstClose) * 100 : 0;
    const periodHigh = highs.length ? Math.max(...highs) : lastClose;
    const periodLow = lows.length ? Math.min(...lows) : lastClose;
    const rangePct = periodHigh > periodLow ? ((lastClose - periodLow) / (periodHigh - periodLow)) * 100 : 50;
    const avgVol = vols.length ? vols.reduce((s, v) => s + v, 0) / vols.length : null;
    return { absChange, pctChange, periodHigh, periodLow, rangePct, avgVol, lastClose };
  })();

  const financialsChartData = (() => {
    const fin = activeResult?.financials;
    if (!Array.isArray(fin) || fin.length === 0) return [];
    const dateCols = Object.keys(fin[0]).filter((k) => k !== 'metric').sort();
    return dateCols.map((dateCol) => {
      const entry = { year: dateCol.slice(0, 4) };
      fin.forEach((row) => {
        if (row[dateCol] !== null && row[dateCol] !== undefined) {
          entry[row.metric] = Number((Number(row[dateCol]) / 1e6).toFixed(2));
        }
      });
      return entry;
    });
  })();

  const financialMetricNames = Array.isArray(activeResult?.financials)
    ? activeResult.financials.map((r) => r.metric)
    : [];
  const finBarColors = ['#4f46e5', '#0ea5e9', '#10b981', '#f59e0b'];

  return (
    <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', flexWrap: 'wrap', gap: '1rem', marginBottom: '1.25rem' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
            <h2 style={{ margin: 0, fontSize: '1.35rem', fontWeight: 800, color: 'var(--text-main)' }}>{activeResult.company_name || activeResult.ticker}</h2>
            <span style={{ background: 'var(--brand-soft)', color: 'var(--brand-primary)', fontSize: '0.76rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>{activeResult.ticker} · {activeResult.market}</span>
          </div>
          <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.84rem', color: 'var(--text-faint)' }}>
            Period: <strong>{activeResult.requested_period}</strong>{activeResult.profile?.sector ? ` · ${activeResult.profile.sector}` : ''}
          </p>
        </div>

        {activeResult.result_price !== null && activeResult.result_price !== undefined && (
          <div style={{ textAlign: 'right' }}>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, textTransform: 'uppercase' }}>Latest Close</div>
            <div style={{ fontSize: '1.55rem', fontWeight: 800, color: 'var(--text-main)' }}>{displayCurrency}{Number(activeResult.result_price).toFixed(2)}</div>
          </div>
        )}
      </div>

      {overviewStats && (
        <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '0.85rem', marginBottom: '1.4rem' }}>
          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Period Return ({activeResult.requested_period})</div>
            <div style={{ fontSize: '1.25rem', fontWeight: 800, marginTop: '0.2rem', color: overviewStats.pctChange >= 0 ? '#059669' : '#dc2626' }}>{overviewStats.pctChange >= 0 ? '+' : ''}{overviewStats.pctChange.toFixed(2)}%</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>{overviewStats.absChange >= 0 ? '+' : ''}{displayCurrency}{overviewStats.absChange.toFixed(2)} net move</div>
          </div>
          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Period Range (Low – High)</div>
            <div style={{ fontSize: '0.84rem', fontWeight: 700, color: 'var(--text-main)', marginTop: '0.25rem', display: 'flex', justifyContent: 'space-between' }}>
              <span>{displayCurrency}{overviewStats.periodLow.toFixed(0)}</span><span>{displayCurrency}{overviewStats.periodHigh.toFixed(0)}</span>
            </div>
            <div style={{ height: '7px', background: 'var(--border-soft)', borderRadius: '999px', position: 'relative', marginTop: '0.38rem' }}>
              <div style={{ position: 'absolute', left: 0, top: 0, bottom: 0, width: `${Math.min(Math.max(overviewStats.rangePct, 4), 100)}%`, background: 'var(--brand-primary)', borderRadius: '999px' }} />
            </div>
          </div>
          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Market Cap</div>
            <div style={{ fontSize: '1.25rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>{formatCompact(activeResult.profile?.market_cap, displayCurrency)}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Total company value</div>
          </div>
          <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
            <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Avg Daily Volume</div>
            <div style={{ fontSize: '1.25rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>{formatCompact(overviewStats.avgVol)}</div>
            <div style={{ fontSize: '0.75rem', color: 'var(--text-muted)' }}>Shares traded / day</div>
          </div>
        </div>
      )}

      <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>Price Trend (Closing Price)</h3>
      {ohlcvData.length === 0 ? (
        <p style={{ color: 'var(--text-faint)', fontSize: '0.9rem' }}>No chart data available.</p>
      ) : (
        <>
          <div style={{ width: '100%', height: '260px', marginBottom: '1rem' }}>
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={ohlcvData}>
                <defs>
                  <linearGradient id="stockensPriceGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.22} />
                    <stop offset="95%" stopColor="#4f46e5" stopOpacity={0.0} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="Date" tick={{ fontSize: 11, fill: '#64748b' }} />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11, fill: '#64748b' }} />
                <Tooltip />
                <Area type="monotone" dataKey="Close" stroke="#4f46e5" strokeWidth={2.2} fillOpacity={1} fill="url(#stockensPriceGrad)" />
              </AreaChart>
            </ResponsiveContainer>
          </div>

          <h4 style={{ margin: '0 0 0.5rem 0', fontSize: '0.9rem', fontWeight: 700, color: 'var(--text-muted)' }}>Trading Volume (Liquidity Activity)</h4>
          <div style={{ width: '100%', height: '130px', marginBottom: '1.5rem' }}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={ohlcvData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                <XAxis dataKey="Date" hide />
                <YAxis tick={{ fontSize: 10, fill: '#64748b' }} tickFormatter={(v) => formatCompact(v)} width={52} />
                <Tooltip formatter={(v) => Number(v).toLocaleString()} />
                <Bar dataKey="Volume" fill="#6366f1" fillOpacity={0.7} radius={[2, 2, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </>
      )}

      {activeResult.profile && (
        <div style={{ background: 'var(--bg-subtle)', padding: '1rem 1.15rem', borderRadius: '10px', border: '1px solid var(--border-soft)', marginBottom: '1.5rem' }}>
          <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', fontSize: '0.84rem', marginBottom: '0.5rem', color: 'var(--text-main)' }}>
            <span><strong>Sector:</strong> {activeResult.profile.sector}</span>
            <span><strong>Industry:</strong> {activeResult.profile.industry}</span>
            {activeResult.profile.market_cap && <span><strong>Market Cap:</strong> {formatCompact(activeResult.profile.market_cap, displayCurrency)}</span>}
            {activeResult.profile.website && activeResult.profile.website !== 'N/A' && (
              <span><strong>Website:</strong> <a href={activeResult.profile.website} target="_blank" rel="noreferrer" style={{ color: 'var(--brand-primary)', fontWeight: 600 }}>{activeResult.profile.website}</a></span>
            )}
          </div>
          <p style={{ margin: 0, fontSize: '0.88rem', color: 'var(--text-muted)', lineHeight: '1.55', display: bioExpanded ? 'block' : '-webkit-box', WebkitLineClamp: bioExpanded ? 'unset' : 3, WebkitBoxOrient: 'vertical', overflow: 'hidden' }}>
            {activeResult.profile.summary}
          </p>
          {activeResult.profile.summary && activeResult.profile.summary.length > 260 && (
            <button type="button" onClick={() => setBioExpanded((prev) => !prev)} style={{ marginTop: '0.45rem', background: 'none', border: 'none', padding: 0, color: 'var(--brand-primary)', fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer' }}>
              {bioExpanded ? 'Show less ▲' : 'Read full company overview ▼'}
            </button>
          )}
        </div>
      )}

      <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>📑 Key Financial Statements (Annual)</h3>
      {!activeResult.financials || activeResult.financials.length === 0 ? (
        <p style={{ color: 'var(--text-faint)', fontSize: '0.88rem' }}>No financial statement records available for this ticker.</p>
      ) : (
        <>
          {financialsChartData.length > 0 && (
            <div style={{ width: '100%', height: '240px', marginBottom: '1rem' }}>
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={financialsChartData}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" vertical={false} />
                  <XAxis dataKey="year" tick={{ fontSize: 12, fontWeight: 700, fill: '#64748b' }} />
                  <YAxis tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={(v) => `${displayCurrency}${v}M`} width={78} />
                  <Tooltip formatter={(v) => `${displayCurrency}${Number(v).toLocaleString()}M`} />
                  <Legend wrapperStyle={{ fontSize: '12px' }} />
                  {financialMetricNames.map((name, i) => (
                    <Bar key={name} dataKey={name} fill={finBarColors[i % finBarColors.length]} radius={[4, 4, 0, 0]} />
                  ))}
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          <div style={{ overflowX: 'auto', border: '1px solid var(--border-soft)', borderRadius: '10px', marginBottom: '1.5rem' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.86rem' }}>
              <thead>
                <tr style={{ background: 'var(--bg-subtle)', textAlign: 'left', color: 'var(--text-muted)' }}>
                  <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Metric</th>
                  {Object.keys(activeResult.financials[0]).filter((key) => key !== 'metric').map((dateCol) => (
                    <th key={dateCol} style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>{dateCol}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {activeResult.financials.map((row, idx) => (
                  <tr key={idx} style={{ borderBottom: '1px solid var(--border-soft)' }}>
                    <td style={{ padding: '8px 12px', fontWeight: 700 }}>{row.metric}</td>
                    {Object.keys(row).filter((key) => key !== 'metric').map((dateCol) => (
                      <td key={dateCol} style={{ padding: '8px 12px' }}>
                        {row[dateCol] !== null && row[dateCol] !== undefined ? `${displayCurrency}${(row[dateCol] / 1e6).toLocaleString(undefined, { maximumFractionDigits: 2 })}M` : 'N/A'}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      <h3 style={{ margin: '0 0 0.75rem 0', fontSize: '1rem', fontWeight: 700 }}>OHLCV Historical Data</h3>
      {ohlcvData.length === 0 ? (
        <p style={{ color: 'var(--text-faint)' }}>No OHLCV records available for this query yet.</p>
      ) : (
        <div style={{ maxHeight: '280px', overflowY: 'auto', border: '1px solid var(--border-soft)', borderRadius: '10px', marginBottom: '1.25rem' }}>
          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.86rem' }}>
            <thead>
              <tr style={{ background: 'var(--bg-subtle)', textAlign: 'left', color: 'var(--text-muted)', position: 'sticky', top: 0 }}>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Date</th>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Open</th>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>High</th>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Low</th>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Close</th>
                <th style={{ padding: '10px 12px', borderBottom: '1px solid var(--border-soft)' }}>Volume</th>
              </tr>
            </thead>
            <tbody>
              {ohlcvData.map((row, index) => (
                <tr key={index} style={{ borderBottom: '1px solid var(--border-soft)' }}>
                  <td style={{ padding: '8px 12px', fontWeight: 600 }}>{row.Date}</td>
                  <td style={{ padding: '8px 12px' }}>{row.Open != null ? row.Open.toFixed(2) : 'N/A'}</td>
                  <td style={{ padding: '8px 12px' }}>{row.High != null ? row.High.toFixed(2) : 'N/A'}</td>
                  <td style={{ padding: '8px 12px' }}>{row.Low != null ? row.Low.toFixed(2) : 'N/A'}</td>
                  <td style={{ padding: '8px 12px', fontWeight: 700 }}>{row.Close != null ? row.Close.toFixed(2) : 'N/A'}</td>
                  <td style={{ padding: '8px 12px', color: 'var(--text-muted)' }}>{row.Volume != null ? row.Volume.toLocaleString() : 'N/A'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <div style={{ paddingTop: '0.75rem', borderTop: '1px solid var(--border-soft)', fontSize: '0.8rem', color: 'var(--text-faint)', display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.5rem' }}>
        <span><strong>Data Source:</strong> {activeResult.source || 'Yahoo Finance (yfinance)'}</span>
        <span><strong>Retrieved At:</strong> {activeResult.retrieved_at ? new Date(activeResult.retrieved_at).toLocaleString() : 'Just now'}</span>
      </div>
    </section>
  );
}