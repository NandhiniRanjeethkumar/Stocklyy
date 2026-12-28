import React, { useMemo, useState } from "react";
import { resolveNextSentimentFilter } from "../../utils/newsSentimentHelpers";

const RADIUS = 52;
const CIRCUMFERENCE = 2 * Math.PI * RADIUS;

function buildDoughnutArcs(segments, total) {
  if (total <= 0) return [];
  let cumulativeRatio = 0;
  const result = [];
  for (const seg of segments) {
    if (seg.count <= 0) continue;
    const dashLength = seg.ratio * CIRCUMFERENCE;
    const dashOffset = -cumulativeRatio * CIRCUMFERENCE;
    cumulativeRatio += seg.ratio;
    result.push({
      ...seg,
      dashArray: `${dashLength} ${CIRCUMFERENCE}`,
      dashOffset,
    });
  }
  return result;
}

export default function SentimentDoughnutChart({
  title,
  breakdown,
  activeFilter = "ALL",
  onSelectFilter,
}) {
  const [hoveredKey, setHoveredKey] = useState(null);

  const total = breakdown?.total || 0;
  const segments = useMemo(
    () => (Array.isArray(breakdown?.segments) ? breakdown.segments : []),
    [breakdown]
  );

  const arcs = useMemo(
    () => buildDoughnutArcs(segments, total),
    [segments, total]
  );

  const hoveredSeg = hoveredKey
    ? segments.find((s) => s.key === hoveredKey) || null
    : null;
  const activeSeg =
    activeFilter !== "ALL"
      ? segments.find((s) => s.key === activeFilter) || null
      : null;

  const focusSeg = hoveredSeg || activeSeg;

  const handleToggle = (key) => {
    if (!onSelectFilter || total === 0) return;
    onSelectFilter(resolveNextSentimentFilter(activeFilter, key, total));
  };

  return (
    <div className="ns-chart-panel" aria-label={title}>
      <div className="ns-chart-header">
        <h3>{title}</h3>
        {activeFilter !== "ALL" && onSelectFilter ? (
          <button
            type="button"
            className="ns-chart-reset"
            onClick={() => onSelectFilter("ALL")}
          >
            Reset ({activeSeg?.label || activeFilter})
          </button>
        ) : focusSeg && total > 0 ? (
          <span className="ns-chart-tooltip" role="status">
            {focusSeg.label}: {focusSeg.count} ({focusSeg.pct}%)
          </span>
        ) : null}
      </div>

      <div className="ns-chart-body">
        <div className="ns-doughnut-wrap">
          <svg
            viewBox="0 0 140 140"
            className="ns-doughnut-svg"
            role="img"
            aria-label={`${title}: ${total} total items`}
          >
            <g transform="rotate(-90 70 70)">
              {/* Track ring */}
              <circle
                cx="70"
                cy="70"
                r={RADIUS}
                fill="none"
                stroke="rgba(148, 163, 184, 0.14)"
                strokeWidth="18"
              />

              {arcs.map((arc) => {
                const isSelected = activeFilter === arc.key;
                const isDimmed = activeFilter !== "ALL" && !isSelected;
                const isHovered = hoveredKey === arc.key;
                return (
                  <circle
                    key={arc.key}
                    cx="70"
                    cy="70"
                    r={RADIUS}
                    fill="none"
                    stroke={arc.color}
                    strokeWidth={isSelected || isHovered ? 22 : 18}
                    strokeDasharray={arc.dashArray}
                    strokeDashoffset={arc.dashOffset}
                    opacity={isDimmed ? 0.3 : 1}
                    className="ns-doughnut-slice"
                    role="button"
                    tabIndex={0}
                    aria-label={`${arc.label}: ${arc.count} (${arc.pct}%)`}
                    onClick={() => handleToggle(arc.key)}
                    onMouseEnter={() => setHoveredKey(arc.key)}
                    onMouseLeave={() => setHoveredKey(null)}
                    onFocus={() => setHoveredKey(arc.key)}
                    onBlur={() => setHoveredKey(null)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" || e.key === " ") {
                        e.preventDefault();
                        handleToggle(arc.key);
                      }
                    }}
                  >
                    <title>{`${arc.label}: ${arc.count} (${arc.pct}%)`}</title>
                  </circle>
                );
              })}
            </g>
          </svg>

          <div className="ns-doughnut-center" aria-hidden="true">
            <span className="ns-doughnut-total">{total}</span>
            <span className="ns-doughnut-sublabel">
              {total === 0 ? "No items" : total === 1 ? "item" : "items"}
            </span>
          </div>
        </div>

        <div className="ns-chart-legend" role="group" aria-label={`${title} breakdown`}>
          {segments.map((seg) => {
            const isActive = activeFilter === seg.key;
            const pctText = seg.pct === null ? "—" : `${seg.pct}%`;
            return (
              <button
                key={seg.key}
                type="button"
                disabled={total === 0}
                aria-pressed={isActive}
                className={`ns-legend-item ${isActive ? "active" : ""}`}
                onClick={() => handleToggle(seg.key)}
                onMouseEnter={() => total > 0 && setHoveredKey(seg.key)}
                onMouseLeave={() => setHoveredKey(null)}
                title={
                  total > 0
                    ? `${seg.label}: ${seg.count} items (${pctText}) — click to filter`
                    : "No classified items available"
                }
              >
                <span className="ns-legend-left">
                  <span
                    className="ns-legend-swatch"
                    style={{ backgroundColor: seg.color }}
                    aria-hidden="true"
                  />
                  <span className="ns-legend-label">{seg.label}</span>
                </span>
                <span className="ns-legend-values">
                  <strong className="ns-legend-count">{seg.count}</strong>
                  <span className="ns-legend-pct">{pctText}</span>
                </span>
              </button>
            );
          })}

          {total === 0 ? (
            <p className="ns-chart-empty-note">No classified items in this window.</p>
          ) : null}
        </div>
      </div>
    </div>
  );
}
