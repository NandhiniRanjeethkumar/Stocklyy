import React, { useState } from 'react';
import api from '../api/client';
import {
  Activity, Brain, Newspaper, ShieldAlert, FileText, Download, ExternalLink,
  RefreshCw, TrendingUp, AlertTriangle, CheckCircle, Clock, Sparkles, Layers,
  Trash2, ChevronRight, Bookmark, History
} from 'lucide-react';

export function DashboardOverviewHub({
  summary,
  hubData,
  loadingHub,
  onSelectStockPair,
  onNavigateTab,
  onRefreshSummary,
  watchlist = [],
  tasks = [],
}) {
  const [downloadingFmt, setDownloadingFmt] = useState('');
  const [toastMsg, setToastMsg] = useState('');

  const showQuickToast = (msg) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(''), 3500);
  };

  const handleDownloadUnified = async (reportId, ticker, market, fmt) => {
    if (!reportId) return;
    setDownloadingFmt(fmt);
    try {
      const endpoint =
        fmt === 'pdf'
          ? `/reports/${reportId}/download/pdf`
          : `/reports/${reportId}/download/markdown`;
      const res = await api.get(endpoint, { responseType: 'blob' });
      const ext = fmt === 'pdf' ? 'pdf' : 'md';
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${ticker}_${market}_Research_Report.${ext}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
      showQuickToast(`Downloaded ${ticker} ${ext.toUpperCase()} report.`);
    } catch (err) {
      showQuickToast(`Failed to download ${fmt.toUpperCase()} file.`);
    } finally {
      setDownloadingFmt('');
    }
  };

  const counts = summary?.counts || {};
  const activeHub = hubData || summary?.latest_stock_snapshot;

  const renderMiniPriceChart = (series = []) => {
    if (!series || series.length < 3) {
      return (
        <div className="h-36 flex items-center justify-center text-xs text-slate-500 border border-slate-800 rounded-xl bg-slate-950/60">
          Run Technical Analysis to display price & indicator chart.
        </div>
      );
    }
    const width = 460;
    const height = 135;
    const padL = 36;
    const padR = 10;
    const padT = 12;
    const padB = 20;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const vals = [];
    series.forEach((p) => {
      if (p.close != null) vals.push(Number(p.close));
      if (p.sma_20 != null) vals.push(Number(p.sma_20));
    });
    const minP = Math.min(...vals);
    const maxP = Math.max(...vals);
    const span = Math.max(0.01, maxP - minP);

    const xAt = (i) => padL + (i / Math.max(1, series.length - 1)) * plotW;
    const yAt = (v) => padT + ((maxP - v) / span) * plotH;

    const closePts = series
      .filter((p) => p.close != null)
      .map((p, i) => `${xAt(i).toFixed(1)},${yAt(Number(p.close)).toFixed(1)}`)
      .join(' ');
    const smaPts = series
      .map((p, i) => (p.sma_20 != null ? `${xAt(i).toFixed(1)},${yAt(Number(p.sma_20)).toFixed(1)}` : null))
      .filter(Boolean)
      .join(' ');

    return (
      <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
        <div className="flex items-center justify-between text-[10px] text-slate-400 mb-1.5">
          <span>Close Price (Cyan) vs SMA-20 (Amber)</span>
          <span className="font-mono">{series[0]?.date} → {series[series.length - 1]?.date}</span>
        </div>
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full h-32 overflow-visible">
          <line x1={padL} y1={padT} x2={width - padR} y2={padT} stroke="#1e293b" strokeDasharray="3 3" />
          <line x1={padL} y1={height - padB} x2={width - padR} y2={height - padB} stroke="#1e293b" strokeDasharray="3 3" />
          <text x={padL - 4} y={padT + 4} textAnchor="end" className="fill-slate-500 text-[9px] font-mono">
            {maxP.toFixed(0)}
          </text>
          <text x={padL - 4} y={height - padB} textAnchor="end" className="fill-slate-500 text-[9px] font-mono">
            {minP.toFixed(0)}
          </text>
          {smaPts && <polyline fill="none" stroke="#f59e0b" strokeWidth="1.5" strokeDasharray="3 2" points={smaPts} />}
          <polyline fill="none" stroke="#38bdf8" strokeWidth="2" points={closePts} />
        </svg>
      </div>
    );
  };

  return (
    <div className="space-y-6 mb-6">
      {toastMsg && (
        <div className="px-4 py-2 rounded-xl bg-emerald-950/80 border border-emerald-500/40 text-xs text-emerald-200 flex items-center gap-2">
          <CheckCircle size={14} /> {toastMsg}
        </div>
      )}

      {/* KPI Status Strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-lg">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 font-bold">
            <span>Research Task Status</span>
            <Clock size={14} className="text-blue-400" />
          </div>
          <div className="text-2xl font-black text-white mt-1">{tasks.length}</div>
          <div className="text-[11px] text-slate-400 mt-1">
            {counts.tasks_completed ?? tasks.filter((t) => t.status === 'Completed').length} Completed •{' '}
            {counts.tasks_failed ?? tasks.filter((t) => t.status === 'Failed').length} Failed
          </div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-lg">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 font-bold">
            <span>Saved Watchlist</span>
            <Bookmark size={14} className="text-emerald-400" />
          </div>
          <div className="text-2xl font-black text-white mt-1">{watchlist.length}</div>
          <div className="text-[11px] text-slate-400 mt-1">Tracked equities across exchanges</div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-lg">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 font-bold">
            <span>Unified AI Reports</span>
            <FileText size={14} className="text-cyan-400" />
          </div>
          <div className="text-2xl font-black text-white mt-1">{counts.unified_reports ?? 0}</div>
          <div className="text-[11px] text-slate-400 mt-1">PDF & Markdown export ready</div>
        </div>

        <div className="p-4 rounded-2xl bg-slate-900/90 border border-slate-800 shadow-lg">
          <div className="flex items-center justify-between text-[11px] uppercase tracking-wider text-slate-400 font-bold">
            <span>Agent Audits Saved</span>
            <Layers size={14} className="text-violet-400" />
          </div>
          <div className="text-2xl font-black text-white mt-1">
            {(counts.fundamental || 0) + (counts.technical || 0) + (counts.news_sentiment || 0) + (counts.risk_reliability || 0)}
          </div>
          <div className="text-[11px] text-slate-400 mt-1">
            Fund {counts.fundamental || 0} • Tech {counts.technical || 0} • News {counts.news_sentiment || 0} • Risk {counts.risk_reliability || 0}
          </div>
        </div>
      </div>

      {/* Consolidated Multi-Agent Stock Snapshot Hub */}
      <div className="bg-slate-900/90 border border-slate-800 rounded-2xl p-5 shadow-xl space-y-5">
        <div className="flex flex-col md:flex-row md:items-center justify-between gap-3 pb-3 border-b border-slate-800">
          <div>
            <h3 className="text-sm font-extrabold uppercase tracking-wider text-white flex items-center gap-2">
              <Sparkles size={16} className="text-blue-400" /> Consolidated Multi-Agent Stock Command Hub
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Unified view of price & indicator charts, fundamentals, verified news links, risk & drawdown, and downloadable AI reports.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {(summary?.unified_reports || []).slice(0, 4).map((ur) => (
              <button
                key={ur.report_id}
                onClick={() => onSelectStockPair(ur.ticker, ur.market)}
                className={`px-2.5 py-1 rounded-lg text-xs font-bold border transition ${
                  activeHub?.ticker === ur.ticker && activeHub?.market === ur.market
                    ? 'bg-blue-600 text-white border-blue-500'
                    : 'bg-slate-950 text-slate-300 border-slate-800 hover:border-slate-600'
                }`}
              >
                {ur.ticker} ({ur.market})
              </button>
            ))}
            <button
              onClick={onRefreshSummary}
              className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs flex items-center gap-1"
            >
              <RefreshCw size={12} className={loadingHub ? 'animate-spin' : ''} /> Sync
            </button>
          </div>
        </div>

        {!activeHub ? (
          <div className="p-6 rounded-xl bg-slate-950/60 border border-slate-800 text-center space-y-3">
            <p className="text-xs text-slate-400">
              No saved multi-agent report snapshot yet. Run any specialized agent or click below to generate your first consolidated report.
            </p>
            <button
              onClick={() => onNavigateTab('unified-report')}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition"
            >
              Open AI Research Report Studio
            </button>
          </div>
        ) : (
          <div className="space-y-5">
            {/* Active Stock Banner + Export Buttons */}
            <div className="p-4 rounded-2xl bg-slate-950/70 border border-slate-800 flex flex-col lg:flex-row lg:items-center justify-between gap-4">
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-lg font-extrabold text-white">
                    {activeHub.company_name} ({activeHub.ticker})
                  </span>
                  <span className="px-2 py-0.5 rounded bg-slate-800 text-xs font-bold text-slate-300">{activeHub.market}</span>
                  {activeHub.unified_report?.available && (
                    <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 text-[11px] font-bold">
                      Report {activeHub.unified_report.status}
                    </span>
                  )}
                </div>
                {activeHub.unified_report?.executive_takeaway && (
                  <p className="text-xs text-slate-300 mt-1">{activeHub.unified_report.executive_takeaway}</p>
                )}
              </div>

              <div className="flex flex-wrap items-center gap-2 shrink-0">
                {activeHub.unified_report?.report_id ? (
                  <>
                    <button
                      onClick={() =>
                        handleDownloadUnified(activeHub.unified_report.report_id, activeHub.ticker, activeHub.market, 'pdf')
                      }
                      disabled={downloadingFmt === 'pdf'}
                      className="px-3 py-2 rounded-xl bg-rose-600 hover:bg-rose-500 text-white text-xs font-bold flex items-center gap-1.5 transition"
                    >
                      <Download size={13} /> {downloadingFmt === 'pdf' ? 'Rendering...' : 'Export PDF'}
                    </button>
                    <button
                      onClick={() =>
                        handleDownloadUnified(activeHub.unified_report.report_id, activeHub.ticker, activeHub.market, 'markdown')
                      }
                      disabled={downloadingFmt === 'markdown'}
                      className="px-3 py-2 rounded-xl bg-sky-600 hover:bg-sky-500 text-white text-xs font-bold flex items-center gap-1.5 transition"
                    >
                      <Download size={13} /> {downloadingFmt === 'markdown' ? 'Saving...' : 'Export .MD'}
                    </button>
                  </>
                ) : (
                  <button
                    onClick={() => onNavigateTab('unified-report')}
                    className="px-3 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-bold transition"
                  >
                    Generate Consolidated Report
                  </button>
                )}
              </div>
            </div>

            {/* 4-Panel Grid: Technical Chart + Fundamental + News Links + Risk */}
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
              {/* 1. Stock Price & Indicator Chart */}
              <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-extrabold uppercase tracking-wider text-sky-300 flex items-center gap-1.5">
                    <Activity size={14} /> Price & Indicator Chart
                  </span>
                  <button onClick={() => onNavigateTab('technical')} className="text-[11px] text-sky-400 hover:underline">
                    Full Technical Chart →
                  </button>
                </div>
                {activeHub.technical?.available ? (
                  <>
                    {renderMiniPriceChart(activeHub.technical.chart_series)}
                    <div className="grid grid-cols-3 gap-2 text-xs">
                      <div className="p-2 rounded-lg bg-slate-900 border border-slate-800">
                        <div className="text-[10px] text-slate-500">Signal ({activeHub.technical.technical_score}/100)</div>
                        <div className="font-bold text-white truncate">{activeHub.technical.overall_signal}</div>
                      </div>
                      <div className="p-2 rounded-lg bg-slate-900 border border-slate-800">
                        <div className="text-[10px] text-slate-500">RSI (14)</div>
                        <div className="font-bold text-white">{activeHub.technical.indicators_snapshot?.rsi_14 ?? 'N/A'}</div>
                      </div>
                      <div className="p-2 rounded-lg bg-slate-900 border border-slate-800">
                        <div className="text-[10px] text-slate-500">Period Return</div>
                        <div className="font-bold text-white">{activeHub.technical.trend_summary?.period_return_pct ?? 'N/A'}%</div>
                      </div>
                    </div>
                  </>
                ) : (
                  <div className="text-xs text-slate-500 py-8 text-center">No technical analysis run saved for {activeHub.ticker}.</div>
                )}
              </div>

              {/* 2. Fundamental Analysis Dashboard */}
              <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-extrabold uppercase tracking-wider text-indigo-300 flex items-center gap-1.5">
                    <Brain size={14} /> Fundamental Dashboard
                  </span>
                  <button onClick={() => onNavigateTab('fundamental')} className="text-[11px] text-indigo-400 hover:underline">
                    Full Fundamentals →
                  </button>
                </div>
                {activeHub.fundamental?.available ? (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5 text-xs">
                    {[
                      ['Health Score', `${activeHub.fundamental.overall_score}/100`],
                      ['Verdict', activeHub.fundamental.overall_verdict],
                      ['Rev YoY', `${activeHub.fundamental.metrics?.revenue_earnings?.revenue_growth_yoy ?? 'N/A'}%`],
                      ['Net Margin', `${activeHub.fundamental.metrics?.profitability?.net_margin_pct ?? 'N/A'}%`],
                      ['ROE', `${activeHub.fundamental.metrics?.profitability?.roe_pct ?? 'N/A'}%`],
                      ['P/E Ratio', `${activeHub.fundamental.metrics?.valuation?.pe_ratio ?? 'N/A'}x`],
                    ].map(([k, v], i) => (
                      <div key={i} className="p-2.5 rounded-xl bg-slate-900 border border-slate-800">
                        <div className="text-[10px] uppercase text-slate-500">{k}</div>
                        <div className="font-bold text-white mt-0.5 truncate">{v ?? 'N/A'}</div>
                      </div>
                    ))}
                  </div>
                ) : (
                  <div className="text-xs text-slate-500 py-8 text-center">No fundamental analysis run saved for {activeHub.ticker}.</div>
                )}
              </div>

              {/* 3. News Summary & Source Links */}
              <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-extrabold uppercase tracking-wider text-teal-300 flex items-center gap-1.5">
                    <Newspaper size={14} /> News Summary & Source Links
                  </span>
                  <button onClick={() => onNavigateTab('news-sentiment')} className="text-[11px] text-teal-400 hover:underline">
                    Full News Feed →
                  </button>
                </div>
                {activeHub.news_sentiment?.available ? (
                  <>
                    <div className="flex items-center justify-between text-xs p-2.5 rounded-xl bg-slate-900 border border-slate-800">
                      <span className="text-slate-300">
                        Sentiment: <strong className="text-white">{activeHub.news_sentiment.overall_sentiment}</strong> ({activeHub.news_sentiment.sentiment_score})
                      </span>
                      <span className="text-slate-400">{activeHub.news_sentiment.article_count} articles</span>
                    </div>
                    <div className="space-y-1.5 max-h-36 overflow-y-auto pr-1">
                      {(activeHub.news_sentiment.articles || []).slice(0, 4).map((art, idx) => (
                        <a
                          key={idx}
                          href={art.url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="p-2 rounded-lg bg-slate-900/80 hover:bg-slate-800 border border-slate-800 flex items-center justify-between gap-2 text-xs transition"
                        >
                          <div className="min-w-0">
                            <div className="text-slate-200 font-medium truncate">{art.title}</div>
                            <div className="text-[10px] text-slate-500">{art.publisher} • {art.published_at}</div>
                          </div>
                          <ExternalLink size={12} className="text-teal-400 shrink-0" />
                        </a>
                      ))}
                    </div>
                  </>
                ) : (
                  <div className="text-xs text-slate-500 py-8 text-center">No news sentiment analysis saved for {activeHub.ticker}.</div>
                )}
              </div>

              {/* 4. Risk Analysis Section */}
              <div className="p-4 rounded-2xl bg-slate-950/60 border border-slate-800 space-y-3">
                <div className="flex items-center justify-between">
                  <span className="text-xs font-extrabold uppercase tracking-wider text-rose-300 flex items-center gap-1.5">
                    <ShieldAlert size={14} /> Risk & Max Drawdown Audit
                  </span>
                  <button onClick={() => onNavigateTab('risk-reliability')} className="text-[11px] text-rose-400 hover:underline">
                    Full Risk & Scenarios →
                  </button>
                </div>
                {activeHub.risk_reliability?.available ? (
                  <div className="grid grid-cols-2 gap-2.5 text-xs">
                    <div className="p-2.5 rounded-xl bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-500">Risk Level</div>
                      <div className="font-bold text-white mt-0.5">
                        {activeHub.risk_reliability.overall_risk_level} ({activeHub.risk_reliability.risk_score}/100)
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-500">Reliability Grade</div>
                      <div className="font-bold text-indigo-300 mt-0.5">
                        Grade {activeHub.risk_reliability.reliability_grade} ({activeHub.risk_reliability.reliability_score}/100)
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-rose-950/40 border border-rose-500/40">
                      <div className="text-[10px] uppercase text-rose-300">Max Drawdown (Loss)</div>
                      <div className="font-bold text-rose-300 mt-0.5">
                        {activeHub.risk_reliability.volatility_drawdown?.max_drawdown_pct ?? 'N/A'}%
                      </div>
                    </div>
                    <div className="p-2.5 rounded-xl bg-slate-900 border border-slate-800">
                      <div className="text-[10px] uppercase text-slate-500">Cross-Agent Conflicts</div>
                      <div className="font-bold text-amber-300 mt-0.5">
                        {activeHub.risk_reliability.cross_agent_conflicts?.conflict_count ?? 0} flagged
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="text-xs text-slate-500 py-8 text-center">No risk analysis run saved for {activeHub.ticker}.</div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

export function UnifiedResearchHistoryArchive({ summary, onNavigateTab, onRefreshSummary, onSelectStockPair }) {
  const [filterCat, setFilterCat] = useState('unified');
  const [downloadingId, setDownloadingId] = useState('');

  const handleExport = async (reportId, ticker, market, fmt) => {
    setDownloadingId(`${reportId}-${fmt}`);
    try {
      const endpoint = fmt === 'pdf' ? `/reports/${reportId}/download/pdf` : `/reports/${reportId}/download/markdown`;
      const res = await api.get(endpoint, { responseType: 'blob' });
      const ext = fmt === 'pdf' ? 'pdf' : 'md';
      const url = window.URL.createObjectURL(new Blob([res.data]));
      const link = document.createElement('a');
      link.href = url;
      link.setAttribute('download', `${ticker}_${market}_Research_Report.${ext}`);
      document.body.appendChild(link);
      link.click();
      link.remove();
      window.URL.revokeObjectURL(url);
    } catch (err) {
      console.error('Export failed:', err);
    } finally {
      setDownloadingId('');
    }
  };

  const handleDeleteUnified = async (reportId) => {
    try {
      await api.delete(`/reports/${reportId}`);
      onRefreshSummary();
    } catch (err) {
      console.error('Delete unified report failed:', err);
    }
  };

  const unifiedList = summary?.unified_reports || [];
  const fundList = summary?.fundamental_history || [];
  const techList = summary?.technical_history || [];
  const newsList = summary?.news_history || [];
  const riskList = summary?.risk_history || [];
  const supList = summary?.supervisor_history || [];

  return (
    <div className="bg-slate-900/90 border border-slate-800 rounded-xl p-5 shadow-lg mb-6 space-y-4">
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-slate-800 pb-3">
        <div className="flex items-center gap-2 text-white font-semibold">
          <History size={18} className="text-emerald-400" />
          <span>Previous Research Reports & Multi-Agent Archive</span>
        </div>
        <button
          onClick={onRefreshSummary}
          className="text-xs px-3 py-1 bg-slate-800 hover:bg-slate-700 text-slate-300 rounded-lg border border-slate-700 transition self-start sm:self-auto"
        >
          Sync Archive
        </button>
      </div>

      {/* Category Filter Pills */}
      <div className="flex flex-wrap gap-2">
        {[
          { id: 'unified', label: `Unified AI Reports (${unifiedList.length})` },
          { id: 'fundamental', label: `Fundamental (${fundList.length})` },
          { id: 'technical', label: `Technical (${techList.length})` },
          { id: 'news', label: `News Sentiment (${newsList.length})` },
          { id: 'risk', label: `Risk & Drawdown (${riskList.length})` },
          { id: 'supervisor', label: `LangGraph Runs (${supList.length})` },
        ].map((c) => (
          <button
            key={c.id}
            onClick={() => setFilterCat(c.id)}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold border transition ${
              filterCat === c.id
                ? 'bg-emerald-600 text-white border-emerald-500'
                : 'bg-slate-950 text-slate-400 border-slate-800 hover:text-white'
            }`}
          >
            {c.label}
          </button>
        ))}
      </div>

      {/* Unified Reports Table with PDF/MD Export */}
      {filterCat === 'unified' && (
        unifiedList.length === 0 ? (
          <div className="text-xs text-slate-500 py-6 text-center">
            No previous unified research reports found. Generate one in AI Research Report Studio.
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {unifiedList.map((r) => (
              <div key={r.report_id} className="p-4 rounded-xl bg-slate-950/70 border border-slate-800 space-y-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-bold text-white">{r.ticker} <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400 ml-1">{r.market}</span></div>
                    <div className="text-xs text-slate-400 truncate max-w-[200px]">{r.company_name}</div>
                  </div>
                  <button onClick={() => handleDeleteUnified(r.report_id)} className="text-slate-500 hover:text-rose-400 p-1">
                    <Trash2 size={13} />
                  </button>
                </div>
                <p className="text-[11px] text-slate-400 line-clamp-2">{r.executive_takeaway}</p>
                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <button
                    onClick={() => handleExport(r.report_id, r.ticker, r.market, 'pdf')}
                    className="px-2.5 py-1 rounded-lg bg-rose-600/90 hover:bg-rose-500 text-white text-[11px] font-bold flex items-center gap-1"
                  >
                    <Download size={11} /> {downloadingId === `${r.report_id}-pdf` ? '...' : 'PDF'}
                  </button>
                  <button
                    onClick={() => handleExport(r.report_id, r.ticker, r.market, 'markdown')}
                    className="px-2.5 py-1 rounded-lg bg-sky-600/90 hover:bg-sky-500 text-white text-[11px] font-bold flex items-center gap-1"
                  >
                    <Download size={11} /> {downloadingId === `${r.report_id}-markdown` ? '...' : '.MD'}
                  </button>
                  <button
                    onClick={() => {
                      onSelectStockPair(r.ticker, r.market);
                      onNavigateTab('overview');
                    }}
                    className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-[11px] font-semibold ml-auto"
                  >
                    Inspect Hub
                  </button>
                </div>
              </div>
            ))}
          </div>
        )
      )}

      {/* Specialized Agent Archive Lists */}
      {filterCat === 'fundamental' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {fundList.map((f) => (
            <div key={f.analysis_id} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-white">{f.ticker} ({f.market})</div>
                <div className="text-[11px] text-slate-400">{f.overall_score}/100 • {f.overall_verdict}</div>
              </div>
              <button onClick={() => onNavigateTab('fundamental')} className="text-xs text-indigo-400 font-semibold">Open →</button>
            </div>
          ))}
        </div>
      )}

      {filterCat === 'technical' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {techList.map((t) => (
            <div key={t.analysis_id} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-white">{t.ticker} ({t.market})</div>
                <div className="text-[11px] text-slate-400">{t.overall_signal} • {t.technical_score}/100</div>
              </div>
              <button onClick={() => onNavigateTab('technical')} className="text-xs text-sky-400 font-semibold">Open →</button>
            </div>
          ))}
        </div>
      )}

      {filterCat === 'news' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {newsList.map((n) => (
            <div key={n.analysis_id} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-white">{n.ticker} ({n.market})</div>
                <div className="text-[11px] text-slate-400">{n.overall_sentiment} ({n.sentiment_score}) • {n.article_count} articles</div>
              </div>
              <button onClick={() => onNavigateTab('news-sentiment')} className="text-xs text-teal-400 font-semibold">Open →</button>
            </div>
          ))}
        </div>
      )}

      {filterCat === 'risk' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {riskList.map((r) => (
            <div key={r.analysis_id} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-white">{r.ticker} ({r.market})</div>
                <div className="text-[11px] text-slate-400">Risk {r.overall_risk_level} ({r.risk_score}) • Rel Grade {r.reliability_grade}</div>
              </div>
              <button onClick={() => onNavigateTab('risk-reliability')} className="text-xs text-rose-400 font-semibold">Open →</button>
            </div>
          ))}
        </div>
      )}

      {filterCat === 'supervisor' && (
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
          {supList.map((s) => (
            <div key={s.run_id} className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex items-center justify-between">
              <div>
                <div className="text-xs font-bold text-white">{s.ticker} ({s.market})</div>
                <div className="text-[11px] text-slate-400">{s.period} • {s.status}</div>
              </div>
              <button onClick={() => onNavigateTab('supervisor')} className="text-xs text-violet-400 font-semibold">Open →</button>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
