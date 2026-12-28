import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react';
import toast from 'react-hot-toast';
import {
  Search, Loader2, FileText, Download, ExternalLink, Clock,
  CheckCircle2, AlertTriangle, ShieldAlert, Bot, Activity,
  Newspaper, Building2, GitMerge, HelpCircle, Database,
  Sparkles, Calculator, ChevronDown, ChevronUp, TrendingUp
} from 'lucide-react';
import api from '../api/axios';

const PERIOD_OPTIONS = [
  { value: '6mo', label: '6M' },
  { value: '1y', label: '1Y' },
  { value: '2y', label: '2Y' },
  { value: '5y', label: '5Y' },
];

const ANALYSIS_CHECKBOXES = [
  {
    key: 'include_fundamental',
    label: 'Fundamental analysis',
    desc: 'Profitability, growth, balance-sheet debt & valuation ratios',
    icon: Bot,
    color: 'text-emerald-400',
  },
  {
    key: 'include_technical',
    label: 'Technical analysis',
    desc: 'SMA/EMA/RSI/MACD, trend conditions & adaptive ML forecast',
    icon: Activity,
    color: 'text-cyan-400',
  },
  {
    key: 'include_news',
    label: 'News and sentiment summary',
    desc: 'Permitted news, SEC filings, M&A/earnings impact & rumors',
    icon: Newspaper,
    color: 'text-violet-400',
  },
  {
    key: 'include_risk',
    label: 'Risk assessment',
    desc: 'Volatility, max drawdown, sector risks & counter-ML scenarios',
    icon: ShieldAlert,
    color: 'text-amber-400',
  },
];

const resolveMarket = (tkr, mkt) => {
  const valid = ['NSE', 'BSE', 'NASDAQ', 'NYSE'];
  const upperMkt = (mkt || '').toUpperCase();
  if (valid.includes(upperMkt)) return upperMkt;
  const upperTkr = (tkr || '').toUpperCase();
  if (upperTkr.endsWith('.NS')) return 'NSE';
  if (upperTkr.endsWith('.BO')) return 'BSE';
  return 'NASDAQ';
};

const verdictBadgeCls = (v = '') => {
  const up = v.toUpperCase();
  if (up.includes('POSITIVE') || up.includes('CONSTRUCTIVE')) {
    return 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/60';
  }
  if (up.includes('BEARISH') || up.includes('DEFENSIVE')) {
    return 'bg-red-900/50 text-red-300 border border-red-700/60';
  }
  return 'bg-amber-900/50 text-amber-300 border border-amber-700/60';
};

const sectionIconByKey = (key) => {
  if (key === 'company_overview') return Building2;
  if (key === 'fundamental') return Bot;
  if (key === 'technical') return Activity;
  if (key === 'news') return Newspaper;
  if (key === 'risk') return ShieldAlert;
  return FileText;
};

function Card({ title, icon: Icon, children, iconColor = 'text-emerald-400', badge = null }) {
  return (
    <div className="bg-gray-900/60 border border-emerald-900/30 rounded-xl p-5">
      <div className="flex items-center justify-between gap-2 mb-4 flex-wrap">
        <h3 className="text-sm font-semibold text-gray-300 uppercase tracking-wider flex items-center gap-2">
          <Icon className={`w-4 h-4 ${iconColor}`} />
          {title}
        </h3>
        {badge}
      </div>
      {children}
    </div>
  );
}

