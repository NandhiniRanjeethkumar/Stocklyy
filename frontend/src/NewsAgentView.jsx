import React from 'react';

export default function NewsAgentView({
  newsData,
  newsLoading,
  newsError,
  currentFundTicker,
  currentFundMarket,
  onRefresh
}) {
  return (
    <section className="stockens-card" style={{ padding: '1.5rem', marginBottom: '2rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        <div>
          <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 800, color: '#0f172a' }}>
            📰 News & Sentiment Analysis{(newsData?.ticker || currentFundTicker) ? `: ${newsData?.ticker || currentFundTicker}` : ''}
          </h2>
          <p style={{ margin: '0.25rem 0 0 0', fontSize: '0.82rem', color: 'var(--text-muted)' }}>Financial headlines, corporate announcements, event extraction & conflict detection</p>
        </div>
        {(newsData?.ticker || currentFundTicker) && (
          <button type="button" onClick={() => onRefresh(newsData?.ticker || currentFundTicker, newsData?.market || currentFundMarket)} disabled={newsLoading} style={{ padding: '0.45rem 0.9rem', background: '#f8fafc', color: '#0f172a', border: '1px solid var(--border-soft)', borderRadius: '8px', cursor: 'pointer', fontSize: '0.82rem', fontWeight: 700 }}>
            {newsLoading ? 'Scanning Feeds...' : '↻ Refresh News'}
          </button>
        )}
      </div>

      {newsError && <div style={{ color: '#b91c1c', background: '#fef2f2', border: '1px solid #fecaca', padding: '0.85rem', borderRadius: '8px', fontSize: '0.88rem', marginBottom: '1rem' }}>⚠️ {newsError}</div>}
      {newsLoading && <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Fetching recent financial news and classifying corporate events & sentiment...</p>}
      {!newsLoading && !newsData && !newsError && <p style={{ color: 'var(--text-muted)', fontSize: '0.9rem' }}>Enter a ticker above and click <strong>🚀 Analyze Stock</strong>, or click <strong>↻ Refresh News</strong> to analyze recent coverage.</p>}

      {newsData && !newsLoading && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
            <div style={{ background: newsData.overall_sentiment === 'Positive' ? '#ecfdf5' : newsData.overall_sentiment === 'Negative' ? '#fef2f2' : '#f8fafc', border: `1px solid ${newsData.overall_sentiment === 'Positive' ? '#a7f3d0' : newsData.overall_sentiment === 'Negative' ? '#fecaca' : 'var(--border-soft)'}`, borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: '#475569', fontWeight: 700, letterSpacing: '0.03em' }}>OVERALL SENTIMENT</div>
              <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: newsData.overall_sentiment === 'Positive' ? '#047857' : newsData.overall_sentiment === 'Negative' ? '#b91c1c' : '#334155' }}>{newsData.overall_sentiment}</div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>Net polarity: {newsData.sentiment_score >= 0 ? '+' : ''}{newsData.sentiment_score}</div>
            </div>
            <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>SENTIMENT SPLIT</div>
              <div style={{ fontSize: '1.05rem', fontWeight: 800, marginTop: '0.3rem', color: '#0f172a' }}>
                <span style={{ color: '#047857' }}>{newsData.sentiment_breakdown?.positive ?? 0} Pos</span> ·{' '}
                <span style={{ color: '#475569' }}>{newsData.sentiment_breakdown?.neutral ?? 0} Neu</span> ·{' '}
                <span style={{ color: '#b91c1c' }}>{newsData.sentiment_breakdown?.negative ?? 0} Neg</span>
              </div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.25rem' }}>Across {newsData.sentiment_breakdown?.total_articles ?? 0} retrieved articles</div>
            </div>
            <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 700, letterSpacing: '0.03em' }}>ANNOUNCEMENTS & EVENTS</div>
              <div style={{ fontSize: '1.3rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>{(newsData.company_announcements || []).length} / {(newsData.corporate_events || []).length}</div>
              <div style={{ fontSize: '0.78rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>Official filings/releases · Key events</div>
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem', fontSize: '0.86rem', color: '#1e293b', lineHeight: 1.55 }}>
            <strong>Agent Synthesis:</strong> {newsData.executive_summary}
          </div>

          <div style={{ background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem', fontSize: '0.86rem', color: '#1e3a8a', lineHeight: 1.55 }}>
            <div style={{ fontWeight: 800, marginBottom: '0.25rem' }}>📋 Corporate Events Summary</div>
            <div>{newsData.corporate_events_summary}</div>
          </div>

          {(newsData.conflicting_and_uncertain || []).length > 0 && (
            <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem' }}>
              <div style={{ fontSize: '0.82rem', fontWeight: 800, color: '#92400e', marginBottom: '0.4rem' }}>⚠️ Conflicting Reports & Uncertainty Flags</div>
              <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.82rem', color: '#78350f', lineHeight: 1.55 }}>
                {newsData.conflicting_and_uncertain.map((flag, idx) => (<li key={idx}>{flag}</li>))}
              </ul>
            </div>
          )}

          {newsData.identified_events && (
            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
              <div style={{ fontSize: '0.86rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.65rem' }}>🎯 Identified Catalysts: Earnings, Acquisitions & Regulatory</div>
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.85rem' }}>
                {[
                  { key: 'earnings', label: '📊 Earnings Announcements', empty: 'No earnings items identified.' },
                  { key: 'acquisitions', label: '🤝 Acquisitions & Deals', empty: 'No acquisition items identified.' },
                  { key: 'regulatory', label: '⚖️ Regulatory Developments', empty: 'No regulatory items identified.' }
                ].map((bucket) => {
                  const items = newsData.identified_events?.[bucket.key] || [];
                  return (
                    <div key={bucket.key} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.75rem' }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 800, color: '#1e293b', marginBottom: '0.4rem' }}>{bucket.label} ({items.length})</div>
                      {items.length === 0 ? (
                        <div style={{ fontSize: '0.78rem', color: 'var(--text-faint)' }}>{bucket.empty}</div>
                      ) : (
                        <ul style={{ margin: 0, paddingLeft: '1rem', fontSize: '0.8rem', color: '#334155', lineHeight: 1.45 }}>
                          {items.slice(0, 4).map((it, i) => (
                            <li key={i} style={{ marginBottom: '0.3rem' }}>
                              {it.url ? <a href={it.url} target="_blank" rel="noreferrer" style={{ color: '#0f172a', fontWeight: 600, textDecoration: 'none' }}>{it.title} ↗</a> : <span style={{ fontWeight: 600 }}>{it.title}</span>}{' '}
                              <span style={{ fontSize: '0.72rem', color: '#64748b' }}>({it.sentiment} · {it.published_at})</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(290px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.55rem' }}>🏛️ Official Company & Regulatory Announcements</div>
              {(newsData.company_announcements || []).length === 0 ? (
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>No formal corporate or regulatory announcements detected in current headlines.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                  {newsData.company_announcements.map((ann, i) => (
                    <div key={i} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.65rem' }}>
                      <div style={{ fontSize: '0.72rem', fontWeight: 700, color: '#6d28d9', marginBottom: '0.2rem' }}>{ann.event_type} · {ann.sentiment}</div>
                      {ann.url ? <a href={ann.url} target="_blank" rel="noreferrer" style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a', textDecoration: 'none' }}>{ann.title} ↗</a> : <div style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a' }}>{ann.title}</div>}
                      <div style={{ fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.25rem' }}>{ann.publisher} · {ann.published_at}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.55rem' }}>📌 Key Corporate Events & Investor Impact</div>
              {(newsData.corporate_events || []).length === 0 ? (
                <div style={{ fontSize: '0.82rem', color: 'var(--text-muted)' }}>No major earnings, M&A, or regulatory events categorized in current headlines.</div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.6rem' }}>
                  {newsData.corporate_events.map((ev, i) => (
                    <div key={i} style={{ background: '#ffffff', border: '1px solid #e2e8f0', borderRadius: '8px', padding: '0.65rem' }}>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontWeight: 700, marginBottom: '0.2rem' }}>
                        <span style={{ color: '#0284c7' }}>{ev.category}</span>
                        <span style={{ color: ev.sentiment === 'Positive' ? '#047857' : ev.sentiment === 'Negative' ? '#b91c1c' : '#475569' }}>{ev.sentiment}</span>
                      </div>
                      <div style={{ fontSize: '0.83rem', fontWeight: 700, color: '#0f172a' }}>{ev.headline}</div>
                      <div style={{ fontSize: '0.76rem', color: '#475569', marginTop: '0.2rem' }}>{ev.why_it_matters}</div>
                      <div style={{ fontSize: '0.72rem', color: 'var(--text-faint)', marginTop: '0.2rem' }}>{ev.published_at}</div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>

          <div style={{ marginBottom: '1rem' }}>
            <div style={{ fontSize: '0.88rem', fontWeight: 800, color: '#0f172a', marginBottom: '0.6rem' }}>🗞️ Retrieved Financial News & Citations</div>
            <div style={{ display: 'flex', flexDirection: 'column', gap: '0.65rem' }}>
              {(newsData.articles || []).map((art, idx) => {
                const badgeBg = art.sentiment === 'Positive' ? '#ecfdf5' : art.sentiment === 'Negative' ? '#fef2f2' : '#f1f5f9';
                const badgeColor = art.sentiment === 'Positive' ? '#047857' : art.sentiment === 'Negative' ? '#b91c1c' : '#334155';
                return (
                  <div key={idx} style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem 1rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.75rem', flexWrap: 'wrap' }}>
                      <div style={{ flex: 1, minWidth: '220px' }}>
                        {art.url ? <a href={art.url} target="_blank" rel="noreferrer" style={{ fontSize: '0.9rem', fontWeight: 700, color: '#0f172a', textDecoration: 'none' }}>{art.title} ↗</a> : <div style={{ fontSize: '0.9rem', fontWeight: 700, color: '#0f172a' }}>{art.title}</div>}
                        <div style={{ fontSize: '0.75rem', color: 'var(--text-faint)', marginTop: '0.25rem' }}>
                          <strong>{art.publisher}</strong> ({art.feed_source}) · {art.published_at} · <span>{art.event_type}</span>
                        </div>
                      </div>
                      <span style={{ fontSize: '0.75rem', fontWeight: 800, padding: '0.22rem 0.65rem', borderRadius: '999px', background: badgeBg, color: badgeColor }}>{art.sentiment}</span>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem 1rem', fontSize: '0.82rem', color: '#475569' }}>{newsData.disclaimer}</div>
        </>
      )}
    </section>
  );
}