import React, { useMemo, useRef, useState } from "react";
import {
  build90DayScenarioStressViewModel,
  buildCrossAgentConflictSummary,
  buildScenarioSeriesEnvelope,
  formatCurrencyPrice,
  formatCurrencyPriceDelta,
  formatPercentValue,
  formatScalarValue,
  formatUtcTimestamp,
  isFiniteNumber,
  resolveCalloutLabelPositions,
} from "../../utils/riskAnalysisHelpers";

const SVG_W = 1040;
const SVG_H = 440;
const PAD = { top: 28, right: 126, bottom: 58, left: 86 };
const PLOT_W = SVG_W - PAD.left - PAD.right;
const PLOT_H = SVG_H - PAD.top - PAD.bottom;

const SCENARIO_META = [
  { key: "bull", label: "Bull Case", fullLabel: "Bull Case (Upside)", field: "bull_price", color: "#22C55E", text: "#22C55E" },
  { key: "base", label: "Base Case", fullLabel: "Base Case (Expected Drift)", field: "base_price", color: "#3B82F6", text: "#93C5FD" },
  { key: "bear", label: "Bear Case", fullLabel: "Bear Case (Downside Stress Shock)", field: "bear_price", color: "#EF4444", text: "#EF4444" },
];

function formatShortDate(dateStr) {
  if (!dateStr || typeof dateStr !== "string") return "";
  const parsed = new Date(`${dateStr}T00:00:00Z`);
  if (Number.isNaN(parsed.getTime())) return dateStr;
  return parsed.toLocaleDateString("en-US", {
    month: "short",
    day: "2-digit",
    timeZone: "UTC",
  });
}

function formatAxisPrice(val, currency, market) {
  if (!isFiniteNumber(val)) return "";
  return formatCurrencyPrice(val, currency, market, 2);
}

function CrossAgentConflictPanel({
  conflict,
  onRunCrossAgentCheck,
  crossAgentLoading,
  crossAgentError,
}) {
  const showRunButton = typeof onRunCrossAgentCheck === "function";
  const buttonLabel = crossAgentLoading
    ? "Checking..."
    : conflict.completeness === "NO_UPSTREAM_AGENTS"
    ? "Run Cross-Agent Check"
    : "Refresh Check";

  return (
    <section
      className={`rx-conflict tone-${conflict.tone}`}
      aria-label="Cross-Agent Conflict Analysis"
    >
      <div className="rx-conflict-top">
        <div className="rx-conflict-title-group">
          <span className="rx-conflict-eyebrow">Cross-Agent Conflict Analysis</span>
          <div className="rx-conflict-status-line">
            <span className={`rx-status-pill ${conflict.tone}`}>
              {conflict.statusLabel}
            </span>
            <span className="rx-conflict-count">
              <strong>{conflict.challengeCount}</strong> evidence-backed challenge{conflict.challengeCount === 1 ? "" : "s"}
              {conflict.challengeCount > 0 && (
                <> ({conflict.highCount} high, {conflict.mediumCount} medium)</>
              )}
            </span>
          </div>
        </div>

        {showRunButton && (
          <button
            type="button"
            className="rx-btn-secondary"
            disabled={crossAgentLoading}
            onClick={onRunCrossAgentCheck}
          >
            {buttonLabel}
          </button>
        )}
      </div>

      {crossAgentError && (
        <div className="rx-conflict-err" role="alert">
          Cross-agent evaluation failed: {crossAgentError}
        </div>
      )}

      {conflict.conflictingAgents.length > 0 && (
        <div className="rx-agents-line">
          <span className="rx-agents-label">Agents:</span>
          {conflict.conflictingAgents.map((agent) => (
            <span key={agent} className="rx-agent-chip">
              {agent}
            </span>
          ))}
        </div>
      )}

      <p className="rx-conflict-text">
        {conflict.explanation}
        {conflict.additionalChallengeCount > 0 && (
          <span className="rx-conflict-more">
            {" "}
            +{conflict.additionalChallengeCount} additional challenge{conflict.additionalChallengeCount === 1 ? "" : "s"} in Advanced Risk Analysis &rarr; Devil&apos;s Advocate Evidence.
          </span>
        )}
      </p>

      {conflict.notices.length > 0 && (
        <div className="rx-missing-notices" role="status">
          <strong>Missing upstream data:</strong>
          <ul>
            {conflict.notices.map((msg, idx) => (
              <li key={idx}>{msg}</li>
            ))}
          </ul>
        </div>
      )}

      <div className="rx-conflict-foot">
        <span>Completeness: <strong>{conflict.completeness.replace(/_/g, " ")}</strong></span>
        {conflict.evaluatedAtUtc && (
          <span>Evaluated {formatUtcTimestamp(conflict.evaluatedAtUtc)}</span>
        )}
      </div>
    </section>
  );
}

