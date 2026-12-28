import assert from "node:assert/strict";
import test from "node:test";

import { deriveTechnicalInsightCards } from "./technicalInsights.js";

function makeFullAnalysisFixture(overrides = {}) {
  return {
    metadata: {
      symbol: "RELIANCE.NS",
      market: "NSE",
      observation_count: 496,
      latest_bar_date: "2026-12-03",
    },
    latest_market_values: { close: 1335.0 },
    indicators: {
      sma_20: 1320.5,
      sma_50: 1310.2,
      sma_200: 1280.4,
      ema_12: 1328.1,
      ema_26: 1322.0,
      ema_50: 1312.5,
      rsi_14: 58.2,
      macd: 6.1,
      macd_signal: 4.8,
      macd_histogram: 1.3,
      volatility_20: 0.0218,
      volatility_20_annualized: 0.3462,
      volatility_60: 0.0249,
      volatility_60_annualized: 0.3956,
      return_5d: 0.012,
      return_20d: 0.031,
    },
    indicator_availability: {
      sma_20: { available: true, required_bars: 20, observed_bars: 496, reason: null },
      sma_50: { available: true, required_bars: 50, observed_bars: 496, reason: null },
      sma_200: { available: true, required_bars: 200, observed_bars: 496, reason: null },
      ema_12: { available: true, required_bars: 12, observed_bars: 496, reason: null },
      ema_26: { available: true, required_bars: 26, observed_bars: 496, reason: null },
      ema_50: { available: true, required_bars: 50, observed_bars: 496, reason: null },
      rsi_14: { available: true, required_bars: 15, observed_bars: 496, reason: null },
      macd: { available: true, required_bars: 26, observed_bars: 496, reason: null },
      macd_signal: { available: true, required_bars: 34, observed_bars: 496, reason: null },
      macd_histogram: { available: true, required_bars: 34, observed_bars: 496, reason: null },
      volatility_20: { available: true, required_bars: 21, observed_bars: 496, reason: null },
      volatility_60: { available: true, required_bars: 61, observed_bars: 496, reason: null },
    },
    trend_analysis: {
      classification: "UPWARD",
      explanation: "Historical indicators show an UPWARD trend.",
    },
    volatility_summary: {
      volatility_20: 0.0218,
      volatility_20_annualized: 0.3462,
      volatility_60: 0.0249,
      volatility_60_annualized: 0.3956,
      volatility_ratio_20_to_60: 0.88,
      volatility_regime: "NORMAL_VS_60D",
      explanation:
        "20-session realized volatility is 2.18% daily (34.62% annualised), which is in line with the 60-session baseline of 2.49% daily (39.56% annualised; ratio 0.88x).",
    },
    technical_conditions: [
      {
        condition_id: "PRICE_VS_SMA_20",
        data_available: true,
        state: "ABOVE_SMA_20",
        explanation: "Latest close is above SMA-20.",
      },
      {
        condition_id: "PRICE_VS_SMA_50",
        data_available: true,
        state: "ABOVE_SMA_50",
        explanation: "Latest close is above SMA-50.",
      },
      {
        condition_id: "PRICE_VS_SMA_200",
        data_available: true,
        state: "ABOVE_SMA_200",
        explanation: "Latest close is above SMA-200.",
      },
      {
        condition_id: "RSI_MOMENTUM_ZONE",
        data_available: true,
        state: "NEUTRAL",
        explanation: "RSI-14 (58.20) is in the NEUTRAL zone.",
      },
      {
        condition_id: "MACD_SIGNAL_CROSSOVER",
        data_available: true,
        state: "STATE_MACD_ABOVE_SIGNAL",
        explanation: "Ongoing state is STATE_MACD_ABOVE_SIGNAL (MACD=6.100, Signal=4.800).",
      },
      {
        condition_id: "MACD_ZERO_CROSSOVER",
        data_available: true,
        state: "STATE_MACD_POSITIVE",
        explanation: "Ongoing state is STATE_MACD_POSITIVE.",
      },
    ],
    ...overrides,
  };
}

test("Valid volatility regimes never report 'Volatility history unavailable'", () => {
  for (const regime of ["LOW_VS_60D", "NORMAL_VS_60D", "ELEVATED_VS_60D", "FLAT_ZERO_VOLATILITY"]) {
    const analysis = makeFullAnalysisFixture({
      volatility_summary: {
        ...makeFullAnalysisFixture().volatility_summary,
        volatility_regime: regime,
      },
    });
    const cards = deriveTechnicalInsightCards(analysis);
    const volCard = cards.find((c) => c.label === "VOLATILITY");
    assert.ok(volCard);
    assert.equal(volCard.available, true);
    assert.notEqual(volCard.status, "Unavailable");
    assert.ok(!volCard.headline.toLowerCase().includes("unavailable"));
    assert.ok(volCard.valuesLine.includes("20D:") && volCard.valuesLine.includes("60D:"));
  }
});

