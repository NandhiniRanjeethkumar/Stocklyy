import { useMemo, useState } from "react";
import { normaliseForecastToBase100 } from "../../services/technicalService";
import {
  filterAlignedTimelineByRange,
  getHistoricalRangeOption,
  HISTORICAL_RANGE_OPTIONS,
  rebaseAlignedComparisonSeries,
} from "../../utils/comparisonPeriod";
import ForecastDisclaimer from "./ForecastDisclaimer";
import {
  buildPolylineSegments,
  formatNum,
  formatPrice,
  formatSignedPct,
  getCurrencySymbol,
} from "./formatters";

const SERIES_PALETTE = [
  "#7DD3FC",
  "#C084FC",
  "#C6F36B",
  "#F59E0B",
  "#2DD4BF",
  "#FB7185",
  "#60A5FA",
  "#FB923C",
];

const HORIZON_OPTIONS = [
  { id: "1w", label: "1 Week", sessions: 5 },
  { id: "1m", label: "1 Month", sessions: 21 },
];

const SVG_W = 960;
const SVG_H = 385;
const PAD = { top: 28, right: 112, bottom: 36, left: 54 };
const PLOT_W = SVG_W - PAD.left - PAD.right;
const PLOT_H = SVG_H - PAD.top - PAD.bottom;

