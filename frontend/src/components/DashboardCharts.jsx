import React from 'react';

export function MarginBar({ label, value, color = '#4f46e5', hint = '' }) {
  const num = Number(value);
  const hasVal = value !== null && value !== undefined && Number.isFinite(num);
  const widthPct = hasVal ? Math.min(Math.max(num, 0), 100) : 0;

  return (
    <div style={{ marginBottom: '0.65rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', fontSize: '0.8rem', marginBottom: '0.22rem' }}>
        <span style={{ fontWeight: 700, color: 'var(--text-main)' }}>
          {label} {hint && <span style={{ fontWeight: 500, color: 'var(--text-faint)', fontSize: '0.72rem' }}>({hint})</span>}
        </span>
        <span style={{ fontWeight: 800, color: hasVal ? color : 'var(--text-faint)' }}>
          {hasVal ? `${num.toFixed(2)}%` : 'N/A'}
        </span>
      </div>
      <div style={{ height: '8px', width: '100%', background: 'var(--border-soft)', borderRadius: '999px', overflow: 'hidden' }}>
        <div
          style={{
            height: '100%',
            width: `${widthPct}%`,
            background: color,
            borderRadius: '999px',
            transition: 'width 0.35s ease'
          }}
        />
      </div>
    </div>
  );
}

export function VolatilityScale({ volatilityPct }) {
  if (volatilityPct == null || Number.isNaN(Number(volatilityPct))) {
    return (
      <div style={{ fontSize: '0.84rem', color: 'var(--text-muted)' }}>
        Volatility scale unavailable.
      </div>
    );
  }

  const rawVal = Number(volatilityPct);
  const clampedPct = Math.min(Math.max(rawVal, 0), 100);

  let regime = 'Moderate';
  let badgeBg = '#fefce8';
  let badgeColor = '#a16207';
  let badgeBorder = '#fde047';

  if (rawVal < 20) {
    regime = 'Low (Calm)';
    badgeBg = '#ecfdf5';
    badgeColor = '#047857';
    badgeBorder = '#a7f3d0';
  } else if (rawVal < 40) {
    regime = 'Moderate (Balanced)';
    badgeBg = '#eff6ff';
    badgeColor = '#1d4ed8';
    badgeBorder = '#bfdbfe';
  } else if (rawVal < 65) {
    regime = 'Elevated (Choppy)';
    badgeBg = '#fff7ed';
    badgeColor = '#c2410c';
    badgeBorder = '#fed7aa';
  } else {
    regime = 'High (Unstable)';
    badgeBg = '#fef2f2';
    badgeColor = '#b91c1c';
    badgeBorder = '#fecaca';
  }

  return (
    <div style={{ marginTop: '0.35rem' }}>
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', marginBottom: '0.5rem' }}>
        <span style={{ fontSize: '0.95rem', fontWeight: 800, color: '#0f172a' }}>{rawVal.toFixed(2)}%</span>
        <span style={{ fontSize: '0.72rem', fontWeight: 700, padding: '0.18rem 0.55rem', borderRadius: '999px', background: badgeBg, color: badgeColor, border: `1px solid ${badgeBorder}` }}>
          {regime}
        </span>
      </div>

      <div style={{ position: 'relative', paddingTop: '14px', paddingBottom: '4px' }}>
        <div
          style={{
            position: 'absolute',
            top: '0px',
            left: `${clampedPct}%`,
            transform: 'translateX(-50%)',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            transition: 'left 0.25s ease'
          }}
          title={`Volatility: ${rawVal.toFixed(2)}%`}
        >
          <span
            style={{
              fontSize: '0.68rem',
              fontWeight: 800,
              color: '#0f172a',
              background: '#ffffff',
              border: '1px solid #cbd5e1',
              borderRadius: '4px',
              padding: '0 4px',
              lineHeight: 1.2,
              whiteSpace: 'nowrap',
              boxShadow: '0 1px 2px rgba(15, 23, 42, 0.08)'
            }}
          >
            ▼ {clampedPct.toFixed(0)}%
          </span>
        </div>

        <div style={{ display: 'flex', height: '12px', width: '100%', borderRadius: '999px', overflow: 'hidden', border: '1px solid #e2e8f0', marginTop: '6px' }}>
          <div style={{ width: '20%', background: '#10b981' }} title="0–20%: Low Volatility" />
          <div style={{ width: '20%', background: '#3b82f6' }} title="20–40%: Moderate Volatility" />
          <div style={{ width: '25%', background: '#f59e0b' }} title="40–65%: Elevated Volatility" />
          <div style={{ width: '35%', background: '#ef4444' }} title="65–100%: High Volatility" />
        </div>

        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.68rem', color: 'var(--text-faint)', marginTop: '4px', fontWeight: 600 }}>
          <span>0%</span><span>20%</span><span>40%</span><span>65%</span><span>100%</span>
        </div>
      </div>
    </div>
  );
}

