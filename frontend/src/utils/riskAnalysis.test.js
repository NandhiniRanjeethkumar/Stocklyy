import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import test from "node:test";
import { fileURLToPath } from "node:url";

import React from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

import {
  build90DayScenarioStressViewModel,
  buildCrossAgentConflictSummary,
  buildDrawdownChartSeries,
  buildScenarioSeriesEnvelope,
  buildTailRiskComparisonSeries,
  buildVolatilityChartSeries,
  formatCurrencyPrice,
  formatCurrencyPriceDelta,
  formatPercentValue,
  formatScalarValue,
  getChallengeSeverityMeta,
  getEstimationProvenance,
  getRiskLevelMeta,
  resolveCalloutLabelPositions,
} from "./riskAnalysisHelpers.js";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const FRONTEND_ROOT = path.resolve(__dirname, "..", "..");

function buildSampleRiskPayload({ trainedMl = true, withChallenges = true } = {}) {
  return {
    success: true,
    agent_name: "Risk Analysis Agent",
    analysis_mode: "hybrid_promoted_ml_and_deterministic_risk",
    risk_status: "AVAILABLE",
    disclaimer: "Informational only; NOT investment advice.",
    overall_risk_level: withChallenges ? "ELEVATED" : "LOW",
    metadata: {
      symbol: trainedMl ? "RELIANCE.NS" : "AAPL",
      company_name: trainedMl ? "Reliance Industries Limited" : "Apple Inc.",
      market: trainedMl ? "NSE" : "NASDAQ",
      currency: trainedMl ? "INR" : "USD",
      data_source: "Yahoo Finance",
      analysis_timestamp: "2026-12-14T15:30:00Z",
      latest_bar_date: trainedMl ? "2026-12-14" : "2026-12-11",
      freshness_status: "fresh",
      observation_count: 494,
      requested_horizon: "1m",
      horizon_sessions: 21,
      lookback_period: "2y",
    },
    model_metadata: {
      promoted_artifacts: {
        volatility_h21: {
          artifact_name: "risk_vol_m3_gjr_lgbm_ensemble_h21.joblib",
          method_id: "M3_GJR_LGBM_Ensemble",
          training_cutoff: "2022-06-24",
          expected_sha256: "4b7c0f9a",
          actual_sha256: "4b7c0f9a",
          sha256_verified: trainedMl,
        },
      },
    },
    historical_risk_metrics: {
      latest_close: 1412.5,
      rv_20d_ann_pct: 20.08,
      rv_60d_ann_pct: 22.15,
      rv_252d_ann_pct: 24.4,
      ewma_30_ann_pct: 23.1,
      downside_semivol_20d_ann_pct: 14.5,
      vol_ratio_20_60: 0.91,
      hist_max_drawdown_to_date_pct: -28.4,
      drawdown_52w_pct: -19.01,
      underwater_days_52w: 74,
      max_recovery_duration_days: 145,
      last_completed_recovery_days: null,
      beta_mkt_60d: 1.04,
      beta_mkt_252d: null,
      downside_beta_60d: 1.18,
      downside_beta_252d: null,
      sector_beta_60d: 0.92,
      sector_corr_60d: 0.64,
      idiosyncratic_vol_60d_ann_pct: 17.8,
      idiosyncratic_var_share_60d: 0.68,
      overnight_gap_1d_pct: 0.25,
      overnight_gap_max_abs_20d_pct: 1.85,
      gap_down_ge2pct_count_20d: 1,
      vol_rel_20d: 1.12,
      amihud_illiq_20d: 0.0021,
      vix_level: 14.97,
      vrp_20d_pct: -5.11,
      benchmark_symbol: trainedMl ? "^NSEI" : "^GSPC",
      vix_symbol: trainedMl ? "^INDIAVIX" : "^VIX",
      sector_index_symbol: trainedMl ? "^CNXENERGY" : null,
      estimation_type: "deterministic_calculation",
    },
    ml_volatility_21d: trainedMl
      ? {
          available: true,
          horizon_sessions: 21,
          forecast_vol_ann_pct: 23.47,
          estimation_type: "trained_ml",
          method_id: "M3_GJR_LGBM_Ensemble",
          method_name: "GJR-GARCH(1,1)-t + LightGBM Gamma Volatility Ensemble (21-Session)",
          ml_eligible: true,
          artifact_sha256_verified: true,
          fallback_reason: null,
        }
      : {
          available: true,
          horizon_sessions: 21,
          forecast_vol_ann_pct: 22.41,
          estimation_type: "deterministic_fallback",
          method_id: "B0_EWMA_30_Fallback",
          method_name: "EWMA (span=30) Deterministic Volatility Fallback",
          ml_eligible: false,
          artifact_sha256_verified: false,
          fallback_reason: "NON_NSE_MARKET: Market 'NASDAQ' is outside the Task 15.3 NSE training universe.",
        },
    tail_risk_5d_5pct: trainedMl
      ? {
          available: true,
          horizon_sessions: 5,
          alpha: 0.05,
          var_5pct_pct: -5.09,
          cvar_5pct_pct: -7.33,
          estimation_type: "trained_ml",
          method_id: "M1_GJR_GARCH_t_EVT",
          method_name: "GJR-GARCH(1,1)-t + EVT GPD Tail Risk Estimator (5-Session, 5% VaR/CVaR)",
          ml_eligible: true,
          artifact_sha256_verified: true,
          fallback_reason: null,
        }
      : {
          available: true,
          horizon_sessions: 5,
          alpha: 0.05,
          var_5pct_pct: -5.19,
          cvar_5pct_pct: -6.47,
          estimation_type: "deterministic_fallback",
          method_id: "B1_CornishFisher_252d_Fallback",
          method_name: "Cornish-Fisher (252d EWMA + Higher Moments) Tail Risk Fallback",
          ml_eligible: false,
          artifact_sha256_verified: false,
          fallback_reason: "NON_NSE_MARKET: Market 'NASDAQ' is outside the Task 15.3 NSE EVT calibration universe.",
        },
    deterministic_fallbacks: {
      volatility_5d: {
        available: true,
        horizon_sessions: 5,
        forecast_vol_ann_pct: 22.95,
        estimation_type: "deterministic_calculation",
        method_id: "M1_GJR_GARCH_t_Det",
        method_name: "GJR-GARCH(1,1)-t (Deterministic Econometric Estimator)",
      },
      tail_risk_estimates: {
        h5_5pct: { historical_sim_var_pct: -4.9, historical_sim_cvar_pct: -6.9 },
        h5_10pct: {
          var_pct: -3.9,
          cvar_pct: -5.8,
          estimation_type: "deterministic_calculation",
          method_name: "Cornish-Fisher (252d EWMA + Higher Moments)",
        },
        h21_5pct: {
          var_pct: -9.8,
          cvar_pct: -13.1,
          historical_sim_var_pct: -9.1,
          historical_sim_cvar_pct: -11.9,
          estimation_type: "deterministic_calculation",
          method_name: "Cornish-Fisher (252d EWMA + Higher Moments)",
        },
        h21_10pct: {
          var_pct: -7.5,
          cvar_pct: -10.4,
          estimation_type: "deterministic_calculation",
          method_name: "Cornish-Fisher (252d EWMA + Higher Moments)",
        },
      },
      drawdown_21d: {
        available: true,
        estimation_type: "deterministic_calculation",
        historical_median_drawdown_pct: -4.1,
        historical_p10_drawdown_pct: -10.8,
        historical_p05_drawdown_pct: -14.2,
        worst_observed_21d_drawdown_pct: -19.01,
      },
      downside_probabilities: {
        status: "unavailable",
        estimation_type: "unavailable",
        reason: "NO USEFUL ML CHAMPION in Task 15.3 validation.",
        ml_prob_loss_ge_5pct_5d: null,
        ml_prob_dd_ge_10pct_21d: null,
        descriptive_historical_frequencies: {
          estimation_type: "descriptive_historical_frequency",
          empirical_5d_loss_ge_5pct_freq_pct: 6.2,
          empirical_21d_loss_ge_5pct_freq_pct: 14.5,
          empirical_21d_loss_ge_10pct_freq_pct: 4.1,
          empirical_21d_dd_ge_10pct_freq_pct: 12.0,
        },
      },
    },
    downside_scenarios: [
      {
        scenario_id: "SCEN_MKT_SELLOFF_10PCT",
        title: "Broad Market -10% Selloff Beta Shock",
        estimated_impact_pct: -11.8,
        basis: "Uses trailing 60d downside beta = 1.18 under a hypothetical -10% index shock.",
      },
    ],
    scenario_stress_90d: {
      available: true,
      estimation_type: "illustrative_parametric_stress",
      ml_model_backed: false,
      label: "Illustrative Parametric Stress – Non-ML",
      horizon_calendar_days: 90,
      horizon_trading_sessions: 64,
      currency: trainedMl ? "INR" : "USD",
      base_date: trainedMl ? "2026-12-14" : "2026-12-11",
      base_price: trainedMl ? 1412.5 : 245.1,
      volatility_basis: trainedMl ? "GJR-GARCH(1,1)-t" : "EWMA(30)",
      drift_basis: "M1 Shrunk Drift (0.25x trailing 252d log returns)",
      scenarios: {
        bull: {
          id: "bull_case",
          label: "Bull Case (Upside)",
          subtitle: "+1σ Conditional Volatility Envelope",
          ending_price: trainedMl ? 1618.4 : 279.8,
          pct_change: trainedMl ? 14.58 : 14.16,
          methodology_note: "Base M1 shrunk drift plus +1.0σ conditional volatility envelope.",
        },
        base: {
          id: "base_case",
          label: "Base Case (Expected Drift)",
          subtitle: "M1 Shrunk Historical Drift",
          ending_price: trainedMl ? 1441.2 : 250.4,
          pct_change: trainedMl ? 2.03 : 2.16,
          methodology_note: "Uses 0.25x shrunk trailing mean daily log return.",
        },
        bear: {
          id: "bear_case",
          label: "Bear Case (Downside Stress Shock)",
          subtitle: "Downside Beta Shock + 1.5x Stress Vol",
          ending_price: trainedMl ? 1058.6 : 186.2,
          pct_change: trainedMl ? -25.05 : -24.03,
          methodology_note: "Combines downside beta -10% shock with 1.5x conditional volatility.",
        },
      },
      series: [
        {
          session_index: 0,
          date: trainedMl ? "2026-12-14" : "2026-12-11",
          bull_price: trainedMl ? 1412.5 : 245.1,
          base_price: trainedMl ? 1412.5 : 245.1,
          bear_price: trainedMl ? 1412.5 : 245.1,
        },
        {
          session_index: 32,
          date: "2027-01-28",
          bull_price: trainedMl ? 1514.0 : 262.1,
          base_price: trainedMl ? 1426.8 : 247.7,
          bear_price: trainedMl ? 1228.5 : 214.0,
        },
        {
          session_index: 64,
          date: "2027-03-14",
          bull_price: trainedMl ? 1618.4 : 279.8,
          base_price: trainedMl ? 1441.2 : 250.4,
          bear_price: trainedMl ? 1058.6 : 186.2,
        },
      ],
      assumptions: {
        drift_shrinkage_factor: 0.25,
        base_daily_drift_pct: 0.031,
        base_annualized_drift_pct: 7.81,
        volatility_model: trainedMl ? "GJR-GARCH(1,1)-t" : "EWMA(30)",
        trailing_ewma_ann_pct: 23.1,
        horizon_end_cond_vol_ann_pct: 24.2,
        bull_sigma_multiplier: 1.0,
        bear_vol_multiplier: 1.5,
        beta_metric_used: "downside_beta_60d",
        beta_value_used: 1.18,
        broad_market_shock_applied_pct: -10.0,
      },
      disclaimer:
        "Illustrative Parametric Stress paths only (Non-ML). Not a trained 90-day ML model.",
    },
    risk_factors: [
      {
        factor: "MODERATE_52W_DRAWDOWN",
        severity: "MEDIUM",
        evidence: "Stock is -19.01% below its trailing 52-week peak.",
      },
    ],
    devils_advocate: withChallenges
      ? {
          symbol: "RELIANCE.NS",
          evaluated_at_utc: "2026-12-14T15:30:01Z",
          data_completeness_status: "PARTIAL_UPSTREAM_DATA",
          incomplete_data_notices: [
            "ML downside probabilities unavailable (NO USEFUL ML CHAMPION in Task 15.3).",
          ],
          challenge_count: 1,
          high_severity_count: 1,
          medium_severity_count: 0,
          overall_challenge_level: "ELEVATED_CAUTION",
          challenges: [
            {
              rule_id: "DA_04_UPSIDE_VS_ASYMMETRIC_TAIL_LOSS",
              severity: "HIGH",
              conflicting_agents: ["forecast", "risk"],
              affected_agent: "forecast",
              optimistic_claim: "Expected 21d return=+3.20%.",
              risk_counter_evidence: "Tail 5% VaR=-9.8%, CVaR (Expected Shortfall)=-13.10%.",
              explanation: "Left-tail expected shortfall magnitude exceeds central upside estimate.",
              timestamp_utc: "2026-12-14",
            },
          ],
        }
      : {
          symbol: "AAPL",
          evaluated_at_utc: "2026-12-14T15:30:01Z",
          data_completeness_status: "NO_UPSTREAM_AGENTS",
          incomplete_data_notices: [
            "Fundamental agent metrics unavailable; DA_02 balance-sheet contradiction checks skipped.",
          ],
          challenge_count: 0,
          high_severity_count: 0,
          medium_severity_count: 0,
          overall_challenge_level: "ALIGNED_NO_MAJOR_CONFLICT",
          challenges: [],
        },
    unavailable_outputs: [
      {
        output: "downside_probabilities",
        status: "unavailable",
        reason: "NO USEFUL ML CHAMPION in Task 15.3.",
      },
    ],
    limitations: ["Trained on NSE dev universe <= 2022-06-24."],
  };
}

