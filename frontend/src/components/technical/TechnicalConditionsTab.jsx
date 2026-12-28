import { formatDecimalAsPct, formatNum } from "./formatters";

function getTrendBadgeClass(classification) {
  switch (classification) {
    case "UPWARD":
      return "ta-trend-badge upward";
    case "DOWNWARD":
      return "ta-trend-badge downward";
    case "MIXED":
      return "ta-trend-badge mixed";
    default:
      return "ta-trend-badge insufficient";
  }
}

function getConditionStateClass(cond) {
  if (!cond?.data_available) return "ta-cond-badge unavailable";
  const st = (cond.state || "").toUpperCase();
  if (
    st.includes("ABOVE") ||
    st.includes("GOLDEN") ||
    st.includes("BULLISH") ||
    st.includes("POSITIVE") ||
    st.includes("OVERSOLD") ||
    st.includes("LOW_VS")
  ) {
    return "ta-cond-badge positive";
  }
  if (
    st.includes("BELOW") ||
    st.includes("DEATH") ||
    st.includes("BEARISH") ||
    st.includes("NEGATIVE") ||
    st.includes("OVERBOUGHT") ||
    st.includes("ELEVATED_VS")
  ) {
    return "ta-cond-badge negative";
  }
  return "ta-cond-badge neutral";
}

/**
 * Displays backend deterministic Trend Classification, Volatility Summary,
 * and Predefined Technical Conditions (`REQ-01`, `REQ-06`, `REQ-08`).
 * Performs zero frontend recalculation.
 */