export function HistoricalPriceChart({ ohlcvData, currency = '₹', ticker = '' }) {
  const rows = Array.isArray(ohlcvData)
    ? [...ohlcvData]
        .filter((d) => d && Number.isFinite(Number(d.close ?? d.Close)))
        .sort((a, b) => String(a?.date ?? a?.Date ?? '').localeCompare(String(b?.date ?? b?.Date ?? '')))
    : [];

  if (rows.length < 2) return null;

  const closes = rows.map((r) => Number(r.close ?? r.Close));
  const dates = rows.map((r) => String(r?.date ?? r?.Date ?? '').slice(0, 10));

  const calcSMA = (arr, windowSize) =>
    arr.map((_, idx) => {
      if (idx + 1 < windowSize) return null;
      const slice = arr.slice(idx + 1 - windowSize, idx + 1);
      return slice.reduce((sum, v) => sum + v, 0) / windowSize;
    });

  const sma20 = calcSMA(closes, 20);
  const sma50 = calcSMA(closes, 50);

  const allVals = [...closes, ...sma20.filter((v) => v != null), ...sma50.filter((v) => v != null)];
  const minVal = Math.min(...allVals);
  const maxVal = Math.max(...allVals);
  const range = maxVal - minVal || 1;

  const width = 760;
  const height = 190;
  const padX = 48;
  const padTop = 14;
  const padBottom = 24;
  const plotW = width - padX - 14;
  const plotH = height - padTop - padBottom;

  const toX = (i) => padX + (i / Math.max(closes.length - 1, 1)) * plotW;
  const toY = (v) => padTop + (1 - (v - minVal) / range) * plotH;

  const buildPath = (series) => {
    let d = '';
    series.forEach((val, idx) => {
      if (val == null || !Number.isFinite(val)) return;
      const cmd = d === '' ? 'M' : 'L';
      d += `${cmd}${toX(idx).toFixed(1)},${toY(val).toFixed(1)} `;
    });
    return d.trim();
  };

  const closePath = buildPath(closes);
  const sma20Path = buildPath(sma20);
  const sma50Path = buildPath(sma50);
  const midIdx = Math.floor((dates.length - 1) / 2);

  return (
    <div style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '12px', padding: '1rem 1.15rem', marginBottom: '1rem' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', marginBottom: '0.6rem' }}>
        <div style={{ fontSize: '0.92rem', fontWeight: 800, color: '#0f172a' }}>Historical Price Trend {ticker ? `· ${ticker}` : ''}</div>
        <div style={{ display: 'flex', gap: '0.9rem', fontSize: '0.75rem', fontWeight: 700, color: '#475569' }}>
          <span><span style={{ color: '#4f46e5' }}>●</span> Close</span>
          {sma20Path && <span><span style={{ color: '#f59e0b' }}>●</span> 20D SMA</span>}
          {sma50Path && <span><span style={{ color: '#10b981' }}>●</span> 50D SMA</span>}
        </div>
      </div>

      <svg viewBox={`0 0 ${width} ${height}`} style={{ width: '100%', height: 'auto', display: 'block', background: '#f8fafc', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
        <text x="8" y={padTop + 6} fontSize="10" fill="#64748b" fontWeight="700">{currency}{maxVal.toFixed(0)}</text>
        <text x="8" y={padTop + plotH} fontSize="10" fill="#64748b" fontWeight="700">{currency}{minVal.toFixed(0)}</text>
        <line x1={padX} y1={padTop} x2={width - 14} y2={padTop} stroke="#e2e8f0" strokeDasharray="3 3" />
        <line x1={padX} y1={padTop + plotH / 2} x2={width - 14} y2={padTop + plotH / 2} stroke="#e2e8f0" strokeDasharray="3 3" />
        <line x1={padX} y1={padTop + plotH} x2={width - 14} y2={padTop + plotH} stroke="#cbd5e1" />
        {sma50Path && <path d={sma50Path} fill="none" stroke="#10b981" strokeWidth="1.6" strokeDasharray="4 3" />}
        {sma20Path && <path d={sma20Path} fill="none" stroke="#f59e0b" strokeWidth="1.6" />}
        {closePath && <path d={closePath} fill="none" stroke="#4f46e5" strokeWidth="2.4" />}
        <text x={padX} y={height - 6} fontSize="10" fill="#64748b" fontWeight="600">{dates[0]}</text>
        <text x={toX(midIdx)} y={height - 6} textAnchor="middle" fontSize="10" fill="#64748b" fontWeight="600">{dates[midIdx]}</text>
        <text x={width - 14} y={height - 6} textAnchor="end" fontSize="10" fill="#64748b" fontWeight="600">{dates[dates.length - 1]}</text>
      </svg>
    </div>
  );
}

export function MacdHistogram({ ohlcvData, fallbackValue = null, ticker = '' }) {
  const sorted = Array.isArray(ohlcvData)
    ? [...ohlcvData].sort((a, b) => String(a?.date ?? a?.Date ?? '').localeCompare(String(b?.date ?? b?.Date ?? '')))
    : [];

  const closes = sorted.map((d) => Number(d?.close ?? d?.Close)).filter((v) => Number.isFinite(v));
  const dates = sorted.map((d) => String(d?.date ?? d?.Date ?? '').slice(0, 10));

  const calcEMA = (arr, period) => {
    if (!arr.length) return [];
    const k = 2 / (Math.min(period, arr.length) + 1);
    const out = [arr[0]];
    for (let i = 1; i < arr.length; i++) out.push(arr[i] * k + out[i - 1] * (1 - k));
    return out;
  };

  let bars = [];
  if (closes.length >= 4) {
    const fastSpan = Math.min(12, Math.max(2, Math.floor(closes.length / 3)));
    const slowSpan = Math.min(26, Math.max(fastSpan + 1, Math.floor(closes.length / 1.5)));
    const sigSpan = Math.min(9, Math.max(2, Math.floor(closes.length / 4)));
    const emaFast = calcEMA(closes, fastSpan);
    const emaSlow = calcEMA(closes, slowSpan);
    const macdLine = closes.map((_, i) => emaFast[i] - emaSlow[i]);
    const signalLine = calcEMA(macdLine, sigSpan);
    const fullHist = macdLine.map((m, i) => m - signalLine[i]);
    const sliceStart = Math.max(0, fullHist.length - 30);
    bars = fullHist
      .slice(sliceStart)
      .map((val, idx) => ({ val: Number(val), date: dates[sliceStart + idx] || `#${sliceStart + idx + 1}` }))
      .filter((item) => Number.isFinite(item.val));
  }

  const fbNum = Number(fallbackValue);
  const parsedFallback = fallbackValue !== null && fallbackValue !== undefined && Number.isFinite(fbNum) ? fbNum : null;
  const latestVal = bars.length > 0 ? bars[bars.length - 1].val : parsedFallback;
  if (latestVal === null || !Number.isFinite(latestVal)) return null;

  const seriesToPlot = bars.length > 1 ? bars : [{ val: latestVal, date: dates[dates.length - 1] || 'Latest' }];
  const maxAbs = Math.max(...seriesToPlot.map((b) => Math.abs(b.val)), 0.0001);
  const isLatestPos = latestVal >= 0;

  return (
    <div style={{ background: '#ffffff', border: '1px solid var(--border-soft)', borderRadius: '12px', padding: '1rem 1.15rem', marginTop: '1rem' }}>
      <div style={{ display: 'flex', flexWrap: 'wrap', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', marginBottom: '0.7rem' }}>
        <div>
          <div style={{ fontSize: '0.95rem', fontWeight: 800, color: '#0f172a' }}>MACD Histogram {ticker ? `· ${ticker}` : ''}</div>
          <div style={{ fontSize: '0.76rem', color: 'var(--text-muted)' }}>Difference between MACD line and Signal line (positive = bullish momentum, negative = bearish pressure)</div>
        </div>
        <span style={{ fontSize: '0.82rem', fontWeight: 800, padding: '0.22rem 0.65rem', borderRadius: '999px', background: isLatestPos ? '#ecfdf5' : '#fef2f2', color: isLatestPos ? '#047857' : '#b91c1c', border: `1px solid ${isLatestPos ? '#a7f3d0' : '#fecaca'}` }}>
          Latest: {latestVal >= 0 ? '+' : ''}{latestVal.toFixed(4)}
        </span>
      </div>

      <div style={{ position: 'relative', display: 'flex', alignItems: 'center', gap: '4px', height: '115px', padding: '8px 10px', background: '#f8fafc', border: '1px solid #e2e8f0', borderRadius: '8px' }}>
        <div style={{ position: 'absolute', left: '8px', right: '8px', top: '50%', height: '1px', background: '#94a3b8', opacity: 0.65, pointerEvents: 'none' }} />
        {seriesToPlot.map((item, idx) => {
          const pct = Math.min((Math.abs(item.val) / maxAbs) * 46, 46);
          const isPos = item.val >= 0;
          return (
            <div key={idx} title={`${item.date}: ${item.val >= 0 ? '+' : ''}${item.val.toFixed(4)}`} style={{ flex: 1, height: '100%', position: 'relative', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1 }}>
              <div style={{ width: seriesToPlot.length === 1 ? '32px' : '100%', maxWidth: '22px', height: `${Math.max(pct, 8)}%`, background: isPos ? '#10b981' : '#ef4444', borderRadius: '3px', transform: isPos ? 'translateY(-50%)' : 'translateY(50%)', opacity: idx === seriesToPlot.length - 1 ? 1 : 0.78 }} />
            </div>
          );
        })}
      </div>

      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.72rem', color: 'var(--text-faint)', fontWeight: 600, marginTop: '0.4rem' }}>
        <span>{seriesToPlot[0]?.date}</span>
        <span>0.0000 Zero Line</span>
        <span>{seriesToPlot[seriesToPlot.length - 1]?.date}</span>
      </div>
    </div>
  );
}