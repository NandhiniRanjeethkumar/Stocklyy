# Proposed Technical Agent Architecture (Non-ML, Evidence-Based Design)

**Design Rationale:** Task 12.14 (`FINAL TRAINING COMPLETED — NO USEFUL ML CHAMPION`) demonstrated that neither `C3_Vol60D_k0.50` nor `C7_Fixed_1.5pct` yielded a pooled ML classifier able to beat simple causal baselines consistently across validation folds and individual stocks. Furthermore, the sibling Fundamental Agent (`backend/ml/financial_agent/core.py` -> `fundamental_agent_service.py` -> `routers/fundamental.py`) already proves how clean, auditable, deterministic in-memory analysis integrates cleanly into this codebase without serving pickled ML classifiers (`best_financial_model.pkl` remains unused).

**Core Architectural Mandate:** Convert the Technical Agent from an unlaunched ML price-direction predictor into a **transparent, deterministic, multi-layered technical evidence and market-context engine** that supplies structured evidence (never price targets or buy/sell mandates) to users and the future Central Orchestrator.

---

## 1. Proposed Six-Layer Architecture (`Layers A–F`)

```mermaid
flowchart TD
    REQ["POST /api/technical/analyze<br/>(ticker, market, analysis_period)<br/>or Orchestrator Call"] --> LA

    subgraph LA["Layer A — Market Data Acquisition & Validation (Backend Service)"]
        A1["Reuse company_data._build_yf_ticker<br/>+ yfinance OHLCV (Adj Close + Splits)"]
        A2["Fetch Warmup Buffer (+90 trading days)<br/>+ Benchmark (^NSEI/^GSPC) + VIX (^INDIAVIX/^VIX)"]
        A3["Validate OHLC bounds, date monotonicity,<br/>split/corporate-action scaling, bar freshness"]
    end

    subgraph LB["Layer B — Pure In-Memory Indicator Engine (backend/ml/technical_agent/core.py)"]
        B1["Trend: SMA 10/20/50, EMA 12/26, Price-to-SMA ratios"]
        B2["Momentum: RSI(14), MACD(12,26,9), trailing 5D/20D/60D returns"]
        B3["Volatility: ATR(14), ATR%, BB(20,2), Vol_20D, Vol_60D"]
        B4["Volume: Split-Adj Volume SMA(20), Volume Ratio(20)"]
    end

    subgraph LC["Layer C — Evidence Interpretation Engine (Rule-Based, Deterministic)"]
        C1["Classify Trend Alignment & MA Slope/Order"]
        C2["Classify Momentum State (RSI zone, MACD cross/hist trend)"]
        C3["Detect Conflicting Evidence<br/>(e.g., Price > SMA50 UP trend vs RSI > 70 stretched or MACD bearish cross)"]
    end

    subgraph LD["Layer D — Market & Volatility Context Layer"]
        D1["Benchmark Context: Stock vs NIFTY/S&P 500 relative return & outperformance"]
        D2["Volatility Regime: Vol_20D vs Vol_60D expansion/compression + VIX regime level"]
        D3["Volume Confirmation: Breakout/pullback volume ratio vs 20D norm"]
    end

    subgraph LE["Layer E — Risk, Uncertainty & Limitations Layer"]
        E1["Flag Extreme Volatility / Gap-Risk / Illiquidity / Thin Volume"]
        E2["Flag Data Quality Warnings (imputed VIX, short history, stale last bar, split events)"]
        E3["Attach Explicit Non-Predictive & Historical ML Negative-Result Notice"]
    end

    subgraph LF["Layer F — Structured Technical Report & JSON Sanitizer"]
        F1["Assemble schema-validated JSON payload<br/>(proposed_analytical_output_schema.json)"]
        F2["Strict JSON Sanitization (NaN/Inf -> null) via FastAPI & Orchestrator handoff"]
    end

    LA --> LB --> LC --> LF
    LA --> LD --> LF
    LB --> LD
    LC --> LE --> LF
    LD --> LE
```

---

## 2. Component Lineage: Existing vs. Modified vs. New

| Layer | Existing Reusable Functionality | Existing Code Requiring Modification | New Components Proposed (`NOT IMPLEMENTED` Today) |
| :--- | :--- | :--- | :--- |
| **Layer A — Market Data** | `stocks.py`, `yahoo_finance.py:get_stock_history`, `company_data.py:_build_yf_ticker`, `process_corporate_actions.py` proportional $k_t$ & split $S_t$ math, `acquire_data.py` `^NSEI`/`^INDIAVIX` symbol specs | `yahoo_finance.py` (`auto_adjust=False` drops `Adj Close`; lacks corporate-action adjustment, retry/backoff, TTL cache, stale-bar check, & warmup buffer fetching); consolidate duplicated symbol normalizers in `stocks.py`/`research.py`/`company_data.py` | Benchmark & VIX fetcher (exchange-aware: `^NSEI`/`^INDIAVIX` for India; `^GSPC`/`^VIX` for US), warmup-window slicing (`requested_period + >=90d` buffer), and OHLC/freshness validator |
| **Layer B — Indicator Engine** | `construct_panel_dataset.py` causal formulas (`SMA_10/20/50`, `EMA_12/26`, `MACD`, `RSI_14`, `BB`, `ATR_14`/`ATR_Pct_14`, `Vol_20D`, `Volume_Ratio_20`, returns) + `run_final_tournament.py` `Vol_60D`; `Markets.jsx` client JS charts | Align formula drift between `Markets.jsx` (unadjusted `Close`, SMA-seeded RSI, dynamic short-window shrinking) and Python backend (adjusted `Close`, Wilder `ewm`) | Pure in-memory `backend/ml/technical_agent/core.py` (modeled directly on `ml/financial_agent/core.py` with zero DB/network/file side effects) + trailing multi-horizon return & Stock-vs-Benchmark Relative Strength ratios |
| **Layer C — Evidence Interpretation** | `Markets.jsx:642-645` elementary `RSI >= 70 / <= 30` badge | Replace any binary ML classifier threshold rules from `scripts/train_*.py` | Deterministic evidence synthesizer summarizing trend alignment, momentum state, signal strength/consensus, and explicit **Conflicting Evidence** list |
| **Layer D — Market Context** | `Markets.jsx:MultiCompanyComparison` normalized return logic; Task 12.9/12.12 `IndiaVIX` regime framing | N/A | Benchmark comparison block (`^NSEI` / `^GSPC`), `Vol_20D / Vol_60D` volatility compression/expansion ratio, and VIX regime contextualization |
| **Layer E — Risk & Limitations** | Fundamental Agent `data_quality` audit & `ResearchReport.limitations` text column pattern | `yahoo_finance.py` silent `dropna` without reporting dropped/missing rows | Structured Risk Observations & Data Quality Audit block + explicit historical note that ML return classification failed merit gates (Task 12.14) so outputs reflect descriptive technical diagnostics only |
| **Layer F — API & Report Output** | `routers/fundamental.py`, `fundamental_agent_service.py:sanitize_for_strict_json`, `schemas/fundamental.py`, `ResearchReport` modal in UI | `main.py` router registration; `Dashboard.jsx` hardcoded `"READY"` badge; `Research.jsx` missing technical analysis panel | `backend/app/schemas/technical.py`, `app/services/technical_agent_service.py`, `app/routers/technical.py` (`POST /api/technical/analyze`), `frontend/src/services/technicalService.js`, and Technical view/panel in UI |