test("riskAnalysisHelpers never turn null or missing values into zeros and preserve provenance", () => {
  assert.equal(formatPercentValue(null), "Unavailable");
  assert.equal(formatPercentValue(undefined), "Unavailable");
  assert.equal(formatPercentValue(Number.NaN), "Unavailable");
  assert.equal(formatPercentValue(23.47), "23.47%");
  assert.equal(formatPercentValue(2.5, 2, true), "+2.50%");

  assert.equal(formatScalarValue(null), "Unavailable");
  assert.equal(formatScalarValue(0, 0), "0");
  assert.equal(formatScalarValue(1.184, 2), "1.18");

  assert.equal(getRiskLevelMeta("HIGH").tone, "high");
  assert.equal(getRiskLevelMeta(null).label, "UNAVAILABLE");
  assert.equal(getChallengeSeverityMeta("SEVERE_CONTRADICTION").tone, "high");

  const mlProv = getEstimationProvenance("trained_ml", true, true);
  assert.equal(mlProv.tone, "ml");
  assert.match(mlProv.label, /SHA256 Verified/);

  const fbProv = getEstimationProvenance("deterministic_fallback", false, false);
  assert.equal(fbProv.tone, "fallback");

  const payload = buildSampleRiskPayload({ trainedMl: true, withChallenges: true });
  assert.equal(buildVolatilityChartSeries(payload).length, 8);
  assert.equal(buildDrawdownChartSeries(payload).length, 6);
  assert.equal(buildTailRiskComparisonSeries(payload).length, 4);
  assert.deepEqual(buildVolatilityChartSeries(null), []);

  assert.equal(formatCurrencyPrice(null, "INR", "NSE"), "Unavailable");
  assert.equal(formatCurrencyPrice(undefined, "USD", "NASDAQ"), "Unavailable");
  assert.equal(formatCurrencyPrice(1412.5, "INR", "NSE"), "₹1,412.50");
  assert.equal(formatCurrencyPrice(245.1, "USD", "NASDAQ"), "$245.10");

  const s90Vm = build90DayScenarioStressViewModel(payload);
  assert.equal(s90Vm.available, true);
  assert.equal(s90Vm.ml_model_backed, false);
  assert.equal(s90Vm.label, "Illustrative Parametric Stress – Non-ML");
  assert.equal(s90Vm.cards.length, 3);
  assert.equal(s90Vm.series.length, 3);
  assert.equal(s90Vm.symbol, "RELIANCE.NS");
  assert.ok(Math.abs(s90Vm.cards[0].price_delta - 205.9) < 0.01);

  assert.equal(formatCurrencyPriceDelta(1618.4, 1412.5, "INR", "NSE"), "+₹205.90");
  assert.equal(formatCurrencyPriceDelta(1058.6, 1412.5, "INR", "NSE"), "-₹353.90");
  assert.equal(formatCurrencyPriceDelta(null, 1412.5, "INR", "NSE"), "Unavailable");
  assert.equal(formatCurrencyPriceDelta(279.8, 245.1, "USD", "NASDAQ"), "+$34.70");

  // Envelope rescales strictly to visible scenarios
  const envAll = buildScenarioSeriesEnvelope(s90Vm.series, ["bull", "base", "bear"]);
  const envBaseOnly = buildScenarioSeriesEnvelope(s90Vm.series, ["base"]);
  assert.ok(envAll && envBaseOnly);
  assert.ok(envBaseOnly.range < envAll.range);
  assert.equal(buildScenarioSeriesEnvelope(s90Vm.series, []), null);

  // Collision-avoidance pushes overlapping labels apart inside bounds
  const resolved = resolveCalloutLabelPositions(
    [
      { key: "bull", y: 100 },
      { key: "base", y: 102 },
      { key: "bear", y: 104 },
    ],
    24,
    30,
    320
  );
  assert.ok(resolved[1].labelY - resolved[0].labelY >= 24);
  assert.ok(resolved[2].labelY - resolved[1].labelY >= 24);

  // Cross-agent conflict summary strictly guards against false no-conflict status
  const sigConflict = buildCrossAgentConflictSummary(payload);
  assert.equal(sigConflict.statusLabel, "Significant Conflict");
  assert.equal(sigConflict.challengeCount, 1);
  assert.deepEqual(sigConflict.conflictingAgents, ["Forecast", "Risk"]);
  assert.equal(sigConflict.notices.length, 1);

  const noUpstreamPayload = buildSampleRiskPayload({ trainedMl: false, withChallenges: false });
  const insuffConflict = buildCrossAgentConflictSummary(noUpstreamPayload);
  assert.equal(insuffConflict.statusLabel, "Insufficient Upstream Data");
  assert.equal(insuffConflict.isNoConflictAllowed, false);
  assert.equal(insuffConflict.tone, "insufficient");

  const partialNoConflict = buildCrossAgentConflictSummary({
    ...noUpstreamPayload,
    devils_advocate: {
      ...noUpstreamPayload.devils_advocate,
      data_completeness_status: "PARTIAL_UPSTREAM_DATA",
      overall_challenge_level: "ALIGNED_NO_MAJOR_CONFLICT",
      challenges: [],
      challenge_count: 0,
    },
  });
  assert.equal(partialNoConflict.statusLabel, "Insufficient Upstream Data");
  assert.equal(partialNoConflict.isNoConflictAllowed, false);

  const modConflict = buildCrossAgentConflictSummary({
    ...noUpstreamPayload,
    devils_advocate: {
      data_completeness_status: "COMPLETE",
      overall_challenge_level: "MODERATE_CAUTION",
      challenge_count: 1,
      high_severity_count: 0,
      medium_severity_count: 1,
      incomplete_data_notices: [],
      challenges: [
        {
          rule_id: "DA_05_OUTLOOK_VS_SYSTEMIC_DOWNSIDE_EXPOSURE",
          severity: "MEDIUM",
          conflicting_agents: ["technical", "risk"],
          affected_agent: "technical",
          risk_counter_evidence: "Downside Beta(60d)=1.45.",
          explanation: "Elevated market sensitivity under bullish stance.",
        },
      ],
    },
  });
  assert.equal(modConflict.statusLabel, "Moderate Conflict");
  assert.deepEqual(modConflict.conflictingAgents, ["Technical", "Risk"]);

  // news_sentiment agent label formats cleanly and 2 MEDIUM (ELEVATED_CAUTION) maps consistently to Significant Conflict
  const elevatedMedConflict = buildCrossAgentConflictSummary({
    ...noUpstreamPayload,
    devils_advocate: {
      data_completeness_status: "COMPLETE",
      overall_challenge_level: "ELEVATED_CAUTION",
      challenge_count: 2,
      high_severity_count: 0,
      medium_severity_count: 2,
      incomplete_data_notices: [],
      challenges: [
        {
          rule_id: "DA_03_POSITIVE_NEWS_VS_ELEVATED_MARKET_STRESS",
          severity: "MEDIUM",
          conflicting_agents: ["news_sentiment", "risk"],
          affected_agent: "news_sentiment",
          risk_counter_evidence: "Vol shock ratio=1.35x.",
          explanation: "Headlines lag volatility.",
        },
        {
          rule_id: "DA_05_OUTLOOK_VS_SYSTEMIC_DOWNSIDE_EXPOSURE",
          severity: "MEDIUM",
          conflicting_agents: ["technical", "risk"],
          affected_agent: "technical",
          risk_counter_evidence: "Downside Beta(60d)=1.45.",
          explanation: "Elevated market sensitivity.",
        },
      ],
    },
  });
  assert.equal(elevatedMedConflict.statusLabel, "Significant Conflict");
  assert.deepEqual(elevatedMedConflict.conflictingAgents, ["News & Sentiment", "Risk", "Technical"]);

  // Backend INSUFFICIENT_DATA level never produces positive no-conflict status
  const insufLevel = buildCrossAgentConflictSummary({
    ...noUpstreamPayload,
    devils_advocate: {
      data_completeness_status: "PARTIAL_UPSTREAM_DATA",
      overall_challenge_level: "INSUFFICIENT_DATA",
      challenge_count: 0,
      high_severity_count: 0,
      medium_severity_count: 0,
      incomplete_data_notices: ["Quantitative Risk Agent metrics unavailable."],
      challenges: [],
    },
  });
  assert.equal(insufLevel.statusLabel, "Insufficient Upstream Data");
  assert.equal(insufLevel.isNoConflictAllowed, false);

  const trueAligned = buildCrossAgentConflictSummary({
    ...noUpstreamPayload,
    devils_advocate: {
      data_completeness_status: "COMPLETE",
      overall_challenge_level: "ALIGNED_NO_MAJOR_CONFLICT",
      challenge_count: 0,
      high_severity_count: 0,
      medium_severity_count: 0,
      incomplete_data_notices: [],
      challenges: [],
    },
  });
  assert.equal(trueAligned.statusLabel, "No Major Conflict Detected");
  assert.equal(trueAligned.isNoConflictAllowed, true);

  const missingVm = build90DayScenarioStressViewModel({
    ...payload,
    scenario_stress_90d: { available: false, reason: "Insufficient history (< 60 observations)" },
  });
  assert.equal(missingVm.available, false);
  assert.match(missingVm.reason, /Insufficient history/);
});

