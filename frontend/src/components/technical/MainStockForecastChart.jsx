import { useMemo, useState } from "react";
import ForecastDisclaimer from "./ForecastDisclaimer";
import {
  buildPolylineSegments,
  formatDecimalAsPct,
  formatPrice,
  formatSignedPct,
  getCurrencySymbol,
} from "./formatters";

const HORIZON_OPTIONS = [
  { id: "1w", label: "1 Week", sessions: 5 },
  { id: "1m", label: "1 Month", sessions: 21 },
];

const HISTORY_WINDOW_OPTIONS = [
  { value: 63, label: "3M" },
  { value: 126, label: "6M" },
  { value: 252, label: "1Y" },
  { value: 0, label: "All" },
];

const SVG_W = 940;
const SVG_H = 360;
const PAD = { top: 28, right: 28, bottom: 34, left: 76 };
const PLOT_W = SVG_W - PAD.left - PAD.right;
const PLOT_H = SVG_H - PAD.top - PAD.bottom;

/**
 * Single Continuous Historical + Probabilistic Forecast Graph (Task 12.31):
 * - Historical adjusted close line (solid light blue #7DD3FC + subtle area fill)
 * - Vertical dashed boundary separating "Historical" (left) from "Forecast" (right)
 * - Central forecast trajectory (dashed purple #C084FC) anchored at cutoff_close
 * - Inner 80% uncertainty interval (translucent purple) & outer 95% interval (translucent teal)
 * - Strictly backend values only; zero React price/band calculation.
 */
