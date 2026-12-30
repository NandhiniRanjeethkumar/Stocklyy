import React, { useState, useEffect, useRef } from 'react';
import api from '../api/client';
import {
  FileText, Download, Search, Building2, CheckCircle, AlertCircle, AlertTriangle,
  Clock, Trash2, ChevronRight, Printer, Bookmark, RefreshCw, ExternalLink,
  ShieldCheck, GitCompare, Layers, Sparkles, Activity, Newspaper, ShieldAlert
} from 'lucide-react';

const EXCHANGES = [
  { id: 'NSE', name: 'NSE', full: 'National Stock Exchange of India', country: 'India', flag: '🇮🇳' },
  { id: 'BSE', name: 'BSE', full: 'Bombay Stock Exchange', country: 'India', flag: '🇮🇳' },
  { id: 'NASDAQ', name: 'NASDAQ', full: 'NASDAQ Stock Market', country: 'United States', flag: '🇺🇸' },
  { id: 'NYSE', name: 'NYSE', full: 'New York Stock Exchange', country: 'United States', flag: '🇺🇸' },
];

const PERIODS = ['3 Months', '6 Months', '1 Year', '2 Years'];

export default function UnifiedReportTab({ onAddToWatchlist, watchlist = [] }) {
  const [selectedExchange, setSelectedExchange] = useState('NASDAQ');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCompany, setSelectedCompany] = useState({
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    country: 'United States',
  });
  const [period, setPeriod] = useState('1 Year');
  const [supervisorRuns, setSupervisorRuns] = useState([]);
  const [selectedSupervisorRunId, setSelectedSupervisorRunId] = useState('');

  // Strict Prefix Autocomplete
  const [suggestions, setSuggestions] = useState([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const autocompleteRef = useRef(null);
  const debounceTimerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const latestRequestIdRef = useRef(0);

  // Report State
  const [generating, setGenerating] = useState(false);
  const [downloadingFormat, setDownloadingFormat] = useState('');
  const [report, setReport] = useState(null);
  const [reportError, setReportError] = useState('');

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Sub-Tab: 'structured' | 'provenance' | 'sources' | 'limitations' | 'markdown'
  const [activeSubTab, setActiveSubTab] = useState('structured');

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
          if (reqId === latestRequestIdRef.current) setSuggestions([]);
        }
      } finally {
        if (reqId === latestRequestIdRef.current) setLoadingSuggestions(false);
      }
    }, 150);

    return () => {
      clearTimeout(debounceTimerRef.current);
      controller.abort();
    };
  }, [searchQuery, selectedExchange]);

  const loadHistoryAndRuns = async () => {
    try {
      setLoadingHistory(true);
      const [repRes, supRes] = await Promise.all([
        api.get('/reports/history'),
        api.get('/supervisor/history'),
      ]);
      setHistory(repRes.data || []);
      setSupervisorRuns(supRes.data || []);
    } catch (err) {
      console.error('Failed to load report history:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  useEffect(() => {
    loadHistoryAndRuns();
  }, []);

  const handleSelectExchange = (exch) => {
    if (debounceTimerRef.current) clearTimeout(debounceTimerRef.current);
    if (abortControllerRef.current) abortControllerRef.current.abort();
    latestRequestIdRef.current += 1;
    setSelectedExchange(exch);
    setSearchQuery('');
    setSelectedCompany(null);
    setSelectedSupervisorRunId('');
    setSuggestions([]);
    setShowSuggestions(false);
    setLoadingSuggestions(false);
  };

  const handleGenerateReport = async () => {
    let targetTicker = selectedCompany?.ticker;
    let targetMarket = selectedExchange;
    let targetName = selectedCompany?.name;
    let targetPeriod = period;

    if (selectedSupervisorRunId) {
      const matchedRun = supervisorRuns.find((r) => r.run_id === selectedSupervisorRunId);
      if (matchedRun) {
        targetTicker = matchedRun.ticker;
        targetMarket = matchedRun.market;
        targetName = matchedRun.company_name;
        targetPeriod = matchedRun.period;
      }
    }

    if (!targetTicker) {
      setReportError(`Please select a valid company on ${selectedExchange} or choose an existing Supervisor Run.`);
      return;
    }

    setGenerating(true);
    setReportError('');
    try {
      const res = await api.post('/reports/generate', {
        ticker: targetTicker,
        market: targetMarket,
        company_name: targetName,
        period: targetPeriod,
        supervisor_run_id: selectedSupervisorRunId || undefined,
      });
      setReport(res.data);
      setActiveSubTab('structured');
      showToast(`Generated Unified Research Report for ${res.data.ticker}`);
      loadHistoryAndRuns();
    } catch (err) {
      const detail = err.response?.data?.detail || 'Failed to generate unified research report.';
      setReportError(detail);
      showToast(detail, 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleLoadReport = async (reportId) => {
    try {
      setGenerating(true);
      const res = await api.get(`/reports/${reportId}`);
      setReport(res.data);
      setActiveSubTab('structured');
      window.scrollTo({ top: 380, behavior: 'smooth' });
    } catch (err) {
      showToast('Failed to load unified report.', 'error');
    } finally {
      setGenerating(false);
    }
  };

  const handleDeleteReport = async (e, reportId, ticker) => {
    e.stopPropagation();
    try {
      await api.delete(`/reports/${reportId}`);
      setHistory((prev) => prev.filter((item) => item.report_id !== reportId));
      if (report?.report_id === reportId) setReport(null);
      showToast(`Deleted unified report for ${ticker}`);
    } catch (err) {
      showToast('Failed to delete report.', 'error');
    }
  };

  const handleDownloadFile = async (format) => {
    if (!report?.report_id) return;
    setDownloadingFormat(format);
    try {
      const endpoint =
        format === 'pdf'
          ? `/reports/${report.report_id}/download/pdf`
          : `/reports/${report.report_id}/download/markdown`;
      const res = await api.get(endpoint, { responseType: 'blob' });
      const ext = format === 'pdf' ? 'pdf' : 'md';
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${report.ticker}_${report.market}_Research_Report.${ext}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      showToast(`Downloaded ${ext.toUpperCase()} research report.`);
    } catch (err) {
      showToast(`Failed to download ${format.toUpperCase()} report.`, 'error');
    } finally {
      setDownloadingFormat('');
    }
  };

  const handleWatchlistClick = async () => {
    if (!report || !onAddToWatchlist) return;
    await onAddToWatchlist(report.ticker, report.market, report.company_name);
    showToast(`${report.ticker} added to Watchlist!`);
  };

  const normalizeWatchTicker = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
  const isAlreadyWatched = report
    ? watchlist.some(
        (w) =>
          normalizeWatchTicker(w.ticker) === normalizeWatchTicker(report.ticker) &&
          (w.market || '').toUpperCase() === (report.market || '').toUpperCase()
      )
    : false;

  const badgeTier = (tier) => {
    if (tier === 'factual') return 'px-2 py-0.5 rounded text-[10px] font-extrabold uppercase tracking-wider bg-sky-500/15 text-sky-300 border border-sky-500/40';
    if (tier === 'calculated') return 'px-2 py-0.5 rounded text-[10px] font-extrabold uppercase tracking-wider bg-emerald-500/15 text-emerald-300 border border-emerald-500/40';
    return 'px-2 py-0.5 rounded text-[10px] font-extrabold uppercase tracking-wider bg-violet-500/15 text-violet-300 border border-violet-500/40';
  };

  const fmtVal = (v, suffix = '') => (v === null || v === undefined || v === '' ? 'Unavailable' : `${v}${suffix}`);

  return (
    <div className="space-y-6">
      {toast.message && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-5 py-3.5 rounded-xl border shadow-2xl flex items-center gap-3 text-sm font-semibold ${
            toast.type === 'error'
              ? 'bg-rose-950/90 border-rose-500/40 text-rose-200'
              : 'bg-emerald-950/90 border-emerald-500/40 text-emerald-200'
          }`}
        >
          {toast.type === 'error' ? <AlertCircle size={18} /> : <CheckCircle size={18} />}
          {toast.message}
        </div>
      )}

      {/* Generator Control Card */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-6 border-b border-slate-800/80">
          <div className="flex items-start gap-4">
            <div className="p-3 bg-gradient-to-br from-emerald-500/20 to-cyan-500/20 border border-emerald-500/30 rounded-2xl text-emerald-300">
              <FileText size={28} />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-xl font-bold text-white tracking-tight">
                  Module 8: AI-Powered Research Report Studio
                </h2>
                <span className="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 rounded-full">
                  Markdown & PDF Export Ready
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1 max-w-3xl">
                Synthesizes Overview, Fundamentals, Technicals, News Sentiment, Risk & Max Drawdown, Conflicts, Verifiable Source Links/Timestamps,
                and Limitations into one unified dossier with explicit separation between Factual Data, Calculated Metrics, and AI Interpretations.
              </p>
            </div>
          </div>
        </div>

        {/* Exchange Selector */}
        <div className="mt-6">
          <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-3 block">
            1. Select Exchange & Company (or Compile from a Saved LangGraph Run)
          </label>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            {EXCHANGES.map((ex) => {
              const active = selectedExchange === ex.id && !selectedSupervisorRunId;
              return (
                <button
                  key={ex.id}
                  onClick={() => handleSelectExchange(ex.id)}
                  className={`p-3.5 rounded-2xl border text-left transition-all ${
                    active
                      ? 'bg-emerald-600/15 border-emerald-500/60 shadow-lg shadow-emerald-900/20'
                      : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-base">{ex.flag}</span>
                    <span
                      className={`text-xs font-bold px-2 py-0.5 rounded-md ${
                        active ? 'bg-emerald-500 text-white' : 'bg-slate-800 text-slate-400'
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

        {/* Controls Grid */}
        <div className="mt-5 grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-4 relative" ref={autocompleteRef}>
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              Search Stock on {selectedExchange}
            </label>
            <div className="relative">
              <Search className="absolute left-3.5 top-1/2 -translate-y-1/2 text-slate-500" size={16} />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value);
                  setSelectedSupervisorRunId('');
                  setShowSuggestions(true);
                  if (selectedCompany) setSelectedCompany(null);
                }}
                onFocus={() => setShowSuggestions(true)}
                placeholder={`Prefix search on ${selectedExchange}...`}
                className="w-full pl-10 pr-4 py-3 bg-slate-950 border border-slate-800 focus:border-emerald-500 rounded-xl text-sm text-white placeholder-slate-500 outline-none transition"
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
                        setSelectedSupervisorRunId('');
                        setSearchQuery(`${item.name} (${item.ticker})`);
                        setShowSuggestions(false);
                      }}
                      className="w-full px-4 py-2.5 text-left hover:bg-slate-800 flex items-center justify-between border-b border-slate-800/60 last:border-none"
                    >
                      <div>
                        <div className="text-sm font-semibold text-white">{item.name}</div>
                        <div className="text-[11px] text-slate-400">{item.ticker}</div>
                      </div>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-emerald-300">
                        {item.market}
                      </span>
                    </button>
                  ))
                )}
              </div>
            )}
          </div>

          <div className="lg:col-span-2">
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              Horizon
            </label>
            <select
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              disabled={Boolean(selectedSupervisorRunId)}
              className="w-full px-3 py-3 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white outline-none focus:border-emerald-500 disabled:opacity-60"
            >
              {PERIODS.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3">
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              Or Reuse Supervisor Run (Optional)
            </label>
            <select
              value={selectedSupervisorRunId}
              onChange={(e) => setSelectedSupervisorRunId(e.target.value)}
              className="w-full px-3 py-3 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white outline-none focus:border-emerald-500"
            >
              <option value="">Run Fresh Multi-Agent Orchestration</option>
              {supervisorRuns.map((sr) => (
                <option key={sr.run_id} value={sr.run_id}>
                  {sr.ticker} ({sr.market}) • {sr.period} • {sr.status}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3">
            <button
              onClick={handleGenerateReport}
              disabled={generating || (!selectedCompany && !selectedSupervisorRunId)}
              className="w-full py-3 px-4 rounded-xl font-bold text-xs uppercase tracking-wider bg-gradient-to-r from-emerald-600 to-cyan-600 hover:from-emerald-500 hover:to-cyan-500 disabled:opacity-50 text-white shadow-lg shadow-emerald-900/30 flex items-center justify-center gap-2 transition"
            >
              {generating ? (
                <>
                  <RefreshCw size={15} className="animate-spin" /> Compiling Report...
                </>
              ) : (
                <>
                  <Sparkles size={15} /> Generate Full Report
                </>
              )}
            </button>
          </div>
        </div>

        {reportError && (
          <div className="mt-4 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
            <AlertTriangle size={15} /> {reportError}
          </div>
        )}
      </div>

      {/* Rendered Unified Report */}
      {report && (
        <div className="space-y-6 animate-fade-in">
          {/* Header & Export Bar */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="text-2xl font-extrabold text-white">
                    {report.company_name} ({report.ticker})
                  </h3>
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-bold bg-slate-800 text-slate-300 border border-slate-700">
                    {report.market}
                  </span>
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-bold bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                    {report.status}
                  </span>
                </div>
                <p className="text-xs text-slate-300 mt-2">{report.executive_takeaway}</p>
                <div className="text-[11px] text-slate-500 mt-1 flex items-center gap-1.5">
                  <Clock size={12} /> Generated: {report.retrieved_at_local} ({report.period})
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  onClick={() => handleDownloadFile('markdown')}
                  disabled={downloadingFormat === 'markdown'}
                  className="px-4 py-2.5 rounded-xl text-xs font-bold flex items-center gap-1.5 bg-sky-600 hover:bg-sky-500 text-white shadow-lg shadow-sky-900/30 transition"
                >
                  <Download size={14} /> {downloadingFormat === 'markdown' ? 'Preparing...' : 'Download Markdown (.md)'}
                </button>
                <button
                  onClick={() => handleDownloadFile('pdf')}
                  disabled={downloadingFormat === 'pdf'}
                  className="px-4 py-2.5 rounded-xl text-xs font-bold flex items-center gap-1.5 bg-rose-600 hover:bg-rose-500 text-white shadow-lg shadow-rose-900/30 transition"
                >
                  <Download size={14} /> {downloadingFormat === 'pdf' ? 'Rendering PDF...' : 'Download PDF (.pdf)'}
                </button>
                <button
                  onClick={handleWatchlistClick}
                  disabled={isAlreadyWatched}
                  className={`px-3.5 py-2.5 rounded-xl text-xs font-bold flex items-center gap-1.5 border transition ${
                    isAlreadyWatched
                      ? 'bg-emerald-500/15 border-emerald-500/30 text-emerald-300 cursor-default'
                      : 'bg-slate-800 hover:bg-slate-700 border-slate-700 text-white'
                  }`}
                >
                  <Bookmark size={13} /> {isAlreadyWatched ? 'Watched' : '+ Watchlist'}
                </button>
                <button
                  onClick={() => window.print()}
                  className="px-3.5 py-2.5 rounded-xl text-xs font-bold flex items-center gap-1.5 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-200 transition"
                >
                  <Printer size={13} /> Print
                </button>
              </div>
            </div>

            {/* Evidentiary Provenance Legend */}
            <div className="mt-5 grid grid-cols-1 md:grid-cols-3 gap-3 pt-5 border-t border-slate-800/80">
              <div className="p-3 rounded-2xl bg-sky-950/30 border border-sky-500/30">
                <span className={badgeTier('factual')}>Factual Data</span>
                <p className="text-[11px] text-slate-300 mt-1.5">{report.evidence_classification?.legend?.factual_data}</p>
              </div>
              <div className="p-3 rounded-2xl bg-emerald-950/30 border border-emerald-500/30">
                <span className={badgeTier('calculated')}>Calculated Metric</span>
                <p className="text-[11px] text-slate-300 mt-1.5">{report.evidence_classification?.legend?.calculated_metrics}</p>
              </div>
              <div className="p-3 rounded-2xl bg-violet-950/30 border border-violet-500/30">
                <span className={badgeTier('ai')}>AI Interpretation</span>
                <p className="text-[11px] text-slate-300 mt-1.5">{report.evidence_classification?.legend?.ai_interpretations}</p>
              </div>
            </div>

            {/* Top Report Disclaimer Banner */}
            <div className="mt-4 p-3.5 rounded-2xl bg-amber-950/40 border border-amber-500/40 text-xs text-amber-200 flex items-start gap-2.5">
              <AlertTriangle size={15} className="shrink-0 text-amber-400 mt-0.5" />
              <span>{report.limitations_uncertainty?.disclaimer}</span>
            </div>

            {/* Sub-Tabs */}
            <div className="mt-5 flex flex-wrap gap-2">
              {[
                { id: 'structured', label: 'Full Structured Report', icon: FileText },
                { id: 'provenance', label: 'Factual vs Calculated vs AI Ledger', icon: Layers },
                { id: 'sources', label: `Sources & Timestamps (${report.sources_and_timestamps?.citation_count || 0})`, icon: ExternalLink },
                { id: 'limitations', label: 'Limitations & Uncertainty', icon: ShieldCheck },
                { id: 'markdown', label: 'Markdown Source Preview', icon: Sparkles },
              ].map((t) => {
                const Icon = t.icon;
                const active = activeSubTab === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setActiveSubTab(t.id)}
                    className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-2 transition ${
                      active
                        ? 'bg-emerald-600 text-white shadow-lg shadow-emerald-600/25'
                        : 'bg-slate-950/70 text-slate-400 hover:text-white border border-slate-800'
                    }`}
                  >
                    <Icon size={14} /> {t.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* SUB-TAB 1: STRUCTURED REPORT SECTIONS */}
          {activeSubTab === 'structured' && (
            <div className="space-y-5">
              {/* 1. Company Overview */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                    <Building2 size={16} className="text-sky-400" /> 1. Company Overview
                  </h4>
                  <span className={badgeTier('factual')}>Factual + Calculated + AI</span>
                </div>
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-xs">
                  {Object.entries(report.company_overview?.factual_data || {}).map(([k, v]) => (
                    <div key={k} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                      <div className="text-[10px] uppercase text-sky-300 font-bold">[Factual] {k.replace(/_/g, ' ')}</div>
                      <div className="font-bold text-white mt-0.5 truncate">{fmtVal(v)}</div>
                    </div>
                  ))}
                </div>
                <div className="p-3.5 rounded-xl bg-violet-950/25 border border-violet-500/30 text-xs text-slate-200">
                  <span className={`${badgeTier('ai')} mr-2`}>AI Interpretation</span>
                  {report.company_overview?.ai_interpretations}
                </div>
              </div>

              {/* 2. Fundamental Analysis */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white">2. Fundamental Analysis</h4>
                  <span className={badgeTier('calculated')}>
                    {report.fundamental_section?.available ? 'Verified Filings & Ratios' : 'Unavailable'}
                  </span>
                </div>
                {report.fundamental_section?.available ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
                      {[
                        ['Health Score', fmtVal(report.fundamental_section.calculated_metrics.health_score, '/100')],
                        ['Rev Growth YoY', fmtVal(report.fundamental_section.calculated_metrics.revenue_growth_yoy_pct, '%')],
                        ['Earn Growth YoY', fmtVal(report.fundamental_section.calculated_metrics.earnings_growth_yoy_pct, '%')],
                        ['Net Margin', fmtVal(report.fundamental_section.calculated_metrics.net_margin_pct, '%')],
                        ['ROE', fmtVal(report.fundamental_section.calculated_metrics.roe_pct, '%')],
                        ['Debt / Equity', fmtVal(report.fundamental_section.calculated_metrics.debt_to_equity, 'x')],
                        ['Current Ratio', fmtVal(report.fundamental_section.calculated_metrics.current_ratio, 'x')],
                        ['Trailing P/E', fmtVal(report.fundamental_section.calculated_metrics.pe_ratio, 'x')],
                        ['P/B Ratio', fmtVal(report.fundamental_section.calculated_metrics.pb_ratio, 'x')],
                        ['Gross Margin', fmtVal(report.fundamental_section.calculated_metrics.gross_margin_pct, '%')],
                        ['Op Margin', fmtVal(report.fundamental_section.calculated_metrics.operating_margin_pct, '%')],
                        ['Filing Period', report.fundamental_section.factual_data.reporting_period],
                      ].map(([label, val], idx) => (
                        <div key={idx} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                          <div className="text-[10px] uppercase text-emerald-300 font-bold">
                            {label === 'Filing Period' ? '[Factual]' : '[Calculated]'} {label}
                          </div>
                          <div className="font-bold text-white mt-0.5">{val}</div>
                        </div>
                      ))}
                    </div>
                    <div className="p-3.5 rounded-xl bg-violet-950/25 border border-violet-500/30 text-xs text-slate-200">
                      <span className={`${badgeTier('ai')} mr-2`}>AI Interpretation</span>
                      {report.fundamental_section.ai_interpretations}
                    </div>
                  </>
                ) : (
                  <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/30 text-xs text-amber-200">
                    {report.fundamental_section?.unavailable_reason}
                  </div>
                )}
              </div>

              {/* 3. Technical Analysis */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                    <Activity size={16} className="text-cyan-400" /> 3. Technical Analysis
                  </h4>
                  <span className={badgeTier('calculated')}>
                    {report.technical_section?.available ? `Score ${report.technical_section.calculated_metrics.technical_score}/100` : 'Unavailable'}
                  </span>
                </div>
                {report.technical_section?.available ? (
                  <>
                    <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3 text-xs">
                      {[
                        ['Latest Close', report.technical_section.factual_data.latest_close, 'factual'],
                        ['Period Return', fmtVal(report.technical_section.calculated_metrics.period_return_pct, '%'), 'calculated'],
                        ['SMA-20 / SMA-50', `${fmtVal(report.technical_section.calculated_metrics.sma_20)} / ${fmtVal(report.technical_section.calculated_metrics.sma_50)}`, 'calculated'],
                        ['RSI-14', fmtVal(report.technical_section.calculated_metrics.rsi_14), 'calculated'],
                        ['MACD', fmtVal(report.technical_section.calculated_metrics.macd), 'calculated'],
                        ['20d Volatility', fmtVal(report.technical_section.calculated_metrics.annualized_volatility_20d_pct, '%'), 'calculated'],
                      ].map(([label, val, tier], idx) => (
                        <div key={idx} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                          <div className={`text-[10px] uppercase font-bold ${tier === 'factual' ? 'text-sky-300' : 'text-emerald-300'}`}>
                            [{tier === 'factual' ? 'Factual' : 'Calculated'}] {label}
                          </div>
                          <div className="font-bold text-white mt-0.5">{val}</div>
                        </div>
                      ))}
                    </div>
                    <div className="p-3.5 rounded-xl bg-violet-950/25 border border-violet-500/30 text-xs text-slate-200">
                      <span className={`${badgeTier('ai')} mr-2`}>AI Interpretation</span>
                      {report.technical_section.ai_interpretations}
                    </div>
                  </>
                ) : (
                  <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/30 text-xs text-amber-200">
                    {report.technical_section?.unavailable_reason}
                  </div>
                )}
              </div>

              {/* 4. News & Sentiment + 5. Risk Assessment */}
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
                <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                    <Newspaper size={16} className="text-teal-400" /> 4. News & Sentiment Summary
                  </h4>
                  {report.news_sentiment_section?.available ? (
                    <>
                      <div className="grid grid-cols-2 gap-3 text-xs">
                        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                          <div className="text-[10px] uppercase text-sky-300 font-bold">[Factual] Articles Analyzed</div>
                          <div className="font-bold text-white mt-0.5">{report.news_sentiment_section.factual_data.article_count}</div>
                        </div>
                        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                          <div className="text-[10px] uppercase text-emerald-300 font-bold">[Calculated] Sentiment Score</div>
                          <div className="font-bold text-white mt-0.5">
                            {report.news_sentiment_section.calculated_metrics.sentiment_score} (Pos {report.news_sentiment_section.calculated_metrics.positive_count} / Neg {report.news_sentiment_section.calculated_metrics.negative_count})
                          </div>
                        </div>
                      </div>
                      <div className="p-3.5 rounded-xl bg-violet-950/25 border border-violet-500/30 text-xs text-slate-200">
                        <span className={`${badgeTier('ai')} mr-2`}>AI Interpretation</span>
                        {report.news_sentiment_section.ai_interpretations}
                      </div>
                    </>
                  ) : (
                    <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/30 text-xs text-amber-200">
                      {report.news_sentiment_section?.unavailable_reason}
                    </div>
                  )}
                </div>

                <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                    <ShieldAlert size={16} className="text-rose-400" /> 5. Risk Assessment & Max Drawdown
                  </h4>
                  {report.risk_assessment_section?.available ? (
                    <>
                      <div className="grid grid-cols-2 gap-3 text-xs">
                        <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800">
                          <div className="text-[10px] uppercase text-emerald-300 font-bold">[Calculated] Risk / Reliability</div>
                          <div className="font-bold text-white mt-0.5">
                            {report.risk_assessment_section.calculated_metrics.overall_risk_level} ({report.risk_assessment_section.calculated_metrics.risk_score}/100) • Grade {report.risk_assessment_section.calculated_metrics.reliability_grade}
                          </div>
                        </div>
                        <div className="p-3 rounded-xl bg-rose-950/40 border border-rose-500/40">
                          <div className="text-[10px] uppercase text-rose-300 font-bold">[Calculated] Max Drawdown Loss</div>
                          <div className="font-bold text-rose-300 mt-0.5">
                            {report.risk_assessment_section.calculated_metrics.max_drawdown_pct}% (Break-even: +{report.risk_assessment_section.calculated_metrics.recovery_needed_pct}%)
                          </div>
                        </div>
                      </div>
                      <div className="p-3.5 rounded-xl bg-violet-950/25 border border-violet-500/30 text-xs text-slate-200">
                        <span className={`${badgeTier('ai')} mr-2`}>AI Interpretation</span>
                        {report.risk_assessment_section.ai_interpretations}
                      </div>
                    </>
                  ) : (
                    <div className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/30 text-xs text-amber-200">
                      {report.risk_assessment_section?.unavailable_reason}
                    </div>
                  )}
                </div>
              </div>

              {/* 6. Conflicting Findings */}
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
                <div className="flex items-center justify-between">
                  <h4 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
                    <GitCompare size={16} className="text-amber-400" /> 6. Conflicting Findings Across Agents
                  </h4>
                  <span className={badgeTier('ai')}>
                    {report.conflicting_findings?.alignment_status} ({report.conflicting_findings?.conflict_count || 0})
                  </span>
                </div>
                {(report.conflicting_findings?.conflicts || []).length === 0 ? (
                  <div className="p-4 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">
                    No directional conflicts detected across available agent findings.
                  </div>
                ) : (
                  report.conflicting_findings.conflicts.map((c, idx) => (
                    <div key={idx} className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-1">
                      <div className="text-xs font-bold text-amber-300">{c.pair} ({c.severity}) — {c.headline}</div>
                      <p className="text-xs text-slate-300">{c.explanation}</p>
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* SUB-TAB 2: THREE-TIER EVIDENCE LEDGER */}
          {activeSubTab === 'provenance' && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
              <div className="bg-slate-900/90 border border-sky-500/30 rounded-3xl p-5 space-y-3">
                <span className={badgeTier('factual')}>Factual Data</span>
                <ul className="space-y-2 text-xs text-slate-300 list-disc list-inside">
                  {(report.evidence_classification?.factual_data || []).map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
              <div className="bg-slate-900/90 border border-emerald-500/30 rounded-3xl p-5 space-y-3">
                <span className={badgeTier('calculated')}>Calculated Metrics</span>
                <ul className="space-y-2 text-xs text-slate-300 list-disc list-inside">
                  {(report.evidence_classification?.calculated_metrics || []).map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
              <div className="bg-slate-900/90 border border-violet-500/30 rounded-3xl p-5 space-y-3">
                <span className={badgeTier('ai')}>AI Interpretations</span>
                <ul className="space-y-2 text-xs text-slate-300 list-disc list-inside">
                  {(report.evidence_classification?.ai_interpretations || []).map((item, i) => <li key={i}>{item}</li>)}
                </ul>
              </div>
            </div>
          )}

          {/* SUB-TAB 3: SUPPORTING SOURCE LINKS & TIMESTAMPS */}
          {activeSubTab === 'sources' && (
            <div className="space-y-5">
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
                <h4 className="text-sm font-bold uppercase tracking-wider text-sky-300">Per-Agent Data Sources & Retrieval Timestamps (UTC)</h4>
                <div className="space-y-2">
                  {(report.sources_and_timestamps?.agent_timestamps || []).map((row, idx) => (
                    <div key={idx} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs">
                      <div>
                        <span className="font-bold text-white">{row.agent_name}</span>
                        <span className="text-slate-400 ml-2">• {row.data_source}</span>
                      </div>
                      <div className="flex items-center gap-3 font-mono text-[11px] text-slate-400">
                        <span className="text-emerald-300">{row.status}</span>
                        <span>{row.retrieved_at_utc || 'N/A'}</span>
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
                <h4 className="text-sm font-bold uppercase tracking-wider text-teal-300">
                  Verified Financial News Links & Publication Dates ({report.sources_and_timestamps?.citation_count || 0})
                </h4>
                {(report.sources_and_timestamps?.citations || []).length === 0 ? (
                  <div className="text-xs text-slate-500">No external article links returned for this report.</div>
                ) : (
                  <div className="space-y-2.5">
                    {report.sources_and_timestamps.citations.map((c, idx) => (
                      <a
                        key={idx}
                        href={c.url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 hover:border-teal-500/40 flex items-center justify-between gap-3 transition"
                      >
                        <div className="min-w-0">
                          <div className="text-xs font-bold text-white truncate">{c.title}</div>
                          <div className="text-[11px] text-slate-400 mt-0.5">
                            {c.publisher} • {c.published_at} • {c.event_category} • Sentiment: {c.sentiment}
                          </div>
                        </div>
                        <ExternalLink size={14} className="text-teal-400 shrink-0" />
                      </a>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* SUB-TAB 4: LIMITATIONS & UNCERTAINTY */}
          {activeSubTab === 'limitations' && (
            <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
              <h4 className="text-sm font-bold uppercase tracking-wider text-amber-300">Data Limitations, Unavailable Gaps & Uncertainty</h4>
              {(report.limitations_uncertainty?.unavailable_agents || []).map((u, idx) => (
                <div key={idx} className="p-4 rounded-xl bg-amber-950/30 border border-amber-500/35 text-xs text-amber-200">
                  <strong>Unavailable — {u.agent}:</strong> {u.reason}
                </div>
              ))}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                {(report.limitations_uncertainty?.situational_and_model_limitations || []).map((lim, idx) => (
                  <div key={idx} className="p-4 rounded-xl bg-slate-950/70 border border-slate-800">
                    <div className="text-xs font-bold text-white mb-1">{lim.area}</div>
                    <p className="text-xs text-slate-400 leading-relaxed">{lim.detail}</p>
                  </div>
                ))}
              </div>
              <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-700 text-xs text-slate-300">
                {report.limitations_uncertainty?.disclaimer}
              </div>
            </div>
          )}

          {/* SUB-TAB 5: MARKDOWN SOURCE */}
          {activeSubTab === 'markdown' && (
            <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
              <div className="flex items-center justify-between">
                <h4 className="text-xs font-bold uppercase tracking-wider text-slate-300">Generated Markdown Document</h4>
                <button
                  onClick={() => handleDownloadFile('markdown')}
                  className="px-3 py-1.5 rounded-lg bg-sky-600 text-white text-xs font-bold flex items-center gap-1.5"
                >
                  <Download size={12} /> Download .md
                </button>
              </div>
              <pre className="p-4 rounded-2xl bg-slate-950 border border-slate-800 text-xs text-slate-300 overflow-x-auto max-h-[520px] whitespace-pre-wrap font-mono">
                {report.markdown_content}
              </pre>
            </div>
          )}
        </div>
      )}

      {/* Saved Reports History */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
            Persisted Unified Research Reports ({history.length})
          </h3>
          <button onClick={loadHistoryAndRuns} className="text-xs text-slate-400 hover:text-white flex items-center gap-1.5">
            <RefreshCw size={13} className={loadingHistory ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>

        {history.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">
            No unified reports generated yet. Select a company or LangGraph Supervisor run above to generate your first downloadable dossier.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {history.map((item) => (
              <div
                key={item.report_id}
                onClick={() => handleLoadReport(item.report_id)}
                className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 hover:border-emerald-500/50 cursor-pointer transition group"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-bold text-white flex items-center gap-2">
                      <span>{item.ticker}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">{item.market}</span>
                    </div>
                    <div className="text-xs text-slate-400 truncate max-w-[210px]">{item.company_name}</div>
                  </div>
                  <button
                    onClick={(e) => handleDeleteReport(e, item.report_id, item.ticker)}
                    className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                    title="Delete report"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                <p className="mt-2 text-[11px] text-slate-400 line-clamp-2">{item.executive_takeaway}</p>
                <div className="mt-3 flex items-center justify-between text-[11px] text-slate-500">
                  <span>{item.period} • {item.status}</span>
                  <span className="flex items-center gap-1 text-emerald-400 group-hover:translate-x-0.5 transition">
                    Open Report <ChevronRight size={12} />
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