test("RiskAnalysisPanel renders trained ML NSE state, unavailable ML probabilities, charts, and Devil's Advocate", async () => {
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });

  try {
    const { default: RiskAnalysisPanel } = await vite.ssrLoadModule(
      "/src/components/risk/RiskAnalysisPanel.jsx"
    );

    // 1. NSE Trained ML + Devil's Advocate Challenge
    const mlHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, {
        data: buildSampleRiskPayload({ trainedMl: true, withChallenges: true }),
        onRunCrossAgentCheck: () => {},
      })
    );
    assert.match(mlHtml, /ELEVATED RISK/);
    assert.match(mlHtml, /Trained ML · SHA256 Verified/);
    assert.match(mlHtml, /23\.47%/);
    assert.match(mlHtml, /-5\.09%/);
    assert.match(mlHtml, /-7\.33%/);
    assert.match(mlHtml, /ML P\(5d Loss .* 5%\).*?Unavailable/);
    assert.match(mlHtml, /DA_04_UPSIDE_VS_ASYMMETRIC_TAIL_LOSS/);
    assert.match(mlHtml, /Affected: forecast/);
    assert.match(mlHtml, /Broad Market -10% Selloff Beta Shock/);
    assert.match(mlHtml, /Volatility Term Structure/);
    assert.match(mlHtml, /Value at Risk \(VaR\) vs\. Conditional VaR/);
    assert.match(mlHtml, /Alternative Scenario Stress Analysis \(90-Day\)/);
    assert.match(mlHtml, /Illustrative Parametric Stress – Non-ML/);
    assert.match(mlHtml, /Bull Case \(Upside\)/);
    assert.match(mlHtml, /Base Case \(Expected Drift\)/);
    assert.match(mlHtml, /Bear Case \(Downside Stress Shock\)/);
    assert.match(mlHtml, /₹1,618\.40/);
    assert.match(mlHtml, /\+14\.58%/);
    assert.match(mlHtml, /₹1,058\.60/);
    assert.match(mlHtml, /-25\.05%/);
    assert.match(mlHtml, /\+₹205\.90/);
    assert.match(mlHtml, /-₹353\.90/);
    assert.match(mlHtml, /Start ₹1,412\.50/);
    assert.match(mlHtml, /aria-pressed="true"/);
    assert.match(mlHtml, /Dispersion Band/);
    assert.match(mlHtml, /Detailed Model Assumptions/);
    assert.match(mlHtml, /Uncertainty &amp; Limitations/);
    assert.match(mlHtml, /Cross-Agent Conflict Analysis/);
    assert.match(mlHtml, /Significant Conflict/);
    assert.match(mlHtml, /1<\/strong> evidence-backed challenge/);

    // 2. Non-NSE Deterministic Fallback + Incomplete-Data Notices without fabricated challenges + USD 90D paths
    const fallbackHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, {
        data: buildSampleRiskPayload({ trainedMl: false, withChallenges: false }),
        onRunCrossAgentCheck: () => {},
      })
    );
    assert.match(fallbackHtml, /LOW RISK/);
    assert.match(fallbackHtml, /Deterministic Fallback/);
    assert.match(fallbackHtml, /NON_NSE_MARKET/);
    assert.match(fallbackHtml, /NO_UPSTREAM_AGENTS/);
    assert.match(fallbackHtml, /Fundamental agent metrics unavailable/);
    assert.match(fallbackHtml, /\$279\.80/);
    assert.match(fallbackHtml, /\$186\.20/);
    assert.match(fallbackHtml, /Start \$245\.10/);
    assert.match(fallbackHtml, /Insufficient Upstream Data/);
    assert.match(fallbackHtml, /INSUFFICIENT UPSTREAM DATA/);
    assert.doesNotMatch(fallbackHtml, /No Major Conflict Detected/);
    assert.doesNotMatch(fallbackHtml, /ALIGNED NO MAJOR CONFLICT/);

    // 2a. PARTIAL_UPSTREAM_DATA with 0 challenges must NOT show green aligned status in either panel
    const partialEmptyPayload = buildSampleRiskPayload({ trainedMl: true, withChallenges: false });
    partialEmptyPayload.devils_advocate = {
      ...partialEmptyPayload.devils_advocate,
      data_completeness_status: "PARTIAL_UPSTREAM_DATA",
      overall_challenge_level: "ALIGNED_NO_MAJOR_CONFLICT",
      challenge_count: 0,
      challenges: [],
    };
    const partialEmptyHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, { data: partialEmptyPayload })
    );
    assert.match(partialEmptyHtml, /Insufficient Upstream Data/);
    assert.match(partialEmptyHtml, /INSUFFICIENT UPSTREAM DATA/);
    assert.doesNotMatch(partialEmptyHtml, /No Major Conflict Detected/);
    assert.doesNotMatch(partialEmptyHtml, /ALIGNED NO MAJOR CONFLICT/);

    // 2a-ii. COMPLETE upstream data with 0 challenges legitimately shows positive no-conflict status in both panels
    const completeAlignedPayload = buildSampleRiskPayload({ trainedMl: true, withChallenges: false });
    completeAlignedPayload.devils_advocate = {
      ...completeAlignedPayload.devils_advocate,
      data_completeness_status: "COMPLETE",
      overall_challenge_level: "ALIGNED_NO_MAJOR_CONFLICT",
      challenge_count: 0,
      incomplete_data_notices: [],
      challenges: [],
    };
    const completeAlignedHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, { data: completeAlignedPayload })
    );
    assert.match(completeAlignedHtml, /No Major Conflict Detected/);
    assert.match(completeAlignedHtml, /ALIGNED NO MAJOR CONFLICT/);

    // 2b. Cross-agent error surfaces cleanly inside Conflict Analysis card without breaking UI
    const crossErrHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, {
        data: completeAlignedPayload,
        crossAgentError: "Orchestrator request timed out.",
        onRunCrossAgentCheck: () => {},
      })
    );
    assert.match(crossErrHtml, /Cross-agent evaluation failed: Orchestrator request timed out\./);
    assert.match(crossErrHtml, /Refresh Check/);

    // 2c. Unavailable 90D scenario stress renders clean notice without fake polylines
    const noScenarioPayload = buildSampleRiskPayload({ trainedMl: true, withChallenges: false });
    noScenarioPayload.scenario_stress_90d = { available: false, reason: "Trailing EWMA unavailable." };
    const noScenHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, { data: noScenarioPayload })
    );
    assert.match(noScenHtml, /90-Day Scenario Stress Unavailable/);
    assert.match(noScenHtml, /Trailing EWMA unavailable/);

    // 3. Loading, Error & Empty UI States
    const loadingHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, { data: null, loading: true })
    );
    assert.match(loadingHtml, /Evaluating historical volatility/);

    const errHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, {
        data: null,
        error: "Market data provider timed out.",
        onRetry: () => {},
      })
    );
    assert.match(errHtml, /Risk Analysis Unavailable/);
    assert.match(errHtml, /Market data provider timed out/);
    assert.match(errHtml, /Retry Analysis/);

    const emptyHtml = renderToStaticMarkup(
      React.createElement(RiskAnalysisPanel, { data: null })
    );
    assert.match(emptyHtml, /Select a Stock/);
  } finally {
    await vite.close();
  }
});

