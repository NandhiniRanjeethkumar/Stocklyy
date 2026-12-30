import React, { useState, useEffect, useRef } from 'react';
import api from '../api/client';
import {
  ShieldAlert, ShieldCheck, Search, Building2, AlertTriangle, AlertCircle,
  CheckCircle, Clock, Trash2, ChevronRight, Printer, Bookmark, RefreshCw,
  Activity, Layers, GitCompare, FileWarning, Compass, HelpCircle, TrendingDown, TrendingUp
} from 'lucide-react';

const EXCHANGES = [
  { id: 'NSE', name: 'NSE', full: 'National Stock Exchange of India', country: 'India', flag: '🇮🇳' },
  { id: 'BSE', name: 'BSE', full: 'Bombay Stock Exchange', country: 'India', flag: '🇮🇳' },
  { id: 'NASDAQ', name: 'NASDAQ', full: 'NASDAQ Stock Market', country: 'United States', flag: '🇺🇸' },
  { id: 'NYSE', name: 'NYSE', full: 'New York Stock Exchange', country: 'United States', flag: '🇺🇸' },
];

const PERIODS = ['3 Months', '6 Months', '1 Year', '2 Years'];

export default function RiskReliabilityTab({ onAddToWatchlist, watchlist = [] }) {
  const [selectedExchange, setSelectedExchange] = useState('NASDAQ');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCompany, setSelectedCompany] = useState({
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    country: 'United States',
  });
  const [period, setPeriod] = useState('1 Year');

  // Strict Prefix Autocomplete State
  const [suggestions, setSuggestions] = useState([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const autocompleteRef = useRef(null);
  const debounceTimerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const latestRequestIdRef = useRef(0);

  // Analysis State
  const [analyzing, setAnalyzing] = useState(false);
  const [analysisResult, setAnalysisResult] = useState(null);
  const [analysisError, setAnalysisError] = useState('');

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Sub-Tab: 'overview' | 'volatility' | 'risks' | 'conflicts-gaps' | 'scenarios'
  const [activeSubTab, setActiveSubTab] = useState('overview');

  // Toast State
  const [toast, setToast] = useState({ message: '', type: '' });
  const showToast = (message, type = 'success') => {
    setToast({ message, type });
    setTimeout(() => setToast({ message: '', type: '' }), 4000);
  };

  useEffect(() => {
    function handleClickOutside(e) {
      if (autocompleteRef.current && !autocompleteRef.current.contains(e.target)) {
        setShowSuggestions(false);
      }
    }
    document.addEventListener('mousedown', handleClickOutside);
    return () => document.removeEventListener('mousedown', handleClickOutside);
  }, []);

  // Strict exchange-scoped prefix autocomplete
  useEffect(() => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (abortControllerRef.current) abortControllerRef.current.abort();

    const trimmed = searchQuery.trim();
    if (!trimmed) {
      latestRequestIdRef.current += 1;
      setSuggestions([]);
      setLoadingSuggestions(false);
      return;
    }

    const reqId = ++latestRequestIdRef.current;
    const controller = new AbortController();
    abortControllerRef.current = controller;
    setLoadingSuggestions(true);

    debounceTimerRef.current = setTimeout(async () => {
      try {
        const res = await api.get(
          `/market-data/search?market=${selectedExchange}&q=${encodeURIComponent(trimmed)}`,
          { signal: controller.signal }
        );
        if (reqId !== latestRequestIdRef.current) return;
        setSuggestions(res.data || []);
      } catch (err) {
        if (err.name !== 'CanceledError' && err.code !== 'ERR_CANCELED') {
          console.error('Failed to search companies:', err);
          if (reqId === latestRequestIdRef.current) setSuggestions([]);
        }
      } finally {
        if (reqId === latestRequestIdRef.current) {
          setLoadingSuggestions(false);
        }
      }
    }, 150);

    return () => {
      clearTimeout(debounceTimerRef.current);
      controller.abort();
    };
  }, [searchQuery, selectedExchange]);

  const loadHistory = async () => {
    try {
      setLoadingHistory(true);
      const res = await api.get('/risk/history');
      setHistory(res.data || []);
    } catch (err) {
      console.error('Failed to load risk analysis history:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    loadHistory();
  }, []);

  const handleSelectExchange = (exch) => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (abortControllerRef.current) abortControllerRef.current.abort();
    latestRequestIdRef.current += 1;
    setSelectedExchange(exch);
    setSearchQuery('');
    setSelectedCompany(null);
    setSuggestions([]);
    setShowSuggestions(false);
    setLoadingSuggestions(false);
  };

  const handleRunAnalysis = async () => {
    if (!selectedCompany?.ticker || selectedCompany.market?.toUpperCase() !== selectedExchange.toUpperCase()) {
      setAnalysisError(`Please select a valid company listed on ${selectedExchange} from the suggestions.`);
      return;
    }

    setAnalyzing(true);
    setAnalysisError('');
    try {
      const res = await api.post('/risk/analyze', {
        ticker: selectedCompany.ticker,
        market: selectedExchange,
        company_name: selectedCompany.name,
        period,
      });
      setAnalysisResult(res.data);
      setActiveSubTab('overview');
      showToast(`Risk & Reliability Audit complete for ${res.data.ticker}`);
      loadHistory();
    } catch (err) {
      console.error(err);
      const detail = err.response?.data?.detail || 'Failed to execute cross-agent Risk & Reliability analysis.';
      setAnalysisError(detail);
      showToast(detail, 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleLoadReport = async (analysisId) => {
    try {
      setAnalyzing(true);
      const res = await api.get(`/risk/${analysisId}`);
      setAnalysisResult(res.data);
      setActiveSubTab('overview');
      window.scrollTo({ top: 380, behavior: 'smooth' });
    } catch (err) {
      showToast('Failed to load persisted risk report.', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleDeleteReport = async (e, analysisId, ticker) => {
    e.stopPropagation();
    try {
      await api.delete(`/risk/${analysisId}`);
      setHistory((prev) => prev.filter((item) => item.analysis_id !== analysisId));
      if (analysisResult?.analysis_id === analysisId) {
        setAnalysisResult(null);
      }
      showToast(`Deleted risk report for ${ticker}`);
    } catch (err) {
      showToast('Failed to delete report.', 'error');
    }
  };

  const handleWatchlistClick = async () => {
    if (!analysisResult || !onAddToWatchlist) return;
    await onAddToWatchlist(analysisResult.ticker, analysisResult.market, analysisResult.company_name);
    showToast(`${analysisResult.ticker} added to Watchlist!`);
  };

  const normalizeWatchTicker = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
  const isAlreadyWatched = analysisResult
    ? watchlist.some(
        (w) =>
          normalizeWatchTicker(w.ticker) === normalizeWatchTicker(analysisResult.ticker) &&
          (w.market || '').toUpperCase() === (analysisResult.market || '').toUpperCase()
      )
    : false;

  const riskBadgeStyle = (level) => {
    if (level === 'High') return 'text-rose-400 bg-rose-500/10 border-rose-500/30';
    if (level === 'Elevated') return 'text-orange-400 bg-orange-500/10 border-orange-500/30';
    if (level === 'Moderate') return 'text-amber-300 bg-amber-500/10 border-amber-500/30';
    return 'text-emerald-400 bg-emerald-500/10 border-emerald-500/30';
  };

  const severityBadge = (sev) => {
    if (sev === 'High') return 'text-rose-300 bg-rose-500/15 border-rose-500/40';
    if (sev === 'Medium') return 'text-amber-300 bg-amber-500/15 border-amber-500/40';
    return 'text-sky-300 bg-sky-500/15 border-sky-500/40';
  };

  const renderMarkdownBlock = (text) => {
    if (!text) return null;
    return text.split('\n\n').map((para, idx) => (
      <p key={idx} className="text-sm text-slate-300 leading-relaxed mb-3 last:mb-0">
        {para.split(/(\*\*.*?\*\*)/g).map((part, pIdx) =>
          part.startsWith('**') && part.endsWith('**') ? (
            <strong key={pIdx} className="text-white font-semibold">
              {part.slice(2, -2)}
            </strong>
          ) : (
            part
          )
        )}
      </p>
    ));
  };

  // Drawdown SVG renderer
  const renderDrawdownChart = (series = []) => {
    if (!series || series.length < 3) {
      return (
        <div className="h-56 flex items-center justify-center text-xs text-slate-500 border border-slate-800 rounded-2xl bg-slate-950/60">
          Insufficient price series to plot historical drawdown curve.
        </div>
      );
    }

    const width = 760;
    const height = 220;
    const padL = 48;
    const padR = 16;
    const padT = 18;
    const padB = 28;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const minDD = Math.min(-5, ...series.map((d) => d.drawdown_pct ?? 0));
    const maxDD = 0;
    const rangeDD = Math.max(5, maxDD - minDD);

    const xAt = (i) => padL + (i / Math.max(1, series.length - 1)) * plotW;
    const yAt = (val) => padT + ((maxDD - val) / rangeDD) * plotH;

    const linePts = series.map((d, i) => `${xAt(i).toFixed(1)},${yAt(d.drawdown_pct ?? 0).toFixed(1)}`).join(' ');
    const areaPath = `M ${padL},${padT} L ${linePts} L ${xAt(series.length - 1).toFixed(1)},${padT} Z`;

    const gridLevels = [0, minDD * 0.33, minDD * 0.66, minDD];

    return (
      <div className="bg-slate-950/70 border border-slate-800 rounded-2xl p-4">
        <div className="flex items-center justify-between mb-3">
          <div>
            <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">
              Peak-to-Trough Underwater Drawdown Curve (%)
            </h4>
            <p className="text-[11px] text-slate-500">
              Measures percentage decline below running cumulative closing highs across the selected period
            </p>
          </div>
          <span className="text-[11px] font-mono text-rose-400">
            Max Drawdown: {Math.min(...series.map((d) => d.drawdown_pct ?? 0)).toFixed(2)}%
          </span>
        </div>
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-56 overflow-visible">
          {gridLevels.map((lvl, idx) => (
            <g key={idx}>
              <line
                x1={padL}
                y1={yAt(lvl)}
                x2={width - padR}
                y2={yAt(lvl)}
                stroke="#1e293b"
                strokeDasharray="3 3"
              />
              <text x={padL - 8} y={yAt(lvl) + 3} textAnchor="end" className="fill-slate-500 text-[10px] font-mono">
                {lvl.toFixed(0)}%
              </text>
            </g>
          ))}
          <path d={areaPath} fill="rgba(244, 63, 94, 0.16)" />
          <polyline fill="none" stroke="#f43f5e" strokeWidth="2" points={linePts} />
          <text x={padL} y={height - 6} className="fill-slate-500 text-[10px] font-mono">
            {series[0]?.date}
          </text>
          <text x={width - padR} y={height - 6} textAnchor="end" className="fill-slate-500 text-[10px] font-mono">
            {series[series.length - 1]?.date}
          </text>
        </svg>
      </div>
    );
  };

  return (
    <div className="space-y-6">
      {/* Toast */}
      {toast.message && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-5 py-3.5 rounded-xl border shadow-2xl flex items-center gap-3 text-sm font-semibold animate-fade-in ${
            toast.type === 'error'
              ? 'bg-rose-950/90 border-rose-500/40 text-rose-200'
              : 'bg-emerald-950/90 border-emerald-500/40 text-emerald-200'
          }`}
        >
          {toast.type === 'error' ? <AlertCircle size={18} /> : <CheckCircle size={18} />}
          {toast.message}
        </div>
      )}

      {/* Control Panel */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-6 border-b border-slate-800/80">
          <div className="flex items-start gap-4">
            <div className="p-3 bg-gradient-to-br from-rose-500/20 to-amber-500/20 border border-rose-500/30 rounded-2xl text-rose-400">
              <ShieldAlert size={28} />
            </div>
            <div>
              <div className="flex items-center gap-2.5">
                <h2 className="text-xl font-bold text-white tracking-tight">
                  Agent 6: Risk & Reliability Agent
                </h2>
                <span className="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider bg-rose-500/15 text-rose-300 border border-rose-500/30 rounded-full">
                  Cross-Agent Risk Auditor
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1 max-w-3xl">
                Audits historical volatility, peak-to-trough maximum drawdown, financial & sector risks, cross-agent conflicts
                (Agents 3, 4 & 5), missing/stale disclosures, and Bull/Base/Bear scenario uncertainty.
              </p>
            </div>
          </div>
        </div>

        {/* Step 1: Exchange Selection */}
        <div className="mt-6">
          <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-3 block">
            1. Select Listed Stock Exchange
          </label>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {EXCHANGES.map((ex) => {
              const active = selectedExchange === ex.id;
              return (
                <button
                  key={ex.id}
                  onClick={() => handleSelectExchange(ex.id)}
                  className={`p-3.5 rounded-2xl border text-left transition-all ${
                    active
                      ? 'bg-rose-600/15 border-rose-500/60 shadow-lg shadow-rose-900/20'
                      : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-base">{ex.flag}</span>
                    <span
                      className={`text-xs font-bold px-2 py-0.5 rounded-md ${
                        active ? 'bg-rose-500 text-white' : 'bg-slate-800 text-slate-400'
                      }`}
                    >
                      {ex.name}
                    </span>
                  </div>
                  <div className="mt-2 text-xs font-medium text-slate-300 truncate">{ex.full}</div>
                  <div className="text-[10px] text-slate-500">{ex.country}</div>
                </button>
              );
            })}
          </div>
        </div>

        {/* Step 2: Strict Prefix Search & Period Controls */}
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-5 relative" ref={autocompleteRef}>
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              2. Search Company on {selectedExchange}
            </label>
            <div className="relative">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setShowSuggestions(true);
                  if (selectedCompany) setSelectedCompany(null);
                }}
                onFocus={() => setShowSuggestions(true)}
                placeholder={`Type company or symbol prefix on ${selectedExchange}...`}
                className="w-full pl-10 pr-4 py-3 bg-slate-950 border border-slate-800 focus:border-rose-500 rounded-xl text-sm text-white placeholder-slate-500 outline-none transition"
              />
            </div>

            {showSuggestions && searchQuery.trim().length > 0 && (
              <div className="absolute z-30 left-0 right-0 mt-1.5 bg-slate-900 border border-slate-700 rounded-xl shadow-2xl max-h-64 overflow-y-auto">
                {loadingSuggestions ? (
                  <div className="p-3 text-xs text-slate-400 flex items-center gap-2">
                    <RefreshCw size={13} className="animate-spin" /> Searching {selectedExchange}...
                  </div>
                ) : suggestions.length === 0 ? (
                  <div className="p-3 text-xs text-slate-400">No matching companies found.</div>
                ) : (
                  suggestions.map((item) => (
                    <button
                      key={`${item.market}-${item.ticker}`}
                      onClick={() => {
                        setSelectedCompany(item);
                        setSearchQuery(`${item.name} (${item.ticker})`);
                        setShowSuggestions(false);
                      }}
                      className="w-full px-4 py-2.5 text-left hover:bg-slate-800 flex items-center justify-between border-b border-slate-800/60 last:border-none"
                    >
                      <div>
                        <div className="text-sm font-semibold text-white">{item.name}</div>
                        <div className="text-[11px] text-slate-400">
                          {item.ticker} • {item.sector || item.market}
                        </div>
                      </div>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-rose-300">
                        {item.market}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          {/* Lookback Period */}
          <div className="lg:col-span-3">
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              3. Volatility / Drawdown Window
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="w-full px-3.5 py-3 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white outline-none focus:border-rose-500"
            >
              {PERIODS.map((p) => (
                <option key={p} value={p}>
                  {p}
                </option>
              ))}
            </select>
          </div>

          {/* Selected Pill + Trigger */}
          <div className="lg:col-span-4 flex flex-col sm:flex-row gap-3 items-stretch sm:items-center">
            <div className="flex-1 px-3.5 py-2.5 bg-slate-950/70 border border-slate-800 rounded-xl min-h-[46px] flex items-center gap-2">
              <Building2 size={15} className="text-rose-400 shrink-0" />
              {selectedCompany ? (
                <div className="truncate">
                  <span className="text-xs font-bold text-white">{selectedCompany.ticker}</span>
                  <span className="text-[11px] text-slate-400 ml-1.5 truncate">{selectedCompany.name}</span>
                </div>
              ) : (
                <span className="text-xs text-slate-500">Select a company...</span>
              )}
            </div>
            <button
              onClick={handleRunAnalysis}
              disabled={analyzing || !selectedCompany}
              className="px-5 py-3 rounded-xl font-bold text-xs uppercase tracking-wider bg-gradient-to-r from-rose-600 to-amber-600 hover:from-rose-500 hover:to-amber-500 disabled:opacity-50 text-white shadow-lg shadow-rose-900/30 flex items-center justify-center gap-2 transition whitespace-nowrap"
            >
              {analyzing ? (
                <>
                  <RefreshCw size={15} className="animate-spin" /> Auditing Agents...
                </>
              ) : (
                <>
                  <ShieldAlert size={15} /> Run Risk Audit
                </>
              )}
            </button>
          </div>
        </div>

        {analysisError && (
          <div className="mt-4 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
            <AlertTriangle size={15} /> {analysisError}
          </div>
        )}
      </div>

      {/* Main Analysis Report */}
      {analysisResult && (
        <div className="space-y-6 animate-fade-in">
          {/* Executive Header Card */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-6">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="text-2xl font-extrabold text-white">
                    {analysisResult.company_name} ({analysisResult.ticker})
                  </h3>
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-bold bg-slate-800 text-slate-300 border border-slate-700">
                    {analysisResult.market}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-bold bg-slate-800 text-amber-300 border border-slate-700">
                    {analysisResult.period}
                  </span>
                </div>
                <div className="flex flex-wrap items-center gap-4 mt-2 text-xs text-slate-400">
                  <span className="flex items-center gap-1.5">
                    <Layers size={13} className="text-rose-400" /> Sector: {analysisResult.financial_sector_risks?.sector || 'N/A'}
                  </span>
                  <span className="flex items-center gap-1.5">
                    <Clock size={13} className="text-slate-500" /> Audited: {analysisResult.retrieved_at_local}
                  </span>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-4">
                {/* Risk Score Box */}
                <div className={`px-4 py-3 rounded-2xl border ${riskBadgeStyle(analysisResult.overall_risk_level)}`}>
                  <div className="text-[10px] font-bold uppercase tracking-wider opacity-80">Overall Risk Level</div>
                  <div className="flex items-baseline gap-2 mt-0.5">
                    <span className="text-2xl font-black">{analysisResult.overall_risk_level}</span>
                    <span className="text-xs font-mono opacity-80">{analysisResult.risk_score}/100</span>
                  </div>
                </div>

                {/* Reliability Grade Box */}
                <div className="px-4 py-3 rounded-2xl border border-indigo-500/30 bg-indigo-500/10 text-indigo-300">
                  <div className="text-[10px] font-bold uppercase tracking-wider opacity-80">Findings Reliability</div>
                  <div className="flex items-baseline gap-2 mt-0.5">
                    <span className="text-2xl font-black">Grade {analysisResult.reliability_grade}</span>
                    <span className="text-xs font-mono opacity-80">{analysisResult.reliability_score}/100</span>
                  </div>
                </div>

                <div className="flex flex-col gap-2">
                  <button
                    onClick={handleWatchlistClick}
                    disabled={isAlreadyWatched}
                    className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 border transition ${
                      isAlreadyWatched
                        ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300 cursor-default'
                        : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-white'
                    }`}
                  >
                    <Bookmark size={13} />
                    {isAlreadyWatched ? 'In Watchlist' : '+ Watchlist'}
                  </button>
                  <button
                    onClick={() => window.print()}
                    className="px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 transition"
                  >
                    <Printer size={13} /> Print Dossier
                  </button>
                </div>
              </div>
            </div>

            {/* Cross-Agent Alignment Strip */}
            <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-3 pt-5 border-t border-slate-800/80">
              {/* Agent 3 */}
              <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800">
                <div className="flex items-center justify-between text-[11px] font-bold uppercase text-slate-400">
                  <span>Agent 3 • Fundamental</span>
                  <span className="text-indigo-300">
                    {analysisResult.agent_snapshots?.fundamental?.available
                      ? `Score ${analysisResult.agent_snapshots.fundamental.score}/100`
                      : 'Unavailable'}
                  </span>
                </div>
                <div className="text-sm font-bold text-white mt-1">
                  {analysisResult.cross_agent_conflicts?.agent_stances?.fundamental?.stance || 'N/A'}
                </div>
                <div className="text-[11px] text-slate-400 mt-1">
                  Rev YoY: {analysisResult.agent_snapshots?.fundamental?.revenue_growth_yoy ?? 'N/A'}% • Earn YoY:{' '}
                  {analysisResult.agent_snapshots?.fundamental?.earnings_growth_yoy ?? 'N/A'}%
                </div>
              </div>

              {/* Agent 4 */}
              <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800">
                <div className="flex items-center justify-between text-[11px] font-bold uppercase text-slate-400">
                  <span>Agent 4 • Technical</span>
                  <span className="text-cyan-300">
                    {analysisResult.agent_snapshots?.technical?.available
                      ? `Score ${analysisResult.agent_snapshots.technical.score}/100`
                      : 'Unavailable'}
                  </span>
                </div>
                <div className="text-sm font-bold text-white mt-1">
                  {analysisResult.agent_snapshots?.technical?.signal || 'Unavailable'}
                </div>
                <div className="text-[11px] text-slate-400 mt-1">
                  Regime: {analysisResult.agent_snapshots?.technical?.trend_regime || 'N/A'} • Return:{' '}
                  {analysisResult.agent_snapshots?.technical?.period_return_pct ?? 'N/A'}%
                </div>
              </div>

              {/* Agent 5 */}
              <div className="p-3.5 rounded-2xl bg-slate-950/60 border border-slate-800">
                <div className="flex items-center justify-between text-[11px] font-bold uppercase text-slate-400">
                  <span>Agent 5 • News Sentiment</span>
                  <span className="text-teal-300">
                    {analysisResult.agent_snapshots?.news_sentiment?.available
                      ? `Score ${analysisResult.agent_snapshots.news_sentiment.score}`
                      : 'Sparse / None'}
                  </span>
                </div>
                <div className="text-sm font-bold text-white mt-1">
                  {analysisResult.agent_snapshots?.news_sentiment?.sentiment || 'Unavailable'}
                </div>
                <div className="text-[11px] text-slate-400 mt-1">
                  Articles: {analysisResult.agent_snapshots?.news_sentiment?.article_count ?? 0} • Official Releases:{' '}
                  {analysisResult.agent_snapshots?.news_sentiment?.official_count ?? 0}
                </div>
              </div>
            </div>

            {/* Sub-Tabs */}
            <div className="mt-6 flex flex-wrap gap-2">
              {[
                { id: 'overview', label: 'Executive Synthesis', icon: ShieldCheck },
                { id: 'volatility', label: 'Volatility & Max Drawdown', icon: Activity },
                { id: 'risks', label: 'Financial & Sector Risks', icon: AlertTriangle },
                {
                  id: 'conflicts-gaps',
                  label: `Conflicts & Missing Data (${
                    (analysisResult.cross_agent_conflicts?.conflict_count || 0) +
                    (analysisResult.missing_outdated_audit?.total_issues || 0)
                  })`,
                  icon: GitCompare,
                },
                { id: 'scenarios', label: 'Alternative Scenarios & Limitations', icon: Compass },
              ].map((t) => {
                const Icon = t.icon;
                const active = activeSubTab === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setActiveSubTab(t.id)}
                    className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-2 transition ${
                      active
                        ? 'bg-rose-600 text-white shadow-lg shadow-rose-600/25'
                        : 'bg-slate-950/70 text-slate-400 hover:text-white border border-slate-800'
                    }`}
                  >
                    <Icon size={14} /> {t.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* SUB-TAB 1: EXECUTIVE SYNTHESIS */}
          {activeSubTab === 'overview' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 bg-slate-900/90 border border-slate-800 rounded-3xl p-6">
                <h4 className="text-sm font-bold uppercase tracking-wider text-rose-300 mb-4">
                  Cross-Agent Risk & Reliability Dossier
                </h4>
                {renderMarkdownBlock(analysisResult.executive_summary)}
                <div className="mt-4 p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/35 text-xs text-amber-200 flex items-start gap-2">
                  <AlertTriangle size={15} className="shrink-0 text-amber-400 mt-0.5" />
                  <span>{analysisResult.disclaimer}</span>
                </div>
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <h4 className="text-sm font-bold uppercase tracking-wider text-slate-300">Key Telemetry Highlights</h4>
                {/* Worst-Case Historical Loss Spotlight */}
                <div className="p-4 rounded-2xl bg-gradient-to-br from-rose-950/60 to-slate-950 border border-rose-500/40 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-extrabold uppercase tracking-wider text-rose-300">
                      Max Drawdown (Worst Historical Loss)
                    </span>
                    <span className="text-xs font-black text-rose-400">
                      {analysisResult.volatility_drawdown?.max_drawdown_pct ?? 'N/A'}%
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-300 leading-relaxed">
                    {analysisResult.volatility_drawdown?.max_loss_explanation || 'Maximum peak-to-trough drawdown across the period.'}
                  </p>
                  {analysisResult.volatility_drawdown?.recovery_needed_pct != null && (
                    <div className="text-[11px] font-semibold text-amber-300 pt-1 border-t border-rose-500/20">
                      Gain required from trough to break even: +{analysisResult.volatility_drawdown.recovery_needed_pct}%
                    </div>
                  )}
                </div>

                <div className="space-y-3 text-xs">
                  <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex justify-between">
                    <span className="text-slate-400">20d Annualized Volatility</span>
                    <span className="font-bold text-white">
                      {analysisResult.volatility_drawdown?.annualized_volatility_20d_pct ?? 'N/A'}%
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex justify-between">
                    <span className="text-slate-400">Empirical 95% Daily VaR</span>
                    <span className="font-bold text-amber-300">
                      {analysisResult.volatility_drawdown?.var_95_daily_pct ?? 'N/A'}%
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex justify-between">
                    <span className="text-slate-400">Cross-Agent Agreement</span>
                    <span className="font-bold text-indigo-300">
                      {analysisResult.cross_agent_conflicts?.agreement_score ?? 'N/A'}/100
                    </span>
                  </div>
                  <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex justify-between">
                    <span className="text-slate-400">Data Gap Flags</span>
                    <span className="font-bold text-slate-200">
                      {analysisResult.missing_outdated_audit?.total_issues ?? 0} flagged
                    </span>
                  </div>
                </div>

                {/* Counter-Trend Alternative Scenario Preview */}
                {(() => {
                  const altSc =
                    (analysisResult.alternative_scenarios || []).find((s) => s.is_counter_trend_alternate) ||
                    (analysisResult.alternative_scenarios || [])[0];
                  if (!altSc) return null;
                  return (
                    <div className="p-4 rounded-2xl bg-gradient-to-br from-amber-950/50 to-slate-950 border border-amber-500/40 space-y-2">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[10px] font-extrabold uppercase tracking-wider text-amber-300">
                          {altSc.scenario_role || 'Alternative Scenario'}
                        </span>
                        <span className="text-[10px] font-bold text-slate-400">{altSc.observed_trend || ''} Trend</span>
                      </div>
                      <div className="text-xs font-extrabold text-white">{altSc.scenario}</div>
                      <div className="text-xs font-mono text-rose-300">{altSc.estimated_return_range}</div>
                      <button
                        onClick={() => setActiveSubTab('scenarios')}
                        className="mt-1 w-full py-2 px-3 rounded-xl bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/35 text-[11px] font-bold text-amber-200 transition flex items-center justify-center gap-1"
                      >
                        View All Alternative Scenarios & Limitations <ChevronRight size={13} />
                      </button>
                    </div>
                  );
                })()}
              </div>
            </div>
          )}

          {/* SUB-TAB 2: VOLATILITY & MAX DRAWDOWN */}
          {activeSubTab === 'volatility' && (
            <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-6">
              {/* Dedicated Maximum Drawdown / Worst-Case Loss Spotlight */}
              <div className="p-5 rounded-2xl bg-gradient-to-r from-rose-950/70 via-slate-950 to-slate-950 border border-rose-500/40">
                <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                  <div>
                    <div className="flex items-center gap-2">
                      <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase tracking-wider bg-rose-500/20 text-rose-300 border border-rose-500/40">
                        Worst-Case Historical Capital Loss
                      </span>
                      <span className="text-xs font-semibold text-amber-300">
                        {analysisResult.volatility_drawdown?.drawdown_severity}
                      </span>
                    </div>
                    <h4 className="text-lg font-extrabold text-white mt-2">
                      Maximum Drawdown: {analysisResult.volatility_drawdown?.max_drawdown_pct ?? 'N/A'}%
                      {analysisResult.volatility_drawdown?.benchmark_max_loss_amount != null && (
                        <span className="text-rose-400 ml-2 text-base font-bold">
                          ({analysisResult.currency === 'INR' ? '₹' : '$'}
                          {Math.abs(analysisResult.volatility_drawdown.benchmark_max_loss_amount).toLocaleString()} loss per{' '}
                          {analysisResult.currency === 'INR' ? '₹1,00,000' : '$10,000'} invested at peak)
                        </span>
                      )}
                    </h4>
                    <p className="text-xs text-slate-300 mt-1.5 leading-relaxed max-w-4xl">
                      {analysisResult.volatility_drawdown?.max_loss_explanation}
                    </p>
                  </div>
                  <div className="grid grid-cols-2 gap-3 shrink-0">
                    <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 text-center">
                      <div className="text-[10px] uppercase text-slate-500">Drop Duration</div>
                      <div className="text-sm font-black text-white mt-0.5">
                        {analysisResult.volatility_drawdown?.duration_peak_to_trough_sessions ?? 0} sessions
                      </div>
                    </div>
                    <div className="p-3 rounded-xl bg-slate-900/90 border border-slate-800 text-center">
                      <div className="text-[10px] uppercase text-slate-500">Recovery Needed</div>
                      <div className="text-sm font-black text-amber-300 mt-0.5">
                        +{analysisResult.volatility_drawdown?.recovery_needed_pct ?? 'N/A'}%
                      </div>
                    </div>
                  </div>
                </div>
              </div>
              <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
                {[
                  {
                    label: '20d Ann. Volatility',
                    val: `${analysisResult.volatility_drawdown?.annualized_volatility_20d_pct ?? 'N/A'}%`,
                    sub: analysisResult.volatility_drawdown?.volatility_regime,
                  },
                  {
                    label: 'Period Ann. Volatility',
                    val: `${analysisResult.volatility_drawdown?.period_annualized_volatility_pct ?? 'N/A'}%`,
                    sub: `${analysisResult.volatility_drawdown?.sessions_analyzed || 0} sessions`,
                  },
                  {
                    label: 'Downside Deviation',
                    val: `${analysisResult.volatility_drawdown?.downside_deviation_ann_pct ?? 'N/A'}%`,
                    sub: 'Negative-day ann. vol',
                  },
                  {
                    label: 'Daily VaR (95%)',
                    val: `${analysisResult.volatility_drawdown?.var_95_daily_pct ?? 'N/A'}%`,
                    sub: '5th percentile return',
                  },
                  {
                    label: 'Max Drawdown',
                    val: `${analysisResult.volatility_drawdown?.max_drawdown_pct ?? 'N/A'}%`,
                    sub: `${analysisResult.volatility_drawdown?.peak_date || '-'} → ${analysisResult.volatility_drawdown?.trough_date || '-'}`,
                  },
                  {
                    label: 'Current Drawdown',
                    val: `${analysisResult.volatility_drawdown?.current_drawdown_pct ?? 'N/A'}%`,
                    sub: analysisResult.volatility_drawdown?.recovery_status,
                  },
                ].map((kpi, idx) => (
                  <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800">
                    <div className="text-[10px] font-bold uppercase tracking-wider text-slate-500">{kpi.label}</div>
                    <div className="text-lg font-extrabold text-white mt-1">{kpi.val}</div>
                    <div className="text-[10px] text-slate-400 mt-1 truncate">{kpi.sub || '-'}</div>
                  </div>
                ))}
              </div>

              {renderDrawdownChart(analysisResult.volatility_drawdown?.drawdown_series)}
            </div>
          )}

          {/* SUB-TAB 3: FINANCIAL & SECTOR RISKS */}
          {activeSubTab === 'risks' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <h4 className="text-sm font-bold uppercase tracking-wider text-rose-300 flex items-center gap-2">
                  <TrendingDown size={16} /> Company Financial & Balance-Sheet Risks
                </h4>
                {(analysisResult.financial_sector_risks?.financial_risks || []).map((item, idx) => (
                  <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-white">{item.category}</span>
                      <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${severityBadge(item.severity)}`}>
                        {item.severity}
                      </span>
                    </div>
                    <div className="text-xs font-mono text-amber-300">{item.metric}</div>
                    <p className="text-xs text-slate-300 leading-relaxed">{item.detail}</p>
                  </div>
                ))}
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <h4 className="text-sm font-bold uppercase tracking-wider text-amber-300 flex items-center gap-2">
                  <Layers size={16} /> Sector Risks ({analysisResult.financial_sector_risks?.sector})
                </h4>
                {(analysisResult.financial_sector_risks?.sector_risks || []).map((item, idx) => (
                  <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-bold text-white">{item.title}</span>
                      <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${severityBadge(item.severity)}`}>
                        {item.severity}
                      </span>
                    </div>
                    <p className="text-xs text-slate-300 leading-relaxed">{item.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* SUB-TAB 4: CROSS-AGENT CONFLICTS & MISSING/OUTDATED DATA AUDIT */}
          {activeSubTab === 'conflicts-gaps' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Conflicts */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold uppercase tracking-wider text-rose-300 flex items-center gap-2">
                    <GitCompare size={16} /> Conflicting Findings Across Agents
                  </h4>
                  <span className="text-xs font-bold text-slate-300">
                    {analysisResult.cross_agent_conflicts?.alignment_status}
                  </span>
                </div>
                {(analysisResult.cross_agent_conflicts?.conflicts || []).length === 0 ? (
                  <div className="p-5 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
                    <CheckCircle size={16} /> No material directional disagreements detected across Fundamental, Technical, and News agents.
                  </div>
                ) : (
                  analysisResult.cross_agent_conflicts.conflicts.map((conf, idx) => (
                    <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-bold uppercase text-indigo-300">{conf.pair}</span>
                        <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${severityBadge(conf.severity)}`}>
                          {conf.severity} Conflict
                        </span>
                      </div>
                      <div className="text-sm font-bold text-white">{conf.headline}</div>
                      <p className="text-xs text-slate-300 leading-relaxed">{conf.explanation}</p>
                    </div>
                  ))
                )}
              </div>

              {/* Missing / Outdated Data */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-bold uppercase tracking-wider text-amber-300 flex items-center gap-2">
                    <FileWarning size={16} /> Missing or Outdated Information Audit
                  </h4>
                  <span className="text-xs font-mono text-slate-400">
                    {analysisResult.missing_outdated_audit?.total_issues || 0} flag(s)
                  </span>
                </div>
                {(analysisResult.missing_outdated_audit?.issues || []).length === 0 ? (
                  <div className="p-5 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
                    <CheckCircle size={16} /> {analysisResult.missing_outdated_audit?.audit_summary}
                  </div>
                ) : (
                  analysisResult.missing_outdated_audit.issues.map((issue, idx) => (
                    <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-xs font-bold text-white">{issue.type}</span>
                        <span className={`px-2 py-0.5 text-[10px] font-bold rounded-full border ${severityBadge(issue.severity)}`}>
                          {issue.severity}
                        </span>
                      </div>
                      <div className="text-[11px] font-semibold text-slate-400">{issue.source}</div>
                      <p className="text-xs text-slate-300 leading-relaxed">{issue.detail}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* SUB-TAB 5: ALTERNATIVE SCENARIOS & UNCERTAINTY LIMITATIONS */}
          {activeSubTab === 'scenarios' && (
            <div className="space-y-6">
              {/* Trend-Reactive Counter-Scenario Explanation Banner */}
              {(() => {
                const observedTrend = analysisResult.alternative_scenarios?.[0]?.observed_trend || 'Mixed';
                const counterLabel =
                  observedTrend === 'Positive'
                    ? 'Observed Trend is Positive → Evaluating Counter-Trend Alternate Negative Reversal Scenario'
                    : observedTrend === 'Negative'
                    ? 'Observed Trend is Negative → Evaluating Counter-Trend Alternate Positive Recovery Scenario'
                    : 'Observed Trend is Mixed → Evaluating Dual Upside & Downside Breakout Scenarios';
                return (
                  <div className="p-4 rounded-2xl bg-slate-900/90 border border-amber-500/35 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <div className="text-[11px] font-bold uppercase tracking-wider text-amber-300">
                        Trend-Reactive Stress Analysis ({observedTrend} Regime)
                      </div>
                      <div className="text-sm font-bold text-white mt-0.5">{counterLabel}</div>
                    </div>
                    <span className="px-3 py-1 rounded-full text-xs font-bold bg-amber-500/15 text-amber-200 border border-amber-500/30 whitespace-nowrap">
                      Includes Situation-Specific Limitations
                    </span>
                  </div>
                );
              })()}

              <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
                {(analysisResult.alternative_scenarios || []).map((sc, idx) => {
                  const isBull = sc.scenario.startsWith('Bull');
                  const isBear = sc.scenario.startsWith('Bear');
                  const isCounter = Boolean(sc.is_counter_trend_alternate);
                  const borderAccent = isCounter
                    ? 'border-rose-500/70 ring-1 ring-rose-500/30'
                    : isBull
                    ? 'border-emerald-500/35'
                    : isBear
                    ? 'border-rose-500/35'
                    : 'border-amber-500/35';
                  const titleAccent = isBull ? 'text-emerald-300' : isBear ? 'text-rose-300' : 'text-amber-300';
                  return (
                    <div key={idx} className={`bg-slate-900/90 border ${borderAccent} rounded-3xl p-5 flex flex-col justify-between`}>
                      <div>
                        {sc.scenario_role && (
                          <div className="mb-2 flex items-center justify-between gap-2">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold uppercase tracking-wider border ${
                                isCounter
                                  ? 'bg-rose-500/20 text-rose-200 border-rose-500/50'
                                  : 'bg-slate-800 text-slate-300 border-slate-700'
                              }`}
                            >
                              {sc.scenario_role}
                            </span>
                          </div>
                        )}
                        <div className="flex items-center justify-between mb-2">
                          <span className={`text-sm font-extrabold ${titleAccent}`}>{sc.scenario}</span>
                          {isBull ? <TrendingUp size={16} className="text-emerald-400" /> : isBear ? <TrendingDown size={16} className="text-rose-400" /> : <Compass size={16} className="text-amber-400" />}
                        </div>
                        <div className="text-[11px] text-slate-500 mb-3">{sc.horizon}</div>
                        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 mb-4">
                          <div className="text-[10px] uppercase text-slate-500">Volatility-Scaled Return Envelope</div>
                          <div className="text-base font-black text-white mt-0.5">{sc.estimated_return_range}</div>
                          <div className="text-xs font-mono text-slate-400 mt-1">{sc.implied_price_range}</div>
                        </div>
                        <div className="text-[11px] font-bold uppercase text-slate-400 mb-1.5">Key Scenario Drivers</div>
                        <ul className="space-y-1.5 text-xs text-slate-300 mb-4 list-disc list-inside">
                          {(sc.drivers || []).map((d, dIdx) => (
                            <li key={dIdx}>{d}</li>
                          ))}
                        </ul>

                        {(sc.situation_limitations || []).length > 0 && (
                          <div className="p-3 rounded-xl bg-amber-950/30 border border-amber-500/30 mb-4">
                            <div className="text-[10px] font-bold uppercase tracking-wider text-amber-300 mb-1.5">
                              Limitations for This Situation
                            </div>
                            <ul className="space-y-1.5 text-[11px] text-slate-300 list-disc list-inside">
                              {sc.situation_limitations.map((lim, lIdx) => (
                                <li key={lIdx}>{lim}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                      </div>
                      <div className="pt-3 border-t border-slate-800 text-[11px] text-slate-400">
                        <strong className="text-slate-200">Invalidation Trigger:</strong> {sc.invalidation_trigger}
                      </div>
                    </div>
                  );
                })}
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <h4 className="text-sm font-bold uppercase tracking-wider text-slate-300 flex items-center gap-2">
                  <HelpCircle size={16} className="text-indigo-400" /> Situation-Specific Limitations & Methodological Uncertainty
                </h4>
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                  {(analysisResult.uncertainty_limitations || []).map((lim, idx) => (
                    <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800">
                      <div className="text-xs font-bold text-white mb-1">{lim.area}</div>
                      <p className="text-xs text-slate-400 leading-relaxed">{lim.detail}</p>
                    </div>
                  ))}
                </div>
                <div className="p-3.5 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs text-amber-200">
                  {analysisResult.disclaimer}
                </div>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Saved Reports History */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
            Persisted Risk & Reliability Audits ({history.length})
          </h3>
          <button
            onClick={loadHistory}
            className="text-xs text-slate-400 hover:text-white flex items-center gap-1.5"
          >
            <RefreshCw size={13} className={loadingHistory ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>

        {history.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">
            No saved Risk & Reliability audits yet. Select an exchange and company above to run your first audit.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {history.map((item) => (
              <div
                key={item.analysis_id}
                onClick={() => handleLoadReport(item.analysis_id)}
                className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 hover:border-rose-500/50 cursor-pointer transition group"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-bold text-white flex items-center gap-2">
                      <span>{item.ticker}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                        {item.market}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 truncate max-w-[200px]">{item.company_name}</div>
                  </div>
                  <button
                    onClick={(e) => handleDeleteReport(e, item.analysis_id, item.ticker)}
                    className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                    title="Delete report"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                <div className="mt-3 flex items-center justify-between text-xs">
                  <span className={`px-2 py-0.5 rounded-md font-bold border ${riskBadgeStyle(item.overall_risk_level)}`}>
                    Risk: {item.overall_risk_level} ({item.risk_score})
                  </span>
                  <span className="text-indigo-300 font-semibold">
                    Rel: {item.reliability_grade} ({item.reliability_score})
                  </span>
                </div>
                <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-500">
                  <span>{item.period}</span>
                  <span className="flex items-center gap-1 text-rose-400 group-hover:translate-x-0.5 transition">
                    Open Dossier <ChevronRight size={12} />
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
