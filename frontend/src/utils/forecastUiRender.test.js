import assert from "node:assert/strict";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "..", "..");

function makeMockAnalysis(symbol = "RELIANCE.NS", market = "NSE", bars = 260) {
  const series = [];
  const start = new Date("2025-11-01T00:00:00Z");
  let px = 1300;
  for (let i = 0; i < bars; i++) {
    const dt = new Date(start.getTime() + i * 86400000);
    px = Number((px + Math.sin(i * 0.2) * 3.5 + 0.4).toFixed(2));
    series.push({
      date: dt.toISOString().slice(0, 10),
      open: px - 2,
      high: px + 4,
      low: px - 4,
      close: px,
      daily_return: 0.002,
    });
  }
  return {
    metadata: {
      symbol,
      company_name: symbol,
      market,
      latest_bar_date: series[series.length - 1].date,
      freshness_status: "fresh",
    },
    indicators: {
      daily_return: 0.002,
      sma_20: px - 5,
      sma_50: px - 12,
      sma_200: px - 40,
      rsi_14: 55.4,
      volatility_20: 0.014,
      volatility_20_annualized: 0.222,
      volatility_60: 0.015,
      volatility_60_annualized: 0.238,
    },
    indicator_availability: {},
    volatility_summary: { volatility_regime: "NORMAL_VOLATILITY", ratio_vs_60d: 0.93 },
    technical_conditions: [],
    chart_series: series,
  };
}

function makeForecastFixture({
  symbol = "RELIANCE.NS",
  market = "NSE",
  horizon = "1w",
  steps = 5,
  modelKind = "trained_ml",
  methodId = "ML10_HistGB_L1_All75",
  methodName = "HistGradientBoosting L1 Multi-Step Log-Return Model (76 Causal Features)",
  modelVersion = "task12_43-hgb-l1-1w-v1.0",
  predictionMethod = "direct_multistep_log_return_ml",
  fallbackReason = null,
}) {
  const points = [];
  for (let s = 1; s <= steps; s++) {
    const est = Number((1410 + Math.sin(s * 0.5) * 6 + s * 1.1).toFixed(2));
    points.push({
      step: s,
      date: `2026-12-${String(s + 1).padStart(2, "0")}`,
      point_estimate: est,
      lower_80: Number((est - 10 - s * 2).toFixed(2)),
      upper_80: Number((est + 10 + s * 2).toFixed(2)),
      lower_95: Number((est - 18 - s * 3.2).toFixed(2)),
      upper_95: Number((est + 18 + s * 3.2).toFixed(2)),
    });
  }
  const lastPt = points[points.length - 1];
  return {
    forecast_status: "AVAILABLE",
    horizon_code: horizon,
    horizon_trading_sessions: steps,
    metadata: {
      symbol,
      market,
      historical_data_cutoff: "2026-07-18",
      horizon_code: horizon,
      horizon_trading_sessions: steps,
    },
    method: {
      method_id: methodId,
      method_name: methodName,
      model_version: modelVersion,
      model_kind: modelKind,
      horizon,
      prediction_method: predictionMethod,
      fallback_reason: fallbackReason,
      training_data_cutoff: "2022-06-24",
      ml_gate_outcome:
        modelKind === "trained_ml"
          ? "VALIDATED ML CHAMPION (TASK 12.43 G1-G6 PASSED)"
          : "NO VALIDATED ML CHAMPION",
      prediction_intervals: ["80%", "95%"],
      method_explanation: `${methodName} explanation`,
    },
    forecast_points: points,
    summary_projection: {
      cutoff_close: 1405.0,
      horizon_end_estimate: lastPt.point_estimate,
      expected_pct_change: 0.92,
      interval_95_pct_range: [-1.8, 3.6],
    },
    evaluation: {
      mae: 14.2,
      rmse: 19.4,
      mase: 0.991,
      directional_accuracy: 55.0,
      coverage_80_pct: 79.4,
      coverage_95_pct: 94.0,
      validation_sample_count: 20,
    },
  };
}

