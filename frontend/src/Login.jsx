import React, { useState } from 'react';

const API_BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8001';

export default function Login({ onLoginSuccess }) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [message, setMessage] = useState('');

  const handleLogin = async (e) => {
    e.preventDefault();
    setMessage('');

    try {
      const formData = new URLSearchParams();
      formData.append('username', email);
      formData.append('password', password);

      const response = await fetch(`${API_BASE}/login`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
        body: formData,
      });

      const data = await response.json();

      if (response.ok) {
        localStorage.setItem('token', data.access_token);
        if (onLoginSuccess) {
          onLoginSuccess();
        }
        setMessage('Success! JWT token stored in localStorage.');
      } else {
        const errorText =
          typeof data.detail === 'string'
            ? data.detail
            : JSON.stringify(data.detail || 'Login failed');
        setMessage(`Error: ${errorText}`);
      }
    } catch (err) {
      setMessage('Error: Could not connect to server');
    }
  };

  return (
    <div style={{ textAlign: 'left' }}>
      <h2 style={{ margin: '0 0 0.25rem 0', fontSize: '1.3rem', fontWeight: 800, color: 'var(--text-main)' }}>
        Welcome Back
      </h2>
      <p style={{ margin: '0 0 1.25rem 0', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
        Sign in to access your multi-agent stock research workspace.
      </p>

      <form onSubmit={handleLogin}>
        <div style={{ marginBottom: '0.9rem' }}>
          <label style={{ display: 'block', marginBottom: '0.35rem', fontSize: '0.82rem', fontWeight: 700, color: 'var(--text-main)' }}>
            Email Address
          </label>
          <input
            type="email"
            className="auth-input"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </div>
        <div style={{ marginBottom: '1.15rem' }}>
          <label style={{ display: 'block', marginBottom: '0.35rem', fontSize: '0.82rem', fontWeight: 700, color: 'var(--text-main)' }}>
            Password
          </label>
          <input
            type="password"
            className="auth-input"
            placeholder="••••••••"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </div>
        <button
          type="submit"
          style={{
            width: '100%',
            padding: '0.75rem',
            background: 'linear-gradient(135deg, #4f46e5 0%, #6366f1 100%)',
            color: '#ffffff',
            border: 'none',
            borderRadius: '10px',
            cursor: 'pointer',
            fontWeight: 700,
            fontSize: '0.92rem',
            boxShadow: '0 6px 14px rgba(79, 70, 229, 0.3)'
          }}
        >
          Sign In to Workspace →
        </button>
      </form>

      <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem', margin: '1rem 0', color: 'var(--text-faint)', fontSize: '0.75rem', fontWeight: 600 }}>
        <div style={{ flex: 1, height: '1px', background: 'var(--border-soft)' }} />
        <span>or continue with</span>
        <div style={{ flex: 1, height: '1px', background: 'var(--border-soft)' }} />
      </div>

      <button
        type="button"
        onClick={() => (window.location.href = `${API_BASE}/auth/google/login`)}
        style={{
          width: '100%',
          padding: '0.7rem',
          background: 'var(--bg-surface)',
          color: 'var(--text-main)',
          border: '1px solid var(--border-soft)',
          borderRadius: '10px',
          cursor: 'pointer',
          fontWeight: 700,
          fontSize: '0.88rem',
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          gap: '0.5rem'
        }}
      >
        <span style={{ color: '#4285F4', fontWeight: 800 }}>G</span>
        <span>Sign in with Google</span>
      </button>

      {message && (
        <p style={{ marginTop: '0.9rem', fontSize: '0.82rem', fontWeight: 700, textAlign: 'center', color: message.startsWith('Error') ? '#e11d48' : '#059669' }}>
          {message}
        </p>
      )}
    </div>
  );
}