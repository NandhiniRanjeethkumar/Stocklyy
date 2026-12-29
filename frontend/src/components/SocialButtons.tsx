import React, { useEffect, useState } from "react";
import { api } from "../api";

const BASE = import.meta.env.VITE_API_URL ?? "";

const ICONS: Record<string, React.ReactNode> = {
  google: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path fill="#4285F4" d="M23.5 12.27c0-.85-.08-1.67-.22-2.45H12v4.64h6.46a5.52 5.52 0 0 1-2.4 3.62v3h3.88c2.27-2.09 3.56-5.17 3.56-8.81z" />
      <path fill="#34A853" d="M12 24c3.24 0 5.96-1.07 7.94-2.91l-3.88-3c-1.07.72-2.45 1.15-4.06 1.15-3.12 0-5.77-2.11-6.71-4.94H1.28v3.09A12 12 0 0 0 12 24z" />
      <path fill="#FBBC05" d="M5.29 14.3a7.2 7.2 0 0 1 0-4.6V6.61H1.28a12 12 0 0 0 0 10.78l4.01-3.09z" />
      <path fill="#EA4335" d="M12 4.76c1.76 0 3.34.61 4.58 1.79l3.43-3.43C17.95 1.19 15.24 0 12 0A12 12 0 0 0 1.28 6.61L5.29 9.7C6.23 6.87 8.88 4.76 12 4.76z" />
    </svg>
  ),
  microsoft: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path fill="#F25022" d="M1 1h10.5v10.5H1z" />
      <path fill="#7FBA00" d="M12.5 1H23v10.5H12.5z" />
      <path fill="#00A4EF" d="M1 12.5h10.5V23H1z" />
      <path fill="#FFB900" d="M12.5 12.5H23V23H12.5z" />
    </svg>
  ),
  x: (
    <svg viewBox="0 0 24 24" aria-hidden="true">
      <path fill="currentColor" d="M18.244 2.25h3.308l-7.227 8.26 8.502 11.24H16.17l-5.214-6.817L4.99 21.75H1.68l7.73-8.835L1.254 2.25H8.08l4.713 6.231zm-1.161 17.52h1.833L7.084 4.126H5.117z" />
    </svg>
  ),
};

interface Provider {
  id: string;
  label: string;
  enabled: boolean;
}

const FALLBACK: Provider[] = [{ id: "google", label: "Google", enabled: false }];

interface SocialButtonsProps {
  verb?: string;
  onNotice?: (msg: string) => void;
}

export default function SocialButtons({ verb = "Continue", onNotice }: SocialButtonsProps) {
  const [providers, setProviders] = useState<Provider[]>(FALLBACK);
  const [backendOffline, setBackendOffline] = useState(false);

  useEffect(() => {
    api<Provider[]>("/auth/providers")
      .then((list) => {
        const googleOnly = list.filter((p) => p.id === "google");
        setProviders(googleOnly.length > 0 ? googleOnly : FALLBACK);
        setBackendOffline(false);
      })
      .catch(() => {
        setBackendOffline(true);
      });
  }, []);

  const click = (p: Provider) => {
    if (backendOffline) {
      onNotice?.("Cannot check sign-in providers because the backend server is offline.");
      return;
    }
    if (!p.enabled) {
      onNotice?.(
        `${p.label} sign-in isn't configured on this environment. Add its OAuth Client ID & Secret to backend/.env and restart the backend.`
      );
      return;
    }
    window.location.href = `${BASE}/api/auth/oauth/${p.id}/login`;
  };

  return (
    <div className="social">
      <div className="social-grid">
        {providers.map((p) => (
          <button
            key={p.id}
            type="button"
            className={`btn btn-ghost social-btn ${p.enabled ? "" : "is-off"}`}
            onClick={() => click(p)}
            aria-label={`${verb} with ${p.label}`}
          >
            {ICONS[p.id]}
            <span>{`${verb} with ${p.label}`}</span>
          </button>
        ))}
      </div>
      <div className="divider"><span>or continue with email</span></div>
    </div>
  );
}