export default function MainStockForecastChart({
  analysis,
  forecast = null,
  forecastLoading = false,
  forecastError = null,
  horizon = "1w",
  onHorizonChange,
}) {
  const fullSeries = useMemo(
    () => (Array.isArray(analysis?.chart_series) ? analysis.chart_series : []),
    [analysis]
  );

  const [barsWindow, setBarsWindow] = useState(252);
  const [hoverIdx, setHoverIdx] = useState(null);

  const symbol = analysis?.metadata?.symbol || "";
  const market = analysis?.metadata?.market || "NSE";
  const curr = getCurrencySymbol(market);

  const forecastMatchesStock =
    !symbol ||
    !forecast?.metadata?.symbol ||
    forecast.metadata.symbol.toUpperCase() === symbol.toUpperCase();

  const hasApprovedForecast =
    forecastMatchesStock &&
    Boolean(forecast) &&
    forecast.forecast_status === "AVAILABLE" &&
    Array.isArray(forecast.forecast_points) &&
    forecast.forecast_points.length > 0;

  const forecastMethodMeta = forecast?.method || null;
  const isTrainedMl =
    hasApprovedForecast && forecastMethodMeta?.model_kind === "trained_ml";
  const modelDisplayName =
    forecastMethodMeta?.method_name ||
    (isTrainedMl ? "Trained ML Price Model" : "Shrunk Log-Return Drift");
  const modelVersion = forecastMethodMeta?.model_version || "—";
  const predictionMethod = forecastMethodMeta?.prediction_method || "—";
  const fallbackReason =
    hasApprovedForecast && !isTrainedMl
      ? forecastMethodMeta?.fallback_reason || null
      : null;

  const forecastPoints = useMemo(
    () => (hasApprovedForecast ? forecast.forecast_points : []),
    [hasApprovedForecast, forecast]
  );

  const histSeries = useMemo(() => {
    if (!fullSeries.length) return [];
    if (!barsWindow || barsWindow <= 0 || fullSeries.length <= barsWindow) {
      return fullSeries;
    }
    return fullSeries.slice(fullSeries.length - barsWindow);
  }, [fullSeries, barsWindow]);

  const combinedGeometry = useMemo(() => {
    const nHist = histSeries.length;
    const nFc = forecastPoints.length;
    const totalCols = nHist + nFc;
    if (totalCols === 0) return null;

    let minY = Infinity;
    let maxY = -Infinity;
    const consider = (v) => {
      if (v !== null && v !== undefined && !Number.isNaN(Number(v))) {
        const num = Number(v);
        if (num < minY) minY = num;
        if (num > maxY) maxY = num;
      }
    };

    for (const pt of histSeries) consider(pt.close);
    for (const fpt of forecastPoints) {
      consider(fpt.point_estimate);
      consider(fpt.lower_80);
      consider(fpt.upper_80);
      consider(fpt.lower_95);
      consider(fpt.upper_95);
    }

    if (!Number.isFinite(minY) || !Number.isFinite(maxY)) return null;
    const padSpan = (maxY - minY) * 0.08 || 1;
    minY -= padSpan;
    maxY += padSpan;
    const range = maxY - minY || 1;

    const xAt = (idx) =>
      totalCols <= 1 ? PAD.left + PLOT_W / 2 : PAD.left + (idx / (totalCols - 1)) * PLOT_W;
    const yAt = (val) => PAD.top + PLOT_H - ((val - minY) / range) * PLOT_H;

    const histCoords = histSeries.map((pt, i) => ({
      x: xAt(i),
      y: pt.close !== null && pt.close !== undefined ? yAt(pt.close) : null,
    }));
    const histLineSegments = buildPolylineSegments(histCoords);

    // Only fill beneath contiguous single historical curve when no null gap splits it
    const lastHistX = nHist > 0 ? xAt(nHist - 1) : PAD.left;
    const firstHistX = nHist > 0 ? xAt(0) : PAD.left;
    const bottomY = SVG_H - PAD.bottom;
    const histArea =
      histLineSegments.length === 1 && nHist > 1
        ? `${histLineSegments[0]} ${lastHistX.toFixed(2)},${bottomY} ${firstHistX.toFixed(2)},${bottomY}`
        : "";

    let fcLine = "";
    let poly95 = "";
    let poly80 = "";
    let endpointPt = null;

    if (nFc > 0 && nHist > 0) {
      const anchorClose =
        forecast?.summary_projection?.cutoff_close ?? histSeries[nHist - 1].close;
      const anchorX = xAt(nHist - 1);
      const anchorY = yAt(anchorClose);

      const linePts = [`${anchorX.toFixed(2)},${anchorY.toFixed(2)}`];
      const upper95 = [`${anchorX.toFixed(2)},${anchorY.toFixed(2)}`];
      const lower95 = [`${anchorX.toFixed(2)},${anchorY.toFixed(2)}`];
      const upper80 = [`${anchorX.toFixed(2)},${anchorY.toFixed(2)}`];
      const lower80 = [`${anchorX.toFixed(2)},${anchorY.toFixed(2)}`];

      forecastPoints.forEach((fpt, j) => {
        const x = xAt(nHist + j);
        linePts.push(`${x.toFixed(2)},${yAt(fpt.point_estimate).toFixed(2)}`);
        if (fpt.upper_95 != null && fpt.lower_95 != null) {
          upper95.push(`${x.toFixed(2)},${yAt(fpt.upper_95).toFixed(2)}`);
          lower95.unshift(`${x.toFixed(2)},${yAt(fpt.lower_95).toFixed(2)}`);
        }
        if (fpt.upper_80 != null && fpt.lower_80 != null) {
          upper80.push(`${x.toFixed(2)},${yAt(fpt.upper_80).toFixed(2)}`);
          lower80.unshift(`${x.toFixed(2)},${yAt(fpt.lower_80).toFixed(2)}`);
        }
      });

      fcLine = linePts.join(" ");
      if (upper95.length > 1) poly95 = [...upper95, ...lower95].join(" ");
      if (upper80.length > 1) poly80 = [...upper80, ...lower80].join(" ");
      const lastFc = forecastPoints[nFc - 1];
      endpointPt = {
        x: xAt(totalCols - 1),
        y: yAt(lastFc.point_estimate),
        data: lastFc,
      };
    }

    const timelineLabels = [
      ...histSeries.map((pt) => ({ kind: "hist", date: pt.date, row: pt })),
      ...forecastPoints.map((fpt) => ({ kind: "forecast", date: fpt.date, row: fpt })),
    ];

    const yTicks = [0, 0.25, 0.5, 0.75, 1].map((f) => ({
      y: PAD.top + f * PLOT_H,
      val: maxY - f * range,
    }));

    const xTickIndices =
      totalCols <= 1
        ? [0]
        : Array.from(
            new Set([
              0,
              Math.floor((totalCols - 1) * 0.25),
              Math.floor((totalCols - 1) * 0.5),
              Math.max(0, nHist - 1),
              totalCols - 1,
            ])
          ).sort((a, b) => a - b);

    return {
      nHist,
      nFc,
      totalCols,
      cutoffX: lastHistX,
      xAt,
      yAt,
      histLineSegments,
      histArea,
      fcLine,
      poly95,
      poly80,
      endpointPt,
      timelineLabels,
      yTicks,
      xTickIndices,
    };
  }, [histSeries, forecastPoints, forecast]);

  const activeHorizonObj =
    HORIZON_OPTIONS.find((h) => h.id === horizon) || HORIZON_OPTIONS[0];

  if (!combinedGeometry) {
    return (
      <div className="ta-empty-card">
        No historical adjusted close series returned for this stock.
      </div>
    );
  }

  const latestHist = histSeries[histSeries.length - 1];
  const safeIdx =
    hoverIdx !== null && hoverIdx >= 0 && hoverIdx < combinedGeometry.totalCols
      ? hoverIdx
      : combinedGeometry.nHist - 1;
  const activeEntry = combinedGeometry.timelineLabels[safeIdx];

  const handleMouseMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * SVG_W;
    const rel = (svgX - PAD.left) / PLOT_W;
    const idx = Math.round(
      Math.max(0, Math.min(1, rel)) * Math.max(0, combinedGeometry.totalCols - 1)
    );
    setHoverIdx(idx);
  };

  return (
    <section className="ta-main-chart-card">
      {/* Header + Horizon & Historical Range Switchers */}
      <div className="ta-main-chart-head">
        <div>
          <h2>
            {analysis?.metadata?.company_name || symbol} ({symbol})
          </h2>
          <p className="ta-chart-sub">
            Adjusted closing prices ({curr}) · {histSeries.length} sessions
            {hasApprovedForecast
              ? ` · ${activeHorizonObj.label} outlook (${activeHorizonObj.sessions}d)`
              : ""}
            {forecastLoading ? " · Updating horizon..." : ""}
          </p>
        </div>

        <div className="ta-chart-right-controls">
          <div className="ta-control-block">
            <span className="ta-control-label">FUTURE PREDICTION</span>
            <div className="ta-pill-row" role="group" aria-label="Future prediction horizon">
              {HORIZON_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={`ta-pill-btn ${horizon === opt.id ? "active-lime" : ""}`}
                  onClick={() => onHorizonChange && onHorizonChange(opt.id)}
                >
                  {opt.label} ({opt.sessions} sessions)
                </button>
              ))}
            </div>
          </div>

          <div className="ta-control-block">
            <span className="ta-control-label">HISTORICAL RANGE</span>
            <div className="ta-pill-row">
              {HISTORY_WINDOW_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  className={`ta-pill-btn ${barsWindow === opt.value ? "active" : ""}`}
                  onClick={() => {
                    setBarsWindow(opt.value);
                    setHoverIdx(null);
                  }}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Callout Strip */}
      <div className="ta-chart-callout-row">
        <div className="ta-callout-chip">
          <span>Current Price ({latestHist?.date})</span>
          <strong>
            {curr}
            {formatPrice(latestHist?.close, market)}
          </strong>
          <small
            className={
              Number(analysis?.indicators?.daily_return) >= 0 ? "ta-pos-txt" : "ta-neg-txt"
            }
          >
            1D Change: {formatDecimalAsPct(analysis?.indicators?.daily_return, true)}
          </small>
        </div>

        {hasApprovedForecast && combinedGeometry.endpointPt ? (
          <div className="ta-callout-chip forecast">
            <span>
              {activeHorizonObj.label} Central Estimate ({combinedGeometry.endpointPt.data.date})
            </span>
            <strong>
              {curr}
              {formatPrice(combinedGeometry.endpointPt.data.point_estimate, market)}{" "}
              <small
                className={
                  Number(forecast?.summary_projection?.expected_pct_change) >= 0
                    ? "ta-pos-txt"
                    : "ta-neg-txt"
                }
              >
                ({formatSignedPct(forecast?.summary_projection?.expected_pct_change)})
              </small>
            </strong>
            <small>
              95% Prediction Interval: {curr}
              {formatPrice(combinedGeometry.endpointPt.data.lower_95, market)} – {curr}
              {formatPrice(combinedGeometry.endpointPt.data.upper_95, market)}
            </small>
          </div>
        ) : (
          <div className="ta-callout-chip pending">
            <span>
              Forecast Window ({activeHorizonObj.label} · {activeHorizonObj.sessions} sessions)
            </span>
            <strong>{forecastLoading ? "Loading Forecast..." : "Forecast Unavailable"}</strong>
            <small>
              {forecastError || "Pending validation or minimum history threshold."}
            </small>
          </div>
        )}
      </div>

      {/* Forecast Model & Prediction Method Attribution Strip */}
      {hasApprovedForecast ? (
        <>
          <div className={`ta-model-meta-bar ${isTrainedMl ? "ml" : "fallback"}`}>
            <span className={`ta-model-pill ${isTrainedMl ? "ml" : "fallback"}`}>
              {isTrainedMl ? "TRAINED ML" : "STATISTICAL FALLBACK"}
            </span>
            <span>
              <strong>Model:</strong> {modelDisplayName}{" "}
              <span className="ta-code-inline">({modelVersion})</span>
            </span>
            <span>
              <strong>Method:</strong>{" "}
              <span className="ta-code-inline">{predictionMethod}</span>
            </span>
            <span>
              <strong>Horizon:</strong> {forecast.horizon_code || activeHorizonObj.id} (
              {forecast.horizon_trading_sessions || activeHorizonObj.sessions} sessions)
            </span>
            {forecastLoading && (
              <span className="ta-updating-pill">
                Updating {activeHorizonObj.label} forecast…
              </span>
            )}
          </div>
          {!isTrainedMl && fallbackReason && (
            <div className="ta-alert-banner warning" role="status">
              <strong>Fallback Reason:</strong> {fallbackReason}
            </div>
          )}
        </>
      ) : (
        forecastLoading && (
          <div className="ta-model-meta-bar">
            <span className="ta-updating-pill" style={{ marginLeft: 0 }}>
              Loading {activeHorizonObj.label} ({activeHorizonObj.sessions} sessions) forecast from backend API…
            </span>
          </div>
        )
      )}

      {/* Legend Bar (Historical, ML / Fallback Forecast, 80% Interval, 95% Interval) */}
      <div className="ta-chart-legend-bar" aria-label="Chart Legend">
        <span className="ta-legend-item">
          <span className="ta-legend-line historical" />
          Historical Price
        </span>
        {hasApprovedForecast && (
          <>
            <span className="ta-legend-item">
              <span
                className={`ta-legend-line forecast ${isTrainedMl ? "ml" : ""}`}
              />
              {isTrainedMl ? "ML Forecast Trajectory" : "Statistical Fallback Trajectory"}
            </span>
            <span className="ta-legend-item">
              <span className="ta-legend-band band80" />
              80% Interval
            </span>
            <span className="ta-legend-item">
              <span className="ta-legend-band band95" />
              95% Interval
            </span>
          </>
        )}
      </div>

      {/* Hover Tooltip Strip */}
      {activeEntry && (
        <div className="ta-hover-strip" aria-live="polite">
          <span>
            <strong>Date:</strong> {activeEntry.date}
          </span>
          {activeEntry.kind === "hist" ? (
            <>
              <span className="ta-badge-actual">HISTORICAL (ACTUAL)</span>
              <span>
                <strong>Close (Adj):</strong> {curr}
                {formatPrice(activeEntry.row.close, market)}
              </span>
              <span>
                <strong>High / Low:</strong> {curr}
                {formatPrice(activeEntry.row.high, market)} / {curr}
                {formatPrice(activeEntry.row.low, market)}
              </span>
              <span>
                <strong>1D:</strong> {formatDecimalAsPct(activeEntry.row.daily_return, true)}
              </span>
            </>
          ) : (
            <>
              <span className={`ta-badge-estimate ${isTrainedMl ? "ml" : ""}`}>
                {isTrainedMl ? "ML FORECAST ESTIMATE" : "STATISTICAL FALLBACK"}
              </span>
              <span>
                <strong>Estimate:</strong> {curr}
                {formatPrice(activeEntry.row.point_estimate, market)}
              </span>
              <span>
                <strong>80% Interval:</strong> {curr}
                {formatPrice(activeEntry.row.lower_80, market)} – {curr}
                {formatPrice(activeEntry.row.upper_80, market)}
              </span>
              <span>
                <strong>95% Interval:</strong> {curr}
                {formatPrice(activeEntry.row.lower_95, market)} – {curr}
                {formatPrice(activeEntry.row.upper_95, market)}
              </span>
            </>
          )}
        </div>
      )}

      {/* Main Responsive Continuous Chart */}
      <svg
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        className="ta-svg ta-svg-main"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverIdx(null)}
        role="img"
        aria-label={`Historical and probabilistic forecast graph for ${symbol}`}
      >
        <defs>
          <linearGradient id="stocklyHistArea" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#7DD3FC" stopOpacity="0.20" />
            <stop offset="100%" stopColor="#7DD3FC" stopOpacity="0.01" />
          </linearGradient>
        </defs>

        {/* Horizontal Y Grid + Shared Currency Axis */}
        {combinedGeometry.yTicks.map((t, idx) => (
          <g key={idx}>
            <line
              x1={PAD.left}
              x2={SVG_W - PAD.right}
              y1={t.y}
              y2={t.y}
              stroke="#1A2940"
              strokeWidth="1"
            />
            <text
              x={PAD.left - 8}
              y={t.y + 4}
              fill="#7A93B4"
              fontSize="10.5"
              textAnchor="end"
              fontFamily="JetBrains Mono, monospace"
            >
              {curr}
              {formatPrice(t.val, market)}
            </text>
          </g>
        ))}

        {/* Historical Area Fill & Solid Light-Blue Line */}
        {combinedGeometry.histArea && (
          <polygon points={combinedGeometry.histArea} fill="url(#stocklyHistArea)" />
        )}
        {combinedGeometry.histLineSegments.map((pts, i) => (
          <polyline
            key={`hist-${i}`}
            fill="none"
            stroke="#7DD3FC"
            strokeWidth="2.3"
            points={pts}
          />
        ))}

        {/* Forecast Zone: Subtle Zone Tint -> 95% Teal Band -> 80% Purple Band -> Historical/Forecast Boundary -> Forecast Line */}
        {hasApprovedForecast && (
          <>
            <rect
              x={combinedGeometry.cutoffX}
              y={PAD.top}
              width={Math.max(0, SVG_W - PAD.right - combinedGeometry.cutoffX)}
              height={PLOT_H}
              fill={isTrainedMl ? "rgba(198, 243, 107, 0.045)" : "rgba(192, 132, 252, 0.035)"}
            />

            {combinedGeometry.poly95 && (
              <polygon
                points={combinedGeometry.poly95}
                fill="rgba(20, 184, 166, 0.22)"
                stroke="rgba(45, 212, 191, 0.42)"
                strokeWidth="0.8"
              />
            )}
            {combinedGeometry.poly80 && (
              <polygon
                points={combinedGeometry.poly80}
                fill="rgba(168, 85, 247, 0.30)"
                stroke="rgba(192, 132, 252, 0.55)"
                strokeWidth="0.8"
              />
            )}

            {/* Vertical Historical / Forecast Boundary + Non-Clipping Cutoff Label */}
            <line
              x1={combinedGeometry.cutoffX}
              x2={combinedGeometry.cutoffX}
              y1={PAD.top}
              y2={SVG_H - PAD.bottom}
              stroke={isTrainedMl ? "#C6F36B" : "#94A3B8"}
              strokeOpacity="0.7"
              strokeWidth="1.5"
              strokeDasharray="5 4"
            />
            <text
              x={
                combinedGeometry.cutoffX - PAD.left > 240
                  ? combinedGeometry.cutoffX - 7
                  : combinedGeometry.cutoffX + 7
              }
              y={PAD.top + 13}
              textAnchor={combinedGeometry.cutoffX - PAD.left > 240 ? "end" : "start"}
              fill={isTrainedMl ? "#C6F36B" : "#94A3B8"}
              fontSize="10"
              fontFamily="JetBrains Mono, monospace"
            >
              {combinedGeometry.cutoffX - PAD.left > 240
                ? `Historical Ends (${latestHist?.date}) | Forecast ▸`
                : `◂ Historical | Forecast Begins`}
            </text>

            {combinedGeometry.fcLine && (
              <polyline
                fill="none"
                stroke={isTrainedMl ? "#C6F36B" : "#C084FC"}
                strokeWidth={isTrainedMl ? "2.7" : "2.4"}
                strokeDasharray={isTrainedMl ? "7 3" : "6 4"}
                points={combinedGeometry.fcLine}
              />
            )}

            {/* Cutoff Anchor Dot */}
            <circle
              cx={combinedGeometry.cutoffX}
              cy={combinedGeometry.yAt(latestHist.close)}
              r="4.0"
              fill="#7DD3FC"
              stroke="#080E1C"
              strokeWidth="1.5"
            />

            {/* Forecast Horizon Endpoint Dot */}
            {combinedGeometry.endpointPt && (
              <circle
                cx={combinedGeometry.endpointPt.x}
                cy={combinedGeometry.endpointPt.y}
                r="4.6"
                fill={isTrainedMl ? "#C6F36B" : "#C084FC"}
                stroke="#080E1C"
                strokeWidth="1.5"
              />
            )}
          </>
        )}

        {/* Active Hover Crosshair */}
        {hoverIdx !== null && activeEntry && (
          <>
            <line
              x1={combinedGeometry.xAt(safeIdx)}
              x2={combinedGeometry.xAt(safeIdx)}
              y1={PAD.top}
              y2={SVG_H - PAD.bottom}
              stroke="#C6F36B"
              strokeOpacity="0.45"
              strokeDasharray="3 3"
            />
            <circle
              cx={combinedGeometry.xAt(safeIdx)}
              cy={combinedGeometry.yAt(
                activeEntry.kind === "hist"
                  ? activeEntry.row.close
                  : activeEntry.row.point_estimate
              )}
              r="4.5"
              fill={
                activeEntry.kind === "hist"
                  ? "#7DD3FC"
                  : isTrainedMl
                  ? "#C6F36B"
                  : "#C084FC"
              }
              stroke="#080E1C"
              strokeWidth="1.5"
            />
          </>
        )}

        {/* Continuous Date Ticks Across Historical + Forecast */}
        {combinedGeometry.xTickIndices.map((idx) => (
          <text
            key={`xt-${idx}`}
            x={combinedGeometry.xAt(idx)}
            y={SVG_H - 10}
            fill="#647D9E"
            fontSize="10"
            textAnchor="middle"
            fontFamily="JetBrains Mono, monospace"
          >
            {combinedGeometry.timelineLabels[idx]?.date || ""}
          </text>
        ))}
      </svg>

      {/* Mandatory Forecast Warning shown directly below graph when approved forecast is active */}
      {hasApprovedForecast ? (
        <ForecastDisclaimer className="ta-top-gap" />
      ) : (
        <div className="ta-forecast-pending-note">
          <strong>Forecast Unavailable ({activeHorizonObj.label} · {activeHorizonObj.sessions} sessions):</strong>{" "}
          {forecastError ||
            "Forecast validation pending or insufficient historical observations for this horizon. Only verified historical data is shown."}
        </div>
      )}
    </section>
  );
}
