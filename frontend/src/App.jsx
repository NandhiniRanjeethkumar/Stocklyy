import axios from "axios";
import { useState, useEffect, useCallback } from "react";
import jsPDF from "jspdf";
import {
  LayoutDashboard,
  ChartNoAxesCombined,
  Newspaper,
  ShieldCheck,
  BrainCircuit,
  Search,
  TrendingUp,
  Activity,
  Wallet,
  Clock,
} from "lucide-react";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  PieChart,
  Pie,
  Cell,
  Legend,
} from "recharts";

import "./App.css";

const API_URL = (
  import.meta.env.VITE_API_URL || "http://127.0.0.1:8000"
).replace(/\/$/, "");

const PERIODS = [
  { label: "1M", value: "1mo" },
  { label: "3M", value: "3mo" },
  { label: "6M", value: "6mo" },
  { label: "1Y", value: "1y" },
  { label: "2Y", value: "2y" },
  { label: "5Y", value: "5y" },
];

const formatNumber = (value, decimals = 2) => {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  const number = Number(value);

  return Number.isFinite(number)
    ? number.toFixed(decimals)
    : "N/A";
};

const displayValue = (value) => {
  if (value === null || value === undefined || value === "") {
    return "N/A";
  }

  if (typeof value === "object") {
    return JSON.stringify(value);
  }

  return String(value);
};

function App() {
  const [symbol, setSymbol] = useState("TCS.NS");
  const [token, setToken] = useState(
  localStorage.getItem("stockmind_token") || ""
);
const [user, setUser] = useState(null);
const [savedStocks, setSavedStocks] = useState([]);
const [savedStocksLoading, setSavedStocksLoading] = useState(false);
const [authChecking, setAuthChecking] = useState(
  () => Boolean(localStorage.getItem("stockmind_token"))
);
const [authMode, setAuthMode] = useState("login");
const [authName, setAuthName] = useState("");
const [authEmail, setAuthEmail] = useState("");
const [authPassword, setAuthPassword] = useState("");
const [authError, setAuthError] = useState("");
const [authLoading, setAuthLoading] = useState(false);
  const [analyzedSymbol, setAnalyzedSymbol] = useState("");

  const [researchData, setResearchData] = useState(null);
  const [reportSearch, setReportSearch] = useState("");
  const [selectedReportSection, setSelectedReportSection] = useState("full");
  const [newsData, setNewsData] = useState(null);

  const [priceHistory, setPriceHistory] = useState([]);
  const [yearPriceHistory, setYearPriceHistory] = useState([]);
  const [performanceData, setPerformanceData] = useState([]);

  const [period, setPeriod] = useState("1y");

  const [loading, setLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);

  const [error, setError] = useState("");
  const [activePage, setActivePage] = useState("dashboard");
  const [historyData, setHistoryData] = useState([]);
  const [historySearch, setHistorySearch] = useState("");
  const [historyError, setHistoryError] = useState("");
  useEffect(() => {
  const savedToken = localStorage.getItem("stockmind_token");

  if (!savedToken) return;
  axios
    .get(`${API_URL}/users/me`, {
      headers: {
        Authorization: `Bearer ${savedToken}`,
      },
    })
    .then(() => {
      setToken(savedToken);
    })
    .catch(() => {
      localStorage.removeItem("stockmind_token");
      setToken("");
    })
    .finally(() => {
      setAuthChecking(false);
    });
}, []);
useEffect(() => {
  if (!token) return;

  let cancelled = false;

  axios
    .get(`${API_URL}/users/me`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    })
    .then((response) => {
      if (!cancelled) {
        setUser(response.data);
      }
    })
    .catch((err) => {
      if (!cancelled) {
        setUser(null);
        console.error("Unable to fetch user details:", err);
      }
    });

  return () => {
    cancelled = true;
  };
}, [token]);
const handleAuth = async (event) => {
  event.preventDefault();
  setAuthError("");
  setAuthLoading(true);

  try {
    if (authMode === "register") {
      await axios.post(`${API_URL}/register`, {
        full_name: authName.trim(),
        email: authEmail.trim(),
        password: authPassword,
      });
    }

    const formData = new URLSearchParams();
    formData.append("username", authEmail.trim());
    formData.append("password", authPassword);

    const response = await axios.post(
      `${API_URL}/login`,
      formData,
      {
        headers: {
          "Content-Type": "application/x-www-form-urlencoded",
        },
      }
    );

    const accessToken = response.data.access_token;

    localStorage.setItem("stockmind_token", accessToken);
    setToken(accessToken);
    setAuthPassword("");
  } catch (err) {
    setAuthError(
      err.response?.data?.detail || "Authentication failed."
    );
  } finally {
    setAuthLoading(false);
  }
};

const handleLogout = () => {
    localStorage.removeItem("stockmind_token");
    setToken("");
    setUser(null);
    setResearchData(null);
    setNewsData(null);
    setHistoryData([]);
    setActivePage("dashboard");
};
  const fetchResearchHistory = useCallback(async () => {
  setHistoryLoading(true);
  setHistoryError("");

  try {
    const response = await axios.get(`${API_URL}/research-history`, {
      headers: {
        Authorization: `Bearer ${token}`,
      },
    });

    setHistoryData(
      Array.isArray(response.data?.history)
        ? response.data.history
        : []
    );
  } catch (err) {
    setHistoryError(
      err.response?.data?.detail || "Unable to load research history."
    );
  } finally {
    setHistoryLoading(false);
  }
}, [token]);
  // Sidebar menu
  const menuItems = [
  { name: "Dashboard", icon: LayoutDashboard },
  { name: "Fundamental Analysis", icon: Wallet },
  { name: "Technical Analysis", icon: ChartNoAxesCombined },
  { name: "News Analysis", icon: Newspaper },
  { name: "Risk Analysis", icon: ShieldCheck },
  { name: "AI Research Report", icon: BrainCircuit },
  { name: "Research History", icon: Clock },
  { name: "My Watchlist", icon: Wallet },
];
  // Format historical stock data
  const formatHistory = (rawHistory) => {
    if (!Array.isArray(rawHistory)) {
      return [];
    }

    return rawHistory
      .map((entry) => ({
        date:
          entry.date ||
          entry.Date ||
          entry.datetime ||
          entry.Datetime ||
          "",
        price: Number(entry.close ?? entry.Close),
      }))
      .filter(
        (entry) =>
          entry.date &&
          Number.isFinite(entry.price)
      );
  };

  // Calculate historical returns
  const calculateReturn = (history, months) => {
    if (!history || history.length < 2) {
      return null;
    }

    const latest = history[history.length - 1].price;
    const targetDate = new Date(history[history.length - 1].date);

    targetDate.setMonth(targetDate.getMonth() - months);

    const previous = [...history]
      .reverse()
      .find((item) => new Date(item.date) <= targetDate);

    if (!previous || previous.price === 0) {
      return null;
    }

    return ((latest - previous.price) / previous.price) * 100;
  };

  // Fetch historical stock prices
  const fetchPriceHistory = async (stockSymbol, selectedPeriod) => {
    const response = await axios.get(
      `${API_URL}/stocks/${encodeURIComponent(stockSymbol)}/history`,
      {
        params: {
          period: selectedPeriod,
        },
      }
    );

    const rawHistory =
      response.data?.history ||
      response.data?.data ||
      response.data?.prices ||
      response.data;

    const formattedHistory = formatHistory(rawHistory);

    setPriceHistory(formattedHistory);

    return formattedHistory;
  };

  // Fetch one-year stock price history
  const fetchYearPriceHistory = async (stockSymbol) => {
    const response = await axios.get(
      `${API_URL}/stocks/${encodeURIComponent(stockSymbol)}/history`,
      {
        params: {
          period: "1y",
        },
      }
    );

    const rawHistory =
      response.data?.history ||
      response.data?.data ||
      response.data?.prices ||
      response.data;

    const formattedHistory = formatHistory(rawHistory);

    setYearPriceHistory(formattedHistory);

    setPerformanceData([
      {
        period: "1 Month",
        value: calculateReturn(formattedHistory, 1),
      },
      {
        period: "3 Months",
        value: calculateReturn(formattedHistory, 3),
      },
      {
        period: "6 Months",
        value: calculateReturn(formattedHistory, 6),
      },
      {
        period: "1 Year",
        value: calculateReturn(formattedHistory, 12),
      },
    ]);

    return formattedHistory;
  };

  // Fetch complete stock research
  const handleResearch = async () => {
    const stockSymbol = symbol.trim();

    if (!stockSymbol) {
      setError("Please enter a stock symbol.");
      return;
    }

    setLoading(true);
    setError("");

    setResearchData(null);
    setNewsData(null);
    setPriceHistory([]);
    setYearPriceHistory([]);
    setPerformanceData([]);
    setAnalyzedSymbol("");

    try {
      const researchResponse = await axios.get(
  `${API_URL}/agents/research/${encodeURIComponent(
    stockSymbol
  )}`,
  {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  }
);

      const report = researchResponse.data;
      setResearchData(report);
      setNewsData(report.news_analysis || null);
      setAnalyzedSymbol(stockSymbol);


      // Fetch historical prices
      try {
        await fetchPriceHistory(stockSymbol, period);
        await fetchYearPriceHistory(stockSymbol);
      } catch (historyError) {
        console.error("Price history error:", historyError);
        setPriceHistory([]);
        setYearPriceHistory([]);
        setPerformanceData([]);
      }
    } catch (err) {
      console.error("Research error:", err);

      setError(
        err.response?.data?.detail ||
        "Unable to fetch stock research. Check whether the backend is running."
      );
    } finally {
      setLoading(false);
    }
  };

  // Change historical chart period
  const handlePeriodChange = async (selectedPeriod) => {
    if (!analyzedSymbol) {
      setError("Please analyze a stock first.");
      return;
    }

    setPeriod(selectedPeriod);
    setError("");
    setHistoryLoading(true);

    try {
      await fetchPriceHistory(analyzedSymbol, selectedPeriod);
    } catch (err) {
      console.error("Period change error:", err);

      setPriceHistory([]);

      setError(
        "Unable to load historical prices for this period."
      );
    } finally {
      setHistoryLoading(false);
    }
  };

  // Current and previous stock prices
  const latestPrice =
    priceHistory.length > 0
      ? priceHistory[priceHistory.length - 1].price
      : null;

  const previousPrice =
    priceHistory.length > 1
      ? priceHistory[priceHistory.length - 2].price
      : null;

  const dailyChange =
    latestPrice !== null && previousPrice !== null
      ? latestPrice - previousPrice
      : null;

  const dailyChangePercent =
    dailyChange !== null && previousPrice !== 0
      ? (dailyChange / previousPrice) * 100
      : null;

  // 52-week high and low
  const yearHigh =
    yearPriceHistory.length > 0
      ? Math.max(...yearPriceHistory.map((item) => item.price))
      : null;

  const yearLow =
    yearPriceHistory.length > 0
      ? Math.min(...yearPriceHistory.map((item) => item.price))
      : null;

  // Position within 52-week range
  const yearRangePosition =
    yearHigh !== null &&
      yearLow !== null &&
      yearHigh !== yearLow &&
      latestPrice !== null
      ? Math.max(
        0,
        Math.min(
          100,
          ((latestPrice - yearLow) / (yearHigh - yearLow)) * 100
        )
      )
      : 0;

  const rangeInterpretation =
    yearRangePosition >= 70
      ? "Trading near 52-week high"
      : yearRangePosition <= 30
        ? "Trading near 52-week low"
        : "Trading in the middle of 52-week range";

  // StockMind automated insights
  const stockInsights = [];

  const monthlyReturn = performanceData.find(
    (item) => item.period === "1 Month"
  )?.value;

  const sixMonthReturn = performanceData.find(
    (item) => item.period === "6 Months"
  )?.value;

  const yearlyReturn = performanceData.find(
    (item) => item.period === "1 Year"
  )?.value;

  if (monthlyReturn != null) {
    stockInsights.push({
      type: monthlyReturn >= 0 ? "positive" : "negative",
      text: `Short-term momentum is ${monthlyReturn >= 0 ? "positive" : "negative"
        } (${monthlyReturn.toFixed(2)}% over one month).`,
    });
  }

  if (sixMonthReturn != null) {
    stockInsights.push({
      type: sixMonthReturn >= 0 ? "positive" : "negative",
      text: `Six-month performance is ${sixMonthReturn >= 0 ? "strong" : "weak"
        } at ${sixMonthReturn.toFixed(2)}%.`,
    });
  }

  if (yearlyReturn != null) {
    stockInsights.push({
      type: yearlyReturn >= 0 ? "positive" : "negative",
      text: `One-year performance is ${yearlyReturn >= 0 ? "positive" : "negative"
        } at ${yearlyReturn.toFixed(2)}%.`,
    });
  }

  if (yearPriceHistory.length > 0) {
    stockInsights.push({
      type: "neutral",
      text: rangeInterpretation,
    });
  }

  // Historical stock chart
  const renderPriceChart = () => (
    <div className="result-card">
      <h3>Historical Stock Price</h3>

      <div className="period-buttons">
        {PERIODS.map((item) => (
          <button
            key={item.value}
            className={
              period === item.value
                ? "period-btn active"
                : "period-btn"
            }
            onClick={() => handlePeriodChange(item.value)}
            disabled={historyLoading || !analyzedSymbol}
          >
            {item.label}
          </button>
        ))}
      </div>

      {priceHistory.length > 0 ? (
        <ResponsiveContainer width="100%" height={300}>
          <AreaChart data={priceHistory}>
            <CartesianGrid strokeDasharray="3 3" />

            <XAxis
              dataKey="date"
              tick={{ fontSize: 12 }}
            />

            <YAxis domain={["auto", "auto"]} />

            <Tooltip
              formatter={(value) => [
                `₹${formatNumber(value)}`,
                "Price",
              ]}
            />

            <Area
              type="monotone"
              dataKey="price"
              stroke="#818cf8"
              fill="#818cf8"
              fillOpacity={0.2}
              strokeWidth={2}
            />
          </AreaChart>
        </ResponsiveContainer>
      ) : (
        <p>
          {historyLoading
            ? "Loading historical prices..."
            : "Historical price data is not available."}
        </p>
      )}
    </div>
  );

  // Sentiment chart data
  const sentimentData = newsData
    ? [
      {
        name: "Positive",
        value: Number(newsData.positive_articles) || 0,
      },
      {
        name: "Negative",
        value: Number(newsData.negative_articles) || 0,
      },
      {
        name: "Neutral",
        value: Number(newsData.neutral_articles) || 0,
      },
    ]
    : [];

  // Reusable list section
  const renderList = (title, items, emptyMessage) => (
    <div className="result-card">
      <h3>{title}</h3>

      {Array.isArray(items) && items.length > 0 ? (
        <ul>
          {items.map((item, index) => (
            <li key={index}>{displayValue(item)}</li>
          ))}
        </ul>
      ) : (
        <p>{emptyMessage}</p>
      )}
    </div>
  );
