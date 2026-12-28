import React from "react";
import type { SupervisorOrchestration } from "../types";

export interface ReportChartsData {
  agent_scores?: Record<string, number>;
  sentiment_counts?: { positive: number; neutral: number; negative: number } | null;
  ml_probabilities?: { upward: number; mixed: number; downward: number } | null;
  price_series?: Array<{ date: string; close: number }>;
  drawdown_series?: Array<{ date: string; drawdown: number }>;
}

interface PieSlice {
  label: string;
  value: number;
  color: string;
}

function DonutPieCard({
  title,
  slices,
  centerLabel,
}: {
  title: string;
  slices: PieSlice[];
  centerLabel?: string;
}) {
  const total = slices.reduce((acc, s) => acc + Math.max(0, s.value), 0);
  if (total <= 0) return null;

  const r = 34;
  const cx = 44;
  const cy = 44;
  const circ = 2 * Math.PI * r;
  let offset = 0;

  return (
    <div className="report-visual-card">
      <h5 className="report-visual-title">{title}</h5>
      <div className="report-pie-wrap">
        <svg viewBox="0 0 88 88" className="report-pie-svg" aria-label={title}>
          <circle cx={cx} cy={cy} r={r} fill="none" stroke="rgba(148,163,184,0.16)" strokeWidth="14" />
          {slices.map((s) => {
            const v = Math.max(0, s.value);
            if (v <= 0) return null;
            const seg = (v / total) * circ;
            const dash = `${seg} ${circ - seg}`;
            const curOffset = -offset;
            offset += seg;
            return (
              <circle
                key={s.label}
                cx={cx}
                cy={cy}
                r={r}
                fill="none"
                stroke={s.color}
                strokeWidth="14"
                strokeDasharray={dash}
                strokeDashoffset={curOffset}
                transform={`rotate(-90 ${cx} ${cy})`}
              />
            );
          })}
          {centerLabel && (
            <text x={cx} y={cy + 3} textAnchor="middle" className="report-pie-center-text">
              {centerLabel}
            </text>
          )}
        </svg>

        <ul className="report-pie-legend">
          {slices.map((s) => {
            const pct = (Math.max(0, s.value) / total) * 100;
            const valFmt = s.value >= 1 && Number.isInteger(s.value) ? `${s.value}` : `${pct.toFixed(1)}%`;
            return (
              <li key={s.label}>
                <span className="legend-dot" style={{ background: s.color }} />
                <span className="legend-name">{s.label}</span>
                <strong className="legend-val">
                  {pct.toFixed(1)}% ({valFmt})
                </strong>
              </li>
            );
          })}
        </ul>
      </div>
    </div>
  );
}

