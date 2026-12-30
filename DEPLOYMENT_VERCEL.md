# Vercel Deployment Guide (Frontend, Backend & Serverless PostgreSQL)

## 1. Architecture Overview
- **Frontend (React + Vite)**: Configured via [`frontend/vercel.json`](frontend/vercel.json) with SPA fallback rewrites and HTTPS security headers.
- **Backend (FastAPI)**: Exposed for Vercel Python Serverless at [`api/index.py`](api/index.py) + root [`vercel.json`](vercel.json), automatically resolving Vercel `POSTGRES_URL` / `DATABASE_URL`, enforcing HTTPS, structured logging, security headers, and strict CORS.
- **Database (PostgreSQL)**: Compatible with **Vercel Postgres** or **Neon Serverless Postgres** (`postgresql+psycopg2://...` or `postgres://...`, normalized automatically in `backend/app/config.py`).

> **Note on Serverless ML Bundle Size**: Vercel Python Serverless Functions enforce a 250 MB unzipped size cap, so [`backend/requirements-vercel.txt`](backend/requirements-vercel.txt) omits `tensorflow`. Agents automatically fall back to the bundled scikit-learn `.joblib` models on Vercel Serverless. If you require full TensorFlow Keras runtime in production, deploy the container in [`backend/Dockerfile`](backend/Dockerfile) on Render/Railway/Cloud Run and point `VITE_API_URL` on Vercel Frontend to that HTTPS API URL.

## 2. Environment Variables (Never Commit `.env` Files)
Configure these in **Vercel Project Settings → Environment Variables**:

### Backend / Full-Stack Project
| Variable | Required Value (Production) |
|---|---|
| `ENVIRONMENT` | `production` |
| `POSTGRES_URL` / `DATABASE_URL` | `postgresql://user:pass@host/neondb?sslmode=require` |
| `SECRET_KEY` | Random 64-char hex (`python -c "import secrets; print(secrets.token_hex(32))"`) |
| `FORCE_HTTPS` | `true` |
| `SESSION_COOKIE_SECURE` | `true` |
| `ALLOWED_ORIGINS` | `https://your-app.vercel.app` |
| `ALLOWED_ORIGIN_REGEX` | `https://.*\.vercel\.app` |
| `LOG_LEVEL` | `INFO` |
| Optional API Keys | `OPENAI_API_KEY`, `GEMINI_API_KEY`, `ALPHA_VANTAGE_API_KEY`, `FINNHUB_API_KEY`, `NEWS_API_KEY`, `GOOGLE_CLIENT_ID` |

### Frontend Project (`frontend/` Root Directory)
| Variable | Required Value (Production) |
|---|---|
| `VITE_API_URL` | `/api` (if unified root Vercel deployment) or `https://your-backend-domain/api` |
| `VITE_GOOGLE_CLIENT_ID` | Your Google OAuth Client ID (optional) |

## 3. Deploy Using Vercel CLI
```bash
# Install Vercel CLI locally if not installed globally
npm i -g vercel

# Authenticate with your Vercel account (browser OAuth)
vercel login

# Option A: Deploy unified Full-Stack (Frontend + /api/index.py) from repo root
vercel --prod

# Option B: Deploy Frontend-only from frontend/
cd frontend
vercel --prod
```
