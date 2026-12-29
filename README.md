<div align="center">

<img src="assets/hero.svg" alt="Stock Analyst: multi-agent research platform" width="100%">

<p>
<img alt="Python" src="https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white">
<img alt="FastAPI" src="https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white">
<img alt="LangGraph" src="https://img.shields.io/badge/LangGraph-supervisor-6366F1">
<img alt="React" src="https://img.shields.io/badge/React-18%20%2B%20TypeScript-61DAFB?logo=react&logoColor=black">
<img alt="PostgreSQL" src="https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white">
<img alt="Vercel" src="https://img.shields.io/badge/Deploy-Vercel-000000?logo=vercel&logoColor=white">
<img alt="Tests" src="https://img.shields.io/badge/tests-172%20passing-34d399">
<img alt="License" src="https://img.shields.io/badge/license-MIT-blue">
</p>

**Ask about a stock in plain English. A supervisor plans the work, four agents analyse real market data, and you get one cited, validated report with charts and a PDF.**

[Features](#-features) ·
[How it works](#-how-it-works) ·
[Agents](#-the-four-agents) ·
[Quick start](#-quick-start) ·
[Deploy](#-deploy-on-vercel) ·
[API](#-api) ·
[Limits](#-limits-and-honesty)

</div>

> **Education only.** This is a student project. Reports are not financial advice, and scores come
> from fixed rules plus one small sentiment model, not from predictions.

---

## ✨ Features

**Research**
- 🧭 **Supervisor agent (LangGraph).** Understands a plain-English request, plans the steps, sends work to the agents, retries failed steps, spots conflicting findings and validates the result before writing the report.
- 📈 **Four analysis agents:** Technical, Sentiment, Fundamentals and Risk, each scoring from -1 (bearish) to +1 (bullish).
- 🧾 **Cited reports.** Source links, timestamps and the split between facts and analysis are checked automatically.
- 📄 **PDF export** and interactive charts (price with moving averages, RSI, MACD, risk and fundamentals panels).
- 🧪 **Demo modes** (`recoverable_price_glitch`, `missing_news_feed`) that show how the supervisor recovers from bad data.
- 📊 **Metrics:** completion rate, response time and estimated cost per report.

**Market data**
- 🔎 Search by company name or ticker on **NSE, BSE, NASDAQ and NYSE**.
- 🗂️ OHLCV prices, company profiles, financial statements, news and volatility indexes.
- 🕒 Every dataset records its **source and retrieval time**, and passes data-quality checks (missing values, duplicate dates, inconsistent prices, gaps, extreme moves, stale data).

**Accounts and workspace**
- 🔐 Email and password, plus **Google, Microsoft and X** sign-in.
- 🔁 Forgot-password and reset flow (email by SMTP, or a dev link when SMTP is not set).
- ⭐ Watchlist, search history, saved preferences and a light/dark theme.
- 🛡️ HTTP-only JWT cookie with CSRF protection, security headers, per-user data isolation.

## 🔄 How it works

<img src="assets/pipeline.svg" alt="Pipeline: supervisor understands, plans and routes; four agents run with retries; conflicts are found; the result is validated into a cited report" width="100%">

1. **Understand** - the supervisor turns the request into a company, market, period and intent (comprehensive, technical, fundamental, risk or news focus).
2. **Plan** - it lists the steps, which agents are required or optional, and the retry limit.
3. **Fetch** - prices are collected once and shared with the agents.
4. **Route and retry** - agents run one by one under the supervisor. A failed step is retried up to the limit, then marked unavailable. The other agents still finish.
5. **Find conflicts** - flags cross-agent disagreement, such as one agent strongly bullish while another is bearish.
6. **Validate and synthesize** - scores are combined by weight, with a confidence level and verdict, and the output is checked.
7. **Report** - the text report, charts and PDF are produced, and citations are verified.

## 🤖 The four agents

| Agent | Weight | Looks at | Data |
|---|---:|---|---|
| 📈 **Technical** | 30% | trend (50/200-day averages), MACD, RSI, momentum, 52-week position | Yahoo Finance prices |
| 📰 **Sentiment** | 25% | headline tone over the analysis window | FNSPID, Indian_Financial_News, live Yahoo headlines |
| 🏢 **Fundamentals** | 30% | growth, margins, ROE, debt, cash flow, P/E, P/B, peers, data quality | Yahoo Finance, SEC EDGAR (US) |
| 🛡️ **Risk** | 15% | volatility, drawdown, 1-day VaR, beta, market fear gauge | prices, index, FRED VIX, India VIX |

Rule-based agents add or subtract fixed amounts, so every number in a report traces to a sentence in it.
Sentiment uses a small TF-IDF + logistic-regression model that you train yourself; until then it uses a keyword fallback and says so.
**No LLM provider or API key is needed.**

## 🚀 Quick start

```bash
git clone https://github.com/Aklesh1206/Stock-Analyst.git
cd Stock-Analyst
```

**1. Database** (Docker, or any local PostgreSQL with a `stock_analyst` database)
```bash
docker compose up -d db
```

**2. Backend**
```bash
cd backend
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env          # then set JWT_SECRET (see below)
python -m uvicorn app.main:app --reload --port 8000
```
Tables are created automatically. API docs: http://localhost:8000/docs

**3. Frontend**
```bash
cd frontend
npm install
npm run dev                   # http://localhost:5173
```
Vite proxies `/api` to port 8000, so the browser sees one origin and cookies work.

**Everything in Docker:** `docker compose up --build` starts PostgreSQL, the backend and the Nginx-served frontend.

**Tests:** `cd backend && python -m pytest` - 172 tests using an in-memory database and synthetic market data, so no internet is needed.
**Frontend checks:** `npm run typecheck` and `npm run build`.

### Environment variables

Copy `backend/.env.example` to `backend/.env`. Never commit it.

| Variable | Required | Purpose |
|---|---|---|
| `JWT_SECRET` | yes | 32+ characters. Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `DATABASE_URL` | yes | PostgreSQL connection string (`POSTGRES_URL` is also read) |
| `COOKIE_SECURE`, `COOKIE_SAMESITE` | production | `true` and `lax` behind HTTPS; `false` for local http |
| `ENVIRONMENT`, `FORCE_HTTPS` | production | `production` and `true` behind TLS |
| `PUBLIC_URL`, `CORS_ORIGINS` | production | your site address (auto-detected on Vercel) |
| `SEC_USER_AGENT` | optional | `Your Name your@email.com` to use official SEC filings |
| `GOOGLE_*`, `MICROSOFT_*`, `X_*` | optional | `..._CLIENT_ID` and `..._CLIENT_SECRET` to enable that sign-in button |
| `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_FROM` | optional | send real password-reset emails |

### Optional datasets and the sentiment model

```bash
cd backend
pip install -r requirements-data.txt
python -m scripts.download_data check        # what you have so far
python -m scripts.download_data sentiment    # PhraseBank + FiQA + Twitter financial news
python -m scripts.download_data prices       # Kaggle NIFTY-50 (offline NSE fallback)
python -m scripts.download_data news         # Indian_Financial_News + FNSPID
python -m scripts.train_sentiment            # prints held-out accuracy, saves the model
```
Live prices, fundamentals, VIX and Yahoo headlines need no downloads.

## ☁️ Deploy on Vercel

The React frontend and the FastAPI backend (`api/index.py`) deploy together as one Vercel project, with a hosted PostgreSQL such as Neon.
Step-by-step instructions are in [`DEPLOYMENT.md`](DEPLOYMENT.md). In short:

1. Attach a Neon Postgres database (Vercel **Storage** tab) or paste its connection string into `DATABASE_URL`.
2. Import the repo with Root Directory `.`
3. Add `JWT_SECRET`, `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax` and `ENVIRONMENT=production`.
4. Deploy, then open `/api/health`.

On Vercel the analysis runs inside the request (functions are limited to 60 seconds), and the data cache lives in temporary storage.

## 📡 API

Interactive documentation is at `/docs` when the backend runs.

| Area | Endpoints |
|---|---|
| **Auth** | `POST /api/auth/register` · `login` · `logout` · `forgot-password` · `reset-password` · `GET /api/auth/me` · `GET /api/auth/providers` · `GET /api/auth/oauth/{provider}/login` |
| **Research** | `POST /api/research` · `POST /api/research/orchestrate` (plain-English prompt) · `GET /api/research` · `GET /api/research/{id}` · `GET /api/research/metrics` · `GET /api/research/{id}/chart` · `GET /api/research/{id}/download` · `POST /api/research/export-pdf` |
| **Market data** | `GET /api/market/search` · `/{market}/{ticker}/prices` · `technical` · `profile` · `financials` · `fundamentals` · `news` · `risk` · `GET /api/market/retrievals` |
| **Workspace** | `GET /api/stocks/search` · `GET/POST/DELETE /api/watchlist` · `GET/PUT /api/preferences` |
| **Health** | `GET /api/health` |

## 🗂️ Project layout

```text
.
├── api/index.py             Vercel entry point for the backend
├── backend/
│   ├── app/
│   │   ├── agents/          supervisor (LangGraph), technical, sentiment, fundamentals, risk, report
│   │   ├── analysis/        indicators, fundamentals, risk, news sentiment, PDF report
│   │   ├── data/            prices, company, news, macro, validation, sentiment model
│   │   └── routers/         auth, oauth, research, market_data, stocks, preferences
│   ├── scripts/             download_data, train_sentiment
│   └── tests/               172 tests
├── frontend/src/            React + TypeScript: pages, views, components, hooks
├── docker-compose.yml       PostgreSQL + backend + Nginx frontend
├── vercel.json              build, rewrites and security headers
└── DEPLOYMENT.md
```

## ⚖️ Limits and honesty

- Scores are fixed rules with the same thresholds for every sector. They are not predictions.
- Sentiment accuracy is only known after you train the model and read the held-out score.
- Free sources (Yahoo Finance, public archives) can be delayed, incomplete or change without notice. When a source fails, that agent reports **Unavailable** with the reason and the report still completes. If no prices can be found, the task fails clearly.
- Old prices get a **STALE DATA** banner and confidence is forced to Low.
- Dataset licences differ (Financial PhraseBank is non-commercial; FNSPID is CC BY 4.0; Kaggle varies). Check them before any commercial use.

## 📄 License

[MIT](LICENSE)

---

<div align="center">

Built by **Aklesh** · VIT Bhopal

</div>