const fetchSavedStocks = async () => {
  if (!token) return;

  setSavedStocksLoading(true);

  try {
    const response = await axios.get(
      `${API_URL}/saved-stocks`,
      {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      }
    );

    setSavedStocks(response.data.saved_stocks || []);
  } catch (error){
    console.error("Error fetching saved stocks:", error);
  } finally {
    setSavedStocksLoading(false);
  }
};
  // Dashboard page
  const renderDashboard = () => (
    <>
      <section className="welcome-section">
    <div>
        <h1>
            Welcome Back, {user?.full_name || "User"}! 👋
        </h1>

        <p>
            Welcome to StockMind AI. Analyze stocks with intelligent
            multi-agent research.
        </p>

        <h3 style={{ marginTop: "15px" }}>
            Stock Research Dashboard
        </h3>
    </div>
</section>

      <section className="stats-grid">
        <div className="stat-card">
          <div className="stat-icon purple">
            <BrainCircuit />
          </div>
          <p>AI Research Agents</p>
          <h2>4</h2>
          <span>Working together</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon green">
            <TrendingUp />
          </div>
          <p>Analysis Modules</p>
          <h2>4</h2>
          <span>Fundamental, Technical, News & Risk</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon blue">
            <Activity />
          </div>
          <p>Research Engine</p>
          <h2>Active</h2>
          <span>LangGraph Supervisor</span>
        </div>

        <div className="stat-card">
          <div className="stat-icon orange">
            <ShieldCheck />
          </div>
          <p>System Status</p>
          <h2>Online</h2>
          <span>Ready for analysis</span>
        </div>
      </section>

      {researchData && (
        <>
          <section className="overview-cards">
            <div className="overview-card">
              <h3>
                ₹
                {formatNumber(
                  researchData.fundamental_findings?.current_price
                )}
              </h3>
              <p>Current Stock Price</p>
            </div>

            <div className="overview-card">
              <h3>
                {researchData.overall_assessment || "N/A"}
              </h3>
              <p>Overall Assessment</p>
            </div>

            <div className="overview-card">
              <h3>
                {formatNumber(researchData.research_score, 0)}/10
              </h3>
              <p>Research Score</p>
            </div>

            <div className="overview-card">
              <h3>
                {dailyChange !== null
                  ? `₹${formatNumber(dailyChange)}`
                  : "N/A"}
              </h3>
              <p>Daily Price Change</p>
            </div>

            <div className="overview-card">
              <h3>
                {dailyChangePercent !== null
                  ? `${formatNumber(dailyChangePercent)}%`
                  : "N/A"}
              </h3>
              <p>Daily Change (%)</p>
            </div>

            <div className="overview-card">
              <h3>
                {yearHigh !== null
                  ? `₹${formatNumber(yearHigh)}`
                  : "N/A"}
              </h3>
              <p>52-Week High</p>
            </div>

            <div className="overview-card">
              <h3>
                {yearLow !== null
                  ? `₹${formatNumber(yearLow)}`
                  : "N/A"}
              </h3>
              <p>52-Week Low</p>
            </div>

            <div className="overview-card range-card">
              <h3>52-Week Price Range</h3>

              <div className="range-track">
                <div
                  className="range-fill"
                  style={{ width: `${yearRangePosition}%` }}
                />
                <div
                  className="range-marker"
                  style={{ left: `${yearRangePosition}%` }}
                />
              </div>

              <div className="range-labels">
                <span>₹{formatNumber(yearLow)}</span>
                <span>₹{formatNumber(yearHigh)}</span>
              </div>

              <p>
                Current price is at {yearRangePosition.toFixed(1)}% of
                the yearly range.
              </p>

              <p className="range-interpretation">
                {rangeInterpretation}
              </p>
            </div>
          </section>

          <div className="result-card">
            <h2>Latest Research Overview</h2>

            <div className="result-header">
              <div>
                <h3>{researchData.company_name}</h3>
                <p>{researchData.symbol}</p>
              </div>

              <div className="assessment">
                <span>Overall Assessment</span>
                <h2>
                  {researchData.overall_assessment || "N/A"}
                </h2>
              </div>
            </div>

            <h3>
              Research Score:{" "}
              {formatNumber(researchData.research_score, 0)} / 10
            </h3>

            <p>
              {researchData.executive_summary ||
                "No executive summary available."}
            </p>
          </div>

          {renderPriceChart()}

          <section className="insights-section">
            <div className="insights-heading">
              <h2>StockMind Insights</h2>
              <span>Automated Analysis</span>
            </div>

            <p className="section-subtitle">
              Key observations based on historical stock performance
            </p>

            <div className="insights-list">
              {stockInsights.length > 0 ? (
                stockInsights.map((insight, index) => (
                  <div
                    className={`insight-card ${insight.type}`}
                    key={index}
                  >
                    <span className="insight-indicator">
                      {insight.type === "positive"
                        ? "↑"
                        : insight.type === "negative"
                          ? "↓"
                          : "●"}
                    </span>

                    <p>{insight.text}</p>
                  </div>
                ))
              ) : (
                <p>Insights will appear after historical data loads.</p>
              )}
            </div>
          </section>

          <section className="performance-section">
            <h2>Stock Price Performance</h2>

            <p className="section-subtitle">
              Historical returns based on closing prices
            </p>

            <div className="performance-grid">
              {performanceData.map((item) => (
                <div
                  className="performance-card"
                  key={item.period}
                >
                  <p>{item.period}</p>

                  <h3
                    className={
                      item.value === null
                        ? ""
                        : item.value >= 0
                          ? "positive-value"
                          : "negative-value"
                    }
                  >
                    {item.value !== null
                      ? `${item.value >= 0 ? "+" : ""
                      }${item.value.toFixed(2)}%`
                      : "N/A"}
                  </h3>
                </div>
              ))}
            </div>
          </section>
        </>
      )}

      <section className="research-section">
        <div className="section-heading">
          <h2>Multi-Agent Research Workflow</h2>
          <span>AI Analysis Pipeline</span>
        </div>

        <div className="agent-grid">
          {[
            [
              "Fundamental Agent",
              "Financial health and company metrics",
            ],
            [
              "Technical Agent",
              "Indicators, trends and price patterns",
            ],
            [
              "News Agent",
              "News sentiment and corporate events",
            ],
            [
              "Risk Agent",
              "Volatility and investment risk metrics",
            ],
          ].map(([name, description], index) => (
            <div className="agent-card" key={name}>
              <div className="agent-number">0{index + 1}</div>

              <h3>{name}</h3>
              <p>{description}</p>

              <span className="agent-status">● Ready</span>
            </div>
          ))}
        </div>
      </section>
    </>
  );
