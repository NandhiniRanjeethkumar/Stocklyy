# Deployment, Security & Evaluation Guide (Module 10)

## 1. Architecture Overview

- **Frontend:** React + Vite SPA served by Nginx (`frontend/Dockerfile`, `frontend/nginx.conf`). Proxies `/api/*` to the FastAPI backend on the same origin.
- **Backend:** FastAPI + LangGraph Multi-Agent Supervisor (`backend/Dockerfile`, `uvicorn app.main:app --proxy-headers`).
- **Database:** PostgreSQL 16 (`docker-compose.yml` `db` service with persistent `pgdata` volume and `pg_isready` healthcheck).

---

## 2. Environment Variables & Secret Protection

All secrets and credentials are loaded exclusively from environment variables (`backend/app/config.py`):

- Never commit `.env` files (excluded via `.gitignore`).
- Copy `backend/.env.example` to `backend/.env` and configure:
  - `JWT_SECRET`: random URL-safe string >= 32 chars (`python -c "import secrets; print(secrets.token_urlsafe(48))"`).
  - `DATABASE_URL`: PostgreSQL connection string.
  - `SEC_USER_AGENT`: `"Your Name your@email.com"` for SEC EDGAR access.
  - Optional OAuth credentials: `GOOGLE_CLIENT_ID/SECRET`, `MICROSOFT_CLIENT_ID/SECRET`, `X_CLIENT_ID/SECRET`.
  - Optional SMTP reset settings: `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM`.

---

## 3. HTTPS, CORS, Security Headers & Access Controls

In production behind a TLS reverse proxy (Caddy, Nginx + Certbot, AWS ALB, or Cloudflare):

1. Set production env flags in `backend/.env`:
   ```env
   ENVIRONMENT=production
   COOKIE_SECURE=true
   COOKIE_SAMESITE=lax
   FORCE_HTTPS=true
   CORS_ORIGINS=https://your-domain.example
   PUBLIC_URL=https://your-domain.example
   LOG_LEVEL=INFO
   ```
2. **CORS:** Wildcard `*` is rejected by `config.py` because `allow_credentials=True` requires explicit trusted origins.
3. **Security Middleware (`backend/app/main.py`):**
   - Adds `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, and `Permissions-Policy`.
   - Emits `Strict-Transport-Security: max-age=31536000; includeSubDomains` when `COOKIE_SECURE=true` or HTTPS is active.
   - Structured access logging (`req_id`, `method`, `path`, `status`, `duration_ms`, `client`) without logging passwords, cookies, or tokens.
4. **Access Controls:**
   - HttpOnly JWT cookies + double-submit `X-CSRF-Token` validation on state-changing requests (`POST`/`PUT`/`PATCH`/`DELETE`).
   - Strict row-level `user_id` ownership filtering across all `/api/research`, `/api/watchlist`, `/api/preferences`, and `/api/market/retrievals` queries.

---

## 4. Full-Stack Deployment on Vercel (Frontend + FastAPI Backend)

This repository is configured to run **both** the React/Vite frontend (`frontend/`) and the FastAPI backend (`api/index.py` → `backend/app/main.py`) in a **single Vercel project** using root [vercel.json](vercel.json) and root [requirements.txt](requirements.txt).

### Step 1: Attach a PostgreSQL Database (Neon / Vercel Storage)
Vercel serverless functions have an ephemeral filesystem, so connect an external PostgreSQL database:
1. In your Vercel Project → **Storage** tab → **Connect Database** → create a **Neon Postgres** database (or create one at neon.tech / supabase.com).
2. Vercel automatically injects `POSTGRES_URL` / `DATABASE_URL` (both are supported and normalized automatically in `backend/app/config.py`).

### Step 2: Import Repo & Configure Vercel Environment Variables
1. In Vercel, click **Add New → Project** and import `Aklesh1206/Stock-Analyst`.
2. Keep **Root Directory** as `.` (project root) so Vercel detects both `vercel.json` and `api/index.py`.
3. Add these **Environment Variables** in Vercel Project Settings:
   - `VERCEL_SUPPORT_LARGE_FUNCTIONS` = `1` *(enables Vercel Large Functions up to 5 GB on Fluid compute for `pandas`, `numpy`, `scikit-learn`, `langgraph`, `yfinance`, and `fpdf2`)*
   - `JWT_SECRET` = random URL-safe string >= 32 characters (`python -c "import secrets; print(secrets.token_urlsafe(48))"`)
   - `DATABASE_URL` = your PostgreSQL connection string *(optional if Vercel Neon Storage already set `POSTGRES_URL`)*
   - `COOKIE_SECURE` = `true`
   - `COOKIE_SAMESITE` = `lax`
   - `ENVIRONMENT` = `production`
   - `PUBLIC_URL` = `https://your-app.vercel.app` *(optional; auto-detected from `VERCEL_PROJECT_PRODUCTION_URL` / `VERCEL_URL`)*
   - `SEC_USER_AGENT` = `Your Name you@example.com` *(optional, enables SEC EDGAR fundamentals)*
   - `GOOGLE_CLIENT_ID` & `GOOGLE_CLIENT_SECRET` *(optional, for Google Sign-In)*
   - Leave `VITE_API_URL` **unset** (same-origin `/api/*` routing works directly on your Vercel domain with first-party cookies).

### Step 3: Google OAuth Callback URI (If Using Google Sign-In)
In Google Cloud Console → **Credentials** → OAuth Client ID → **Authorized redirect URIs**, add:
- `https://your-app.vercel.app/api/auth/oauth/google/callback`

### Alternative: Split Vercel Frontend + Render Backend
If you prefer a persistent container without serverless cold starts or timeouts, deploy `backend/` + PostgreSQL via `render.yaml` on Render and point `vercel.json` `/api/:path*` rewrites at your Render URL.

---

## 5. Full-Stack Docker Deployment

```bash
# 1. Create backend/.env from backend/.env.example and set JWT_SECRET
cp backend/.env.example backend/.env

# 2. Build and start PostgreSQL, FastAPI backend, and Nginx frontend
docker compose up --build -d

# 3. Verify health
curl http://127.0.0.1:8080/api/health
```

- Database only (for local Vite + Uvicorn dev): `docker compose up -d db`

---

## 6. Testing & Evaluation Suite

Run the full backend verification suite (API endpoints, independent financial reference math, LangGraph routing, retries, citation verification, metrics, and security headers):

```bash
cd backend
.venv/Scripts/pytest -v
```

Build and type-check the frontend:

```bash
cd frontend
npx tsc --noEmit && npm run build
```

Runtime evaluation metrics are available per authenticated user at `GET /api/research/metrics` (`completion_rate_pct`, `avg_response_time_ms`, `p95_response_time_ms`, `avg_cost_per_report_usd`, `citation_pass_rate_pct`).
