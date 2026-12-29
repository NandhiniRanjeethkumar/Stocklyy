import React from 'react';
import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  Tooltip,
  ResponsiveContainer,
  CartesianGrid,
  ReferenceLine
} from 'recharts';
import { formatNumber, formatCompact, formatPct, getCurrencySymbol } from './utils/formatters';
import { MarginBar } from './components/DashboardCharts';

export default function FundamentalAgentView({
  currentFundTicker,
  currentFundMarket,
  fundamentalData,
  fundamentalLoading,
  fundamentalError,
  onRefresh
}) {
  return (
    <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1.15rem' }}>
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem' }}>
            <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800 }}>
              🧭 Fundamental Analysis{currentFundTicker ? `: ${currentFundTicker}` : ''}
            </h2>
            <span style={{ background: 'var(--accent-mint-soft)', color: 'var(--accent-mint)', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.55rem', borderRadius: '999px' }}>
              Agent Active
            </span>
          </div>
          <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.83rem', color: 'var(--text-faint)' }}>
            Market: <strong>{currentFundMarket}</strong>
            {fundamentalData?.as_of_date ? ` · As of ${fundamentalData.as_of_date}` : ''}
            {fundamentalData?.source ? ` · ${fundamentalData.source}` : ''}
          </p>
        </div>

        {currentFundTicker && (
          <button
            type="button"
            onClick={() => onRefresh(currentFundTicker, currentFundMarket)}
            disabled={fundamentalLoading}
            style={{ padding: '0.45rem 0.9rem', background: '#f8fafc', color: '#0f172a', border: '1px solid var(--border-soft)', borderRadius: '8px', cursor: 'pointer', fontSize: '0.82rem', fontWeight: 700 }}
          >
            {fundamentalLoading ? 'Refreshing...' : '↻ Refresh Agent'}
          </button>
        )}
      </div>

      {fundamentalError && (
        <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.8rem', borderRadius: '8px', fontSize: '0.88rem' }}>
          {fundamentalError}
        </div>
      )}

      {!fundamentalData && !fundamentalLoading && !fundamentalError && (
        <div style={{ background: '#f8fafc', border: '1px dashed #cbd5e1', borderRadius: '10px', padding: '1.25rem', color: 'var(--text-muted)', fontSize: '0.9rem' }}>
          Pick a ticker like <strong>TCS</strong>, <strong>INFY</strong>, or <strong>RELIANCE</strong> above and click <strong>Fundamental Analysis Agent</strong> to inspect valuation, profitability margins, peers, and data-quality flags.
        </div>
      )}

      {fundamentalData && (() => {
        const fCurr = getCurrencySymbol(fundamentalData.market || currentFundMarket);
        const dte = Number(fundamentalData.debt_and_stability?.debt_to_equity);
        const hasDte = Number.isFinite(dte);
        const dteLabel = !hasDte ? 'N/A' : dte < 0.5 ? 'Low Leverage' : dte < 1.2 ? 'Moderate' : 'High Leverage';
        const dteColor = !hasDte ? '#64748b' : dte < 0.5 ? '#059669' : dte < 1.2 ? '#d97706' : '#dc2626';
        const dteBarPct = hasDte ? Math.min((dte / 2.0) * 100, 100) : 0;

        const pe = Number(fundamentalData.valuation_and_ratios?.pe_ratio);
        const pb = Number(fundamentalData.valuation_and_ratios?.pb_ratio);
        const roe = Number(fundamentalData.valuation_and_ratios?.roe_pct);

        const peers = fundamentalData.peer_comparison?.peers || [];
        const peerChartData = peers.map((p) => ({
          symbol: p.peer_symbol,
          change: Number(p.change_vs_prev_close_pct ?? 0)
        }));

        return (
          <div>
            {fundamentalData.investment_takeaway && (
              <div style={{ background: 'linear-gradient(135deg, rgba(79,70,229,0.08) 0%, rgba(16,185,129,0.08) 100%)', border: '1px solid var(--border-soft)', borderRadius: '12px', padding: '1.1rem 1.25rem', marginBottom: '1.25rem' }}>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.5rem', marginBottom: '0.35rem' }}>
                  <span style={{ background: 'var(--brand-primary)', color: '#fff', fontSize: '0.75rem', fontWeight: 700, padding: '0.2rem 0.6rem', borderRadius: '999px' }}>
                    {fundamentalData.investment_takeaway.stance}
                  </span>
                </div>
                <p style={{ margin: '0 0 0.35rem 0', color: 'var(--text-main)', fontWeight: 700, fontSize: '0.96rem' }}>
                  {fundamentalData.investment_takeaway.one_liner}
                </p>
                <p style={{ margin: '0 0 0.4rem 0', fontSize: '0.88rem', color: 'var(--text-muted)' }}>
                  {fundamentalData.investment_takeaway.action_guidance}
                </p>
                {fundamentalData.investment_takeaway.disclaimer && (
                  <small style={{ color: 'var(--text-faint)' }}>{fundamentalData.investment_takeaway.disclaimer}</small>
                )}
              </div>
            )}

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(175px, 1fr))', gap: '0.85rem', marginBottom: '1.25rem' }}>
              <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem' }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Latest Revenue</div>
                <div style={{ fontSize: '1.28rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>{formatCompact(fundamentalData.revenue_and_earnings?.latest_revenue, fCurr)}</div>
                <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>Top-line annual scale</div>
              </div>
              <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem' }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>Net Income</div>
                <div style={{ fontSize: '1.28rem', fontWeight: 800, color: '#059669', marginTop: '0.2rem' }}>{formatCompact(fundamentalData.revenue_and_earnings?.latest_net_income, fCurr)}</div>
                <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>Bottom-line profit</div>
              </div>
              <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem' }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>P/E Ratio</div>
                <div style={{ fontSize: '1.28rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>{Number.isFinite(pe) ? `${pe.toFixed(2)}x` : 'N/A'}</div>
                <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>Price per unit profit</div>
              </div>
              <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem' }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>P/B Ratio</div>
                <div style={{ fontSize: '1.28rem', fontWeight: 800, color: 'var(--text-main)', marginTop: '0.2rem' }}>{Number.isFinite(pb) ? `${pb.toFixed(2)}x` : 'N/A'}</div>
                <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>Price vs book assets</div>
              </div>
              <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem' }}>
                <div style={{ fontSize: '0.72rem', fontWeight: 700, color: 'var(--text-faint)', textTransform: 'uppercase' }}>ROE</div>
                <div style={{ fontSize: '1.28rem', fontWeight: 800, color: Number.isFinite(roe) && roe >= 15 ? '#059669' : 'var(--text-main)', marginTop: '0.2rem' }}>{Number.isFinite(roe) ? `${roe.toFixed(2)}%` : 'N/A'}</div>
                <div style={{ fontSize: '0.73rem', color: 'var(--text-muted)', marginTop: '0.15rem' }}>{Number.isFinite(roe) && roe >= 15 ? 'Strong (>15% benchmark)' : 'Return on equity'}</div>
              </div>
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '1rem', marginBottom: '1.25rem' }}>
              <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                <h4 style={{ margin: '0 0 0.75rem 0', fontSize: '0.92rem', color: 'var(--text-main)' }}>Profitability Margins</h4>
                <MarginBar label="Gross Margin" value={fundamentalData.profitability?.gross_margin_pct} color="#4f46e5" hint="After direct costs" />
                <MarginBar label="Operating Margin" value={fundamentalData.profitability?.operating_margin_pct} color="#0ea5e9" hint="Core business" />
                <MarginBar label="Net Margin" value={fundamentalData.profitability?.net_margin_pct} color="#10b981" hint="Final profit" />
                <p style={{ margin: '0.5rem 0 0 0', fontSize: '0.78rem', color: 'var(--text-muted)' }}>{fundamentalData.profitability?.summary}</p>
              </div>

              <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', background: 'var(--bg-subtle)' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.65rem' }}>
                  <h4 style={{ margin: 0, fontSize: '0.92rem', color: 'var(--text-main)' }}>Debt & Balance-Sheet Health</h4>
                  <span style={{ fontSize: '0.72rem', fontWeight: 700, padding: '0.18rem 0.55rem', borderRadius: '999px', background: 'var(--bg-surface)', color: dteColor, border: `1px solid ${dteColor}` }}>{dteLabel}</span>
                </div>
                <div style={{ fontSize: '0.84rem', marginBottom: '0.3rem', display: 'flex', justifyContent: 'space-between' }}>
                  <span style={{ fontWeight: 600 }}>Debt / Equity Ratio</span>
                  <span style={{ fontWeight: 800, color: dteColor }}>{hasDte ? `${dte.toFixed(2)}x` : 'N/A'}</span>
                </div>
                <div style={{ height: '10px', background: 'var(--border-soft)', borderRadius: '999px', overflow: 'hidden', marginBottom: '0.3rem' }}>
                  <div style={{ height: '100%', width: `${dteBarPct}%`, background: dteColor, borderRadius: '999px' }} />
                </div>
                <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: 'var(--text-faint)', marginBottom: '0.75rem' }}>
                  <span>0.0x (Debt-free)</span><span>1.0x (Balanced)</span><span>2.0x+ (Heavy)</span>
                </div>
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)', display: 'flex', gap: '1rem', flexWrap: 'wrap', marginBottom: '0.45rem' }}>
                  <span><strong>VWAP:</strong> {formatNumber(fundamentalData.debt_and_stability?.trading_stability_context?.vwap)}</span>
                  <span><strong>%Deliverble:</strong> {formatPct(fundamentalData.debt_and_stability?.trading_stability_context?.deliverable_pct)}</span>
                </div>
                <p style={{ margin: 0, fontSize: '0.78rem', color: 'var(--text-muted)' }}>{fundamentalData.debt_and_stability?.summary}</p>
              </div>
            </div>

            {fundamentalData.historical_comparison && (
              <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                <h4 style={{ margin: '0 0 0.45rem 0', fontSize: '0.95rem' }}>5. Historical Performance Comparison</h4>
                <p style={{ margin: '0 0 0.65rem 0', fontSize: '0.86rem', color: 'var(--text-muted)' }}>{fundamentalData.historical_comparison.summary}</p>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: '1rem', fontSize: '0.84rem', background: 'var(--bg-subtle)', padding: '0.65rem 0.85rem', borderRadius: '8px' }}>
                  <span><strong>Records:</strong> {fundamentalData.historical_comparison.records_analyzed}</span>
                  <span><strong>Latest Close:</strong> {formatNumber(fundamentalData.historical_comparison.close_comparison?.latest_close)}</span>
                  <span><strong>vs 20d Avg:</strong> {formatPct(fundamentalData.historical_comparison.close_comparison?.vs_20d_avg_pct, true)}</span>
                  <span><strong>vs All-Time Avg:</strong> {formatPct(fundamentalData.historical_comparison.close_comparison?.vs_all_time_avg_pct, true)}</span>
                  <span><strong>Turnover vs 20d:</strong> {formatPct(fundamentalData.historical_comparison.turnover_comparison?.vs_20d_avg_pct, true)}</span>
                </div>
              </div>
            )}

            {fundamentalData.peer_comparison && (
              <div style={{ border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1.25rem' }}>
                <h4 style={{ margin: '0 0 0.45rem 0', fontSize: '0.95rem' }}>6. Peer Comparison</h4>
                <p style={{ margin: '0 0 0.75rem 0', fontSize: '0.86rem', color: 'var(--text-muted)' }}>{fundamentalData.peer_comparison.summary}</p>

                {peerChartData.length > 0 && (
                  <div style={{ width: '100%', height: '210px', marginBottom: '1rem' }}>
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={peerChartData} layout="vertical" margin={{ left: 24, right: 20, top: 4, bottom: 4 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" horizontal={false} />
                        <XAxis type="number" tick={{ fontSize: 11, fill: '#64748b' }} unit="%" />
                        <YAxis type="category" dataKey="symbol" width={88} tick={{ fontSize: 11, fontWeight: 700, fill: '#64748b' }} />
                        <ReferenceLine x={0} stroke="#94a3b8" />
                        <Tooltip formatter={(v) => `${Number(v) >= 0 ? '+' : ''}${Number(v).toFixed(2)}%`} />
                        <Bar dataKey="change" radius={[0, 4, 4, 0]}>
                          {peerChartData.map((entry, idx) => (
                            <Cell key={idx} fill={entry.change >= 0 ? '#10b981' : '#ef4444'} />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}

                {peers.length > 0 && (
                  <div style={{ overflowX: 'auto' }}>
                    <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.84rem' }}>
                      <thead>
                        <tr style={{ background: 'var(--bg-subtle)', textAlign: 'left', color: 'var(--text-muted)' }}>
                          <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>Peer</th>
                          <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>As Of</th>
                          <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>Latest Close</th>
                          <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>% Change</th>
                          <th style={{ padding: '8px 10px', borderBottom: '1px solid var(--border-soft)' }}>%Deliverble</th>
                        </tr>
                      </thead>
                      <tbody>
                        {peers.map((peer, i) => (
                          <tr key={i} style={{ borderBottom: '1px solid var(--border-soft)' }}>
                            <td style={{ padding: '8px 10px', fontWeight: 700 }}>{peer.peer_symbol}</td>
                            <td style={{ padding: '8px 10px', color: 'var(--text-faint)' }}>{peer.as_of_date || 'N/A'}</td>
                            <td style={{ padding: '8px 10px' }}>{formatNumber(peer.latest_close)}</td>
                            <td style={{ padding: '8px 10px', fontWeight: 600, color: Number(peer.change_vs_prev_close_pct) >= 0 ? '#059669' : '#dc2626' }}>{formatPct(peer.change_vs_prev_close_pct, true)}</td>
                            <td style={{ padding: '8px 10px' }}>{formatPct(peer.deliverable_pct)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {fundamentalData.data_quality_issues && (
              <div style={{ border: '1px solid #fde68a', background: 'var(--accent-amber-soft)', borderRadius: '10px', padding: '1rem' }}>
                <h4 style={{ margin: '0 0 0.45rem 0', color: '#92400e', fontSize: '0.92rem' }}>7. Data Quality & Missing Fields</h4>
                <ul style={{ margin: '0 0 0.45rem 0', paddingLeft: '1.2rem', fontSize: '0.84rem', color: '#78350f' }}>
                  {(fundamentalData.data_quality_issues.issues || []).map((issue, idx) => (
                    <li key={idx} style={{ marginBottom: '0.2rem' }}>{issue}</li>
                  ))}
                </ul>
                {fundamentalData.data_quality_issues.missing_fundamental_fields?.length > 0 && (
                  <div style={{ fontSize: '0.8rem', color: '#92400e' }}>
                    <strong>Missing Fundamental Fields:</strong> {fundamentalData.data_quality_issues.missing_fundamental_fields.join(', ')}
                  </div>
                )}
              </div>
            )}
          </div>
        );
      })()}
    </section>
  );
}