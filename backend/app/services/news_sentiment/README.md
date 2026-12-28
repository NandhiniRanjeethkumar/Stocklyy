# News & Sentiment Agent Backend Configuration

## Architecture & Orchestrator Entry Point

For direct backend / multi-agent orchestrator invocation without HTTP serialization or duplicate provider/model loading:

```python
from app.services.news_sentiment_service import run_news_sentiment_agent

result = run_news_sentiment_agent(
    symbol="RELIANCE.NS",
    market="NSE",
    window_days=30,
    max_items_per_source=15,
    include_ir_discovery=True,
    include_items=True,
)
```

HTTP Endpoints (`app.routers.news_sentiment`):
- `GET /api/news-sentiment/providers` (authenticated): lists all 7 providers, configured flags, required env vars, permission tiers, and license notes.
- `POST /api/news-sentiment/analyze` (authenticated): executes symbol resolution, concurrent provider retrieval, deduplication, freshness checks, and read-only FinBERT classification (`news-sentiment-v1.0`).

---

## Environment Variables (`backend/.env` or process environment)

| Variable | Required | Default | Purpose |
| :--- | :---: | :--- | :--- |
| `SEC_EDGAR_USER_AGENT` | Optional | `StocklyResearchAgent/1.0 research@stockly.local` | Descriptive `User-Agent` required by SEC EDGAR (`sec.gov`). |
| `FINNHUB_API_KEY` | Optional | `""` | Enables `FinnhubNewsProvider` (`FINNHUB_API_KEY` blank returns explicit `CREDENTIALS_REQUIRED`). |
| `EODHD_API_KEY` | Optional | `""` | Enables `EODHDNewsProvider` (`EODHD_API_KEY` blank returns explicit `CREDENTIALS_REQUIRED`). |

---

## Providers, Limits, Caching, and Licensing

| Provider ID | Kind | Permission Tier | Rate Limit / Timeout / Cache |
| :--- | :--- | :--- | :--- |
| `yahoo_finance_news` | `news` | `research_non_commercial` | 2 attempts, 300s TTL cache (`yfinance` Ticker `.news`). |
| `sec_edgar` | `official_announcement` | `public_domain` | `_SEC_LIMITER` (`0.13s`, <= 7.7 req/s), 15s timeout, 2 attempts, CIK map 24h / submissions 600s cache. |
| `nse_announcements` | `official_announcement` | `exchange_commercial_license_required` | `_EXCHANGE_LIMITER` (`0.35s`), 12s timeout, 2 attempts, 300s cache; HTTP 401/403 reported `UNAVAILABLE`. |
| `bse_announcements` | `official_announcement` | `exchange_commercial_license_required` | `_EXCHANGE_LIMITER` (`0.35s`), 10-12s timeout, 2 attempts, scrip map 6h / feed 300s cache. |
| `company_ir` | `investor_relations` | `official_corporate_public` | 6-8s timeout, feed URL cached 6h; RSS/Atom autodiscovery only (no scraping bypass). |
| `finnhub_company_news` | `news` | `credentials_required_personal_or_commercial_license` | `_FINNHUB_LIMITER` (`1.1s`, <= 55/min), 10s timeout, 2 attempts, 300s cache. |
| `eodhd_financial_news` | `news` | `credentials_required_commercial_or_personal_plan` | `_EODHD_LIMITER` (`0.5s`), 10s timeout, 2 attempts, 300s cache. |

- Per-provider futures inside `analyze_news_sentiment` execute in a bounded `ThreadPoolExecutor` (`max_workers=min(6, len(tasks))`) with a `25s` future timeout. Failed or timed-out providers become `status="ERROR"` / `"UNAVAILABLE"` entries without failing healthy providers or inventing news.
- Saved Task 13.2 FinBERT artifacts (`backend/ml/news_sentiment/artifacts/best_model/`) are verified via SHA256 (`artifacts_sha256_manifest.csv`) before model loading (`FinBERTIntegrityError` on mismatch).