const renderSavedStocks = () => (
  <section className="research-section">
    <div className="section-heading">
      <h2>Saved Stocks</h2>
      <span>{savedStocks.length} stocks saved</span>
    </div>

    {savedStocksLoading ? (
      <p>Loading saved stocks...</p>
    ) : savedStocks.length === 0 ? (
      <p>No saved stocks yet. Save a stock to see it here.</p>
    ) : (
      <div className="agent-grid">
        {savedStocks.map((stock) => (
          <div className="agent-card" key={stock.id}>
            <h3>{stock.symbol}</h3>

            <button
              type="button"
              onClick={() => {
                setSymbol(stock.symbol);
                setActivePage("dashboard");
              }}
            >
              Analyze Stock
            </button>

            <button
              type="button"
              onClick={async () => {
                try {
                  await axios.delete(
                    `${API_URL}/saved-stocks/${stock.id}`,
                    {
                      headers: {
                        Authorization: `Bearer ${token}`,
                      },
                    }
                  );

                  await fetchSavedStocks();
                } catch {
                  alert("Unable to remove saved stock.");
                }
              }}
            >
              Remove
            </button>
          </div>
        ))}
      </div>
    )}
  </section>
);
  // Fundamental Analysis page
  const renderFundamentalAnalysis = () => {
  const summary = researchData?.fundamental_findings;
  const data = researchData?.fundamental_analysis?.data;

  if (!summary) {
    return (
      <div className="result-card">
        <h3>Fundamental Analysis</h3>
        <p>Please analyze a stock first.</p>
      </div>
    );
  }

  const metrics = [
    ["Market Capitalization", data?.market_cap, "currency"],
    ["P/E Ratio", data?.pe_ratio, "number"],
    ["Forward P/E", data?.forward_pe, "number"],
    ["Price to Book", data?.price_to_book, "number"],
    ["EPS", data?.eps, "currency"],
    ["Return on Equity", data?.return_on_equity, "percent"],
    ["Return on Assets", data?.return_on_assets, "percent"],
    ["Profit Margin", data?.profit_margin, "percent"],
    ["Operating Margin", data?.operating_margin, "percent"],
    ["Gross Margin", data?.gross_margin, "percent"],
    ["Revenue Growth", data?.revenue_growth, "percent"],
    ["Earnings Growth", data?.earnings_growth, "percent"],
    ["Debt to Equity", data?.debt_to_equity, "number"],
    ["Current Ratio", data?.current_ratio, "number"],
    ["Dividend Yield", data?.dividend_yield, "number"],
    ["Free Cash Flow", data?.free_cash_flow, "currency"],
    ["Total Cash", data?.total_cash, "currency"],
    ["Total Debt", data?.total_debt, "currency"],
  ];

  const formatMetric = (value, type) => {
    if (value === null || value === undefined) return "N/A";

    if (type === "currency") {
  if (Math.abs(value) >= 10000000) {
    return `₹${(value / 10000000).toLocaleString("en-IN", {
      maximumFractionDigits: 2,
    })} Cr`;
  }

  return `₹${formatNumber(value)}`;
}

    if (type === "percent") {
      return `${(value * 100).toFixed(2)}%`;
    }

    return formatNumber(value);
  };

  const score = Number(summary.score);
  const maximumScore = Number(summary.maximum_score);

  const scorePercentage =
    Number.isFinite(score) &&
    Number.isFinite(maximumScore) &&
    maximumScore > 0
      ? Math.max(0, Math.min(100, (score / maximumScore) * 100))
      : 0;

  const health = summary.financial_health || "N/A";

  const getHealthClass = (value) => {
    const status = String(value).toLowerCase();

    if (status.includes("strong") || status.includes("good")) {
      return "health-good";
    }

    if (status.includes("moderate") || status.includes("average")) {
      return "health-moderate";
    }

    if (status.includes("weak") || status.includes("poor")) {
      return "health-poor";
    }

    return "health-neutral";
  };

  const metricGroups = [
    {
      title: "Company Valuation",
      description: "Measures how the market values the company.",
      items: metrics.slice(0, 5),
    },
    {
      title: "Profitability",
      description: "Evaluates the company's ability to generate profits.",
      items: metrics.slice(5, 10),
    },
    {
      title: "Business Growth",
      description: "Measures revenue and earnings growth.",
      items: metrics.slice(10, 12),
    },
    {
      title: "Financial Position",
      description: "Evaluates liquidity, debt and cash position.",
      items: metrics.slice(12),
    },
  ];

  return (
    <section className="fundamental-dashboard">

    <h1
  style={{
    color: "#000000",
    fontSize: "28px",
    fontWeight: "700",
    marginBottom: "8px"
  }}
>
  Fundamental Analysis
</h1>

<p
  style={{
    color: "#19294b",
    fontSize: "15px",
    fontWeight: "400",
    marginTop: "0"
  }}
>
  Financial health and key financial indicators of{" "}
  {data?.company_name || analyzedSymbol}.
</p>


      {/* Financial Health Overview */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>
            <span className={`health-badge ${getHealthClass(health)}`}>
              {health}
            </span>
          </h3>
          <p>Financial Health</p>
        </div>

        <div className="overview-card">
          <h3>
            {summary.score ?? "N/A"} / {summary.maximum_score ?? "N/A"}
          </h3>
          <p>Financial Health Score</p>
        </div>

        <div className="overview-card">
          <h3>₹{formatNumber(data?.current_price)}</h3>
          <p>Current Stock Price</p>
        </div>

      </div>

      {/* Financial Health Score Progress */}
      <div className="result-card">
        <h2>Financial Health Score</h2>

        <div className="score-header">
          <span>Overall Financial Strength</span>

          <strong>
            {Number.isFinite(score) && Number.isFinite(maximumScore)
              ? `${scorePercentage.toFixed(1)}%`
              : "N/A"}
          </strong>
        </div>

        <div className="score-track">
          <div
            className="score-fill"
            style={{ width: `${scorePercentage}%` }}
          />
        </div>

        <p>
          This score summarizes the company's financial health
          based on the available fundamental indicators.
        </p>
      </div>

      {/* Company Overview */}
      <div className="result-card">
        <h2>Company Overview</h2>

        <div className="overview-cards">

          <div className="overview-card">
            <h3>{data?.company_name || "N/A"}</h3>
            <p>Company Name</p>
          </div>

          <div className="overview-card">
            <h3>{data?.sector || "N/A"}</h3>
            <p>Sector</p>
          </div>

          <div className="overview-card">
            <h3>{data?.industry || "N/A"}</h3>
            <p>Industry</p>
          </div>

        </div>
      </div>

      {/* Categorized Financial Metrics */}
      {metricGroups.map((group) => (
        <div className="result-card" key={group.title}>

          <h2>{group.title}</h2>

          <p>{group.description}</p>

          <div className="overview-cards">

            {group.items.map(([label, value, type]) => (
              <div className="overview-card" key={label}>
                <h3>{formatMetric(value, type)}</h3>
                <p>{label}</p>
              </div>
            ))}

          </div>
        </div>
      ))}

      {/* Fundamental Analysis Disclaimer */}
      <div className="result-card">
        <h2>Fundamental Analysis Summary</h2>

        <p>
          Fundamental analysis evaluates a company's financial
          performance, profitability, valuation, growth and
          financial position.
        </p>

        <p>
          These metrics are based on available financial data
          and should be considered alongside technical,
          news and risk analysis.
        </p>
      </div>

    </section>
  );
};

  // Technical Analysis page
  const renderTechnicalAnalysis = () => {
  const summary = researchData?.technical_findings;
  const data = researchData?.technical_analysis;

  if (!summary) {
    return (
      <div className="result-card">
        <h3>Technical Analysis</h3>
        <p>Please analyze a stock first.</p>
      </div>
    );
  }

  const indicators = [
    ["Latest Price", data?.latest_price, "₹"],
    ["SMA 20", data?.moving_averages?.sma_20, "₹"],
    ["SMA 50", data?.moving_averages?.sma_50, "₹"],
    ["EMA 12", data?.moving_averages?.ema_12, "₹"],
    ["EMA 26", data?.moving_averages?.ema_26, "₹"],
    ["RSI", data?.rsi, ""],
    ["MACD", data?.macd, ""],
    ["MACD Signal", data?.macd_signal, ""],
    ["MACD Histogram", data?.macd_histogram, ""],
    ["ADX", data?.adx, ""],
    ["Positive DI (+DI)", data?.plus_di, ""],
    ["Negative DI (-DI)", data?.minus_di, ""],
    ["Bollinger Upper", data?.bollinger_bands?.upper, "₹"],
    ["Bollinger Lower", data?.bollinger_bands?.lower, "₹"],
    ["Support", data?.support, "₹"],
    ["Resistance", data?.resistance, "₹"],
    ["Historical Volatility", data?.historical_volatility, "%"],
  ];

  const formatIndicator = (value, prefix = "") => {
    if (value === null || value === undefined) return "N/A";
    return prefix === "%"
  ? `${formatNumber(value)}%`
  : `${prefix}${formatNumber(value)}`;

  };

  // Trading Signal
  const tradingSignal =
    summary.signal || summary.overall_signal || "N/A";

  const signalClass = String(tradingSignal)
    .toLowerCase()
    .includes("buy")
    ? "technical-positive"
    : String(tradingSignal)
        .toLowerCase()
        .includes("sell")
      ? "technical-negative"
      : "technical-neutral";

  // RSI Interpretation
  const rsi = Number(data?.rsi ?? summary.rsi);

  let rsiStatus = "N/A";
  let rsiClass = "technical-neutral";

  if (Number.isFinite(rsi)) {
    if (rsi >= 70) {
      rsiStatus = "Overbought";
      rsiClass = "technical-negative";
    } else if (rsi <= 30) {
      rsiStatus = "Oversold";
      rsiClass = "technical-positive";
    } else {
      rsiStatus = "Neutral";
      rsiClass = "technical-neutral";
    }
  }

  // Moving Average Comparison
  const sma20 = Number(data?.moving_averages?.sma_20);
  const sma50 = Number(data?.moving_averages?.sma_50);

  let movingAverageSignal = "N/A";
  let movingAverageClass = "technical-neutral";

  if (Number.isFinite(sma20) && Number.isFinite(sma50)) {
    if (sma20 > sma50) {
      movingAverageSignal = "Bullish Alignment";
      movingAverageClass = "technical-positive";
    } else if (sma20 < sma50) {
      movingAverageSignal = "Bearish Alignment";
      movingAverageClass = "technical-negative";
    } else {
      movingAverageSignal = "Neutral Alignment";
    }
  }

  // MACD Interpretation
  const macdHistogram = Number(data?.macd_histogram);

  let macdStatus = "N/A";
  let macdClass = "technical-neutral";

  if (
    data?.macd_histogram !== null &&
    data?.macd_histogram !== undefined &&
    Number.isFinite(macdHistogram)
  ) {
    if (macdHistogram > 0) {
      macdStatus = "Positive Momentum";
      macdClass = "technical-positive";
    } else if (macdHistogram < 0) {
      macdStatus = "Negative Momentum";
      macdClass = "technical-negative";
    } else {
      macdStatus = "Neutral Momentum";
    }
  }

  // ADX Trend Strength
  const adx = Number(data?.adx);

  let adxStatus = "N/A";

  if (Number.isFinite(adx)) {
    if (adx >= 25) {
      adxStatus = "Strong Trend";
    } else {
      adxStatus = "Weak Trend";
    }
  }

  return (
    <section className="technical-dashboard">

    <h1
  style={{
    color: "#000000",
    fontSize: "28px",
    fontWeight: "700",
    marginBottom: "8px"
  }}
>
  Technical Analysis
</h1>

<p
  style={{
    color: "#19294b",
    fontSize: "15px",
    fontWeight: "400",
    marginTop: "0"
  }}
>
  Technical indicators, market trends and historical price movements.
</p>

      {/* Technical Overview */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>
            <span className={`technical-badge ${signalClass}`}>
              {tradingSignal}
            </span>
          </h3>
          <p>Trading Signal</p>
        </div>

        <div className="overview-card">
          <h3>{summary.trend || "N/A"}</h3>
          <p>Market Trend</p>
        </div>

        <div className="overview-card">
          <h3>{formatIndicator(data?.latest_price, "₹")}</h3>
          <p>Latest Stock Price</p>
        </div>

        <div className="overview-card">
          <h3>{formatNumber(data?.rsi ?? summary.rsi)}</h3>
          <p>Relative Strength Index</p>
        </div>

      </div>

      {/* Technical Signal Interpretation */}
      <div className="result-card">

        <h2>Technical Signal Interpretation</h2>

        <div className="overview-cards">

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${rsiClass}`}>
                {rsiStatus}
              </span>
            </h3>
            <p>RSI Interpretation</p>
          </div>

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${movingAverageClass}`}>
                {movingAverageSignal}
              </span>
            </h3>
            <p>Moving Average Signal</p>
          </div>

          <div className="overview-card">
            <h3>
              <span className={`technical-badge ${macdClass}`}>
                {macdStatus}
              </span>
            </h3>
            <p>MACD Momentum</p>
          </div>

          <div className="overview-card">
            <h3>
  <span className={`technical-badge ${
    adxStatus === "Strong Trend"
      ? "technical-positive"
      : adxStatus === "Weak Trend"
        ? "technical-neutral"
        : "technical-neutral"
  }`}>
    {adxStatus}
  </span>
</h3>
            <p>ADX Trend Strength</p>
          </div>

        </div>
      </div>

      {/* Moving Averages */}
      <div className="result-card">

        <h2>Moving Averages</h2>

        <p>
          Moving averages help identify market direction
          and potential trend changes.
        </p>

        <div className="overview-cards">

          {indicators.slice(1, 5).map(([label, value, prefix]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value, prefix)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Momentum Indicators */}
      <div className="result-card">

        <h2>Momentum Indicators</h2>

        <p>
          Momentum indicators evaluate buying pressure,
          selling pressure and market strength.
        </p>

        <div className="overview-cards">

          {indicators.slice(5, 12).map(([label, value]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Price Levels and Volatility */}
      <div className="result-card">

        <h2>Price Levels & Volatility</h2>

        <p>
          Important price levels and volatility measurements
          used to evaluate market behaviour.
        </p>

        <div className="overview-cards">

          {indicators.slice(12).map(([label, value, prefix]) => (
            <div className="overview-card" key={label}>
              <h3>{formatIndicator(value, prefix)}</h3>
              <p>{label}</p>
            </div>
          ))}

        </div>
      </div>

      {/* Technical Analysis Details */}
      <div className="result-card">

        <h2>Technical Analysis Details</h2>

        {Object.entries(summary).map(([key, value]) => (
          <p key={key}>
            <strong>
              {key.replace(/_/g, " ").toUpperCase()}:
            </strong>{" "}
            {displayValue(value)}
          </p>
        ))}

      </div>

      {/* Historical Price Chart */}
      <div className="result-card">
        <h2>Historical Price Chart</h2>
        {renderPriceChart()}
      </div>

    </section>
  );
};
  // News Analysis page
  const renderNewsAnalysis = () => {
    if (!newsData) {
      return (
        <section className="news-dashboard">
          <h1>News Analysis Dashboard</h1>
          <div className="result-card">
            <p>Please analyze a stock first to view its news analysis.</p>
          </div>
        </section>
      );
    }

    const sentimentCards = [
      {
        label: "Positive News",
        value: newsData.positive_articles ?? 0,
      },
      {
        label: "Negative News",
        value: newsData.negative_articles ?? 0,
      },
      {
        label: "Neutral News",
        value: newsData.neutral_articles ?? 0,
      },
      {
        label: "Relevant Articles",
        value: newsData.total_articles ?? 0,
      },
    ];

    return (
      <section className="news-dashboard">
        <h1
  style={{
    color: "#000000",
    fontSize: "28px",
    fontWeight: "700",
    marginBottom: "8px"
  }}
>
  News Analysis
</h1>

<p
  style={{
    color: "#19294b",
    fontSize: "15px",
    fontWeight: "400",
    marginTop: "0"
  }}
>
  Company-focused news monitoring and AI-powered sentiment analysis.
</p>

        {/* Company News Summary */}
        <div className="result-card">
          <h2>
            {newsData.company_name} ({newsData.symbol})
          </h2>

          <h3>
            Overall Sentiment: {newsData.overall_sentiment || "N/A"}
          </h3>

          <p>{newsData.sentiment_explanation}</p>
        </div>

        {/* Sentiment Overview */}
        <div className="overview-cards">
          {sentimentCards.map((item) => (
            <div className="overview-card" key={item.label}>
              <h3>{item.value}</h3>
              <p>{item.label}</p>
            </div>
          ))}
        </div>

        {/* Advanced News Impact Overview */}
        <div className="result-card">
          <h2>News Impact Assessment</h2>

          <div className="overview-cards">
            <div className="overview-card">
              <h3>{newsData.overall_news_impact || "N/A"}</h3>
              <p>Overall News Impact</p>
            </div>

            <div className="overview-card">
              <h3>
                {newsData.average_importance_score ?? 0}/10
              </h3>
              <p>Average Importance Score</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.high_impact_articles ?? 0}</h3>
              <p>High Impact Articles</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.medium_impact_articles ?? 0}</h3>
              <p>Medium Impact Articles</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.low_impact_articles ?? 0}</h3>
              <p>Low Impact Articles</p>
            </div>
          </div>
        </div>

        {/* News Research Quality */}
        <div className="result-card">
          <h2>News Research Quality</h2>

          <div className="overview-cards">
            <div className="overview-card">
              <h3>{newsData.rejected_unrelated_articles ?? 0}</h3>
              <p>Unrelated Articles Filtered</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.conflicting_reports ? "Yes" : "No"}</h3>
              <p>Conflicting Reports</p>
            </div>

            <div className="overview-card">
              <h3>{newsData.analysis_method ? "Active" : "N/A"}</h3>
              <p>Analysis Method</p>
            </div>
          </div>

          <p>
            <strong>Method:</strong>{" "}
            {newsData.analysis_method || "Not available"}
          </p>
        </div>
        {/* News Source Transparency */}
    <div className="result-card">
      <h2>News Source Transparency</h2>

      <div className="overview-cards">
        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.source || "N/A"}
          </h3>
          <p>News Source</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.provider || "N/A"}
          </h3>
          <p>Data Provider</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.articles_with_source_links ?? 0}
          </h3>
          <p>Articles With Source Links</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData?.news_source_transparency?.total_articles ?? 0}
          </h3>
          <p>Total Retrieved Articles</p>
        </div>
      </div>

      <p>
        <strong>Retrieved At:</strong>{" "}
        {researchData?.news_source_transparency?.retrieved_at || "Unavailable"}
      </p>
    </div>
        {/* Sentiment Distribution */}
        <div className="result-card">
          <h2>Sentiment Distribution</h2>

          <ResponsiveContainer width="100%" height={300}>
  <PieChart>
    <Pie
      data={sentimentData.filter((item) => item.value > 0)}
      dataKey="value"
      nameKey="name"
      cx="50%"
      cy="50%"
      outerRadius={90}
      label={({ name, value }) => `${name}: ${value}`}
      labelLine
    >
      <Cell fill="#22c55e" />
      <Cell fill="#ef4444" />
      <Cell fill="#eab308" />
    </Pie>

    <Tooltip />
    <Legend />
  </PieChart>
</ResponsiveContainer>
        </div>

        {/* Latest Company News */}
        <h2>Latest Company News</h2>

        {newsData.articles?.length > 0 ? (
          newsData.articles.map((article, index) => (
            <div
              className="result-card news-article-card"
              key={article.url || index}
            >
              <div className="news-card-header">
                <span className="news-number">
                  ARTICLE {index + 1}
                </span>

                <span
                  className={`sentiment-badge ${
                    article.sentiment?.toLowerCase() || "neutral"
                  }`}
                >
                  {article.sentiment || "Neutral"}
                </span>
              </div>

              <h3>{article.title}</h3>

              <p className="news-publisher">
                📰 {article.publisher || "Unknown publisher"}
              </p>

              <p className="news-date">
                📅 {article.published_date || "Date unavailable"}
              </p>

              <p className="news-summary">
                {article.summary || "No summary available."}
              </p>

              {/* Advanced News Intelligence */}
              <div className="result-card">
                <h4>AI News Intelligence</h4>

                <p>
                 <strong>Business Impact:</strong>{" "}
<span
  className={`impact-badge ${
    (article.business_impact || "low").toLowerCase()
  }`}
>
  {article.business_impact || "N/A"}
</span>
                </p>

                <p>
                  <strong>Potential Stock Impact:</strong>{" "}
<span
  className={`stock-impact-badge ${
    (article.potential_stock_impact || "uncertain")
      .toLowerCase()
      .replace(/\s+/g, "-")
  }`}
>
  {article.potential_stock_impact || "N/A"}
</span>
                </p>

                <p>
                  <strong>Importance Score:</strong>{" "}
                  {article.importance_score ?? 0}/10
                </p>

                <p>
                  <strong>Publisher Assessment:</strong>{" "}
                  {article.credibility || "N/A"}
                </p>
              </div>

              {/* Corporate Events */}
              <div className="corporate-events">
                <strong>Corporate Events:</strong>

                {article.corporate_events?.length > 0 ? (
                  article.corporate_events.map((event, i) => (
                    <span className="event-tag" key={i}>
                      {String(event).replace(/&#x([0-9a-fA-F]+);/g, (_, code) =>
  String.fromCharCode(parseInt(code, 16))
)}
                    </span>
                  ))
                ) : (
                  <span>None</span>
                )}
              </div>

              <p>
                <strong>Company Relevance:</strong>{" "}
                {article.relevance_verified
                  ? "Verified"
                  : "Not verified"}
              </p>

              {article.url && (
                <a
                  href={article.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="news-link"
                >
                  Read Full Article ↗
                </a>
              )}
            </div>
          ))
        ) : (
          <div className="result-card">
            <p>No relevant news articles found.</p>
          </div>
        )}
      </section>
    );
  };

  // Risk Analysis page
  const renderRiskAnalysis = () => {
  const data = researchData?.risk_analysis || researchData?.risk_findings;
    if (!data) {
      return (
        <div className="result-card">
          <h3>Risk Analysis</h3>
          <p>Please analyze a stock first.</p>
        </div>
      );
    }
    const riskLevel = (data.risk_level || "Unknown").toLowerCase();

const riskBadgeClass =
  riskLevel.includes("low")
    ? "risk-low"
    : riskLevel.includes("medium") || riskLevel.includes("moderate")
    ? "risk-medium"
    : riskLevel.includes("high")
    ? "risk-high"
    : "risk-neutral";
    const volatility = Number(data.annualized_volatility);

const volatilityStatus =
  volatility < 20
    ? "Low Volatility"
    : volatility < 35
    ? "Moderate Volatility"
    : "High Volatility";

const volatilityClass =
  volatility < 20
    ? "risk-low"
    : volatility < 35
    ? "risk-medium"
    : "risk-high";
    const riskMetrics = [
      {
        title: "Annualized Volatility",
        value: `${formatNumber(data.annualized_volatility)}%`,
        description: "Measures how much the stock price fluctuates.",
      },
      {
        title: "Maximum Drawdown",
        value: `${formatNumber(data.maximum_drawdown)}%`,
        description: "Largest historical peak-to-trough decline.",
      },
      {
        title: "Value at Risk (95%)",
        value: `${formatNumber(data.value_at_risk_95)}%`,
        description: "Estimated daily loss threshold at 95% confidence.",
      },
      {
        title: "Conditional VaR (95%)",
        value: `${formatNumber(data.conditional_value_at_risk_95)}%`,
        description: "Average loss in the worst 5% of outcomes.",
      },
      {
        title: "Downside Deviation",
        value: `${formatNumber(data.downside_deviation)}%`,
        description: "Measures volatility from negative returns.",
      },
      {
        title: "Sharpe Ratio",
        value: formatNumber(data.sharpe_ratio),
        description: "Measures return relative to total risk.",
      },
    ];

    return (
      <section>
        <h1
  style={{
    color: "#000000",
    fontSize: "28px",
    fontWeight: "700",
    marginBottom: "8px"
  }}
>
  Risk Analysis
</h1>

<p
  style={{
    color: "#19294b",
    fontSize: "15px",
    fontWeight: "400",
    marginTop: "0"
  }}
>
  Advanced evaluation of stock volatility, potential losses, downside risk and risk-adjusted performance.
</p>

        {/* Risk Overview */}
        <div className="overview-cards">
          <div className="overview-card">
            <h3>
  <span className={`risk-badge ${riskBadgeClass}`}>
    {data.risk_level || "N/A"}
  </span>
</h3>
<p>Overall Risk Level</p>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.annualized_volatility)}%</h3>
<p>Annualized Volatility</p>

