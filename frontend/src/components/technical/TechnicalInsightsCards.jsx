import { useState } from "react";
import { downloadForecastMarkdownReport } from "../../utils/exportForecastReport";
import { deriveTechnicalInsightCards } from "../../utils/technicalInsights";
import ForecastDisclaimer from "./ForecastDisclaimer";
import {
  formatDecimalAsPct,
  formatNum,
  formatPrice,
  formatSignedPct,
  getCurrencySymbol,
} from "./formatters";

/**
 * Plain-English Technical Insights Grid + Collapsible "View Technical Details"
 * (strictly backend-computed indicators and conditions, zero JS math, zero sub-chart clutter).
 */
export default function TechnicalInsightsCards({
  analysis,
  forecast = null,
  horizon = "1w",
}) {
  const [detailsOpen, setDetailsOpen] = useState(false);

  if (!analysis) return null;

  const meta = analysis.metadata || {};
  const market = meta.market || "NSE";
  const curr = getCurrencySymbol(market);
  const ind = analysis.indicators || {};
  const conditions = Array.isArray(analysis.technical_conditions)
    ? analysis.technical_conditions
    : [];

  const insightCards = deriveTechnicalInsightCards(analysis);

  const fmtOptPrice = (v) =>
    v !== null && v !== undefined && !Number.isNaN(Number(v))
      ? `${curr}${formatPrice(v, market)}`
      : "Unavailable";

  const forecastMatchesStock =
    !meta.symbol ||
    !forecast?.metadata?.symbol ||
    forecast.metadata.symbol.toUpperCase() === meta.symbol.toUpperCase();

  const hasApprovedForecast =
    forecastMatchesStock &&
    Boolean(forecast) &&
    forecast.forecast_status === "AVAILABLE";
  const isTrainedMl =
    hasApprovedForecast && forecast.method?.model_kind === "trained_ml";
  const horizonText = horizon === "1m" ? "1 Month (21 sessions)" : "1 Week (5 sessions)";

  return (
    <div className="ta-insights-wrap">
      {/* 5 Simple Plain-English Insights */}
      <section aria-label="Plain-English Technical Insights">
        <div className="ta-section-head">
          <div>
            <span className="ta-eyebrow">PLAIN-ENGLISH SUMMARY · HISTORICAL INDICATORS</span>
            <h3>Technical Insights</h3>
          </div>
          <span className="ta-muted">
            Based on verified market sessions through {meta.latest_bar_date || "latest"}
          </span>
        </div>

        <div className="ta-insights-grid">
          {insightCards.map((card) => (
            <article key={card.label} className={`ta-insight-card ${card.tone}`}>
              <div className="ta-insight-head-row">
                <span className="ta-insight-label">{card.label}</span>
                <span className={`ta-insight-status ${card.tone}`}>{card.status}</span>
              </div>
              <h4>{card.headline}</h4>
              {card.valuesLine && <div className="ta-insight-values">{card.valuesLine}</div>}
              <p>{card.detail}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Forecast Details Card */}
      <section className="ta-section-card" aria-label="Forecast Estimate Details">
        <div className="ta-section-head">
          <div>
            <span className="ta-eyebrow">FORECAST DETAILS · {horizonText.toUpperCase()}</span>
            <h3>Price Projection Status</h3>
          </div>
          {hasApprovedForecast ? (
            <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
              <span className={`ta-model-pill ${isTrainedMl ? "ml" : "fallback"}`}>
                {isTrainedMl ? "TRAINED ML" : "STATISTICAL FALLBACK"}
              </span>
              <button
                type="button"
                className="ta-btn-ghost"
                onClick={() =>
                  downloadForecastMarkdownReport({
                    symbol: meta.symbol,
                    companyName: meta.company_name,
                    market,
                    forecast,
                  })
                }
              >
                Export Forecast (.md)
              </button>
            </div>
          ) : (
            <span className="ta-rel-tag">VALIDATION PENDING</span>
          )}
        </div>

        {hasApprovedForecast ? (
          <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
            <ForecastDisclaimer />
            {!isTrainedMl && forecast.method?.fallback_reason && (
              <div className="ta-alert-banner warning">
                <strong>Statistical Fallback Reason:</strong> {forecast.method.fallback_reason}
              </div>
            )}
            <div className="ta-metrics-mini-grid">
              <div className="ta-metric-mini">
                <span>Model Name &amp; Version</span>
                <strong>
                  {forecast.method?.method_name || "Shrunk Log-Return Drift"} (
                  {forecast.method?.model_version || "m1-phase-e-v1.0"})
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Model Classification</span>
                <strong>
                  {isTrainedMl
                    ? "Trained ML Model (trained_ml)"
                    : `Statistical Fallback (${forecast.method?.ml_gate_outcome || "No Validated ML Champion"})`}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Prediction Method</span>
                <strong className="ta-code-inline">
                  {forecast.method?.prediction_method || "—"}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Training / Live Data Cutoff</span>
                <strong>
                  Dev ≤ {forecast.method?.training_data_cutoff || "2022-06-24"} · Bar:{" "}
                  {forecast.metadata?.historical_data_cutoff || meta.latest_bar_date || "—"}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Forecast Horizon &amp; Intervals</span>
                <strong>
                  {horizonText} ·{" "}
                  {(forecast.method?.prediction_intervals || ["80%", "95%"]).join(" & ")}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Cutoff Close</span>
                <strong>
                  {curr}
                  {formatPrice(forecast.summary_projection?.cutoff_close, market)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Horizon Estimate</span>
                <strong>
                  {curr}
                  {formatPrice(forecast.summary_projection?.horizon_end_estimate, market)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Expected Change</span>
                <strong>{formatSignedPct(forecast.summary_projection?.expected_pct_change)}</strong>
              </div>
              <div className="ta-metric-mini">
                <span>95% Range Bounds</span>
                <strong>
                  {forecast.summary_projection?.interval_95_pct_range
                    ? `${formatSignedPct(forecast.summary_projection.interval_95_pct_range[0])} to ${formatSignedPct(forecast.summary_projection.interval_95_pct_range[1])}`
                    : "—"}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>MAE / RMSE (In-Window)</span>
                <strong>
                  {formatNum(forecast.evaluation?.mae, 2)} / {formatNum(forecast.evaluation?.rmse, 2)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>MASE vs Naive &amp; Dir. Acc</span>
                <strong>
                  {formatNum(forecast.evaluation?.mase, 4)}
                  {forecast.evaluation?.directional_accuracy != null
                    ? ` (${forecast.evaluation.directional_accuracy}%)`
                    : ""}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Empirical Coverage (80% / 95%)</span>
                <strong>
                  {forecast.evaluation?.coverage_80_pct ?? "—"}% /{" "}
                  {forecast.evaluation?.coverage_95_pct ?? "—"}%
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Validation Samples</span>
                <strong>{forecast.evaluation?.validation_sample_count ?? 0} origins</strong>
              </div>
            </div>
            {forecast.method?.method_explanation && (
              <p className="ta-muted" style={{ margin: 0 }}>
                <strong>Methodology:</strong> {forecast.method.method_explanation}
              </p>
            )}
          </div>
        ) : (
          <p className="ta-muted" style={{ margin: 0 }}>
            Live forecasts for <strong>{horizonText}</strong> are not active yet because
            chronological walk-forward validation and baseline gate review (`MAE`, `RMSE`, `MASE`,
            and `80%`/`95%` interval coverage) have not been promoted to production.
          </p>
        )}
      </section>

      {/* Collapsible View Technical Details Section (Closed by Default) */}
      <section className="ta-section-card">
        <button
          type="button"
          className="ta-details-toggle"
          aria-expanded={detailsOpen}
          onClick={() => setDetailsOpen((prev) => !prev)}
        >
          <div>
            <span className="ta-eyebrow">UNDERLYING METRICS &amp; RULE STATES</span>
            <strong>View Technical Details</strong>
          </div>
          <span className="ta-pill-btn">{detailsOpen ? "Hide Details ▲" : "Show Details ▼"}</span>
        </button>

        {detailsOpen && (
          <div className="ta-details-body">
            <div className="ta-metrics-mini-grid">
              <div className="ta-metric-mini">
                <span>SMA 20 / 50 / 200</span>
                <strong>
                  {fmtOptPrice(ind.sma_20)} · {fmtOptPrice(ind.sma_50)} · {fmtOptPrice(ind.sma_200)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>EMA 12 / 26 / 50</span>
                <strong>
                  {fmtOptPrice(ind.ema_12)} · {fmtOptPrice(ind.ema_26)} · {fmtOptPrice(ind.ema_50)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>RSI (14)</span>
                <strong>{formatNum(ind.rsi_14, 2)}</strong>
              </div>
              <div className="ta-metric-mini">
                <span>MACD (Line / Signal / Hist)</span>
                <strong>
                  {formatNum(ind.macd, 3)} / {formatNum(ind.macd_signal, 3)} /{" "}
                  {formatNum(ind.macd_histogram, 3)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Bollinger Bands (20, 2σ)</span>
                <strong>
                  {fmtOptPrice(ind.bollinger_lower)} – {fmtOptPrice(ind.bollinger_upper)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>ATR (14) &amp; ATR %</span>
                <strong>
                  {fmtOptPrice(ind.atr_14)} ({formatDecimalAsPct(ind.atr_pct_14)})
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Volatility 20D (Daily / Ann.)</span>
                <strong>
                  {formatDecimalAsPct(ind.volatility_20)} /{" "}
                  {formatDecimalAsPct(ind.volatility_20_annualized)}
                </strong>
              </div>
              <div className="ta-metric-mini">
                <span>Volatility 60D (Daily / Ann.)</span>
                <strong>
                  {formatDecimalAsPct(ind.volatility_60)} /{" "}
                  {formatDecimalAsPct(ind.volatility_60_annualized)}
                </strong>
              </div>
            </div>

            <div className="ta-cond-compact-list">
              {conditions.map((cond) => (
                <div key={cond.condition_id} className="ta-cond-compact-row">
                  <div>
                    <strong>{cond.condition_name}</strong>
                    <span className="ta-rel-tag" style={{ marginLeft: 8 }}>
                      {cond.state}
                    </span>
                    <p className="ta-muted" style={{ margin: "4px 0 0 0" }}>
                      {cond.explanation}
                    </p>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </section>
    </div>
  );
}
