import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  LayoutDashboard,
  TrendingUp,
  LineChart,
  ShieldAlert,
  Newspaper,
  BookmarkCheck,
  FileText,
  LogOut,
  Search,
  Plus,
  Trash2,
  Play,
  BarChart3,
  Activity,
  CheckCircle2,
  Globe,
  Calendar,
  Sparkles,
  ArrowUpRight
} from 'lucide-react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid
} from 'recharts';

import ResearchHistoryPanel from './ResearchHistoryPanel';
import ResearchReportPanel from './ResearchReportPanel';
import SupervisorResearchPanel from './SupervisorResearchPanel';
import RiskAnalysisPanel from './RiskAnalysisPanel';
import NewsSentimentPanel from './NewsSentimentPanel';
import FundamentalPanel from './FundamentalPanel';
import TechnicalPanel from './TechnicalPanel';
import MLPredictionPanel from './MLPredictionPanel';
import LangGraphWatchlistPanel from './LangGraphWatchlistPanel';

const NAV_ITEMS = [
  { id: 'overview', label: 'Command Center', desc: 'Supervisor & overview', icon: LayoutDashboard },
  { id: 'market', label: 'Market & Technicals', desc: 'Charts, indicators & ML', icon: LineChart },
  { id: 'fundamentals', label: 'Fundamentals & Risk', desc: 'Valuation & risk profile', icon: ShieldAlert },
  { id: 'news', label: 'News & Sentiment', desc: 'Live headlines & mood', icon: Newspaper },
  { id: 'watchlists', label: 'Watchlists & Alerts', desc: 'Saved stocks & LangGraph', icon: BookmarkCheck },
  { id: 'reports', label: 'Reports & History', desc: 'PDF/MD & saved runs', icon: FileText },
];

const cardStyle = {
  backgroundColor: '#ffffff',
  border: '1px solid #e2e8f0',
  borderRadius: '14px',
  padding: '22px',
  boxShadow: '0 1px 3px rgba(15, 23, 42, 0.04)',
};

