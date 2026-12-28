import { useMemo, useState } from "react";
import {
  buildPolylineSegments,
  formatDecimalAsPct,
  formatNum,
  formatPrice,
  getCurrencySymbol,
} from "./formatters";

const OVERLAY_DEFS = [
  { key: "sma_20", label: "SMA 20", color: "#38BDF8", dash: "" },
  { key: "sma_50", label: "SMA 50", color: "#F59E0B", dash: "" },
  { key: "sma_200", label: "SMA 200", color: "#EC4899", dash: "5 3" },
  { key: "ema_12", label: "EMA 12", color: "#34D399", dash: "3 2" },
  { key: "ema_26", label: "EMA 26", color: "#A78BFA", dash: "3 2" },
  { key: "ema_50", label: "EMA 50", color: "#FB923C", dash: "6 3" },
];

const ZOOM_OPTIONS = [
  { value: 60, label: "3M (~60 bars)" },
  { value: 126, label: "6M (~126 bars)" },
  { value: 252, label: "1Y (~252 bars)" },
  { value: 0, label: "Full History" },
];

const PRICE_W = 920;
const PRICE_H = 290;
const PRICE_PAD = { top: 22, right: 24, bottom: 32, left: 74 };
const INNER_W = PRICE_W - PRICE_PAD.left - PRICE_PAD.right;
const INNER_H = PRICE_H - PRICE_PAD.top - PRICE_PAD.bottom;

function xCoord(idx, len) {
  return len <= 1
    ? PRICE_PAD.left + INNER_W / 2
    : PRICE_PAD.left + (idx / (len - 1)) * INNER_W;
}

function yPriceCoord(val, minPrice, priceRange) {
  return PRICE_PAD.top + INNER_H - ((val - minPrice) / priceRange) * INNER_H;
}

/**
 * Pure backend-driven chart stack: renders adjusted OHLCV, SMA 20/50/200,
 * EMA 12/26/50, Bollinger Bands, RSI(14), MACD(12,26,9), Historical Volatility
 * (Daily & Annualised), and ATR(14) strictly from `POST /api/technical/analyze`
 * or `GET /api/watchlists/{id}/compare` `chart_series`.
 */
