# Frontend Technical Analysis Page Architecture

**Verified Existing UI Baseline:**
- Layout wrapper: [DashboardLayout.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/components/DashboardLayout.jsx) (`Overview`, `Watchlist`, `Markets`, `Research`, `Fundamentals`, `History`, `Settings`).
- Routing: [App.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/App.jsx).
- Theme System ([Fundamentals.css](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Fundamentals.css#L1-L8)): `#080E1C` base background, `#0D1526` surface, `#111D30` cards, `#263750` borders, `#C6F36B` lime accent, `#38BDF8` sky-blue accent, `#10B981` / `#F59E0B` / `#EF4444` semantic status tokens.
- Existing Sibling Precedents: [Fundamentals.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Fundamentals.jsx) (tabbed single-agent page using dedicated service) & [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx) (reusable SVG chart mechanics).

---

## 1. Navigation & Routing Integration Decisions

### Audit Decision Regarding Prompt Section 3 Navigation Proposal
Prompt §3 lists 7 navigation items including `"News & Sentiment"` and `"AI Research / Orchestrator"`. **Verification Fact:** Neither News & Sentiment Agent nor AI Orchestrator exists yet in `backend/` or `frontend/` (`NOT IMPLEMENTED`).
- **Action for This Plan:** Add **Technical Analysis** cleanly to the **real existing navigation** (`DashboardLayout.jsx` + `App.jsx`) without adding broken links for non-existent agents:
  1. `Overview` (`/dashboard`)
  2. `Watchlist` (`/dashboard/watchlist`) — preserved for backward compatibility
  3. `Markets` (`/dashboard/markets`) — preserved unchanged for general market browsing
  4. `Research` (`/dashboard/research`)
  5. `Fundamentals` (`/dashboard/fundamentals`) — preserved unchanged
  6. **`Technical Analysis`** (`/dashboard/technical`) — **`[PROPOSED NEW]`**
  7. `History` (`/dashboard/history`)
- Also wire the existing `Technical Agent` card on [Dashboard.jsx:37-40, 477-479](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Dashboard.jsx#L37-L40) to navigate to `/dashboard/technical`, and honestly label unimplemented sibling cards (`News Sentiment`, `Risk Analysis`) as `"PLANNED"` rather than `"READY"` during Phase D/H cleanup.

---

## 2. Page & Component Architecture (`frontend/src/`)

### Page Entry & Services
- **Route:** `/dashboard/technical` -> `<TechnicalAnalysis />` (`frontend/src/pages/TechnicalAnalysis.jsx` + `TechnicalAnalysis.css`)
- **API Services (`frontend/src/services/`):**
  - `technicalService.js`: wraps `analyzeTechnicals(symbol, market, period, includeSeries)` (`POST /api/technical/analyze`), `generateForecast(...)` (`POST /api/technical/forecast`), `getForecastEvaluation()` (`GET /api/technical/forecast/evaluation`).
  - `watchlistService.js`: wraps `/api/watchlists/*` CRUD + `/compare`.
  - Reuse Axios JWT interceptor & 401 redirect pattern from [authService.js](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/services/authService.js).

### Section Organization (4 Clean Tabs Inside `TechnicalAnalysis.jsx`)

1. **Tab A — Technical Overview (`<TechnicalOverview />`):**
   - **Stock Search & Selector Bar:** Reuses `/stocks/search` (`searchStocks`), Market override (`NSE | BSE | NASDAQ | NYSE`), Lookback selector (`1y | 2y | 5y` with chart zoom slice `1mo | 3mo | 6mo | 1y | 2y` so `SMA200`/`RSI14`/`MACD` never lose backend warm-up!).
   - **Historical Trend Assessment Banner:** Prominent non-predictive badge (`Upward trend` in emerald `#10B981`, `Downward trend` in red `#EF4444`, `Mixed signals` in amber `#F59E0B`), explanation paragraph, supporting/conflicting evidence chips, and data freshness/source audit bar.
   - **Metric Summary Cards (`<TechnicalIndicatorCards />`):** Latest Adjusted OHLCV, `SMA(20/50/200)`, `EMA(12/26/50)`, `RSI(14)`, `MACD / Signal / Hist`, `Volatility 20D (Daily & Annualized %)`, `ATR(14)`, `Bollinger Width / %B` with explicit `"Requires N sessions"` badges if unavailable.
   - **Synchronized Chart Stack (all fed by backend `chart_series`):**
     - `<TechnicalPriceChart />`: Adjusted close price + toggleable overlays `SMA 20 / 50 / 200`, `EMA 12 / 26 / 50`, `Bollinger Bands`.
     - `<IndicatorSubChart type="RSI" />`: `0–100` scale with `70`/`50`/`30` guide lines.
     - `<IndicatorSubChart type="MACD" />`: Zero line, MACD line, Signal dashed line, positive/negative histogram bars.
     - `<IndicatorSubChart type="VOLATILITY" />`: Annualized & daily rolling `Volatility(20)` + optional `ATR(14)` toggle on its own dedicated `%` / currency panel (never squeezed onto the price axis!).

2. **Tab B — My Watchlists (`<WatchlistManager />` + `<WatchlistComparisonChart />`):**
   - Left/top watchlist selector bar: Switch between user-owned named watchlists, Create modal, Rename inline edit, Delete confirmation (`DELETE /api/watchlists/{id}`).
   - Company management drawer/search: Add any NSE/BSE/NASDAQ/NYSE ticker via `/stocks/search`, toggle visibility checkboxes (`>= 2` selected -> comparison active).
   - **Rebased Linear Comparison Chart (`Index = 100` Base):** Plots multiple selected stocks (`Normalized = Current / Start * 100`) with distinct colors, date-range selector (`1mo..5y`), synchronized hover breakdown showing `% Return`, `Index`, and `Native Raw Close` (marking exchange holidays cleanly).
   - **Watchlist Technical Summary Table & Single-Stock Drilldown:** Displays each stock's latest price, period `%`, `RSI(14)`, annualized volatility, and `Trend` badge, with an `"Inspect Indicators"` button that focuses any member company on raw-axis technical charts.

3. **Tab C — Forecasting (`<ForecastPanel />` + `<ForecastChart />` + `<ForecastDisclaimer />`):**
   - Horizon selector (`1w` [5 trading sessions], `1m` [21 trading sessions]), generate button (`POST /api/technical/forecast`), explicit loading/error/unavailable states (never showing stale or fabricated values).
   - **`<ForecastChart />`:** Solid line for historical adjusted closes (`historical_actuals`), connected dashed forecast line (`point_estimate`), shaded `80%` inner band and `95%` outer confidence band (`lower_80/upper_80`, `lower_95/upper_95`) using SVG `<polygon>`, hover tooltip inspecting exact dates and lower/upper ranges.
   - **Forecast Summary & Evaluation Drawer:** Expected `%` projection, interval `%` range, Method identifier & explanation, Historical cutoff timestamp, and Walk-forward evaluation metrics (`MAE`, `RMSE`, `MASE`, `Coverage %`, `validation_sample_count`) + limitations list.
   - **`<ForecastDisclaimer />` (Mandatory Update 3 Guardrail):** Persistent bordered amber/blue banner rendered **both** directly inside the bottom of `<ForecastChart />` container **and** inside `<ForecastPanel />` result details, plus injected verbatim into any exported Markdown / Print-PDF / CSV forecast report!

4. **Tab D — Technical Conditions (`<TechnicalConditionsPanel />`):**
   - Renders all `8` predefined conditions from `technical_conditions[]` grouped by category (`Trend / Moving Averages`, `Momentum`, `Volatility / Bands`), displaying Condition Name, Status Badge (`TRIGGERED` / `NOT_TRIGGERED` / `UNAVAILABLE`), Exact Rule Formula, Observed Indicator Values, Plain-English Descriptive Explanation, and Detection Bar Timestamp.
   - Export/Copy Analytical Summary action (which omits forecasts cleanly if none generated, or embeds `ForecastDisclaimer` automatically whenever forecast data is included).

---

## 3. Responsiveness & Accessibility Requirements
- Desktop (`>= 1200px`): 2-column watchlist workspace / 4-column metric grid.
- Tablet/Mobile (`< 900px`): Stacked single-column cards, horizontally scrollable ticker ribbons and condition tables, SVG charts wrapped in `viewBox` + responsive containers.
- Zero reliance on color alone: all status pills (`Upward`, `Downward`, `Mixed`, `Overbought`, `Oversold`, `TRIGGERED`) include explicit text labels and icons.