/* ─── Interactive Time vs. Stock Price SVG Chart ─── */
function TimeVsStockChart({ priceChart, ticker, period }) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const series = priceChart?.series || [];
  const fcPts = priceChart?.forecast_points || [];
  const sym = priceChart?.currency_symbol || '$';
  const isUp = (priceChart?.period_return_pct || 0) >= 0;

  const allPts = useMemo(() => {
    const hist = series.map((s) => ({ ...s, isForecast: false }));
    const fc = fcPts.map((f) => ({
      date: f.date,
      close: f.predicted_close,
      lower_bound: f.lower_bound,
      upper_bound: f.upper_bound,
      isForecast: true,
    }));
    return [...hist, ...fc];
  }, [series, fcPts]);

  const W = 820;
  const H = 240;
  const pad = { top: 20, right: 24, bottom: 28, left: 66 };

  const { minP, maxP } = useMemo(() => {
    if (!allPts.length) return { minP: 0, maxP: 100 };
    const vals = [];
    allPts.forEach((p) => {
      if (p.close != null) vals.push(Number(p.close));
      if (priceChart?.include_sma && p.sma_20 != null) vals.push(Number(p.sma_20));
      if (p.lower_bound != null) vals.push(Number(p.lower_bound));
      if (p.upper_bound != null) vals.push(Number(p.upper_bound));
    });
    const lo = Math.min(...vals);
    const hi = Math.max(...vals);
    const margin = Math.max((hi - lo) * 0.1, lo * 0.01);
    return { minP: lo - margin, maxP: hi + margin };
  }, [allPts, priceChart?.include_sma]);

  if (series.length < 2) return null;

  const toX = (i) => pad.left + (i / Math.max(allPts.length - 1, 1)) * (W - pad.left - pad.right);
  const toY = (v) => pad.top + (1 - (v - minP) / (maxP - minP || 1)) * (H - pad.top - pad.bottom);

  const histLen = series.length;
  const strokeColor = isUp ? '#10b981' : '#f43f5e';
  const histLine = series.map((p, i) => `${toX(i).toFixed(1)},${toY(p.close).toFixed(1)}`).join(' ');
  const baseAreaY = H - pad.bottom;
  const histArea =
    `M ${toX(0).toFixed(1)},${baseAreaY} ` +
    series.map((p, i) => `L ${toX(i).toFixed(1)},${toY(p.close).toFixed(1)}`).join(' ') +
    ` L ${toX(histLen - 1).toFixed(1)},${baseAreaY} Z`;

  const sma20Line = priceChart?.include_sma
    ? series
        .map((p, i) => (p.sma_20 != null ? `${toX(i).toFixed(1)},${toY(p.sma_20).toFixed(1)}` : null))
        .filter(Boolean)
        .join(' ')
    : '';

  const fcLine =
    fcPts.length > 0
      ? [`${toX(histLen - 1).toFixed(1)},${toY(series[histLen - 1].close).toFixed(1)}`]
          .concat(fcPts.map((f, idx) => `${toX(histLen + idx).toFixed(1)},${toY(f.predicted_close).toFixed(1)}`))
          .join(' ')
      : '';

  const active = hoverIdx !== null ? allPts[hoverIdx] : allPts[allPts.length - 1];
  const midIdx = Math.floor(allPts.length / 2);

  return (
    <Card
      title={`Time vs Stock Price Chart — ${ticker} (${(period || '1y').toUpperCase()})`}
      icon={TrendingUp}
      iconColor={isUp ? 'text-emerald-400' : 'text-rose-400'}
      badge={
        <div className="flex items-center gap-3 text-xs font-mono">
          <span className="text-gray-400">
            Low: <strong className="text-gray-200">{sym}{priceChart.period_low}</strong>
          </span>
          <span className="text-gray-400">
            High: <strong className="text-gray-200">{sym}{priceChart.period_high}</strong>
          </span>
          <span className={isUp ? 'text-emerald-400 font-bold' : 'text-rose-400 font-bold'}>
            {priceChart.period_return_pct >= 0 ? `+${priceChart.period_return_pct}%` : `${priceChart.period_return_pct}%`}
          </span>
        </div>
      }
    >
      <div className="space-y-2.5">
        <div className="flex items-center justify-between flex-wrap gap-2 text-xs">
          <div className="flex items-center gap-4 text-[11px]">
            <span className="flex items-center gap-1.5 text-gray-300">
              <span className="w-3.5 h-0.5 inline-block" style={{ backgroundColor: strokeColor }} />
              Close Price
            </span>
            {sma20Line && (
              <span className="flex items-center gap-1.5 text-blue-300">
                <span className="w-3.5 h-0.5 bg-blue-400 inline-block" />
                SMA 20
              </span>
            )}
            {fcLine && (
              <span className="flex items-center gap-1.5 text-cyan-300">
                <span className="w-3.5 h-0.5 bg-cyan-400 inline-block" />
                ML Forecast
              </span>
            )}
          </div>
          {active && (
            <div className="flex items-center gap-3 font-mono text-[11px] text-gray-300 bg-gray-950/80 px-2.5 py-1 rounded-lg border border-gray-800">
              <span>{active.date}</span>
              <span className="text-white font-bold">
                {active.isForecast ? 'Forecast' : 'Close'}: {sym}{active.close}
              </span>
              {active.sma_20 != null && <span className="text-blue-400">SMA20: {sym}{active.sma_20}</span>}
              {active.lower_bound != null && (
                <span className="text-cyan-300">CI: {sym}{active.lower_bound}–{sym}{active.upper_bound}</span>
              )}
            </div>
          )}
        </div>

        <svg viewBox={`0 0 ${W} ${H}`} className="w-full h-auto bg-gray-950/80 rounded-xl border border-gray-800/80">
          {[minP, (minP + maxP) / 2, maxP].map((tick, idx) => {
            const y = toY(tick);
            return (
              <g key={idx}>
                <line x1={pad.left} y1={y} x2={W - pad.right} y2={y} stroke="#1f2937" strokeDasharray="3 3" />
                <text x={pad.left - 8} y={y + 3} fill="#9ca3af" fontSize="9.5" textAnchor="end" fontFamily="monospace">
                  {sym}{tick >= 100 ? Math.round(tick) : tick.toFixed(2)}
                </text>
              </g>
            );
          })}
          <path d={histArea} fill={strokeColor} fillOpacity="0.14" />
          <polyline fill="none" stroke={strokeColor} strokeWidth="2.1" points={histLine} />
          {sma20Line && <polyline fill="none" stroke="#60a5fa" strokeWidth="1.2" strokeDasharray="4 3" points={sma20Line} />}
          {fcLine && (
            <>
              <line x1={toX(histLen - 1)} y1={pad.top} x2={toX(histLen - 1)} y2={H - pad.bottom} stroke="#475569" strokeDasharray="3 3" />
              <polyline fill="none" stroke="#22d3ee" strokeWidth="2" strokeDasharray="5 3" points={fcLine} />
            </>
          )}
          <text x={pad.left} y={H - 7} fill="#6b7280" fontSize="9.5" fontFamily="monospace">{allPts[0].date}</text>
          <text x={toX(midIdx)} y={H - 7} fill="#6b7280" fontSize="9.5" textAnchor="middle" fontFamily="monospace">{allPts[midIdx].date}</text>
          <text x={W - pad.right} y={H - 7} fill="#6b7280" fontSize="9.5" textAnchor="end" fontFamily="monospace">{allPts[allPts.length - 1].date}</text>
          {allPts.map((_, i) => (
            <rect
              key={`hc-${i}`}
              x={toX(i) - 4}
              y={pad.top}
              width={8}
              height={H - pad.top - pad.bottom}
              fill="transparent"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
              className="cursor-crosshair"
            />
          ))}
        </svg>
      </div>
    </Card>
  );
}

