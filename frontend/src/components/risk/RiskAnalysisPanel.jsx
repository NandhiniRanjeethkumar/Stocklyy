import React from "react";
import {
  buildCrossAgentConflictSummary,
  formatPercentValue,
  formatScalarValue,
  formatUtcTimestamp,
  getChallengeSeverityMeta,
  getEstimationProvenance,
  getRiskLevelMeta,
} from "../../utils/riskAnalysisHelpers";
import {
  DrawdownComparisonChart,
  HistoricalRiskIndicatorsPanel,
  TailRiskComparisonChart,
  VolatilityComparisonChart,
} from "./RiskVisualisations";
import ScenarioStressChart90D from "./ScenarioStressChart90D";

function ProvenanceTag({ estimationType, mlEligible = false, shaVerified = false }) {
  const meta = getEstimationProvenance(estimationType, mlEligible, shaVerified);
  return (
    <span className={`rx-prov-tag ${meta.tone}`}>
      <i className="rx-prov-dot" />
      {meta.label}
    </span>
  );
}

export default function RiskAnalysisPanel({
  data,
  loading = false,
  error = "",
  crossAgentLoading = false,
  crossAgentError = "",
  onRunCrossAgentCheck,
  onRetry,
}) {
  if (loading && !data) {
    return (
      <section className="rx-status-state" aria-live="polite">
        <div className="ra-spinner" />
        <p>Evaluating historical volatility, tail risk, and scenario stress trajectories...</p>
      </section>
    );
  }

  if (error && !data) {
    return (
      <section className="rx-status-state rx-status-error" role="alert">
        <h3>Risk Analysis Unavailable</h3>
        <p>{error}</p>
        {onRetry && (
          <button type="button" className="rx-btn-primary" onClick={onRetry}>
            Retry Analysis
          </button>
        )}
      </section>
    );
  }

  if (!data) {
    return (
      <section className="rx-status-state">
        <h3>Select a Stock</h3>
        <p>
          Choose a ticker above to inspect volatility, beta, drawdown, VaR/CVaR, and 90-day scenario stress paths.
        </p>
      </section>
    );
  }

  const meta = data.metadata || {};
  const modelMeta = data.model_metadata || {};
  const hist = data.historical_risk_metrics || {};
  const mlVol21 = data.ml_volatility_21d || {};
  const tail5 = data.tail_risk_5d_5pct || {};
  const det = data.deterministic_fallbacks || {};
  const vol5 = det.volatility_5d || {};
  const tailDet = det.tail_risk_estimates || {};
  const dd21 = det.drawdown_21d || {};
  const dp = det.downside_probabilities || {};
  const empFreq = dp.descriptive_historical_frequencies || {};
  const scenarios = Array.isArray(data.downside_scenarios) ? data.downside_scenarios : [];
  const factors = Array.isArray(data.risk_factors) ? data.risk_factors : [];
  const da = data.devils_advocate || {};
  const challenges = Array.isArray(da.challenges) ? da.challenges : [];
  const notices = Array.isArray(da.incomplete_data_notices) ? da.incomplete_data_notices : [];
  const unavailableOutputs = Array.isArray(data.unavailable_outputs) ? data.unavailable_outputs : [];
  const limitations = Array.isArray(data.limitations) ? data.limitations : [];

  const conflictSummary = buildCrossAgentConflictSummary(data);
  const riskMeta = getRiskLevelMeta(data.overall_risk_level);
  const rawDaMeta = getChallengeSeverityMeta(da.overall_challenge_level);
  const daMeta = conflictSummary.hasConflict
    ? rawDaMeta
    : conflictSummary.isNoConflictAllowed
    ? rawDaMeta
    : { label: "INSUFFICIENT UPSTREAM DATA", tone: "insufficient" };

  const selectedHorizonIs1w = meta.requested_horizon === "1w" || meta.horizon_sessions === 5;
  const artifacts = modelMeta.promoted_artifacts || {};
  const activeVolValue = selectedHorizonIs1w ? vol5.forecast_vol_ann_pct : mlVol21.forecast_vol_ann_pct;
  const activeVolProv = selectedHorizonIs1w
    ? { type: vol5.estimation_type, ml: false, sha: false }
    : {
        type: mlVol21.estimation_type,
        ml: Boolean(mlVol21.ml_eligible),
        sha: Boolean(mlVol21.artifact_sha256_verified),
      };

  const activeVolProvMeta = getEstimationProvenance(
    activeVolProv.type,
    activeVolProv.ml,
    activeVolProv.sha
  );
  const tailProvMeta = getEstimationProvenance(
    tail5.estimation_type,
    tail5.ml_eligible,
    tail5.artifact_sha256_verified
  );

  return (
    <div className="rx-stack">
      {/* B. Essential Risk Overview — Single #111827 Surface, 5 Balanced Metrics, Spacing Only */}
      <section className="rx-kpi-card" aria-label="Essential risk overview">
        <div className="rx-kpi-grid">
          <div
            className="rx-kpi-cell"
            title={`Volatility engine: ${activeVolProvMeta.label}${mlVol21.method_name ? ` (${mlVol21.method_name})` : ""}`}
          >
            <span className="rx-kpi-label">Annualised Volatility</span>
            <strong className="rx-kpi-value">
              {formatPercentValue(activeVolValue)}
            </strong>
            <span className="rx-kpi-sub">
              {selectedHorizonIs1w ? "5d forecast" : "21d forecast"}
            </span>
          </div>

          <div
            className="rx-kpi-cell"
            title={`Market 60d beta: ${formatScalarValue(hist.beta_mkt_60d, 2)}`}
          >
            <span className="rx-kpi-label">Beta (60d Downside)</span>
            <strong className="rx-kpi-value">
              {formatScalarValue(hist.downside_beta_60d, 2)}
            </strong>
            <span className="rx-kpi-sub">
              vs {hist.benchmark_symbol || "Benchmark"}
            </span>
          </div>

          <div
            className="rx-kpi-cell"
            title={`Historical max drawdown: ${formatPercentValue(hist.hist_max_drawdown_to_date_pct)}`}
          >
            <span className="rx-kpi-label">Max Drawdown</span>
            <strong className="rx-kpi-value is-neg">
              {formatPercentValue(hist.drawdown_52w_pct)}
            </strong>
            <span className="rx-kpi-sub">52-week current</span>
          </div>

          <div
            className="rx-kpi-cell"
            title={`VaR engine: ${tailProvMeta.label}${tail5.method_name ? ` (${tail5.method_name})` : ""}`}
          >
            <span className="rx-kpi-label">VaR (5d &middot; 5%)</span>
            <strong className="rx-kpi-value is-neg">
              {formatPercentValue(tail5.var_5pct_pct)}
            </strong>
            <span className="rx-kpi-sub">Value at Risk</span>
          </div>

          <div
            className="rx-kpi-cell"
            title={`Overall risk level: ${riskMeta.label}`}
          >
            <span className="rx-kpi-label">CVaR (5d &middot; 5%)</span>
            <strong className="rx-kpi-value is-neg">
              {formatPercentValue(tail5.cvar_5pct_pct)}
            </strong>
            <span className="rx-kpi-sub">Expected Shortfall</span>
          </div>
        </div>

        <p className="rx-kpi-footnote">
          <span>
            Volatility: {activeVolProvMeta.label}
          </span>
          <span className="rx-meta-sep">&middot;</span>
          <span>
            VaR/CVaR: {tailProvMeta.label}
          </span>
        </p>
      </section>

      {/* C + D + E. Main Visual Centrepiece: 90-Day Scenario Stress Analysis, Conflict Analysis & Limitations */}
      <ScenarioStressChart90D
        riskData={data}
        onRunCrossAgentCheck={onRunCrossAgentCheck}
        crossAgentLoading={crossAgentLoading}
        crossAgentError={crossAgentError}
      />

      {/* F. Advanced Risk Analysis — Clean Collapsible Accordions */}
      <section className="rx-advanced" aria-label="Advanced risk analysis">
        <div className="rx-section-title-row">
          <h2>Advanced Risk Analysis</h2>
          <span className="rx-section-sub">Detailed breakdowns, historical charts, stress tests, and model provenance</span>
        </div>

        <div className="rx-accordion-list">
          {/* 1. Volatility Analysis */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Volatility Analysis</span>
              <span className="rx-acc-preview">
                <span className="rx-mono">{formatPercentValue(activeVolValue)}</span>
                <span className="rx-acc-sep">&middot;</span>
                <span>{selectedHorizonIs1w ? "5d Forecast" : "21d Forecast"}</span>
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <div className="rx-prov-strip">
                <ProvenanceTag
                  estimationType={activeVolProv.type}
                  mlEligible={activeVolProv.ml}
                  shaVerified={activeVolProv.sha}
                />
                <span>{mlVol21.method_name || "Unavailable"}</span>
                {mlVol21.fallback_reason && (
                  <span className="rx-fallback-inline">{mlVol21.fallback_reason}</span>
                )}
              </div>
              <dl className="rx-kv-grid">
                <div><dt>5d Forecast (Deterministic)</dt><dd>{formatPercentValue(vol5.forecast_vol_ann_pct)}</dd></div>
                <div><dt>21d Forecast ({mlVol21.ml_eligible ? "ML Ensemble" : "Fallback"})</dt><dd>{formatPercentValue(mlVol21.forecast_vol_ann_pct)}</dd></div>
                <div><dt>20d / 60d Realised Vol</dt><dd>{formatPercentValue(hist.rv_20d_ann_pct)} / {formatPercentValue(hist.rv_60d_ann_pct)}</dd></div>
                <div><dt>252d Realised / 30d EWMA</dt><dd>{formatPercentValue(hist.rv_252d_ann_pct)} / {formatPercentValue(hist.ewma_30_ann_pct)}</dd></div>
                <div><dt>Vol Shock Ratio (20d/60d)</dt><dd>{formatScalarValue(hist.vol_ratio_20_60, 2, "x")}</dd></div>
                <div><dt>Downside Semivol (20d)</dt><dd>{formatPercentValue(hist.downside_semivol_20d_ann_pct)}</dd></div>
                <div><dt>Benchmark VIX ({hist.vix_symbol || "N/A"})</dt><dd>{formatScalarValue(hist.vix_level, 2)}</dd></div>
                <div><dt>Variance Risk Premium (20d)</dt><dd>{formatPercentValue(hist.vrp_20d_pct, 2, true)}</dd></div>
              </dl>
            </div>
          </details>

          {/* 2. Historical Drawdown */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Historical Drawdown &amp; Exposure</span>
              <span className="rx-acc-preview">
                <span className="rx-mono accent-red">{formatPercentValue(hist.drawdown_52w_pct)}</span>
                <span className="rx-acc-sep">&middot;</span>
                <span>52w Current</span>
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <dl className="rx-kv-grid">
                <div><dt>Current 52w Drawdown</dt><dd className="accent-red">{formatPercentValue(hist.drawdown_52w_pct)}</dd></div>
                <div><dt>Historical Max Drawdown</dt><dd className="accent-red">{formatPercentValue(hist.hist_max_drawdown_to_date_pct)}</dd></div>
                <div><dt>21d Empirical Median DD</dt><dd>{formatPercentValue(dd21.historical_median_drawdown_pct)}</dd></div>
                <div><dt>21d 10th / 5th Pct DD</dt><dd>{formatPercentValue(dd21.historical_p10_drawdown_pct)} / {formatPercentValue(dd21.historical_p05_drawdown_pct)}</dd></div>
                <div><dt>Worst 21d Drawdown (1Y)</dt><dd>{formatPercentValue(dd21.worst_observed_21d_drawdown_pct)}</dd></div>
                <div><dt>Underwater Days (52w)</dt><dd>{formatScalarValue(hist.underwater_days_52w, 0, " sessions")}</dd></div>
                <div><dt>Max Recovery Duration</dt><dd>{formatScalarValue(hist.max_recovery_duration_days, 0, " sessions")}</dd></div>
                <div><dt>Market Beta (60d / 252d)</dt><dd>{formatScalarValue(hist.beta_mkt_60d, 2)} / {formatScalarValue(hist.beta_mkt_252d, 2)}</dd></div>
                <div><dt>Downside Beta (252d)</dt><dd>{formatScalarValue(hist.downside_beta_252d, 2)}</dd></div>
                <div><dt>Sector Beta ({hist.sector_index_symbol || "N/A"})</dt><dd>{formatScalarValue(hist.sector_beta_60d, 2)}</dd></div>
                <div><dt>Amihud Illiquidity (20d)</dt><dd>{formatScalarValue(hist.amihud_illiq_20d, 5)}</dd></div>
              </dl>
            </div>
          </details>

          {/* 3. VaR / CVaR Details */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">VaR &amp; CVaR Details</span>
              <span className="rx-acc-preview">
                <span className="rx-mono accent-red">
                  {formatPercentValue(tail5.var_5pct_pct)} / {formatPercentValue(tail5.cvar_5pct_pct)}
                </span>
                <span className="rx-acc-sep">&middot;</span>
                <span>5d &middot; 5%</span>
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <div className="rx-prov-strip">
                <ProvenanceTag
                  estimationType={tail5.estimation_type}
                  mlEligible={tail5.ml_eligible}
                  shaVerified={tail5.artifact_sha256_verified}
                />
                <span>{tail5.method_name || "Unavailable"}</span>
                {tail5.fallback_reason && (
                  <span className="rx-fallback-inline">{tail5.fallback_reason}</span>
                )}
              </div>
              <dl className="rx-kv-grid">
                <div><dt>5d 5% VaR / CVaR</dt><dd className="accent-red">{formatPercentValue(tail5.var_5pct_pct)} / {formatPercentValue(tail5.cvar_5pct_pct)}</dd></div>
                <div><dt>5d 10% VaR / CVaR (Det.)</dt><dd>{formatPercentValue(tailDet.h5_10pct?.var_pct)} / {formatPercentValue(tailDet.h5_10pct?.cvar_pct)}</dd></div>
                <div><dt>21d 5% VaR / CVaR (Det.)</dt><dd>{formatPercentValue(tailDet.h21_5pct?.var_pct)} / {formatPercentValue(tailDet.h21_5pct?.cvar_pct)}</dd></div>
                <div><dt>21d 10% VaR / CVaR (Det.)</dt><dd>{formatPercentValue(tailDet.h21_10pct?.var_pct)} / {formatPercentValue(tailDet.h21_10pct?.cvar_pct)}</dd></div>
                <div><dt>5d 5% HistSim VaR / CVaR</dt><dd>{formatPercentValue(tailDet.h5_5pct?.historical_sim_var_pct)} / {formatPercentValue(tailDet.h5_5pct?.historical_sim_cvar_pct)}</dd></div>
                <div><dt>21d 5% HistSim VaR / CVaR</dt><dd>{formatPercentValue(tailDet.h21_5pct?.historical_sim_var_pct)} / {formatPercentValue(tailDet.h21_5pct?.historical_sim_cvar_pct)}</dd></div>
                <div><dt>Latest Adjusted Close</dt><dd>{formatScalarValue(hist.latest_close, 2, meta.currency ? ` ${meta.currency}` : "")}</dd></div>
              </dl>
            </div>
          </details>

          {/* 4. Downside Probabilities */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Downside Probabilities</span>
              <span className="rx-acc-preview">
                <span>ML Unavailable</span>
                <span className="rx-acc-sep">&middot;</span>
                <span>Empirical Frequencies Shown</span>
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <p className="rx-muted-note">
                Forward ML downside probabilities are <strong>Unavailable</strong> ({dp.reason || "NO USEFUL ML CHAMPION in Task 15.3"}). Missing probabilities are never fabricated or shown as 0%.
              </p>
              <dl className="rx-kv-grid">
                <div><dt>ML P(5d Loss &ge; 5%)</dt><dd className="rx-unavail">Unavailable</dd></div>
                <div><dt>ML P(21d Max DD &ge; 10%)</dt><dd className="rx-unavail">Unavailable</dd></div>
                <div><dt>Observed Past 5d Loss &ge; 5%</dt><dd>{formatPercentValue(empFreq.empirical_5d_loss_ge_5pct_freq_pct)}</dd></div>
                <div><dt>Observed Past 21d Loss &ge; 5%</dt><dd>{formatPercentValue(empFreq.empirical_21d_loss_ge_5pct_freq_pct)}</dd></div>
                <div><dt>Observed Past 21d Loss &ge; 10%</dt><dd>{formatPercentValue(empFreq.empirical_21d_loss_ge_10pct_freq_pct)}</dd></div>
                <div><dt>Observed Past 21d DD &ge; 10%</dt><dd>{formatPercentValue(empFreq.empirical_21d_dd_ge_10pct_freq_pct)}</dd></div>
              </dl>
            </div>
          </details>

          {/* 5. Historical Risk Visualisations (4 Existing Charts) */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Historical Risk Visualisations</span>
              <span className="rx-acc-preview">4 Charts</span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <div className="rx-charts-grid">
                <VolatilityComparisonChart riskData={data} />
                <DrawdownComparisonChart riskData={data} />
                <TailRiskComparisonChart riskData={data} />
                <HistoricalRiskIndicatorsPanel riskData={data} />
              </div>
            </div>
          </details>

          {/* 6. Stress Scenarios */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Stress Scenarios</span>
              <span className="rx-acc-preview">
                {scenarios.length} Scenario{scenarios.length === 1 ? "" : "s"}
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <p className="rx-muted-note">
                Sharpe and Sortino ratios are not returned by <code>POST /api/risk/analyze</code> (Unavailable). Deterministic downside shocks below come directly from the API:
              </p>
              {scenarios.length > 0 ? (
                <div className="rx-scenario-list">
                  {scenarios.map((sc) => (
                    <div key={sc.scenario_id} className="rx-scenario-row">
                      <div>
                        <strong>{sc.title}</strong>
                        <p>{sc.basis}</p>
                      </div>
                      <span className="rx-mono accent-red rx-scenario-impact">
                        {formatPercentValue(sc.estimated_impact_pct)}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <p className="rx-muted-note">No downside scenarios available for the current window.</p>
              )}
            </div>
          </details>

          {/* 7. Devil's Advocate Evidence (Preserves Rule-Level Contradiction Details) */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Devil&apos;s Advocate Evidence</span>
              <span className="rx-acc-preview">
                <span className={`rx-status-pill ${daMeta.tone}`}>{daMeta.label}</span>
                <span className="rx-acc-sep">&middot;</span>
                <span>{da.challenge_count ?? 0} Triggered</span>
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              <div className="rx-da-meta-line">
                <span>Completeness: <strong>{da.data_completeness_status || "UNAVAILABLE"}</strong></span>
                <span>Challenges: <strong>{da.challenge_count ?? 0}</strong> ({da.high_severity_count ?? 0} High, {da.medium_severity_count ?? 0} Medium)</span>
                <span>Evaluated: <strong>{formatUtcTimestamp(da.evaluated_at_utc || meta.analysis_timestamp)}</strong></span>
              </div>

              {notices.length > 0 && (
                <div className="rx-notice-inline" role="status">
                  <strong>Incomplete-Data Notices:</strong>
                  <ul>
                    {notices.map((msg, i) => (
                      <li key={i}>{msg}</li>
                    ))}
                  </ul>
                </div>
              )}

              {challenges.length > 0 ? (
                <div className="rx-challenge-list">
                  {challenges.map((ch) => {
                    const sev = getChallengeSeverityMeta(ch.severity);
                    return (
                      <article key={ch.rule_id} className="rx-challenge-item">
                        <div className="rx-challenge-top">
                          <span className="rx-rule-code">{ch.rule_id}</span>
                          <div className="rx-challenge-tags">
                            <span className="rx-agent-chip">Affected: {ch.affected_agent || "unknown"}</span>
                            <span className={`rx-status-pill ${sev.tone}`}>{sev.label}</span>
                          </div>
                        </div>
                        <p><strong>Optimistic Signal:</strong> {ch.optimistic_claim}</p>
                        <p><strong className="accent-red">Risk Evidence:</strong> {ch.risk_counter_evidence}</p>
                        <p className="rx-ch-explain">{ch.explanation}</p>
                        <div className="rx-ch-foot">
                          <span>Agents: {(ch.conflicting_agents || []).join(", ")}</span>
                          <span>{ch.timestamp_utc || meta.latest_bar_date || "Unavailable"}</span>
                        </div>
                      </article>
                    );
                  })}
                </div>
              ) : (
                <p className="rx-muted-note">
                  {da.data_completeness_status === "NO_UPSTREAM_AGENTS"
                    ? "Standalone risk evaluation complete. Upstream agent outputs were not supplied, so a no-conflict status cannot be asserted. Click \"Run Cross-Agent Check\" above to test live Fundamental, Technical, and News outputs against these risk metrics."
                    : conflictSummary.isNoConflictAllowed
                    ? "No evidence-supported contradictions were triggered across all required upstream agent outputs."
                    : "No contradictions were triggered among the available inputs, but required upstream agent data is incomplete. A conflict-free status cannot be confirmed until missing inputs are supplied."}
                </p>
              )}
            </div>
          </details>

          {/* 8. Model Provenance & Assumptions */}
          <details className="rx-acc">
            <summary className="rx-acc-summary">
              <span className="rx-acc-title">Model Provenance &amp; Assumptions</span>
              <span className="rx-acc-preview">
                {factors.length} Risk Factor{factors.length === 1 ? "" : "s"}
                <span className="rx-acc-sep">&middot;</span>
                {Object.keys(artifacts).length} Promoted Artifact{Object.keys(artifacts).length === 1 ? "" : "s"}
              </span>
              <span className="rx-acc-chevron" aria-hidden="true">&#9662;</span>
            </summary>
            <div className="rx-acc-body">
              {factors.length > 0 && (
                <div className="rx-subblock">
                  <h4>Active Risk Factors</h4>
                  <div className="rx-factors-list">
                    {factors.map((f, idx) => (
                      <div key={`${f.factor}-${idx}`} className="rx-factor-row">
                        <span className={`rx-status-pill ${getChallengeSeverityMeta(f.severity).tone}`}>
                          {f.severity}
                        </span>
                        <div>
                          <strong>{f.factor}</strong>
                          <p>{f.evidence}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {Object.keys(artifacts).length > 0 && (
                <div className="rx-subblock">
                  <h4>Promoted Task 15.3 Artifacts</h4>
                  {Object.entries(artifacts).map(([k, art]) => (
                    <div key={k} className="rx-art-line">
                      <strong>{art.artifact_name}</strong> ({art.method_id}, cutoff {art.training_cutoff}) &mdash; SHA256:{" "}
                      <code>{art.actual_sha256 || art.expected_sha256}</code>{" "}
                      [{art.sha256_verified ? "Verified" : "Unverified"}]
                    </div>
                  ))}
                </div>
              )}

              {unavailableOutputs.length > 0 && (
                <div className="rx-subblock">
                  <h4>Unavailable / Fallback Outputs</h4>
                  <ul className="rx-clean-list">
                    {unavailableOutputs.map((u, idx) => (
                      <li key={idx}>
                        <strong>{u.output}</strong> ({u.status}): {u.reason}
                      </li>
                    ))}
                  </ul>
                </div>
              )}

              {limitations.length > 0 && (
                <div className="rx-subblock">
                  <h4>Methodological Limitations</h4>
                  <ul className="rx-clean-list">
                    {limitations.map((lim, idx) => (
                      <li key={idx}>{lim}</li>
                    ))}
                  </ul>
                </div>
              )}

              {data.disclaimer && <p className="rx-disclaimer-line">{data.disclaimer}</p>}
            </div>
          </details>
        </div>
      </section>
    </div>
  );
}