function AgentScoresBarCard({ scores }: { scores: Record<string, number> }) {
  const ordered = ["Technical", "Fundamentals", "Sentiment", "Risk"].filter((k) => scores[k] != null);
  if (ordered.length === 0) return null;

  return (
    <div className="report-visual-card">
      <h5 className="report-visual-title">Agent Signal Scores (-1.0 to +1.0)</h5>
      <div className="report-bars-list">
        {ordered.map((agent) => {
          const val = Math.max(-1, Math.min(1, Number(scores[agent])));
          const widthPct = Math.abs(val) * 50;
          const leftPct = val >= 0 ? 50 : 50 - widthPct;
          return (
            <div key={agent} className="report-bar-row">
              <span className="report-bar-label">{agent}</span>
              <div className="report-bar-track">
                <div className="report-bar-zero" />
                <div
                  className={`report-bar-fill ${val >= 0 ? "pos" : "neg"}`}
                  style={{ left: `${leftPct}%`, width: `${Math.max(2, widthPct)}%` }}
                />
              </div>
              <span className={`report-bar-score ${val >= 0 ? "val-pos" : "val-neg"}`}>
                {val >= 0 ? "+" : ""}
                {val.toFixed(2)}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function MiniSeriesCard({
  title,
  points,
  stroke,
  fill,
  isPct = false,
  sym = "$",
}: {
  title: string;
  points: Array<{ date: string; value: number }>;
  stroke: string;
  fill: string;
  isPct?: boolean;
  sym?: string;
}) {
  if (points.length < 2) return null;

  const w = 320;
  const h = 115;
  const padL = 36;
  const padR = 10;
  const padT = 10;
  const padB = 20;
  const plotW = w - padL - padR;
  const plotH = h - padT - padB;

  const vals = points.map((p) => p.value);
  const minV = isPct ? Math.min(-0.02, ...vals) : Math.min(...vals);
  const maxV = isPct ? Math.max(0, ...vals) : Math.max(...vals);
  const span = Math.max(1e-6, maxV - minV);

  const xAt = (i: number) => padL + (i / Math.max(1, points.length - 1)) * plotW;
  const yAt = (v: number) => padT + (1 - (v - minV) / span) * plotH;

  const linePath = points
    .map((p, i) => `${i === 0 ? "M" : "L"} ${xAt(i).toFixed(1)} ${yAt(p.value).toFixed(1)}`)
    .join(" ");
  const baseY = isPct ? yAt(0) : padT + plotH;
  const areaPath = `${linePath} L ${xAt(points.length - 1).toFixed(1)} ${baseY.toFixed(1)} L ${xAt(0).toFixed(1)} ${baseY.toFixed(1)} Z`;

  const last = points[points.length - 1];
  const lastText = isPct ? `${(last.value * 100).toFixed(1)}%` : `${sym}${last.value.toFixed(2)}`;

  return (
    <div className="report-visual-card">
      <div className="report-visual-head">
        <h5 className="report-visual-title">{title}</h5>
        <span className="report-visual-latest">{lastText}</span>
      </div>
      <svg viewBox={`0 0 ${w} ${h}`} className="risk-svg-chart">
        {[maxV, (maxV + minV) / 2, minV].map((lvl, idx) => (
          <g key={idx}>
            <line
              x1={padL}
              y1={yAt(lvl)}
              x2={w - padR}
              y2={yAt(lvl)}
              stroke="rgba(148,163,184,0.16)"
              strokeDasharray="3 3"
            />
            <text x={padL - 4} y={yAt(lvl) + 3} textAnchor="end" className="risk-axis-text">
              {isPct ? `${(lvl * 100).toFixed(0)}%` : lvl.toFixed(0)}
            </text>
          </g>
        ))}
        <path d={areaPath} fill={fill} />
        <path d={linePath} fill="none" stroke={stroke} strokeWidth="2" />
        <text x={padL} y={h - 4} textAnchor="start" className="risk-axis-text">
          {points[0].date}
        </text>
        <text x={w - padR} y={h - 4} textAnchor="end" className="risk-axis-text">
          {last.date}
        </text>
      </svg>
    </div>
  );
}

export function extractChartsFromReportAndState(
  report: string,
  orchestration?: SupervisorOrchestration | null,
  priceRows?: Array<{ date: string; close: number }>,
  mlProbabilities?: { upward: number; mixed: number; downward: number } | null
): ReportChartsData {
  const scores: Record<string, number> = {};
  if (orchestration?.agent_outputs) {
    for (const [name, out] of Object.entries(orchestration.agent_outputs)) {
      if (out?.score != null) scores[name] = Number(out.score);
    }
  }
  if (Object.keys(scores).length === 0) {
    const patterns: Array<[string, RegExp]> = [
      ["Technical", /(?:TECHNICAL AGENT|Technical Analysis Agent)[^\n]*?\(\s*(?:Score:\s*)?([+-]?\d+\.\d+)\s*\)/i],
      ["Fundamentals", /(?:FUNDAMENTALS AGENT|Fundamental Analysis Agent)[^\n]*?\(\s*(?:Score:\s*)?([+-]?\d+\.\d+)\s*\)/i],
      ["Sentiment", /(?:SENTIMENT AGENT|News & Sentiment Analysis Agent)[^\n]*?\(\s*(?:Score:\s*)?([+-]?\d+\.\d+)\s*\)/i],
      ["Risk", /(?:RISK AGENT|Risk Analysis Agent)[^\n]*?\(\s*(?:Score:\s*)?([+-]?\d+\.\d+)\s*\)/i],
    ];
    for (const [key, rx] of patterns) {
      const m = report.match(rx);
      if (m) scores[key] = Math.max(-1, Math.min(1, parseFloat(m[1])));
    }
  }

  let sentiment_counts: { positive: number; neutral: number; negative: number } | null = null;
  const mSent = report.match(/(\d+)\s+positive,\s*(\d+)\s+neutral,\s*(\d+)\s+negative/i);
  if (mSent) {
    sentiment_counts = {
      positive: Number(mSent[1]),
      neutral: Number(mSent[2]),
      negative: Number(mSent[3]),
    };
  }

  let ml_probabilities = mlProbabilities || null;
  if (!ml_probabilities) {
    const mMl = report.match(
      /Upward\s+(\d+(?:\.\d+)?)%[,\s|]+Mixed\s+(\d+(?:\.\d+)?)%[,\s|]+Downward\s+(\d+(?:\.\d+)?)%/i
    );
    if (mMl) {
      ml_probabilities = {
        upward: Number(mMl[1]) / 100,
        mixed: Number(mMl[2]) / 100,
        downward: Number(mMl[3]) / 100,
      };
    }
  }

  const price_series =
    priceRows && priceRows.length >= 2
      ? priceRows.filter((r) => r.close != null).map((r) => ({ date: r.date, close: r.close }))
      : undefined;

  let drawdown_series: Array<{ date: string; drawdown: number }> | undefined;
  if (price_series && price_series.length >= 2) {
    let peak = price_series[0].close;
    drawdown_series = price_series.map((p) => {
      if (p.close > peak) peak = p.close;
      return { date: p.date, drawdown: peak > 0 ? p.close / peak - 1 : 0 };
    });
  }

  return {
    agent_scores: Object.keys(scores).length > 0 ? scores : undefined,
    sentiment_counts,
    ml_probabilities,
    price_series,
    drawdown_series,
  };
}

export function ReportVisualCharts({
  data,
  currencySymbol = "$",
}: {
  data: ReportChartsData;
  currencySymbol?: string;
}) {
  const scores = data.agent_scores || {};
  const sent = data.sentiment_counts;
  const ml = data.ml_probabilities;
  const prices = data.price_series || [];
  const dds = data.drawdown_series || [];

  const sentSlices: PieSlice[] = sent
    ? [
        { label: "Positive", value: sent.positive, color: "#10b981" },
        { label: "Neutral", value: sent.neutral, color: "#94a3b8" },
        { label: "Negative", value: sent.negative, color: "#f43f5e" },
      ]
    : [];

  const regimeSlices: PieSlice[] = ml
    ? [
        { label: "Upward", value: ml.upward * 100, color: "#10b981" },
        { label: "Mixed", value: ml.mixed * 100, color: "#f59e0b" },
        { label: "Downward", value: ml.downward * 100, color: "#f43f5e" },
      ]
    : [
        { label: "Technical", value: 30, color: "#10b981" },
        { label: "Fundamentals", value: 30, color: "#38bdf8" },
        { label: "Sentiment", value: 25, color: "#c084fc" },
        { label: "Risk", value: 15, color: "#f59e0b" },
      ];

  const hasAny =
    Object.keys(scores).length > 0 ||
    (sent && sent.positive + sent.neutral + sent.negative > 0) ||
    prices.length >= 2 ||
    dds.length >= 2;

  if (!hasAny) return null;

  return (
    <div className="report-visuals-grid" aria-label="Report Visual Graphs and Pie Charts">
      {prices.length >= 2 && (
        <MiniSeriesCard
          title="Historical Price Trend"
          points={prices.map((p) => ({ date: p.date, value: p.close }))}
          stroke="#10b981"
          fill="rgba(16, 185, 129, 0.16)"
          sym={currencySymbol}
        />
      )}

      <AgentScoresBarCard scores={scores} />

      {sent && sent.positive + sent.neutral + sent.negative > 0 && (
        <DonutPieCard
          title="News & Sentiment Distribution"
          slices={sentSlices}
          centerLabel={`${sent.positive + sent.neutral + sent.negative}`}
        />
      )}

      <DonutPieCard
        title={ml ? "ML 20-Day Regime Probabilities" : "Agent Synthesis Weights"}
        slices={regimeSlices}
        centerLabel={ml ? "20D ML" : "100%"}
      />

      {dds.length >= 2 && (
        <MiniSeriesCard
          title="Underwater Drawdown Curve"
          points={dds.map((p) => ({ date: p.date, value: p.drawdown }))}
          stroke="#f43f5e"
          fill="rgba(244, 63, 94, 0.18)"
          isPct
        />
      )}
    </div>
  );
}
