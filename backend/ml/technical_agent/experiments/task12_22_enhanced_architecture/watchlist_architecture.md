# Watchlist & Multi-Company Comparison Architecture (Update 1)

**Verified Existing Baseline:**
- Current flat single-list endpoint: [watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/routers/watchlist.py) (`GET /watchlist/`, `POST /watchlist/`, `DELETE /watchlist/{watchlist_id}`) backed by PostgreSQL table `watchlist` ([models/watchlist.py](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/backend/app/models/watchlist.py)) with `UniqueConstraint("user_id", "ticker", "market")`.
- Consumed today by [Watchlist.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Watchlist.jsx) and [Markets.jsx](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx).
- **Backward Compatibility Policy:** Keep `/watchlist/*` intact during migration; introduce new `/api/watchlists/*` v2 endpoints for named multi-watchlists + comparison so existing pages never break.

---

## 1. Multi-Watchlist Functional Scope & Constraints

| Capability | Architectural Design | Constraints / Guardrails |
| :--- | :--- | :--- |
| **Multiple Named Watchlists** | Each authenticated user (`User.user_id`) owns `0..N` named watchlists (recommended cap: `20` watchlists per user to bound query fan-out). | Custom trimmed name (`1..80` chars), case-insensitive uniqueness per user (`UNIQUE(user_id, lower(name))`). |
| **Create / Rename / Delete** | `POST /api/watchlists`, `PATCH /api/watchlists/{watchlist_id}`, `DELETE /api/watchlists/{watchlist_id}`. Deleting a watchlist cascades to `watchlist_items` only (`ON DELETE CASCADE`). | Strict ownership verification (`watchlist.user_id == current_user.user_id`); return `404` on non-owned or unknown UUID to prevent enumeration. |
| **Add / Remove Companies** | `POST /api/watchlists/{watchlist_id}/items` and `DELETE /api/watchlists/{watchlist_id}/items/{item_id}`. Normalizes ticker (`_build_yf_ticker` / canonical base + market `NSE|BSE|NASDAQ|NYSE`). | Recommended cap: `25` companies per watchlist; `>= 2` items required for comparison view (if `< 2`, display informative prompt rather than error). |
| **Switch & Persist Across Sessions** | Stored in PostgreSQL (`user_watchlists`, `watchlist_items`); active selected `watchlist_id` cached in URL query or `sessionStorage` per user. | Strictly private per authenticated account; zero cross-user sharing endpoints. |

---

## 2. Multi-Company Price Normalisation & Calendar Alignment

### Why Raw Price Overlay Fails
Comparing ₹150 (`INFY`-scale or ₹300 stock) against ₹3,000 (`TCS`-scale) on a single raw price axis visually flattens the lower-priced stock and distorts visual slope comparison. Moreover, comparing `NSE` (`₹`) and `NASDAQ` (`$`) on one raw price axis mixes currencies.

### Canonical Normalised Formula (Index = 100 Base)
For each selected company $i$ in comparison window $W \in \{\text{1mo}, \text{3mo}, \text{6mo}, \text{1y}, \text{2y}, \text{5y}\}$:
$$\text{Normalised Value}_{i,t} = \left(\frac{\text{AdjClose}_{i,t}}{\text{AdjClose}_{i,t_0(W)}}\right) \times 100.0$$
where $t_0(W)$ is the **first valid common/window trading session** for company $i$ in the requested range (using `auto_adjust=True` corporate-action-adjusted closing prices so splits/bonuses never create false `-50%` cliffs!).
- Every company begins cleanly at **`100.00`** (`+0.0%`).
- Reading `118.4` immediately communicates **`+18.4%`** period return (`(Val / 100 - 1) * 100%`), and **`88.2`** communicates **`-11.8%`** decline.
- Comparison remains valid even if the user compares `RELIANCE.NS` (INR) alongside `AAPL` (USD) because index-100 scaling is currency-agnostic.