function UncertaintyLimitationsDrawer({ disclaimer, open, onToggle }) {
  return (
    <div className="rx-drawer">
      <button
        type="button"
        className="rx-drawer-trigger"
        aria-expanded={open}
        onClick={onToggle}
      >
        <span>Uncertainty &amp; Limitations</span>
        <span className={`rx-chevron ${open ? "open" : ""}`} aria-hidden="true">&#9662;</span>
      </button>
      {open && (
        <div className="rx-drawer-panel">
          <ul className="rx-clean-list">
            <li>
              <strong>Illustrative parametric stress only:</strong> These 90-day paths are deterministic econometric stress calculations, not trained 90-day ML price predictions.
            </li>
            <li>
              <strong>Assumption sensitivity:</strong> Trajectories depend on historical drift shrinkage and conditional volatility (GJR-GARCH or EWMA fallback) assumptions; regime shifts can exceed this range.
            </li>
            <li>
              <strong>Data availability impacts:</strong> Missing market beta, benchmark overlap, or insufficient history may alter stress shocks or make scenarios unavailable.
            </li>
            <li>
              <strong>Not guaranteed outcomes:</strong> Scenario values are illustrative reference bounds, not guaranteed future prices or investment advice.
            </li>
          </ul>
          {disclaimer && <p className="rx-disclaimer-line">{disclaimer}</p>}
        </div>
      )}
    </div>
  );
}

