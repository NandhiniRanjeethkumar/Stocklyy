import React, { useState } from 'react';

export default function RiskAgentView({
  riskData,
  riskLoading,
  riskError,
  ticker,
  market,
  activeResult,
  predictionData,
  onRerun
}) {
  const [selectedScenarioIdx, setSelectedScenarioIdx] = useState(null);

  const buildScenarioSeries = (scenario, idx) => {
    const basePrice = Number(riskData?.current_price ?? activeResult?.result_price ?? predictionData?.latest_close ?? 100);
    const annVol = Number(riskData?.volatility_analysis?.annualized_volatility_pct ?? 24);
    const dailyVol = (annVol / 100) / Math.sqrt(252);
    const label = (scenario?.scenario || '').toLowerCase();
    const isBull = label.includes('bull') || idx === 0;
    const isBear = label.includes('bear') || idx === 2;
    const moveMatch = String(scenario?.projected_move || '').match(/([+-]?\d+(?:\.\d+)?)\s*%/);
    const parsedPct = moveMatch ? Number(moveMatch[1]) : isBull ? 8.5 : isBear ? -9.5 : 0;
    const targetPrice = Math.max(1, Number((basePrice * (1 + parsedPct / 100)).toFixed(2)));
    const points = [];
    const steps = 10;

    for (let i = 0; i <= steps; i++) {
      const t = i / steps;
      const day = Math.round(t * 30);
      const wave = Math.sin(t * Math.PI * 2) * (isBull ? 0.008 : isBear ? -0.008 : 0.005) * basePrice;
      const meanVal = basePrice + (targetPrice - basePrice) * Math.pow(t, isBull || isBear ? 0.9 : 1);
      const bandSpread = basePrice * dailyVol * Math.sqrt(Math.max(day, 1)) * 1.15;
      const val = i === 0 ? basePrice : i === steps ? targetPrice : Number((meanVal + wave).toFixed(2));
      points.push({ day, price: val, upper: Number((val + bandSpread).toFixed(2)), lower: Math.max(0.5, Number((val - bandSpread).toFixed(2))) });
    }

    const currencySym = (riskData?.market || activeResult?.market || market) === 'NSE' || (riskData?.market || activeResult?.market || market) === 'BSE' ? '₹' : '$';
    const impliedPct = basePrice > 0 ? (((targetPrice - basePrice) / basePrice) * 100).toFixed(2) : '0.00';

    const investorDetails = isBull
      ? {
          badge: 'Upside Breakout Path',
          accent: '#059669',
          impliedMove: `${currencySym}${basePrice.toFixed(2)} → ${currencySym}${targetPrice.toFixed(2)} (${Number(impliedPct) >= 0 ? '+' : ''}${impliedPct}%)`,
          positionGuide: 'Scale in gradually on pullbacks toward support; trail stop-loss below recent swing lows rather than chasing vertical spikes.',
          confirmationSignals: [
            'Price holds above short-term moving averages with rising volume on green sessions.',
            'Earnings, deal, or sector catalysts align without sharp negative sentiment reversals.'
          ],
          invalidationTrigger: 'Failed breakout followed by a close back inside prior consolidation with expanding downside volume.'
        }
      : isBear
      ? {
          badge: 'Downside Stress Path',
          accent: '#dc2626',
          impliedMove: `${currencySym}${basePrice.toFixed(2)} → ${currencySym}${targetPrice.toFixed(2)} (${impliedPct}%)`,
          positionGuide: 'Keep position sizing conservative, enforce a hard stop-loss or hedge ratio, and avoid averaging down blindly before support stabilizes.',
          confirmationSignals: [
            'Breakdown below key support levels accompanied by elevated volatility or negative news flow.',
            'Cross-agent warnings or macro/sector headwinds weigh on rallies.'
          ],
          invalidationTrigger: 'Sharp reclaim of broken support on strong volume plus stabilizing volatility and sentiment.'
        }
      : {
          badge: 'Range & Mean-Reversion Path',
          accent: '#4f46e5',
          impliedMove: `Band around ${currencySym}${basePrice.toFixed(2)} (±${Math.abs(parsedPct || 4.5).toFixed(2)}% 30D envelope)`,
          positionGuide: 'Favor smaller, range-bound sizing or staged entries near lower-band support instead of sizing for a big directional trend.',
          confirmationSignals: [
            'Price oscillates cleanly between recent range support and resistance without volume expansion.',
            'Mixed or offsetting signals across technical, fundamental, and news agents persist.'
          ],
          invalidationTrigger: 'Decisive high-volume breakout above resistance or breakdown below range floor.'
        };

    return { points, basePrice, targetPrice, currencySym, investorDetails };
  };

  const renderScenarioMiniChart = (series, height = 74, showBand = false) => {
    const { points, investorDetails } = series;
    if (!points || points.length < 2) return null;
    const width = 280;
    const padX = 8;
    const padY = 8;
    const allVals = points.flatMap((p) => (showBand ? [p.price, p.upper, p.lower] : [p.price]));
    const minVal = Math.min(...allVals);
    const maxVal = Math.max(...allVals);
    const span = maxVal - minVal || 1;
    const toX = (idx) => padX + (idx / (points.length - 1)) * (width - padX * 2);
    const toY = (val) => padY + (1 - (val - minVal) / span) * (height - padY * 2);
    const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${toX(i).toFixed(1)} ${toY(p.price).toFixed(1)}`).join(' ');
    const areaPath = `${linePath} L ${toX(points.length - 1).toFixed(1)} ${(height - padY).toFixed(1)} L ${toX(0).toFixed(1)} ${(height - padY).toFixed(1)} Z`;
    const bandPath = showBand
      ? `${points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${toX(i).toFixed(1)} ${toY(p.upper).toFixed(1)}`).join(' ')} ${[...points].reverse().map((p, revIdx) => `L ${toX(points.length - 1 - revIdx).toFixed(1)} ${toY(p.lower).toFixed(1)}`).join(' ')} Z`
      : '';

    return (
      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: `${height}px`, display: 'block', overflow: 'visible' }}>
        {showBand && bandPath && <path d={bandPath} fill={investorDetails.accent} fillOpacity="0.12" />}
        <path d={areaPath} fill={investorDetails.accent} fillOpacity="0.14" />
        <path d={linePath} fill="none" stroke={investorDetails.accent} strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx={toX(points.length - 1)} cy={toY(points[points.length - 1].price)} r="3.8" fill={investorDetails.accent} />
      </svg>
    );
  };

  return (
    <div className="stockens-card" style={{ padding: '1.35rem', marginTop: '1.25rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
        <div>
          <h3 style={{ margin: 0, fontSize: '1.12rem', fontWeight: 800 }}>🛡️ Risk Analysis & Reliability Audit: {riskData?.ticker || ticker.toUpperCase()}</h3>
          <div style={{ fontSize: '0.8rem', color: 'var(--text-faint)', marginTop: '0.2rem' }}>Volatility, max drawdown, sector risks, cross-agent conflicts & scenario stress tests</div>
        </div>
        <button type="button" onClick={onRerun} disabled={riskLoading} style={{ padding: '0.5rem 0.9rem', borderRadius: '8px', border: '1px solid var(--border-soft)', background: 'var(--bg-subtle)', color: 'var(--text-main)', fontWeight: 700, fontSize: '0.8rem', cursor: 'pointer' }}>
          {riskLoading ? 'Auditing Risk...' : '↻ Re-run Risk Audit'}
        </button>
      </div>

      {riskError && <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '0.8rem 1rem', borderRadius: '10px', fontSize: '0.84rem', marginBottom: '1rem' }}>{riskError}</div>}
      {riskLoading && <div style={{ padding: '2rem', textAlign: 'center', color: 'var(--text-muted)', fontSize: '0.9rem' }}>Computing historical volatility, maximum drawdown, and cross-agent risk conflicts...</div>}

      {riskData && !riskLoading && (
        <>
          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1rem' }}>
            <div style={{ background: riskData.overall_risk_level === 'High Risk' ? '#fef2f2' : riskData.overall_risk_level === 'Low Risk' ? '#ecfdf5' : '#fffbeb', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>OVERALL RISK LEVEL</div>
              <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>{riskData.overall_risk_level}</div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>Composite Risk Score: {riskData.risk_score}/100</div>
            </div>
            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>ANNUALIZED VOLATILITY</div>
              <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#0f172a' }}>{riskData.volatility_analysis?.annualized_volatility_pct != null ? `${riskData.volatility_analysis.annualized_volatility_pct}%` : 'N/A'}</div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>{riskData.volatility_analysis?.volatility_regime} · 1D VaR95: {riskData.volatility_analysis?.var_95_daily_pct ?? 'N/A'}%</div>
            </div>
            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem' }}>
              <div style={{ fontSize: '0.74rem', fontWeight: 700, color: '#475569' }}>MAXIMUM DRAWDOWN</div>
              <div style={{ fontSize: '1.28rem', fontWeight: 800, marginTop: '0.25rem', color: '#b91c1c' }}>{riskData.drawdown_analysis?.max_drawdown_pct != null ? `${riskData.drawdown_analysis.max_drawdown_pct}%` : 'N/A'}</div>
              <div style={{ fontSize: '0.78rem', color: '#475569', marginTop: '0.2rem' }}>{riskData.drawdown_analysis?.severity}</div>
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem', fontSize: '0.86rem', color: '#1e293b', lineHeight: 1.55 }}>
            <strong>Risk Agent Synthesis:</strong> {riskData.executive_summary}
          </div>

          <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderRadius: '10px', padding: '0.95rem 1rem', marginBottom: '1rem' }}>
            <div style={{ fontSize: '0.84rem', fontWeight: 800, color: '#92400e', marginBottom: '0.4rem' }}>⚡ Cross-Agent Conflicts & Disagreements ({(riskData.conflicting_findings || []).length})</div>
            {(riskData.conflicting_findings || []).length === 0 ? (
              <div style={{ fontSize: '0.82rem', color: '#78350f' }}>No major contradictions detected across available Technical, Fundamental, and News signals.</div>
            ) : (
              <ul style={{ margin: 0, paddingLeft: '1.15rem', fontSize: '0.82rem', color: '#78350f', lineHeight: 1.5 }}>
                {riskData.conflicting_findings.map((c, idx) => (<li key={idx} style={{ marginBottom: '0.25rem' }}><strong>[{c.severity}] {c.pair}:</strong> {c.summary}</li>))}
              </ul>
            )}
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '0.55rem' }}>
              <div style={{ fontSize: '0.84rem', fontWeight: 800 }}>📉 Historical Volatility Breakdown</div>
              {riskData.volatility_analysis?.volatility_regime && (
                <span style={{ fontSize: '0.72rem', fontWeight: 800, padding: '0.18rem 0.55rem', borderRadius: '999px', background: (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 40 ? '#fef2f2' : (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 22 ? '#fffbeb' : '#ecfdf5', color: (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 40 ? '#b91c1c' : (riskData.volatility_analysis?.annualized_volatility_pct ?? 0) >= 22 ? '#b45309' : '#047857' }}>
                  {riskData.volatility_analysis.volatility_regime}
                </span>
              )}
            </div>

            {riskData.volatility_analysis?.available && (() => {
              const annVol = Number(riskData.volatility_analysis?.annualized_volatility_pct ?? 0);
              const vol30d = Number(riskData.volatility_analysis?.volatility_30d_pct ?? annVol);
              const scaleMax = Math.max(60, Math.ceil(Math.max(annVol, vol30d) / 10) * 10);
              const annPos = Math.min(Math.max((annVol / scaleMax) * 100, 2), 98);
              const lowEndPct = (22 / scaleMax) * 100;
              const modWidthPct = ((40 - 22) / scaleMax) * 100;
              const highWidthPct = Math.max(0, 100 - lowEndPct - modWidthPct);

              return (
                <div style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem', marginBottom: '0.65rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', fontWeight: 700, color: '#64748b', marginBottom: '0.35rem' }}>
                    <span>Volatility Regime Scale (0% – {scaleMax}%)</span>
                    <span style={{ color: '#0f172a' }}>Annualized: {annVol.toFixed(2)}%</span>
                  </div>
                  <div style={{ position: 'relative', height: '14px', borderRadius: '999px', overflow: 'visible', display: 'flex', marginBottom: '0.35rem' }}>
                    <div style={{ width: `${lowEndPct}%`, height: '100%', background: '#34d399', borderTopLeftRadius: '999px', borderBottomLeftRadius: '999px' }} />
                    <div style={{ width: `${modWidthPct}%`, height: '100%', background: '#fbbf24' }} />
                    <div style={{ width: `${highWidthPct}%`, height: '100%', background: '#f87171', borderTopRightRadius: '999px', borderBottomRightRadius: '999px' }} />
                    <div style={{ position: 'absolute', left: `${annPos}%`, top: '-4px', transform: 'translateX(-50%)', width: '4px', height: '22px', background: '#0f172a', borderRadius: '2px', boxShadow: '0 0 0 2px #ffffff' }} />
                  </div>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: '#64748b', marginBottom: '0.65rem' }}>
                    <span>Low (&lt;22%)</span><span>Moderate (22–40%)</span><span>High (&gt;40%)</span>
                  </div>
                  <div style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', fontWeight: 700, marginBottom: '0.18rem' }}>
                        <span>Full-Sample Annualized</span><span>{annVol.toFixed(2)}%</span>
                      </div>
                      <div style={{ height: '7px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
                        <div style={{ width: `${Math.min((annVol / scaleMax) * 100, 100)}%`, height: '100%', background: '#4f46e5', borderRadius: '999px' }} />
                      </div>
                    </div>
                    <div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', fontWeight: 700, marginBottom: '0.18rem' }}>
                        <span>Recent 30-Day Annualized</span><span>{vol30d.toFixed(2)}%</span>
                      </div>
                      <div style={{ height: '7px', background: '#e2e8f0', borderRadius: '999px', overflow: 'hidden' }}>
                        <div style={{ width: `${Math.min((vol30d / scaleMax) * 100, 100)}%`, height: '100%', background: vol30d > annVol ? '#ea580c' : '#059669', borderRadius: '999px' }} />
                      </div>
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', marginTop: '0.6rem', fontSize: '0.72rem' }}>
                    <span style={{ background: '#f1f5f9', padding: '0.2rem 0.5rem', borderRadius: '6px', fontWeight: 700, color: '#334155' }}>Daily Std Dev: {riskData.volatility_analysis?.daily_std_pct ?? 'N/A'}%</span>
                    <span style={{ background: '#fef2f2', padding: '0.2rem 0.5rem', borderRadius: '6px', fontWeight: 700, color: '#b91c1c' }}>95% 1-Day VaR: {riskData.volatility_analysis?.var_95_daily_pct ?? 'N/A'}%</span>
                  </div>
                </div>
              );
            })()}

            <div style={{ fontSize: '0.82rem', lineHeight: 1.55, color: '#334155' }}>{riskData.volatility_analysis?.interpretation}</div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
            <div style={{ fontSize: '0.85rem', fontWeight: 800, marginBottom: '0.6rem' }}>🏭 Financial & Sector-Related Risks ({riskData.sector || 'Sector'})</div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(240px, 1fr))', gap: '0.75rem' }}>
              {(riskData.financial_and_sector_risks || []).map((r, idx) => (
                <div key={idx} style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '8px', padding: '0.75rem' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.3rem' }}>
                    <span>{r.type}</span><span>{r.severity}</span>
                  </div>
                  <div style={{ fontSize: '0.79rem', color: '#475569', lineHeight: 1.45 }}>{r.detail}</div>
                </div>
              ))}
            </div>
          </div>

          <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '1rem', marginBottom: '1rem' }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.5rem', marginBottom: '0.6rem' }}>
              <div style={{ fontSize: '0.85rem', fontWeight: 800 }}>🎲 Alternative 30-Day Scenarios</div>
              <span style={{ fontSize: '0.75rem', color: 'var(--text-faint)', fontWeight: 600 }}>Interactive 30D trajectory preview</span>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(230px, 1fr))', gap: '0.75rem' }}>
              {(riskData.alternative_scenarios || []).map((sc, idx) => {
                const series = buildScenarioSeries(sc, idx);
                const isSelected = selectedScenarioIdx === idx;
                return (
                  <div
                    key={idx}
                    role="button"
                    tabIndex={0}
                    onClick={() => setSelectedScenarioIdx(idx)}
                    onKeyDown={(e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setSelectedScenarioIdx(idx); } }}
                    style={{ background: '#ffffff', border: isSelected ? `2px solid ${series.investorDetails.accent}` : '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem', cursor: 'pointer', transition: 'transform 0.16s ease, box-shadow 0.16s ease', boxShadow: isSelected ? '0 10px 24px rgba(15, 23, 42, 0.14)' : 'none' }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.4rem' }}>
                      <div style={{ fontSize: '0.82rem', fontWeight: 800 }}>{sc.scenario}</div>
                      <span style={{ fontSize: '0.7rem', fontWeight: 700, color: series.investorDetails.accent }}>Zoom ↗</span>
                    </div>
                    <div style={{ fontSize: '0.92rem', fontWeight: 800, color: series.investorDetails.accent, margin: '0.25rem 0 0.45rem' }}>{sc.projected_move} · Est. {sc.probability_est}</div>
                    <div style={{ background: 'var(--bg-subtle)', borderRadius: '8px', padding: '0.4rem 0.5rem', marginBottom: '0.5rem', border: '1px solid var(--border-soft)' }}>{renderScenarioMiniChart(series, 66, false)}</div>
                    <div style={{ fontSize: '0.78rem', color: '#475569', lineHeight: 1.45 }}>{sc.trigger}</div>
                  </div>
                );
              })}
            </div>
          </div>

          {selectedScenarioIdx !== null && (riskData.alternative_scenarios || [])[selectedScenarioIdx] && (() => {
            const sc = riskData.alternative_scenarios[selectedScenarioIdx];
            const series = buildScenarioSeries(sc, selectedScenarioIdx);
            const { investorDetails, points, currencySym, basePrice, targetPrice } = series;
            return (
              <div onClick={() => setSelectedScenarioIdx(null)} style={{ position: 'fixed', inset: 0, zIndex: 9999, background: 'rgba(2, 6, 23, 0.78)', backdropFilter: 'blur(5px)', display: 'flex', alignItems: 'center', justifyContent: 'center', padding: '1.25rem' }}>
                <div onClick={(e) => e.stopPropagation()} className="stockens-card" style={{ width: '100%', maxWidth: '720px', maxHeight: '88vh', overflowY: 'auto', padding: '1.5rem', transform: 'scale(1.02)', transition: 'transform 0.18s ease', border: `2px solid ${investorDetails.accent}`, boxShadow: '0 25px 60px rgba(0, 0, 0, 0.55)' }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '1rem', marginBottom: '1rem' }}>
                    <div>
                      <span style={{ display: 'inline-block', fontSize: '0.73rem', fontWeight: 800, padding: '0.2rem 0.65rem', borderRadius: '999px', background: 'var(--bg-subtle)', color: investorDetails.accent, border: `1px solid ${investorDetails.accent}`, marginBottom: '0.35rem' }}>{investorDetails.badge} · Est. Probability {sc.probability_est}</span>
                      <h3 style={{ margin: 0, fontSize: '1.25rem', fontWeight: 800 }}>{sc.scenario} — {riskData.ticker || ticker.toUpperCase()}</h3>
                      <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)', marginTop: '0.2rem' }}>{investorDetails.impliedMove}</div>
                    </div>
                    <button type="button" onClick={() => setSelectedScenarioIdx(null)} style={{ padding: '0.4rem 0.75rem', borderRadius: '8px', border: '1px solid var(--border-soft)', background: 'var(--bg-subtle)', color: 'var(--text-main)', fontWeight: 700, fontSize: '0.82rem', cursor: 'pointer' }}>✕ Close</button>
                  </div>
                  <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.9rem 1rem', marginBottom: '1rem' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.76rem', color: 'var(--text-faint)', marginBottom: '0.45rem' }}>
                      <span>30-Day Predictive Trajectory & Volatility Band</span>
                      <span>Start: <strong>{currencySym}{basePrice.toFixed(2)}</strong> → Target: <strong>{currencySym}{targetPrice.toFixed(2)}</strong></span>
                    </div>
                    {renderScenarioMiniChart(series, 140, true)}
                    <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.73rem', color: 'var(--text-faint)', marginTop: '0.45rem' }}>
                      <span>Day 0 ({points[0]?.day}d)</span><span>Day 15 ({points[Math.floor(points.length / 2)]?.day}d)</span><span>Day 30 ({points[points.length - 1]?.day}d)</span>
                    </div>
                  </div>
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: '0.85rem' }}>
                    <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>🎯 Scenario Trigger & Setup</div>
                      <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{sc.trigger}</div>
                    </div>
                    <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>💼 Position Sizing & Risk Discipline</div>
                      <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{investorDetails.positionGuide}</div>
                    </div>
                    <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>✅ Confirmation Signals to Watch</div>
                      <ul style={{ margin: 0, paddingLeft: '1.05rem', fontSize: '0.8rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>
                        {investorDetails.confirmationSignals.map((sig, i) => (<li key={i} style={{ marginBottom: '0.2rem' }}>{sig}</li>))}
                      </ul>
                    </div>
                    <div style={{ background: 'var(--bg-subtle)', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.85rem' }}>
                      <div style={{ fontSize: '0.8rem', fontWeight: 800, marginBottom: '0.35rem' }}>🛑 What Invalidates This Scenario</div>
                      <div style={{ fontSize: '0.82rem', lineHeight: 1.5, color: 'var(--text-muted)' }}>{investorDetails.invalidationTrigger}</div>
                    </div>
                  </div>
                </div>
              </div>
            );
          })()}

          <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))', gap: '1rem' }}>
            <div style={{ background: '#eff6ff', border: '1px solid #bfdbfe', borderRadius: '10px', padding: '0.95rem 1rem' }}>
              <div style={{ fontSize: '0.83rem', fontWeight: 800, marginBottom: '0.4rem' }}>🕒 Missing or Outdated Information ({(riskData.missing_or_outdated_info || []).length})</div>
              {(riskData.missing_or_outdated_info || []).length === 0 ? (
                <div style={{ fontSize: '0.8rem' }}>All primary data feeds are fresh and complete.</div>
              ) : (
                <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', lineHeight: 1.5 }}>
                  {riskData.missing_or_outdated_info.map((g, idx) => (<li key={idx} style={{ marginBottom: '0.2rem' }}>{g}</li>))}
                </ul>
              )}
            </div>
            <div style={{ background: '#f8fafc', border: '1px solid var(--border-soft)', borderRadius: '10px', padding: '0.95rem 1rem' }}>
              <div style={{ fontSize: '0.83rem', fontWeight: 800, marginBottom: '0.4rem' }}>⚠️ Uncertainty & Model Limitations</div>
              <ul style={{ margin: 0, paddingLeft: '1.1rem', fontSize: '0.8rem', color: '#475569', lineHeight: 1.5 }}>
                {(riskData.uncertainty_and_limitations || []).map((lim, idx) => (<li key={idx} style={{ marginBottom: '0.2rem' }}>{lim}</li>))}
              </ul>
            </div>
          </div>

          <div style={{ background: '#fffbeb', border: '1px solid #fde68a', borderLeft: '4px solid #d97706', borderRadius: '8px', padding: '0.75rem 0.95rem', marginTop: '0.85rem', marginBottom: '0', fontSize: '0.8rem', lineHeight: 1.5, color: '#78350f' }}>
            <strong>Note:</strong> An elevated risk score reflects price volatility, drawdown exposure, or cross-agent signal divergence—not an assessment that the security is unworthy of investment. Higher-risk assets may still present viable opportunities when paired with disciplined position sizing, an appropriate time horizon, and defined risk controls.
          </div>
        </>
      )}
    </div>
  );
}