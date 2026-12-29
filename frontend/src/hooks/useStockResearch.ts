import { useEffect, useState } from "react";
import { marketApi } from "../api";
import type {
  CompanyProfile,
  FinancialsResponse,
  FundamentalAnalysis,
  NewsSentimentAnalysis,
  PriceHistoryResponse,
  RiskAnalysis,
  StockSearchResult,
  TechnicalAnalysisResponse,
} from "../types";

export interface StockResearchState {
  profile: CompanyProfile | null;
  pricesData: PriceHistoryResponse | null;
  pricesError: string | null;
  technicalData: TechnicalAnalysisResponse | null;
  technicalError: string | null;
  financials: FinancialsResponse | null;
  fundamentals: FundamentalAnalysis | null;
  riskAnalysis: RiskAnalysis | null;
  riskError: string | null;
  newsSentiment: NewsSentimentAnalysis | null;
  newsError: string | null;
  loadingStockData: boolean;
  loadingPrices: boolean;
  loadingTechnical: boolean;
  loadingRisk: boolean;
  loadingNews: boolean;
}

/**
 * Fetches profile, fundamentals, financials, price history, technicals, risk,
 * and news sentiment for the active stock & timeframe with stale-request guards.
 */
export function useStockResearch(
  selectedStock: StockSearchResult | null,
  period: string,
  onLoaded?: () => void
): StockResearchState {
  const [profile, setProfile] = useState<CompanyProfile | null>(null);
  const [pricesData, setPricesData] = useState<PriceHistoryResponse | null>(null);
  const [pricesError, setPricesError] = useState<string | null>(null);
  const [technicalData, setTechnicalData] = useState<TechnicalAnalysisResponse | null>(null);
  const [technicalError, setTechnicalError] = useState<string | null>(null);
  const [financials, setFinancials] = useState<FinancialsResponse | null>(null);
  const [fundamentals, setFundamentals] = useState<FundamentalAnalysis | null>(null);
  const [riskAnalysis, setRiskAnalysis] = useState<RiskAnalysis | null>(null);
  const [riskError, setRiskError] = useState<string | null>(null);
  const [newsSentiment, setNewsSentiment] = useState<NewsSentimentAnalysis | null>(null);
  const [newsError, setNewsError] = useState<string | null>(null);

  const [loadingStockData, setLoadingStockData] = useState(false);
  const [loadingPrices, setLoadingPrices] = useState(false);
  const [loadingTechnical, setLoadingTechnical] = useState(false);
  const [loadingRisk, setLoadingRisk] = useState(false);
  const [loadingNews, setLoadingNews] = useState(false);

  // Company profile, fundamentals & financial statements (independent of period)
  useEffect(() => {
    if (!selectedStock) {
      setProfile(null);
      setFundamentals(null);
      setFinancials(null);
      setLoadingStockData(false);
      return;
    }

    let active = true;
    setLoadingStockData(true);
    const { market, ticker } = selectedStock;

    Promise.allSettled([
      marketApi.getProfile(market, ticker),
      marketApi.getFundamentals(market, ticker),
      marketApi.getFinancials(market, ticker),
    ]).then(([profileRes, fundamentalsRes, financialsRes]) => {
      if (!active) return;
      setProfile(profileRes.status === "fulfilled" ? profileRes.value : null);
      setFundamentals(fundamentalsRes.status === "fulfilled" ? fundamentalsRes.value : null);
      setFinancials(financialsRes.status === "fulfilled" ? financialsRes.value : null);
      setLoadingStockData(false);
      onLoaded?.();
    });

    return () => {
      active = false;
    };
  }, [selectedStock?.ticker, selectedStock?.market, onLoaded]);

  // Period-dependent datasets (prices, technical, risk, news sentiment)
  useEffect(() => {
    if (!selectedStock) {
      setPricesData(null);
      setPricesError(null);
      setTechnicalData(null);
      setTechnicalError(null);
      setRiskAnalysis(null);
      setRiskError(null);
      setNewsSentiment(null);
      setNewsError(null);
      setLoadingPrices(false);
      setLoadingTechnical(false);
      setLoadingRisk(false);
      setLoadingNews(false);
      return;
    }

    let active = true;
    setLoadingPrices(true);
    setPricesError(null);
    setLoadingTechnical(true);
    setTechnicalError(null);
    setLoadingRisk(true);
    setRiskError(null);
    setLoadingNews(true);
    setNewsError(null);

    Promise.allSettled([
      marketApi.getPrices(selectedStock.market, selectedStock.ticker, period),
      marketApi.getTechnical(selectedStock.market, selectedStock.ticker, period),
      marketApi.getRisk(selectedStock.market, selectedStock.ticker, period),
      marketApi.getNews(selectedStock.market, selectedStock.ticker, period),
    ]).then(([pricesRes, techRes, riskRes, newsRes]) => {
      if (!active) return;
      if (pricesRes.status === "fulfilled") {
        setPricesData(pricesRes.value);
        setPricesError(null);
      } else {
        setPricesData(null);
        setPricesError(pricesRes.reason?.message || "Failed to load price history for this period.");
      }
      setLoadingPrices(false);

      if (techRes.status === "fulfilled") {
        setTechnicalData(techRes.value);
        setTechnicalError(null);
      } else {
        setTechnicalData(null);
        setTechnicalError(techRes.reason?.message || "Technical indicator analysis unavailable.");
      }
      setLoadingTechnical(false);

      if (riskRes.status === "fulfilled") {
        setRiskAnalysis(riskRes.value.analysis);
        setRiskError(null);
      } else {
        setRiskAnalysis(null);
        setRiskError(riskRes.reason?.message || "Risk and volatility analysis unavailable.");
      }
      setLoadingRisk(false);

      if (newsRes.status === "fulfilled") {
        setNewsSentiment(newsRes.value.analysis);
        setNewsError(null);
      } else {
        setNewsSentiment(null);
        setNewsError(newsRes.reason?.message || "News and sentiment analysis unavailable.");
      }
      setLoadingNews(false);

      onLoaded?.();
    });

    return () => {
      active = false;
    };
  }, [selectedStock?.ticker, selectedStock?.market, period, onLoaded]);

  return {
    profile,
    pricesData,
    pricesError,
    technicalData,
    technicalError,
    financials,
    fundamentals,
    riskAnalysis,
    riskError,
    newsSentiment,
    newsError,
    loadingStockData,
    loadingPrices,
    loadingTechnical,
    loadingRisk,
    loadingNews,
  };
}