function ScenarioStressChartBody({
  vm,
  visibleLines,
  setVisibleLines,
  showCorridor,
  setShowCorridor,
  assumptionsOpen,
  setAssumptionsOpen,
}) {
  const [hoverIdx, setHoverIdx] = useState(null);
  const [pointerActive, setPointerActive] = useState(false);
  const svgRef = useRef(null);

  const activeVisibleKeys = useMemo(
    () => SCENARIO_META.filter((s) => visibleLines[s.key]).map((s) => s.key),
    [visibleLines]
  );

  const geometry = useMemo(() => {
    const series = vm.series;
    const n = series.length;
    if (!n) return null;

    const envelope = buildScenarioSeriesEnvelope(series, activeVisibleKeys);
    if (!envelope) {
      return { emptyVisible: true, series, n };
    }

    const { minY, maxY, range } = envelope;
    const xAt = (idx) => (n <= 1 ? PAD.left + PLOT_W / 2 : PAD.left + (idx / (n - 1)) * PLOT_W);
    const yAt = (val) => PAD.top + PLOT_H - ((val - minY) / range) * PLOT_H;

    const bullPts = series.map((pt, i) => `${xAt(i).toFixed(2)},${yAt(pt.bull_price).toFixed(2)}`);
    const basePts = series.map((pt, i) => `${xAt(i).toFixed(2)},${yAt(pt.base_price).toFixed(2)}`);
    const bearPts = series.map((pt, i) => `${xAt(i).toFixed(2)},${yAt(pt.bear_price).toFixed(2)}`);

    const bearRevPts = [...bearPts].reverse();
    const corridorPolygon = [...bullPts, ...bearRevPts].join(" ");

    const yTicks = Array.from({ length: 5 }, (_, k) => {
      const val = minY + (k / 4) * range;
      return { val, y: yAt(val) };
    });

    const xTickIndices = Array.from(
      new Set([0, Math.floor((n - 1) * 0.25), Math.floor((n - 1) * 0.5), Math.floor((n - 1) * 0.75), n - 1])
    );
    const xTicks = xTickIndices.map((idx) => ({
      idx,
      x: xAt(idx),
      label:
        idx === 0
          ? `${formatShortDate(series[idx].date)} (Start)`
          : idx === n - 1
          ? `${formatShortDate(series[idx].date)} (+${vm.horizon_calendar_days}d)`
          : formatShortDate(series[idx].date),
    }));

    const startY =
      isFiniteNumber(vm.base_price) && vm.base_price >= minY && vm.base_price <= maxY
        ? yAt(vm.base_price)
        : null;

    const lastPt = series[n - 1];
    const lastX = xAt(n - 1);
    const rawEndMarkers = SCENARIO_META.filter((s) => visibleLines[s.key]).map((s) => ({
      key: s.key,
      color: s.color,
      text: s.text,
      price: lastPt[s.field],
      y: yAt(lastPt[s.field]),
      x: lastX,
    }));
    const endMarkers = resolveCalloutLabelPositions(rawEndMarkers, 24, PAD.top + 10, SVG_H - PAD.bottom - 10);

    // Faint gradient area fill ONLY for Base scenario
    const bottomY = SVG_H - PAD.bottom;
    const baseAreaPolygon = visibleLines.base
      ? `${basePts.join(" ")} ${xAt(n - 1).toFixed(2)},${bottomY.toFixed(2)} ${xAt(0).toFixed(2)},${bottomY.toFixed(2)}`
      : null;

    return {
      emptyVisible: false,
      series,
      n,
      xAt,
      yAt,
      startY,
      linesByKey: {
        bull: bullPts.join(" "),
        base: basePts.join(" "),
        bear: bearPts.join(" "),
      },
      corridorPolygon,
      baseAreaPolygon,
      yTicks,
      xTicks,
      endMarkers,
    };
  }, [vm, activeVisibleKeys, visibleLines]);

  const activeIdx =
    geometry && hoverIdx !== null && hoverIdx >= 0 && hoverIdx < geometry.n
      ? hoverIdx
      : geometry
      ? geometry.n - 1
      : null;

  const activePoint = geometry && activeIdx !== null ? geometry.series[activeIdx] : null;
  const pctAtActive = (val) =>
    vm.base_price > 0 && isFiniteNumber(val) ? ((val / vm.base_price) - 1) * 100 : null;

  const updateIndexFromClientX = (clientX) => {
    if (!geometry || geometry.emptyVisible || !svgRef.current) return;
    const rect = svgRef.current.getBoundingClientRect();
    if (!rect || rect.width <= 0) return;
    const svgX = ((clientX - rect.left) / rect.width) * SVG_W;
    const ratio = (svgX - PAD.left) / PLOT_W;
    const idx = Math.max(0, Math.min(geometry.n - 1, Math.round(ratio * (geometry.n - 1))));
    setHoverIdx(idx);
    setPointerActive(true);
  };

  const handlePointerMove = (e) => updateIndexFromClientX(e.clientX);
  const handleTouchMove = (e) => {
    if (e.touches && e.touches[0]) {
      updateIndexFromClientX(e.touches[0].clientX);
    }
  };
  const handleLeave = () => {
    setHoverIdx(null);
    setPointerActive(false);
  };

  const handleKeyDown = (e) => {
    if (!geometry || geometry.emptyVisible) return;
    const current = activeIdx !== null ? activeIdx : geometry.n - 1;
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      setHoverIdx(Math.max(0, current - 1));
      setPointerActive(true);
    } else if (e.key === "ArrowRight") {
      e.preventDefault();
      setHoverIdx(Math.min(geometry.n - 1, current + 1));
      setPointerActive(true);
    } else if (e.key === "Home") {
      e.preventDefault();
      setHoverIdx(0);
      setPointerActive(true);
    } else if (e.key === "End") {
      e.preventDefault();
      setHoverIdx(geometry.n - 1);
      setPointerActive(true);
    } else if (e.key === "Escape") {
      e.preventDefault();
      handleLeave();
    }
  };

  const toggleScenario = (key) => {
    setVisibleLines((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const bothOuterVisible = visibleLines.bull && visibleLines.bear;
  const corridorRendered = bothOuterVisible && showCorridor;
  const assump = vm.assumptions || {};

  const tooltipStyle = useMemo(() => {
    if (!geometry || geometry.emptyVisible || activeIdx === null || !pointerActive) return null;
    const xPct = (geometry.xAt(activeIdx) / SVG_W) * 100;
    const flipLeft = xPct > 58;
    const horizStyle = flipLeft
      ? { right: `${Math.max(3, 100 - xPct + 1.8)}%` }
      : { left: `${Math.min(72, xPct + 1.8)}%` };
    const startIsUpperHalf = geometry.startY !== null && geometry.startY < PAD.top + PLOT_H * 0.48;
    const vertStyle = startIsUpperHalf ? { bottom: "68px" } : { top: "14px" };
    return { ...horizStyle, ...vertStyle };
  }, [geometry, activeIdx, pointerActive]);

  const sessionLabel = (pt) => {
    if (!pt) return "";
    if (pt.session_index === 0) return "Latest Close · Day 0";
    return `Session +${pt.session_index} / ${vm.horizon_trading_sessions}`;
  };

  return (
    <div className="rx-scen-body">
      {/* Compact 1-row Scenario Summary with single subtle colour cue per scenario */}
      <div className="rx-scen-summary-row">
        {vm.cards.map((card) => {
          const isVisible = Boolean(visibleLines[card.key]);
          const pctTxt = formatPercentValue(card.pct_change, 2, true);
          const priceTxt = formatCurrencyPrice(card.ending_price, vm.currency, vm.market);
          const deltaTxt = formatCurrencyPriceDelta(card.ending_price, vm.base_price, vm.currency, vm.market);
          return (
            <article
              key={card.key}
              className={`rx-scen-card tone-${card.tone} ${isVisible ? "" : "is-hidden"}`}
              title={card.methodology_note || card.subtitle}
            >
              <div className="rx-scen-card-head">
                <span className="rx-scen-label">
                  <i className={`rx-scen-dot tone-${card.tone}`} aria-hidden="true" />
                  {card.label}
                </span>
                <span className={`rx-scen-pct tone-${card.tone}`}>{pctTxt}</span>
              </div>
              <div className="rx-scen-price-line">
                <strong className="rx-scen-price">{priceTxt}</strong>
                <span className="rx-scen-delta">{deltaTxt}</span>
                {!isVisible && <span className="rx-hidden-note">Hidden on chart</span>}
              </div>
            </article>
          );
        })}
      </div>

      {/* Spacious Interactive Chart Surface */}
      <div className="rx-chart-shell">
        <div className="rx-chart-toolbar">
          <div className="rx-legend" role="group" aria-label="Toggle 90-Day scenario trajectories">
            {SCENARIO_META.map((item) => {
              const active = Boolean(visibleLines[item.key]);
              return (
                <button
                  key={item.key}
                  type="button"
                  aria-pressed={active}
                  className={`rx-legend-btn tone-${item.key} ${active ? "active" : "inactive"}`}
                  onClick={() => toggleScenario(item.key)}
                  title={active ? `Hide ${item.fullLabel}` : `Show ${item.fullLabel}`}
                >
                  <i className="rx-legend-line" style={{ background: item.color }} />
                  <span>{item.fullLabel}</span>
                </button>
              );
            })}
            <button
              type="button"
              aria-pressed={corridorRendered}
              disabled={!bothOuterVisible}
              className={`rx-legend-btn tone-band ${corridorRendered ? "active" : "inactive"}`}
              onClick={() => setShowCorridor((prev) => !prev)}
              title="Toggle shaded dispersion corridor between Bull and Bear scenarios"
            >
              <i className="rx-legend-band" />
              <span>Dispersion Band</span>
            </button>
          </div>

          <div className="rx-basis-meta">
            <span>Vol: <strong>{vm.volatility_basis}</strong></span>
            <span className="rx-meta-sep">&middot;</span>
            <span>Drift: <strong className="rx-mono">{formatPercentValue(assump.base_annualized_drift_pct, 2, true)}/yr</strong></span>
          </div>
        </div>

        {/* Synchronized Selected-Date Readout */}
        {activePoint && (
          <div className="rx-readout-strip" aria-live="polite">
            <span className="rx-ro-date">
              <strong>{activePoint.date}</strong>{" "}
              <em>({sessionLabel(activePoint)})</em>
            </span>
            <div className="rx-ro-values">
              {SCENARIO_META.map((item) => {
                const price = activePoint[item.field];
                const pct = pctAtActive(price);
                const isVis = Boolean(visibleLines[item.key]);
                return (
                  <span key={item.key} className={`rx-ro-item tone-${item.key} ${isVis ? "" : "is-muted"}`}>
                    <i style={{ background: item.color }} />
                    <span>{item.label}</span>
                    <strong className="rx-mono">{formatCurrencyPrice(price, vm.currency, vm.market)}</strong>
                    <em className="rx-mono">{formatPercentValue(pct, 2, true)}</em>
                  </span>
                );
              })}
            </div>
            {!pointerActive && (
              <span className="rx-ro-hint">Hover or use &larr;/&rarr; keys</span>
            )}
          </div>
        )}

        {/* Interactive SVG Canvas */}
        {geometry && geometry.emptyVisible ? (
          <div className="rx-empty-chart" role="status">
            <p>All scenario lines are hidden.</p>
            <button
              type="button"
              className="rx-ghost-btn"
              onClick={() => setVisibleLines({ bull: true, base: true, bear: true })}
            >
              Show All Scenarios
            </button>
          </div>
        ) : (
          geometry && (
            <div className="rx-canvas-wrap">
              <svg
                ref={svgRef}
                viewBox={`0 0 ${SVG_W} ${SVG_H}`}
                className="rx-scen-svg"
                tabIndex={0}
                role="img"
                aria-label={`90-day Bull, Base, and Bear parametric stress chart for ${vm.symbol || "stock"}. Use left and right arrow keys to inspect dates.`}
                onPointerMove={handlePointerMove}
                onTouchStart={handleTouchMove}
                onTouchMove={handleTouchMove}
                onPointerLeave={handleLeave}
                onBlur={handleLeave}
                onKeyDown={handleKeyDown}
              >
                <defs>
                  <linearGradient id="stocklyBaseArea" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#3B82F6" stopOpacity="0.16" />
                    <stop offset="100%" stopColor="#3B82F6" stopOpacity="0" />
                  </linearGradient>
                  <linearGradient id="stocklyNeutralBand" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#9CA3AF" stopOpacity="0.08" />
                    <stop offset="100%" stopColor="#9CA3AF" stopOpacity="0.04" />
                  </linearGradient>
                </defs>

                {/* Horizontal Y Grid & Currency Axis */}
                {geometry.yTicks.map((t, idx) => (
                  <g key={`y-${idx}`}>
                    <line
                      x1={PAD.left}
                      x2={SVG_W - PAD.right}
                      y1={t.y}
                      y2={t.y}
                      stroke="#1F2937"
                      strokeWidth="1"
                    />
                    <text x={PAD.left - 12} y={t.y + 4} textAnchor="end" className="rx-axis-txt">
                      {formatAxisPrice(t.val, vm.currency, vm.market)}
                    </text>
                  </g>
                ))}

                {/* X Axis Baseline & Date Ticks */}
                <line
                  x1={PAD.left}
                  x2={SVG_W - PAD.right}
                  y1={SVG_H - PAD.bottom}
                  y2={SVG_H - PAD.bottom}
                  stroke="#1F2937"
                />
                {geometry.xTicks.map((t) => (
                  <g key={`x-${t.idx}`}>
                    <line
                      x1={t.x}
                      x2={t.x}
                      y1={PAD.top}
                      y2={SVG_H - PAD.bottom}
                      stroke="#1F2937"
                      strokeOpacity="0.55"
                      strokeDasharray="3 5"
                    />
                    <text
                      x={t.x}
                      y={SVG_H - 12}
                      textAnchor={t.idx === 0 ? "start" : t.idx === geometry.n - 1 ? "end" : "middle"}
                      className="rx-axis-txt"
                    >
                      {t.label}
                    </text>
                  </g>
                ))}

                {/* Starting Price Reference Baseline */}
                {geometry.startY !== null && (() => {
                  const startTxt = `Start ${formatCurrencyPrice(vm.base_price, vm.currency, vm.market)}`;
                  const startPillW = Math.max(106, startTxt.length * 6.5 + 14);
                  const pillBelow = geometry.startY - 20 < 4;
                  const pillY = pillBelow ? geometry.startY + 5 : geometry.startY - 20;
                  const placePillOnRight = pointerActive && activeIdx !== null && activeIdx < geometry.n * 0.42;
                  const pillX = placePillOnRight
                    ? SVG_W - PAD.right - startPillW - 6
                    : PAD.left + 6;
                  return (
                    <g>
                      <line
                        x1={PAD.left}
                        x2={SVG_W - PAD.right}
                        y1={geometry.startY}
                        y2={geometry.startY}
                        stroke="#4B5563"
                        strokeWidth="1"
                        strokeDasharray="4 4"
                      />
                      <rect
                        x={pillX}
                        y={pillY}
                        width={startPillW}
                        height={18}
                        rx={4}
                        fill="#0B1220"
                        stroke="#1F2937"
                        strokeWidth="1"
                      />
                      <text x={pillX + 7} y={pillY + 12.5} className="rx-start-txt">
                        {startTxt}
                      </text>
                    </g>
                  );
                })()}

                {/* Optional Dispersion Band (off by default to keep Base fill clean) */}
                {corridorRendered && (
                  <polygon
                    points={geometry.corridorPolygon}
                    fill="url(#stocklyNeutralBand)"
                    className="rx-line-fade"
                  />
                )}

                {/* Faint Gradient Fill ONLY for Base Scenario */}
                {geometry.baseAreaPolygon && (
                  <polygon
                    points={geometry.baseAreaPolygon}
                    fill="url(#stocklyBaseArea)"
                  />
                )}

                {/* Clean Thin Scenario Lines */}
                {visibleLines.bear && (
                  <polyline
                    fill="none"
                    stroke="#EF4444"
                    strokeWidth="1.8"
                    strokeOpacity="0.9"
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={geometry.linesByKey.bear}
                    className="rx-line-fade"
                  />
                )}
                {visibleLines.base && (
                  <polyline
                    fill="none"
                    stroke="#3B82F6"
                    strokeWidth="2"
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={geometry.linesByKey.base}
                    className="rx-line-fade"
                  />
                )}
                {visibleLines.bull && (
                  <polyline
                    fill="none"
                    stroke="#22C55E"
                    strokeWidth="1.8"
                    strokeOpacity="0.9"
                    strokeLinejoin="round"
                    strokeLinecap="round"
                    points={geometry.linesByKey.bull}
                    className="rx-line-fade"
                  />
                )}

                {/* Right-Axis End-of-Line Price Callouts */}
                {geometry.endMarkers.map((m) => {
                  const endTxt = formatCurrencyPrice(m.price, vm.currency, vm.market);
                  const pillW = Math.min(PAD.right - 14, Math.max(88, endTxt.length * 6.8 + 14));
                  const pillX = m.x + 12;
                  return (
                    <g key={`end-${m.key}`}>
                      <line x1={m.x + 3} x2={pillX} y1={m.y} y2={m.labelY} stroke="#374151" strokeWidth="1" />
                      <rect
                        x={pillX}
                        y={m.labelY - 11}
                        width={pillW}
                        height={22}
                        rx={4}
                        fill="#0B1220"
                        stroke="#1F2937"
                        strokeWidth="1"
                      />
                      <text x={pillX + pillW / 2} y={m.labelY + 3.5} textAnchor="middle" fill="#E5E7EB" className="rx-end-txt">
                        {endTxt}
                      </text>
                    </g>
                  );
                })}

                {/* Crosshair & Active Data Points */}
                {activeIdx !== null && activePoint && (
                  <g>
                    <line
                      x1={geometry.xAt(activeIdx)}
                      x2={geometry.xAt(activeIdx)}
                      y1={PAD.top}
                      y2={SVG_H - PAD.bottom}
                      stroke={pointerActive ? "#4B5563" : "#374151"}
                      strokeWidth="1"
                      strokeDasharray="3 3"
                    />
                    {SCENARIO_META.filter((s) => visibleLines[s.key]).map((s) => {
                      const cx = geometry.xAt(activeIdx);
                      const cy = geometry.yAt(activePoint[s.field]);
                      return (
                        <g key={`dot-${s.key}`}>
                          <circle cx={cx} cy={cy} r={pointerActive ? "6.5" : "4.5"} fill={s.color} opacity="0.2" />
                          <circle cx={cx} cy={cy} r="3.5" fill={s.color} stroke="#111827" strokeWidth="1.5" />
                        </g>
                      );
                    })}
                    {pointerActive && (
                      <g>
                        <rect
                          x={Math.max(PAD.left, Math.min(SVG_W - PAD.right - 80, geometry.xAt(activeIdx) - 40))}
                          y={SVG_H - PAD.bottom + 6}
                          width={80}
                          height={20}
                          rx={4}
                          fill="#111827"
                          stroke="#3B82F6"
                          strokeWidth="1"
                        />
                        <text
                          x={Math.max(PAD.left + 40, Math.min(SVG_W - PAD.right - 40, geometry.xAt(activeIdx)))}
                          y={SVG_H - PAD.bottom + 19.5}
                          textAnchor="middle"
                          fill="#E5E7EB"
                          className="rx-xpill-txt"
                        >
                          {formatShortDate(activePoint.date)}
                        </text>
                      </g>
                    )}
                  </g>
                )}
              </svg>

              {/* Clean Floating Tooltip (Desktop) */}
              {pointerActive && activePoint && tooltipStyle && (
                <div className="rx-floating-tt" style={tooltipStyle} role="tooltip">
                  <div className="rx-ftt-head">
                    <strong>{activePoint.date}</strong>
                    <span>{sessionLabel(activePoint)}</span>
                  </div>
                  <div className="rx-ftt-rows">
                    {SCENARIO_META.filter((s) => visibleLines[s.key]).map((s) => {
                      const price = activePoint[s.field];
                      return (
                        <div key={s.key} className={`rx-ftt-row tone-${s.key}`}>
                          <span className="rx-ftt-name">
                            <i style={{ background: s.color }} />
                            {s.label}
                          </span>
                          <span className="rx-ftt-val rx-mono">
                            <strong>{formatCurrencyPrice(price, vm.currency, vm.market)}</strong>
                            <em>
                              {formatPercentValue(pctAtActive(price), 2, true)} ({formatCurrencyPriceDelta(price, vm.base_price, vm.currency, vm.market)})
                            </em>
                          </span>
                        </div>
                      );
                    })}
                  </div>
                </div>
              )}
            </div>
          )
        )}

        {geometry && !geometry.emptyVisible && (
          <p className="rx-mobile-swipe-hint">
            Swipe chart horizontally to inspect the full 90-day path &rarr;
          </p>
        )}

        {/* Concise Disclosure + Collapsed Detailed Model Assumptions */}
        <div className="rx-chart-footer">
          <div className="rx-disclosure-row">
            <p className="rx-short-disclosure">
              Non-ML parametric stress simulation anchored at{" "}
              <span className="rx-mono">{formatCurrencyPrice(vm.base_price, vm.currency, vm.market)}</span> ({vm.base_date}). Not a trained 90-day ML forecast.
            </p>
            <button
              type="button"
              className="rx-inline-toggle"
              aria-expanded={assumptionsOpen}
              onClick={() => setAssumptionsOpen((prev) => !prev)}
            >
              <span>{assumptionsOpen ? "Hide Detailed Assumptions" : "Detailed Model Assumptions"}</span>
              <span className={`rx-chevron ${assumptionsOpen ? "open" : ""}`} aria-hidden="true">&#9662;</span>
            </button>
          </div>

          {assumptionsOpen && (
            <div className="rx-assumptions-drawer">
              <div className="rx-assump-grid">
                <div><span>Model Classification</span><strong>Parametric Stress (Non-ML)</strong></div>
                <div><span>Horizon</span><strong>{vm.horizon_calendar_days} days ({vm.horizon_trading_sessions} sessions)</strong></div>
                <div><span>Drift Shrinkage Factor</span><strong>{formatScalarValue(assump.drift_shrinkage_factor, 2)}x</strong></div>
                <div><span>Base Daily Drift</span><strong>{formatPercentValue(assump.base_daily_drift_pct, 4, true)}</strong></div>
                <div><span>Base Annualized Drift</span><strong>{formatPercentValue(assump.base_annualized_drift_pct, 2, true)}</strong></div>
                <div><span>Volatility Model</span><strong>{assump.volatility_model || vm.volatility_basis || "Unavailable"}</strong></div>
                <div><span>Trailing EWMA Vol (Ann.)</span><strong>{formatPercentValue(assump.trailing_ewma_ann_pct)}</strong></div>
                <div><span>90D End Cond. Vol (Ann.)</span><strong>{formatPercentValue(assump.horizon_end_cond_vol_ann_pct)}</strong></div>
                <div><span>Bull Multiplier</span><strong>+{formatScalarValue(assump.bull_sigma_multiplier, 1)}&sigma;</strong></div>
                <div><span>Bear Vol Multiplier</span><strong>{formatScalarValue(assump.bear_vol_multiplier, 1)}x</strong></div>
                <div>
                  <span>Beta Shock Input</span>
                  <strong>
                    {isFiniteNumber(assump.beta_value_used)
                      ? `${assump.beta_metric_used || "beta"}=${formatScalarValue(assump.beta_value_used, 2)} (${formatPercentValue(assump.broad_market_shock_applied_pct, 1)} mkt)`
                      : "Unavailable (stressed vol fallback)"}
                  </strong>
                </div>
              </div>
              <div className="rx-assump-notes">
                {vm.cards.map((c) => (
                  <p key={c.key} className="rx-disclaimer-line">
                    <strong>{c.label}:</strong> {c.methodology_note || c.subtitle}
                  </p>
                ))}
              </div>
              <p className="rx-disclaimer-line">{vm.disclaimer}</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

/**
 * Alternative Scenario Stress Analysis (90-Day)
 * Main visual centerpiece of the Risk Analysis page.
 */
export default function ScenarioStressChart90D({
  riskData,
  onRunCrossAgentCheck,
  crossAgentLoading = false,
  crossAgentError = "",
}) {
  const vm = useMemo(() => build90DayScenarioStressViewModel(riskData), [riskData]);
  const conflict = useMemo(() => buildCrossAgentConflictSummary(riskData), [riskData]);

  const [visibleLines, setVisibleLines] = useState({ bull: true, base: true, bear: true });
  const [showCorridor, setShowCorridor] = useState(false);
  const [assumptionsOpen, setAssumptionsOpen] = useState(false);
  const [limitationsOpen, setLimitationsOpen] = useState(false);

  if (!vm.available) {
    return (
      <section className="rx-scen-section" aria-label="Alternative Scenario Stress Analysis (90-Day)">
        <div className="rx-scen-header">
          <div>
            <h2>Alternative Scenario Stress Analysis (90-Day)</h2>
            <p className="rx-scen-subtitle">Illustrative parametric price stress paths</p>
          </div>
          <span className="rx-nonml-tag">{vm.label}</span>
        </div>
        <div className="rx-notice-inline" role="status">
          <strong>90-Day Scenario Stress Unavailable:</strong> {vm.reason}
        </div>
        {riskData && (
          <CrossAgentConflictPanel
            conflict={conflict}
            onRunCrossAgentCheck={onRunCrossAgentCheck}
            crossAgentLoading={crossAgentLoading}
            crossAgentError={crossAgentError}
          />
        )}
        <UncertaintyLimitationsDrawer
          disclaimer={vm.disclaimer}
          open={limitationsOpen}
          onToggle={() => setLimitationsOpen((prev) => !prev)}
        />
      </section>
    );
  }

  const stockKey = `${vm.symbol || "stock"}::${vm.base_date}::${vm.horizon_trading_sessions}::${vm.series.length}`;

  return (
    <section className="rx-scen-section" aria-label="Alternative Scenario Stress Analysis (90-Day)">
      <div className="rx-scen-header">
        <div>
          <h2>Alternative Scenario Stress Analysis (90-Day)</h2>
          <p className="rx-scen-subtitle">
            {vm.horizon_calendar_days} calendar days ({vm.horizon_trading_sessions} sessions) &middot; Start{" "}
            <strong className="rx-mono">{formatCurrencyPrice(vm.base_price, vm.currency, vm.market)}</strong> ({vm.base_date})
          </p>
        </div>
        <span className="rx-nonml-tag" title="Parametric econometric stress simulation, NOT a trained 90-day ML model">
          {vm.label}
        </span>
      </div>

      <ScenarioStressChartBody
        key={stockKey}
        vm={vm}
        visibleLines={visibleLines}
        setVisibleLines={setVisibleLines}
        showCorridor={showCorridor}
        setShowCorridor={setShowCorridor}
        assumptionsOpen={assumptionsOpen}
        setAssumptionsOpen={setAssumptionsOpen}
      />

      <CrossAgentConflictPanel
        conflict={conflict}
        onRunCrossAgentCheck={onRunCrossAgentCheck}
        crossAgentLoading={crossAgentLoading}
        crossAgentError={crossAgentError}
      />

      <UncertaintyLimitationsDrawer
        disclaimer={vm.disclaimer}
        open={limitationsOpen}
        onToggle={() => setLimitationsOpen((prev) => !prev)}
      />
    </section>
  );
}