test("MainStockForecastChart and TechnicalInsightsCards render ML 1w/1m, boundaries, bands, and M1 fallback states accurately", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    logLevel: "silent",
  });

  try {
    const { default: MainStockForecastChart } = await vite.ssrLoadModule(
      "/src/components/technical/MainStockForecastChart.jsx"
    );
    const { default: TechnicalInsightsCards } = await vite.ssrLoadModule(
      "/src/components/technical/TechnicalInsightsCards.jsx"
    );
    const { buildForecastMarkdownReport } = await vite.ssrLoadModule(
      "/src/utils/exportForecastReport.js"
    );

    const analysisNse = makeMockAnalysis("RELIANCE.NS", "NSE");

    // 1. NSE 1w Trained ML state
    const fc1w = makeForecastFixture({ horizon: "1w", steps: 5 });
    const html1w = renderToStaticMarkup(
      React.createElement(MainStockForecastChart, {
        analysis: analysisNse,
        forecast: fc1w,
        horizon: "1w",
      })
    );
    assert.match(html1w, /TRAINED ML/);
    assert.match(html1w, /task12_43-hgb-l1-1w-v1\.0/);
    assert.match(html1w, /direct_multistep_log_return_ml/);
    assert.match(html1w, /#C6F36B/);
    assert.match(html1w, /Historical Ends/);
    assert.match(html1w, /ML Forecast Trajectory/);
    assert.doesNotMatch(html1w, /Fallback Reason:/);

    // 2. NSE 1m Trained ML state
    const fc1m = makeForecastFixture({
      horizon: "1m",
      steps: 21,
      methodId: "ML7_LightGBM_Huber_Stat",
      methodName: "LightGBM Huber Anchor-Interpolated Log-Return Model (49 Stationary Features)",
      modelVersion: "task12_43-lgbm-huber-1m-v1.0",
      predictionMethod: "anchor_pchip_interpolated_log_return_ml",
    });
    const htmlCards1m = renderToStaticMarkup(
      React.createElement(TechnicalInsightsCards, {
        analysis: analysisNse,
        forecast: fc1m,
        horizon: "1m",
      })
    );
    assert.match(htmlCards1m, /TRAINED ML/);
    assert.match(htmlCards1m, /task12_43-lgbm-huber-1m-v1\.0/);
    assert.match(htmlCards1m, /anchor_pchip_interpolated_log_return_ml/);
    assert.match(htmlCards1m, /Trained ML Model \(trained_ml\)/);

    // 3. Statistical Fallback state (e.g., AAPL non-NSE market) shows M1 lavender line & exact fallback_reason
    const analysisUs = makeMockAnalysis("AAPL", "NASDAQ");
    const fcFallback = makeForecastFixture({
      symbol: "AAPL",
      market: "NASDAQ",
      horizon: "1m",
      steps: 21,
      modelKind: "statistical_fallback",
      methodId: "M1_Shrunk_LogDrift_Conformal",
      methodName: "Shrunk Log-Return Drift + EWMA Conformal Intervals",
      modelVersion: "m1-phase-e-v1.0",
      predictionMethod: "shrunk_log_drift_conformal",
      fallbackReason: "NON_NSE_MARKET: Market 'NASDAQ' is outside the Task 12.43 NSE ML universe.",
    });
    const htmlFallback = renderToStaticMarkup(
      React.createElement(MainStockForecastChart, {
        analysis: analysisUs,
        forecast: fcFallback,
        horizon: "1m",
      })
    );
    assert.match(htmlFallback, /STATISTICAL FALLBACK/);
    assert.match(htmlFallback, /m1-phase-e-v1\.0/);
    assert.match(htmlFallback, /shrunk_log_drift_conformal/);
    assert.match(htmlFallback, /NON_NSE_MARKET:/);
    assert.match(htmlFallback, /#C084FC/);
    assert.match(htmlFallback, /Statistical Fallback Trajectory/);

    const htmlCardsFallback = renderToStaticMarkup(
      React.createElement(TechnicalInsightsCards, {
        analysis: analysisUs,
        forecast: fcFallback,
        horizon: "1m",
      })
    );
    assert.match(htmlCardsFallback, /Statistical Fallback Reason:/);
    assert.match(htmlCardsFallback, /NON_NSE_MARKET:/);

    // 4. Cross-symbol safety guard: RELIANCE.NS forecast must NOT render under AAPL analysis
    const htmlMismatch = renderToStaticMarkup(
      React.createElement(MainStockForecastChart, {
        analysis: analysisUs,
        forecast: fc1w,
        forecastLoading: true,
        horizon: "1w",
      })
    );
    assert.doesNotMatch(htmlMismatch, /task12_43-hgb-l1-1w-v1\.0/);
    assert.match(htmlMismatch, /Loading 1 Week/);

    // 5. Markdown export preserves model_kind, prediction_method & fallback_reason
    const mdMl = buildForecastMarkdownReport({
      symbol: "RELIANCE.NS",
      companyName: "Reliance",
      market: "NSE",
      forecast: fc1w,
    });
    assert.match(mdMl, /trained_ml/);
    assert.match(mdMl, /direct_multistep_log_return_ml/);

    const mdFb = buildForecastMarkdownReport({
      symbol: "AAPL",
      companyName: "Apple",
      market: "NASDAQ",
      forecast: fcFallback,
    });
    assert.match(mdFb, /statistical_fallback/);
    assert.match(mdFb, /NON_NSE_MARKET/);

    // 6. MultiStockForecastComparisonChart renders TCS.NS + AAPL + INFY accurately without 'No data' or Y-axis compression
    const { default: MultiStockForecastComparisonChart } = await vite.ssrLoadModule(
      "/src/components/technical/MultiStockForecastComparisonChart.jsx"
    );
    const multiComparison = {
      watchlist_id: "wl-tech",
      period: "1y",
      comparison_ready: true,
      normalised_series: [
        {
          ticker: "TCS.NS",
          market: "NSE",
          starting_adjusted_close: 3000.0,
          latest_adjusted_close: 2550.0,
          latest_valid_date: "2026-12-04",
          period_return_pct: -15.0,
          observation_count: 250,
        },
        {
          ticker: "AAPL",
          market: "NASDAQ",
          starting_adjusted_close: 280.0,
          latest_adjusted_close: 347.2,
          latest_valid_date: "2026-12-03",
          period_return_pct: 24.0,
          observation_count: 251,
        },
        {
          ticker: "INFY",
          market: "NYSE",
          starting_adjusted_close: 18.0,
          latest_adjusted_close: 12.96,
          latest_valid_date: "2026-12-03",
          period_return_pct: -28.0,
          observation_count: 251,
        },
      ],
      aligned_timeline: [
        { date: "2025-12-04", values: { "TCS.NS": 100.0, AAPL: 100.0, INFY: 100.0 } },
        { date: "2026-06-05", values: { "TCS.NS": 90.0, AAPL: 120.0, INFY: 80.0 } },
        { date: "2026-12-03", values: { "TCS.NS": 84.0, AAPL: 124.0, INFY: 72.0 } },
        { date: "2026-12-04", values: { "TCS.NS": 85.0, AAPL: null, INFY: null } },
      ],
    };
    const multiForecasts = {
      "TCS.NS": {
        loading: false,
        error: null,
        data: {
          ...makeForecastFixture({
            symbol: "TCS.NS",
            market: "NSE",
            horizon: "1w",
            steps: 5,
            modelKind: "trained_ml",
          }),
          forecast_points: [
            { step: 1, date: "2026-12-07", point_estimate: 2560, lower_80: 2510, upper_80: 2610, lower_95: 2480, upper_95: 2640 },
            { step: 2, date: "2026-12-08", point_estimate: 2575, lower_80: 2500, upper_80: 2650, lower_95: 2460, upper_95: 2690 },
          ],
          summary_projection: { cutoff_close: 2550.0, horizon_end_estimate: 2575.0, expected_pct_change: 0.98 },
        },
      },
      AAPL: {
        loading: false,
        error: null,
        data: {
          ...makeForecastFixture({
            symbol: "AAPL",
            market: "NASDAQ",
            horizon: "1w",
            steps: 5,
            modelKind: "statistical_fallback",
            methodId: "M1_Shrunk_LogDrift_Conformal",
            methodName: "Shrunk Log-Return Drift + EWMA Conformal Intervals",
            modelVersion: "m1-phase-e-v1.0",
            predictionMethod: "shrunk_log_drift_conformal",
            fallbackReason: "NON_NSE_MARKET: NASDAQ outside NSE ML universe",
          }),
          forecast_points: [
            { step: 1, date: "2026-12-04", point_estimate: 348.0, lower_80: 340.0, upper_80: 356.0, lower_95: 335.0, upper_95: 361.0 },
            { step: 2, date: "2026-12-07", point_estimate: 350.0, lower_80: 339.0, upper_80: 361.0, lower_95: 333.0, upper_95: 367.0 },
          ],
          summary_projection: { cutoff_close: 347.2, horizon_end_estimate: 350.0, expected_pct_change: 0.81 },
        },
      },
      INFY: {
        loading: false,
        error: null,
        data: {
          ...makeForecastFixture({
            symbol: "INFY",
            market: "NYSE",
            horizon: "1w",
            steps: 5,
            modelKind: "statistical_fallback",
            methodId: "M1_Shrunk_LogDrift_Conformal",
            methodName: "Shrunk Log-Return Drift + EWMA Conformal Intervals",
            modelVersion: "m1-phase-e-v1.0",
            predictionMethod: "shrunk_log_drift_conformal",
            fallbackReason: "NON_NSE_MARKET: NYSE outside NSE ML universe",
          }),
          forecast_points: [
            { step: 1, date: "2026-12-04", point_estimate: 13.0, lower_80: 12.6, upper_80: 13.4, lower_95: 12.3, upper_95: 13.7 },
            { step: 2, date: "2026-12-07", point_estimate: 13.1, lower_80: 12.5, upper_80: 13.7, lower_95: 12.2, upper_95: 14.0 },
          ],
          summary_projection: { cutoff_close: 12.96, horizon_end_estimate: 13.1, expected_pct_change: 1.08 },
        },
      },
    };

    const htmlMulti = renderToStaticMarkup(
      React.createElement(MultiStockForecastComparisonChart, {
        comparison: multiComparison,
        selectedTickers: ["TCS.NS", "AAPL", "INFY"],
        forecastsByTicker: multiForecasts,
        horizon: "1w",
        historicalRange: "1y",
        showRangeControls: false,
      })
    );
    assert.doesNotMatch(htmlMulti, /No data/);
    assert.match(htmlMulti, /Latest Valid Base-100:/);
    assert.match(htmlMulti, /Historical \| Forecast/);
    assert.match(htmlMulti, /TCS\.NS \(85\.8\)/);
    assert.match(htmlMulti, /AAPL \(125\.0\)/);
    assert.match(htmlMulti, /INFY \(72\.8\)/);
    assert.match(htmlMulti, /Trained ML/);
    assert.match(htmlMulti, /Statistical Fallback/);
    assert.doesNotMatch(htmlMulti, /500\.0/); // Y-axis must NOT stretch to thousands

    // 7. Defensive guard rejects accidentally mismatched currency/market forecast (INFY.NS against INFY NYSE)
    const htmlMismatched = renderToStaticMarkup(
      React.createElement(MultiStockForecastComparisonChart, {
        comparison: multiComparison,
        selectedTickers: ["TCS.NS", "INFY"],
        forecastsByTicker: {
          "TCS.NS": multiForecasts["TCS.NS"],
          INFY: {
            loading: false,
            error: null,
            data: makeForecastFixture({
              symbol: "INFY.NS",
              market: "NSE",
              horizon: "1w",
              steps: 5,
            }),
          },
        },
        horizon: "1w",
        historicalRange: "1y",
        showRangeControls: false,
      })
    );
    assert.match(htmlMismatched, /Market\/symbol mismatch in forecast response/);
  } finally {
    await vite.close();
  }
});
