import React, { useState, useEffect, useRef } from 'react';
import api from '../api/client';
import {
  Workflow, Search, Building2, CheckCircle, AlertCircle, AlertTriangle,
  Clock, Trash2, ChevronRight, Printer, Bookmark, RefreshCw, Sparkles,
  GitBranch, ShieldCheck, GitCompare, FileText, XCircle, Layers
} from 'lucide-react';

const EXCHANGES = [
  { id: 'NSE', name: 'NSE', full: 'National Stock Exchange of India', country: 'India', flag: '🇮🇳' },
  { id: 'BSE', name: 'BSE', full: 'Bombay Stock Exchange', country: 'India', flag: '🇮🇳' },
  { id: 'NASDAQ', name: 'NASDAQ', full: 'NASDAQ Stock Market', country: 'United States', flag: '🇺🇸' },
  { id: 'NYSE', name: 'NYSE', full: 'New York Stock Exchange', country: 'United States', flag: '🇺🇸' },
];

const PERIODS = ['3 Months', '6 Months', '1 Year', '2 Years'];

const AGENT_OPTIONS = [
  { key: 'market_data', label: 'Agent 2 • Market Data' },
  { key: 'fundamental', label: 'Agent 3 • Fundamental' },
  { key: 'technical', label: 'Agent 4 • Technical' },
  { key: 'news_sentiment', label: 'Agent 5 • News & Sentiment' },
  { key: 'risk_reliability', label: 'Agent 6 • Risk & Reliability' },
];

