import React, { useState, useEffect } from 'react';
import {
  BarChart3,
  Star,
  History,
  Settings,
  Sun,
  Moon,
  LogOut,
  ChevronUp,
  ChevronDown
} from 'lucide-react';
import StockensLogo from './StockensLogo';
import Watchlist from './Watchlist';
import Preferences from './Preferences';
import SupervisorAgentView from './SupervisorAgentView';
import ReportGenerationView from './ReportGenerationView';
import OverviewAgentView from './OverviewAgentView';
import FundamentalAgentView from './FundamentalAgentView';
import TechnicalAgentView from './TechnicalAgentView';
import NewsAgentView from './NewsAgentView';
import RiskAgentView from './RiskAgentView';
import SessionSearchesPanel from './components/SessionSearchesPanel';
import ResearchHistoryTab from './components/ResearchHistoryTab';

const APP_NAME = 'Stockens';
const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8001';

const QUICK_PICKS = [
  { ticker: 'TCS', market: 'NSE', label: 'TCS · NSE' },
  { ticker: 'INFY', market: 'NSE', label: 'INFY · NSE' },
  { ticker: 'RELIANCE', market: 'NSE', label: 'RELIANCE · NSE' },
  { ticker: 'AAPL', market: 'Nasdaq', label: 'AAPL · Nasdaq' },
];