<span className={`risk-badge ${volatilityClass}`}>
  {volatilityStatus}
</span>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.maximum_drawdown)}%</h3>
<p>Maximum Drawdown</p>

<span className={`risk-badge ${
  data.maximum_drawdown < 20
    ? "risk-low"
    : data.maximum_drawdown < 40
    ? "risk-medium"
    : "risk-high"
}`}>
  {data.maximum_drawdown < 20
    ? "Lower Drawdown"
    : data.maximum_drawdown < 40
    ? "Moderate Drawdown"
    : "High Drawdown"}
</span>
          </div>

          <div className="overview-card">
            <h3>{formatNumber(data.sharpe_ratio)}</h3>
<p>Sharpe Ratio</p>

<span className={`risk-badge ${
  data.sharpe_ratio > 1
    ? "risk-low"
    : data.sharpe_ratio >= 0
    ? "risk-medium"
    : "risk-high"
}`}>
  {data.sharpe_ratio > 1
    ? "Good Risk-Adjusted Return"
    : data.sharpe_ratio >= 0
    ? "Moderate Risk-Adjusted Return"
    : "Negative Risk-Adjusted Return"}
</span>
          </div>
        </div>
        {/* Risk Insights */}
<div className="result-card">
  <h2>Risk Insights</h2>

  <p>
    <strong>Overall Assessment:</strong>{" "}
    {data.risk_level} historical risk based on price volatility
    and downside performance.
  </p>

  <p>
    <strong>Volatility:</strong>{" "}
    {volatilityStatus} at {formatNumber(data.annualized_volatility)}%.
  </p>

  <p>
    <strong>Maximum Drawdown:</strong>{" "}
    {formatNumber(data.maximum_drawdown)}% historical decline.
  </p>

  <p>
    <strong>Sharpe Ratio:</strong>{" "}
    {data.sharpe_ratio < 0
      ? "Negative risk-adjusted historical returns."
      : "Non-negative risk-adjusted historical returns."}
  </p>

  <p>
    <strong>VaR (95%):</strong>{" "}
    Estimated daily loss threshold of{" "}
    {formatNumber(Math.abs(data.value_at_risk_95))}%.
  </p>

  <small>
    These insights are based on historical data and are not predictions
    of future stock performance.
  </small>