function Dashboard() {
  const [activeTab, setActiveTab] = useState('overview');
  const [data, setData] = useState(null);
  const [watchlist, setWatchlist] = useState([]);
  const [stockDetails, setStockDetails] = useState({});
  const [researchHistory, setResearchHistory] = useState([]);
  const [newStock, setNewStock] = useState('');

  const [preferredMarket, setPreferredMarket] = useState('NSE');
  const [preferredPeriod, setPreferredPeriod] = useState('1 Year');

  // Module 2: Stock Search & Market Data state
  const [searchQuery, setSearchQuery] = useState('');
  const [searchResults, setSearchResults] = useState([]);
  const [isSearching, setIsSearching] = useState(false);
  const [marketData, setMarketData] = useState(null);
  const [isLoadingMarketData, setIsLoadingMarketData] = useState(false);
  const [marketError, setMarketError] = useState('');
  const [activeFinTab, setActiveFinTab] = useState('income_statement');

  const navigate = useNavigate();

  const fetchHistory = async (token) => {
    try {
      const response = await fetch('http://127.0.0.1:8000/research/history', {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (response.ok) {
        const result = await response.json();
        setResearchHistory(result.history || []);
      }
    } catch (err) {
      console.error('Failed to fetch history');
    }
  };

  useEffect(() => {
    const fetchDashboardData = async () => {
      const token = localStorage.getItem('token');
      if (!token) {
        navigate('/');
        return;
      }

      try {
        const userResponse = await fetch('http://127.0.0.1:8000/dashboard', {
          headers: { Authorization: `Bearer ${token}` }
        });

        if (userResponse.ok) {
          const result = await userResponse.json();
          setData(result);
          setPreferredMarket(result.preferred_market || 'NSE');
          setPreferredPeriod(result.preferred_period || '1 Year');
        } else {
          throw new Error('Session expired.');
        }

        const watchResponse = await fetch('http://127.0.0.1:8000/watchlist', {
          headers: { Authorization: `Bearer ${token}` }
        });

        if (watchResponse.ok) {
          const watchResult = await watchResponse.json();
          const list = watchResult.watchlist || [];
          setWatchlist(list);
          list.forEach((item) => {
            fetchLivePrice(item.stock_symbol, token);
          });
        }

        fetchHistory(token);
      } catch (err) {
        localStorage.removeItem('token');
        navigate('/');
      }
    };

    fetchDashboardData();
  }, [navigate]);

  const fetchLivePrice = async (symbol, token) => {
    try {
      const response = await fetch(`http://127.0.0.1:8000/stock/${symbol}`, {
        headers: { Authorization: `Bearer ${token}` }
      });
      if (response.ok) {
        const result = await response.json();
        setStockDetails((prev) => ({ ...prev, [symbol]: result }));
      }
    } catch (err) {
      console.error(`Failed to fetch data for ${symbol}`);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    navigate('/');
  };

  const handleAddStock = async (e) => {
    e.preventDefault();
    if (!newStock.trim()) return;

    const token = localStorage.getItem('token');
    const symbolToAdd = newStock.trim().toUpperCase();

    try {
      const response = await fetch('http://127.0.0.1:8000/watchlist', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({ stock_symbol: symbolToAdd })
      });

      if (response.ok) {
        const result = await response.json();
        setWatchlist([...watchlist, result.item]);
        setNewStock('');
        fetchLivePrice(symbolToAdd, token);
      }
    } catch (err) {
      alert('Error connecting to the server.');
    }
  };

  const handleDeleteStock = async (itemId) => {
    const token = localStorage.getItem('token');
    try {
      const response = await fetch(`http://127.0.0.1:8000/watchlist/${itemId}`, {
        method: 'DELETE',
        headers: { Authorization: `Bearer ${token}` }
      });

      if (response.ok) {
        setWatchlist(watchlist.filter((item) => item.id !== itemId));
      }
    } catch (err) {
      alert('Error connecting to the server.');
    }
  };

  const handlePreferenceChange = async (field, value) => {
    const nextMarket = field === 'market' ? value : preferredMarket;
    const nextPeriod = field === 'period' ? value : preferredPeriod;
    if (field === 'market') setPreferredMarket(value);
    if (field === 'period') setPreferredPeriod(value);

    const token = localStorage.getItem('token');
    try {
      await fetch('http://127.0.0.1:8000/preferences', {
        method: 'PUT',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({
          preferred_market: nextMarket,
          preferred_period: nextPeriod
        })
      });
    } catch (err) {
      console.error('Failed to save preferences');
    }
  };

  const handleLaunchResearch = async (ticker) => {
    const token = localStorage.getItem('token');
    try {
      const response = await fetch('http://127.0.0.1:8000/research/start', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${token}`
        },
        body: JSON.stringify({ ticker })
      });

      if (response.ok) {
        const result = await response.json();
        const tagInfo = result.task?.company_tag ? ` (${result.task.company_tag})` : '';
        alert(`${result.message || `Research completed for ${ticker}`}${tagInfo}`);
        fetchHistory(token);
      } else {
        alert('Failed to start research.');
      }
    } catch (err) {
      alert('Error connecting to the server.');
    }
  };

  const handleSearchStocks = async (e) => {
    e.preventDefault();
    if (!searchQuery.trim()) return;

    const token = localStorage.getItem('token');
    setIsSearching(true);
    setMarketError('');

    try {
      const response = await fetch(
        `http://127.0.0.1:8000/stocks/search?query=${encodeURIComponent(searchQuery.trim())}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );
      if (response.ok) {
        const result = await response.json();
        setSearchResults(result.results || []);
      } else {
        setMarketError('Failed to search stocks.');
      }
    } catch (err) {
      setMarketError('Error connecting to the server.');
    } finally {
      setIsSearching(false);
    }
  };

  const handleLoadMarketData = async (symbol) => {
    const token = localStorage.getItem('token');
    setActiveTab('market');
    setIsLoadingMarketData(true);
    setMarketError('');

    try {
      const params = new URLSearchParams({
        market: preferredMarket,
        period: preferredPeriod
      });
      const response = await fetch(
        `http://127.0.0.1:8000/stocks/data/${encodeURIComponent(symbol)}?${params.toString()}`,
        { headers: { Authorization: `Bearer ${token}` } }
      );

      if (response.ok) {
        const result = await response.json();
        setMarketData(result);
        setActiveFinTab('income_statement');
      } else {
        const errData = await response.json();
        setMarketError(errData.detail || `Could not load market data for ${symbol}`);
      }
    } catch (err) {
      setMarketError('Error connecting to the server.');
    } finally {
      setIsLoadingMarketData(false);
    }
  };

  const formatNumber = (num) => {
    if (num === null || num === undefined) return 'N/A';
    if (Math.abs(num) >= 1e12) return `${(num / 1e12).toFixed(2)}T`;
    if (Math.abs(num) >= 1e9) return `${(num / 1e9).toFixed(2)}B`;
    if (Math.abs(num) >= 1e6) return `${(num / 1e6).toFixed(2)}M`;
    return num.toLocaleString();
  };

  const renderFinancialTable = () => {
    if (!marketData || !marketData.financials) return null;
    const statement = marketData.financials[activeFinTab] || {};
    const dates = Object.keys(statement);

    if (dates.length === 0) {
      return <div style={{ color: '#64748b', fontSize: '13px' }}>No statement data available for this symbol.</div>;
    }

    const latestDate = dates[0];
    const entries = Object.entries(statement[latestDate] || {})
      .filter(([, val]) => val !== null)
      .slice(0, 10);

    return (
      <div style={{ overflowX: 'auto' }}>
        <div style={{ fontSize: '12px', color: '#64748b', marginBottom: '10px' }}>
          Period ending: <strong style={{ color: '#0f172a' }}>{latestDate}</strong>
        </div>
        <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '13px', textAlign: 'left' }}>
          <thead>
            <tr style={{ backgroundColor: '#f8fafc', borderBottom: '1px solid #e2e8f0' }}>
              <th style={{ padding: '10px 12px', color: '#475569', fontWeight: '600' }}>Metric</th>
              <th style={{ padding: '10px 12px', color: '#475569', fontWeight: '600', textAlign: 'right' }}>Value</th>
            </tr>
          </thead>
          <tbody>
            {entries.map(([metric, value]) => (
              <tr key={metric} style={{ borderBottom: '1px solid #f1f5f9' }}>
                <td style={{ padding: '9px 12px', color: '#0f172a' }}>{metric}</td>
                <td style={{ padding: '9px 12px', textAlign: 'right', fontWeight: '600', color: '#1e293b' }}>
                  {formatNumber(value)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  };

  const currentNav = NAV_ITEMS.find((item) => item.id === activeTab) || NAV_ITEMS[0];
  const completedTasks = researchHistory.filter((t) => t.status === 'Completed').length;
  const displayName = data?.full_name || data?.email?.split('@')[0] || 'Analyst';

  return (
    <div style={{ display: 'flex', minHeight: '100vh', width: '100%', backgroundColor: '#f8fafc', color: '#0f172a' }}>
      {/* LEFT FIXED SIDEBAR */}
      <aside style={{
        width: '260px',
        flexShrink: 0,
        backgroundColor: '#ffffff',
        borderRight: '1px solid #e2e8f0',
        display: 'flex',
        flexDirection: 'column',
        justifyContent: 'space-between',
        position: 'sticky',
        top: 0,
        height: '100vh',
        padding: '20px 16px'
      }}>
        <div>
          {/* Brand Logo */}
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            padding: '4px 8px 20px',
            borderBottom: '1px solid #f1f5f9',
            marginBottom: '18px'
          }}>
            <div style={{
              width: '36px',
              height: '36px',
              borderRadius: '10px',
              background: 'linear-gradient(135deg, #4f46e5, #6366f1)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              color: '#ffffff',
              boxShadow: '0 4px 10px rgba(79, 70, 229, 0.25)'
            }}>
              <TrendingUp size={20} />
            </div>
            <div>
              <div style={{ fontWeight: '700', fontSize: '15px', color: '#0f172a', letterSpacing: '-0.01em' }}>
                StockAI Terminal
              </div>
              <div style={{ fontSize: '11px', color: '#64748b', fontWeight: '500' }}>
                Multi-Agent Research
              </div>
            </div>
          </div>

          {/* Navigation Menu */}
          <div style={{ fontSize: '11px', fontWeight: '700', color: '#94a3b8', textTransform: 'uppercase', letterSpacing: '0.06em', padding: '0 10px 8px' }}>
            Workspaces
          </div>
          <nav style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon;
              const isActive = activeTab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  style={{
                    display: 'flex',
                    alignItems: 'center',
                    gap: '12px',
                    width: '100%',
                    padding: '10px 12px',
                    borderRadius: '10px',
                    border: 'none',
                    cursor: 'pointer',
                    textAlign: 'left',
                    backgroundColor: isActive ? '#eef2ff' : 'transparent',
                    color: isActive ? '#4f46e5' : '#475569',
                    fontWeight: isActive ? '600' : '500',
                    transition: 'all 0.15s ease'
                  }}
                >
                  <Icon size={18} strokeWidth={isActive ? 2.2 : 1.9} />
                  <div>
                    <div style={{ fontSize: '13.5px', lineHeight: '1.2' }}>{item.label}</div>
                    <div style={{ fontSize: '11px', color: isActive ? '#6366f1' : '#94a3b8', fontWeight: '400', marginTop: '2px' }}>
                      {item.desc}
                    </div>
                  </div>
                </button>
              );
            })}
          </nav>
        </div>

        {/* User Footer Card */}
        <div style={{ borderTop: '1px solid #f1f5f9', paddingTop: '14px' }}>
          <div style={{
            display: 'flex',
            alignItems: 'center',
            gap: '10px',
            padding: '10px',
            borderRadius: '10px',
            backgroundColor: '#f8fafc',
            border: '1px solid #e2e8f0',
            marginBottom: '10px'
          }}>
            <div style={{
              width: '34px',
              height: '34px',
              borderRadius: '999px',
              backgroundColor: '#e0e7ff',
              color: '#4338ca',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              fontWeight: '700',
              fontSize: '14px',
              flexShrink: 0
            }}>
              {displayName.charAt(0).toUpperCase()}
            </div>
            <div style={{ overflow: 'hidden' }}>
              <div style={{ fontSize: '13px', fontWeight: '600', color: '#0f172a', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {displayName}
              </div>
              <div style={{ fontSize: '11px', color: '#059669', display: 'flex', alignItems: 'center', gap: '4px', fontWeight: '500' }}>
                <span style={{ width: '6px', height: '6px', borderRadius: '999px', backgroundColor: '#10b981', display: 'inline-block' }} />
                Active Session
              </div>
            </div>
          </div>

          <button
            type="button"
            onClick={handleLogout}
            style={{
              width: '100%',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
              gap: '8px',
              padding: '9px 12px',
              borderRadius: '8px',
              border: '1px solid #fecaca',
              backgroundColor: '#fef2f2',
              color: '#dc2626',
              fontSize: '13px',
              fontWeight: '600',
              cursor: 'pointer'
            }}
          >
            <LogOut size={15} />
            Log Out
          </button>
        </div>
      </aside>

      {/* MAIN WORKSPACE */}
      <div style={{ flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 }}>
        {/* STICKY TOP HEADER */}
        <header style={{
          position: 'sticky',
          top: 0,
          zIndex: 20,
          backgroundColor: 'rgba(255, 255, 255, 0.92)',
          backdropFilter: 'blur(8px)',
          borderBottom: '1px solid #e2e8f0',
          padding: '14px 28px',
          display: 'flex',
          justifyContent: 'space-between',
          alignItems: 'center',
          flexWrap: 'wrap',
          gap: '14px'
        }}>
          <div>
            <h1 style={{ margin: 0, fontSize: '19px', fontWeight: '700', color: '#0f172a' }}>
              {currentNav.label}
            </h1>
            <div style={{ fontSize: '12.5px', color: '#64748b', marginTop: '2px' }}>
              {currentNav.desc} • Real-time Multi-Agent Financial Intelligence
            </div>
          </div>

          {/* Global Preferences Bar */}
          <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexWrap: 'wrap' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', backgroundColor: '#f8fafc', padding: '5px 10px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <Globe size={14} color="#64748b" />
              <select
                value={preferredMarket}
                onChange={(e) => handlePreferenceChange('market', e.target.value)}
                style={{ border: 'none !important', backgroundColor: 'transparent', fontSize: '13px', fontWeight: '600', padding: '2px 4px', cursor: 'pointer' }}
              >
                <option value="NSE">NSE (India)</option>
                <option value="BSE">BSE (India)</option>
                <option value="NASDAQ">NASDAQ (US)</option>
                <option value="NYSE">NYSE (US)</option>
              </select>
            </div>

            <div style={{ display: 'flex', alignItems: 'center', gap: '6px', backgroundColor: '#f8fafc', padding: '5px 10px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
              <Calendar size={14} color="#64748b" />
              <select
                value={preferredPeriod}
                onChange={(e) => handlePreferenceChange('period', e.target.value)}
                style={{ border: 'none !important', backgroundColor: 'transparent', fontSize: '13px', fontWeight: '600', padding: '2px 4px', cursor: 'pointer' }}
              >
                <option value="1 Month">1 Month</option>
                <option value="3 Months">3 Months</option>
                <option value="6 Months">6 Months</option>
                <option value="1 Year">1 Year</option>
                <option value="5 Years">5 Years</option>
              </select>
            </div>

            <button
              type="button"
              onClick={() => setActiveTab('reports')}
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '6px',
                padding: '8px 14px',
                borderRadius: '8px',
                border: 'none',
                backgroundColor: '#4f46e5',
                color: '#ffffff',
                fontSize: '13px',
                fontWeight: '600',
                cursor: 'pointer',
                boxShadow: '0 2px 6px rgba(79, 70, 229, 0.25)'
              }}
            >
              <Sparkles size={14} />
              Generate Report
            </button>
          </div>
        </header>

        {/* CONTENT AREA */}
        <main style={{ padding: '24px 28px 48px', maxWidth: '1360px', width: '100%', margin: '0 auto', display: 'flex', flexDirection: 'column', gap: '22px' }}>

          {/* TAB 1: COMMAND CENTER (OVERVIEW + SUPERVISOR) */}
          {activeTab === 'overview' && (
            <>
              {/* KPI Summary Strip */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: '16px' }}>
                <div style={cardStyle}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: '#64748b', fontSize: '12.5px', fontWeight: '600' }}>
                    <span>Active Market</span>
                    <Globe size={16} color="#4f46e5" />
                  </div>
                  <div style={{ fontSize: '24px', fontWeight: '700', color: '#0f172a', marginTop: '8px' }}>
                    {preferredMarket}
                  </div>
                  <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
                    Horizon: {preferredPeriod}
                  </div>
                </div>

                <div style={cardStyle}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: '#64748b', fontSize: '12.5px', fontWeight: '600' }}>
                    <span>Tracked Watchlist</span>
                    <BookmarkCheck size={16} color="#059669" />
                  </div>
                  <div style={{ fontSize: '24px', fontWeight: '700', color: '#0f172a', marginTop: '8px' }}>
                    {watchlist.length}
                  </div>
                  <div style={{ fontSize: '12px', color: '#059669', marginTop: '4px', fontWeight: '500' }}>
                    Live price feeds active
                  </div>
                </div>

                <div style={cardStyle}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: '#64748b', fontSize: '12.5px', fontWeight: '600' }}>
                    <span>Completed Research</span>
                    <CheckCircle2 size={16} color="#2563eb" />
                  </div>
                  <div style={{ fontSize: '24px', fontWeight: '700', color: '#0f172a', marginTop: '8px' }}>
                    {completedTasks}
                  </div>
                  <div style={{ fontSize: '12px', color: '#64748b', marginTop: '4px' }}>
                    Out of {researchHistory.length} total tasks
                  </div>
                </div>

                <div style={cardStyle}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', color: '#64748b', fontSize: '12.5px', fontWeight: '600' }}>
                    <span>AI Agents Online</span>
                    <Activity size={16} color="#7c3aed" />
                  </div>
                  <div style={{ fontSize: '24px', fontWeight: '700', color: '#0f172a', marginTop: '8px' }}>
                    7 Agents
                  </div>
                  <div style={{ fontSize: '12px', color: '#7c3aed', marginTop: '4px', fontWeight: '500' }}>
                    LangGraph Supervisor Ready
                  </div>
                </div>
              </div>

              {/* Quick Navigation Shortcuts */}
              <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '12px' }}>
                {[
                  { label: 'Explore Stock Charts', tab: 'market', color: '#2563eb', bg: '#eff6ff' },
                  { label: 'Run Fundamental & Risk', tab: 'fundamentals', color: '#059669', bg: '#ecfdf5' },
                  { label: 'Check News & Sentiment', tab: 'news', color: '#d97706', bg: '#fffbeb' },
                  { label: 'View Saved PDF Reports', tab: 'reports', color: '#4f46e5', bg: '#eef2ff' },
                ].map((q) => (
                  <button
                    key={q.tab}
                    type="button"
                    onClick={() => setActiveTab(q.tab)}
                    style={{
                      display: 'flex',
                      justifyContent: 'space-between',
                      alignItems: 'center',
                      padding: '13px 16px',
                      borderRadius: '12px',
                      border: '1px solid #e2e8f0',
                      backgroundColor: '#ffffff',
                      color: '#0f172a',
                      fontSize: '13.5px',
                      fontWeight: '600',
                      cursor: 'pointer'
                    }}
                  >
                    <span>{q.label}</span>
                    <span style={{ backgroundColor: q.bg, color: q.color, padding: '4px', borderRadius: '6px', display: 'flex' }}>
                      <ArrowUpRight size={15} />
                    </span>
                  </button>
                ))}
              </div>

              {/* MODULE 7: Supervisor Agent Command Center */}
              <SupervisorResearchPanel defaultMarket={preferredMarket} />
            </>
          )}

          {/* TAB 2: MARKET DATA, CHARTS, TECHNICALS & ML */}
          {activeTab === 'market' && (
            <>
              <div style={cardStyle}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '8px' }}>
                  <div>
                    <h3 style={{ margin: 0, fontSize: '17px', fontWeight: '700', color: '#0f172a', display: 'flex', alignItems: 'center', gap: '8px' }}>
                      <BarChart3 size={18} color="#4f46e5" />
                      Stock Search & Market Data Explorer
                    </h3>
                    <p style={{ margin: '3px 0 0', fontSize: '13px', color: '#64748b' }}>
                      Search any company by name or ticker to inspect historical OHLCV, interactive charts, and financial statements.
                    </p>
                  </div>
                </div>

                <form onSubmit={handleSearchStocks} style={{ display: 'flex', gap: '10px', marginBottom: '16px' }}>
                  <div style={{ flex: 1, position: 'relative' }}>
                    <input
                      type="text"
                      placeholder="Search by company name or ticker (e.g. Reliance, TCS, Apple)..."
                      value={searchQuery}
                      onChange={(e) => setSearchQuery(e.target.value)}
                      style={{ width: '100%', padding: '10px 14px', fontSize: '14px' }}
                    />
                  </div>
                  <button
                    type="submit"
                    disabled={isSearching}
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '6px',
                      backgroundColor: '#4f46e5',
                      color: '#ffffff',
                      border: 'none',
                      padding: '10px 20px',
                      borderRadius: '8px',
                      fontWeight: '600',
                      fontSize: '14px',
                      cursor: 'pointer'
                    }}
                  >
                    <Search size={15} />
                    {isSearching ? 'Searching...' : 'Search'}
                  </button>
                </form>

                {marketError && (
                  <div style={{ backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#b91c1c', padding: '10px 14px', borderRadius: '8px', fontSize: '13px', marginBottom: '16px' }}>
                    {marketError}
                  </div>
                )}

                {searchResults.length > 0 && (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(220px, 1fr))', gap: '10px', marginBottom: '20px' }}>
                    {searchResults.map((res) => (
                      <div key={res.symbol} style={{
                        border: '1px solid #e2e8f0',
                        borderRadius: '10px',
                        padding: '12px',
                        backgroundColor: '#f8fafc',
                        display: 'flex',
                        flexDirection: 'column',
                        justifyContent: 'space-between',
                        gap: '10px'
                      }}>
                        <div>
                          <div style={{ fontWeight: '700', color: '#0f172a', fontSize: '14px' }}>{res.symbol}</div>
                          <div style={{ color: '#475569', fontSize: '12px', marginTop: '2px' }}>{res.name}</div>
                          <div style={{ color: '#94a3b8', fontSize: '11px', marginTop: '2px' }}>Exchange: {res.exchange || 'N/A'}</div>
                        </div>
                        <button
                          type="button"
                          onClick={() => handleLoadMarketData(res.symbol)}
                          style={{
                            backgroundColor: '#eef2ff',
                            color: '#4f46e5',
                            border: '1px solid #c7d2fe',
                            padding: '6px 10px',
                            borderRadius: '6px',
                            fontSize: '12px',
                            fontWeight: '600',
                            cursor: 'pointer'
                          }}
                        >
                          Load Market Data
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {isLoadingMarketData && (
                  <div style={{ padding: '24px', textAlign: 'center', color: '#64748b', fontSize: '14px' }}>
                    Fetching historical OHLCV, company profile, and financial statements...
                  </div>
                )}

                {marketData && !isLoadingMarketData && (
                  <div style={{ border: '1px solid #e2e8f0', borderRadius: '12px', padding: '20px', backgroundColor: '#ffffff' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '12px', borderBottom: '1px solid #f1f5f9', paddingBottom: '14px', marginBottom: '16px' }}>
                      <div>
                        <h4 style={{ margin: 0, fontSize: '18px', fontWeight: '700', color: '#0f172a' }}>
                          {marketData.profile.company_name} <span style={{ color: '#4f46e5' }}>({marketData.metadata.resolved_symbol})</span>
                        </h4>
                        <div style={{ fontSize: '13px', color: '#64748b', marginTop: '4px' }}>
                          {marketData.profile.sector || 'N/A'} • {marketData.profile.industry || 'N/A'} • Market Cap: <strong>{formatNumber(marketData.profile.market_cap)} {marketData.profile.currency}</strong>
                        </div>
                      </div>
                      <div style={{ textAlign: 'right', fontSize: '12px', color: '#64748b' }}>
                        <div>Source: <strong>{marketData.metadata.source}</strong></div>
                        <div>Retrieved: {new Date(marketData.metadata.retrieved_at).toLocaleString()}</div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap', marginBottom: '20px' }}>
                      <span style={{ backgroundColor: '#ecfdf5', color: '#065f46', padding: '4px 10px', borderRadius: '999px', fontSize: '12px', fontWeight: '600' }}>
                        Valid OHLCV Rows: {marketData.validation.total_rows_clean}
                      </span>
                      <span style={{ backgroundColor: '#f1f5f9', color: '#475569', padding: '4px 10px', borderRadius: '999px', fontSize: '12px' }}>
                        Duplicates Removed: {marketData.validation.duplicate_dates_removed}
                      </span>
                      <span style={{ backgroundColor: '#f1f5f9', color: '#475569', padding: '4px 10px', borderRadius: '999px', fontSize: '12px' }}>
                        Missing Dropped: {marketData.validation.missing_values_dropped}
                      </span>
                    </div>

                    <h5 style={{ margin: '0 0 10px 0', color: '#334155', fontSize: '14px', fontWeight: '600' }}>
                      Historical Closing Price ({marketData.metadata.period})
                    </h5>
                    <div style={{ width: '100%', height: 290, marginBottom: '24px' }}>
                      <ResponsiveContainer width="100%" height="100%">
                        <AreaChart data={marketData.ohlcv} margin={{ top: 10, right: 20, left: 0, bottom: 0 }}>
                          <defs>
                            <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
                              <stop offset="5%" stopColor="#4f46e5" stopOpacity={0.28} />
                              <stop offset="95%" stopColor="#4f46e5" stopOpacity={0} />
                            </linearGradient>
                          </defs>
                          <CartesianGrid strokeDasharray="3 3" stroke="#f1f5f9" />
                          <XAxis dataKey="date" tick={{ fontSize: 11, fill: '#64748b' }} minTickGap={30} />
                          <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11, fill: '#64748b' }} tickFormatter={(val) => val.toFixed(0)} />
                          <Tooltip
                            formatter={(value) => [`${Number(value).toFixed(2)} ${marketData.profile.currency}`, 'Close']}
                            labelStyle={{ color: '#0f172a', fontWeight: '600' }}
                          />
                          <Area type="monotone" dataKey="close" stroke="#4f46e5" strokeWidth={2.2} fillOpacity={1} fill="url(#priceGradient)" />
                        </AreaChart>
                      </ResponsiveContainer>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(320px, 1fr))', gap: '20px' }}>
                      <div>
                        <h5 style={{ margin: '0 0 10px 0', color: '#334155', fontSize: '14px', fontWeight: '600' }}>
                          Recent OHLCV (Last 10 Days)
                        </h5>
                        <div style={{ overflowX: 'auto' }}>
                          <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '12.5px', textAlign: 'right' }}>
                            <thead>
                              <tr style={{ backgroundColor: '#f8fafc', borderBottom: '1px solid #e2e8f0', color: '#475569' }}>
                                <th style={{ padding: '8px', textAlign: 'left' }}>Date</th>
                                <th style={{ padding: '8px' }}>Open</th>
                                <th style={{ padding: '8px' }}>High</th>
                                <th style={{ padding: '8px' }}>Low</th>
                                <th style={{ padding: '8px' }}>Close</th>
                              </tr>
                            </thead>
                            <tbody>
                              {marketData.ohlcv.slice(-10).reverse().map((row) => (
                                <tr key={row.date} style={{ borderBottom: '1px solid #f1f5f9' }}>
                                  <td style={{ padding: '8px', textAlign: 'left', fontWeight: '500' }}>{row.date}</td>
                                  <td style={{ padding: '8px' }}>{row.open.toFixed(2)}</td>
                                  <td style={{ padding: '8px' }}>{row.high.toFixed(2)}</td>
                                  <td style={{ padding: '8px' }}>{row.low.toFixed(2)}</td>
                                  <td style={{ padding: '8px', fontWeight: '600', color: '#0f172a' }}>{row.close.toFixed(2)}</td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>

                      <div>
                        <h5 style={{ margin: '0 0 10px 0', color: '#334155', fontSize: '14px', fontWeight: '600' }}>
                          Financial Statements
                        </h5>
                        <div style={{ display: 'flex', gap: '8px', marginBottom: '12px', flexWrap: 'wrap' }}>
                          {[
                            { key: 'income_statement', label: 'Income' },
                            { key: 'balance_sheet', label: 'Balance Sheet' },
                            { key: 'cash_flow', label: 'Cash Flow' }
                          ].map((tab) => (
                            <button
                              key={tab.key}
                              type="button"
                              onClick={() => setActiveFinTab(tab.key)}
                              style={{
                                padding: '6px 12px',
                                borderRadius: '8px',
                                fontSize: '12px',
                                fontWeight: '600',
                                cursor: 'pointer',
                                border: activeFinTab === tab.key ? '1px solid #4f46e5' : '1px solid #cbd5e1',
                                backgroundColor: activeFinTab === tab.key ? '#eef2ff' : '#ffffff',
                                color: activeFinTab === tab.key ? '#4f46e5' : '#475569'
                              }}
                            >
                              {tab.label}
                            </button>
                          ))}
                        </div>
                        {renderFinancialTable()}
                      </div>
                    </div>
                  </div>
                )}
              </div>

              <TechnicalPanel defaultMarket={preferredMarket} />
              <MLPredictionPanel defaultMarket="NSE" />
            </>
          )}

          {/* TAB 3: FUNDAMENTALS & RISK */}
          {activeTab === 'fundamentals' && (
            <>
              <FundamentalPanel defaultMarket={preferredMarket} />
              <RiskAnalysisPanel defaultMarket={preferredMarket} />
            </>
          )}

          {/* TAB 4: NEWS & SENTIMENT */}
          {activeTab === 'news' && (
            <NewsSentimentPanel defaultMarket={preferredMarket} />
          )}

          {/* TAB 5: WATCHLISTS & LANGGRAPH ALERTS */}
          {activeTab === 'watchlists' && (
            <>
              <div style={cardStyle}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px', flexWrap: 'wrap', gap: '10px' }}>
                  <div>
                    <h3 style={{ margin: 0, fontSize: '17px', fontWeight: '700', color: '#0f172a' }}>
                      Quick Live Watchlist
                    </h3>
                    <p style={{ margin: '3px 0 0', fontSize: '13px', color: '#64748b' }}>
                      Track live prices and launch instant market data or LangGraph research tasks.
                    </p>
                  </div>
                </div>

                <form onSubmit={handleAddStock} style={{ display: 'flex', gap: '10px', marginBottom: '18px' }}>
                  <input
                    type="text"
                    placeholder="Add symbol e.g. AAPL, RELIANCE.NS, TCS.NS"
                    value={newStock}
                    onChange={(e) => setNewStock(e.target.value.toUpperCase())}
                    style={{ flex: 1, padding: '10px 14px', fontSize: '14px' }}
                  />
                  <button
                    type="submit"
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      gap: '6px',
                      backgroundColor: '#4f46e5',
                      color: '#ffffff',
                      border: 'none',
                      padding: '10px 18px',
                      borderRadius: '8px',
                      fontWeight: '600',
                      fontSize: '14px',
                      cursor: 'pointer'
                    }}
                  >
                    <Plus size={16} />
                    Add Stock
                  </button>
                </form>

                {watchlist.length > 0 ? (
                  <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fill, minmax(290px, 1fr))', gap: '12px' }}>
                    {watchlist.map((item) => {
                      const liveData = stockDetails[item.stock_symbol];
                      return (
                        <div key={item.id} style={{
                          backgroundColor: '#f8fafc',
                          border: '1px solid #e2e8f0',
                          padding: '16px',
                          borderRadius: '12px',
                          display: 'flex',
                          flexDirection: 'column',
                          justifyContent: 'space-between',
                          gap: '12px'
                        }}>
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '10px' }}>
                            <div>
                              <div style={{ fontWeight: '700', color: '#0f172a', fontSize: '15px' }}>{item.stock_symbol}</div>
                              <div style={{ color: '#64748b', fontSize: '12.5px', marginTop: '2px' }}>
                                {liveData ? liveData.company_name : 'Fetching quote...'}
                              </div>
                            </div>
                            <div style={{ textAlign: 'right' }}>
                              {liveData ? (
                                <div style={{ fontWeight: '700', color: '#059669', fontSize: '16px' }}>
                                  {liveData.current_price.toFixed(2)}{' '}
                                  <span style={{ fontSize: '11px', color: '#64748b', fontWeight: '500' }}>{liveData.currency}</span>
                                </div>
                              ) : (
                                <div style={{ color: '#94a3b8', fontSize: '13px' }}>--</div>
                              )}
                            </div>
                          </div>

                          <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap', borderTop: '1px solid #e2e8f0', paddingTop: '10px' }}>
                            <button
                              type="button"
                              onClick={() => handleLoadMarketData(item.stock_symbol)}
                              style={{
                                display: 'flex', alignItems: 'center', gap: '4px',
                                backgroundColor: '#ecfdf5', border: '1px solid #a7f3d0', color: '#059669',
                                fontSize: '12px', padding: '5px 10px', borderRadius: '6px', cursor: 'pointer', fontWeight: '600'
                              }}
                            >
                              <LineChart size={13} />
                              Chart
                            </button>
                            <button
                              type="button"
                              onClick={() => handleLaunchResearch(item.stock_symbol)}
                              style={{
                                display: 'flex', alignItems: 'center', gap: '4px',
                                backgroundColor: '#eef2ff', border: '1px solid #c7d2fe', color: '#4f46e5',
                                fontSize: '12px', padding: '5px 10px', borderRadius: '6px', cursor: 'pointer', fontWeight: '600'
                              }}
                            >
                              <Play size={13} />
                              Research
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteStock(item.id)}
                              style={{
                                marginLeft: 'auto',
                                display: 'flex', alignItems: 'center', gap: '4px',
                                backgroundColor: '#fef2f2', border: '1px solid #fecaca', color: '#dc2626',
                                fontSize: '12px', padding: '5px 8px', borderRadius: '6px', cursor: 'pointer', fontWeight: '600'
                              }}
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <div style={{ color: '#64748b', fontSize: '13.5px', fontStyle: 'italic' }}>
                    No stocks in your quick watchlist yet.
                  </div>
                )}
              </div>

              <LangGraphWatchlistPanel defaultMarket={preferredMarket} />
            </>
          )}

          {/* TAB 6: REPORTS & HISTORY */}
          {activeTab === 'reports' && (
            <>
              <ResearchReportPanel defaultMarket={preferredMarket} />
              <ResearchHistoryPanel />
            </>
          )}
        </main>
      </div>
    </div>
  );
}

export default Dashboard;