test("Genuinely missing volatility metrics show Unavailable without stale numbers", () => {
  const analysis = makeFullAnalysisFixture({
    indicators: {
      ...makeFullAnalysisFixture().indicators,
      volatility_20: null,
      volatility_20_annualized: null,
      volatility_60: null,
      volatility_60_annualized: null,
    },
    indicator_availability: {
      ...makeFullAnalysisFixture().indicator_availability,
      volatility_20: { available: false, required_bars: 21, observed_bars: 20, reason: "Insufficient observations (20 < 21 required)" },
      volatility_60: { available: false, required_bars: 61, observed_bars: 20, reason: "Insufficient observations (20 < 61 required)" },
    },
    volatility_summary: {
      volatility_20: null,
      volatility_20_annualized: null,
      volatility_60: null,
      volatility_60_annualized: null,
      volatility_ratio_20_to_60: null,
      volatility_regime: "UNAVAILABLE",
      explanation: "20-session vs 60-session volatility regime requires >= 61 valid sessions (observed 20).",
    },
  });
  const volCard = deriveTechnicalInsightCards(analysis).find((c) => c.label === "VOLATILITY");
  assert.equal(volCard.available, false);
  assert.equal(volCard.status, "Unavailable");
  assert.equal(volCard.valuesLine, null);
  assert.ok(volCard.detail.includes("61"));
});

test("Moving Averages and MACD cards consume actual backend conditions and scalars accurately", () => {
  const fullCards = deriveTechnicalInsightCards(makeFullAnalysisFixture());
  const maCard = fullCards.find((c) => c.label === "MOVING AVERAGES");
  const macdCard = fullCards.find((c) => c.label === "MACD");

  assert.equal(maCard.available, true);
  assert.equal(maCard.status, "Above SMA 50 & 200");
  assert.ok(maCard.valuesLine.includes("SMA20:") && maCard.valuesLine.includes("SMA200:") && maCard.valuesLine.includes("EMA50:"));

  assert.equal(macdCard.available, true);
  assert.equal(macdCard.status, "Bullish (Above Signal)");
  assert.ok(macdCard.valuesLine.includes("MACD: 6.100") && macdCard.valuesLine.includes("Signal: 4.800") && macdCard.valuesLine.includes("Hist: 1.300"));
});

test("Missing SMA200 or <34-bar MACD explains exact missing warmup requirement without misleading neutral text", () => {
  const shortAnalysis = makeFullAnalysisFixture({
    indicators: {
      ...makeFullAnalysisFixture().indicators,
      sma_200: null,
      macd_signal: null,
      macd_histogram: null,
    },
    indicator_availability: {
      ...makeFullAnalysisFixture().indicator_availability,
      sma_200: { available: false, required_bars: 200, observed_bars: 120, reason: "Insufficient observations (120 < 200 required)" },
      macd_signal: { available: false, required_bars: 34, observed_bars: 30, reason: "Insufficient observations (30 < 34 required)" },
    },
    technical_conditions: [
      { condition_id: "PRICE_VS_SMA_20", data_available: true, state: "ABOVE_SMA_20", explanation: "Above SMA-20." },
      { condition_id: "PRICE_VS_SMA_50", data_available: true, state: "ABOVE_SMA_50", explanation: "Above SMA-50." },
      { condition_id: "PRICE_VS_SMA_200", data_available: false, state: "UNAVAILABLE", availability_reason: "Requires >= 200 valid bars." },
      { condition_id: "MACD_SIGNAL_CROSSOVER", data_available: false, state: "UNAVAILABLE", availability_reason: "MACD requires >= 35 valid sessions." },
    ],
  });

  const cards = deriveTechnicalInsightCards(shortAnalysis);
  const maCard = cards.find((c) => c.label === "MOVING AVERAGES");
  const macdCard = cards.find((c) => c.label === "MACD");

  assert.equal(maCard.status, "Above SMA 50");
  assert.ok(maCard.valuesLine.includes("SMA200: Unavailable (<200 sessions)"));
  assert.ok(maCard.detail.includes("200"));

  assert.equal(macdCard.available, false);
  assert.equal(macdCard.status, "Unavailable");
  assert.ok(!macdCard.headline.includes("No clear momentum signal"));
  assert.ok(macdCard.detail.includes("34"));
});
