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
  - Optional OAuth credentials: `GOOGLE_CLIENT_ID/SECRET`, `MICROSOFT_CLIENT_ID/SECRET`, `X_CLIENT_ID/SECRET`, `APPLE_*`.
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

## 4. Deploying on Vercel (Recommended Architecture)

Because the backend uses **`pandas`, `numpy`, `scikit-learn`, `yfinance`, `fpdf2`, and `langgraph`** (plus background tasks and PostgreSQL persistence), the cleanest production setup is:

- **Frontend (`frontend/`) → Vercel** (`vercel.json` and `frontend/vercel.json` preconfigured with SPA routing + security headers)
- **Backend (`backend/`) + PostgreSQL → Render (`render.yaml` included) / Railway / Fly.io + Neon**

### Step 1: Deploy Backend + PostgreSQL (e.g., Render Blueprint)
1. Push this repository to GitHub/GitLab.
2. In Render, choose **New → Blueprint** and select this repo (`render.yaml` configures `stock-analyst-api` + PostgreSQL `stock-analyst-db` automatically).
3. Copy your backend URL (e.g. `https://stock-analyst-api.onrender.com`).

### Step 2: Deploy Frontend on Vercel
1. In Vercel, click **Add New → Project** and import your Git repository.
2. **Framework Preset:** `Vite` (Root Directory can stay `.` using root [vercel.json](vercel.json), or `frontend` using [frontend/vercel.json](frontend/vercel.json)).
3. **Recommended (Same-Origin Cookie Proxy — works in Safari & Chrome without third-party cookie issues):**
   - Add an `/api/:path*` rewrite in `vercel.json` (and `frontend/vercel.json` if using `frontend` root):
     ```json
     "rewrites": [
       { "source": "/api/:path*", "destination": "https://stock-analyst-api.onrender.com/api/:path*" },
       { "source": "/((?!api/).*)", "destination": "/index.html" }
     ]
     ```
   - Leave `VITE_API_URL` unset in Vercel, and set on your backend:
     ```env
     PUBLIC_URL=https://your-app.vercel.app
     CORS_ORIGINS=https://your-app.vercel.app
     COOKIE_SECURE=true
     COOKIE_SAMESITE=lax
     ```
4. **Alternative (Separate Domain via `VITE_API_URL`):**
   - Set `VITE_API_URL=https://stock-analyst-api.onrender.com` in Vercel Environment Variables.
   - Set `COOKIE_SAMESITE=none`, `COOKIE_SECURE=true`, and `CORS_ORIGINS=https://your-app.vercel.app` on the backend.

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

## 5. Testing & Evaluation Suite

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