### Missing-Data & Mixed-Calendar Alignment Rules
*(Inspired cleanly by `MultiCompanyComparison` in [Markets.jsx:940-1044](file:///Users/nandhini/Downloads/-AI-Powered-Multi-Agent-System-for-Market-Analysis-and-Research/frontend/src/pages/Markets.jsx#L940-L1044))*
1. **Calendar Union (`date_union`):** Gather sorted ascending union of actual trading dates across participating tickers within period $W$. **Never forward-fill or invent prices on market holidays.**
2. **Intersection Start Alignment (`common_start_date`) vs First-Valid Base:**
   - Default mode: anchor `t_0` to each stock's first valid bar on or after the latest first-available date among active comparison tickers (if overlap >= 5 bars) OR record each ticker's exact `base_date` in the legend/metadata when a recently listed stock has fewer bars than the window.
   - Surface `"Missing session / Holiday"` cleanly in the hover tooltip when a ticker has no bar on a date present for another exchange (`NSE` vs `NASDAQ` holidays).
3. **Partial Provider Failures:** If `4` of `5` stocks return live OHLCV and `1` fails (`NOT_FOUND` or upstream `PROVIDER_ERROR`), return the `4` valid series + explicit `failed_tickers[]` warning array instead of failing the entire comparison chart.

---

## 3. Chart Organisation: Comparison vs Individual Indicators

**Design Principle — Do Not Mix Incompatible Axes:**
Plotting Normalized Index (`~80–160`), Raw Stock Price (`₹1,000–₹3,000`), RSI (`0–100`), MACD (`-50..+50`), and Daily/Annualized Volatility (`%`) on the same Y-axis destroys readability.

Recommended 3-layer chart workspace inside **Tab B (`My Watchlists`)**:
1. **Panel 1 — Multi-Company Normalised Comparison Chart (`Base = 100`):**
   - Plots all selected watchlist companies (2 to 6 active lines recommended concurrently, toggleable checkboxes per watchlist row, up to 10 lines max if selected) using distinct color-blind-safe palette entries (`#C6F36B`, `#38BDF8`, `#F59E0B`, `#EC4899`, `#A78BFA`, `#34D399`).
   - Controls: Window selector (`1mo`, `3mo`, `6mo`, `1y`, `2y`, `5y`), company include/exclude toggles, interactive vertical crosshair tooltip listing `Normalised Index`, `Period % Change`, and `Raw Currency Close` for each ticker.
2. **Panel 2 — Watchlist Summary Comparison Table:**
   - Columns: Company, Ticker/Market, Latest Adjusted Close, Period Return (`%`), `RSI(14)`, `Volatility 20D (Ann. %)`, `Trend Status` (`Upward trend` / `Downward trend` / `Mixed signals`), Quick Actions (`Inspect Indicators`, `Open Forecast`, `Remove`).
3. **Panel 3 — Individual Company Drilldown View (Switchable from any row):**
   - Clicking `Inspect Indicators` loads **Panel A's Synchronized Raw Price + SMA/EMA + RSI + MACD + Volatility Charts** using the company's raw currency (`₹` / `$`) on dedicated Y-axes—without losing the user's active watchlist selection.

---

## 4. Proposed Watchlist API Endpoints (`/api/watchlists`)

| Method & URL | Auth & Ownership | Purpose & Key Payloads | Error Behavior |
| :--- | :--- | :--- | :--- |
| `GET /api/watchlists` | JWT (`current_user`) | List all private watchlists owned by `current_user` with item counts and preview tickers. | `401` |
| `POST /api/watchlists` | JWT (`current_user`) | Create named watchlist (`{name, description?, initial_items?: [...]}`). | `400/409` duplicate name, `422` validation |
| `GET /api/watchlists/{watchlist_id}` | JWT + `user_id` check | Return full metadata + member companies list for a watchlist. | `404` if missing or owned by another user |
| `PATCH /api/watchlists/{watchlist_id}` | JWT + `user_id` check | Rename watchlist or update description (`{name, description?}`). | `404`, `409` duplicate name |
| `DELETE /api/watchlists/{watchlist_id}` | JWT + `user_id` check | Delete watchlist and cascade-delete all `watchlist_items`. | `404` |
| `POST /api/watchlists/{watchlist_id}/items` | JWT + `user_id` check | Add company (`{ticker, market, company_name}`); normalizes ticker & checks format. | `404`, `409` already in watchlist, `422` |
| `DELETE /api/watchlists/{watchlist_id}/items/{item_id}` | JWT + `user_id` check | Remove a single company from the watchlist. | `404` |
| `POST /api/watchlists/{watchlist_id}/compare` | JWT + `user_id` check | Request `{period: "1y", selected_tickers?: [...], include_latest_indicators?: true}`; fetches `auto_adjust=True` OHLCV via threadpool + TTL cache, computes `100`-rebased comparison curves & per-ticker metrics. | `400` (`< 2` companies or invalid period), `404`, `502` if all providers fail |

*(Note: Bounded concurrent fetching inside `/compare` via `ThreadPoolExecutor(max_workers=4)` reuses `_TECH_OHLCV_CACHE` in `yahoo_finance.py` so switching comparison periods or toggling lines stays responsive without hammering Yahoo Finance.)*
