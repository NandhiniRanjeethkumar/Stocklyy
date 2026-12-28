# Existing System & Technical Agent Architecture Diagram

**Audit Evidence:** Traced directly from [main.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/main.py), [stocks.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/stocks.py), [research.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/research.py), [fundamental.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/fundamental.py), [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx), [Research.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Research.jsx), and `backend/ml/technical_agent/`.

---

## 1. End-to-End Current Runtime vs. Offline Silos

```mermaid
flowchart TD
    subgraph UI["React Frontend (frontend/src/)"]
        MK["Markets.jsx<br/>(Client JS: SMA, EMA, RSI, MACD,<br/>MultiCompanyComparison)"]
        RS["Research.jsx & Dashboard.jsx<br/>(Stock Search, Chart, Profile/Financials,<br/>Create ResearchTask)"]
        FN["Fundamentals.jsx<br/>(Module 3 UI — 8 Analytical Tabs)"]
        HS["History.jsx<br/>(Reads COMPLETED ResearchReport)"]
    end

    subgraph API["FastAPI Backend (backend/app/main.py)"]
        R_ST["GET /stocks/history<br/>GET /stocks/search<br/>(routers/stocks.py)"]
        R_CO["GET /company/profile<br/>GET /company/financials<br/>(routers/company.py)"]
        R_PR["GET/PUT /preferences/<br/>(routers/preferences.py)"]
        R_RS["POST /research/<br/>GET /research/history<br/>GET /research/{id}/report<br/>(routers/research.py)"]
        R_FN["POST /api/fundamental/analyze<br/>(routers/fundamental.py)"]
        R_TA["Technical Agent API<br/>[NOT IMPLEMENTED]"]
        ORCH["Central Orchestrator<br/>& News/Sentiment Agent<br/>[NOT IMPLEMENTED]"]
    end

    subgraph SVC["Backend Services & DB (backend/app/services & models)"]
        S_YF["yahoo_finance.py:get_stock_history<br/>(auto_adjust=False, Close/OHLCV only)"]
        S_CD["company_data.py<br/>(_build_yf_ticker, info & statements)"]
        S_FA["fundamental_agent_service.py<br/>+ peer_discovery.py<br/>+ ml/financial_agent/core.py"]
        S_RS["research_service.py<br/>(DB state transitions ONLY)"]
        DB[("PostgreSQL (SQLAlchemy)<br/>users, watchlists, saved_stocks,<br/>research_tasks, research_reports")]
    end

    subgraph OFFLINE["Offline ML Directories (Disconnected from FastAPI)"]
        TA_ART["ml/technical_agent/artifacts/<br/>(Legacy RELIANCE.NS GBDT .joblib,<br/>feature_scaler.joblib — 47.18% test acc)"]
        TA_EXP["ml/technical_agent/experiments/<br/>(Tasks 12.1–12.14;<br/>Task 12.14: NO USEFUL ML CHAMPION)"]
        FA_PKL["ml/financial_agent/models/<br/>best_financial_model.pkl<br/>(Unused in core.py runtime)"]
    end

    MK -->|authService.getStockHistory| R_ST
    MK -->|authService.getPreferences| R_PR
    RS -->|createResearchTask| R_RS
    RS -->|getCompanyProfile/Financials| R_CO
    FN -->|analyzeFundamentals| R_FN
    HS -->|getResearchReport| R_RS

    R_ST --> S_YF -->|"yfinance.Ticker.history()"| YF[("Yahoo Finance External API")]
    R_CO --> S_CD --> YF
    R_PR --> DB
    R_RS --> S_RS --> DB
    R_FN --> S_FA --> S_CD

    R_TA -.->|"No route / service exists"| S_YF
    ORCH -.->|"No dispatcher reads PENDING tasks"| R_RS
    TA_ART -.->|"Never imported in backend/app/"| R_TA
    TA_EXP -.->|"Research scripts & CSVs only"| R_TA
```

---

## 2. Existing Technical Data Request Flow (`GET /stocks/history`)

```mermaid
sequenceDiagram
    participant U as Markets.jsx / Research.jsx
    participant AX as authService.js (Axios)
    participant API as FastAPI routers/stocks.py
    participant YF as services/yahoo_finance.py
    participant EXT as Yahoo Finance API

    U->>AX: getStockHistory(ticker, market, period)
    AX->>API: GET /stocks/history?ticker=...&market=...&period=...
    API->>API: Validate market in {NSE,BSE,NASDAQ,NYSE}<br/>Validate period in {1mo,3mo,6mo,1y,5y}<br/>Normalize symbol (.NS / .BO / bare)
    API->>YF: get_stock_history(normalized_ticker, period)
    YF->>EXT: yf.Ticker(ticker).history(period=period, auto_adjust=False)
    EXT-->>YF: Pandas DataFrame (Open, High, Low, Close, Volume, Adj Close, Div, Splits)
    YF->>YF: dropna(Open, High, Low, Close, Volume)<br/>Drop Adj Close (NOT returned)
    YF-->>API: {success, ticker, period, total_records, data[], retrieved_at, data_source}
    API-->>AX: JSON + "market" field
    AX-->>U: Historical OHLCV records (unadjusted Close)
    Note over U: Markets.jsx computes SMA(20), EMA(20),<br/>RSI(14), MACD(12,26,9) client-side in JS<br/>and renders SVG charts
```

---

## 3. Architectural Observation Summary

1. **Zero Runtime ML Coupling:** The Technical Agent ML pipeline (`backend/ml/technical_agent/`) was built purely as offline scripts and experiments. Neither FastAPI (`backend/app/`) nor React (`frontend/src/`) loads any `.joblib`, runs `.predict()`, or displays ML return predictions.
2. **Existing Non-ML Technical Footprint Is Split Across Layers:**
   - **Backend (`stocks.py`, `yahoo_finance.py`):** Supplies unadjusted OHLCV time series via `yfinance`.
   - **Frontend (`Markets.jsx`):** Implements 4 classical indicators (`SMA`, `EMA`, `RSI`, `MACD`) + normalized peer comparison SVG charts in browser JavaScript.
   - **Offline Research (`construct_panel_dataset.py`):** Contains the broader Python indicator suite (Bollinger Bands, ATR, 20D/60D volatility, Volume Ratio, Nifty 50, India VIX) and proportional corporate-action adjustment logic (`k_t = Adj_Close / Close`).
3. **Production Integration Blueprint Already Exists:** The Fundamental Agent (`fundamental.py` -> `fundamental_agent_service.py` -> `ml/financial_agent/core.py` -> `Fundamentals.jsx`) cleanly separates pure deterministic/rule-based analysis (`core.py`) from data fetching (`company_data.py`), JSON sanitization, FastAPI routing, and React UI visualization—without loading `best_financial_model.pkl` in production.