</div>
        {/* Risk Assessment */}
        <div className="result-card">
          <h2>Risk Assessment</h2>

          <h3>{data.risk_level || "N/A"} Historical Risk</h3>

          <p>{data.risk_summary || "No risk summary available."}</p>

          <p>
            This assessment is based on historical stock price
            behaviour and statistical risk measurements.
          </p>
        </div>

        {/* Detailed Risk Metrics */}
        <div className="result-card">
          <h2>Detailed Risk Metrics</h2>

          <div className="overview-cards">
            {riskMetrics.map((metric) => (
              <div className="overview-card" key={metric.title}>
                <h3>{metric.value}</h3>
                <p>{metric.title}</p>
                <small>{metric.description}</small>
              </div>
            ))}
          </div>
        </div>

        {/* Understanding Risk */}
        <div className="result-card">
          <h2>Understanding the Risk</h2>

          <p>
            <strong>Volatility:</strong> Higher volatility means
            greater price fluctuations.
          </p>

          <p>
            <strong>Maximum Drawdown:</strong> Shows the largest
            historical decline from a previous peak.
          </p>

          <p>
            <strong>Value at Risk:</strong> Estimates a potential
            daily loss under normal market conditions at the
            selected confidence level.
          </p>

          <p>
            <strong>Conditional VaR:</strong> Estimates the average
            loss when losses exceed the VaR threshold.
          </p>

          <p>
            <strong>Sharpe Ratio:</strong> Helps evaluate how much
            return was generated relative to the risk taken.
          </p>
        </div>
      </section>
    );
  };
  // Generate Markdown Research Report
  const downloadMarkdownReport = (section = "full") => {
    if (!researchData) {
        alert("Please analyze a stock before downloading the report.");
        return;
    }

    const report = researchData;

    // -----------------------------------------
    // 1. Formatting Helpers
    // -----------------------------------------

    const safe = (value, fallback = "N/A") => {
        if (value === null || value === undefined || value === "") {
            return fallback;
        }
        return String(value);
    };

    const number = (value, decimals = 2) => {
        const parsed = Number(value);
        return Number.isFinite(parsed) ? parsed.toFixed(decimals) : "N/A";
    };

    const rupees = (value) => {
        const parsed = Number(value);

        return Number.isFinite(parsed)
            ? `₹${parsed.toLocaleString("en-IN", {
                maximumFractionDigits: 2,
                minimumFractionDigits: 2
            })}`
            : "N/A";
    };

    const percentage = (value, decimals = 2) => {
        const parsed = Number(value);
        return Number.isFinite(parsed)
            ? `${(parsed * 100).toFixed(decimals)}%`
            : "N/A";
    };

    const crore = (value) => {
        const parsed = Number(value);

        return Number.isFinite(parsed)
            ? `₹${(parsed / 10000000).toLocaleString("en-IN", {
                minimumFractionDigits: 2,
                maximumFractionDigits: 2
            })} Cr`
            : "N/A";
    };

    const clean = (value) => {
        return safe(value)
            .replace(/\|/g, "\\|")
            .replace(/\r?\n/g, " ");
    };

    const list = (items) => {
        if (!Array.isArray(items) || items.length === 0) {
            return "- None reported.";
        }

        return items.map(item => `- ${clean(item)}`).join("\n");
    };

    const table = (headers, rows) => {
        if (!rows || rows.length === 0) {
            return "_No data available._";
        }

        return [
            `| ${headers.join(" | ")} |`,
            `| ${headers.map(() => "---").join(" | ")} |`,
            ...rows.map(row => `| ${row.map(clean).join(" | ")} |`)
        ].join("\n");
    };

    const execution = (agent) => {
        return agent?._execution || {};
    };

    // -----------------------------------------
    // 2. Extract Analysis Data
    // -----------------------------------------

    const fundamental = report.fundamental_analysis || {};
    const fundamentalData = fundamental.data || {};
    const financialAssessment = fundamental.financial_assessment || {};

    const technical = report.technical_analysis || {};
    const movingAverages = technical.moving_averages || {};
    const bollinger = technical.bollinger_bands || {};

    const news = report.news_analysis || {};
    const articles = Array.isArray(news.articles) ? news.articles : [];

    const risk = report.risk_analysis || {};

    const scoreBreakdown = report.research_score_breakdown || {};

    // -----------------------------------------
    // 3. Fundamental Analysis
    // -----------------------------------------

    const fundamentalRows = [
        ["Company", fundamentalData.company_name],
        ["Sector", fundamentalData.sector],
        ["Industry", fundamentalData.industry],
        ["Market Capitalisation", crore(fundamentalData.market_cap)],
        ["Current Price", rupees(fundamentalData.current_price)],
        ["P/E Ratio", number(fundamentalData.pe_ratio)],
        ["Forward P/E", number(fundamentalData.forward_pe)],
        ["Price to Book", number(fundamentalData.price_to_book)],
        ["EPS", rupees(fundamentalData.eps)],
        ["Return on Equity", percentage(fundamentalData.return_on_equity)],
        ["Return on Assets", percentage(fundamentalData.return_on_assets)],
        ["Profit Margin", percentage(fundamentalData.profit_margin)],
        ["Operating Margin", percentage(fundamentalData.operating_margin)],
        ["Gross Margin", percentage(fundamentalData.gross_margin)],
        ["Revenue Growth", percentage(fundamentalData.revenue_growth)],
        ["Earnings Growth", percentage(fundamentalData.earnings_growth)],
        ["Debt to Equity", number(fundamentalData.debt_to_equity)],
        ["Current Ratio", number(fundamentalData.current_ratio)],
        ["Dividend Yield", `${number(fundamentalData.dividend_yield)}%`],
        ["Free Cash Flow", crore(fundamentalData.free_cash_flow)],
        ["Total Cash", crore(fundamentalData.total_cash)],
        ["Total Debt", crore(fundamentalData.total_debt)]
    ];

    // -----------------------------------------
    // 4. Technical Analysis
    // -----------------------------------------

    const technicalRows = [
        ["Latest Price", rupees(technical.latest_price)],
        ["SMA 20", rupees(movingAverages.sma_20)],
        ["SMA 50", rupees(movingAverages.sma_50)],
        ["EMA 12", rupees(movingAverages.ema_12)],
        ["EMA 26", rupees(movingAverages.ema_26)],
        ["RSI", number(technical.rsi)],
        ["RSI Signal", technical.rsi_signal],
        ["MACD", number(technical.macd)],
        ["MACD Signal", number(technical.macd_signal)],
        ["MACD Histogram", number(technical.macd_histogram)],
        ["MACD Interpretation", technical.macd_interpretation],
        ["ADX", number(technical.adx)],
        ["ADX Strength", technical.adx_strength],
        ["ADX Direction", technical.adx_direction],
        ["Positive DI", number(technical.plus_di)],
        ["Negative DI", number(technical.minus_di)],
        ["Crossover", technical.crossover],
        ["Bollinger Upper Band", rupees(bollinger.upper)],
        ["Bollinger Lower Band", rupees(bollinger.lower)],
        ["Support", rupees(technical.support)],
        ["Resistance", rupees(technical.resistance)],
        ["Historical Volatility", `${number(technical.historical_volatility)}%`],
        ["Bullish Conditions", technical.bullish_points],
        ["Bearish Conditions", technical.bearish_points]
    ];

    // -----------------------------------------
    // 5. News Analysis
    // -----------------------------------------

    let newsContent = `
### News Overview

| Metric | Value |
|---|---|
| News Source | ${clean(news.news_source)} |
| Total Articles | ${clean(news.total_articles)} |
| Relevant Articles | ${articles.length} |
| Rejected Unrelated Articles | ${clean(news.rejected_unrelated_articles)} |
| Positive Articles | ${clean(news.positive_articles)} |
| Negative Articles | ${clean(news.negative_articles)} |
| Neutral Articles | ${clean(news.neutral_articles)} |
| Overall Sentiment | ${clean(news.overall_sentiment)} |
| Overall News Impact | ${clean(news.overall_news_impact)} |
| Average Importance Score | ${number(news.average_importance_score)} |
| Conflicting Reports | ${clean(news.conflicting_reports)} |

**Sentiment Explanation:** ${safe(news.sentiment_explanation)}

`;

    if (articles.length > 0) {
        articles.forEach((article, index) => {
            const articleUrl = article.url || "";
            const validUrl = /^https?:\/\//i.test(articleUrl);

            newsContent += `
### Article ${index + 1}: ${safe(article.title)}

- **Publisher:** ${safe(article.publisher)}
- **Published Date:** ${safe(article.published_date)}
- **Sentiment:** ${safe(article.sentiment)}
- **Business Impact:** ${safe(article.business_impact)}
- **Potential Stock Impact:** ${safe(article.potential_stock_impact)}
- **Importance Score:** ${safe(article.importance_score)}
- **Corporate Events:** ${Array.isArray(article.corporate_events)
                    ? article.corporate_events.join(", ")
                    : "N/A"}
- **Relevance Verified:** ${safe(article.relevance_verified)}
- **Source Credibility:** ${safe(article.credibility)}

**Summary:** ${safe(article.summary)}

${validUrl
                    ? `[Open News Article](${articleUrl})`
                    : "_Article link unavailable._"}

---
`;
        });
    } else {
        newsContent += "_No relevant news articles available._\n";
    }

    // -----------------------------------------
    // 6. Risk Analysis
    // -----------------------------------------

    const riskRows = [
        ["Risk Level", risk.risk_level],
        ["Annualised Volatility", `${number(risk.annualized_volatility)}%`],
        ["Maximum Drawdown", `${number(risk.maximum_drawdown)}%`],
        ["Value at Risk (95%)", `${number(risk.value_at_risk_95)}%`],
        ["Conditional VaR (95%)", `${number(risk.conditional_value_at_risk_95)}%`],
        ["Downside Deviation", `${number(risk.downside_deviation)}%`],
        ["Sharpe Ratio", number(risk.sharpe_ratio)]
    ];

    // -----------------------------------------
    // 7. Agent Execution Summary
    // -----------------------------------------

    const agentNames = [
        ["Fundamental", fundamental],
        ["Technical", technical],
        ["News", news],
        ["Risk", risk]
    ];

    const agentExecutionRows = agentNames.map(([name, agent]) => {
        const details = execution(agent);

        return [
            name,
            safe(details.status),
            safe(details.attempts),
            `${number(details.duration_seconds)} seconds`,
            safe(details.started_at)
        ];
    });

    // -----------------------------------------
    // 8. Research Score Breakdown
    // -----------------------------------------

    const scoreRows = Object.entries(scoreBreakdown).map(
        ([name, details]) => [
            name.charAt(0).toUpperCase() + name.slice(1),
            `${safe(details.earned, 0)} / ${safe(details.maximum, 0)}`
        ]
    );

    // -----------------------------------------
    // 9. Missing Data
    // -----------------------------------------

    const missingDataRows = Object.entries(
        report.missing_data || {}
    ).map(([agent, fields]) => [
        agent,
        Array.isArray(fields) && fields.length > 0
            ? fields.join(", ")
            : "None"
    ]);

    // -----------------------------------------
// 10. Individual Section Reports
// -----------------------------------------

const sectionReports = {

    executive: `
# STOCKMIND AI
## Executive Summary

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

**Generated At:** ${new Date().toLocaleString("en-IN")}

## Research Overview

| Metric | Result |
|---|---|
| Research Score | ${safe(report.research_score)}/10 |
| Overall Assessment | ${safe(report.overall_assessment)} |
| Score Coverage | ${safe(report.research_score_coverage)}% |
| Agents Completed | ${safe(report.completed_agents)} / ${safe(report.total_agents)} |
| Failed Agents | ${safe(report.failed_agents, 0)} |
| Partially Completed Agents | ${safe(report.partially_completed_agents, 0)} |
| Conflicts Detected | ${safe(report.conflict_detected, 0)} |

## Research Score Breakdown

${table(["Agent", "Score"], scoreRows)}

## Agent Findings

- **Fundamental Agent:** ${safe(report.executive_summary?.fundamental, "See Fundamental Analysis section for details.")}
- **Technical Agent:** ${safe(report.executive_summary?.technical, "See Technical Analysis section for details.")}
- **News Agent:** ${safe(report.executive_summary?.news, "See News Analysis section for details.")}
- **Risk Agent:** ${safe(report.executive_summary?.risk, "See Risk Analysis section for details.")}

## AI Overall Interpretation

The consolidated research assessment is **${safe(report.overall_assessment)}**.

This assessment combines the available findings from all four research agents. It is an AI-generated interpretation and not a guarantee of future stock performance.

## Research Strengths

${list(report.strengths)}

## Research Concerns

${list(report.concerns)}

## Research Warnings

${list(report.research_warnings)}

## Disclaimer

${safe(report.disclaimer, "For educational and research purposes only.")}
`,

    fundamental: `
# STOCKMIND AI
## Fundamental Analysis

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

**Financial Health:** ${safe(financialAssessment.financial_health)}

**Fundamental Score:** ${safe(financialAssessment.score)}/${safe(financialAssessment.maximum_score)}

**Evaluated Metrics:** ${safe(financialAssessment.evaluated_metrics)}

### Financial Metrics

${table(["Metric", "Value"], fundamentalRows)}

**Data Source:** ${safe(fundamental.data_source)}

**Data Provider:** ${safe(fundamental.data_provider)}

**Retrieved At:** ${safe(fundamental.retrieved_at)}

## Disclaimer

${safe(report.disclaimer, "For educational and research purposes only.")}
`,

    technical: `
# STOCKMIND AI
## Technical Analysis

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

**Overall Signal:** ${safe(technical.overall_signal)}

**Trend:** ${safe(technical.trend)}

**Explanation:** ${safe(technical.signal_explanation)}

### Technical Indicators

${table(["Indicator", "Value"], technicalRows)}

**Data Source:** ${safe(technical.data_source)}

**Data Provider:** ${safe(technical.data_provider)}

**Retrieved At:** ${safe(technical.retrieved_at)}

## Disclaimer

${safe(report.disclaimer, "For educational and research purposes only.")}
`,

    news: `
# STOCKMIND AI
## News and Sentiment Analysis

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

${newsContent}

**Analysis Method:** ${safe(news.analysis_method)}

**Data Source:** ${safe(news.news_source)}

**Retrieved At:** ${safe(news.news_retrieved_at)}

## Disclaimer

${safe(report.disclaimer, "For educational and research purposes only.")}
`,

    risk: `
# STOCKMIND AI
## Risk Analysis

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

**Risk Level:** ${safe(risk.risk_level)}

**Risk Summary:** ${safe(risk.risk_summary)}

### Risk Metrics

${table(["Risk Metric", "Value"], riskRows)}

**Data Source:** ${safe(risk.data_source)}

**Data Provider:** ${safe(risk.data_provider)}

**Retrieved At:** ${safe(risk.retrieved_at)}

## Disclaimer

${safe(report.disclaimer, "For educational and research purposes only.")}
`
};

    // -----------------------------------------
    // 11. Complete Markdown Report
    // -----------------------------------------

    const markdown = `
# STOCKMIND AI
## Multi-Agent Stock Research Report

**Company:** ${safe(report.company_name)}

**Stock Symbol:** ${safe(report.symbol, symbol)}

**Generated At:** ${new Date().toLocaleString("en-IN")}

---

## 1. Research Overview

| Metric | Result |
|---|---|
| Research Score | ${safe(report.research_score)}/10 |
| Overall Assessment | ${safe(report.overall_assessment)} |
| Score Coverage | ${safe(report.research_score_coverage)}% |
| Agents Completed | ${safe(report.completed_agents)} / ${safe(report.total_agents)} |
| Failed Agents | ${safe(report.failed_agents, 0)} |
| Partially Completed Agents | ${safe(report.partially_completed_agents, 0)} |
| Conflicts Detected | ${safe(report.conflict_detected)} |

### Research Score Breakdown

${scoreRows.length ? table(["Agent", "Score"], scoreRows) : "_Score breakdown unavailable._"}

---

## 2. Executive Summary

${safe(report.executive_summary, "No executive summary available.")}

---

## 3. Fundamental Analysis

**Financial Health:** ${safe(financialAssessment.financial_health)}

**Fundamental Score:** ${safe(financialAssessment.score)}/${safe(financialAssessment.maximum_score)}

**Evaluated Metrics:** ${safe(financialAssessment.evaluated_metrics)}

### Financial Metrics

${table(["Metric", "Value"], fundamentalRows)}

**Data Source:** ${safe(fundamental.data_source)}

**Data Provider:** ${safe(fundamental.data_provider)}

**Retrieved At:** ${safe(fundamental.retrieved_at)}

---

## 4. Technical Analysis

**Overall Signal:** ${safe(technical.overall_signal)}

**Trend:** ${safe(technical.trend)}

**Explanation:** ${safe(technical.signal_explanation)}

### Technical Indicators

${table(["Indicator", "Value"], technicalRows)}

**Data Source:** ${safe(technical.data_source)}

**Data Provider:** ${safe(technical.data_provider)}

**Retrieved At:** ${safe(technical.retrieved_at)}

---

## 5. News and Sentiment Analysis

${newsContent}

**Analysis Method:** ${safe(news.analysis_method)}

**Data Source:** ${safe(news.news_source)}

**Retrieved At:** ${safe(news.news_retrieved_at)}

---

## 6. Risk Analysis

**Risk Level:** ${safe(risk.risk_level)}

**Risk Summary:** ${safe(risk.risk_summary)}

### Risk Metrics

${table(["Risk Metric", "Value"], riskRows)}

**Data Source:** ${safe(risk.data_source)}

**Data Provider:** ${safe(risk.data_provider)}

**Retrieved At:** ${safe(risk.retrieved_at)}

---

## 7. Research Strengths

${list(report.strengths)}

---

## 8. Research Concerns

${list(report.concerns)}

---

## 9. Research Warnings

${list(report.research_warnings)}

---

## 10. Missing Data

${missingDataRows.length
            ? table(["Agent", "Missing Fields"], missingDataRows)
            : "_No missing data information available._"}

---

## 11. Cross-Agent Conflicts

${Array.isArray(report.cross_agent_conflicts) &&
            report.cross_agent_conflicts.length > 0
            ? list(report.cross_agent_conflicts)
            : "_No cross-agent conflicts detected._"}

---

## 12. Agent Execution Summary

${table(
                ["Agent", "Status", "Attempts", "Duration", "Started At"],
                agentExecutionRows
            )}

---

## 13. Data Sources and Methodology

- **Stock Data Provider:** Yahoo Finance through yfinance.
- **Fundamental Analysis:** Financial metrics and rule-based financial health assessment.
- **Technical Analysis:** Technical indicators and rule-based trading signal.
- **News Analysis:** Company relevance filtering and keyword-based sentiment analysis.
- **Risk Analysis:** Historical volatility, drawdown and risk measurements.
- **Supervisor:** Combines agent findings, identifies conflicts and calculates the consolidated research score.

### Information Classification

- **Retrieved Facts:** Company information, financial data, historical prices and news articles.
- **Calculated Metrics:** Technical indicators, financial ratios and risk measurements.
- **AI Interpretation:** Consolidated research assessment and executive summary based on agent findings.

---

## 14. Disclaimer

${safe(
                report.disclaimer,
                "This report is for educational and research purposes only and does not constitute investment advice."
            )}

---

**Generated by StockMind AI**

*Multi-Agent Stock Research System*
`;

    // -----------------------------------------
    // 12. Select Report
    // -----------------------------------------

    const sectionTitles = {
        full: "Complete_Report",
        executive: "Executive_Summary",
        fundamental: "Fundamental_Analysis",
        technical: "Technical_Analysis",
        news: "News_Analysis",
        risk: "Risk_Analysis"
    };

    const outputMarkdown = sectionReports[section] || markdown;
    const fileName = sectionTitles[section] || "Complete_Report";

    // -----------------------------------------
    // 13. Download Markdown File
    // -----------------------------------------

    const blob = new Blob([outputMarkdown], {
        type: "text/markdown;charset=utf-8"
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");

    link.href = url;
    link.download = `${symbol}_StockMind_${fileName}.md`;

    document.body.appendChild(link);
    link.click();
    document.body.removeChild(link);

    setTimeout(() => URL.revokeObjectURL(url), 1000);
};
// Generate PDF Research Report
  // Generate Professional PDF Research Report
  const downloadPDFReport = (section = "full") => {
    if (!researchData) {
        alert("Please analyze a stock before downloading the report.");
        return;
    }

    const report = researchData;
    const pdf = new jsPDF();

    const pageWidth = pdf.internal.pageSize.getWidth();
    const pageHeight = pdf.internal.pageSize.getHeight();

    const margin = 15;
    const contentWidth = pageWidth - margin * 2;

    let y = 20;

    // --------------------------------
    // 1. Extract Analysis Data
    // --------------------------------

    const fundamental =
        report.fundamental_analysis ||
        report.fundamental_findings || {};
    const technical =
        report.technical_analysis ||
        report.technical_findings || {};

    const news = report.news_analysis || {};
    const risk = report.risk_analysis || {};

    const breakdown = report.research_score_breakdown || {};

    const company = report.company_name || report.symbol || symbol;
    const stockSymbol = report.symbol || symbol;

    const sectionTitles = {
        full: "Complete_Report",
        executive: "Executive_Summary",
        fundamental: "Fundamental_Analysis",
        technical: "Technical_Analysis",
        news: "News_Analysis",
        risk: "Risk_Analysis"
    };

    const reportTitle = sectionTitles[section]
        ? sectionTitles[section].replace(/_/g, " ")
        : "Complete Report";

    const isFull = section === "full";

    const includes = (name) =>
        isFull || section === name;

    // --------------------------------
    // 2. Date Formatting
    // --------------------------------

    const formatDateTime = (value) => {
        if (!value) return "Not available";

        const date = new Date(value);

        if (isNaN(date.getTime())) {
            return String(value);
        }

        return date.toLocaleString("en-IN", {
            day: "2-digit",
            month: "short",
            year: "numeric",
            hour: "2-digit",
            minute: "2-digit",
            hour12: true,
            timeZone: "Asia/Kolkata"
        });
    };

    // --------------------------------
    // 3. Page Overflow
    // --------------------------------

    const checkPage = (height = 10) => {
        if (y + height > pageHeight - 18) {
            pdf.addPage();
            y = 20;
        }
    };

    // --------------------------------
    // 4. Main Section Title
    // --------------------------------

    const addTitle = (title) => {
        checkPage(20);

        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(14);
        pdf.setTextColor(37, 99, 235);

        pdf.text(title, margin, y);

        y += 9;

        pdf.setDrawColor(200, 200, 200);
        pdf.line(margin, y, pageWidth - margin, y);

        y += 8;
    };

    // --------------------------------
    // 5. Subsection Heading
    // --------------------------------

    const addHeading = (heading) => {
        checkPage(14);

        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(11);
        pdf.setTextColor(30, 64, 175);

        pdf.text(heading, margin, y);

        y += 8;
    };

    // --------------------------------
    // 6. Normal Text
    // --------------------------------

    const addText = (text) => {
        if (
            text === null ||
            text === undefined ||
            text === ""
        ) {
            return;
        }

        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(9);
        pdf.setTextColor(50, 50, 50);

        const lines = pdf.splitTextToSize(
            String(text),
            contentWidth
        );

        lines.forEach((line) => {
            checkPage(6);
            pdf.text(line, margin, y);
            y += 5;
        });

        y += 2;
    };

    // --------------------------------
    // 7. Key-Value Formatting
    // --------------------------------

    const addField = (label, value) => {
        if (
            value === null ||
            value === undefined ||
            typeof value === "object"
        ) {
            return;
        }

        checkPage(8);

        if (
            typeof value === "number" &&
            !Number.isInteger(value)
        ) {
            value = value.toFixed(2);
        }

        const formattedLabel = String(label)
            .replace(/_/g, " ")
            .replace(/\b\w/g, char => char.toUpperCase())
            .replace(/\bRsi\b/g, "RSI")
            .replace(/\bMacd\b/g, "MACD");

        const labelText = `${formattedLabel}: `;

        pdf.setFont("helvetica", "bold");
        pdf.setFontSize(9);
        pdf.setTextColor(40, 40, 40);

        pdf.text(labelText, margin, y);

        const labelWidth = Math.min(
            pdf.getTextWidth(labelText) + 3,
            contentWidth * 0.45
        );

        pdf.setFont("helvetica", "normal");

        const valueLines = pdf.splitTextToSize(
            String(value),
            contentWidth - labelWidth
        );

        pdf.text(
            valueLines[0],
            margin + labelWidth,
            y
        );

        y += 5;

        valueLines.slice(1).forEach(line => {
            checkPage(6);
            pdf.text(line, margin + 3, y);
            y += 5;
        });

        y += 1;
    };

    // --------------------------------
    // 8. Clickable Article URL
    // --------------------------------

    const addLink = (url) => {
        if (
            typeof url !== "string" ||
            !/^https?:\/\//i.test(url)
        ) {
            addText("Article link unavailable.");
            return;
        }

        checkPage(8);

        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(9);
        pdf.setTextColor(37, 99, 235);

        const linkText = "Open News Article";

        pdf.text(linkText, margin, y);

        pdf.link(
            margin,
            y - 4,
            pdf.getTextWidth(linkText),
            5,
            { url }
        );

        y += 7;
    };

    // --------------------------------
    // 9. Recursive Report Details
    // --------------------------------

    const addDetails = (data, level = 0) => {
        if (data === null || data === undefined) {
            return;
        }

        if (Array.isArray(data)) {
            if (data.length === 0) {
                addText("No information available.");
                return;
            }

            data.forEach((item, index) => {
                if (
                    typeof item === "object" &&
                    item !== null
                ) {
                    addHeading(`Item ${index + 1}`);
                    addDetails(item, level + 1);
                } else {
                    addText(`• ${item}`);
                }
            });

            return;
        }

        if (typeof data === "object") {
            const entries = Object.entries(data);

            if (entries.length === 0) {
                addText("No information available.");
                return;
            }

            entries.forEach(([key, originalValue]) => {
                let value = originalValue;

                if (value === null || value === undefined) {
                    return;
                }

                const label = key
                    .replace(/_/g, " ")
                    .replace(/\b\w/g, char => char.toUpperCase());

                if (
                    typeof value === "string" &&
                    /^(url|article_url|source_url)$/i.test(key)
                ) {
                    addLink(value);
                    return;
                }

                if (
                    typeof value === "string" &&
                    /(retrieved_at|started_at|finished_at|published_date|published_at|generated_at)/i.test(key)
                ) {
                    value = formatDateTime(value);
                }

                if (typeof value === "object") {
                    checkPage(12);

                    pdf.setFont("helvetica", "bold");
                    pdf.setFontSize(9);
                    pdf.setTextColor(55, 65, 81);

                    pdf.text(
                        label,
                        margin + level * 3,
                        y
                    );

                    y += 6;

                    addDetails(value, level + 1);
                } else {
                    addField(label, value);
                }
            });

            return;
        }

        addText(data);
    };

    // --------------------------------
    // 10. Report Header
    // --------------------------------

    pdf.setFont("helvetica", "bold");
    pdf.setFontSize(21);
    pdf.setTextColor(37, 99, 235);

    pdf.text("STOCKMIND AI", margin, y);

    y += 10;

    pdf.setFontSize(13);
    pdf.setTextColor(40, 40, 40);

    pdf.text(reportTitle.toUpperCase(), margin, y);

    y += 13;

    addField("Company", company);
    addField("Stock Symbol", stockSymbol);
    addField("Generated At", formatDateTime(new Date()));

    // --------------------------------
    // 11. Executive Summary
    // --------------------------------

    if (includes("executive")) {
        addTitle("RESEARCH OVERVIEW");

        addField(
            "Research Score",
            `${report.research_score ?? "N/A"}/10`
        );

        addField(
            "Overall Assessment",
            report.overall_assessment || "N/A"
        );

        addField(
            "Score Coverage",
            `${report.research_score_coverage ?? "N/A"}%`
        );

        addField(
            "Agents Completed",
            `${report.completed_agents ?? 0}/${report.total_agents ?? 4}`
        );

        addField("Failed Agents", report.failed_agents ?? 0);

        addField(
            "Partially Completed Agents",
            report.partially_completed_agents ?? 0
        );

        addField(
            "Conflicts Detected",
            report.conflict_detected ?? false
        );

        addTitle("RESEARCH SCORE BREAKDOWN");

        [
            ["Fundamental Analysis", "fundamental"],
            ["Technical Analysis", "technical"],
            ["News Analysis", "news"],
            ["Risk Analysis", "risk"]
        ].forEach(([label, key]) => {
            const item = breakdown[key];

            addField(
                label,
                item
                    ? `${item.earned}/${item.maximum}`
                    : "N/A"
            );
        });

        addTitle("EXECUTIVE SUMMARY");

        addText(
            typeof report.executive_summary === "string"
                ? report.executive_summary
                : "See the individual agent findings below."
        );

        addHeading("Agent Findings");

        addField(
            "Fundamental Agent",
            fundamental.financial_assessment?.financial_health ||
            fundamental.financial_health ||
            "See Fundamental Analysis"
        );

        addField(
            "Technical Agent",
            technical.overall_signal || "See Technical Analysis"
        );

        addField(
            "Technical Trend",
            technical.trend || "N/A"
        );

        addField(
            "News Agent",
            news.overall_sentiment || "See News Analysis"
        );

        addField(
            "Risk Agent",
            risk.risk_level || "See Risk Analysis"
        );

        addTitle("RESEARCH STRENGTHS");
        addDetails(report.strengths || []);

        addTitle("RESEARCH CONCERNS");
        addDetails(report.concerns || []);

        addTitle("RESEARCH WARNINGS");
        addDetails(report.research_warnings || []);

        addTitle("DISCLAIMER");

        addText(
            report.disclaimer ||
            "For educational and research purposes only."
        );
    }

    // --------------------------------
    // 12. Fundamental Analysis
    // --------------------------------

    if (includes("fundamental")) {
        addTitle("FUNDAMENTAL ANALYSIS");

        addDetails(fundamental);

        addTitle("DISCLAIMER");

        addText(report.disclaimer || "For educational and research purposes only.");
    }

    // --------------------------------
    // 13. Technical Analysis
    // --------------------------------

    if (includes("technical")) {
        addTitle("TECHNICAL ANALYSIS");

        addDetails(technical);

        addTitle("DISCLAIMER");

        addText(report.disclaimer || "For educational and research purposes only.");
    }

    // --------------------------------
    // 14. News Analysis
    // --------------------------------

    if (includes("news")) {
        addTitle("NEWS AND SENTIMENT ANALYSIS");

        addDetails(news);

        addTitle("DISCLAIMER");

        addText(report.disclaimer || "For educational and research purposes only.");
    }

    // --------------------------------
    // 15. Risk Analysis
    // --------------------------------

    if (includes("risk")) {
        addTitle("RISK ANALYSIS");

        addDetails(risk);

        addTitle("DISCLAIMER");

        addText(report.disclaimer || "For educational and research purposes only.");
    }

    // --------------------------------
    // 16. Complete Report Sections
    // --------------------------------

    if (isFull) {
        addTitle("AI AGENT EXECUTION STATUS");

        [
            ["Fundamental Agent", fundamental],
            ["Technical Agent", technical],
            ["News Agent", news],
            ["Risk Agent", risk]
        ].forEach(([name, agent]) => {
            const execution = agent._execution || {};

            addField(
                name,
                execution.status || "Unknown"
            );

            addField(
                `${name} Attempts`,
                execution.attempts ?? "N/A"
            );

            addField(
                `${name} Duration`,
                execution.duration_seconds != null
                    ? `${execution.duration_seconds} seconds`
                    : "N/A"
            );

            addField(
                `${name} Started At`,
                formatDateTime(execution.started_at)
            );
        });

        addTitle("DATA QUALITY AND CONFLICT DETECTION");

        addHeading("Missing Data");

        const missingData = report.missing_data || {};

        if (Object.keys(missingData).length > 0) {
            Object.entries(missingData).forEach(([agent, fields]) => {
                addField(
                    agent,
                    Array.isArray(fields) && fields.length
                        ? fields.join(", ")
                        : "None"
                );
            });
        } else {
            addText("No missing data information available.");
        }

        addHeading("Cross-Agent Conflicts");

        if (
            Array.isArray(report.cross_agent_conflicts) &&
            report.cross_agent_conflicts.length > 0
        ) {
            addDetails(report.cross_agent_conflicts);
        } else {
            addText("No cross-agent conflicts detected.");
        }

        addTitle("RESEARCH METHODOLOGY");

        addText(
            "The LangGraph Supervisor coordinates four specialized agents. Their findings are combined into a consolidated research report."
        );

        addText(
            "Fundamental Analysis evaluates financial health. Technical Analysis evaluates price trends and indicators. News Analysis evaluates relevant company news. Risk Analysis measures historical volatility and downside risk."
        );

        addTitle("INFORMATION CLASSIFICATION");

        addField(
            "Factual Data",
            "Retrieved company information, stock prices and news."
        );

        addField(
            "Calculated Metrics",
            "Financial ratios, technical indicators and historical risk measurements."
        );

        addField(
            "AI-Generated Interpretation",
            "Rule-based assessments, weighted research score and consolidated findings."
        );

        addTitle("DISCLAIMER");

        addText(
            report.disclaimer ||
            "This report is for educational and research purposes only and does not constitute investment advice."
        );
    }

    // --------------------------------
    // 17. Page Numbers
    // --------------------------------

    const totalPages = pdf.internal.getNumberOfPages();

    for (let page = 1; page <= totalPages; page++) {
        pdf.setPage(page);

        pdf.setFont("helvetica", "normal");
        pdf.setFontSize(8);
        pdf.setTextColor(120, 120, 120);

        pdf.text(
            `StockMind AI | Page ${page} of ${totalPages}`,
            pageWidth / 2,
            pageHeight - 8,
            { align: "center" }
        );
    }

    // --------------------------------
    // 18. Download PDF
    // --------------------------------

    const fileName =
        `${stockSymbol}_StockMind_${sectionTitles[section] || "Complete_Report"}.pdf`;

    pdf.save(fileName);
};
  // Complete AI Research Report
  const renderResearchReport = () => {
  if (!researchData) {
    return (
      <div className="result-card">
        <h3>AI Research Report</h3>
        <p>Please analyze a stock first to generate the report.</p>
      </div>
    );
  }

  const score = researchData.research_score ?? 0;
  const formatCrores = (value) => {
    if (value == null || isNaN(value)) return "N/A";

    return (value / 10000000).toLocaleString("en-IN", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
};
  const fundamental =
    researchData.fundamental_analysis ||
    researchData.fundamental_findings || {};

const fundamentalData = fundamental.data || fundamental;

const financialAssessment =
    fundamental.financial_assessment ||
    researchData.fundamental_findings ||
    fundamental;

const technical =
    researchData.technical_findings || {};

const news =
    researchData.news_analysis ||
    researchData.news_findings || {};

const risk =
    researchData.risk_analysis ||
    researchData.risk_findings || {};
  // Agent execution details
  const agents = [
    {
        name: "Fundamental Agent",
        status: researchData.agent_status?.fundamental,
        result: financialAssessment.financial_health || "N/A",
detail: `Financial Health Score: ${financialAssessment.score ?? "N/A"}/${financialAssessment.maximum_score ?? "N/A"}`,
        execution: researchData.agent_execution?.fundamental,
    },
    {
        name: "Technical Agent",
        status: researchData.agent_status?.technical,
        result: technical.signal || "N/A",
        detail: `Trend: ${technical.trend || "N/A"}`,
        execution: researchData.agent_execution?.technical,
    },
    {
    name: "News Agent",
    status: researchData.agent_status?.news,
    result: researchData.news_findings?.sentiment || "N/A",
    detail: `Relevant Articles: ${
        researchData.news_findings?.relevant_articles ?? 0
    }`,
    execution: researchData.agent_execution?.news,
},
    {
        name: "Risk Agent",
        status: researchData.agent_status?.risk,
        result: risk.risk_level || "N/A",
        detail: `Annualized Volatility: ${formatNumber(risk.annualized_volatility)}%`,
        execution: researchData.agent_execution?.risk,
    },
];
  // Overall assessment badge
  const assessment = String(
    researchData.overall_assessment || ""
  ).toLowerCase();

  const verdictClass =
    assessment.includes("positive") || assessment.includes("buy")
      ? "verdict-positive"
      : assessment.includes("negative") || assessment.includes("sell")
      ? "verdict-negative"
      : "verdict-neutral";

  return (
    <section className="research-dashboard">

      <h1
  style={{
    color: "#000000",
    fontSize: "28px",
    fontWeight: "700",
    marginBottom: "8px"
  }}
>
  AI Research Report
</h1>

<p
  style={{
    color: "#19294b",
    fontSize: "15px",
    fontWeight: "400",
    marginTop: "0"
  }}
>
  Consolidated stock research generated by four specialized agents coordinated through the LangGraph Supervisor.
</p>

      {/* Company Overview */}
      <div className="result-header">
        <div>
          <h2>{researchData.company_name || researchData.symbol}</h2>
          <p>{researchData.symbol}</p>
        </div>

        <div className="assessment">
          <span>Overall Assessment</span>
          <h2>
            <span className={`research-verdict ${verdictClass}`}>
              {researchData.overall_assessment || "N/A"}
            </span>
          </h2>
        </div>
      </div>

      {/* Research Overview Cards */}
      <div className="overview-cards">

        <div className="overview-card">
          <h3>{formatNumber(score, 0)}/10</h3>
          <p>Research Score</p>
        </div>

        <div className="overview-card">
          <h3>
            {researchData.completed_agents ?? 0}/
            {researchData.total_agents ?? 4}
          </h3>
          <p>Agents Completed</p>
        </div>

        <div className="overview-card">
          <h3>{researchData.symbol}</h3>
          <p>Analyzed Stock</p>
        </div>

        <div className="overview-card">
          <h3>{researchData.overall_assessment || "N/A"}</h3>
          <p>Research Verdict</p>
        </div>
      </div>
      {/* Research Score */}
<div className="result-card">
    <h2>Research Score</h2>

    <div style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        marginTop: "20px"
    }}>
        <div style={{
            width: "150px",
            height: "150px",
            borderRadius: "50%",
            background: `conic-gradient(#22c55e ${Math.max(0, Math.min(100, score * 10))}%, #34446d 0%)`,
            display: "flex",
            alignItems: "center",
            justifyContent: "center"
        }}>
            <div style={{
                width: "125px",
                height: "125px",
                borderRadius: "50%",
                background: "linear-gradient(145deg, #19294b, #111b35)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                flexDirection: "column",
                color: "#ffffff"
            }}>
                <h1 style={{ margin: 0, fontSize: "32px" }}>
                    {formatNumber(score, 0)}/10
                </h1>

                <span style={{ fontSize: "13px" }}>
                    Research Score
                </span>
            </div>
        </div>

        <p style={{ textAlign: "center" }}>
            Combined assessment based on fundamental, technical,
            news and historical risk analysis.
        </p>
    </div>
</div>
{/* Research Score Breakdown */}
<div className="result-card">
    <h2>Research Score Breakdown</h2>

    <p>
        Weighted contributions from all four specialized research agents.
    </p>

    <div className="overview-cards">
        {[
            { key: "fundamental", label: "Fundamental Analysis" },
            { key: "technical", label: "Technical Analysis" },
            { key: "news", label: "News Analysis" },
            { key: "risk", label: "Risk Analysis" },
        ].map(({ key, label }) => {

            const contribution =
                researchData.research_score_breakdown?.[key];

            const earned = contribution?.earned ?? 0;
            const maximum = contribution?.maximum ?? 0;

            const percentage = maximum > 0
                ? Math.max(0, Math.min(100, (earned / maximum) * 100))
                : 0;

            return (
                <div className="overview-card" key={key}>

                    <h3>{earned}/{maximum || "N/A"}</h3>

                    <p>{label}</p>

                    <div style={{
                        width: "100%",
                        height: "9px",
                        background: "#34446d",
                        borderRadius: "10px",
                        overflow: "hidden",
                        marginTop: "12px"
                    }}>
                        <div style={{
                            width: `${percentage}%`,
                            height: "100%",
                            background: "#22c55e",
                            borderRadius: "10px",
                            transition: "width 0.5s ease"
                        }} />
                    </div>

                    <p style={{
                        textAlign: "right",
                        fontSize: "13px",
                        marginBottom: 0
                    }}>
                        {formatNumber(percentage, 0)}%
                    </p>

                </div>
            );
        })}
    </div>

    <p>
        <strong>Research Data Coverage:</strong>{" "}
        {researchData.research_score_coverage != null
            ? `${formatNumber(researchData.research_score_coverage, 1)}%`
            : "N/A"}
    </p>
</div>
{/* Executive Summary */}
<div className="result-card">
    <h2>Executive Summary</h2>

    <div style={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(220px, 1fr))",
        gap: "15px",
        marginTop: "18px"
    }}>

        {[
            {
                title: "Fundamental Analysis",
                text: researchData.fundamental_findings
                    ? `Financial health is ${researchData.fundamental_findings.financial_health}. Score: ${researchData.fundamental_findings.score}/${researchData.fundamental_findings.maximum_score}.`
                    : "Fundamental findings unavailable."
            },
            {
                title: "Technical Analysis",
                text: researchData.technical_findings
                    ? `Technical signal is ${researchData.technical_findings.signal}, with a ${researchData.technical_findings.trend.toLowerCase()} trend. RSI: ${formatNumber(researchData.technical_findings.rsi, 2)}.`
                    : "Technical findings unavailable."
            },
            {
                title: "News Analysis",
                text: researchData.news_findings
                    ? `Sentiment is ${researchData.news_findings.sentiment}, based on ${researchData.news_findings.relevant_articles} relevant articles.`
                    : "News findings unavailable."
            },
            {
                title: "Risk Analysis",
                text: researchData.risk_findings
                    ? `Historical risk level is ${researchData.risk_findings.risk_level}. Annualized volatility: ${formatNumber(researchData.risk_findings.annualized_volatility, 2)}%.`
                    : "Risk findings unavailable."
            }
        ].map((item, index) => (
            <div key={index} style={{
                padding: "18px",
                borderRadius: "10px",
                background: "linear-gradient(145deg, #19294b, #111b35)",
                border: "1px solid #34446d",
                color: "#ffffff"
            }}>
                <h3 style={{ marginTop: 0 }}>
                    {item.title}
                </h3>

                <p style={{ marginBottom: 0 }}>
                    {item.text}
                </p>
            </div>
        ))}

    </div>

    <div style={{
        marginTop: "18px",
        padding: "18px",
        borderRadius: "10px",
        background: "linear-gradient(145deg, #19294b, #111b35)",
        border: "1px solid #34446d",
        color: "#ffffff"
    }}>
       <h3 style={{ marginTop: 0 }}>
    Overall AI Interpretation
</h3>

<h2 style={{
    color: researchData.overall_assessment === "Positive"
        ? "#22c55e"
        : researchData.overall_assessment === "Negative"
        ? "#ef4444"
        : "#facc15",
    marginBottom: "10px"
}}>
    {researchData.overall_assessment || "Not Available"}
</h2>

<p style={{ marginBottom: 0 }}>
    The consolidated research assessment is{" "}
    <strong>{researchData.overall_assessment || "unavailable"}</strong>.
    This assessment combines findings from fundamental, technical,
    news and historical risk analysis. It is an AI-generated
    interpretation and not a guarantee of future stock performance.
</p>
    </div>
</div>
    {/* Search and Download Research Report */}
<div style={{
    marginTop: "25px",
    marginBottom: "25px",
    padding: "22px",
    background: "linear-gradient(145deg, #19294b, #111b35)",
    border: "1px solid #34446d",
    borderRadius: "14px",
    color: "#ffffff"
}}>

    <h2 style={{ marginBottom: "8px" }}>
        Search & Download Research Report
    </h2>

    <p style={{ color: "#6b7280", marginBottom: "18px" }}>
        Search for a report section and download it in your preferred format.
    </p>

    {/* Search */}
    <input
        type="text"
        placeholder="Search reports (Executive, Fundamental, Technical, News, Risk...)"
        value={reportSearch}
        onChange={(e) => setReportSearch(e.target.value)}
        style={{
    width: "100%",
    padding: "13px",
    background: "#ffffff",
    color: "#111827",
    border: "1px solid #d1d5db",
    borderRadius: "8px",
    fontSize: "15px",
    marginBottom: "18px",
    boxSizing: "border-box"
}}
    />

    {/* Report Selection */}
    {/* Report Selection */}
<div className="report-section-label">
    Select Report Section
</div>
    <select
    value={selectedReportSection}
    onChange={(e) => setSelectedReportSection(e.target.value)}
    style={{
            width: "100%",
            padding: "13px",
            border: "1px solid #d1d5db",
            borderRadius: "8px",
            fontSize: "15px",
            marginBottom: "18px",
            boxSizing: "border-box"
        }}
>
    {[
        ["full", "Complete Research Report"],
        ["executive", "Executive Summary"],
        ["fundamental", "Fundamental Analysis"],
        ["technical", "Technical Analysis"],
        ["news", "News Analysis"],
        ["risk", "Risk Analysis"]
    ]
    .filter(([, label]) =>
        label.toLowerCase().includes(reportSearch.toLowerCase())
    )
    .map(([section, label]) => (
      <option
    key={section}
    value={section}
    style={{
        backgroundColor: "#ffffff",
        color: "#111827"
    }}
>
    {label}
</option>
    ))}
</select>

    {/* Download Buttons */}
    <div style={{
        display: "flex",
        gap: "12px",
        flexWrap: "wrap"
    }}>

        <button
            type="button"
            onClick={() => downloadPDFReport(selectedReportSection)}
            style={{
                padding: "12px 22px",
                background: "#2563eb",
                color: "#fff",
                border: "none",
                borderRadius: "8px",
                cursor: "pointer",
                fontWeight: "bold"
            }}
        >
            Download PDF
        </button>

        <button
            type="button"
            onClick={() => downloadMarkdownReport(selectedReportSection)}
            style={{
                padding: "12px 22px",
                background: "#059669",
                color: "#fff",
                border: "none",
                borderRadius: "8px",
                cursor: "pointer",
                fontWeight: "bold"
            }}
        >
            Download Markdown
        </button>

    </div>
</div>
     {/* Agent Execution Status */}
<div className="result-card">
    <h2>AI Agent Execution Status</h2>

    <div className="agent-results-grid">
        {agents.map((agent) => (
            <div className="result-card" key={agent.name}>

                <h3>{agent.name}</h3>

                <p>
                    Status: <strong>{agent.status || "Unknown"}</strong>
                </p>

                <h2>{agent.result}</h2>

                <p>{agent.detail}</p>

                <hr style={{ borderColor: "#34446d" }} />

                <p>
                    <strong>Execution Time:</strong>{" "}
                    {agent.execution?.duration_seconds != null
                        ? `${formatNumber(agent.execution.duration_seconds, 2)} seconds`
                        : "N/A"}
                </p>

                <p>
                    <strong>Attempts:</strong>{" "}
                    {agent.execution?.attempts ?? "N/A"}
                </p>

            </div>
        ))}
    </div>
</div>
            {/* Data Quality and Conflict Detection */}
      <div className="result-card">
        <h2>Data Quality & Conflict Detection</h2>
        <h3>Agent Completion Summary</h3>

<div className="overview-cards">

    <div className="overview-card">
        <h3>{researchData.completed_agents ?? 0}/{researchData.total_agents ?? 0}</h3>
        <p>Completed Agents</p>
    </div>

    <div className="overview-card">
        <h3>{researchData.failed_agents ?? 0}</h3>
        <p>Failed Agents</p>
    </div>

    <div className="overview-card">
        <h3>{researchData.partially_completed_agents ?? 0}</h3>
        <p>Partially Completed</p>
    </div>

</div>
<h3>Missing Data Details</h3>

{Object.entries(researchData.missing_data || {}).map(
    ([agent, fields]) => (
        <div
            key={agent}
            style={{
                padding: "12px 16px",
                marginBottom: "10px",
                borderRadius: "8px",
                background: "linear-gradient(145deg, #19294b, #111b35)",
                border: "1px solid #34446d",
                color: "#ffffff"
            }}
        >
            <strong style={{ textTransform: "capitalize" }}>
                {agent} Agent
            </strong>

            <p style={{ marginBottom: 0 }}>
                {fields.length > 0
                    ? `Missing fields: ${fields.join(", ")}`
                    : "✓ No missing required fields"}
            </p>
        </div>
    )
)}
      <h3>Cross-Agent Conflicts</h3>

<div style={{
    padding: "16px",
    borderRadius: "10px",
    background: "linear-gradient(145deg, #19294b, #111b35)",
    border: "1px solid #34446d",
    color: "#ffffff",
    marginTop: "12px"
}}>

    <p>
        <strong>Conflict Status:</strong>{" "}
        <span style={{
            color: researchData.conflict_detected
                ? "#ef4444"
                : "#22c55e",
            fontWeight: "bold"
        }}>
            {researchData.conflict_detected
                ? "Conflicts Detected"
                : "No Conflicts Detected"}
        </span>
    </p>

    {researchData.cross_agent_conflicts?.length > 0 ? (
        <ul>
            {researchData.cross_agent_conflicts.map(
                (conflict, index) => (
                    <li key={index}>{conflict}</li>
                )
            )}
        </ul>
    ) : (
        <p style={{ marginBottom: 0 }}>
            ✓ No cross-agent conflicts detected.
        </p>
    )}
  </div>
</div>
      {/* Detailed Agent Findings */}
      <div className="result-card">
        <h2>Detailed Agent Findings</h2>

        <h3>Fundamental Analysis</h3>

<h4>Company Overview</h4>

<p>
    Company Name: {fundamentalData.company_name || "N/A"}
</p>

<p>
    Sector: {fundamentalData.sector || "N/A"}
</p>

<p>
    Industry: {fundamentalData.industry || "N/A"}
</p>

<p>
   Market Capitalization: {fundamentalData.market_cap != null
    ? `₹${formatCrores(fundamentalData.market_cap)} Crore`
    : "N/A"}
</p>

<p>
    Current Price: ₹{formatNumber(fundamentalData.current_price)}
</p>

<h4>Financial Health Assessment</h4>

<p>
    Financial Health: {financialAssessment.financial_health || "N/A"}
</p>

<p>
    Financial Score: {financialAssessment.score ?? "N/A"}/
    {financialAssessment.maximum_score ?? "N/A"}
</p>

<p>
    Evaluated Metrics: {financialAssessment.evaluated_metrics ?? "N/A"}
</p>

<h4>Valuation Metrics</h4>

<p>P/E Ratio: {formatNumber(fundamentalData.pe_ratio)}</p>

<p>Forward P/E: {formatNumber(fundamentalData.forward_pe)}</p>

<p>Price to Book: {formatNumber(fundamentalData.price_to_book)}</p>

<h4>Profitability Metrics</h4>

<p>EPS: {formatNumber(fundamentalData.eps)}</p>

<p>Return on Equity: {formatNumber(fundamentalData.return_on_equity * 100)}%</p>

<p>Return on Assets: {formatNumber(fundamentalData.return_on_assets * 100)}%</p>

<p>Profit Margin: {formatNumber(fundamentalData.profit_margin * 100)}%</p>

<p>Operating Margin: {formatNumber(fundamentalData.operating_margin * 100)}%</p>

<p>Gross Margin: {formatNumber(fundamentalData.gross_margin * 100)}%</p>

<h4>Growth Metrics</h4>

<p>Revenue Growth: {formatNumber(fundamentalData.revenue_growth * 100)}%</p>

<p>Earnings Growth: {formatNumber(fundamentalData.earnings_growth * 100)}%</p>

<h4>Financial Stability</h4>

<p>Debt to Equity: {formatNumber(fundamentalData.debt_to_equity)}</p>

<p>Current Ratio: {formatNumber(fundamentalData.current_ratio)}</p>

<h4>Cash Flow & Dividends</h4>

<p>
    Free Cash Flow: ₹{formatCrores(fundamentalData.free_cash_flow)} Crore
</p>
<p>Total Cash: ₹{formatCrores(fundamentalData.total_cash)} Crore</p>
<p>Total Debt: ₹{formatCrores(fundamentalData.total_debt)} Crore</p>
<p>Dividend Yield: {formatNumber(fundamentalData.dividend_yield)}%</p>
<hr />
        <h3>Technical Analysis</h3>

        <p>Trading Signal: {technical.signal || "N/A"}</p>

        <p>Market Trend: {technical.trend || "N/A"}</p>

        <p>RSI: {formatNumber(technical.rsi)}</p>

        <p>
          {technical.explanation ||
            "No technical explanation available."}
        </p>

        <hr />

        <h3>News Analysis</h3>

        <p>
    Sentiment: {news.overall_sentiment || news.sentiment || "N/A"}
</p>

<p>
    Relevant Articles: {
        news.total_articles ?? news.relevant_articles ?? 0
    }
</p>

<p>
    Unrelated Articles Filtered: {
        news.rejected_unrelated_articles ?? 0
    }
</p>

<p>
    Conflicting Reports: {
        news.conflicting_reports ? "Yes" : "No"
    }
</p>

        <hr />

        <h3>Risk Analysis</h3>

        <p>Risk Level: {risk.risk_level || "N/A"}</p>

        <p>
          Annualized Volatility:{" "}
          {formatNumber(risk.annualized_volatility)}%
        </p>

        <p>
          Maximum Drawdown:{" "}
          {formatNumber(risk.maximum_drawdown)}%
        </p>

        <p>
          Value at Risk (95%):{" "}
          {formatNumber(risk.value_at_risk_95)}%
        </p>

        <p>
          Conditional VaR (95%):{" "}
          {formatNumber(risk.conditional_value_at_risk_95)}%
        </p>

        <p>
          Sharpe Ratio: {formatNumber(risk.sharpe_ratio)}
        </p>
      </div>

      {/* Research Strengths */}
      {renderList(
        "Research Strengths",
        researchData.strengths,
        "No strengths available."
      )}

      {/* Research Concerns */}
      {renderList(
        "Research Concerns",
        researchData.concerns,
        "No concerns available."
      )}

      {/* Research Warnings */}
      {renderList(
        "Research Warnings",
        researchData.research_warnings,
        "No research warnings."
      )}

      {/* Research Methodology */}
      <div className="result-card">
        <h2>Research Methodology</h2>

        <p>
          The LangGraph Supervisor coordinates four specialized
          agents. Their findings are combined into a consolidated
          research report.
        </p>

        <p>
          Fundamental Analysis evaluates financial health.
          Technical Analysis evaluates price trends and indicators.
          News Analysis evaluates relevant company news.
          Risk Analysis measures historical volatility and downside risk.
        </p>
      </div>

      {/* Disclaimer */}
      <div className="result-card">
        <h3>Disclaimer</h3>

        <p>
          {researchData.disclaimer ||
            "This report is for educational and research purposes only."}
        </p>
      </div>

        </section>
  );
};
const renderResearchHistory = () => {
  const getAssessment = (score) =>
    score >= 7 ? "Positive" : score >= 4 ? "Neutral" : "Negative";

  const getScoreColor = (score) =>
    score >= 7 ? "#4ade80" : score >= 4 ? "#facc15" : "#f87171";
  const filteredHistory = historyData.filter((item) =>
  item.symbol?.toLowerCase().includes(historySearch.toLowerCase())
);

  return (
    <div className="result-card">
      <h2>Research History</h2>

      <p style={{ color: "#94a3b8" }}>
        View your previously analyzed stocks and research results.
      </p>

      <div className="overview-cards">
        <div className="overview-card">
          <h3>{historyData.length}</h3>
          <p>Total Research Analyses</p>
        </div>

        <div className="overview-card">
          <h3>
            {historyData.length > 0
              ? (
                  historyData.reduce(
                    (total, item) => total + (item.research_score || 0),
                    0
                  ) / historyData.length
                ).toFixed(1) + "/10"
              : "N/A"}
          </h3>
          <p>Average Research Score</p>
        </div>
      </div>

      {historyLoading && <p>Loading research history...</p>}

      {historyError && (
        <p style={{ color: "#f87171" }}>{historyError}</p>
      )}

      {!historyLoading && !historyError && historyData.length === 0 && (
        <p>No previous research records found.</p>
      )}
      {!historyLoading && historyData.length > 0 && (
  <>
    <div style={{ marginTop: "25px", marginBottom: "15px" }}>
      <input
        type="text"
        placeholder="Search by stock symbol (e.g. TCS.NS)"
        value={historySearch}
        onChange={(e) => setHistorySearch(e.target.value)}
        style={{
          padding: "12px 15px",
          width: "100%",
          maxWidth: "350px",
          borderRadius: "8px",
          border: "1px solid #475569",
          background: "#1e293b",
          color: "white",
          outline: "none",
        }}
      />
    </div>
        {filteredHistory.length === 0 && (
  <p style={{ color: "#facc15", marginTop: "15px" }}>
    No matching stocks found.
  </p>
)}
        <div style={{ overflowX: "auto", marginTop: "25px" }}>
        {filteredHistory.length === 0 && (
  <p style={{ color: "#facc15", marginTop: "15px" }}>
    No matching stocks found.
  </p>
)}
          <table
            style={{
              width: "100%",
              borderCollapse: "collapse",
              textAlign: "left",
              minWidth: "650px",
            }}
          >
            <thead>
              <tr style={{ background: "#1e293b", color: "#a5b4fc" }}>
                <th style={{ padding: "16px" }}>Stock Symbol</th>
                <th style={{ padding: "16px" }}>Assessment</th>
                <th style={{ padding: "16px" }}>Research Score</th>
                <th style={{ padding: "16px" }}>Analysis Date</th>
              </tr>
            </thead>

            <tbody>
              {filteredHistory.map((item, index) => (
                <tr
                  key={item.id || index}
                  style={{ borderBottom: "1px solid #293449" }}
                >
                  <td style={{ padding: "16px", fontWeight: "700" }}>
                    {item.symbol}
                  </td>

                  <td style={{ padding: "16px" }}>
                    <span
                      style={{
                        color: getScoreColor(item.research_score),
                        fontWeight: "700",
                      }}
                    >
                      {getAssessment(item.research_score)}
                    </span>
                  </td>

                  <td style={{ padding: "16px" }}>
                    <strong>{item.research_score}/10</strong>
                  </td>

                  <td style={{ padding: "16px", color: "#cbd5e1" }}>
                    {item.created_at
                      ? new Date(item.created_at).toLocaleString()
                      : "N/A"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
                </div>
  </>
)}
    </div>
  );
};
  const authInputStyle = {
  width: "100%",
  padding: "12px",
  marginBottom: "15px",
  background: "#1f2937",
  color: "#fff",
  border: "1px solid #374151",
  borderRadius: "6px",
  boxSizing: "border-box",
  outline: "none",
};
  const renderCurrentPage = () => {
  switch (activePage) {
    case "dashboard":
      return renderDashboard();

    case "Fundamental Analysis":
      return renderFundamentalAnalysis();

    case "Technical Analysis":
      return renderTechnicalAnalysis();

    case "News Analysis":
      return renderNewsAnalysis();

    case "Risk Analysis":
      return renderRiskAnalysis();

    case "AI Research Report":
      return renderResearchReport();
    case "Research History":
      return renderResearchHistory();
    case "My Watchlist":
      return renderSavedStocks();
    default:
      return renderDashboard();
    }
};

// Authentication loading screen
if (authChecking) {
  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      justifyContent: "center",
      alignItems: "center",
      background: "#0b1020",
      color: "#fff"
    }}>
      Checking authentication...
    </div>
  );
}

// Login and registration screen
if (!token) {
  return (
    <div style={{
      minHeight: "100vh",
      display: "flex",
      justifyContent: "center",
      alignItems: "center",
      background: "#0b1020",
      color: "#fff"
    }}>
      <form onSubmit={handleAuth} style={{
        width: "350px",
        padding: "30px",
        background: "#111827",
        borderRadius: "12px",
        border: "1px solid #293449"
      }}>
        <h2 style={{ textAlign: "center" }}>StockMind AI</h2>
        <p style={{ textAlign: "center", color: "#94a3b8" }}>
          {authMode === "login" ? "Welcome Back" : "Create Your Account"}
        </p>

        {authMode === "register" && (
          <input
            type="text"
            placeholder="Full Name"
            value={authName}
            onChange={(e) => setAuthName(e.target.value)}
            required
            style={authInputStyle}
          />
        )}

        <input
          type="email"
          placeholder="Email"
          value={authEmail}
          onChange={(e) => setAuthEmail(e.target.value)}
          required
          style={authInputStyle}
        />

        <input
          type="password"
          placeholder="Password"
          value={authPassword}
          onChange={(e) => setAuthPassword(e.target.value)}
          required
          style={authInputStyle}
        />

        {authError && (
          <p style={{ color: "#f87171" }}>{authError}</p>
        )}

        <button type="submit" disabled={authLoading} style={{
          width: "100%",
          padding: "12px",
          background: "#2563eb",
          color: "#fff",
          border: "none",
          borderRadius: "6px",
          cursor: "pointer"
        }}>
          {authLoading
            ? "Please wait..."
            : authMode === "login"
            ? "Login"
            : "Register"}
        </button>

        <p style={{ textAlign: "center", marginTop: "20px" }}>
          {authMode === "login"
            ? "Don't have an account?"
            : "Already have an account?"}
          <button
            type="button"
            onClick={() => {
              setAuthMode(authMode === "login" ? "register" : "login");
              setAuthError("");
            }}
            style={{
              background: "none",
              border: "none",
              color: "#60a5fa",
              cursor: "pointer",
              marginLeft: "5px"
            }}
          >
            {authMode === "login" ? "Register" : "Login"}
          </button>
        </p>
      </form>
    </div>
  );
}

return (
  <div
    style={{
      display: "flex",
      minHeight: "100vh",
      background: "#0b1020",
      color: "#e5e7eb",
      fontFamily: "Arial, sans-serif",
    }}
  >
    {/* Sidebar navigation */}
    <aside
      style={{
        width: "250px",
        minWidth: "250px",
        padding: "25px 15px",
        background: "#111827",
        borderRight: "1px solid #293449",
        boxSizing: "border-box",
      }}
    >
      <div style={{ textAlign: "center", marginBottom: "35px" }}>
        <h2 style={{ margin: "0 0 6px" }}>StockMind AI</h2>
        <p style={{ margin: 0, color: "#94a3b8", fontSize: "12px" }}>
          Multi-Agent Stock Analyst
        </p>
      </div>

      <nav style={{ display: "flex", flexDirection: "column", gap: "10px" }}>
        {menuItems.map((item) => {
          const Icon = item.icon;
          const pageKey =
            item.name === "Dashboard" ? "dashboard" : item.name;
          const selected = activePage === pageKey;

          return (
            <button
              key={item.name}
              type="button" aria-current={selected ? "page" : undefined}
              onClick={() => {
   setActivePage(pageKey);

if (pageKey === "Research History") {
  fetchResearchHistory();
}

if (pageKey === "My Watchlist") {
  fetchSavedStocks();
}
}}
              style={{
                display: "flex",
                alignItems: "center",
                gap: "12px",
                width: "100%",
                padding: "13px",
                border: selected ? "1px solid #6366f1" : "1px solid transparent",
                borderRadius: "9px",
                cursor: "pointer",
                textAlign: "left",
                color: selected ? "#ffffff" : "#cbd5e1",
                background: selected ? "#3730a3" : "transparent",
                fontSize: "14px",
                fontWeight: selected ? "700" : "500",
              }}
            >
              <Icon size={19} />
              {item.name}
            </button>
          );
        })}
      </nav>
    </aside>

    {/* Main application content */}
    <main
      style={{
        flex: 1,
        minWidth: 0,
        padding: "28px",
        overflowX: "hidden",
        boxSizing: "border-box",
      }}
    >
      {/* Stock search and research controls */}
      <header
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          flexWrap: "wrap",
          gap: "18px",
          marginBottom: "28px",
          padding: "18px 20px",
          background: "#111827",
          border: "1px solid #293449",
          borderRadius: "14px",
        }}
      >
        <div>
          <p
            style={{
              margin: "0 0 5px",
              color: "#a5b4fc",
              fontSize: "11px",
              fontWeight: 700,
              letterSpacing: "1.2px",
            }}
          >
            STOCKMIND AI
          </p>
          <h2 style={{ margin: 0, fontSize: "20px" }}>
            Multi-Agent Stock Research
          </h2>
          <p style={{ margin: "6px 0 0", color: "#94a3b8", fontSize: "13px" }}>
            Enter a stock symbol to run all four research agents.
          </p>
        </div>

        <form
          onSubmit={(event) => {
            event.preventDefault();
            handleResearch();
          }}
          style={{
            display: "flex",
            alignItems: "center",
            flexWrap: "wrap",
            gap: "10px",
          }}
        >
          <input
            type="text"
            value={symbol}
            onChange={(event) => setSymbol(event.target.value)}
            placeholder="Enter stock symbol (e.g. TCS.NS)"
            aria-label="Stock symbol"
            disabled={loading}
            style={{
              width: "min(280px, 60vw)",
              minWidth: "190px",
              padding: "12px 14px",
              border: "1px solid #475569",
              borderRadius: "8px",
              outline: "none",
              color: "#f8fafc",
              background: "#0b1020",
              fontSize: "14px",
              boxSizing: "border-box",
            }}
          />
          <button
            type="submit"
            disabled={loading}
            style={{
              display: "inline-flex",
              alignItems: "center",
              justifyContent: "center",
              gap: "8px",
              padding: "12px 18px",
              border: "none",
              borderRadius: "8px",
              color: "#ffffff",
              background: loading ? "#475569" : "#4f46e5",
              cursor: loading ? "not-allowed" : "pointer",
              fontSize: "14px",
              fontWeight: 700,
              whiteSpace: "nowrap",
            }}
          >
            <Search size={17} />
            {loading ? "Analyzing..." : "Analyze Stock"}
          </button>
          <button
  type="button"
  onClick={async () => {
    if (!symbol.trim()) {
      alert("Please enter a stock symbol.");
      return;
    }

    try {
      await axios.post(
        `${API_URL}/saved-stocks`,
        null,
        {
          params: { symbol: symbol.trim() },
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      alert(`${symbol.toUpperCase()} saved successfully!`);
      await fetchSavedStocks();
    } catch (error) {
      alert(
        error.response?.data?.detail ||
        "Unable to save stock."
      );
    }
  }}
  style={{
    padding: "12px 18px",
    border: "1px solid #6366f1",
    borderRadius: "8px",
    color: "#ffffff",
    background: "#312e81",
    cursor: "pointer",
    fontWeight: 700,
  }}
>
  + Save Stock
</button>
                </form>

        <button
          onClick={handleLogout}
          style={{
            padding: "11px 18px",
            background: "#dc2626",
            color: "#ffffff",
            border: "none",
            borderRadius: "8px",
            cursor: "pointer",
            fontWeight: 700,
          }}
        >
          Logout
        </button>
      </header>

      {error && (
        <div
          role="alert"
          style={{
            marginBottom: "20px",
            padding: "13px 16px",
            border: "1px solid rgba(248, 113, 113, 0.5)",
            borderRadius: "9px",
            color: "#fecaca",
            background: "rgba(127, 29, 29, 0.25)",
          }}
        >
          {error}
        </div>
      )}

      {loading && (
        <div
          role="status"
          style={{
            marginBottom: "20px",
            padding: "13px 16px",
            border: "1px solid rgba(129, 140, 248, 0.4)",
            borderRadius: "9px",
            color: "#c7d2fe",
            background: "rgba(49, 46, 129, 0.2)",
          }}
        >
          Running stock research. The four agents are gathering and analyzing data...
        </div>

      )}
            {renderCurrentPage()}
    </main>
  </div>
);
}

export default App;
