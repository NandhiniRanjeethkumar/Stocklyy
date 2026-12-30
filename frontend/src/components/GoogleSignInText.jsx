import React, { useState } from 'react';
import { useAuth } from '../context/AuthContext';
import { useNavigate } from 'react-router-dom';
import { AlertCircle } from 'lucide-react';

function waitForGoogleOAuth(timeoutMs = 3000) {
  return new Promise((resolve) => {
    if (window.google?.accounts?.oauth2) {
      resolve(true);
      return;
    }

    // Dynamically ensure Google Identity Services script tag exists
    if (!document.querySelector('script[src*="accounts.google.com/gsi/client"]')) {
      const script = document.createElement('script');
      script.src = 'https://accounts.google.com/gsi/client';
      script.async = true;
      script.defer = true;
      document.head.appendChild(script);
    }

    const start = Date.now();
    const timer = setInterval(() => {
      if (window.google?.accounts?.oauth2) {
        clearInterval(timer);
        resolve(true);
      } else if (Date.now() - start >= timeoutMs) {
        clearInterval(timer);
        resolve(false);
      }
    }, 100);
  });
}

export default function GoogleSignInText() {
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const { continueWithGoogle } = useAuth();
  const navigate = useNavigate();

  const clientId = (import.meta.env.VITE_GOOGLE_CLIENT_ID || '').trim();

  const handleMainClick = async () => {
    setError('');

    if (!clientId) {
      setError(
        'Google Sign-In is not configured for this deployment (VITE_GOOGLE_CLIENT_ID missing). Add VITE_GOOGLE_CLIENT_ID in Vercel and redeploy, or sign in with email & password.'
      );
      return;
    }

    setLoading(true);
    const sdkReady = await waitForGoogleOAuth(3000);
    if (!sdkReady || !window.google?.accounts?.oauth2) {
      setLoading(false);
      setError(
        'Unable to load Google Sign-In SDK (accounts.google.com). Please allow popups/third-party scripts or try again.'
      );
      return;
    }

    try {
      const tokenClient = window.google.accounts.oauth2.initTokenClient({
        client_id: clientId,
        scope: 'openid email profile',
        prompt: 'select_account',
        callback: async (response) => {
          if (response.error) {
            setError(`Google verification failed: ${response.error_description || response.error}`);
            setLoading(false);
            return;
          }

          if (!response.access_token) {
            setError('Google did not return an OAuth verification token.');
            setLoading(false);
            return;
          }

          try {
            await continueWithGoogle({ credential: response.access_token });
            navigate('/');
          } catch (err) {
            setError(err.response?.data?.detail || 'Backend failed to verify Google credentials.');
          } finally {
            setLoading(false);
          }
        },
        error_callback: (err) => {
          setError(err?.message || 'Google popup closed or blocked before verification completed.');
          setLoading(false);
        },
      });

      tokenClient.requestAccessToken({ prompt: 'select_account' });
    } catch (err) {
      setError(err?.message || 'Failed to launch Google OAuth verification.');
      setLoading(false);
    }
  };

  return (
    <div className="w-full my-3">
      <button
        type="button"
        disabled={loading}
        onClick={handleMainClick}
        className="w-full flex items-center justify-center gap-3 py-2.5 px-4 bg-white hover:bg-slate-100 text-slate-800 font-medium text-sm rounded-xl border border-slate-300 shadow-sm transition active:scale-[0.99] disabled:opacity-60"
      >
        <svg className="w-4 h-4 shrink-0" viewBox="0 0 24 24">
          <path
            fill="#4285F4"
            d="M22.56 12.25c0-.78-.07-1.53-.2-2.25H12v4.26h5.92c-.26 1.37-1.04 2.53-2.21 3.31v2.77h3.57c2.08-1.92 3.28-4.74 3.28-8.09z"
          />
          <path
            fill="#34A853"
            d="M12 23c2.97 0 5.46-.98 7.28-2.66l-3.57-2.77c-.98.66-2.23 1.06-3.71 1.06-2.86 0-5.29-1.93-6.16-4.53H2.18v2.84C3.99 20.53 7.7 23 12 23z"
          />
          <path
            fill="#FBBC05"
            d="M5.84 14.09c-.22-.66-.35-1.36-.35-2.09s.13-1.43.35-2.09V7.06H2.18C1.43 8.55 1 10.22 1 12s.43 3.45 1.18 4.94l2.85-2.22.81-.63z"
          />
          <path
            fill="#EA4335"
            d="M12 5.38c1.62 0 3.06.56 4.21 1.64l3.15-3.15C17.45 2.09 14.97 1 12 1 7.7 1 3.99 3.47 2.18 7.06l3.66 2.84c.87-2.6 3.3-4.52 6.16-4.52z"
          />
        </svg>
        <span className="font-semibold text-slate-800">
          {loading ? 'Verifying with Google...' : 'Sign in with Google'}
        </span>
      </button>

      {error && (
        <div className="mt-2.5 p-2.5 bg-red-950/70 border border-red-800/80 rounded-lg text-red-300 text-xs flex items-start gap-2">
          <AlertCircle size={14} className="shrink-0 mt-0.5" />
          <span>{error}</span>
        </div>
      )}
    </div>
  );
}