test("App router and Dashboard navigation wire Risk Analysis cleanly without duplicate cards", async () => {
  const appSource = fs.readFileSync(path.join(FRONTEND_ROOT, "src/App.jsx"), "utf8");
  assert.match(appSource, /import RiskAnalysis from "\.\/pages\/RiskAnalysis";/);
  assert.match(appSource, /<Route path="\/dashboard\/risk-analysis" element=\{<RiskAnalysis \/>\} \/>/);

  const dashSource = fs.readFileSync(path.join(FRONTEND_ROOT, "src/pages/Dashboard.jsx"), "utf8");
  assert.match(dashSource, /navigate\(`\/dashboard\/risk-analysis\?\$\{params\.toString\(\)\}`\)/);
  assert.equal((dashSource.match(/label:\s*"Risk Analysis"/g) || []).length, 1);

  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const authMod = await vite.ssrLoadModule("/src/services/authService.js");
    const riskServiceMod = await vite.ssrLoadModule("/src/services/riskService.js");
    const calls = [];
    const origPost = authMod.default.post;
    authMod.default.post = async (url, payload) => {
      calls.push({ url, payload });
      return { data: { success: true } };
    };
    try {
      await riskServiceMod.analyzeStockRisk({ symbol: "reliance.ns", market: "nse", horizon: "1w", period: "2y" });
      await riskServiceMod.runCrossAgentRiskCheck({ symbol: "AAPL", market: "NASDAQ", horizon: "1m", period: "2y" });
    } finally {
      authMod.default.post = origPost;
    }
    assert.equal(calls.length, 2);
    assert.equal(calls[0].url, "/api/risk/analyze");
    assert.deepEqual(calls[0].payload, { symbol: "RELIANCE.NS", horizon: "1w", period: "2y", market: "NSE" });
    assert.equal(calls[1].url, "/research/orchestrate");
    assert.equal(calls[1].payload.persist_history, false);
    assert.equal(calls[1].payload.include_risk, true);
  } finally {
    await vite.close();
  }
});

