import React, { useState, useEffect } from 'react';
import Register from './Register';
import Login from './Login';
import ResearchDashboard from './ResearchDashboard';
import StockensLogo from './StockensLogo';

function App() {
  const [authMode, setAuthMode] = useState('login');
  const [theme, setTheme] = useState(() => {
    const saved = localStorage.getItem('stockens_theme');
    return saved === 'dark' || saved === 'light' ? saved : 'light';
  });

  const [token, setToken] = useState(() => {
    const params = new URLSearchParams(window.location.search);
    const urlToken = params.get('token');
    if (urlToken) {
      localStorage.setItem('token', urlToken);
      window.history.replaceState({}, document.title, window.location.pathname);
      return urlToken;
    }
    return localStorage.getItem('token');
  });

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('stockens_theme', theme);
  }, [theme]);

  const toggleTheme = () => {
    setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'));
  };

  const handleLogout = () => {
    localStorage.removeItem('token');
    setToken(null);
  };

  if (token) {
    return (
      <ResearchDashboard
        onLogout={handleLogout}
        theme={theme}
        onToggleTheme={toggleTheme}
      />
    );
  }

  return (
    <div className="auth-page">
      {/* Brand Header */}
      <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem', marginBottom: '1.5rem' }}>
        <StockensLogo size={46} />
        <div>
          <div style={{ color: '#ffffff', fontWeight: 800, fontSize: '1.45rem', letterSpacing: '-0.02em', lineHeight: 1.1 }}>
            Stockens
          </div>
          <div style={{ color: 'rgba(255, 255, 255, 0.82)', fontSize: '0.82rem', fontWeight: 600 }}>
            Multi-Agent Equity Lab
          </div>
        </div>
      </div>

      {/* Auth Card */}
      <div className="auth-card">
        <div className="auth-tabs">
          <button
            type="button"
            className={`auth-tab-btn ${authMode === 'login' ? 'active' : ''}`}
            onClick={() => setAuthMode('login')}
          >
            Sign In
          </button>
          <button
            type="button"
            className={`auth-tab-btn ${authMode === 'register' ? 'active' : ''}`}
            onClick={() => setAuthMode('register')}
          >
            Register
          </button>
        </div>

        {authMode === 'login' ? (
          <Login onLoginSuccess={() => setToken(localStorage.getItem('token'))} />
        ) : (
          <Register />
        )}
      </div>

      <div style={{ marginTop: '1.15rem', display: 'flex', alignItems: 'center', gap: '0.75rem', color: 'rgba(255,255,255,0.85)', fontSize: '0.82rem' }}>
        <button
          type="button"
          onClick={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
          style={{ background: 'none', border: 'none', color: '#ffffff', fontWeight: 700, cursor: 'pointer', textDecoration: 'underline' }}
        >
          {authMode === 'login' ? "Don't have an account? Register" : 'Already have an account? Sign In'}
        </button>
        <span>•</span>
        <button
          type="button"
          onClick={toggleTheme}
          style={{ background: 'rgba(255,255,255,0.14)', border: '1px solid rgba(255,255,255,0.28)', color: '#ffffff', padding: '0.25rem 0.65rem', borderRadius: '999px', fontSize: '0.75rem', fontWeight: 600, cursor: 'pointer' }}
        >
          {theme === 'dark' ? '☀️ Light' : '🌙 Dark'}
        </button>
      </div>
    </div>
  );
}

export default App;