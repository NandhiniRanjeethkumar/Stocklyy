# Multi-Agent Integration Readiness Report

**Audit Scope:** Cross-system inspection of `backend/app/`, `backend/ml/`, and `frontend/src/`.  
**Overall Readiness Status:** **`NOT YET READY FOR FULL MULTI-AGENT ORCHESTRATION — FUNDAMENTAL AGENT & UI SCAFFOLD READY; TECHNICAL AGENT API & CENTRAL ORCHESTRATOR NOT IMPLEMENTED`**

---

## 1. Current Integration Status Across System Components

| System Interface | Current Reality (Verified in Codebase) | Evidence Location | Integration Gap |
| :--- | :--- | :--- | :--- |
| **Fundamental Agent** | **IMPLEMENTED & PRODUCTION-WIRED** as an independent synchronous FastAPI module (`POST /api/fundamental/analyze`), returning strict JSON across 8 features without ML `.pkl` serving. | [fundamental.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/fundamental.py), [fundamental_agent_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/fundamental_agent_service.py) | Standalone today; no central orchestrator invokes `analyze_company_fundamentals` from `ResearchTask`. |
| **Technical Agent** | **`NOT IMPLEMENTED`** in `backend/app/`. Only raw OHLCV data (`GET /stocks/history`) and client-side chart math (`Markets.jsx`) exist. Legacy `.joblib` models sit isolated in `backend/ml/technical_agent/`. | [stocks.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/stocks.py), [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) | Needs `backend/ml/technical_agent/core.py`, `technical_agent_service.py`, `schemas/technical.py`, and `routers/technical.py`. |
| **News / Sentiment Agent** | **`NOT IMPLEMENTED`**. Only user preference column `preferred_news_window` (`7 days` / `30 days` / `90 days`) and static UI placeholder card in `Dashboard.jsx` exist. | [preferences.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/preferences.py#L22), [Dashboard.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Dashboard.jsx#L43-L47) | Complete backend agent & news acquisition pipeline missing. |
| **Central Orchestrator** | **`NOT IMPLEMENTED`**. `POST /research/` creates a `ResearchTask` with `status="PENDING"`; `research_service.py` defines helper state transitions (`mark_research_processing`, `complete_research_task`, `fail_research_task`) that are **never called** by any router, worker, or scheduler. | [research.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/research.py#L46-L89), [research_service.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/services/research_service.py#L12-L129) | Missing orchestrator service / background task runner coordinating Fundamental + Technical (+ Sentiment) outputs into `complete_research_task`. |
| **Research Report Generation** | **SCHEMA ONLY (`ResearchReport` DB table)**. Supports `report_content` (Markdown/Text), `summary`, and `limitations` (`research_reports`). Zero automated synthesizer populates it today. | [research_report.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/research_report.py), [research.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/research.py#L153-L189) | Orchestrator synthesis function needed to assemble per-agent evidence + explicit `limitations` into `ResearchReport`. |
| **User Dashboard & UI** | `Dashboard.jsx` renders 4 agent cards hardcoded `"READY"` (`Fundamental`, `Technical`, `News Sentiment`, `Risk Analysis`); only `Fundamental` navigates anywhere (`/dashboard/fundamentals`). | [Dashboard.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Dashboard.jsx#L29-L54), [Research.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Research.jsx#L387-L420) | Needs honest agent readiness states and a Technical Analysis panel/view matching `Fundamentals.jsx`. |
| **Research History** | **IMPLEMENTED & REUSABLE**. `History.jsx` fetches `GET /research/history` and opens `GET /research/{task_id}/report` modal showing `summary`, `report_content`, and `limitations`. | [History.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/History.jsx) | Works cleanly as soon as an orchestrator transitions `PENDING` tasks to `COMPLETED` with populated reports. |

---

## 2. How the Technical Agent Should Deliver Evidence to the Central Orchestrator

Rather than returning an opaque direction probability (`UP`/`DOWN`/`NEUTRAL` or `Buy`/`Sell`), the future Technical Agent service (`analyze_stock_technicals(ticker, market, period)`) must expose a dual-use contract cleanly callable both:
1. **Directly via HTTP (`POST /api/technical/analyze`)** for interactive UI inspection, AND
2. **In-process Python call (`technical_agent_service.analyze_company_technicals(...)`)** by the future Central Orchestrator (mirroring `fundamental_agent_service.analyze_company_fundamentals(...)`).

### Orchestrator Handoff Principles (Evidence, Not Decision)
- **What Technical Agent Supplies:**
  1. `trend_assessment` (`regime`, moving-average stack & distances)
  2. `momentum_assessment` (`rsi_14`, `rsi_zone`, `macd_hist`, divergence/crossover)
  3. `volatility_assessment` (`vol_20d_daily`, `vol_60d_daily`, `atr_pct_14`, `bb_width`, expansion/contraction regime)
  4. `volume_assessment` (`volume_ratio_20`, split-adjusted participation)
  5. `relative_performance`, `nifty_context`, & `india_vix_context` (benchmark outperformance & macro volatility backdrop)
  6. `technical_evidence[]`, `conflicting_evidence[]`, `risk_observations[]`, and `data_quality_status` + `limitations[]`
- **What Central Orchestrator Does With It:**
  - Combines **Fundamental Evidence** (`core.py` profitability/debt/ratios/peers), **Technical Evidence** (trend/momentum/volatility/relative strength/conflicts), and future **News/Sentiment Evidence** into a balanced synthesis inside `ResearchReport.report_content`, copying Technical + Data Quality caveats directly into `ResearchReport.limitations`.
  - Respects user `preferred_risk_view` (`Conservative`, `Balanced`, `Aggressive` in `user.py:44-47`) when weighting volatility/risk observations in report prose—without letting the Technical Agent dictate a binary buy/sell decision.