export default function SupervisorOrchestrationTab({ onAddToWatchlist, watchlist = [] }) {
  const [selectedExchange, setSelectedExchange] = useState('NASDAQ');
  const [searchQuery, setSearchQuery] = useState('');
  const [selectedCompany, setSelectedCompany] = useState({
    ticker: 'AAPL',
    name: 'Apple Inc.',
    market: 'NASDAQ',
    country: 'United States',
  });
  const [promptText, setPromptText] = useState(
    'Perform full multi-agent research on AAPL over 1 Year including fundamentals, technicals, news sentiment, and risk.'
  );
  const [period, setPeriod] = useState('1 Year');
  const [maxRetries, setMaxRetries] = useState(2);
  const [selectedAgents, setSelectedAgents] = useState(AGENT_OPTIONS.map((a) => a.key));

  // Strict Prefix Autocomplete State
  const [suggestions, setSuggestions] = useState([]);
  const [loadingSuggestions, setLoadingSuggestions] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const autocompleteRef = useRef(null);
  const debounceTimerRef = useRef(null);
  const abortControllerRef = useRef(null);
  const latestRequestIdRef = useRef(0);

  // Run State
  const [running, setRunning] = useState(false);
  const [runResult, setRunResult] = useState(null);
  const [runError, setRunError] = useState('');

  // History State
  const [history, setHistory] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(false);

  // Sub-Tab: 'report' | 'trace' | 'validation' | 'conflicts'
  const [activeSubTab, setActiveSubTab] = useState('report');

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
      const res = await api.get('/supervisor/history');
      setHistory(res.data || []);
    } catch (err) {
      console.error('Failed to load supervisor runs:', err);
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

  const toggleAgentScope = (key) => {
    setSelectedAgents((prev) => {
      if (prev.includes(key)) {
        return prev.length > 1 ? prev.filter((k) => k !== key) : prev;
      }
      return [...prev, key];
    });
  };

  const handleLaunchOrchestration = async () => {
    const trimmedPrompt = promptText.trim();
    if (!selectedCompany?.ticker && !trimmedPrompt) {
      setRunError(`Select a listed company on ${selectedExchange} or describe a valid stock in the research prompt.`);
      return;
    }

    setRunning(true);
    setRunError('');
    try {
      const payload = {
        prompt: trimmedPrompt || undefined,
        ticker: selectedCompany?.ticker || undefined,
        market: selectedCompany?.ticker ? selectedExchange : undefined,
        company_name: selectedCompany?.name || undefined,
        period,
        max_retries: Number(maxRetries),
        requested_agents: selectedAgents,
      };
      const res = await api.post('/supervisor/orchestrate', payload);
      setRunResult(res.data);
      setActiveSubTab('report');
      showToast(`LangGraph Supervisor completed for ${res.data.ticker} (${res.data.status})`);
      loadHistory();
    } catch (err) {
      const detail = err.response?.data?.detail || 'Supervisor orchestration failed.';
      setRunError(detail);
      showToast(detail, 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleLoadRun = async (runId) => {
    try {
      setRunning(true);
      const res = await api.get(`/supervisor/${runId}`);
      setRunResult(res.data);
      setActiveSubTab('report');
      window.scrollTo({ top: 420, behavior: 'smooth' });
    } catch (err) {
      showToast('Failed to load supervisor orchestration run.', 'error');
    } finally {
      setRunning(false);
    }
  };

  const handleDeleteRun = async (e, runId, ticker) => {
    e.stopPropagation();
    try {
      await api.delete(`/supervisor/${runId}`);
      setHistory((prev) => prev.filter((item) => item.run_id !== runId));
      if (runResult?.run_id === runId) {
        setRunResult(null);
      }
      showToast(`Deleted supervisor run for ${ticker}`);
    } catch (err) {
      showToast('Failed to delete supervisor run.', 'error');
    }
  };

  const handleWatchlistClick = async () => {
    if (!runResult || !onAddToWatchlist) return;
    await onAddToWatchlist(runResult.ticker, runResult.market, runResult.company_name);
    showToast(`${runResult.ticker} added to Watchlist!`);
  };

  const normalizeWatchTicker = (t) => (t || '').trim().toUpperCase().replace(/\.(NS|BO)$/, '');
  const isAlreadyWatched = runResult
    ? watchlist.some(
        (w) =>
          normalizeWatchTicker(w.ticker) === normalizeWatchTicker(runResult.ticker) &&
          (w.market || '').toUpperCase() === (runResult.market || '').toUpperCase()
      )
    : false;

  const statusBadgeStyle = (st) => {
    if (st === 'Completed' || st === 'Passed') return 'text-emerald-300 bg-emerald-500/15 border-emerald-500/40';
    if (st === 'Partial (Degraded)' || st === 'Unavailable') return 'text-amber-300 bg-amber-500/15 border-amber-500/40';
    if (st === 'Retrying' || st === 'In Progress') return 'text-sky-300 bg-sky-500/15 border-sky-500/40';
    return 'text-rose-300 bg-rose-500/15 border-rose-500/40';
  };

  const renderMarkdownBlock = (text) => {
    if (!text) return null;
    return text.split('\n\n').map((block, idx) => {
      if (block.startsWith('## ')) {
        return (
          <h3 key={idx} className="text-lg font-extrabold text-white mt-2 mb-3">
            {block.replace('## ', '')}
          </h3>
        );
      }
      if (block.startsWith('### ')) {
        const [heading, ...rest] = block.split('\n');
        return (
          <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 mb-3">
            <h4 className="text-xs font-extrabold uppercase tracking-wider text-violet-300 mb-2">
              {heading.replace('### ', '')}
            </h4>
            {rest.map((line, lIdx) => (
              <p key={lIdx} className="text-xs text-slate-300 leading-relaxed mb-1 last:mb-0">
                {line.split(/(\*\*.*?\*\*)/g).map((part, pIdx) =>
                  part.startsWith('**') && part.endsWith('**') ? (
                    <strong key={pIdx} className="text-white font-semibold">
                      {part.slice(2, -2)}
                    </strong>
                  ) : (
                    part
                  )
                )}
              </p>
            ))}
          </div>
        );
      }
      return (
        <p key={idx} className="text-xs text-slate-300 leading-relaxed mb-3">
          {block.split(/(\*\*.*?\*\*)/g).map((part, pIdx) =>
            part.startsWith('**') && part.endsWith('**') ? (
              <strong key={pIdx} className="text-white font-semibold">
                {part.slice(2, -2)}
              </strong>
            ) : (
              part
            )
          )}
        </p>
      );
    });
  };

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

      {/* Control Panel */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-6 border-b border-slate-800/80">
          <div className="flex items-start gap-4">
            <div className="p-3 bg-gradient-to-br from-violet-500/20 to-fuchsia-500/20 border border-violet-500/30 rounded-2xl text-violet-300">
              <Workflow size={28} />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2.5">
                <h2 className="text-xl font-bold text-white tracking-tight">
                  Module 7: Supervisor Agent & Multi-Agent Orchestration
                </h2>
                <span className="px-2.5 py-0.5 text-[10px] font-bold uppercase tracking-wider bg-violet-500/15 text-violet-300 border border-violet-500/30 rounded-full">
                  Powered by LangGraph StateGraph
                </span>
              </div>
              <p className="text-xs text-slate-400 mt-1 max-w-3xl">
                Parses your research request, plans agent tasks, dispatches specialized agents in sequence, validates structured schemas,
                retries failed retrievals within configured limits, marks unrecoverable gaps Unavailable without inventing data,
                surfaces conflicts, and synthesizes the final consolidated dossier.
              </p>
            </div>
          </div>
        </div>

        {/* Natural Language Prompt */}
        <div className="mt-6">
          <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
            1. Research Request Prompt (Natural Language or Guided Below)
          </label>
          <textarea
            rows={2}
            value={promptText}
            onChange={(e) => setPromptText(e.target.value)}
            placeholder="Example: Analyze TCS on NSE over 6 Months covering fundamentals, technicals, news sentiment, and risk..."
            className="w-full px-4 py-3 bg-slate-950 border border-slate-800 focus:border-violet-500 rounded-2xl text-sm text-white placeholder-slate-500 outline-none transition"
          />
        </div>

        {/* Exchange Cards */}
        <div className="mt-5">
          <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-3 block">
            2. Select Exchange & Verified Stock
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
                      ? 'bg-violet-600/15 border-violet-500/60 shadow-lg shadow-violet-900/20'
                      : 'bg-slate-950/60 border-slate-800 hover:border-slate-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="text-base">{ex.flag}</span>
                    <span
                      className={`text-xs font-bold px-2 py-0.5 rounded-md ${
                        active ? 'bg-violet-500 text-white' : 'bg-slate-800 text-slate-400'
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

        {/* Search, Period, Retries & Trigger */}
        <div className="mt-5 grid grid-cols-1 lg:grid-cols-12 gap-4 items-end">
          <div className="lg:col-span-5 relative" ref={autocompleteRef}>
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              Company Lookup on {selectedExchange}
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
                placeholder={`Type symbol or company prefix on ${selectedExchange}...`}
                className="w-full pl-10 pr-4 py-3 bg-slate-950 border border-slate-800 focus:border-violet-500 rounded-xl text-sm text-white placeholder-slate-500 outline-none transition"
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
                        setPromptText(
                          `Perform full multi-agent research on ${item.ticker} (${item.market}) over ${period} including fundamentals, technicals, news sentiment, and risk.`
                        );
                        setShowSuggestions(false);
                      }}
                      className="w-full px-4 py-2.5 text-left hover:bg-slate-800 flex items-center justify-between border-b border-slate-800/60 last:border-none"
                    >
                      <div>
                        <div className="text-sm font-semibold text-white">{item.name}</div>
                        <div className="text-[11px] text-slate-400">{item.ticker}</div>
                      </div>
                      <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-slate-800 text-violet-300">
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
              className="w-full px-3 py-3 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white outline-none focus:border-violet-500"
            >
              {PERIODS.map((p) => (
                <option key={p} value={p}>{p}</option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2">
            <label className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mb-2 block">
              Max Retries / Agent
            </label>
            <select
              value={maxRetries}
              onChange={(e) => setMaxRetries(Number(e.target.value))}
              className="w-full px-3 py-3 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white outline-none focus:border-violet-500"
            >
              {[0, 1, 2, 3].map((r) => (
                <option key={r} value={r}>{r} {r === 1 ? 'Retry' : 'Retries'}</option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-3 flex gap-2">
            <button
              onClick={handleLaunchOrchestration}
              disabled={running}
              className="w-full py-3 px-4 rounded-xl font-bold text-xs uppercase tracking-wider bg-gradient-to-r from-violet-600 to-fuchsia-600 hover:from-violet-500 hover:to-fuchsia-500 disabled:opacity-50 text-white shadow-lg shadow-violet-900/30 flex items-center justify-center gap-2 transition"
            >
              {running ? (
                <>
                  <RefreshCw size={15} className="animate-spin" /> Orchestrating Graph...
                </>
              ) : (
                <>
                  <Workflow size={15} /> Run Supervisor
                </>
              )}
            </button>
          </div>
        </div>

        {/* Agent Scope Selector */}
        <div className="mt-4 pt-4 border-t border-slate-800/70 flex flex-wrap items-center gap-2">
          <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400 mr-2">
            Planned Agent Scope:
          </span>
          {AGENT_OPTIONS.map((ag) => {
            const active = selectedAgents.includes(ag.key);
            return (
              <button
                key={ag.key}
                onClick={() => toggleAgentScope(ag.key)}
                className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold border transition ${
                  active
                    ? 'bg-violet-500/20 border-violet-500/50 text-violet-200'
                    : 'bg-slate-950/60 border-slate-800 text-slate-500 hover:text-slate-300'
                }`}
              >
                {ag.label}
              </button>
            );
          })}
        </div>

        {runError && (
          <div className="mt-4 p-3.5 rounded-xl bg-rose-500/10 border border-rose-500/30 text-xs text-rose-300 flex items-center gap-2">
            <AlertTriangle size={15} /> {runError}
          </div>
        )}
      </div>

      {/* Main Orchestration Result */}
      {runResult && (
        <div className="space-y-6 animate-fade-in">
          {/* Header & Step Progress Cards */}
          <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
            <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h3 className="text-2xl font-extrabold text-white">
                    {runResult.company_name} ({runResult.ticker})
                  </h3>
                  <span className="px-2.5 py-0.5 rounded-md text-xs font-bold bg-slate-800 text-slate-300 border border-slate-700">
                    {runResult.market}
                  </span>
                  <span className={`px-2.5 py-0.5 rounded-md text-xs font-bold border ${statusBadgeStyle(runResult.status)}`}>
                    {runResult.status}
                  </span>
                </div>
                <div className="text-xs text-slate-400 mt-1.5">
                  <strong className="text-slate-300">Intent:</strong> {runResult.parsed_intent?.intent_type} •{' '}
                  <strong className="text-slate-300">Horizon:</strong> {runResult.period} •{' '}
                  <strong className="text-slate-300">Audited:</strong> {runResult.retrieved_at_local}
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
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

            {/* Agent Execution Progress Pipeline */}
            <div className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-3">
              {Object.entries(runResult.step_statuses || {}).map(([agentKey, st]) => {
                const valInfo = (runResult.validation_report || {})[agentKey] || {};
                const retriesUsed = (runResult.retry_counts || {})[agentKey] || 0;
                return (
                  <div key={agentKey} className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800">
                    <div className="flex items-center justify-between gap-1">
                      <span className="text-[10px] font-extrabold uppercase tracking-wider text-slate-400 truncate">
                        {agentKey.replace('_', ' ')}
                      </span>
                      <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeStyle(st)}`}>
                        {st}
                      </span>
                    </div>
                    <div className="mt-2 text-[11px] text-slate-300">
                      Retries: <strong className="text-white">{retriesUsed}/{runResult.max_retries}</strong>
                      {valInfo.duration_ms != null && (
                        <span className="text-slate-500 ml-2">({Math.round(valInfo.duration_ms)} ms)</span>
                      )}
                    </div>
                    <div className="text-[10px] text-slate-400 mt-1 line-clamp-2">{valInfo.notes || '-'}</div>
                  </div>
                );
              })}
            </div>

            {/* Sub-Tabs */}
            <div className="mt-6 flex flex-wrap gap-2">
              {[
                { id: 'report', label: 'Final Consolidated Report', icon: FileText },
                { id: 'trace', label: `LangGraph Plan & Trace (${(runResult.execution_trace || []).length})`, icon: GitBranch },
                { id: 'validation', label: 'Validation & Unavailable Gaps', icon: ShieldCheck },
                {
                  id: 'conflicts',
                  label: `Conflicting Findings (${runResult.conflicting_findings?.conflict_count || 0})`,
                  icon: GitCompare,
                },
              ].map((t) => {
                const Icon = t.icon;
                const active = activeSubTab === t.id;
                return (
                  <button
                    key={t.id}
                    onClick={() => setActiveSubTab(t.id)}
                    className={`px-4 py-2 rounded-xl text-xs font-bold flex items-center gap-2 transition ${
                      active
                        ? 'bg-violet-600 text-white shadow-lg shadow-violet-600/25'
                        : 'bg-slate-950/70 text-slate-400 hover:text-white border border-slate-800'
                    }`}
                  >
                    <Icon size={14} /> {t.label}
                  </button>
                );
              })}
            </div>
          </div>

          {/* SUB-TAB 1: FINAL REPORT */}
          {activeSubTab === 'report' && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 bg-slate-900/90 border border-slate-800 rounded-3xl p-6">
                {renderMarkdownBlock(runResult.final_report?.executive_dossier)}
                <div className="mt-4 p-3.5 rounded-xl bg-amber-950/40 border border-amber-500/40 text-xs text-amber-200 flex items-start gap-2">
                  <AlertTriangle size={15} className="shrink-0 text-amber-400 mt-0.5" />
                  <span>
                    {runResult.final_report?.disclaimer ||
                      'Disclaimer: This is not guaranteed data; it is AI-generated analysis based on past market data and historical predictions.'}
                  </span>
                </div>
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
                <h4 className="text-sm font-bold uppercase tracking-wider text-violet-300">
                  Unified Multi-Agent Scorecard
                </h4>
                <div className="space-y-2.5 text-xs">
                  {[
                    ['Agents Completed', `${runResult.final_report?.agents_completed ?? 0} / ${runResult.final_report?.agents_total ?? 0}`],
                    ['Market Sessions', runResult.final_report?.scorecard?.market_data_sessions ?? 'Unavailable'],
                    ['Fundamental Score', runResult.final_report?.scorecard?.fundamental_score != null ? `${runResult.final_report.scorecard.fundamental_score}/100` : 'Unavailable'],
                    ['Technical Signal', runResult.final_report?.scorecard?.technical_signal ?? 'Unavailable'],
                    ['News Sentiment', runResult.final_report?.scorecard?.news_sentiment ?? 'Unavailable'],
                    ['Risk Level', runResult.final_report?.scorecard?.risk_level ?? 'Unavailable'],
                    ['Reliability Grade', runResult.final_report?.scorecard?.reliability_grade ?? 'Unavailable'],
                    ['Max Drawdown Loss', runResult.final_report?.scorecard?.max_drawdown_pct != null ? `${runResult.final_report.scorecard.max_drawdown_pct}%` : 'Unavailable'],
                  ].map(([k, v], idx) => (
                    <div key={idx} className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 flex justify-between">
                      <span className="text-slate-400">{k}</span>
                      <span className="font-bold text-white">{v}</span>
                    </div>
                  ))}
                </div>

                {(runResult.final_report?.unavailable_disclosures || []).length > 0 && (
                  <div className="p-4 rounded-2xl bg-amber-950/40 border border-amber-500/35 space-y-2">
                    <div className="text-[11px] font-bold uppercase tracking-wider text-amber-300">
                      Unavailable Steps (No Data Fabricated)
                    </div>
                    {runResult.final_report.unavailable_disclosures.map((u, idx) => (
                      <div key={idx} className="text-[11px] text-slate-300">
                        <strong className="text-white">{u.agent}:</strong> {u.reason}
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* SUB-TAB 2: LANGGRAPH PLAN & EXECUTION TRACE */}
          {activeSubTab === 'trace' && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
                <h4 className="text-sm font-bold uppercase tracking-wider text-violet-300 flex items-center gap-2">
                  <Layers size={16} /> Supervisor Planned Steps
                </h4>
                {(runResult.research_plan || []).map((step) => (
                  <div key={step.step_number} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-white">
                        Step {step.step_number}: {step.agent_name}
                      </span>
                      <span className="text-[10px] font-mono text-slate-400">
                        Max Retries: {step.max_retries}
                      </span>
                    </div>
                    <p className="text-xs text-slate-400">{step.objective}</p>
                  </div>
                ))}
              </div>

              <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-3">
                <h4 className="text-sm font-bold uppercase tracking-wider text-fuchsia-300 flex items-center gap-2">
                  <GitBranch size={16} /> LangGraph State Execution Trace
                </h4>
                <div className="space-y-2.5 max-h-[520px] overflow-y-auto pr-1">
                  {(runResult.execution_trace || []).map((ev, idx) => (
                    <div key={idx} className="p-3.5 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1">
                      <div className="flex items-center justify-between gap-2">
                        <span className="text-[11px] font-bold text-violet-300">
                          #{idx + 1} • {ev.phase}
                        </span>
                        <span className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeStyle(ev.status)}`}>
                          {ev.status}
                        </span>
                      </div>
                      <p className="text-xs text-slate-300">{ev.message}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>
          )}

          {/* SUB-TAB 3: VALIDATION & UNAVAILABLE GAPS */}
          {activeSubTab === 'validation' && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 bg-slate-900/90 border border-slate-800 rounded-3xl p-6">
              {Object.entries(runResult.validation_report || {}).map(([agentKey, val]) => (
                <div key={agentKey} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="text-sm font-bold text-white uppercase">{agentKey.replace('_', ' ')}</span>
                    <span className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold border ${statusBadgeStyle(val.status)}`}>
                      {val.status} ({val.attempts} attempt{val.attempts === 1 ? '' : 's'})
                    </span>
                  </div>
                  <p className="text-xs text-slate-300">{val.notes}</p>
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {(val.checks || []).map((c, cIdx) => (
                      <span key={cIdx} className="px-2 py-0.5 rounded bg-slate-900 border border-slate-800 text-[10px] text-slate-400">
                        {c}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* SUB-TAB 4: CROSS-AGENT CONFLICTS */}
          {activeSubTab === 'conflicts' && (
            <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 space-y-4">
              <div className="flex items-center justify-between">
                <h4 className="text-sm font-bold uppercase tracking-wider text-rose-300 flex items-center gap-2">
                  <GitCompare size={16} /> Conflicting Findings Across Orchestrated Agents
                </h4>
                <span className="text-xs font-bold text-slate-300">
                  {runResult.conflicting_findings?.alignment_status}
                </span>
              </div>
              {(runResult.conflicting_findings?.conflicts || []).length === 0 ? (
                <div className="p-5 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center gap-2">
                  <CheckCircle size={16} /> No directional contradiction detected across available agent outputs.
                </div>
              ) : (
                runResult.conflicting_findings.conflicts.map((c, idx) => (
                  <div key={idx} className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="text-[11px] font-bold uppercase text-indigo-300">{c.pair}</span>
                      <span className="px-2 py-0.5 text-[10px] font-bold rounded-full border border-rose-500/40 bg-rose-500/15 text-rose-300">
                        {c.severity} Conflict
                      </span>
                    </div>
                    <div className="text-sm font-bold text-white">{c.headline}</div>
                    <p className="text-xs text-slate-300 leading-relaxed">{c.explanation}</p>
                  </div>
                ))
              )}
            </div>
          )}
        </div>
      )}

      {/* History */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-3xl p-6 shadow-2xl">
        <div className="flex items-center justify-between mb-4">
          <h3 className="text-sm font-bold uppercase tracking-wider text-slate-300">
            Persisted Supervisor Orchestration Runs ({history.length})
          </h3>
          <button onClick={loadHistory} className="text-xs text-slate-400 hover:text-white flex items-center gap-1.5">
            <RefreshCw size={13} className={loadingHistory ? 'animate-spin' : ''} /> Refresh
          </button>
        </div>

        {history.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">
            No Supervisor orchestration runs saved yet. Enter a research prompt or select a company above to run LangGraph orchestration.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
            {history.map((item) => (
              <div
                key={item.run_id}
                onClick={() => handleLoadRun(item.run_id)}
                className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 hover:border-violet-500/50 cursor-pointer transition group"
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-bold text-white flex items-center gap-2">
                      <span>{item.ticker}</span>
                      <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                        {item.market}
                      </span>
                    </div>
                    <div className="text-xs text-slate-400 truncate max-w-[210px]">{item.company_name}</div>
                  </div>
                  <button
                    onClick={(e) => handleDeleteRun(e, item.run_id, item.ticker)}
                    className="p-1.5 rounded-lg text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 transition"
                    title="Delete run"
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
                <div className="mt-3 flex items-center justify-between text-xs">
                  <span className={`px-2 py-0.5 rounded-md font-bold border ${statusBadgeStyle(item.status)}`}>
                    {item.status}
                  </span>
                  <span className="text-slate-400 text-[11px]">{item.period}</span>
                </div>
                <div className="mt-2.5 flex items-center justify-between text-[11px] text-slate-500">
                  <span>Max Retries: {item.max_retries}</span>
                  <span className="flex items-center gap-1 text-violet-400 group-hover:translate-x-0.5 transition">
                    Open Orchestration <ChevronRight size={12} />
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
