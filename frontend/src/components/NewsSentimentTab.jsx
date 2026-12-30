import React, { useState, useEffect, useRef, useMemo } from 'react';
import api from '../api/client';
import {
  Newspaper, Search, Building2, TrendingUp, TrendingDown, Minus,
  ShieldCheck, AlertTriangle, AlertCircle, CheckCircle, Clock,
  Trash2, ChevronRight, Printer, Bookmark, RefreshCw, ExternalLink,
  Sparkles, Cpu, Layers, FileText
} from 'lucide-react';

const EXCHANGES = [
  { id: 'NSE', name: 'NSE', full: 'National Stock Exchange of India', country: 'India', flag: '🇮🇳' },
  { id: 'BSE', name: 'BSE', full: 'Bombay Stock Exchange', country: 'India', flag: '🇮🇳' },
  { id: 'NASDAQ', name: 'NASDAQ', full: 'NASDAQ Stock Market', country: 'United States', flag: '🇺🇸' },
  { id: 'NYSE', name: 'NYSE', full: 'New York Stock Exchange', country: 'United States', flag: '🇺🇸' },
];

export default function NewsSentimentTab({ onAddToWatchlist, watchlist = [] }) {
  const [selectedExchange, setSelectedExchange] = useState('NASDAQ');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCompany, setSelectedCompany] = useState({
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    country: 'United States',
  });
  const [maxArticles, setMaxArticles] = useState(20);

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
  const [modelBenchmarkInfo, setModelBenchmarkInfo] = useState(null);

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // View Sub-Tab: 'overview' | 'events' | 'articles' | 'ml-model'
  const [activeSubTab, setActiveSubTab] = useState('overview');
  const [sentimentFilter, setSentimentFilter] = useState('ALL');
  const [categoryFilter, setCategoryFilter] = useState('ALL');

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

  // Fetch company suggestions strictly scoped to selectedExchange with stale-response protection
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
      const res = await api.get('/news-sentiment/history');
      setHistory(res.data || []);
    } catch (err) {
      console.error('Failed to load news sentiment history:', err);
    } finally {
      setLoadingHistory(false);
    }
  };

  const loadModelInfo = async () => {
    try {
      const res = await api.get('/news-sentiment/model-info');
      setModelBenchmarkInfo(res.data);
    } catch (err) {
      console.error('Failed to load sentiment model benchmark info:', err);
    }
  };

  useEffect(() => {
    loadHistory();
    loadModelInfo();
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
    setSentimentFilter('ALL');
    setCategoryFilter('ALL');
    try {
      const res = await api.post('/news-sentiment/analyze', {
        ticker: selectedCompany.ticker,
        market: selectedExchange,
        company_name: selectedCompany.name,
        max_articles: Number(maxArticles),
      });
      setAnalysisResult(res.data);
      if (res.data?.model_benchmark) setModelBenchmarkInfo(res.data.model_benchmark);
      setActiveSubTab('overview');
      showToast(`News & sentiment analysis completed for ${selectedCompany.ticker}!`, 'success');
      loadHistory();
    } catch (err) {
      const msg = err.response?.data?.detail || err.message || 'Failed to analyze news and sentiment.';
      setAnalysisError(msg);
      showToast(msg, 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleLoadSavedAnalysis = async (analysisId) => {
    try {
      setAnalyzing(true);
      const res = await api.get(`/news-sentiment/${analysisId}`);
      setAnalysisResult(res.data);
      setSelectedExchange(res.data.market);
      setSelectedCompany({
        ticker: res.data.ticker,
        name: res.data.company_name,
        market: res.data.market,
        country: res.data.market === 'NSE' || res.data.market === 'BSE' ? 'India' : 'United States',
      });
      setSentimentFilter('ALL');
      setCategoryFilter('ALL');
      setActiveSubTab('overview');
      showToast(`Loaded saved news briefing for ${res.data.ticker}!`, 'success');
    } catch (err) {
      showToast('Failed to load saved news sentiment report.', 'error');
    } finally {
      setAnalyzing(false);
    }
  };

  const handleDeleteSaved = async (analysisId, e) => {
    e.stopPropagation();
    try {
      await api.delete(`/news-sentiment/${analysisId}`);
      setHistory((prev) => prev.filter((h) => h.analysis_id !== analysisId));
      if (analysisResult?.analysis_id === analysisId) {
        setAnalysisResult(null);
      }
      showToast('Saved news sentiment report deleted.', 'success');
    } catch (err) {
      showToast('Failed to delete report.', 'error');
    }
  };

  const filteredArticles = useMemo(() => {
    const arts = analysisResult?.articles || [];
    return arts.filter((a) => {
      if (sentimentFilter !== 'ALL' && a.sentiment.toUpperCase() !== sentimentFilter) return false;
      if (categoryFilter === 'UNCERTAIN' && !a.is_uncertain) return false;
      if (categoryFilter === 'OFFICIAL' && !a.is_official) return false;
      if (categoryFilter !== 'ALL' && categoryFilter !== 'UNCERTAIN' && categoryFilter !== 'OFFICIAL') {
        if (a.event_category !== categoryFilter) return false;
      }
      return true;
    });
  }, [analysisResult, sentimentFilter, categoryFilter]);

  const sentimentBadgeClass = (sent) => {
    const s = (sent || '').toLowerCase();
    if (s === 'positive') return 'bg-emerald-950 text-emerald-300 border-emerald-800';
    if (s === 'negative') return 'bg-rose-950 text-rose-300 border-rose-800';
    return 'bg-amber-950 text-amber-300 border-amber-800';
  };

  return (
    <div className="space-y-6">
      {/* 1. Header Banner */}
      <div className="flex flex-wrap items-center justify-between gap-4 p-5 bg-gradient-to-r from-slate-900 via-teal-950/40 to-slate-900 border border-slate-800 rounded-2xl shadow-xl">
        <div>
          <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-teal-400 mb-1">
            <Newspaper size={15} /> Agent 5: News & Sentiment Analysis Agent
          </div>
          <h2 className="text-xl font-bold text-white tracking-tight">
            Financial News, Official Announcements & Corporate Event Intelligence
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Retrieves permitted live financial news, summarizes Earnings, Acquisitions & Regulatory events, classifies sentiment via{' '}
            <code className="text-teal-300">best_sentiment_model.keras</code>, and detects conflicting or uncertain reports.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <span className="px-3 py-1 bg-teal-950 text-teal-300 border border-teal-800 rounded-lg text-xs font-semibold flex items-center gap-1.5">
            <Cpu size={14} className="text-teal-400" />
            Financial PhraseBank NLP
          </span>
          <span className="px-3 py-1 bg-slate-800 text-slate-300 border border-slate-700 rounded-lg text-xs font-mono">
            NSE • BSE • NASDAQ • NYSE
          </span>
        </div>
      </div>

      {/* 2. Search & Controls Panel */}
      <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-lg space-y-4">
        <div>
          <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-2 flex items-center gap-1.5">
            <Building2 size={14} className="text-teal-400" /> Select Stock Market / Exchange:
          </label>
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5">
            {EXCHANGES.map((exch) => (
              <button
                key={exch.id}
                type="button"
                onClick={() => handleSelectExchange(exch.id)}
                className={`p-3 rounded-xl border text-left flex flex-col justify-between transition ${
                  selectedExchange === exch.id
                    ? 'bg-teal-600/20 border-teal-500 text-white shadow-md ring-1 ring-teal-500/50'
                    : 'bg-slate-950/60 border-slate-800 text-slate-400 hover:text-slate-200 hover:bg-slate-800/40'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span className="text-sm font-bold flex items-center gap-1.5">
                    <span>{exch.flag}</span>
                    <span>{exch.name}</span>
                  </span>
                  <span className="text-[10px] uppercase font-mono px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-400">
                    {exch.country}
                  </span>
                </div>
                <span className="text-[11px] text-slate-400 truncate mt-1">{exch.full}</span>
              </button>
            ))}
          </div>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-12 gap-3 items-end">
          <div className="md:col-span-6 relative" ref={autocompleteRef}>
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-1.5 flex items-center gap-1.5">
              <Search size={13} className="text-teal-400" /> Search Company ({selectedExchange}):
            </label>
            <div className="relative">
              <input
                type="text"
                value={
                  searchQuery !== ''
                    ? searchQuery
                    : selectedCompany?.ticker
                    ? `${selectedCompany.name} (${selectedCompany.ticker})`
                    : ''
                }
                onChange={(e) => {
                  const val = e.target.value;
                  setSearchQuery(val);
                  setSelectedCompany(null);
                  setSuggestions([]);
                  setShowSuggestions(val.trim().length > 0);
                }}
                onFocus={() => {
                  if (searchQuery.trim().length > 0) setShowSuggestions(true);
                }}
                placeholder={`Search ${selectedExchange} (e.g. ${
                  selectedExchange === 'NSE' ? 'TCS, INFY, RELIANCE' : 'AAPL, MSFT, NVDA'
                })...`}
                className="w-full px-4 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white text-xs placeholder-slate-500 focus:outline-none focus:ring-2 focus:ring-teal-500 transition"
              />
              {loadingSuggestions && (
                <div className="absolute right-3 top-2.5 text-slate-400">
                  <RefreshCw size={15} className="animate-spin" />
                </div>
              )}
            </div>

            {showSuggestions && searchQuery.trim().length > 0 && (
              <div className="absolute left-0 right-0 top-full mt-1 bg-slate-900 border border-slate-700 rounded-xl shadow-2xl z-30 max-h-64 overflow-y-auto divide-y divide-slate-800/80">
                {loadingSuggestions ? (
                  <div className="p-4 text-center text-xs text-slate-400">
                    Searching {selectedExchange}...
                  </div>
                ) : suggestions.length > 0 ? (
                  suggestions.map((c, i) => (
                    <button
                      key={i}
                      type="button"
                      onClick={() => {
                        setSelectedCompany(c);
                        setSearchQuery('');
                        setShowSuggestions(false);
                      }}
                      className="w-full px-4 py-2.5 text-left hover:bg-teal-950/40 flex items-center justify-between text-xs transition"
                    >
                      <div className="flex flex-col">
                        <span className="font-bold text-white">{c.name}</span>
                        <span className="text-[11px] text-slate-400 font-mono">{c.ticker}</span>
                      </div>
                      <div className="flex items-center gap-1.5 text-[10px]">
                        <span className="px-2 py-0.5 bg-slate-800 text-teal-300 rounded border border-slate-700 font-semibold font-mono">
                          {c.market}
                        </span>
                        <span className="text-slate-400 font-medium">{c.country}</span>
                      </div>
                    </button>
                  ))
                ) : (
                  <div className="p-4 text-center text-xs text-slate-400">No matching companies found.</div>
                )}
              </div>
            )}
          </div>

          <div className="md:col-span-3">
            <label className="block text-xs font-semibold text-slate-300 uppercase tracking-wide mb-1.5">
              Article Depth
            </label>
            <select
              value={maxArticles}
              onChange={(e) => setMaxArticles(Number(e.target.value))}
              className="w-full px-3 py-2.5 bg-slate-950 border border-slate-700 rounded-xl text-white text-xs focus:outline-none focus:ring-2 focus:ring-teal-500"
            >
              <option value={10}>Up to 10 Articles</option>
              <option value={20}>Up to 20 Articles</option>
              <option value={30}>Up to 30 Articles</option>
            </select>
          </div>

          <div className="md:col-span-3">
            <button
              type="button"
              onClick={handleRunAnalysis}
              disabled={analyzing}
              className="w-full py-2.5 bg-teal-600 hover:bg-teal-500 text-white text-xs font-bold rounded-xl flex items-center justify-center gap-2 shadow-lg transition disabled:opacity-50"
            >
              {analyzing ? (
                <>
                  <RefreshCw size={14} className="animate-spin" />
                  <span>Analyzing News...</span>
                </>
              ) : (
                <>
                  <Newspaper size={14} />
                  <span>Analyze News & Sentiment</span>
                </>
              )}
            </button>
          </div>
        </div>
      </div>

      {/* Error Banner */}
      {analysisError && (
        <div className="p-4 bg-rose-950/60 border border-rose-800 rounded-xl text-xs text-rose-300 flex items-center gap-2">
          <AlertCircle size={16} className="shrink-0 text-rose-400" />
          <span>{analysisError}</span>
        </div>
      )}

      {/* 3. Analysis Results Dashboard */}
      {analysisResult && (
        <div className="space-y-4">
          {/* Header & Sentiment Scorecard */}
          <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-xl flex flex-wrap items-center justify-between gap-4">
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-xl font-bold text-white">
                  {analysisResult.company_name} ({analysisResult.ticker})
                </h3>
                <span className="px-2 py-0.5 bg-teal-950 text-teal-300 border border-teal-800 rounded font-mono text-[11px] font-bold">
                  {analysisResult.market}
                </span>
                <span className="px-2 py-0.5 bg-slate-800 text-slate-300 border border-slate-700 rounded text-[11px]">
                  {analysisResult.article_count} Articles Analyzed
                </span>
              </div>
              <div className="text-xs text-slate-400 flex flex-wrap items-center gap-2 mt-1.5">
                <span>
                  Permitted Sources: <strong className="text-slate-200">{analysisResult.data_sources}</strong>
                </span>
                <span>•</span>
                <span>
                  Retrieved: <strong className="text-slate-200">{analysisResult.retrieved_at_local}</strong>
                </span>
              </div>
            </div>

            {/* Sentiment Scorecard */}
            <div className="flex items-center gap-3 bg-slate-950/80 p-3 rounded-xl border border-slate-800">
              <div className="text-center">
                <span className="text-[10px] uppercase font-bold text-slate-400 block tracking-wider">
                  Net Sentiment
                </span>
                <div className="text-2xl font-black text-teal-400 font-mono">
                  {analysisResult.sentiment_score >= 0 ? '+' : ''}
                  {analysisResult.sentiment_score}
                  <span className="text-xs font-normal text-slate-500">/100</span>
                </div>
              </div>
              <div className="border-l border-slate-800 pl-3 space-y-1">
                <span
                  className={`inline-block px-2.5 py-0.5 rounded text-xs font-bold border ${sentimentBadgeClass(
                    analysisResult.overall_sentiment
                  )}`}
                >
                  {analysisResult.overall_sentiment} Sentiment
                </span>
                {/* Visual Sentiment Proportion Bar */}
                <div className="w-36 h-2 rounded-full bg-slate-800 overflow-hidden flex">
                  <div
                    className="bg-emerald-500 h-full"
                    style={{ width: `${analysisResult.sentiment_breakdown?.positive_pct || 0}%` }}
                  />
                  <div
                    className="bg-amber-500 h-full"
                    style={{ width: `${analysisResult.sentiment_breakdown?.neutral_pct || 0}%` }}
                  />
                  <div
                    className="bg-rose-500 h-full"
                    style={{ width: `${analysisResult.sentiment_breakdown?.negative_pct || 0}%` }}
                  />
                </div>
              </div>
            </div>
          </div>

          {/* Sub-Tabs Navigation */}
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-2">
            <div className="flex flex-wrap items-center gap-1.5">
              {[
                { id: 'overview', label: 'News Briefing & Conflicts', icon: Sparkles },
                { id: 'events', label: 'Corporate Events & Announcements', icon: FileText },
                { id: 'articles', label: `Verified News Feed (${analysisResult.article_count})`, icon: Newspaper },
                { id: 'ml-model', label: 'NLP Model Benchmark', icon: Cpu },
              ].map((tab) => {
                const Icon = tab.icon;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    onClick={() => setActiveSubTab(tab.id)}
                    className={`px-3 py-1.5 text-xs font-bold rounded-lg flex items-center gap-1.5 transition ${
                      activeSubTab === tab.id
                        ? 'bg-teal-600 text-white shadow'
                        : 'text-slate-400 hover:text-white hover:bg-slate-800'
                    }`}
                  >
                    <Icon size={13} />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2">
              {onAddToWatchlist && (() => {
                const norm = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
                const alreadySaved = watchlist.some((w) => norm(w.ticker) === norm(analysisResult.ticker));
                return (
                  <button
                    type="button"
                    onClick={() =>
                      onAddToWatchlist({
                        ticker: analysisResult.ticker,
                        name: analysisResult.company_name,
                        market: analysisResult.market,
                      })
                    }
                    disabled={alreadySaved}
                    className={`px-2.5 py-1 text-xs rounded-lg font-semibold flex items-center gap-1.5 transition ${
                      alreadySaved
                        ? 'bg-slate-800 text-slate-400 border border-slate-700 cursor-not-allowed'
                        : 'bg-emerald-950 hover:bg-emerald-900 text-emerald-300 border border-emerald-800'
                    }`}
                  >
                    <Bookmark size={12} className={alreadySaved ? 'fill-slate-400' : ''} />
                    <span>{alreadySaved ? 'In Watchlist' : '+ Watchlist'}</span>
                  </button>
                );
              })()}
              <button
                type="button"
                onClick={() => window.print()}
                className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg text-xs font-medium border border-slate-700 flex items-center gap-1.5 transition"
              >
                <Printer size={12} />
                <span>Print Dossier</span>
              </button>
            </div>
          </div>

          {/* SUB-TAB 1: OVERVIEW, SENTIMENT BREAKDOWN & CONFLICTS */}
          {activeSubTab === 'overview' && (
            <div className="space-y-4">
              {/* 3-Card Sentiment KPI Grid */}
              <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div className="p-4 bg-slate-950/80 border border-emerald-900/50 rounded-xl space-y-1">
                  <span className="text-[11px] font-semibold uppercase text-emerald-400 flex items-center gap-1">
                    <TrendingUp size={13} /> Positive Coverage
                  </span>
                  <div className="text-2xl font-black text-white font-mono">
                    {analysisResult.sentiment_breakdown?.positive_count ?? 0}{' '}
                    <span className="text-xs font-normal text-emerald-400">
                      ({analysisResult.sentiment_breakdown?.positive_pct ?? 0}%)
                    </span>
                  </div>
                </div>

                <div className="p-4 bg-slate-950/80 border border-amber-900/50 rounded-xl space-y-1">
                  <span className="text-[11px] font-semibold uppercase text-amber-400 flex items-center gap-1">
                    <Minus size={13} /> Neutral Coverage
                  </span>
                  <div className="text-2xl font-black text-white font-mono">
                    {analysisResult.sentiment_breakdown?.neutral_count ?? 0}{' '}
                    <span className="text-xs font-normal text-amber-400">
                      ({analysisResult.sentiment_breakdown?.neutral_pct ?? 0}%)
                    </span>
                  </div>
                </div>

                <div className="p-4 bg-slate-950/80 border border-rose-900/50 rounded-xl space-y-1">
                  <span className="text-[11px] font-semibold uppercase text-rose-400 flex items-center gap-1">
                    <TrendingDown size={13} /> Negative Coverage
                  </span>
                  <div className="text-2xl font-black text-white font-mono">
                    {analysisResult.sentiment_breakdown?.negative_count ?? 0}{' '}
                    <span className="text-xs font-normal text-rose-400">
                      ({analysisResult.sentiment_breakdown?.negative_pct ?? 0}%)
                    </span>
                  </div>
                </div>
              </div>

              {/* Executive News Briefing */}
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                <div className="flex items-center gap-2 text-xs font-bold text-white uppercase tracking-wider pb-2 border-b border-slate-800">
                  <Sparkles size={14} className="text-teal-400" />
                  Executive News & Sentiment Briefing
                </div>
                <div className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                  {analysisResult.executive_summary}
                </div>
              </div>

              {/* Conflicting Reports & Uncertain Information Audit */}
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                  <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                    <AlertTriangle size={14} className="text-amber-400" />
                    Conflicting Reports & Uncertain Information Detection
                  </h4>
                  <span
                    className={`px-2.5 py-0.5 rounded text-xs font-bold border ${
                      analysisResult.conflicts_and_uncertainties?.has_conflicting_reports
                        ? 'bg-amber-950 text-amber-300 border-amber-800'
                        : 'bg-emerald-950 text-emerald-300 border-emerald-800'
                    }`}
                  >
                    {analysisResult.conflicts_and_uncertainties?.has_conflicting_reports
                      ? 'Conflicting Coverage Detected'
                      : 'Consistent Directional Coverage'}
                  </span>
                </div>

                <ul className="text-xs text-slate-300 list-disc list-inside space-y-1.5">
                  {(analysisResult.conflicts_and_uncertainties?.conflict_summary || []).map((msg, i) => (
                    <li key={i}>{msg}</li>
                  ))}
                </ul>

                {analysisResult.conflicts_and_uncertainties?.has_conflicting_reports && (
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                    {analysisResult.conflicts_and_uncertainties.positive_example && (
                      <div className="p-3 bg-emerald-950/30 border border-emerald-900/60 rounded-xl text-xs space-y-1">
                        <span className="font-bold text-emerald-300 uppercase text-[10px] block">
                          Bullish / Positive Report Example
                        </span>
                        <p className="text-white font-semibold">
                          {analysisResult.conflicts_and_uncertainties.positive_example.title}
                        </p>
                        <div className="text-[11px] text-slate-400 flex items-center justify-between">
                          <span>
                            {analysisResult.conflicts_and_uncertainties.positive_example.publisher} •{' '}
                            {analysisResult.conflicts_and_uncertainties.positive_example.published_at}
                          </span>
                          {analysisResult.conflicts_and_uncertainties.positive_example.url && (
                            <a
                              href={analysisResult.conflicts_and_uncertainties.positive_example.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-teal-400 hover:underline flex items-center gap-1"
                            >
                              Source <ExternalLink size={10} />
                            </a>
                          )}
                        </div>
                      </div>
                    )}

                    {analysisResult.conflicts_and_uncertainties.negative_example && (
                      <div className="p-3 bg-rose-950/30 border border-rose-900/60 rounded-xl text-xs space-y-1">
                        <span className="font-bold text-rose-300 uppercase text-[10px] block">
                          Bearish / Negative Report Example
                        </span>
                        <p className="text-white font-semibold">
                          {analysisResult.conflicts_and_uncertainties.negative_example.title}
                        </p>
                        <div className="text-[11px] text-slate-400 flex items-center justify-between">
                          <span>
                            {analysisResult.conflicts_and_uncertainties.negative_example.publisher} •{' '}
                            {analysisResult.conflicts_and_uncertainties.negative_example.published_at}
                          </span>
                          {analysisResult.conflicts_and_uncertainties.negative_example.url && (
                            <a
                              href={analysisResult.conflicts_and_uncertainties.negative_example.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-teal-400 hover:underline flex items-center gap-1"
                            >
                              Source <ExternalLink size={10} />
                            </a>
                          )}
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <div className="p-3.5 bg-slate-950/80 border border-slate-800 rounded-xl space-y-2">
                  <div className="text-xs font-semibold text-amber-300">
                    {analysisResult.conflicts_and_uncertainties?.uncertainty_notice}
                  </div>
                  {(analysisResult.conflicts_and_uncertainties?.uncertain_articles || []).length > 0 && (
                    <div className="space-y-1.5 pt-1">
                      {analysisResult.conflicts_and_uncertainties.uncertain_articles.map((u, idx) => (
                        <div
                          key={idx}
                          className="p-2.5 bg-slate-900/80 border border-slate-800 rounded-lg text-xs flex flex-wrap items-center justify-between gap-2"
                        >
                          <div className="min-w-0 flex-1">
                            <span className="text-white font-medium block">{u.title}</span>
                            <span className="text-[10px] text-amber-400 font-mono">
                              Cues: {(u.uncertainty_cues || []).join(', ')} • {u.publisher} ({u.published_at})
                            </span>
                          </div>
                          {u.url && (
                            <a
                              href={u.url}
                              target="_blank"
                              rel="noreferrer"
                              className="text-teal-400 hover:underline text-[11px] shrink-0 flex items-center gap-1"
                            >
                              Source <ExternalLink size={11} />
                            </a>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            </div>
          )}

          {/* SUB-TAB 2: CORPORATE EVENTS & OFFICIAL ANNOUNCEMENTS */}
          {activeSubTab === 'events' && (
            <div className="space-y-4">
              {/* Official Company Announcements & Filings */}
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                <div className="flex items-center justify-between pb-2 border-b border-slate-800">
                  <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                    <ShieldCheck size={14} className="text-teal-400" />
                    Official Company Announcements & Regulatory Filings (
                    {(analysisResult.official_announcements || []).length})
                  </h4>
                </div>

                {(analysisResult.official_announcements || []).length > 0 ? (
                  <div className="space-y-2">
                    {analysisResult.official_announcements.map((ann, idx) => (
                      <div
                        key={idx}
                        className="p-3 bg-slate-950/80 border border-slate-800 rounded-xl flex flex-wrap items-center justify-between gap-2 text-xs"
                      >
                        <div className="space-y-0.5 flex-1 min-w-0">
                          <div className="flex items-center gap-2 flex-wrap">
                            <span className="px-2 py-0.5 bg-teal-950 text-teal-300 border border-teal-800 rounded text-[10px] font-bold">
                              {ann.event_category}
                            </span>
                            <span className="font-bold text-white">{ann.title}</span>
                          </div>
                          <p className="text-[11px] text-slate-400">
                            {ann.publisher} • {ann.published_at_display}
                          </p>
                        </div>
                        {ann.url && (
                          <a
                            href={ann.url}
                            target="_blank"
                            rel="noreferrer"
                            className="px-2.5 py-1 bg-slate-800 hover:bg-slate-700 text-teal-300 rounded-lg text-[11px] font-semibold flex items-center gap-1 shrink-0"
                          >
                            <span>View Filing / Release</span>
                            <ExternalLink size={11} />
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-4 bg-slate-950/60 border border-slate-800 rounded-xl text-xs text-slate-400">
                    No official wire press releases or SEC filings appeared in the current retrieval window for{' '}
                    {analysisResult.ticker}. Press coverage is summarized below.
                  </div>
                )}
              </div>

              {/* Summarized Corporate Events & Investor Significance */}
              <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-3">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider pb-2 border-b border-slate-800">
                  Corporate Event Summaries & Investor Impact
                </h4>

                {(analysisResult.event_summaries || []).length > 0 ? (
                  <div className="space-y-3">
                    {analysisResult.event_summaries.map((ev, idx) => (
                      <div key={idx} className="p-4 bg-slate-950/80 border border-slate-800 rounded-xl space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-bold text-white">{ev.category}</span>
                          <div className="flex items-center gap-2 text-[11px]">
                            <span className="text-slate-400">{ev.article_count} Article(s)</span>
                            <span
                              className={`px-2 py-0.5 rounded font-bold border ${sentimentBadgeClass(
                                ev.dominant_sentiment
                              )}`}
                            >
                              {ev.dominant_sentiment}
                            </span>
                          </div>
                        </div>

                        <p className="text-xs text-slate-300 leading-relaxed">{ev.summary}</p>

                        <div className="p-2.5 bg-teal-950/30 border border-teal-900/50 rounded-lg text-xs text-teal-200/90">
                          <strong className="text-teal-300">Why It Matters to Investors: </strong>
                          {ev.investor_significance}
                        </div>

                        {(ev.sample_sources || []).length > 0 && (
                          <div className="space-y-1 pt-1">
                            {ev.sample_sources.map((src, sIdx) => (
                              <div key={sIdx} className="text-[11px] text-slate-400 flex items-center justify-between gap-2">
                                <span className="truncate">
                                  • {src.title} ({src.publisher}, {src.published_at})
                                </span>
                                {src.url && (
                                  <a
                                    href={src.url}
                                    target="_blank"
                                    rel="noreferrer"
                                    className="text-teal-400 hover:underline shrink-0 flex items-center gap-1"
                                  >
                                    Link <ExternalLink size={10} />
                                  </a>
                                )}
                              </div>
                            ))}
                          </div>
                        )}
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="p-4 text-xs text-slate-400">No corporate event clusters identified.</div>
                )}
              </div>
            </div>
          )}

          {/* SUB-TAB 3: VERIFIED NEWS FEED WITH SOURCE LINKS & DATES */}
          {activeSubTab === 'articles' && (
            <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                  {['ALL', 'POSITIVE', 'NEUTRAL', 'NEGATIVE'].map((f) => (
                    <button
                      key={f}
                      type="button"
                      onClick={() => setSentimentFilter(f)}
                      className={`px-2.5 py-1 rounded-lg font-bold border transition ${
                        sentimentFilter === f
                          ? 'bg-teal-600 text-white border-teal-500'
                          : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-white'
                      }`}
                    >
                      {f}
                    </button>
                  ))}
                </div>

                <select
                  value={categoryFilter}
                  onChange={(e) => setCategoryFilter(e.target.value)}
                  className="px-2.5 py-1 bg-slate-950 border border-slate-700 rounded-lg text-[11px] text-slate-200"
                >
                  <option value="ALL">All Event Categories</option>
                  <option value="Earnings Announcement">Earnings Announcements</option>
                  <option value="Acquisition / M&A">Acquisitions / M&A</option>
                  <option value="Regulatory / Legal">Regulatory / Legal</option>
                  <option value="Leadership & Operations">Leadership & Operations</option>
                  <option value="OFFICIAL">Official / Wire Only</option>
                  <option value="UNCERTAIN">Uncertain / Speculative Only</option>
                </select>
              </div>

              {filteredArticles.length > 0 ? (
                <div className="space-y-2.5">
                  {filteredArticles.map((art, idx) => (
                    <div
                      key={idx}
                      className="p-4 bg-slate-950/80 border border-slate-800 rounded-xl space-y-2 hover:border-slate-700 transition"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="space-y-1 flex-1 min-w-0">
                          <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                            <span
                              className={`px-2 py-0.5 rounded font-bold border ${sentimentBadgeClass(
                                art.sentiment
                              )}`}
                            >
                              {art.sentiment} ({art.confidence_pct}%)
                            </span>
                            <span className="px-2 py-0.5 bg-slate-800 text-sky-300 border border-slate-700 rounded font-semibold">
                              {art.event_category}
                            </span>
                            <span className="px-2 py-0.5 bg-slate-900 text-slate-300 border border-slate-700 rounded">
                              {art.source_type}
                            </span>
                            {art.is_uncertain && (
                              <span className="px-2 py-0.5 bg-amber-950 text-amber-300 border border-amber-800 rounded font-semibold">
                                Uncertain / Speculative
                              </span>
                            )}
                          </div>
                          <h5 className="text-sm font-bold text-white leading-snug">{art.title}</h5>
                        </div>

                        {art.url && (
                          <a
                            href={art.url}
                            target="_blank"
                            rel="noreferrer"
                            className="px-2.5 py-1 bg-teal-950 hover:bg-teal-900 text-teal-300 border border-teal-800 rounded-lg text-[11px] font-semibold flex items-center gap-1 shrink-0 transition"
                          >
                            <span>Read Source</span>
                            <ExternalLink size={11} />
                          </a>
                        )}
                      </div>

                      {art.summary && art.summary !== art.title && (
                        <p className="text-xs text-slate-400 leading-relaxed">{art.summary}</p>
                      )}

                      <div className="text-[11px] text-slate-500 flex flex-wrap items-center gap-2 font-mono">
                        <span>Publisher: {art.publisher}</span>
                        <span>•</span>
                        <span>Published: {art.published_at_display}</span>
                        <span>•</span>
                        <span>Feed: {art.source_feed}</span>
                      </div>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="p-6 text-center text-xs text-slate-400 bg-slate-950/60 rounded-xl border border-slate-800">
                  No articles match the selected filters.
                </div>
              )}
            </div>
          )}

          {/* SUB-TAB 4: TRAINED NLP SENTIMENT MODEL BENCHMARK */}
          {activeSubTab === 'ml-model' && modelBenchmarkInfo?.models_compared?.length > 0 && (
            <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-800">
                <h4 className="text-xs font-bold text-white uppercase tracking-wider flex items-center gap-1.5">
                  <Layers size={14} className="text-teal-400" />
                  Financial PhraseBank Multi-Model Sentiment Benchmark
                </h4>
                <span className="text-[11px] text-slate-400 font-mono">
                  {modelBenchmarkInfo.dataset?.total_rows?.toLocaleString()} rows •{' '}
                  {modelBenchmarkInfo.preprocessing?.normalization}
                </span>
              </div>

              <div className="overflow-x-auto rounded-lg border border-slate-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-slate-950 text-slate-400 text-[11px] uppercase border-b border-slate-800">
                    <tr>
                      <th className="py-2.5 px-3">NLP Model</th>
                      <th className="py-2.5 px-3">Framework</th>
                      <th className="py-2.5 px-3">Features</th>
                      <th className="py-2.5 px-3 text-right">Test Accuracy</th>
                      <th className="py-2.5 px-3 text-right">Macro-F1</th>
                      <th className="py-2.5 px-3 text-right">Weighted-F1</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 font-mono text-slate-300">
                    {modelBenchmarkInfo.models_compared.map((m, idx) => {
                      const isKerasBest =
                        m.model_name === modelBenchmarkInfo.selected_keras_model?.model_name;
                      return (
                        <tr
                          key={idx}
                          className={
                            isKerasBest ? 'bg-teal-950/30 border-l-4 border-teal-500 font-bold' : ''
                          }
                        >
                          <td className="py-2 px-3 text-white">
                            {m.model_name}
                            {isKerasBest && (
                              <span className="ml-2 px-1.5 py-0.5 text-[10px] bg-teal-900 text-teal-200 rounded">
                                best_sentiment_model.keras
                              </span>
                            )}
                          </td>
                          <td className="py-2 px-3 text-slate-400">{m.framework}</td>
                          <td className="py-2 px-3 text-slate-400">{m.features}</td>
                          <td className="py-2 px-3 text-right text-emerald-400 font-bold">
                            {m.accuracy_pct}%
                          </td>
                          <td className="py-2 px-3 text-right">{m.macro_f1_pct}%</td>
                          <td className="py-2 px-3 text-right">{m.weighted_f1_pct}%</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>
          )}
        </div>
      )}

      {/* 4. Persisted News & Sentiment Reports History */}
      <div className="p-5 bg-slate-900/90 border border-slate-800 rounded-2xl shadow-lg space-y-3">
        <div className="flex items-center justify-between border-b border-slate-800 pb-2">
          <div className="flex items-center gap-2">
            <Clock size={15} className="text-teal-400" />
            <h3 className="text-xs font-bold text-white uppercase tracking-wider">
              Persisted News & Sentiment Reports ({history.length})
            </h3>
          </div>
          <button
            type="button"
            onClick={loadHistory}
            disabled={loadingHistory}
            className="p-1 text-slate-400 hover:text-white rounded"
            title="Refresh history"
          >
            <RefreshCw size={13} className={loadingHistory ? 'animate-spin' : ''} />
          </button>
        </div>

        {history.length > 0 ? (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2.5">
            {history.map((h) => (
              <div
                key={h.analysis_id}
                onClick={() => handleLoadSavedAnalysis(h.analysis_id)}
                className="p-3 bg-slate-950/70 hover:bg-slate-800/60 border border-slate-800 rounded-xl cursor-pointer transition flex items-center justify-between group"
              >
                <div>
                  <div className="flex items-center gap-1.5">
                    <span className="font-bold text-white text-xs">{h.ticker}</span>
                    <span className="px-1.5 py-0.2 bg-teal-950 text-teal-300 border border-teal-900 rounded text-[10px] font-mono">
                      {h.market}
                    </span>
                    <span className="text-[10px] font-bold text-teal-400">
                      {h.overall_sentiment} ({h.article_count} articles)
                    </span>
                  </div>
                  <span className="text-[11px] text-slate-400 block truncate max-w-[200px] mt-0.5">
                    {h.company_name}
                  </span>
                  <span className="text-[10px] text-slate-500 font-mono mt-0.5 block">
                    {new Date(h.retrieved_at).toLocaleString()}
                  </span>
                </div>

                <div className="flex items-center gap-1">
                  <button
                    type="button"
                    onClick={(e) => handleDeleteSaved(h.analysis_id, e)}
                    className="p-1.5 text-slate-500 hover:text-rose-400 rounded-md transition"
                    title="Delete report"
                  >
                    <Trash2 size={13} />
                  </button>
                  <ChevronRight size={14} className="text-slate-600 group-hover:text-white transition" />
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="p-6 text-center text-xs text-slate-500">
            No news sentiment analyses saved yet. Select a stock above and click "Analyze News & Sentiment".
          </div>
        )}
      </div>

      {/* Toast Notification */}
      {toast.message && (
        <div
          className={`fixed bottom-6 right-6 z-50 px-4 py-3 rounded-xl shadow-2xl text-xs font-medium flex items-center gap-2 border transition ${
            toast.type === 'error'
              ? 'bg-rose-950 text-rose-200 border-rose-800'
              : 'bg-emerald-950 text-emerald-200 border-emerald-800'
          }`}
        >
          {toast.type === 'error' ? <AlertCircle size={16} /> : <CheckCircle size={16} />}
          <span>{toast.message}</span>
        </div>
      )}
    </div>
  );
}