export default function ResearchReportTab({ initialStock = null, onTaskSaved = null }) {
  const [ticker, setTicker] = useState(initialStock?.ticker || 'AAPL');
  const [market, setMarket] = useState(
    initialStock ? resolveMarket(initialStock.ticker, initialStock.market) : 'NASDAQ'
  );
  const [period, setPeriod] = useState('1y');

  // Required user-selectable analysis checkboxes
  const [checks, setChecks] = useState({
    include_fundamental: true,
    include_technical: true,
    include_news: true,
    include_risk: true,
  });
  const [saveToHistory, setSaveToHistory] = useState(true);

  const [searchResults, setSearchResults] = useState([]);
  const [showDropdown, setShowDropdown] = useState(false);
  const debounceRef = useRef(null);

  const [loading, setLoading] = useState(false);
  const [exportingPdf, setExportingPdf] = useState(false);
  const [report, setReport] = useState(null);
  const [error, setError] = useState(null);
  const [evidenceFilter, setEvidenceFilter] = useState('all'); // all | factual | calculated | ai
  const [showRawMarkdown, setShowRawMarkdown] = useState(false);
  const activeReqRef = useRef(0);

  const generateReport = useCallback(async (targetTicker, targetMarket, targetPeriod, targetChecks = checks) => {
    const clean = (targetTicker || '').trim().toUpperCase();
    if (!clean) {
      toast.error('Please enter a ticker symbol.');
      return;
    }
    if (!Object.values(targetChecks).some(Boolean)) {
      toast.error('Select at least one analysis section to generate a report.');
      return;
    }

    const reqId = ++activeReqRef.current;
    setLoading(true);
    setError(null);
    setShowDropdown(false);

    try {
      const res = await api.post('/reports/generate', {
        ticker: clean,
        market: targetMarket || null,
        period: targetPeriod || '1y',
        ...targetChecks,
        save_to_history: saveToHistory,
      });

      if (reqId === activeReqRef.current) {
        setReport(res.data);
        setEvidenceFilter('all');
        if (res.data?.saved_task_id) {
          toast.success(`Research report generated & saved (#${res.data.saved_task_id})!`);
          if (onTaskSaved) onTaskSaved();
        } else {
          toast.success('Structured AI research report generated!');
        }
      }
    } catch (err) {
      if (reqId === activeReqRef.current) {
        const msg = err.response?.data?.detail || 'Failed to generate research report.';
        setError(msg);
        toast.error(msg);
      }
    } finally {
      if (reqId === activeReqRef.current) {
        setLoading(false);
      }
    }
  }, [checks, saveToHistory, onTaskSaved]);

  useEffect(() => {
    if (initialStock?.ticker) {
      const mkt = resolveMarket(initialStock.ticker, initialStock.market);
      setTicker(initialStock.ticker);
      setMarket(mkt);
      generateReport(initialStock.ticker, mkt, period, checks);
    }
  }, [initialStock?.ticker, initialStock?.market, initialStock?.requestKey]);

  const handleTickerChange = (val) => {
    setTicker(val);
    if (debounceRef.current) clearTimeout(debounceRef.current);
    const trimmed = val.trim();
    if (trimmed.length < 2) {
      setSearchResults([]);
      setShowDropdown(false);
      return;
    }
    debounceRef.current = setTimeout(async () => {
      try {
        const res = await api.get('/stocks/search', { params: { q: trimmed, market: market || 'ALL' } });
        setSearchResults(res.data || []);
        setShowDropdown((res.data || []).length > 0);
      } catch {
        setSearchResults([]);
      }
    }, 350);
  };

  const toggleCheckbox = (key) => {
    setChecks((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const selectAllAnalyses = () => {
    setChecks({
      include_fundamental: true,
      include_technical: true,
      include_news: true,
      include_risk: true,
    });
  };

  const handleDownloadMarkdown = () => {
    const md = report?.markdown_content;
    if (!md) return;
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${report?.ticker || 'stock'}_research_report.md`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleDownloadPdf = async () => {
    if (!report) return;
    setExportingPdf(true);
    try {
      const res = await api.post(
        '/reports/export/pdf',
        { report },
        { responseType: 'blob' }
      );
      const blob = new Blob([res.data], { type: 'application/pdf' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `${report?.ticker || 'stock'}_research_report.pdf`;
      a.click();
      URL.revokeObjectURL(url);
      toast.success('Downloaded PDF report!');
    } catch {
      toast.error('Failed to export PDF report.');
    } finally {
      setExportingPdf(false);
    }
  };

  const conflicts = report?.conflicting_findings || {};
  const lim = report?.data_limitations_and_uncertainty || {};
  const sources = report?.supporting_sources || [];

  return (
    <div className="space-y-6">
      {/* Header & Configuration Form */}
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <FileText className="w-5 h-5 text-emerald-400" />
              AI-Powered Research Report Generator
            </h2>
            <p className="text-xs text-gray-400 mt-0.5">
              Select which agent analyses to combine into a structured PDF or Markdown report distinguishing factual data, calculated metrics, and AI interpretations.
            </p>
          </div>
          <div className="flex gap-1 bg-gray-900/80 border border-emerald-900/40 rounded-xl p-1">
            {PERIOD_OPTIONS.map((p) => (
              <button
                key={p.value}
                type="button"
                onClick={() => setPeriod(p.value)}
                className={`px-2.5 py-1 rounded-lg text-xs font-semibold transition-colors ${
                  period === p.value ? 'bg-emerald-600 text-white' : 'text-gray-400 hover:text-white'
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>

        {/* Form Box */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            generateReport(ticker, market, period, checks);
          }}
          className="bg-gray-900/70 border border-emerald-900/40 rounded-xl p-4 space-y-4"
        >
          {/* Ticker + Market + Generate Button */}
          <div className="flex flex-wrap gap-3 relative">
            <div className="relative flex-1 min-w-[230px]">
              <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-gray-500" />
              <input
                value={ticker}
                onChange={(e) => handleTickerChange(e.target.value)}
                onFocus={() => searchResults.length > 0 && setShowDropdown(true)}
                placeholder="Search company or ticker (e.g. AAPL, RELIANCE.NS, STLA, TCS.NS)..."
                className="w-full bg-gray-800/85 border border-gray-700 focus:border-emerald-500 rounded-xl pl-9 pr-4 py-2.5 text-sm text-white placeholder-gray-500 outline-none"
              />
              {showDropdown && searchResults.length > 0 && (
                <div className="absolute z-30 left-0 right-0 mt-1.5 bg-gray-900 border border-emerald-800/60 rounded-xl shadow-2xl max-h-60 overflow-y-auto">
                  {searchResults.slice(0, 7).map((s) => (
                    <button
                      key={`${s.ticker}-${s.market}`}
                      type="button"
                      onClick={() => {
                        const mkt = resolveMarket(s.ticker, s.market);
                        setTicker(s.ticker);
                        setMarket(mkt);
                        setShowDropdown(false);
                      }}
                      className="w-full text-left px-4 py-2.5 hover:bg-emerald-900/30 flex items-center justify-between text-xs border-b border-gray-800/70 last:border-b-0"
                    >
                      <div>
                        <span className="font-mono font-bold text-emerald-400 mr-2">{s.ticker}</span>
                        <span className="text-gray-200">{s.company_name}</span>
                      </div>
                      <span className="text-gray-400 text-[11px] bg-gray-800 px-2 py-0.5 rounded">
                        {s.market || s.exchange}
                      </span>
                    </button>
                  ))}
                </div>
              )}
            </div>

            <select
              value={market}
              onChange={(e) => setMarket(e.target.value)}
              className="bg-gray-800/85 border border-gray-700 focus:border-emerald-500 rounded-xl px-3.5 py-2.5 text-sm text-white outline-none"
            >
              <option value="NASDAQ">NASDAQ</option>
              <option value="NYSE">NYSE</option>
              <option value="NSE">NSE</option>
              <option value="BSE">BSE</option>
              <option value="ALL">ALL</option>
            </select>

            <button
              type="submit"
              disabled={loading}
              className="bg-emerald-600 hover:bg-emerald-500 disabled:opacity-60 text-white text-sm font-semibold px-5 py-2.5 rounded-xl flex items-center gap-2 transition-colors shadow-lg shadow-emerald-900/30 whitespace-nowrap"
            >
              {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Sparkles className="w-4 h-4" />}
              Generate Report
            </button>
          </div>

          {/* Required Analyses Checkboxes */}
          <div className="space-y-2.5 pt-2 border-t border-gray-800/80">
            <div className="flex items-center justify-between flex-wrap gap-2 text-xs">
              <span className="font-semibold text-gray-300 uppercase tracking-wider">
                Select Required Report Analyses
              </span>
              <div className="flex items-center gap-4">
                <button
                  type="button"
                  onClick={selectAllAnalyses}
                  className="text-emerald-400 hover:text-emerald-300 font-medium"
                >
                  Select All
                </button>
                <label className="flex items-center gap-1.5 text-gray-300 cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={saveToHistory}
                    onChange={(e) => setSaveToHistory(e.target.checked)}
                    className="rounded border-gray-600 bg-gray-800 text-emerald-500 focus:ring-emerald-500"
                  />
                  <span>Save to Research History</span>
                </label>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              {ANALYSIS_CHECKBOXES.map((cb) => {
                const Icon = cb.icon;
                const checked = checks[cb.key];
                return (
                  <label
                    key={cb.key}
                    className={`cursor-pointer rounded-xl border p-3 flex items-start gap-2.5 transition-all select-none ${
                      checked
                        ? 'bg-emerald-950/35 border-emerald-600/70'
                        : 'bg-gray-950/60 border-gray-800 hover:border-gray-700 opacity-75'
                    }`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() => toggleCheckbox(cb.key)}
                      className="mt-0.5 rounded border-gray-600 bg-gray-800 text-emerald-500 focus:ring-emerald-500"
                    />
                    <div className="space-y-0.5">
                      <div className="text-xs font-semibold text-white flex items-center gap-1.5">
                        <Icon className={`w-3.5 h-3.5 ${cb.color}`} />
                        {cb.label}
                      </div>
                      <p className="text-[11px] text-gray-400 leading-snug">{cb.desc}</p>
                    </div>
                  </label>
                );
              })}
            </div>
          </div>
        </form>

        {/* Quick Picks */}
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="text-gray-500">Quick Generate:</span>
          {[
            { t: 'AAPL', m: 'NASDAQ' },
            { t: 'RELIANCE.NS', m: 'NSE' },
            { t: 'TCS.NS', m: 'NSE' },
            { t: 'MSFT', m: 'NASDAQ' },
            { t: 'STLA', m: 'NYSE' },
          ].map((q) => (
            <button
              key={q.t}
              type="button"
              onClick={() => {
                setTicker(q.t);
                setMarket(q.m);
                generateReport(q.t, q.m, period, checks);
              }}
              className="px-2.5 py-1 rounded-lg bg-gray-800/80 hover:bg-emerald-900/40 text-gray-300 hover:text-emerald-300 border border-gray-700/80 transition-colors font-mono"
            >
              {q.t}
            </button>
          ))}
        </div>
      </div>

      {/* Empty State */}
      {!loading && !report && !error && (
        <div className="bg-gray-900/40 border border-dashed border-emerald-900/40 rounded-2xl p-10 text-center space-y-3">
          <FileText className="w-10 h-10 text-emerald-500/70 mx-auto" />
          <h3 className="text-white font-semibold">Build Your Customized Multi-Agent Research Report</h3>
          <p className="text-gray-400 text-sm max-w-xl mx-auto">
            Choose which agent sections to include above and click <strong>Generate Report</strong> to compile Company Overview, selected analyses, conflicting findings, source links, and uncertainty notes—ready for PDF or Markdown download.
          </p>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="bg-red-950/50 border border-red-800/60 rounded-xl p-4 flex items-center gap-3 text-red-300 text-sm">
          <AlertTriangle className="w-5 h-5 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="py-16 flex flex-col items-center justify-center gap-3 text-gray-400">
          <Loader2 className="w-8 h-8 animate-spin text-emerald-400" />
          <p className="text-sm">
            Compiling selected analyses, separating factual vs. calculated vs. AI evidence, and building exportable report for{' '}
            <span className="text-emerald-300 font-mono">{ticker.toUpperCase()}</span>...
          </p>
        </div>
      )}

      {/* Generated Report View */}
      {!loading && report && (
        <div className="space-y-6">
          {/* Header Banner & Download Actions */}
          <div className="bg-gray-900/70 border border-emerald-800/40 rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-start justify-between gap-4">
              <div>
                <div className="flex items-center gap-2.5 flex-wrap">
                  <h3 className="text-xl font-bold text-white">{report.company_name}</h3>
                  <span className="font-mono text-xs bg-emerald-900/60 text-emerald-300 px-2.5 py-0.5 rounded-full border border-emerald-700/50">
                    {report.ticker}
                  </span>
                  <span className="text-xs bg-gray-800 text-gray-300 px-2.5 py-0.5 rounded-full">{report.market}</span>
                  <span className="text-xs bg-gray-800 text-cyan-300 px-2.5 py-0.5 rounded-full flex items-center gap-1">
                    <Clock className="w-3 h-3" /> {report.generated_at}
                  </span>
                  {report.saved_task_id && (
                    <span className="text-xs bg-emerald-950 text-emerald-300 border border-emerald-700/60 px-2.5 py-0.5 rounded-full">
                      Saved (#{report.saved_task_id})
                    </span>
                  )}
                </div>
                <div className="text-xs text-gray-400 mt-1.5">
                  Included Sections: <strong className="text-gray-200">{(report.selected_section_labels || []).join(' · ')}</strong>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <span className={`px-3.5 py-1.5 rounded-xl text-xs font-bold ${verdictBadgeCls(report.overall_verdict)}`}>
                  {report.overall_verdict} ({report.confidence} Confidence)
                </span>
                <button
                  type="button"
                  onClick={handleDownloadPdf}
                  disabled={exportingPdf}
                  className="bg-rose-700 hover:bg-rose-600 disabled:opacity-60 text-white text-xs px-3.5 py-2 rounded-xl font-semibold flex items-center gap-1.5 transition-colors shadow-md"
                >
                  {exportingPdf ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Download className="w-3.5 h-3.5" />}
                  Download PDF
                </button>
                <button
                  type="button"
                  onClick={handleDownloadMarkdown}
                  className="bg-gray-800 hover:bg-gray-700 text-gray-200 text-xs px-3.5 py-2 rounded-xl font-semibold flex items-center gap-1.5 transition-colors border border-gray-700"
                >
                  <Download className="w-3.5 h-3.5 text-cyan-400" />
                  Download .MD
                </button>
              </div>
            </div>

            {/* Executive Summary with AI Interpretation badge */}
            <div className="bg-gray-950/75 border border-emerald-900/40 rounded-lg p-3.5 text-sm text-gray-200 leading-relaxed space-y-1.5">
              <span className="inline-flex items-center gap-1 text-[10px] font-bold uppercase px-2 py-0.5 rounded bg-emerald-900/50 text-emerald-300 border border-emerald-700/60">
                <Sparkles className="w-3 h-3" /> AI Interpretation · Executive Summary
              </span>
              <p className="text-xs sm:text-sm text-gray-200">{report.executive_summary}</p>
            </div>

            {/* Evidence Distinction Legend & Interactive Filter */}
            <div className="flex flex-wrap items-center justify-between gap-3 pt-2 border-t border-gray-800/80 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-gray-400 font-semibold">Attribution Distinction:</span>
                <span className="px-2 py-0.5 rounded bg-sky-900/50 text-sky-300 border border-sky-700/60 font-semibold text-[11px]">
                  Factual Data
                </span>
                <span className="px-2 py-0.5 rounded bg-purple-900/50 text-purple-300 border border-purple-700/60 font-semibold text-[11px]">
                  Calculated Metric
                </span>
                <span className="px-2 py-0.5 rounded bg-emerald-900/50 text-emerald-300 border border-emerald-700/60 font-semibold text-[11px]">
                  AI Interpretation
                </span>
              </div>

              <div className="flex flex-wrap gap-1.5">
                {[
                  { id: 'all', label: 'All Evidence' },
                  { id: 'factual', label: 'Factual Only' },
                  { id: 'calculated', label: 'Calculated Only' },
                  { id: 'ai', label: 'AI Interpretations Only' },
                ].map((f) => (
                  <button
                    key={f.id}
                    type="button"
                    onClick={() => setEvidenceFilter(f.id)}
                    className={`px-2.5 py-1 rounded-lg text-[11px] font-medium transition-colors ${
                      evidenceFilter === f.id
                        ? 'bg-emerald-600 text-white'
                        : 'bg-gray-800 text-gray-400 hover:text-white'
                    }`}
                  >
                    {f.label}
                  </button>
                ))}
              </div>
            </div>
          </div>

          {/* Time vs. Stock Price Graph */}
          {report.price_chart && (
            <TimeVsStockChart
              priceChart={report.price_chart}
              ticker={report.ticker}
              period={report.period}
            />
          )}

          {/* Selected Analysis Sections (Company Overview, Fundamental, Technical, News, Risk) */}
          {(report.sections || []).map((sec) => {
            const SecIcon = sectionIconByKey(sec.key);
            if (!sec.included) {
              return (
                <div
                  key={sec.key}
                  className="bg-gray-900/30 border border-dashed border-gray-800 rounded-xl px-5 py-3 flex items-center justify-between text-xs text-gray-500"
                >
                  <span className="flex items-center gap-2 font-medium">
                    <SecIcon className="w-4 h-4 text-gray-600" />
                    {sec.title}
                  </span>
                  <span>Not selected by user checkboxes</span>
                </div>
              );
            }

            const showFact = (evidenceFilter === 'all' || evidenceFilter === 'factual') && (sec.factual_data || []).length > 0;
            const showCalc = (evidenceFilter === 'all' || evidenceFilter === 'calculated') && (sec.calculated_metrics || []).length > 0;
            const showAi = (evidenceFilter === 'all' || evidenceFilter === 'ai') && (sec.ai_interpretations || []).length > 0;

            return (
              <Card
                key={sec.key}
                title={sec.title}
                icon={SecIcon}
                iconColor="text-cyan-400"
                badge={
                  <span
                    className={`text-[11px] px-2.5 py-0.5 rounded-full font-semibold uppercase ${
                      sec.status === 'completed'
                        ? 'bg-emerald-900/50 text-emerald-300 border border-emerald-700/50'
                        : sec.status === 'partial'
                        ? 'bg-amber-900/50 text-amber-300 border border-amber-700/50'
                        : 'bg-red-900/50 text-red-300 border border-red-700/50'
                    }`}
                  >
                    {sec.status}
                  </span>
                }
              >
                <div className="space-y-4">
                  {/* Factual Data Bucket */}
                  {showFact && (
                    <div className="bg-sky-950/20 border border-sky-800/40 rounded-xl p-3.5 space-y-2">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
                        <Database className="w-3.5 h-3.5" />
                        Factual Data (Direct Market, Statement &amp; News Facts)
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
                        {sec.factual_data.map((f, i) => (
                          <div key={i} className="bg-gray-950/75 border border-gray-800/90 rounded-lg p-2.5 space-y-1">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-sky-300 font-semibold">{f.label}</span>
                              {f.url && (
                                <a
                                  href={f.url}
                                  target="_blank"
                                  rel="noopener noreferrer"
                                  className="text-cyan-400 hover:underline inline-flex items-center gap-0.5 text-[10px]"
                                >
                                  Source <ExternalLink className="w-2.5 h-2.5" />
                                </a>
                              )}
                            </div>
                            <p className="text-gray-200">{f.value}</p>
                            <div className="text-[10px] text-gray-500">{f.source} • {f.timestamp}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* Calculated Metrics Bucket */}
                  {showCalc && (
                    <div className="bg-purple-950/20 border border-purple-800/40 rounded-xl p-3.5 space-y-2">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-purple-300 flex items-center gap-1.5">
                        <Calculator className="w-3.5 h-3.5" />
                        Calculated Metrics (Quantitative Ratios, Indicators &amp; Models)
                      </div>
                      <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5 text-xs">
                        {sec.calculated_metrics.map((c, i) => (
                          <div key={i} className="bg-gray-950/75 border border-gray-800/90 rounded-lg p-2.5 space-y-1">
                            <div className="text-purple-300 font-semibold">{c.label}</div>
                            <p className="text-white font-mono text-[11.5px]">{c.value}</p>
                            <div className="text-[10px] text-gray-500">Basis: {c.basis}</div>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {/* AI Interpretations Bucket */}
                  {showAi && (
                    <div className="bg-emerald-950/20 border border-emerald-800/40 rounded-xl p-3.5 space-y-2">
                      <div className="text-[11px] font-bold uppercase tracking-wider text-emerald-300 flex items-center gap-1.5">
                        <Sparkles className="w-3.5 h-3.5" />
                        AI Interpretations &amp; Synthesis
                      </div>
                      <div className="space-y-2 text-xs">
                        {sec.ai_interpretations.map((a, i) => (
                          <div key={i} className="bg-gray-950/75 border border-gray-800/90 rounded-lg p-2.5 space-y-1">
                            <div className="flex items-center justify-between gap-2 flex-wrap">
                              <span className="text-emerald-300 font-semibold">{a.label}</span>
                              <span className="text-[10px] text-gray-500">{a.agent}</span>
                            </div>
                            <p className="text-gray-200 leading-relaxed">{a.statement}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </Card>
            );
          })}

          {/* Conflicting Findings */}
          <Card
            title="Conflicting Findings Across Agents"
            icon={GitMerge}
            iconColor={conflicts.conflicts_detected ? 'text-amber-400' : 'text-emerald-400'}
            badge={
              <span className="text-xs px-2.5 py-0.5 rounded-full bg-gray-800 text-gray-300 border border-gray-700 font-semibold">
                Agreement: {conflicts.agreement_score_pct ?? 100}% ({conflicts.conflict_count || 0} conflict(s))
              </span>
            }
          >
            {conflicts.conflicts && conflicts.conflicts.length > 0 ? (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
                {conflicts.conflicts.map((c, i) => (
                  <div key={i} className="bg-amber-950/25 border border-amber-800/50 rounded-xl p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <strong className="text-amber-300">{c.pair}</strong>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-900/60 text-amber-200">
                        {c.severity}
                      </span>
                    </div>
                    <div className="font-medium text-white">{c.type}</div>
                    <p className="text-gray-300">{c.implication}</p>
                  </div>
                ))}
              </div>
            ) : (
              <div className="text-xs text-emerald-300 bg-emerald-950/25 border border-emerald-900/40 rounded-lg p-3 flex items-center gap-2">
                <CheckCircle2 className="w-4 h-4 shrink-0" />
                No major contradictions identified across the selected analysis sections.
              </div>
            )}
          </Card>

          {/* Supporting Source Links & Timestamps + Data Limitations & Uncertainty */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card
              title={`Supporting Source Links & Timestamps (${sources.length})`}
              icon={ExternalLink}
              iconColor="text-cyan-400"
            >
              <div className="space-y-2 max-h-80 overflow-y-auto pr-1 text-xs">
                {sources.map((src, idx) => (
                  <div key={idx} className="bg-gray-950/80 border border-gray-800 rounded-lg p-2.5 flex items-start justify-between gap-2">
                    <div className="space-y-0.5 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="font-semibold text-white">{src.source_name}</span>
                        <span className="text-[10px] bg-gray-800 text-gray-300 px-1.5 py-0.5 rounded">{src.category}</span>
                      </div>
                      {src.title && <p className="text-[11px] text-gray-300 line-clamp-2">{src.title}</p>}
                      <div className="text-[10px] font-mono text-gray-500">{src.timestamp}</div>
                    </div>
                    {src.url && (
                      <a
                        href={src.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="text-cyan-400 hover:underline shrink-0 inline-flex items-center gap-0.5 font-medium"
                      >
                        Open <ExternalLink className="w-3 h-3" />
                      </a>
                    )}
                  </div>
                ))}
              </div>
            </Card>

            <Card
              title="Data Limitations & Uncertainty"
              icon={HelpCircle}
              iconColor="text-yellow-400"
              badge={
                <span className="text-xs px-2.5 py-0.5 rounded-full bg-yellow-900/40 text-yellow-300 border border-yellow-700/50 font-semibold">
                  Reliability: {lim.reliability_score}/100 ({lim.reliability_tier})
                </span>
              }
            >
              <div className="space-y-2.5 max-h-80 overflow-y-auto pr-1 text-xs">
                {(lim.missing_or_outdated_issues || []).map((iss, i) => (
                  <div key={`iss-${i}`} className="bg-gray-950/80 border border-gray-800 rounded-lg p-2.5 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-sky-300">[Factual Audit] {iss.category}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-gray-800 text-gray-300">{iss.severity}</span>
                    </div>
                    <p className="text-[11px] text-gray-400">{iss.detail}</p>
                  </div>
                ))}
                {(lim.uncertainty_explanations || []).map((u, i) => (
                  <div key={`u-${i}`} className="bg-gray-950/80 border border-gray-800 rounded-lg p-2.5 space-y-1">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-semibold text-emerald-300">[Model Limit] {u.area}</span>
                      <span className="text-[10px] px-2 py-0.5 rounded-full bg-gray-800 text-gray-300">{u.impact}</span>
                    </div>
                    <p className="text-[11px] text-gray-400">{u.explanation}</p>
                  </div>
                ))}
              </div>
            </Card>
          </div>

          {/* Collapsible Markdown Document Source */}
          <Card
            title="Markdown Report Document"
            icon={FileText}
            iconColor="text-gray-400"
            badge={
              <button
                type="button"
                onClick={() => setShowRawMarkdown((v) => !v)}
                className="text-xs text-emerald-400 hover:text-emerald-300 flex items-center gap-1 font-medium"
              >
                {showRawMarkdown ? <ChevronUp className="w-3.5 h-3.5" /> : <ChevronDown className="w-3.5 h-3.5" />}
                {showRawMarkdown ? 'Hide' : 'Preview'} Raw Markdown
              </button>
            }
          >
            {showRawMarkdown ? (
              <pre className="bg-gray-950 border border-gray-800 rounded-xl p-4 text-xs text-gray-300 overflow-x-auto whitespace-pre-wrap font-mono max-h-96">
                {report.markdown_content}
              </pre>
            ) : (
              <p className="text-xs text-gray-400">
                Ready for export via <strong>Download PDF</strong> or <strong>Download .MD</strong> above.
              </p>
            )}
          </Card>

          <p className="text-[11px] text-gray-500 text-center">{report.disclaimer}</p>
        </div>
      )}
    </div>
  );
}