export default function TechnicalConditionsTab({ analysis }) {
  if (!analysis) {
    return (
      <div className="ta-empty-card">
        <h3>Select a Stock First</h3>
        <p>
          Search and analyze a stock in the <strong>Technical Overview</strong> tab to inspect its
          historical trend classification, volatility regime, and predefined technical conditions.
        </p>
      </div>
    );
  }

  const trend = analysis.trend_analysis;
  const vol = analysis.volatility_summary;
  const conditions = Array.isArray(analysis.technical_conditions) ? analysis.technical_conditions : [];
  const meta = analysis.metadata || {};

  return (
    <div className="ta-conditions-layout">
      {/* Historical Disclaimer Strip */}
      <div className="ta-disclaimer-banner">
        <strong>Historical Measurement Only:</strong> All trend classifications, volatility
        regimes, and predefined technical conditions below are computed deterministically by the
        backend from historical market bars through <strong>{meta.latest_bar_date || "latest session"}</strong>.
        They describe observed market structure and are <strong>not</strong> future price
        predictions or buy/sell recommendations.
      </div>

      {/* 1. Trend Classification Panel */}
      {trend && (
        <section className="ta-section-card">
          <div className="ta-section-head">
            <div>
              <span className="ta-eyebrow">HISTORICAL TREND INTERPRETATION</span>
              <h3>
                {meta.company_name || meta.symbol} ({meta.symbol})
              </h3>
            </div>
            <span className={getTrendBadgeClass(trend.classification)}>
              {trend.classification}
            </span>
          </div>

          <p className="ta-explanation-text">{trend.explanation}</p>

          <div className="ta-three-col-grid">
            <div className="ta-subbox">
              <h4>Supporting Signals ({trend.supporting_signals?.length || 0})</h4>
              {trend.supporting_signals?.length ? (
                <ul>
                  {trend.supporting_signals.map((sig, i) => (
                    <li key={i}>{sig}</li>
                  ))}
                </ul>
              ) : (
                <p className="ta-muted">None recorded for current alignment.</p>
              )}
            </div>

            <div className="ta-subbox">
              <h4>Conflicting / Neutral Signals ({trend.conflicting_signals?.length || 0})</h4>
              {trend.conflicting_signals?.length ? (
                <ul>
                  {trend.conflicting_signals.map((sig, i) => (
                    <li key={i}>{sig}</li>
                  ))}
                </ul>
              ) : (
                <p className="ta-muted">No conflicting indicator signals observed.</p>
              )}
            </div>

            <div className="ta-subbox">
              <h4>Evaluated Groups &amp; Warm-Up</h4>
              <div className="ta-rule-pills">
                {Object.entries(trend.rules_evaluated || {}).map(([rule, val]) => (
                  <div key={rule} className="ta-rule-row">
                    <span>{rule}</span>
                    <strong>{val}</strong>
                  </div>
                ))}
              </div>
              {trend.contributing_indicators?.length > 0 && (
                <p className="ta-muted ta-top-gap">
                  <strong>Contributing:</strong> {trend.contributing_indicators.join(", ")}
                </p>
              )}
              {trend.unavailable_indicators?.length > 0 && (
                <p className="ta-warn-text ta-top-gap">
                  <strong>Unavailable:</strong> {trend.unavailable_indicators.join(", ")}
                </p>
              )}
            </div>
          </div>
        </section>
      )}

      {/* 2. Volatility Summary Panel */}
      {vol && (
        <section className="ta-section-card">
          <div className="ta-section-head">
            <div>
              <span className="ta-eyebrow">HISTORICAL VOLATILITY &amp; DISPERSION</span>
              <h3>Volatility Regime Analysis</h3>
            </div>
            <span className="ta-regime-badge">{vol.volatility_regime}</span>
          </div>

          <p className="ta-explanation-text">{vol.explanation}</p>

          <div className="ta-metrics-mini-grid">
            <div className="ta-metric-mini">
              <span>20D Daily Vol</span>
              <strong>{formatDecimalAsPct(vol.volatility_20)}</strong>
            </div>
            <div className="ta-metric-mini">
              <span>20D Annualised</span>
              <strong>{formatDecimalAsPct(vol.volatility_20_annualized)}</strong>
            </div>
            <div className="ta-metric-mini">
              <span>60D Daily Vol</span>
              <strong>{formatDecimalAsPct(vol.volatility_60)}</strong>
            </div>
            <div className="ta-metric-mini">
              <span>60D Annualised</span>
              <strong>{formatDecimalAsPct(vol.volatility_60_annualized)}</strong>
            </div>
            <div className="ta-metric-mini">
              <span>20D / 60D Ratio</span>
              <strong>{vol.volatility_ratio_20_to_60 !== null && vol.volatility_ratio_20_to_60 !== undefined ? `${formatNum(vol.volatility_ratio_20_to_60)}x` : "—"}</strong>
            </div>
            <div className="ta-metric-mini">
              <span>ATR (14) %</span>
              <strong>{formatDecimalAsPct(vol.atr_pct_14)}</strong>
            </div>
          </div>

          <p className="ta-muted ta-top-gap">
            <strong>Convention:</strong> {vol.return_definition} · {vol.annualization_convention}.{" "}
            {vol.regime_rule}
          </p>
        </section>
      )}

      {/* 3. Predefined Technical Conditions Cards */}
      <section className="ta-section-card">
        <div className="ta-section-head">
          <div>
            <span className="ta-eyebrow">RULE-BASED DETECTION ({conditions.length} RULES)</span>
            <h3>Predefined Technical Conditions</h3>
          </div>
          <span className="ta-muted">
            Detected / Triggered: {conditions.filter((c) => c.detected).length} of {conditions.length}
          </span>
        </div>

        <div className="ta-conditions-grid">
          {conditions.map((cond) => (
            <article key={cond.condition_id} className="ta-condition-card">
              <div className="ta-condition-top">
                <div>
                  <span className="ta-rel-tag">{cond.relationship_type}</span>
                  <h4>{cond.condition_name}</h4>
                </div>
                <span className={getConditionStateClass(cond)}>{cond.state}</span>
              </div>

              <p className="ta-cond-explanation">{cond.explanation}</p>

              <div className="ta-cond-meta">
                <span>
                  <strong>Detected Event/State:</strong> {cond.detected ? "Yes" : "No"}
                </span>
                <span>
                  <strong>Bars:</strong> {cond.observed_bars} / {cond.required_bars} req
                </span>
              </div>

              {cond.relevant_values && Object.keys(cond.relevant_values).length > 0 && (
                <div className="ta-cond-values">
                  {Object.entries(cond.relevant_values).map(([k, v]) => (
                    <span key={k} className="ta-kv-chip">
                      {k}: <strong>{typeof v === "number" ? Number(v).toFixed(4).replace(/\.?0+$/, "") : String(v ?? "—")}</strong>
                    </span>
                  ))}
                </div>
              )}
            </article>
          ))}
        </div>
      </section>
    </div>
  );
}