test("DashboardLayout sidebar exposes Risk Analysis link and highlights active route", async () => {
  const { MemoryRouter } = await import("react-router-dom");
  const vite = await createServer({
    root: FRONTEND_ROOT,
    server: { middlewareMode: true },
    appType: "custom",
    optimizeDeps: { noDiscovery: true },
  });
  try {
    const { default: DashboardLayout } = await vite.ssrLoadModule(
      "/src/components/DashboardLayout.jsx"
    );
    const { default: AppErrorBoundary } = await vite.ssrLoadModule(
      "/src/components/AppErrorBoundary.jsx"
    );

    const renderSidebarAt = (initialEntry) =>
      renderToStaticMarkup(
        React.createElement(
          AppErrorBoundary,
          null,
          React.createElement(
            MemoryRouter,
            { initialEntries: [initialEntry] },
            React.createElement(
              DashboardLayout,
              { user: { full_name: "Nandhini R" }, onLogout: () => {} },
              React.createElement("div", null, "Page Content")
            )
          )
        )
      );

    // 1. Active highlight on /dashboard/risk-analysis + Shield SVG icon
    const riskHtml = renderSidebarAt("/dashboard/risk-analysis");
    assert.match(riskHtml, /href="\/dashboard\/risk-analysis"/);
    assert.match(riskHtml, /class="sidebar-link active"[^>]*href="\/dashboard\/risk-analysis"|href="\/dashboard\/risk-analysis"[^>]*class="sidebar-link active"/);
    assert.match(riskHtml, /<span>Risk Analysis Agent<\/span>/);
    assert.match(riskHtml, /<svg[^>]*lucide-shield-alert/);

    // 2. Visible and inactive when on Watchlist & Overview
    const watchlistHtml = renderSidebarAt("/dashboard/watchlist");
    assert.match(watchlistHtml, /href="\/dashboard\/risk-analysis"/);
    assert.match(watchlistHtml, /class="sidebar-link active"[^>]*href="\/dashboard\/watchlist"|href="\/dashboard\/watchlist"[^>]*class="sidebar-link active"/);
    assert.doesNotMatch(watchlistHtml, /class="sidebar-link active"[^>]*href="\/dashboard\/risk-analysis"|href="\/dashboard\/risk-analysis"[^>]*class="sidebar-link active"/);

    const overviewHtml = renderSidebarAt("/dashboard");
    assert.match(overviewHtml, /href="\/dashboard\/risk-analysis"/);
    assert.match(overviewHtml, /class="sidebar-link active"[^>]*href="\/dashboard"|href="\/dashboard"[^>]*class="sidebar-link active"/);
  } finally {
    await vite.close();
  }
});