function hexToRgba(hex, alpha) {
  const clean = (hex || "#7DD3FC").replace("#", "");
  const full = clean.length === 3 ? clean.split("").map((c) => c + c).join("") : clean;
  const num = parseInt(full, 16);
  const r = (num >> 16) & 255;
  const g = (num >> 8) & 255;
  const b = num & 255;
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

/**
 * Resolve non-overlapping Y coordinates for right-edge company series labels.
 */
function layoutRightEdgeLabels(items, minGap = 16, minY = PAD.top + 10, maxY = SVG_H - PAD.bottom - 10) {
  const sorted = [...items]
    .filter((it) => Number.isFinite(it.targetY))
    .sort((a, b) => a.targetY - b.targetY);
  if (!sorted.length) return [];

  const placed = sorted.map((it) => ({
    ...it,
    y: Math.max(minY, Math.min(maxY, it.targetY)),
  }));

  for (let i = 1; i < placed.length; i += 1) {
    if (placed[i].y - placed[i - 1].y < minGap) {
      placed[i].y = placed[i - 1].y + minGap;
    }
  }

  // Pull back up from bottom if last label overflowed maxY
  if (placed[placed.length - 1].y > maxY) {
    placed[placed.length - 1].y = maxY;
    for (let i = placed.length - 2; i >= 0; i -= 1) {
      if (placed[i + 1].y - placed[i].y < minGap) {
        placed[i].y = Math.max(minY, placed[i + 1].y - minGap);
      }
    }
  }
  return placed;
}

/**
 * Multi-Company Base-100 Historical + Probabilistic Forecast Comparison Graph.
 * - Re-bases each company so its FIRST valid price in the selected historical range equals 100.0.
 * - Converts each company's backend forecast + 80%/95% bands onto that exact same Base-100 scale.
 * - Keeps missing historical observations empty (`null` gaps never interpolated or forward-filled).
 * - Uses piecewise horizontal scaling so both 1W and 1M forecast trajectories remain crisp next to 1Y/All history.
 */
export default function MultiStockForecastComparisonChart({
  comparison,
  selectedTickers = [],
  forecastsByTicker = {},
  horizon = "1w",
  onHorizonChange,
  historicalRange = null,
  onHistoricalRangeChange = null,
  showRangeControls = true,
}) {
  const [internalRange, setInternalRange] = useState("1y");
  const activeRange = historicalRange
    ? getHistoricalRangeOption(historicalRange).id
    : internalRange;
  const [hiddenTickers, setHiddenTickers] = useState([]);
  const [hoverIdx, setHoverIdx] = useState(null);

  const alignedAll = useMemo(
    () => (Array.isArray(comparison?.aligned_timeline) ? comparison.aligned_timeline : []),
    [comparison]
  );

  const rawHistRows = useMemo(
    () => filterAlignedTimelineByRange(alignedAll, activeRange),
    [alignedAll, activeRange]
  );

  const seriesMeta = useMemo(() => {
    const raw = Array.isArray(comparison?.normalised_series) ? comparison.normalised_series : [];
    if (!selectedTickers.length) return raw;
    const set = new Set(selectedTickers);
    return raw.filter((s) => set.has(s.ticker));
  }, [comparison, selectedTickers]);

  // Period-specific Base-100 rebase (first valid price in activeRange === 100.0)
  const { rebasedRows: histRows, metaByTicker: rebasedMetaByTicker } = useMemo(
    () => rebaseAlignedComparisonSeries(rawHistRows, seriesMeta),
    [rawHistRows, seriesMeta]
  );

  const activeSeries = useMemo(
    () => seriesMeta.filter((s) => !hiddenTickers.includes(s.ticker)),
    [seriesMeta, hiddenTickers]
  );

  // Normalise each active company's backend forecast onto its exact period-specific Base-100 scale
  const { normalisedForecasts, forecastMismatchErrors } = useMemo(() => {
    const out = {};
    const mismatches = {};
    for (const ns of seriesMeta) {
      const fState = forecastsByTicker[ns.ticker];
      if (fState?.data?.forecast_status !== "AVAILABLE") continue;

      const fMeta = fState.data.metadata || {};
      const symMismatch =
        fMeta.symbol &&
        String(fMeta.symbol).toUpperCase() !== String(ns.ticker).toUpperCase();
      const mktMismatch =
        fMeta.market &&
        ns.market &&
        String(fMeta.market).toUpperCase() !== String(ns.market).toUpperCase();
      if (symMismatch || mktMismatch) {
        mismatches[ns.ticker] =
          `Market/symbol mismatch in forecast response (${fMeta.symbol || "?"}/${fMeta.market || "?"} vs ${ns.ticker}/${ns.market})`;
        continue;
      }

      const periodMeta = rebasedMetaByTicker[ns.ticker];
      const baseClose = periodMeta?.effectiveStartingClose ?? ns.starting_adjusted_close;
      const norm = normaliseForecastToBase100(fState.data, baseClose);
      if (norm && Array.isArray(norm.points) && norm.points.length > 0) {
        const finitePoints = norm.points.filter(
          (pt) =>
            Number.isFinite(pt.point_estimate) &&
            Number.isFinite(pt.lower_80) &&
            Number.isFinite(pt.upper_80) &&
            Number.isFinite(pt.lower_95) &&
            Number.isFinite(pt.upper_95)
        );
        if (finitePoints.length > 0) {
          out[ns.ticker] = { ...norm, points: finitePoints };
        }
      }
    }
    return { normalisedForecasts: out, forecastMismatchErrors: mismatches };
  }, [seriesMeta, forecastsByTicker, rebasedMetaByTicker]);

  // Prospective forecast dates strictly after latest historical timeline date (deduplicating timezone overlaps)
  const forecastDates = useMemo(() => {
    const lastHistDate = histRows.length ? histRows[histRows.length - 1].date : null;
    const dateSet = new Set();
    for (const ns of activeSeries) {
      const nf = normalisedForecasts[ns.ticker];
      if (!nf) continue;
      for (const pt of nf.points) {
        if (!lastHistDate || pt.date > lastHistDate) {
          dateSet.add(pt.date);
        }
      }
    }
    return Array.from(dateSet).sort();
  }, [activeSeries, normalisedForecasts, histRows]);

  const anyForecastActive = useMemo(
    () => activeSeries.some((ns) => Boolean(normalisedForecasts[ns.ticker])),
    [activeSeries, normalisedForecasts]
  );

  const geometry = useMemo(() => {
    const nHist = histRows.length;
    const nFc = forecastDates.length;
    const totalCols = nHist + nFc;
    if (totalCols === 0 || activeSeries.length === 0) return null;

    const allVals = [100.0];
    for (const row of histRows) {
      for (const ns of activeSeries) {
        const v = row.values?.[ns.ticker];
        if (v !== null && v !== undefined && Number.isFinite(Number(v))) {
          allVals.push(Number(v));
        }
      }
    }
    for (const ns of activeSeries) {
      const periodMeta = rebasedMetaByTicker[ns.ticker];
      const hasHist = (periodMeta?.observationCount || 0) > 0;
      const nf = normalisedForecasts[ns.ticker];
      if (nf && hasHist) {
        if (Number.isFinite(nf.cutoff_normalised)) {
          allVals.push(nf.cutoff_normalised);
        }
        for (const pt of nf.points) {
          allVals.push(pt.lower_95, pt.upper_95, pt.lower_80, pt.upper_80, pt.point_estimate);
        }
      }
    }

    let minY = Math.min(...allVals);
    let maxY = Math.max(...allVals);
    const span = Math.max(maxY - minY, 2.0);
    minY -= span * 0.08;
    maxY += span * 0.08;
    const range = maxY - minY || 1;

    // Reserve readable visual width (18%-28%) for forecast zone so 1W & 1M curves/bands stay crisp
    const fcShare =
      nFc > 0
        ? nHist > 0
          ? Math.min(0.28, Math.max(0.18, nFc / Math.max(1, nHist + nFc)))
          : 1.0
        : 0;
    const histW = nHist > 0 ? PLOT_W * (1 - fcShare) : 0;
    const fcW = PLOT_W - histW;

    const xAt = (idx) => {
      if (nFc === 0) {
        return nHist <= 1
          ? PAD.left + PLOT_W / 2
          : PAD.left + (idx / (nHist - 1)) * PLOT_W;
      }
      if (idx < nHist) {
        return nHist <= 1 ? PAD.left + histW : PAD.left + (idx / (nHist - 1)) * histW;
      }
      const j = idx - nHist;
      return PAD.left + histW + ((j + 1) / Math.max(1, nFc)) * fcW;
    };

    const yAt = (val) => PAD.top + PLOT_H - ((val - minY) / range) * PLOT_H;

    const histDateIdx = {};
    histRows.forEach((r, idx) => {
      histDateIdx[r.date] = idx;
    });
    const fcDateIdx = {};
    forecastDates.forEach((d, j) => {
      fcDateIdx[d] = nHist + j;
    });
    const resolveColIdx = (dateStr) =>
      dateStr in fcDateIdx ? fcDateIdx[dateStr] : histDateIdx[dateStr];

    const cutoffX = nHist > 0 ? xAt(nHist - 1) : PAD.left;

    const companyShapes = activeSeries.map((ns) => {
      const colorIdx = seriesMeta.findIndex((s) => s.ticker === ns.ticker);
      const color = SERIES_PALETTE[(colorIdx >= 0 ? colorIdx : 0) % SERIES_PALETTE.length];
      const periodMeta = rebasedMetaByTicker[ns.ticker] || {};

      const histCoords = histRows.map((row, idx) => {
        const val = row.values?.[ns.ticker];
        return {
          x: xAt(idx),
          y: val !== null && val !== undefined ? yAt(Number(val)) : null,
        };
      });
      const histSegments = buildPolylineSegments(histCoords);

      const lastValidIdx = periodMeta.lastValidIdx ?? -1;
      const lastValidVal = periodMeta.lastValidNorm ?? null;
      const lastValidDate = periodMeta.lastValidDate ?? ns.latest_valid_date ?? null;

      const nf = normalisedForecasts[ns.ticker];
      const fSummary = forecastsByTicker[ns.ticker]?.data?.summary_projection;
      const fMeta = forecastsByTicker[ns.ticker]?.data?.metadata;
      const fMethod = forecastsByTicker[ns.ticker]?.data?.method;
      const rawPoints = forecastsByTicker[ns.ticker]?.data?.forecast_points || [];

      let fcLine = "";
      let poly80 = "";
      let poly95 = "";
      let endpointPt = null;
      const fcMap = {};

      if (nf && lastValidVal !== null && lastValidIdx >= 0) {
        const orderedPts = [...nf.points].sort((a, b) => {
          const ia = resolveColIdx(a.date);
          const ib = resolveColIdx(b.date);
          return (ia ?? 0) - (ib ?? 0);
        });

        const ax = xAt(lastValidIdx);
        const anchorYVal = Number.isFinite(nf.cutoff_normalised)
          ? nf.cutoff_normalised
          : lastValidVal;
        const ay = yAt(anchorYVal);

        const linePts = [`${ax.toFixed(2)},${ay.toFixed(2)}`];
        const u80 = [`${ax.toFixed(2)},${ay.toFixed(2)}`];
        const l80 = [`${ax.toFixed(2)},${ay.toFixed(2)}`];
        const u95 = [`${ax.toFixed(2)},${ay.toFixed(2)}`];
        const l95 = [`${ax.toFixed(2)},${ay.toFixed(2)}`];

        for (const pt of orderedPts) {
          const colIdx = resolveColIdx(pt.date);
          if (colIdx === undefined) continue;
          const x = xAt(colIdx);
          linePts.push(`${x.toFixed(2)},${yAt(pt.point_estimate).toFixed(2)}`);
          u80.push(`${x.toFixed(2)},${yAt(pt.upper_80).toFixed(2)}`);
          l80.unshift(`${x.toFixed(2)},${yAt(pt.lower_80).toFixed(2)}`);
          u95.push(`${x.toFixed(2)},${yAt(pt.upper_95).toFixed(2)}`);
          l95.unshift(`${x.toFixed(2)},${yAt(pt.lower_95).toFixed(2)}`);
          fcMap[pt.date] = pt;
        }

        fcLine = linePts.length > 1 ? linePts.join(" ") : "";
        if (u80.length > 1) poly80 = [...u80, ...l80].join(" ");
        if (u95.length > 1) poly95 = [...u95, ...l95].join(" ");

        const lastNormPt = orderedPts[orderedPts.length - 1];
        const lastRawPt = rawPoints[rawPoints.length - 1];
        const endColIdx = lastNormPt ? resolveColIdx(lastNormPt.date) : undefined;
        if (lastNormPt && endColIdx !== undefined) {
          endpointPt = {
            x: xAt(endColIdx),
            y: yAt(lastNormPt.point_estimate),
            date: lastNormPt.date,
            normValue: lastNormPt.point_estimate,
            rawEstimate: fSummary?.horizon_end_estimate ?? lastRawPt?.point_estimate ?? null,
            expectedPctChange: fSummary?.expected_pct_change ?? null,
            lower95Raw: lastRawPt?.lower_95 ?? null,
            upper95Raw: lastRawPt?.upper_95 ?? null,
            sessions: fMeta?.horizon_trading_sessions ?? nf.points.length,
            modelKind: fMethod?.model_kind || "statistical_fallback",
          };
        }
      }

      const lastHistPt =
        lastValidIdx >= 0 && lastValidVal !== null
          ? {
              x: xAt(lastValidIdx),
              y: yAt(lastValidVal),
              date: lastValidDate,
              normValue: lastValidVal,
            }
          : null;

      return {
        ticker: ns.ticker,
        market: ns.market,
        color,
        observationCount: periodMeta.observationCount || 0,
        periodReturnPct: periodMeta.periodReturnPct,
        histSegments,
        lastHistPt,
        fcLine,
        poly80,
        poly95,
        endpointPt,
        fcMap,
      };
    });

    const rightLabels = layoutRightEdgeLabels(
      companyShapes.map((cs) => {
        const anchor = cs.endpointPt || cs.lastHistPt;
        return {
          ticker: cs.ticker,
          color: cs.color,
          targetY: anchor?.y ?? NaN,
          sourceX: anchor?.x ?? cutoffX,
          sourceY: anchor?.y ?? NaN,
          displayVal: anchor?.normValue ?? null,
        };
      })
    );

    const timeline = [
      ...histRows.map((r) => ({ kind: "hist", date: r.date, values: r.values })),
      ...forecastDates.map((d) => ({ kind: "forecast", date: d })),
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
              Math.floor(Math.max(0, nHist - 1) * 0.33),
              Math.floor(Math.max(0, nHist - 1) * 0.66),
              Math.max(0, nHist - 1),
              totalCols - 1,
            ])
          ).sort((a, b) => a - b);

    return {
      nHist,
      nFc,
      totalCols,
      histW,
      fcW,
      cutoffX,
      baseLineY: yAt(100.0),
      xAt,
      yAt,
      companyShapes,
      rightLabels,
      timeline,
      yTicks,
      xTickIndices,
    };
  }, [
    histRows,
    forecastDates,
    activeSeries,
    seriesMeta,
    rebasedMetaByTicker,
    normalisedForecasts,
    forecastsByTicker,
  ]);

  const anyForecastLoading = useMemo(
    () => activeSeries.some((ns) => Boolean(forecastsByTicker[ns.ticker]?.loading)),
    [activeSeries, forecastsByTicker]
  );

  const activeHorizonObj =
    HORIZON_OPTIONS.find((h) => h.id === horizon) || HORIZON_OPTIONS[0];

  const toggleTicker = (ticker) => {
    setHiddenTickers((prev) =>
      prev.includes(ticker) ? prev.filter((t) => t !== ticker) : [...prev, ticker]
    );
  };

  if (!geometry) {
    return (
      <div className="wl-empty-box">
        Select at least one company with valid market history to render the comparison graph.
      </div>
    );
  }

  const isActivelyHovering =
    hoverIdx !== null && hoverIdx >= 0 && hoverIdx < geometry.totalCols;
  const safeIdx = isActivelyHovering ? hoverIdx : Math.max(0, geometry.nHist - 1);
  const activeSlice = geometry.timeline[safeIdx];

  const handleMouseMove = (e) => {
    const rect = e.currentTarget.getBoundingClientRect();
    const svgX = ((e.clientX - rect.left) / rect.width) * SVG_W;

    let idx = 0;
    if (geometry.nFc > 0 && geometry.nHist > 0) {
      if (svgX <= geometry.cutoffX) {
        const relHist = Math.max(
          0,
          Math.min(1, (svgX - PAD.left) / Math.max(1, geometry.histW))
        );
        idx = Math.round(relHist * Math.max(0, geometry.nHist - 1));
      } else {
        const relFc = Math.max(
          0,
          Math.min(1, (svgX - geometry.cutoffX) / Math.max(1, geometry.fcW))
        );
        const fcOffset = Math.max(
          0,
          Math.min(geometry.nFc - 1, Math.round(relFc * geometry.nFc) - 1)
        );
        idx = geometry.nHist + fcOffset;
      }
    } else {
      const rel = (svgX - PAD.left) / PLOT_W;
      idx = Math.round(
        Math.max(0, Math.min(1, rel)) * Math.max(0, geometry.totalCols - 1)
      );
    }

    setHoverIdx(idx);
  };

  const forecastErrors = activeSeries
    .map((ns) => ({
      ticker: ns.ticker,
      err: forecastMismatchErrors[ns.ticker] || forecastsByTicker[ns.ticker]?.error,
    }))
    .filter((item) => Boolean(item.err));

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "12px" }}>
      {/* Company Series Pills & Horizon Controls */}
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          gap: "12px",
          flexWrap: "wrap",
        }}
      >
        <div className="ta-pill-row">
          {seriesMeta.map((ns, idx) => {
            const color = SERIES_PALETTE[idx % SERIES_PALETTE.length];
            const isHidden = hiddenTickers.includes(ns.ticker);
            const periodRet =
              rebasedMetaByTicker[ns.ticker]?.periodReturnPct ?? ns.period_return_pct;
            const fState = forecastsByTicker[ns.ticker];
            const fPct = fState?.data?.summary_projection?.expected_pct_change;
            return (
              <button
                key={ns.ticker}
                type="button"
                className={`ta-pill-btn ${!isHidden ? "active" : ""}`}
                onClick={() => toggleTicker(ns.ticker)}
              >
                <span className="ta-dot" style={{ background: color }} />
                {ns.ticker} ({ns.market} · Hist: {formatSignedPct(periodRet)}
                {fPct !== undefined && fPct !== null ? ` · Fc: ${formatSignedPct(fPct)}` : ""})
              </button>
            );
          })}
        </div>

        <div className="ta-pill-row" role="group" aria-label="Future prediction horizon">
          <span className="wl-muted" style={{ marginRight: "4px" }}>
            Future Prediction:
          </span>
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
          {showRangeControls &&
            HISTORICAL_RANGE_OPTIONS.map((opt) => (
              <button
                key={opt.id}
                type="button"
                className={`ta-pill-btn ${activeRange === opt.id ? "active" : ""}`}
                onClick={() => {
                  setHoverIdx(null);
                  if (onHistoricalRangeChange) {
                    onHistoricalRangeChange(opt.id);
                  } else {
                    setInternalRange(opt.id);
                  }
                }}
              >
                {opt.label}
              </button>
            ))}
        </div>
      </div>

      {/* Forecast Endpoints & Estimated Percentage Change Summary Strip */}
      {(anyForecastActive || anyForecastLoading) && (
        <div
          className="ta-chart-callout-row"
          aria-label="Future prediction endpoints"
          style={{ marginTop: 0 }}
        >
          {anyForecastLoading && (
            <div className="ta-callout-chip pending">
              <span>Future Prediction ({activeHorizonObj.label})</span>
              <strong>Loading {activeHorizonObj.sessions} trading sessions...</strong>
            </div>
          )}
          {geometry.companyShapes
            .filter((cs) => Boolean(cs.endpointPt))
            .map((cs) => {
              const ep = cs.endpointPt;
              const ccy = getCurrencySymbol(cs.market);
              const isMl = ep.modelKind === "trained_ml";
              return (
                <div key={`ep-${cs.ticker}`} className="ta-callout-chip forecast">
                  <span style={{ display: "flex", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
                    <span className="ta-dot" style={{ background: cs.color }} />
                    {cs.ticker} · {activeHorizonObj.label} Endpoint ({ep.date} · {ep.sessions} sessions ·{" "}
                    {isMl ? "Trained ML" : "M1 Fallback"})
                  </span>
                  <strong>
                    {ep.rawEstimate !== null
                      ? `${ccy}${formatPrice(ep.rawEstimate, cs.market)}`
                      : `Base-100 ${formatNum(ep.normValue, 2)}`}{" "}
                    <small style={{ color: "#94A3B8", fontWeight: 500 }}>
                      (Base-100: {formatNum(ep.normValue, 2)})
                    </small>{" "}
                    {ep.expectedPctChange !== null && (
                      <small
                        className={
                          Number(ep.expectedPctChange) >= 0 ? "ta-pos-txt" : "ta-neg-txt"
                        }
                      >
                        ({formatSignedPct(ep.expectedPctChange)})
                      </small>
                    )}
                  </strong>
                  {ep.lower95Raw !== null && ep.upper95Raw !== null && (
                    <small>
                      95% Interval: {ccy}
                      {formatPrice(ep.lower95Raw, cs.market)} – {ccy}
                      {formatPrice(ep.upper95Raw, cs.market)}
                    </small>
                  )}
                </div>
              );
            })}
        </div>
      )}

      {/* Legend */}
      <div className="wl-muted" style={{ display: "flex", gap: "16px", flexWrap: "wrap" }}>
        <span>Base-100 Start (First valid close in period = 100.0)</span>
        <span>Solid line: Adjusted Base-100 History</span>
        <span>Dashed line + dot: Forecast Trajectory</span>
        <span>Shaded bands: Inner 80% / Outer 95% Uncertainty Intervals</span>
      </div>

      {/* Hover / Resting Summary Strip */}
      <div className="ta-hover-strip" aria-live="polite">
        {isActivelyHovering && activeSlice ? (
          <>
            <span>
              <strong>{activeSlice.kind === "hist" ? "Date:" : "Forecast Date:"}</strong>{" "}
              {activeSlice.date}
            </span>
            {geometry.companyShapes.map((cs) => {
              const fpt = cs.fcMap[activeSlice.date];
              if (activeSlice.kind === "hist") {
                const v = activeSlice.values?.[cs.ticker];
                if (v !== null && v !== undefined) {
                  return (
                    <span key={cs.ticker} style={{ color: cs.color }}>
                      {cs.ticker}: <strong>{formatNum(v, 2)}</strong>
                    </span>
                  );
                }
                if (fpt) {
                  return (
                    <span key={cs.ticker} style={{ color: cs.color }}>
                      {cs.ticker} Est:{" "}
                      <strong>
                        {formatNum(fpt.point_estimate, 2)} [95%: {formatNum(fpt.lower_95, 1)}–
                        {formatNum(fpt.upper_95, 1)}]
                      </strong>
                    </span>
                  );
                }
                return (
                  <span key={cs.ticker} style={{ color: cs.color }}>
                    {cs.ticker}:{" "}
                    <strong>{cs.observationCount > 0 ? "No session" : "No data"}</strong>
                  </span>
                );
              }
              return (
                <span key={cs.ticker} style={{ color: cs.color }}>
                  {cs.ticker} Est:{" "}
                  <strong>
                    {fpt
                      ? `${formatNum(fpt.point_estimate, 2)} [95%: ${formatNum(fpt.lower_95, 1)}–${formatNum(fpt.upper_95, 1)}]`
                      : cs.observationCount > 0
                      ? "Outside window"
                      : "Unavailable"}
                  </strong>
                </span>
              );
            })}
          </>
        ) : (
          <>
            <span>
              <strong>Latest Valid Base-100:</strong>
            </span>
            {geometry.companyShapes.map((cs) => {
              const lp = cs.lastHistPt;
              return (
                <span key={cs.ticker} style={{ color: cs.color }}>
                  {cs.ticker}:{" "}
                  <strong>
                    {lp ? `${formatNum(lp.normValue, 2)} (${lp.date})` : "Unavailable"}
                  </strong>
                </span>
              );
            })}
          </>
        )}
      </div>

      {/* Unified Multi-Stock Base-100 Historical + Forecast SVG */}
      <svg
        viewBox={`0 0 ${SVG_W} ${SVG_H}`}
        className="ta-svg"
        onMouseMove={handleMouseMove}
        onMouseLeave={() => setHoverIdx(null)}
        role="img"
        aria-label="Multi-company Base-100 historical and forecast comparison chart"
      >
        {/* Shaded Forecast Zone */}
        {anyForecastActive && geometry.nFc > 0 && (
          <rect
            x={geometry.cutoffX}
            y={PAD.top}
            width={Math.max(0, SVG_W - PAD.right - geometry.cutoffX)}
            height={PLOT_H}
            fill="rgba(56, 189, 248, 0.045)"
          />
        )}

        {/* Horizontal Grid & Left Y-Axis Base-100 Ticks */}
        {geometry.yTicks.map((t, idx) => (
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
              fontSize="10"
              textAnchor="end"
              fontFamily="JetBrains Mono, monospace"
            >
              {t.val.toFixed(1)}
            </text>
          </g>
        ))}

        {/* Base 100.0 Reference Line */}
        <line
          x1={PAD.left}
          x2={SVG_W - PAD.right}
          y1={geometry.baseLineY}
          y2={geometry.baseLineY}
          stroke="#476082"
          strokeWidth="1"
          strokeDasharray="4 4"
        />

        {/* 95% & 80% Normalised Uncertainty Bands (Outer -> Inner) */}
        {geometry.companyShapes.map((cs) => (
          <g key={`bands-${cs.ticker}`}>
            {cs.poly95 && <polygon points={cs.poly95} fill={hexToRgba(cs.color, 0.12)} />}
            {cs.poly80 && <polygon points={cs.poly80} fill={hexToRgba(cs.color, 0.24)} />}
          </g>
        ))}

        {/* Vertical Historical / Forecast Boundary & Label */}
        {anyForecastActive && geometry.nFc > 0 && (
          <g>
            <line
              x1={geometry.cutoffX}
              x2={geometry.cutoffX}
              y1={PAD.top}
              y2={SVG_H - PAD.bottom}
              stroke="#94A3B8"
              strokeWidth="1.4"
              strokeDasharray="5 4"
            />
            <text
              x={geometry.cutoffX - 7}
              y={PAD.top + 12}
              fill="#94A3B8"
              fontSize="10"
              textAnchor="end"
              fontFamily="JetBrains Mono, monospace"
            >
              Historical | Forecast ▸
            </text>
          </g>
        )}

        {/* Historical Solid + Forecast Dashed Lines per Company */}
        {geometry.companyShapes.map((cs) => (
          <g key={`lines-${cs.ticker}`}>
            {cs.histSegments.map((pts, sIdx) => (
              <polyline
                key={`${cs.ticker}-h-${sIdx}`}
                fill="none"
                stroke={cs.color}
                strokeWidth="2.1"
                points={pts}
              />
            ))}
            {cs.fcLine && (
              <polyline
                fill="none"
                stroke={cs.color}
                strokeWidth="2.3"
                strokeDasharray="5 4"
                points={cs.fcLine}
              />
            )}
            {cs.lastHistPt && anyForecastActive && (
              <circle
                cx={cs.lastHistPt.x}
                cy={cs.lastHistPt.y}
                r="2.8"
                fill="#080E1C"
                stroke={cs.color}
                strokeWidth="1.6"
              />
            )}
            {cs.endpointPt && (
              <circle
                cx={cs.endpointPt.x}
                cy={cs.endpointPt.y}
                r="4.2"
                fill={cs.color}
                stroke="#080E1C"
                strokeWidth="1.5"
              />
            )}
          </g>
        ))}

        {/* Direct Non-Overlapping Right-Edge Company Labels */}
        {geometry.rightLabels.map((lbl) => (
          <g key={`lbl-${lbl.ticker}`}>
            <line
              x1={lbl.sourceX}
              y1={lbl.sourceY}
              x2={SVG_W - PAD.right + 5}
              y2={lbl.y}
              stroke={lbl.color}
              strokeOpacity="0.45"
              strokeWidth="1"
            />
            <circle cx={SVG_W - PAD.right + 9} cy={lbl.y} r="3.2" fill={lbl.color} />
            <text
              x={SVG_W - PAD.right + 16}
              y={lbl.y + 3.5}
              fill={lbl.color}
              fontSize="10.5"
              fontWeight="600"
              fontFamily="JetBrains Mono, monospace"
            >
              {lbl.ticker}
              {lbl.displayVal !== null ? ` (${lbl.displayVal.toFixed(1)})` : ""}
            </text>
          </g>
        ))}

        {/* Hover Crosshair */}
        {isActivelyHovering && activeSlice && (
          <line
            x1={geometry.xAt(safeIdx)}
            x2={geometry.xAt(safeIdx)}
            y1={PAD.top}
            y2={SVG_H - PAD.bottom}
            stroke="#C6F36B"
            strokeOpacity="0.45"
            strokeDasharray="3 3"
          />
        )}

        {/* Continuous Date Ticks */}
        {geometry.xTickIndices.map((idx) => (
          <text
            key={`xt-${idx}`}
            x={geometry.xAt(idx)}
            y={SVG_H - 10}
            fill="#647D9E"
            fontSize="10"
            textAnchor="middle"
            fontFamily="JetBrains Mono, monospace"
          >
            {geometry.timeline[idx]?.date || ""}
          </text>
        ))}
      </svg>

      {/* Per-Company Partial Forecast Failures */}
      {forecastErrors.length > 0 && (
        <div className="wl-banner warning" role="alert">
          <strong>Forecast Unavailable:</strong>{" "}
          {forecastErrors.map((item) => `${item.ticker}: ${item.err}`).join(" | ")}
        </div>
      )}

      {/* Mandatory Model Transparency Breakdown & Disclaimer */}
      {anyForecastActive && (
        <>
          <div className="wl-muted" style={{ fontSize: "11.5px", display: "flex", flexDirection: "column", gap: "4px" }}>
            <div>
              <strong>Forecast Models ({activeHorizonObj.label} · {activeHorizonObj.sessions} sessions · 80% &amp; 95% Intervals):</strong>
            </div>
            {activeSeries
              .filter((ns) => Boolean(normalisedForecasts[ns.ticker]))
              .map((ns) => {
                const m = forecastsByTicker[ns.ticker]?.data?.method || {};
                const isMl = m.model_kind === "trained_ml";
                return (
                  <div key={`meta-${ns.ticker}`}>
                    <strong>{ns.ticker}</strong> ({ns.market}):{" "}
                    {isMl ? "Trained ML" : "Statistical Fallback"} ·{" "}
                    {m.method_name || m.method_id || "Model"} ({m.model_version || "v1.0"} ·{" "}
                    {m.prediction_method || "probabilistic"})
                    {!isMl && m.fallback_reason ? ` — Reason: ${m.fallback_reason}` : ""}
                  </div>
                );
              })}
          </div>
          <ForecastDisclaimer />
        </>
      )}
    </div>
  );
}
