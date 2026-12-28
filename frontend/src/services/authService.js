
import axios from "axios";

const API = axios.create({
  baseURL:
    (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, ""),
  headers: {
    "Content-Type": "application/json",
  },
});

// Automatically attach the logged-in user's JWT
API.interceptors.request.use((config) => {
  const token = sessionStorage.getItem("access_token");

  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }

  return config;
});

// Signup
export const signupUser = async (userData) => {
  const response = await API.post("/auth/signup", userData);
  return response.data;
};

// Login
export const loginUser = async (credentials) => {
  const response = await API.post("/auth/login", credentials);
  return response.data;
};

// Retrieve the logged-in user's research history
export const getResearchHistory = async () => {
  const response = await API.get("/research/history");
  return response.data;
};

// Retrieve a completed research report
export const getResearchReport = async (taskId) => {
  const response = await API.get(`/research/${taskId}/report`);
  return response.data;
};

// Download a persisted completed research report as Markdown (.md)
export const downloadResearchReportMarkdown = async (taskId) => {
  const response = await API.get(`/research/${taskId}/report/markdown`, {
    responseType: "blob",
  });
  const disposition = response.headers?.["content-disposition"] || "";
  const match = disposition.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || `research_report_${String(taskId).slice(0, 8)}.md`;
  return { blob: response.data, filename };
};

// Create a new research task
export const createResearchTask = async (taskData) => {
  const response = await API.post("/research/", taskData);
  return response.data;
};

// Execute unified Central Multi-Agent LangGraph Supervisor orchestration
export const orchestrateStockResearch = async (
  {
    ticker,
    market = null,
    companyName = null,
    analysisPeriod = "1y",
    newsWindowDays = 30,
    newsMaxItemsPerSource = 5,
    includeTechnicalSeries = false,
    includeForecast = true,
    forecastHorizon = "1w",
    includeNewsItems = true,
    includeRisk = true,
    persistHistory = true,
  },
  signal = undefined
) => {
  const payload = {
    ticker: String(ticker || "").trim().toUpperCase(),
    analysis_period: String(analysisPeriod || "1y").trim().toLowerCase(),
    news_window_days: newsWindowDays,
    news_max_items_per_source: newsMaxItemsPerSource,
    include_technical_series: includeTechnicalSeries,
    include_forecast: includeForecast,
    forecast_horizon: forecastHorizon === "1m" ? "1m" : "1w",
    include_news_items: includeNewsItems,
    include_risk: includeRisk,
    persist_history: persistHistory,
  };
  if (market && String(market).trim()) {
    payload.market = String(market).trim().toUpperCase();
  }
  if (companyName && String(companyName).trim()) {
    payload.company_name = String(companyName).trim();
  }

  const response = await API.post("/research/orchestrate", payload, { signal });
  return response.data;
};

// Retrieve real historical stock data
export const getStockHistory = async (ticker, market, period) => {
  const response = await API.get("/stocks/history", {
    params: {
      ticker,
      market,
      period,
    },
  });

  return response.data;
};
// Search for stocks by company name or ticker
export const searchStocks = async (query, signal = undefined) => {
  const response = await API.get("/stocks/search", {
    params: { query: String(query || "").trim() },
    signal,
  });

  return response.data;
};


// Add a stock to the logged-in user's watchlist
export const addToWatchlist = async (stockData) => {
  const response = await API.post("/watchlist/", null, {
    params: stockData,
  });
  return response.data;
};

// Retrieve the logged-in user's watchlist
export const getWatchlist = async () => {
  const response = await API.get("/watchlist/");
  return response.data;
};

// Remove a stock from the watchlist
export const removeFromWatchlist = async (watchlistId) => {
  const response = await API.delete(`/watchlist/${watchlistId}`);
  return response.data;
};


export const getPreferences = async () => {
  return (await API.get("/preferences/")).data;
};

export const updatePreferences = async (preferences) => {
  return (await API.put("/preferences/", preferences)).data;
};

// Retrieve a company's profile information
export const getCompanyProfile = async (ticker, market) => {
  const response = await API.get("/company/profile", {
    params: { ticker, market },
  });
  return response.data;
};

// Retrieve a financial statement (income / balance_sheet / cashflow)
export const getFinancialStatement = async (
  ticker,
  market,
  statement = "income",
  frequency = "annual"
) => {
  const response = await API.get("/company/financials", {
    params: { ticker, market, statement, frequency },
  });
  return response.data;
};

// Execute Fundamental Agent analysis across all 8 core features
export const analyzeFundamentals = async (ticker, market = "NSE") => {
  const response = await API.post("/api/fundamental/analyze", {
    ticker: ticker.trim().toUpperCase(),
    market: market.trim().toUpperCase(),
  });
  return response.data;
};

export default API;