export default function TechnicalChartsStack({
  analysis,
  defaultOverlays = ["sma_20", "sma_50", "sma_200", "bollinger"],
  defaultPanels = ["rsi", "macd", "volatility"],
}) {
  const fullSeries = useMemo(
    () => (Array.isArray(analysis?.chart_series) ? analysis.chart_series : []),
    [analysis]
  );

  const [zoomBars, setZoomBars] = useState(252);
  const [activeOverlays, setActiveOverlays] = useState(defaultOverlays);
  const [activePanels, setActivePanels] = useState(defaultPanels);
  const [volMode, setVolMode] = useState("annualized"); // "annualized" | "daily"
  const [hoverIdx, setHoverIdx] = useState(null);

  const series = useMemo(() => {
    if (!fullSeries.length) return [];
    if (!zoomBars || zoomBars <= 0 || fullSeries.length <= zoomBars) {
      return fullSeries;
    }
    return fullSeries.slice(fullSeries.length - zoomBars);
  }, [fullSeries, zoomBars]);

  const symbol = analysis?.metadata?.symbol || "";
  const market = analysis?.metadata?.market || "NSE";
  const curr = getCurrencySymbol(market);

  const toggleOverlay = (key) => {
    setActiveOverlays((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const togglePanel = (key) => {
    setActivePanels((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const width = PRICE_W;
  const priceHeight = PRICE_H;
  const pad = PRICE_PAD;
  const innerW = INNER_W;
  const innerH = INNER_H;

  const xAt = (idx) => xCoord(idx, series.length);

  // Compute Min/Max Y bounds across Close + active overlays so nothing clips
  const { minPrice, maxPrice, priceRange } = useMemo(() => {
    if (!series.length) return { minPrice: 0, maxPrice: 1, priceRange: 1 };
    let min = Infinity;
    let max = -Infinity;

    const consider = (v) => {
      if (v !== null && v !== undefined && !Number.isNaN(Number(v))) {
        const num = Number(v);
        if (num < min) min = num;
        if (num > max) max = num;
      }
    };

    for (const pt of series) {
      consider(pt.close);
      for (const ov of OVERLAY_DEFS) {
        if (activeOverlays.includes(ov.key)) {
          consider(pt[ov.key]);
        }
      }
      if (activeOverlays.includes("bollinger")) {
        consider(pt.bollinger_upper);
        consider(pt.bollinger_lower);
      }
    }

    if (!Number.isFinite(min) || !Number.isFinite(max)) {
      return { minPrice: 0, maxPrice: 1, priceRange: 1 };
    }
    const pPad = (max - min) * 0.06 || 1;
    return {
      minPrice: min - pPad,
      maxPrice: max + pPad,
      priceRange: max - min + pPad * 2,
    };
  }, [series, activeOverlays]);

  const priceSegments = useMemo(() => {
    const coords = series.map((pt, i) => ({
      x: xCoord(i, series.length),
      y:
        pt.close !== null && pt.close !== undefined
          ? yPriceCoord(pt.close, minPrice, priceRange)
          : null,
    }));
    return buildPolylineSegments(coords);
  }, [series, minPrice, priceRange]);

  const overlayPaths = useMemo(() => {
    return OVERLAY_DEFS.filter((ov) => activeOverlays.includes(ov.key)).map((ov) => {
      const coords = series.map((pt, i) => ({
        x: xCoord(i, series.length),
        y:
          pt[ov.key] !== null && pt[ov.key] !== undefined
            ? yPriceCoord(pt[ov.key], minPrice, priceRange)
            : null,
      }));
      return { ...ov, segments: buildPolylineSegments(coords) };
    });
  }, [series, activeOverlays, minPrice, priceRange]);

  const bollingerPaths = useMemo(() => {
    if (!activeOverlays.includes("bollinger") || !series.length) return null;
    const upperCoords = series.map((pt, i) => ({
      x: xCoord(i, series.length),
      y:
        pt.bollinger_upper !== null && pt.bollinger_upper !== undefined
          ? yPriceCoord(pt.bollinger_upper, minPrice, priceRange)
          : null,
    }));
    const lowerCoords = series.map((pt, i) => ({
      x: xCoord(i, series.length),
      y:
        pt.bollinger_lower !== null && pt.bollinger_lower !== undefined
          ? yPriceCoord(pt.bollinger_lower, minPrice, priceRange)
          : null,
    }));
    const midCoords = series.map((pt, i) => ({
      x: xCoord(i, series.length),
      y:
        pt.bollinger_middle !== null && pt.bollinger_middle !== undefined
          ? yPriceCoord(pt.bollinger_middle, minPrice, priceRange)
          : null,
    }));
    return {
      upper: buildPolylineSegments(upperCoords),
      lower: buildPolylineSegments(lowerCoords),
      mid: buildPolylineSegments(midCoords),
    };
  }, [series, activeOverlays, minPrice, priceRange]);

  if (!series.length) {
    return (
      <div className="ta-empty-card">
        <h3>Chart Series Unavailable</h3>
        <p>No chronological OHLCV bars were returned by the Technical Agent API.</p>
      </div>
    );
  }

  const safeIdx = hoverIdx !== null && hoverIdx < series.length ? hoverIdx : series.length - 1;
  const activePt = series[safeIdx];
  const isPositivePeriod =
    series.length > 1 && series[series.length - 1].close >= series[0].close;

  return (
    <div className="ta-charts-stack">
      {/* Toolbar: Zoom Window & Overlay / Sub-Panel Controls */}
      <div className="ta-chart-controls-bar">
        <div className="ta-control-cluster">
          <span className="ta-control-label">WINDOW:</span>
          <div className="ta-pill-row">
            {ZOOM_OPTIONS.map((opt) => (
              <button
                key={opt.value}
                type="button"
                className={`ta-pill-btn ${zoomBars === opt.value ? "active" : ""}`}
                aria-pressed={zoomBars === opt.value}
                onClick={() => {
                  setZoomBars(opt.value);
                  setHoverIdx(null);
                }}
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>

        <div className="ta-control-cluster">
          <span className="ta-control-label">PRICE OVERLAYS:</span>
          <div className="ta-pill-row">
            {OVERLAY_DEFS.map((ov) => (
              <button
                key={ov.key}
                type="button"
                className={`ta-pill-btn ${activeOverlays.includes(ov.key) ? "active" : ""}`}
                aria-pressed={activeOverlays.includes(ov.key)}
                onClick={() => toggleOverlay(ov.key)}
              >
                <span className="ta-dot" style={{ backgroundColor: ov.color }} />
                {ov.label}
              </button>
            ))}
            <button
              type="button"
              className={`ta-pill-btn ${activeOverlays.includes("bollinger") ? "active" : ""}`}
              aria-pressed={activeOverlays.includes("bollinger")}
              onClick={() => toggleOverlay("bollinger")}
            >
              <span className="ta-dot" style={{ backgroundColor: "#64748B" }} />
              Bollinger (20,2)
            </button>
          </div>
        </div>

        <div className="ta-control-cluster">
          <span className="ta-control-label">SUB-PANELS:</span>
          <div className="ta-pill-row">
            {[
              { id: "rsi", label: "RSI (14)" },
              { id: "macd", label: "MACD (12,26,9)" },
              { id: "volatility", label: "Volatility (20D/60D)" },
              { id: "atr", label: "ATR (14)" },
            ].map((p) => (
              <button
                key={p.id}
                type="button"
                className={`ta-pill-btn ${activePanels.includes(p.id) ? "active-lime" : ""}`}
                aria-pressed={activePanels.includes(p.id)}
                onClick={() => togglePanel(p.id)}
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Synchronized Hover Readout Bar */}
      {activePt && (
        <div className="ta-hover-strip" aria-live="polite">
          <span>
            <strong>Session:</strong> {activePt.date}
          </span>
          <span>
            <strong>O:</strong> {curr}{formatPrice(activePt.open, market)}
          </span>
          <span>
            <strong>H:</strong> {curr}{formatPrice(activePt.high, market)}
          </span>
          <span>
            <strong>L:</strong> {curr}{formatPrice(activePt.low, market)}
          </span>
          <span>
            <strong>Close (Adj):</strong> {curr}{formatPrice(activePt.close, market)}
          </span>
          <span>
            <strong>Vol:</strong> {Number(activePt.volume || 0).toLocaleString("en-IN")}
          </span>
          <span>
            <strong>1D:</strong> {formatDecimalAsPct(activePt.daily_return, true)}
          </span>
        </div>
      )}

      {/* MAIN ADJUSTED PRICE + OVERLAY CHART */}
      <div className="ta-chart-card">
        <div className="ta-chart-card-head">
          <div>
            <h3>
              Adjusted Historical Price &amp; Moving Averages — {symbol}
            </h3>
            <p className="ta-chart-sub">
              Corporate-action adjusted daily closes ({curr}) · {series.length} sessions displayed from{" "}
              {fullSeries.length} full warm-up observations
            </p>
          </div>
          <div className="ta-readout-badges">
            {OVERLAY_DEFS.filter((o) => activeOverlays.includes(o.key)).map((o) => (
              <span key={o.key} className="ta-mini-readout" style={{ borderColor: `${o.color}55`, color: o.color }}>
                {o.label}: {activePt?.[o.key] !== null && activePt?.[o.key] !== undefined ? `${curr}${formatPrice(activePt[o.key], market)}` : "Warm-up"}
              </span>
            ))}
          </div>
        </div>

        <svg
          className="ta-svg"
          viewBox={`0 0 ${width} ${priceHeight}`}
          preserveAspectRatio="none"
          role="img"
          aria-label={`Adjusted price and moving average chart for ${symbol}`}
        >
          {[0, 1, 2, 3, 4].map((step) => {
            const y = pad.top + (step / 4) * innerH;
            const val = maxPrice - (step / 4) * priceRange;
            return (
              <g key={step}>
                <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#1E2D44" strokeDasharray="3 3" />
                <text x={pad.left - 8} y={y + 4} textAnchor="end" fill="#64748B" fontSize="11">
                  {curr}{formatPrice(val, market)}
                </text>
              </g>
            );
          })}

          {bollingerPaths && (
            <g opacity="0.7">
              {bollingerPaths.upper.map((pts, i) => (
                <polyline key={`bu-${i}`} points={pts} fill="none" stroke="#64748B" strokeDasharray="3 3" strokeWidth="1.2" />
              ))}
              {bollingerPaths.lower.map((pts, i) => (
                <polyline key={`bl-${i}`} points={pts} fill="none" stroke="#64748B" strokeDasharray="3 3" strokeWidth="1.2" />
              ))}
              {bollingerPaths.mid.map((pts, i) => (
                <polyline key={`bm-${i}`} points={pts} fill="none" stroke="#475569" strokeDasharray="2 2" strokeWidth="1" />
              ))}
            </g>
          )}

          {priceSegments.map((pts, i) => (
            <polyline
              key={`px-${i}`}
              points={pts}
              fill="none"
              stroke={isPositivePeriod ? "#C6F36B" : "#FF8791"}
              strokeWidth="2.2"
            />
          ))}

          {overlayPaths.map((ov) =>
            ov.segments.map((pts, i) => (
              <polyline
                key={`${ov.key}-${i}`}
                points={pts}
                fill="none"
                stroke={ov.color}
                strokeWidth="1.6"
                strokeDasharray={ov.dash || undefined}
              />
            ))
          )}

          {hoverIdx !== null && (
            <line
              x1={xAt(safeIdx)}
              y1={pad.top}
              x2={xAt(safeIdx)}
              y2={priceHeight - pad.bottom}
              stroke="#94A3B8"
              strokeDasharray="3 3"
              strokeWidth="1"
            />
          )}

          {/* Invisible wide hit columns for smooth mouse/keyboard hover */}
          {series.map((pt, idx) => {
            const colW = Math.max(innerW / series.length, 3);
            return (
              <rect
                key={pt.date}
                x={xAt(idx) - colW / 2}
                y={pad.top}
                width={colW}
                height={innerH}
                fill="transparent"
                onMouseEnter={() => setHoverIdx(idx)}
                onMouseLeave={() => setHoverIdx(null)}
              />
            );
          })}

          <text x={pad.left} y={priceHeight - 8} fill="#64748B" fontSize="11">
            {series[0].date}
          </text>
          <text x={width - pad.right} y={priceHeight - 8} textAnchor="end" fill="#64748B" fontSize="11">
            {series[series.length - 1].date}
          </text>
        </svg>
      </div>

      {/* RSI (14) SUB-PANEL */}
      {activePanels.includes("rsi") && (
        <div className="ta-chart-card ta-subchart">
          <div className="ta-chart-card-head">
            <div>
              <h4>RSI (14) — Wilder Relative Strength Index</h4>
              <p className="ta-chart-sub">Scale: 0 to 100 · Overbought &ge; 70 · Oversold &le; 30</p>
            </div>
            <span
              className={`ta-zone-pill ${
                activePt?.rsi_14 >= 70 ? "overbought" : activePt?.rsi_14 <= 30 ? "oversold" : "neutral"
              }`}
            >
              RSI 14: {activePt?.rsi_14 !== null && activePt?.rsi_14 !== undefined ? formatNum(activePt.rsi_14) : "Warm-up"}
            </span>
          </div>
          <svg className="ta-svg ta-svg-sub" viewBox={`0 0 ${width} 125`} preserveAspectRatio="none">
            {[
              { lvl: 70, color: "#EF4444", label: "70" },
              { lvl: 50, color: "#64748B", label: "50" },
              { lvl: 30, color: "#10B981", label: "30" },
            ].map(({ lvl, color, label }) => {
              const y = 14 + (1 - lvl / 100) * 90;
              return (
                <g key={lvl}>
                  <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke={color} strokeDasharray="4 3" opacity="0.65" />
                  <text x={pad.left - 8} y={y + 4} textAnchor="end" fill={color} fontSize="10">
                    {label}
                  </text>
                </g>
              );
            })}
            {buildPolylineSegments(
              series.map((pt, i) => ({
                x: xAt(i),
                y: pt.rsi_14 !== null && pt.rsi_14 !== undefined ? 14 + (1 - pt.rsi_14 / 100) * 90 : null,
              }))
            ).map((pts, i) => (
              <polyline key={`rsi-${i}`} points={pts} fill="none" stroke="#A78BFA" strokeWidth="2" />
            ))}
            {activePt?.rsi_14 !== null && activePt?.rsi_14 !== undefined && (
              <circle cx={xAt(safeIdx)} cy={14 + (1 - activePt.rsi_14 / 100) * 90} r="4" fill="#A78BFA" />
            )}
          </svg>
        </div>
      )}

      {/* MACD (12, 26, 9) SUB-PANEL */}
      {activePanels.includes("macd") && (() => {
        const vals = [];
        for (const pt of series) {
          if (pt.macd !== null && pt.macd !== undefined) vals.push(pt.macd);
          if (pt.macd_signal !== null && pt.macd_signal !== undefined) vals.push(pt.macd_signal);
          if (pt.macd_histogram !== null && pt.macd_histogram !== undefined) vals.push(pt.macd_histogram);
        }
        const absMax = Math.max(0.5, ...vals.map((v) => Math.abs(v))) * 1.15;
        const h = 135;
        const zeroY = 14 + (h - 28) / 2;
        const yM = (v) => zeroY - (v / absMax) * ((h - 28) / 2);

        return (
          <div className="ta-chart-card ta-subchart">
            <div className="ta-chart-card-head">
              <div>
                <h4>MACD (12, 26, 9)</h4>
                <p className="ta-chart-sub">EMA(12) &minus; EMA(26) · Signal: EMA(9) · Units: {curr} spread</p>
              </div>
              <div className="ta-readout-badges">
                <span className="ta-mini-readout" style={{ color: "#38BDF8" }}>
                  MACD: {formatNum(activePt?.macd)}
                </span>
                <span className="ta-mini-readout" style={{ color: "#F59E0B" }}>
                  Signal: {formatNum(activePt?.macd_signal)}
                </span>
                <span className="ta-mini-readout" style={{ color: activePt?.macd_histogram >= 0 ? "#34D399" : "#F87171" }}>
                  Hist: {formatNum(activePt?.macd_histogram)}
                </span>
              </div>
            </div>
            <svg className="ta-svg ta-svg-sub" viewBox={`0 0 ${width} ${h}`} preserveAspectRatio="none">
              <line x1={pad.left} y1={zeroY} x2={width - pad.right} y2={zeroY} stroke="#475569" strokeDasharray="3 3" />
              <text x={pad.left - 8} y={zeroY + 4} textAnchor="end" fill="#64748B" fontSize="10">0.0</text>
              {series.map((pt, idx) => {
                if (pt.macd_histogram === null || pt.macd_histogram === undefined) return null;
                const valY = yM(pt.macd_histogram);
                const pos = pt.macd_histogram >= 0;
                return (
                  <rect
                    key={`mh-${idx}`}
                    x={xAt(idx) - 1.5}
                    y={pos ? valY : zeroY}
                    width={Math.max(1.5, Math.min(4, innerW / series.length - 0.5))}
                    height={Math.max(1, Math.abs(zeroY - valY))}
                    fill={pos ? "#34D399" : "#F87171"}
                    opacity="0.85"
                  />
                );
              })}
              {buildPolylineSegments(
                series.map((pt, i) => ({
                  x: xAt(i),
                  y: pt.macd !== null && pt.macd !== undefined ? yM(pt.macd) : null,
                }))
              ).map((pts, i) => (
                <polyline key={`ml-${i}`} points={pts} fill="none" stroke="#38BDF8" strokeWidth="1.8" />
              ))}
              {buildPolylineSegments(
                series.map((pt, i) => ({
                  x: xAt(i),
                  y: pt.macd_signal !== null && pt.macd_signal !== undefined ? yM(pt.macd_signal) : null,
                }))
              ).map((pts, i) => (
                <polyline key={`ms-${i}`} points={pts} fill="none" stroke="#F59E0B" strokeDasharray="4 2" strokeWidth="1.5" />
              ))}
            </svg>
          </div>
        );
      })()}

      {/* HISTORICAL VOLATILITY (20D & 60D) SUB-PANEL */}
      {activePanels.includes("volatility") && (() => {
        const k20 = volMode === "annualized" ? "volatility_20_annualized" : "volatility_20";
        const k60 = volMode === "annualized" ? "volatility_60_annualized" : "volatility_60";
        const vVals = [];
        for (const pt of series) {
          if (pt[k20] !== null && pt[k20] !== undefined) vVals.push(pt[k20]);
          if (pt[k60] !== null && pt[k60] !== undefined) vVals.push(pt[k60]);
        }
        const maxV = Math.max(0.01, ...vVals) * 1.15;
        const h = 135;
        const yV = (val) => 16 + (1 - val / maxV) * (h - 32);

        return (
          <div className="ta-chart-card ta-subchart">
            <div className="ta-chart-card-head">
              <div>
                <h4>Historical Realized Volatility (20-Session vs 60-Session)</h4>
                <p className="ta-chart-sub">
                  Daily simple-return sample std (ddof=1){volMode === "annualized" ? " × sqrt(252) annualised" : ""}
                </p>
              </div>
              <div className="ta-readout-badges">
                <button
                  type="button"
                  className={`ta-pill-btn ${volMode === "annualized" ? "active" : ""}`}
                  onClick={() => setVolMode("annualized")}
                >
                  Annualised (%)
                </button>
                <button
                  type="button"
                  className={`ta-pill-btn ${volMode === "daily" ? "active" : ""}`}
                  onClick={() => setVolMode("daily")}
                >
                  Daily (%)
                </button>
                <span className="ta-mini-readout" style={{ color: "#38BDF8" }}>
                  Vol 20D: {formatDecimalAsPct(activePt?.[k20])}
                </span>
                <span className="ta-mini-readout" style={{ color: "#F59E0B" }}>
                  Vol 60D: {formatDecimalAsPct(activePt?.[k60])}
                </span>
              </div>
            </div>
            <svg className="ta-svg ta-svg-sub" viewBox={`0 0 ${width} ${h}`} preserveAspectRatio="none">
              {[0, 0.5, 1].map((frac) => {
                const val = maxV * (1 - frac);
                const y = 16 + frac * (h - 32);
                return (
                  <g key={frac}>
                    <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#1E2D44" strokeDasharray="3 3" />
                    <text x={pad.left - 8} y={y + 4} textAnchor="end" fill="#64748B" fontSize="10">
                      {(val * 100).toFixed(1)}%
                    </text>
                  </g>
                );
              })}
              {buildPolylineSegments(
                series.map((pt, i) => ({
                  x: xAt(i),
                  y: pt[k20] !== null && pt[k20] !== undefined ? yV(pt[k20]) : null,
                }))
              ).map((pts, i) => (
                <polyline key={`v20-${i}`} points={pts} fill="none" stroke="#38BDF8" strokeWidth="1.9" />
              ))}
              {buildPolylineSegments(
                series.map((pt, i) => ({
                  x: xAt(i),
                  y: pt[k60] !== null && pt[k60] !== undefined ? yV(pt[k60]) : null,
                }))
              ).map((pts, i) => (
                <polyline key={`v60-${i}`} points={pts} fill="none" stroke="#F59E0B" strokeDasharray="4 2" strokeWidth="1.6" />
              ))}
            </svg>
          </div>
        );
      })()}

      {/* ATR (14) SUB-PANEL */}
      {activePanels.includes("atr") && (() => {
        const aVals = series.map((pt) => pt.atr_14).filter((v) => v !== null && v !== undefined);
        const minA = aVals.length ? Math.min(...aVals) * 0.9 : 0;
        const maxA = aVals.length ? Math.max(...aVals) * 1.1 : 1;
        const rngA = maxA - minA || 1;
        const h = 125;
        const yA = (v) => 14 + (1 - (v - minA) / rngA) * (h - 28);

        return (
          <div className="ta-chart-card ta-subchart">
            <div className="ta-chart-card-head">
              <div>
                <h4>ATR (14) — Wilder Average True Range</h4>
                <p className="ta-chart-sub">Price-range dispersion in native exchange currency ({curr})</p>
              </div>
              <span className="ta-mini-readout" style={{ color: "#34D399" }}>
                ATR 14: {activePt?.atr_14 !== null && activePt?.atr_14 !== undefined ? `${curr}${formatPrice(activePt.atr_14, market)}` : "Warm-up"}
              </span>
            </div>
            <svg className="ta-svg ta-svg-sub" viewBox={`0 0 ${width} ${h}`} preserveAspectRatio="none">
              {[0, 0.5, 1].map((frac) => {
                const val = maxA - frac * rngA;
                const y = 14 + frac * (h - 28);
                return (
                  <g key={frac}>
                    <line x1={pad.left} y1={y} x2={width - pad.right} y2={y} stroke="#1E2D44" strokeDasharray="3 3" />
                    <text x={pad.left - 8} y={y + 4} textAnchor="end" fill="#64748B" fontSize="10">
                      {curr}{formatPrice(val, market)}
                    </text>
                  </g>
                );
              })}
              {buildPolylineSegments(
                series.map((pt, i) => ({
                  x: xAt(i),
                  y: pt.atr_14 !== null && pt.atr_14 !== undefined ? yA(pt.atr_14) : null,
                }))
              ).map((pts, i) => (
                <polyline key={`atr-${i}`} points={pts} fill="none" stroke="#34D399" strokeWidth="1.9" />
              ))}
            </svg>
          </div>
        );
      })()}
    </div>
  );
}
