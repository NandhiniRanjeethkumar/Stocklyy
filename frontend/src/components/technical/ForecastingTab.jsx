/**
 * ForecastingTab.jsx
 * ==================
 * Phase D transparent placeholder for future statistical forecasting (`Phase E/F`).
 * Strictly prohibits mock predictions, invented accuracy numbers, or old ML artifacts.
 */
export default function ForecastingTab({ selectedSymbol }) {
  return (
    <section className="ta-section-card ta-forecast-placeholder">
      <div className="ta-section-head">
        <div>
          <span className="ta-eyebrow">UPDATE 2 · PHASE E/F PIPELINE</span>
          <h3>Stock-Price Forecasting (Pending Validation)</h3>
        </div>
        <span className="ta-cond-badge unavailable">PENDING WALK-FORWARD VALIDATION</span>
      </div>

      <div className="ta-disclaimer-banner">
        <strong>Status Notice:</strong> Future stock-price forecasting has{" "}
        <strong>not yet been approved for production</strong>. No forecast numbers, predicted
        return percentages, confidence bounds, or legacy ML artifacts are displayed here.
      </div>

      <div className="ta-three-col-grid">
        <div className="ta-subbox">
          <h4>Why Forecasting Is Gated</h4>
          <p className="ta-explanation-text">
            Previous multi-stock ML classification experiments did not pass pre-registered walk-forward
            merit gates. Candidate statistical approaches (Naive Persistence, Shrunk Log-Return Drift
            with Volatility Fans, and Damped Holt Exponential Smoothing) must first complete
            chronological, leak-free historical validation.
          </p>
        </div>

        <div className="ta-subbox">
          <h4>Planned Validation Criteria (Phase E)</h4>
          <ul>
            <li>Independent evaluation of 1-week (5 trading sessions) and 1-month (21 sessions) horizons</li>
            <li>Scale-free MAE, RMSE, MASE vs Naive Persistence benchmark</li>
            <li>Empirical 80% / 95% prediction interval coverage across volatility regimes</li>
            <li>Strict isolation from permanently closed historical TEST datasets</li>
          </ul>
        </div>

        <div className="ta-subbox">
          <h4>Mandatory Forecast Disclaimer Policy</h4>
          <p className="ta-explanation-text">
            Once validated and approved in Phases F–G
            {selectedSymbol ? ` for symbols such as ${selectedSymbol}` : ""}, every forecast chart,
            metrics card, and exported report will carry the mandatory non-dismissible estimate
            disclaimer.
          </p>
        </div>
      </div>
    </section>
  );
}