export default function ResearchDashboard({ onLogout, theme = 'light', onToggleTheme }) {
  const [ticker, setTicker] = useState('');
  const [market, setMarket] = useState('NSE');
  const [period, setPeriod] = useState('1mo');
  const [history, setHistory] = useState([]);
  const [sessionSearches, setSessionSearches] = useState(() => {
    try {
      return JSON.parse(sessionStorage.getItem('stockens_session_searches') || '[]');
    } catch {
      return [];
    }
  });
  const [sessionOpen, setSessionOpen] = useState(false);
  const [watchlistMenuKey, setWatchlistMenuKey] = useState(null);
  const [watchlistNames, setWatchlistNames] = useState(['Core Holdings', 'High Growth']);
  const [newWatchlistName, setNewWatchlistName] = useState('');
  const [watchlistToast, setWatchlistToast] = useState('');

  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [researchLoading, setResearchLoading] = useState(false);
  const [activeResult, setActiveResult] = useState(null);
  const [ohlcvData, setOhlcvData] = useState([]);
  const [bioExpanded, setBioExpanded] = useState(false);

  const [fundamentalData, setFundamentalData] = useState(null);
  const [fundamentalLoading, setFundamentalLoading] = useState(false);
  const [fundamentalError, setFundamentalError] = useState('');
  const [predictionData, setPredictionData] = useState(null);
  const [predictionLoading, setPredictionLoading] = useState(false);
  const [predictionError, setPredictionError] = useState('');
  const [newsData, setNewsData] = useState(null);
  const [newsLoading, setNewsLoading] = useState(false);
  const [newsError, setNewsError] = useState('');
  const [riskData, setRiskData] = useState(null);
  const [riskLoading, setRiskLoading] = useState(false);
  const [riskError, setRiskError] = useState('');
  const [supervisorResult, setSupervisorResult] = useState(null);
  const [reportHistory, setReportHistory] = useState([]);
  const [expandedHistoryCard, setExpandedHistoryCard] = useState(null);

  const [activeAgentView, setActiveAgentView] = useState('overview');
  const [activeTab, setActiveTab] = useState('research');
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);

  const [localTheme, setLocalTheme] = useState(() =>
    document.documentElement.getAttribute('data-theme') || localStorage.getItem('stockens_theme') || 'light'
  );

  const currentTheme = onToggleTheme ? theme : localTheme;

  const handleThemeToggle = () => {
    if (onToggleTheme) onToggleTheme();
    setLocalTheme((prev) => {
      const next = prev === 'dark' ? 'light' : 'dark';
      document.documentElement.setAttribute('data-theme', next);
      localStorage.setItem('stockens_theme', next);
      return next;
    });
  };

  const handleSignOutClick = () => {
    if (window.confirm('Are you sure you want to sign out of Stockens?')) {
      onLogout();
    }
  };

  useEffect(() => {
    const queryParams = new URLSearchParams(window.location.search);
    const tokenParam = queryParams.get('token');
    if (tokenParam) {
      localStorage.setItem('token', tokenParam);
      window.history.replaceState({}, document.title, window.location.pathname);
    }
  }, []);

  const token = localStorage.getItem('token');
  const authHeaders = token ? { Authorization: `Bearer ${token}` } : {};

  const fetchHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/research/history`, { headers: authHeaders });
      if (res.ok) setHistory(await res.json());
    } catch (err) {
      console.error('Failed to fetch history', err);
    }
  };

  const logSessionSearch = (t, mkt, price = null) => {
    const cleanT = (t || '').trim().toUpperCase();
    const cleanM = (mkt || 'NSE').trim().toUpperCase();
    if (!cleanT) return;

    setSessionSearches((prev) => {
      const filtered = prev.filter((item) => !(item.ticker === cleanT && item.market === cleanM));
      const next = [{ ticker: cleanT, market: cleanM, price, at: new Date().toISOString() }, ...filtered];
      sessionStorage.setItem('stockens_session_searches', JSON.stringify(next));
      return next;
    });
  };

  const fetchWatchlistNames = async () => {
    try {
      const res = await fetch(`${API_BASE}/watchlist`, { headers: authHeaders });
      if (!res.ok) return;
      const rows = await res.json();
      const discovered = (Array.isArray(rows) ? rows : [])
        .map((r) => (r.list_name || 'Default Watchlist').trim())
        .filter(Boolean);
      setWatchlistNames((prev) =>
        Array.from(new Set(['Core Holdings', 'High Growth', ...prev, ...discovered]))
      );
    } catch (err) {
      console.error('Failed to load watchlist names', err);
    }
  };

  const handleAddToWatchlist = async (item, listName) => {
    const targetList = (listName || '').trim() || 'Core Holdings';
    try {
      const res = await fetch(`${API_BASE}/watchlist`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({
          ticker: item.ticker.trim().toUpperCase(),
          market: (item.market || 'NSE').trim().toUpperCase(),
          list_name: targetList
        })
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) throw new Error(data.detail || `Failed (${res.status})`);
      setWatchlistNames((prev) => (prev.includes(targetList) ? prev : [...prev, targetList]));
      setWatchlistToast(`Added ${item.ticker} to "${targetList}"`);
      setNewWatchlistName('');
      setWatchlistMenuKey(null);
      setTimeout(() => setWatchlistToast(''), 3000);
    } catch (err) {
      setWatchlistToast(`Error: ${err.message}`);
      setTimeout(() => setWatchlistToast(''), 3500);
    }
  };

  const fetchReportHistory = async () => {
    try {
      const res = await fetch(`${API_BASE}/reports/history`, { headers: authHeaders });
      if (res.ok) setReportHistory(await res.json());
    } catch (err) {
      console.error('Failed to fetch report history', err);
    }
  };

  useEffect(() => {
    fetchHistory();
    fetchReportHistory();
  }, []);

  const fetchFundamentalAnalysis = async (targetTicker, targetMarket) => {
    const cleanTicker = (targetTicker || '').trim().toUpperCase();
    if (!cleanTicker) return;
    setFundamentalLoading(true);
    setFundamentalError('');
    setActiveAgentView('fundamentals');

    try {
      const res = await fetch(`${API_BASE}/analyze/fundamentals`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to fetch fundamental analysis');
      setFundamentalData(data);
    } catch (err) {
      setFundamentalError(err.message);
      setFundamentalData(null);
    } finally {
      setFundamentalLoading(false);
    }
  };

  const fetchTrendPrediction = async (targetTicker, targetMarket) => {
    const cleanTicker = (targetTicker || '').trim().toUpperCase();
    if (!cleanTicker) return;
    setPredictionLoading(true);
    setPredictionError('');
    setActiveAgentView('prediction');

    try {
      const [techRes, predRes] = await Promise.all([
        fetch(`${API_BASE}/analyze/technical`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', ...authHeaders },
          body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
        }),
        fetch(`${API_BASE}/predict/trend`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json', ...authHeaders },
          body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
        })
      ]);

      const techData = await techRes.json();
      const predData = await predRes.json();
      if (!predRes.ok) throw new Error(predData.detail || 'Failed to run ML trend prediction');
      setPredictionData({ ...predData, technical: techRes.ok ? techData : null });
    } catch (err) {
      setPredictionError(err.message);
      setPredictionData(null);
    } finally {
      setPredictionLoading(false);
    }
  };

  const fetchNewsSentiment = async (targetTicker, targetMarket) => {
    const cleanTicker = (targetTicker || '').trim().toUpperCase();
    if (!cleanTicker) return;
    setNewsLoading(true);
    setNewsError('');
    setActiveAgentView('news');

    try {
      const res = await fetch(`${API_BASE}/analyze/news`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ ticker: cleanTicker, market: targetMarket || market })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to run news & sentiment analysis');
      setNewsData(data);
    } catch (err) {
      setNewsError(err.message);
      setNewsData(null);
    } finally {
      setNewsLoading(false);
    }
  };

  const fetchRiskAnalysis = async (overrideTicker, overrideMarket) => {
    const targetTicker = (overrideTicker ?? ticker).trim();
    const targetMarket = overrideMarket ?? market;
    if (!targetTicker) return;
    setRiskLoading(true);
    setRiskError('');
    setActiveAgentView('risk');

    try {
      const t = localStorage.getItem('token');
      const res = await fetch(`${API_BASE}/analyze/risk`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          ...(t ? { Authorization: `Bearer ${t}` } : {})
        },
        body: JSON.stringify({
          ticker: targetTicker,
          market: targetMarket,
          technical_data: predictionData || null,
          fundamental_data: fundamentalData || null,
          news_data: newsData || null
        })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to analyze risk');
      setRiskData(data);
    } catch (err) {
      setRiskError(err.message || 'Risk analysis failed');
    } finally {
      setRiskLoading(false);
    }
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setSuccessMessage('');
    setActiveResult(null);
    setFundamentalData(null);
    setPredictionData(null);
    setNewsData(null);
    setRiskData(null);
    setSupervisorResult(null);
    setOhlcvData([]);
    setBioExpanded(false);
    setResearchLoading(true);

    const submittedTicker = ticker.trim().toUpperCase();
    const submittedMarket = market;

    try {
      const res = await fetch(`${API_BASE}/research`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', ...authHeaders },
        body: JSON.stringify({ ticker: submittedTicker, market: submittedMarket, requested_period: period })
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Failed to create research task');

      setSuccessMessage(`Loaded market data for ${data.ticker} (${data.market})`);
      setActiveResult(data);
      setActiveAgentView('overview');
      if (data.ohlcv) setOhlcvData(data.ohlcv);
      setTicker(data.ticker || submittedTicker);
      logSessionSearch(data.ticker || submittedTicker, data.market || submittedMarket, data.result_price);
      fetchHistory();
    } catch (err) {
      setError(err.message);
    } finally {
      setResearchLoading(false);
    }
  };

  const handleQuickPick = (pick) => {
    setTicker(pick.ticker);
    setMarket(pick.market);
    setError('');
    setSuccessMessage('');
  };

  const currentFundTicker = fundamentalData?.ticker || activeResult?.ticker || ticker.trim().toUpperCase();
  const currentFundMarket = fundamentalData?.market || activeResult?.market || market;

  const navItems = [
    { id: 'research', icon: BarChart3, label: 'Research & Agents' },
    { id: 'watchlist', icon: Star, label: 'Watchlist' },
    { id: 'history', icon: History, label: 'Research History' },
    { id: 'preferences', icon: Settings, label: 'Preferences' }
  ];

  return (
    <div style={{ display: 'flex', minHeight: '100vh', background: 'var(--bg-canvas)' }}>
      {/* Left Sidebar */}
      <aside
        style={{
          width: '252px',
          background: 'linear-gradient(180deg, var(--sidebar-top) 0%, var(--sidebar-bottom) 100%)',
          borderRight: '1px solid rgba(255, 255, 255, 0.14)',
          padding: '1.75rem 1.15rem',
          display: 'flex',
          flexDirection: 'column',
          justifyContent: 'space-between',
          position: 'sticky',
          top: 0,
          height: '100vh',
          color: '#ffffff',
          flexShrink: 0
        }}
      >
        <div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.7rem', marginBottom: '2rem', padding: '0 0.3rem' }}>
            <StockensLogo size={38} />
            <div>
              <div style={{ fontWeight: 800, fontSize: '1.15rem', color: '#ffffff', letterSpacing: '-0.02em' }}>{APP_NAME}</div>
              <div style={{ fontSize: '0.72rem', color: 'rgba(255, 255, 255, 0.78)', fontWeight: 600 }}>Multi-Agent Equity Lab</div>
            </div>
          </div>

          <nav style={{ display: 'flex', flexDirection: 'column', gap: '0.4rem' }}>
            {navItems.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  onClick={() => setActiveTab(item.id)}
                  style={{
                    padding: '0.72rem 0.95rem',
                    textAlign: 'left',
                    background: isActive ? '#ffffff' : 'transparent',
                    color: isActive ? '#312e81' : 'rgba(255, 255, 255, 0.88)',
                    border: isActive ? '1px solid #ffffff' : '1px solid transparent',
                    borderRadius: '10px',
                    cursor: 'pointer',
                    fontWeight: isActive ? 700 : 600,
                    fontSize: '0.9rem',
                    display: 'flex',
                    alignItems: 'center',
                    gap: '0.65rem',
                    boxShadow: isActive ? '0 4px 12px rgba(15, 23, 42, 0.16)' : 'none',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <Icon size={18} strokeWidth={2.1} />
                  <span>{item.label}</span>
                </button>
              );
            })}
          </nav>
        </div>

        <div>
          <div style={{ background: 'rgba(255, 255, 255, 0.12)', border: '1px solid rgba(255, 255, 255, 0.2)', borderRadius: '10px', padding: '0.68rem 0.85rem', marginBottom: '0.65rem', fontSize: '0.76rem', color: '#ffffff' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.4rem', fontWeight: 700, color: '#a7f3d0' }}>
              <span style={{ width: '7px', height: '7px', borderRadius: '50%', background: '#34d399', display: 'inline-block' }} />
              Connected
            </div>
            <div style={{ marginTop: '0.18rem', color: 'rgba(255, 255, 255, 0.8)' }}>All Agents Ready</div>
          </div>

          <button
            type="button"
            onClick={handleThemeToggle}
            style={{
              width: '100%',
              padding: '0.58rem 0.85rem',
              marginBottom: '0.65rem',
              borderRadius: '10px',
              border: '1px solid rgba(255, 255, 255, 0.3)',
              background: 'rgba(255, 255, 255, 0.14)',
              color: '#ffffff',
              fontWeight: 700,
              fontSize: '0.82rem',
              cursor: 'pointer',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '0.45rem'
            }}
          >
            {currentTheme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            <span>{currentTheme === 'dark' ? 'Light Mode' : 'Dark Mode'}</span>
          </button>

          {(() => {
            const storedEmail = localStorage.getItem('user_email') || '';
            const storedName = localStorage.getItem('user_name') || '';
            const storedPicture = localStorage.getItem('user_picture') || '';
            const email = storedEmail || 'Signed in';
            const displayName = storedName || (storedEmail ? storedEmail.split('@')[0] : 'Account');
            const initial = (displayName || 'U').charAt(0).toUpperCase();

            return (
              <div style={{ position: 'relative' }}>
                {profileMenuOpen && (
                  <div style={{ marginBottom: '0.5rem', padding: '0.75rem', borderRadius: '10px', background: 'var(--bg-surface)', color: 'var(--text-main)', boxShadow: '0 10px 26px rgba(15, 23, 42, 0.32)', border: '1px solid var(--border-soft)' }}>
                    <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-faint)', marginBottom: '0.2rem' }}>Logged in as</div>
                    <div style={{ fontSize: '0.78rem', fontWeight: 600, color: 'var(--text-main)', wordBreak: 'break-all', marginBottom: '0.65rem' }}>{email}</div>
                    <button
                      type="button"
                      onClick={handleSignOutClick}
                      style={{ width: '100%', padding: '0.55rem 0.75rem', background: '#fff1f2', color: '#be123c', border: '1px solid #fecdd3', borderRadius: '8px', cursor: 'pointer', fontWeight: 700, fontSize: '0.82rem', display: 'flex', alignItems: 'center', justifyContent: 'center', gap: '0.4rem' }}
                    >
                      <LogOut size={15} />
                      <span>Sign Out</span>
                    </button>
                  </div>
                )}

                <button
                  type="button"
                  onClick={() => setProfileMenuOpen((open) => !open)}
                  style={{ width: '100%', display: 'flex', alignItems: 'center', gap: '0.65rem', padding: '0.6rem 0.75rem', borderRadius: '10px', background: 'rgba(255, 255, 255, 0.16)', border: '1px solid rgba(255, 255, 255, 0.28)', color: '#ffffff', cursor: 'pointer', textAlign: 'left' }}
                >
                  {storedPicture ? (
                    <img src={storedPicture} alt={displayName} referrerPolicy="no-referrer" onError={(e) => { e.currentTarget.style.display = 'none'; }} style={{ width: '32px', height: '32px', borderRadius: '50%', objectFit: 'cover', flexShrink: 0, border: '2px solid rgba(255, 255, 255, 0.75)' }} />
                  ) : (
                    <div style={{ width: '32px', height: '32px', borderRadius: '50%', background: '#ffffff', color: '#312e81', fontWeight: 800, fontSize: '0.88rem', display: 'flex', alignItems: 'center', justifyContent: 'center', flexShrink: 0 }}>
                      {initial}
                    </div>
                  )}
                  <div style={{ minWidth: 0, flex: 1 }}>
                    <div style={{ fontSize: '0.84rem', fontWeight: 700, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{displayName}</div>
                    <div style={{ fontSize: '0.7rem', color: 'rgba(255, 255, 255, 0.8)', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{email}</div>
                  </div>
                  {profileMenuOpen ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
                </button>
              </div>
            );
          })()}
        </div>
      </aside>

      {/* Main Workspace */}
      <main style={{ flex: 1, padding: '2rem 2.5rem', maxWidth: '1040px', margin: '0 auto', minWidth: 0 }}>
        {activeTab === 'research' && (
          <div>
            <header style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', flexWrap: 'wrap', gap: '1rem', marginBottom: '1.5rem' }}>
              <div>
                <span style={{ display: 'inline-block', background: 'var(--brand-soft)', color: 'var(--brand-primary)', fontSize: '0.75rem', fontWeight: 700, padding: '0.25rem 0.65rem', borderRadius: '999px', marginBottom: '0.45rem' }}>
                  {APP_NAME} Workspace
                </span>
                <h1 style={{ margin: 0, fontSize: '1.65rem', fontWeight: 800, letterSpacing: '-0.02em', color: 'var(--text-main)' }}>
                  Stock Research & Agent Desk
                </h1>
                <p style={{ margin: '0.3rem 0 0 0', color: 'var(--text-muted)', fontSize: '0.92rem' }}>
                  Pull live OHLCV snapshots and switch across specialized Yahoo Finance equity agents.
                </p>
              </div>
            </header>

            <form onSubmit={handleSubmit} className="stockens-card" style={{ padding: '1.5rem', marginBottom: '1.5rem' }}>
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem', marginBottom: '1rem' }}>
                <h3 style={{ margin: 0, fontSize: '1.05rem', fontWeight: 700 }}>New Research Query</h3>
                <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', flexWrap: 'wrap' }}>
                  <span style={{ fontSize: '0.78rem', color: 'var(--text-faint)', fontWeight: 600 }}>Quick picks:</span>
                  {QUICK_PICKS.map((pick) => (
                    <button key={pick.label} type="button" className="stockens-chip" onClick={() => handleQuickPick(pick)}>
                      {pick.label}
                    </button>
                  ))}
                </div>
              </div>

              {error && (
                <div style={{ background: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '0.7rem 0.9rem', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.88rem', fontWeight: 600 }}>
                  ⚠️ {error}
                </div>
              )}

              {successMessage && (
                <div style={{ background: 'var(--accent-mint-soft)', border: '1px solid #a7f3d0', color: '#065f46', padding: '0.7rem 0.9rem', borderRadius: '8px', marginBottom: '1rem', fontSize: '0.88rem', fontWeight: 600 }}>
                  ✅ {successMessage}
                </div>
              )}

              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(190px, 1fr))', gap: '1rem', marginBottom: '1.15rem' }}>
                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>Ticker Symbol</label>
                  <input type="text" value={ticker} onChange={(e) => setTicker(e.target.value)} placeholder="e.g. TCS, INFY, AAPL" required style={{ padding: '0.6rem 0.8rem', width: '100%', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '0.92rem', fontWeight: 600 }} />
                </div>
                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>Market Exchange</label>
                  <select value={market} onChange={(e) => setMarket(e.target.value)} style={{ padding: '0.6rem 0.8rem', width: '100%', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '0.92rem', background: '#ffffff' }}>
                    <option value="NSE">NSE (India)</option>
                    <option value="BSE">BSE (India)</option>
                    <option value="Nasdaq">Nasdaq (US)</option>
                    <option value="NYSE">NYSE (US)</option>
                  </select>
                </div>
                <div>
                  <label style={{ display: 'block', marginBottom: '0.4rem', fontWeight: 700, fontSize: '0.82rem', color: '#334155' }}>History Period</label>
                  <select value={period} onChange={(e) => setPeriod(e.target.value)} style={{ padding: '0.6rem 0.8rem', width: '100%', borderRadius: '8px', border: '1px solid #cbd5e1', fontSize: '0.92rem', background: '#ffffff' }}>
                    <option value="1mo">1 Month (1mo)</option>
                    <option value="3mo">3 Months (3mo)</option>
                    <option value="6mo">6 Months (6mo)</option>
                    <option value="1y">1 Year (1y)</option>
                    <option value="2y">2 Years (2y)</option>
                    <option value="5y">5 Years (5y)</option>
                  </select>
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
                <button type="submit" disabled={researchLoading} style={{ padding: '0.7rem 1.5rem', background: 'var(--brand-primary)', color: '#ffffff', border: 'none', borderRadius: '8px', cursor: 'pointer', fontWeight: 700, fontSize: '0.92rem' }}>
                  {researchLoading ? 'Analyzing Stock...' : '🚀 Analyze Stock'}
                </button>
                <button
                  type="button"
                  onClick={() => {
                    setSessionOpen((prev) => !prev);
                    if (!sessionOpen) fetchWatchlistNames();
                  }}
                  style={{
                    padding: '0.52rem 0.9rem',
                    background: sessionOpen ? 'var(--brand-soft)' : 'var(--bg-subtle)',
                    color: sessionOpen ? 'var(--brand-primary)' : 'var(--text-muted)',
                    border: `1px solid ${sessionOpen ? 'var(--brand-primary)' : 'var(--border-soft)'}`,
                    borderRadius: '8px',
                    cursor: 'pointer',
                    fontWeight: 700,
                    fontSize: '0.82rem'
                  }}
                >
                  Session ({sessionSearches.length})
                </button>
              </div>
            </form>

            {sessionOpen && (
              <SessionSearchesPanel
                sessionSearches={sessionSearches}
                watchlistToast={watchlistToast}
                watchlistMenuKey={watchlistMenuKey}
                setWatchlistMenuKey={setWatchlistMenuKey}
                watchlistNames={watchlistNames}
                newWatchlistName={newWatchlistName}
                setNewWatchlistName={setNewWatchlistName}
                fetchWatchlistNames={fetchWatchlistNames}
                handleAddToWatchlist={handleAddToWatchlist}
                onSelectTicker={(t, m) => { setTicker(t); setMarket(m); }}
              />
            )}

            {/* Agent Selector Strip */}
            {(activeResult || fundamentalData || ticker.trim()) && (
              <div className="stockens-card" style={{ padding: '0.9rem 1.25rem', marginBottom: '1.5rem', display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.75rem' }}>
                <div>
                  <span style={{ fontWeight: 700, fontSize: '0.92rem', color: '#0f172a' }}>🤖 Choose View / Agent</span>
                  <span style={{ marginLeft: '0.5rem', fontSize: '0.82rem', color: 'var(--text-faint)' }}>Switch between live overview and multiple agents</span>
                </div>

                <div style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap' }}>
                  <button type="button" onClick={() => setActiveAgentView('overview')} style={{ padding: '0.5rem 0.95rem', borderRadius: '8px', border: activeAgentView === 'overview' ? '1px solid var(--brand-primary)' : '1px solid var(--border-soft)', cursor: 'pointer', fontWeight: 700, fontSize: '0.85rem', background: activeAgentView === 'overview' ? 'var(--brand-primary)' : '#f8fafc', color: activeAgentView === 'overview' ? '#ffffff' : '#334155' }}>
                    📊 Company & Market Overview
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setActiveAgentView('fundamentals');
                      const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || '').toUpperCase();
                      if (target && fundamentalData?.ticker !== target) fetchFundamentalAnalysis(target, activeResult?.market || market);
                    }}
                    style={{ padding: '0.5rem 0.95rem', borderRadius: '8px', border: activeAgentView === 'fundamentals' ? '1px solid var(--accent-mint)' : '1px solid var(--border-soft)', cursor: 'pointer', fontWeight: 700, fontSize: '0.85rem', background: activeAgentView === 'fundamentals' ? 'var(--accent-mint)' : '#f8fafc', color: activeAgentView === 'fundamentals' ? '#ffffff' : '#334155' }}
                  >
                    🧭 Fundamental Analysis Agent
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || '').toUpperCase();
                      const targetMkt = activeResult?.market || fundamentalData?.market || market;
                      setActiveAgentView('prediction');
                      if (target && predictionData?.ticker !== target) fetchTrendPrediction(target, targetMkt);
                    }}
                    style={{ padding: '0.5rem 0.95rem', borderRadius: '8px', border: activeAgentView === 'prediction' ? '1px solid #0284c7' : '1px solid var(--border-soft)', cursor: 'pointer', fontWeight: 700, fontSize: '0.85rem', background: activeAgentView === 'prediction' ? '#0284c7' : '#f8fafc', color: activeAgentView === 'prediction' ? '#ffffff' : '#334155' }}
                  >
                    📈 Technical & ML Prediction
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      const target = (ticker.trim() || activeResult?.ticker || fundamentalData?.ticker || predictionData?.ticker || '').toUpperCase();
                      const targetMkt = activeResult?.market || fundamentalData?.market || predictionData?.market || market;
                      setActiveAgentView('news');
                      if (target && newsData?.ticker !== target) fetchNewsSentiment(target, targetMkt);
                    }}
                    style={{ padding: '0.5rem 0.95rem', borderRadius: '8px', border: activeAgentView === 'news' ? '1px solid #7c3aed' : '1px solid var(--border-soft)', cursor: 'pointer', fontWeight: 700, fontSize: '0.85rem', background: activeAgentView === 'news' ? '#7c3aed' : '#f8fafc', color: activeAgentView === 'news' ? '#ffffff' : '#334155' }}
                  >
                    📰 News & Sentiment Agent
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setActiveAgentView('risk');
                      if (!riskData || riskData.ticker !== ticker.trim().toUpperCase()) fetchRiskAnalysis();
                    }}
                    style={{ padding: '0.65rem 1rem', borderRadius: '10px', border: activeAgentView === 'risk' ? '1px solid #4f46e5' : '1px solid var(--border-soft)', background: activeAgentView === 'risk' ? 'linear-gradient(135deg, #4f46e5, #6366f1)' : 'var(--bg-subtle)', color: activeAgentView === 'risk' ? '#ffffff' : 'var(--text-main)', fontWeight: 700, fontSize: '0.84rem', cursor: 'pointer' }}
                  >
                    🛡️ Risk Analysis Agent
                  </button>
                  <button type="button" onClick={() => setActiveAgentView('supervisor')} style={{ padding: '0.65rem 1rem', borderRadius: '10px', border: activeAgentView === 'supervisor' ? '1px solid #4446e5' : '1px solid var(--border-soft)', background: activeAgentView === 'supervisor' ? 'linear-gradient(135deg, #4f46e5, #6366f1)' : 'var(--bg-subtle)', color: activeAgentView === 'supervisor' ? '#ffffff' : 'var(--text-main)', fontWeight: 700, fontSize: '0.84rem', cursor: 'pointer' }}>
                    🎛️ Supervisor Agent
                  </button>
                  <button type="button" onClick={() => setActiveAgentView('report')} style={{ padding: '0.65rem 1rem', borderRadius: '10px', border: activeAgentView === 'report' ? '1px solid #0f172a' : '1px solid var(--border-soft)', background: activeAgentView === 'report' ? '#0f172a' : 'var(--bg-subtle)', color: activeAgentView === 'report' ? '#ffffff' : 'var(--text-main)', fontWeight: 700, fontSize: '0.84rem', cursor: 'pointer' }}>
                    📄 Report Generation
                  </button>
                </div>
              </div>
            )}

            {activeAgentView === 'overview' && (
              <OverviewAgentView
                activeResult={activeResult}
                ohlcvData={ohlcvData}
                market={market}
                bioExpanded={bioExpanded}
                setBioExpanded={setBioExpanded}
              />
            )}

            {activeAgentView === 'fundamentals' && (
              <FundamentalAgentView
                currentFundTicker={currentFundTicker}
                currentFundMarket={currentFundMarket}
                fundamentalData={fundamentalData}
                fundamentalLoading={fundamentalLoading}
                fundamentalError={fundamentalError}
                onRefresh={fetchFundamentalAnalysis}
              />
            )}

            {activeAgentView === 'prediction' && (
              <TechnicalAgentView
                predictionData={predictionData}
                predictionLoading={predictionLoading}
                predictionError={predictionError}
                currentFundTicker={currentFundTicker}
                currentFundMarket={currentFundMarket}
                ohlcvData={ohlcvData}
                activeResult={activeResult}
                onRerun={fetchTrendPrediction}
              />
            )}

            {activeAgentView === 'news' && (
              <NewsAgentView
                newsData={newsData}
                newsLoading={newsLoading}
                newsError={newsError}
                currentFundTicker={currentFundTicker}
                currentFundMarket={currentFundMarket}
                onRefresh={fetchNewsSentiment}
              />
            )}

            {activeAgentView === 'risk' && (
              <RiskAgentView
                riskData={riskData}
                riskLoading={riskLoading}
                riskError={riskError}
                ticker={ticker}
                market={market}
                activeResult={activeResult}
                predictionData={predictionData}
                onRerun={fetchRiskAnalysis}
              />
            )}

            {activeAgentView === 'supervisor' && (
              <SupervisorAgentView
                defaultTicker={ticker}
                defaultMarket={market}
                apiBaseUrl={API_BASE}
                token={localStorage.getItem('token') || ''}
                onResultReady={setSupervisorResult}
                onOpenReport={() => setActiveAgentView('report')}
              />
            )}

            {activeAgentView === 'report' && (
              <ReportGenerationView
                supervisorResult={supervisorResult}
                ticker={ticker || 'TCS'}
                market={market || 'NSE'}
                apiBaseUrl={API_BASE}
                token={localStorage.getItem('token') || ''}
                onGoToSupervisor={() => setActiveAgentView('supervisor')}
              />
            )}
          </div>
        )}

        {activeTab === 'watchlist' && (
          <div className="stockens-card" style={{ padding: '1.5rem' }}>
            <Watchlist />
          </div>
        )}

        {activeTab === 'history' && (
          <ResearchHistoryTab
            history={history}
            reportHistory={reportHistory}
            expandedHistoryCard={expandedHistoryCard}
            setExpandedHistoryCard={setExpandedHistoryCard}
            onRefresh={() => { fetchHistory(); fetchReportHistory(); }}
          />
        )}

        {activeTab === 'preferences' && (
          <div className="stockens-card" style={{ padding: '1.5rem' }}>
            <Preferences />
          </div>
        )}
      </main>
    </div>
  );
}