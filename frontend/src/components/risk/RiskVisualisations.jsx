import React from "react";
import {
  buildDrawdownChartSeries,
  buildTailRiskComparisonSeries,
  buildVolatilityChartSeries,
  formatPercentValue,
  formatScalarValue,
  getEstimationProvenance,
  isFiniteNumber,
} from "../../utils/riskAnalysisHelpers";

function getBarColor(item) {
  if (item.kind === "trained_ml") return "#3B82F6";
  if (item.kind === "deterministic_fallback") return "#6B7280";
  if (item.key === "downside_20d") return "#EF4444";
  if (item.key === "vix") return "#9CA3AF";
  return "#60A5FA";
}

export function VolatilityComparisonChart({ riskData }) {
  const items = buildVolatilityChartSeries(riskData);
  const w = 660;
  const h = 230;
  const pad = { top: 24, right: 16, bottom: 48, left: 44 };
  const innerW = w - pad.left - pad.right;
  const innerH = h - pad.top - pad.bottom;

  if (!items.length) {
    return (
      <div className="ra-chart-card" aria-label="Volatility comparison chart">
        <div className="ra-chart-head">
          <h3>Volatility Term Structure &amp; Forecast</h3>
          <span className="ra-badge unavailable">Unavailable</span>
        </div>
        <p className="ta-muted">Volatility measurements are unavailable for this dataset.</p>
      </div>
    );
  }

  const maxVal = Math.max(50, ...items.map((d) => d.value)) * 1.12;
  const slotW = innerW / items.length;
  const barW = Math.min(40, slotW * 0.58);
  const yOf = (val) => pad.top + innerH - (val / maxVal) * innerH;

  return (
    <div className="ra-chart-card" aria-label="Volatility comparison chart">
      <div className="ra-chart-head">
        <div>
          <h3>Volatility Term Structure &amp; Forecast (% Ann.)</h3>
          <p className="ra-chart-sub">
            Compares trailing realised windows, EWMA, downside semivolatility, and 5d/21d projections.
          </p>
        </div>
        <div className="ra-legend-inline">
          <span><i style={{ background: "#3B82F6" }} /> Trained ML</span>
          <span><i style={{ background: "#60A5FA" }} /> Deterministic</span>
          <span><i style={{ background: "#6B7280" }} /> Fallback</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="ra-chart-svg" role="img" aria-label="Annualised volatility bar chart">
        {[15, 30, 45].filter((t) => t < maxVal).map((ref) => {
          const y = yOf(ref);
          return (
            <g key={ref}>
              <line
                x1={pad.left}
                x2={w - pad.right}
                y1={y}
                y2={y}
                stroke={ref >= 45 ? "rgba(239,68,68,0.35)" : "rgba(148,163,184,0.18)"}
                strokeDasharray="4 4"
              />
              <text x={pad.left - 6} y={y + 4} textAnchor="end" className="ra-axis-txt">
                {ref}%
              </text>
            </g>
          );
        })}

        <line x1={pad.left} x2={w - pad.right} y1={pad.top + innerH} y2={pad.top + innerH} stroke="#2a3f5f" />

        {items.map((item, idx) => {
          const xCenter = pad.left + idx * slotW + slotW / 2;
          const y = yOf(item.value);
          const barH = Math.max(2, pad.top + innerH - y);
          const fill = getBarColor(item);
          return (
            <g key={item.key}>
              <rect
                x={xCenter - barW / 2}
                y={y}
                width={barW}
                height={barH}
                rx="4"
                fill={fill}
                opacity="0.92"
              />
              <text x={xCenter} y={y - 6} textAnchor="middle" className="ra-val-txt">
                {item.value.toFixed(1)}%
              </text>
              <text x={xCenter} y={pad.top + innerH + 16} textAnchor="middle" className="ra-axis-txt">
                {item.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function DrawdownComparisonChart({ riskData }) {
  const items = buildDrawdownChartSeries(riskData);
  const hist = riskData?.historical_risk_metrics || {};
  const w = 660;
  const h = 230;
  const pad = { top: 28, right: 16, bottom: 38, left: 48 };
  const innerW = w - pad.left - pad.right;
  const innerH = h - pad.top - pad.bottom;

  if (!items.length) {
    return (
      <div className="ra-chart-card" aria-label="Drawdown comparison chart">
        <div className="ra-chart-head">
          <h3>Drawdown Depth &amp; Recovery Profile</h3>
          <span className="ra-badge unavailable">Unavailable</span>
        </div>
        <p className="ta-muted">Drawdown metrics are unavailable for this dataset.</p>
      </div>
    );
  }

  const minNeg = Math.min(-10, ...items.map((d) => d.value));
  const floorVal = minNeg * 1.15;
  const slotW = innerW / items.length;
  const barW = Math.min(44, slotW * 0.56);
  const yOf = (negPct) => pad.top + (Math.abs(negPct) / Math.abs(floorVal)) * innerH;

  return (
    <div className="ra-chart-card" aria-label="Drawdown comparison chart">
      <div className="ra-chart-head">
        <div>
          <h3>Drawdown Depth &amp; Historical 21d Tail (%)</h3>
          <p className="ra-chart-sub">
            Peak-to-trough declines measured from 0% peak baseline downward (negative percentages).
          </p>
        </div>
        <div className="ra-mini-pills">
          <span>Underwater (52w): <strong>{formatScalarValue(hist.underwater_days_52w, 0, "d")}</strong></span>
          <span>Max Recov: <strong>{formatScalarValue(hist.max_recovery_duration_days, 0, "d")}</strong></span>
          <span>Last Recov: <strong>{formatScalarValue(hist.last_completed_recovery_days, 0, "d")}</strong></span>
        </div>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="ra-chart-svg" role="img" aria-label="Drawdown severity bar chart">
        <line x1={pad.left} x2={w - pad.right} y1={pad.top} y2={pad.top} stroke="#3b5478" strokeWidth="1.2" />
        <text x={pad.left - 6} y={pad.top + 4} textAnchor="end" className="ra-axis-txt">0%</text>

        {[-10, -25, -50].filter((lvl) => lvl > floorVal).map((lvl) => {
          const y = yOf(lvl);
          return (
            <g key={lvl}>
              <line x1={pad.left} x2={w - pad.right} y1={y} y2={y} stroke="rgba(148,163,184,0.18)" strokeDasharray="4 4" />
              <text x={pad.left - 6} y={y + 4} textAnchor="end" className="ra-axis-txt">{lvl}%</text>
            </g>
          );
        })}

        {items.map((item, idx) => {
          const xCenter = pad.left + idx * slotW + slotW / 2;
          const barBottom = yOf(item.value);
          const barH = Math.max(3, barBottom - pad.top);
          const color = item.value <= -25 ? "#EF4444" : item.value <= -15 ? "rgba(239,68,68,0.68)" : "#3B82F6";
          return (
            <g key={item.key}>
              <rect
                x={xCenter - barW / 2}
                y={pad.top}
                width={barW}
                height={barH}
                rx="4"
                fill={color}
                opacity="0.88"
              />
              <text x={xCenter} y={barBottom + 15} textAnchor="middle" className="ra-val-txt">
                {item.value.toFixed(1)}%
              </text>
              <text x={xCenter} y={14} textAnchor="middle" className="ra-axis-txt">
                {item.label}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function TailRiskComparisonChart({ riskData }) {
  const rows = buildTailRiskComparisonSeries(riskData);
  const w = 660;
  const h = 225;
  const pad = { top: 26, right: 16, bottom: 44, left: 48 };
  const innerW = w - pad.left - pad.right;
  const innerH = h - pad.top - pad.bottom;

  if (!rows.length) {
    return (
      <div className="ra-chart-card" aria-label="VaR and CVaR comparison chart">
        <div className="ra-chart-head">
          <h3>VaR vs. CVaR (Expected Shortfall)</h3>
          <span className="ra-badge unavailable">Unavailable</span>
        </div>
        <p className="ta-muted">Tail loss thresholds are unavailable for this symbol.</p>
      </div>
    );
  }

  const allVals = rows.flatMap((r) => [r.varPct, r.cvarPct].filter(isFiniteNumber));
  const maxMag = Math.max(8, ...allVals.map((v) => Math.abs(v))) * 1.18;
  const slotW = innerW / rows.length;
  const barW = Math.min(28, slotW * 0.28);
  const yOf = (val) => pad.top + innerH - (Math.abs(val) / maxMag) * innerH;

  return (
    <div className="ra-chart-card" aria-label="VaR and CVaR comparison chart">
      <div className="ra-chart-head">
        <div>
          <h3>Value at Risk (VaR) vs. Conditional VaR (% Loss Magnitude)</h3>
          <p className="ra-chart-sub">
            5d 5% tail uses promoted GJR-GARCH-t EVT for eligible NSE equities; remaining horizons use deterministic Cornish-Fisher / Historical Simulation.
          </p>
        </div>
        <div className="ra-legend-inline">
          <span><i style={{ background: "#3B82F6" }} /> VaR</span>
          <span><i style={{ background: "#EF4444" }} /> CVaR (Expected Shortfall)</span>
        </div>
      </div>

      <svg viewBox={`0 0 ${w} ${h}`} className="ra-chart-svg" role="img" aria-label="VaR vs CVaR loss magnitude chart">
        {[5, 10, 15, 20].filter((t) => t < maxMag).map((ref) => {
          const y = yOf(ref);
          return (
            <g key={ref}>
              <line x1={pad.left} x2={w - pad.right} y1={y} y2={y} stroke="rgba(148,163,184,0.18)" strokeDasharray="4 4" />
              <text x={pad.left - 6} y={y + 4} textAnchor="end" className="ra-axis-txt">-{ref}%</text>
            </g>
          );
        })}

        <line x1={pad.left} x2={w - pad.right} y1={pad.top + innerH} y2={pad.top + innerH} stroke="#2a3f5f" />

        {rows.map((row, idx) => {
          const xCenter = pad.left + idx * slotW + slotW / 2;
          const prov = getEstimationProvenance(row.estimationType, row.mlEligible);
          const varY = isFiniteNumber(row.varPct) ? yOf(row.varPct) : pad.top + innerH;
          const cvarY = isFiniteNumber(row.cvarPct) ? yOf(row.cvarPct) : pad.top + innerH;

          return (
            <g key={row.key}>
              {isFiniteNumber(row.varPct) && (
                <>
                  <rect
                    x={xCenter - barW - 3}
                    y={varY}
                    width={barW}
                    height={Math.max(2, pad.top + innerH - varY)}
                    rx="4"
                    fill="#3B82F6"
                  />
                  <text x={xCenter - barW / 2 - 3} y={varY - 5} textAnchor="middle" className="ra-val-txt">
                    {row.varPct.toFixed(1)}%
                  </text>
                </>
              )}
              {isFiniteNumber(row.cvarPct) && (
                <>
                  <rect
                    x={xCenter + 3}
                    y={cvarY}
                    width={barW}
                    height={Math.max(2, pad.top + innerH - cvarY)}
                    rx="4"
                    fill="#EF4444"
                  />
                  <text x={xCenter + barW / 2 + 3} y={cvarY - 5} textAnchor="middle" className="ra-val-txt">
                    {row.cvarPct.toFixed(1)}%
                  </text>
                </>
              )}
              <text x={xCenter} y={pad.top + innerH + 16} textAnchor="middle" className="ra-axis-txt">
                {row.label}
              </text>
              <text
                x={xCenter}
                y={pad.top + innerH + 30}
                textAnchor="middle"
                className="ra-axis-sub"
                fill={prov.tone === "ml" ? "#93C5FD" : "#9CA3AF"}
              >
                {prov.tone === "ml" ? "Trained ML (EVT)" : "Deterministic"}
              </text>
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function HistoricalRiskIndicatorsPanel({ riskData }) {
  const hist = riskData?.historical_risk_metrics || {};
  const idioShare = isFiniteNumber(hist.idiosyncratic_var_share_60d)
    ? Math.min(100, Math.max(0, Number(hist.idiosyncratic_var_share_60d) * 100))
    : null;
  const mktShare = idioShare !== null ? Math.max(0, 100 - idioShare) : null;

  return (
    <div className="ra-chart-card" aria-label="Historical market and microstructure risk indicators">
      <div className="ra-chart-head">
        <div>
          <h3>Historical Risk &amp; Variance Decomposition</h3>
          <p className="ra-chart-sub">
            Benchmark sensitivity ({hist.benchmark_symbol || "Unavailable"}), overnight gaps, and 60d variance share.
          </p>
        </div>
        <span className="ra-badge det">Deterministic</span>
      </div>

      <div className="ra-decomp-box">
        <div className="ra-decomp-labels">
          <span>
            Systematic Market Share:{" "}
            <strong>{mktShare !== null ? `${mktShare.toFixed(1)}%` : "Unavailable"}</strong>
          </span>
          <span>
            Idiosyncratic Stock Share:{" "}
            <strong>{idioShare !== null ? `${idioShare.toFixed(1)}%` : "Unavailable"}</strong>
          </span>
        </div>
        {idioShare !== null ? (
          <div className="ra-decomp-bar" role="img" aria-label={`Systematic ${mktShare.toFixed(1)}% vs Idiosyncratic ${idioShare.toFixed(1)}%`}>
            <div style={{ width: `${mktShare}%`, background: "#3B82F6" }} />
            <div style={{ width: `${idioShare}%`, background: "#6B7280" }} />
          </div>
        ) : (
          <p className="ta-muted">Benchmark alignment unavailable for 60d variance decomposition.</p>
        )}
      </div>

      <div className="ra-mini-grid">
        <div className="ra-mini-stat">
          <span>Idiosyncratic Vol (60d)</span>
          <strong>{formatPercentValue(hist.idiosyncratic_vol_60d_ann_pct)}</strong>
        </div>
        <div className="ra-mini-stat">
          <span>Sector Corr (60d)</span>
          <strong>{formatScalarValue(hist.sector_corr_60d, 3)}</strong>
        </div>
        <div className="ra-mini-stat">
          <span>Overnight Gap (1d)</span>
          <strong>{formatPercentValue(hist.overnight_gap_1d_pct, 2, true)}</strong>
        </div>
        <div className="ra-mini-stat">
          <span>Max Abs Gap (20d)</span>
          <strong>{formatPercentValue(hist.overnight_gap_max_abs_20d_pct)}</strong>
        </div>
        <div className="ra-mini-stat">
          <span>Gap-Down &le;-2% (20d)</span>
          <strong>{formatScalarValue(hist.gap_down_ge2pct_count_20d, 0)}</strong>
        </div>
        <div className="ra-mini-stat">
          <span>Rel Volume (20d)</span>
          <strong>{formatScalarValue(hist.vol_rel_20d, 2, "x")}</strong>
        </div>
      </div>
    </div>
  );
}
