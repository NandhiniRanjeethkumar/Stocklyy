import React, { useMemo, useState } from "react";
import { IconActivity, IconTrendingUp } from "./Icons";
import type {
  StockComparisonItem,
  StockComparisonResponse,
  StockSearchResult,
} from "../types";

const SERIES_COLORS = ["#10b981", "#38bdf8", "#f59e0b", "#c084fc", "#fb7185"];
const COMPARE_PERIODS = ["1 month", "3 months", "6 months", "1 year"];

interface StockComparisonPanelProps {
  comparison: StockComparisonResponse | null;
  loading: boolean;
  error: string | null;
  period: string;
  onPeriodChange: (nextPeriod: string) => void;
  onSelectStock: (stock: StockSearchResult) => void;
  onClose: () => void;
}

function currencySymbol(currency: string, market: string): string {
  if (currency === "INR" || market === "NSE" || market === "BSE") return "₹";
  return "$";
}

function fmtPrice(val: number | null, currency: string, market: string): string {
  if (val == null) return "—";
  return `${currencySymbol(currency, market)}${val.toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

function fmtCompactMoney(val: number | null, currency: string, market: string): string {
  if (val == null) return "—";
  return `${currencySymbol(currency, market)}${Intl.NumberFormat(undefined, {
    notation: "compact",
    maximumFractionDigits: 2,
  }).format(val)}`;
}

function fmtPct(val: number | null, ratioScale = true): string {
  if (val == null) return "—";
  const pct = ratioScale ? val * 100 : val;
  return `${pct >= 0 ? "+" : ""}${pct.toFixed(1)}%`;
}

function fmtPctPlain(val: number | null, ratioScale = true): string {
  if (val == null) return "—";
  const pct = ratioScale ? val * 100 : val;
  return `${pct.toFixed(1)}%`;
}

function fmtNum(val: number | null, digits = 2, suffix = ""): string {
  if (val == null) return "—";
  return `${val.toFixed(digits)}${suffix}`;
}

function findBestTickerKey(
  stocks: StockComparisonItem[],
  getter: (s: StockComparisonItem) => number | null,
  mode: "max" | "min" | "min_positive"
): string | null {
  let bestKey: string | null = null;
  let bestVal: number | null = null;
  for (const s of stocks) {
    const val = getter(s);
    if (val == null || Number.isNaN(val)) continue;
    if (mode === "min_positive" && val <= 0) continue;
    const isBetter =
      bestVal == null ||
      (mode === "max" ? val > bestVal : val < bestVal);
    if (isBetter) {
      bestVal = val;
      bestKey = `${s.market}:${s.ticker}`;
    }
  }
  return bestKey;
}

export function StockComparisonPanel({
  comparison,
  loading,
  error,
  period,
  onPeriodChange,
  onSelectStock,
  onClose,
}: StockComparisonPanelProps) {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const chartModel = useMemo(() => {
    const stocks = comparison?.stocks || [];
    if (stocks.length === 0) return null;

    const allDates = Array.from(
      new Set(stocks.flatMap((s) => s.return_series.map((p) => p.date)))
    ).sort();
    if (allDates.length < 2) return null;

    const aligned = stocks.map((stock, idx) => {
      const byDate = new Map(stock.return_series.map((p) => [p.date, p]));
      let lastKnown: { return_pct: number; close: number } | null = null;
      const values = allDates.map((d) => {
        const hit = byDate.get(d);
        if (hit) {
          lastKnown = { return_pct: hit.return_pct, close: hit.close };
          return lastKnown;
        }
        return lastKnown;
      });
      return {
        key: `${stock.market}:${stock.ticker}`,
        ticker: stock.ticker,
        market: stock.market,
        currency: stock.currency,
        color: SERIES_COLORS[idx % SERIES_COLORS.length],
        values,
      };
    });

    const allReturns = aligned
      .flatMap((s) => s.values.map((v) => v?.return_pct))
      .filter((v): v is number => typeof v === "number");
    if (allReturns.length === 0) return null;

    const rawMin = Math.min(0, ...allReturns);
    const rawMax = Math.max(0, ...allReturns);
    const pad = Math.max(2, (rawMax - rawMin) * 0.12);
    const minY = rawMin - pad;
    const maxY = rawMax + pad;
    const spanY = Math.max(1, maxY - minY);

    const width = 760;
    const height = 250;
    const padL = 52;
    const padR = 18;
    const padT = 18;
    const padB = 30;
    const plotW = width - padL - padR;
    const plotH = height - padT - padB;

    const xAt = (i: number) =>
      padL + (i / Math.max(1, allDates.length - 1)) * plotW;
    const yAt = (v: number) => padT + ((maxY - v) / spanY) * plotH;

    const seriesPaths = aligned.map((s) => {
      const cmds: string[] = [];
      let started = false;
      s.values.forEach((pt, i) => {
        if (!pt) return;
        const x = xAt(i).toFixed(1);
        const y = yAt(pt.return_pct).toFixed(1);
        cmds.push(`${started ? "L" : "M"}${x},${y}`);
        started = true;
      });
      return { ...s, path: cmds.join(" ") };
    });

    return {
      width,
      height,
      padL,
      padR,
      padT,
      padB,
      dates: allDates,
      minY,
      maxY,
      zeroY: yAt(0),
      xAt,
      yAt,
      series: seriesPaths,
    };
  }, [comparison]);

  const activeHoverIdx =
    chartModel && hoverIdx != null
      ? Math.min(Math.max(0, hoverIdx), chartModel.dates.length - 1)
      : chartModel
      ? chartModel.dates.length - 1
      : 0;

  const stocks = comparison?.stocks || [];
  const bestReturnKey = findBestTickerKey(stocks, (s) => s.period_return_pct, "max");
  const bestCompositeKey = findBestTickerKey(stocks, (s) => s.composite_score, "max");
  const bestPeKey = findBestTickerKey(stocks, (s) => s.fundamentals.trailing_pe, "min_positive");
  const bestRoeKey = findBestTickerKey(stocks, (s) => s.fundamentals.roe, "max");
  const bestMarginKey = findBestTickerKey(stocks, (s) => s.fundamentals.net_margin, "max");
  const bestGrowthKey = findBestTickerKey(stocks, (s) => s.fundamentals.revenue_growth, "max");
  const bestDebtKey = findBestTickerKey(stocks, (s) => s.fundamentals.debt_to_equity, "min");
  const bestVolKey = findBestTickerKey(stocks, (s) => s.risk.annual_volatility, "min");
  const bestDdKey = findBestTickerKey(stocks, (s) => s.risk.max_drawdown, "max");
  const bestSharpeKey = findBestTickerKey(stocks, (s) => s.risk.sharpe_ratio, "max");

  return (
    <section className="comparison-panel-shell" aria-label="Stock Comparison">
      <div className="comparison-panel-header">
        <div className="comparison-title-block">
          <div className="comparison-eyebrow">
            <IconTrendingUp size={15} />
            <span>Multi-Company Comparison</span>
          </div>
          <h3>Side-by-Side Watchlist Benchmark ({stocks.length || "—"} Stocks)</h3>
        </div>

        <div className="comparison-controls">
          <div className="comparison-period-pills" role="group" aria-label="Comparison Window">
            {COMPARE_PERIODS.map((p) => (
              <button
                key={p}
                type="button"
                className={`period-pill-btn ${period === p ? "active" : ""}`}
                disabled={loading}
                onClick={() => onPeriodChange(p)}
              >
                {p}
              </button>
            ))}
          </div>
          <button type="button" className="btn-close-compare" onClick={onClose}>
            Close
          </button>
        </div>
      </div>

      {loading && (
        <div className="comparison-loading-box">
          <IconActivity size={18} className="spin-pulse" />
          <span>Pulling live prices, fundamentals, technicals, sentiment &amp; risk metrics…</span>
        </div>
      )}

      {error && !loading && (
        <div className="comparison-error-banner">{error}</div>
      )}

      {!loading && comparison && stocks.length >= 2 && (
        <>
          <div className="comparison-highlights-row">
            {comparison.highlights.top_return && (
              <div className="compare-highlight-chip">
                <span className="hl-label">Top Return ({period})</span>
                <strong>
                  {comparison.highlights.top_return.ticker} (
                  {comparison.highlights.top_return.value >= 0 ? "+" : ""}
                  {comparison.highlights.top_return.value.toFixed(1)}%)
                </strong>
              </div>
            )}
            {comparison.highlights.highest_composite && (
              <div className="compare-highlight-chip">
                <span className="hl-label">Highest Composite Score</span>
                <strong>
                  {comparison.highlights.highest_composite.ticker} (
                  {comparison.highlights.highest_composite.value >= 0 ? "+" : ""}
                  {comparison.highlights.highest_composite.value.toFixed(2)})
                </strong>
              </div>
            )}
            {comparison.highlights.strongest_fundamentals && (
              <div className="compare-highlight-chip">
                <span className="hl-label">Best Fundamentals</span>
                <strong>
                  {comparison.highlights.strongest_fundamentals.ticker} (
                  {comparison.highlights.strongest_fundamentals.value >= 0 ? "+" : ""}
                  {comparison.highlights.strongest_fundamentals.value.toFixed(2)})
                </strong>
              </div>
            )}
            {comparison.highlights.lowest_volatility && (
              <div className="compare-highlight-chip">
                <span className="hl-label">Lowest Volatility</span>
                <strong>
                  {comparison.highlights.lowest_volatility.ticker} (
                  {(comparison.highlights.lowest_volatility.value * 100).toFixed(1)}%)
                </strong>
              </div>
            )}
            {comparison.highlights.lowest_pe && (
              <div className="compare-highlight-chip">
                <span className="hl-label">Lowest Positive P/E</span>
                <strong>
                  {comparison.highlights.lowest_pe.ticker} (
                  {comparison.highlights.lowest_pe.value.toFixed(1)}x)
                </strong>
              </div>
            )}
          </div>

          {chartModel && (
            <div className="compare-chart-card">
              <div className="compare-chart-top">
                <div>
                  <h4>Normalized % Return Overlay</h4>
                  <span className="compare-chart-sub">
                    Indexed to 0% at start of {period} window · {chartModel.dates[activeHoverIdx]}
                  </span>
                </div>
                <div className="compare-chart-legend">
                  {chartModel.series.map((s) => {
                    const pt = s.values[activeHoverIdx];
                    return (
                      <div key={s.key} className="compare-legend-item">
                        <span className="legend-swatch" style={{ background: s.color }} />
                        <strong>{s.ticker}</strong>
                        <span className="legend-val">
                          {pt
                            ? `${pt.return_pct >= 0 ? "+" : ""}${pt.return_pct.toFixed(2)}% (${fmtPrice(pt.close, s.currency, s.market)})`
                            : "—"}
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>

              <svg
                viewBox={`0 0 ${chartModel.width} ${chartModel.height}`}
                className="compare-svg"
                onMouseLeave={() => setHoverIdx(null)}
                onMouseMove={(e) => {
                  const rect = e.currentTarget.getBoundingClientRect();
                  const relX = ((e.clientX - rect.left) / rect.width) * chartModel.width;
                  const plotW = chartModel.width - chartModel.padL - chartModel.padR;
                  const ratio = (relX - chartModel.padL) / Math.max(1, plotW);
                  const idx = Math.round(ratio * (chartModel.dates.length - 1));
                  setHoverIdx(Math.min(Math.max(0, idx), chartModel.dates.length - 1));
                }}
              >
                {[chartModel.maxY, 0, chartModel.minY].map((val, i) => {
                  const y = chartModel.yAt(val);
                  return (
                    <g key={i}>
                      <line
                        x1={chartModel.padL}
                        x2={chartModel.width - chartModel.padR}
                        y1={y}
                        y2={y}
                        className={val === 0 ? "compare-zero-line" : "compare-grid-line"}
                      />
                      <text x={chartModel.padL - 8} y={y + 4} textAnchor="end" className="compare-axis-label">
                        {`${val >= 0 ? "+" : ""}${val.toFixed(0)}%`}
                      </text>
                    </g>
                  );
                })}

                <line
                  x1={chartModel.xAt(activeHoverIdx)}
                  x2={chartModel.xAt(activeHoverIdx)}
                  y1={chartModel.padT}
                  y2={chartModel.height - chartModel.padB}
                  className="compare-crosshair"
                />

                {chartModel.series.map((s) => (
                  <path
                    key={s.key}
                    d={s.path}
                    fill="none"
                    stroke={s.color}
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                ))}

                {chartModel.series.map((s) => {
                  const pt = s.values[activeHoverIdx];
                  if (!pt) return null;
                  return (
                    <circle
                      key={`${s.key}-dot`}
                      cx={chartModel.xAt(activeHoverIdx)}
                      cy={chartModel.yAt(pt.return_pct)}
                      r="4"
                      fill={s.color}
                      stroke="var(--bg-surface)"
                      strokeWidth="1.5"
                    />
                  );
                })}

                <text
                  x={chartModel.padL}
                  y={chartModel.height - 8}
                  textAnchor="start"
                  className="compare-axis-label"
                >
                  {chartModel.dates[0]}
                </text>
                <text
                  x={chartModel.width - chartModel.padR}
                  y={chartModel.height - 8}
                  textAnchor="end"
                  className="compare-axis-label"
                >
                  {chartModel.dates[chartModel.dates.length - 1]}
                </text>
              </svg>
            </div>
          )}

          <div className="compare-matrix-wrap">
            <table className="compare-matrix-table">
              <thead>
                <tr>
                  <th>Metric</th>
                  {stocks.map((s, idx) => (
                    <th key={`${s.market}:${s.ticker}`}>
                      <button
                        type="button"
                        className="compare-col-stock-btn"
                        onClick={() =>
                          onSelectStock({
                            ticker: s.ticker,
                            market: s.market,
                            company_name: s.company_name,
                          })
                        }
                        title={`Open full research for ${s.ticker}`}
                      >
                        <span
                          className="legend-swatch"
                          style={{ background: SERIES_COLORS[idx % SERIES_COLORS.length] }}
                        />
                        <span className="compare-col-ticker">{s.ticker}</span>
                        <span className={`market-pill market-${s.market.toLowerCase()}`}>{s.market}</span>
                      </button>
                      <div className="compare-col-company">{s.company_name}</div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                <tr className="compare-section-row">
                  <td colSpan={stocks.length + 1}>Price &amp; Overall Score</td>
                </tr>
                <tr>
                  <td>Latest Close</td>
                  {stocks.map((s) => (
                    <td key={s.ticker} className="mono-cell">
                      {fmtPrice(s.latest_close, s.currency, s.market)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>1D Session Change</td>
                  {stocks.map((s) => (
                    <td
                      key={s.ticker}
                      className={`mono-cell ${
                        s.day_change_pct == null ? "" : s.day_change_pct >= 0 ? "val-pos" : "val-neg"
                      }`}
                    >
                      {fmtPct(s.day_change_pct, false)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Period Return ({period})</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td
                        key={key}
                        className={`mono-cell ${
                          s.period_return_pct == null ? "" : s.period_return_pct >= 0 ? "val-pos" : "val-neg"
                        } ${key === bestReturnKey ? "compare-best-cell" : ""}`}
                      >
                        {fmtPct(s.period_return_pct, false)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Composite Agent Score</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestCompositeKey ? "compare-best-cell" : ""}`}>
                        {s.composite_score != null
                          ? `${s.composite_score >= 0 ? "+" : ""}${s.composite_score.toFixed(2)}`
                          : "—"}
                      </td>
                    );
                  })}
                </tr>

                <tr className="compare-section-row">
                  <td colSpan={stocks.length + 1}>Fundamentals &amp; Valuation</td>
                </tr>
                <tr>
                  <td>Market Cap</td>
                  {stocks.map((s) => (
                    <td key={s.ticker} className="mono-cell">
                      {fmtCompactMoney(s.fundamentals.market_cap, s.currency, s.market)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Trailing P/E</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestPeKey ? "compare-best-cell" : ""}`}>
                        {fmtNum(s.fundamentals.trailing_pe, 1, "x")}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Price-to-Book (P/B)</td>
                  {stocks.map((s) => (
                    <td key={s.ticker} className="mono-cell">
                      {fmtNum(s.fundamentals.price_to_book, 2, "x")}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Return on Equity (ROE)</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestRoeKey ? "compare-best-cell" : ""}`}>
                        {fmtPctPlain(s.fundamentals.roe, true)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Net Margin</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestMarginKey ? "compare-best-cell" : ""}`}>
                        {fmtPctPlain(s.fundamentals.net_margin, true)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Revenue Growth</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestGrowthKey ? "compare-best-cell" : ""}`}>
                        {fmtPct(s.fundamentals.revenue_growth, true)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Debt-to-Equity</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestDebtKey ? "compare-best-cell" : ""}`}>
                        {fmtNum(s.fundamentals.debt_to_equity, 2, "x")}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Fundamental Stance</td>
                  {stocks.map((s) => (
                    <td key={s.ticker}>
                      {s.scores.fundamental_stance
                        ? `${s.scores.fundamental_stance} (${s.scores.fundamental != null ? `${s.scores.fundamental >= 0 ? "+" : ""}${s.scores.fundamental.toFixed(2)}` : "—"})`
                        : "—"}
                    </td>
                  ))}
                </tr>

                <tr className="compare-section-row">
                  <td colSpan={stocks.length + 1}>Technicals, Sentiment &amp; Risk</td>
                </tr>
                <tr>
                  <td>Technical Trend</td>
                  {stocks.map((s) => (
                    <td key={s.ticker}>
                      {s.scores.technical_signal || "—"}
                      {s.scores.technical != null
                        ? ` (${s.scores.technical >= 0 ? "+" : ""}${s.scores.technical.toFixed(2)})`
                        : ""}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>RSI (14)</td>
                  {stocks.map((s) => (
                    <td key={s.ticker} className="mono-cell">
                      {fmtNum(s.technical.rsi14, 1)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>News Sentiment</td>
                  {stocks.map((s) => (
                    <td key={s.ticker}>
                      {s.scores.sentiment_label || "—"}
                      {s.scores.sentiment != null
                        ? ` (${s.scores.sentiment >= 0 ? "+" : ""}${s.scores.sentiment.toFixed(2)})`
                        : ""}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Annualized Volatility</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestVolKey ? "compare-best-cell" : ""}`}>
                        {fmtPctPlain(s.risk.annual_volatility, true)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>Max Drawdown</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell val-neg ${key === bestDdKey ? "compare-best-cell" : ""}`}>
                        {fmtPctPlain(s.risk.max_drawdown, true)}
                      </td>
                    );
                  })}
                </tr>
                <tr>
                  <td>1D 95% VaR / Beta</td>
                  {stocks.map((s) => (
                    <td key={s.ticker} className="mono-cell">
                      {fmtPctPlain(s.risk.var95_1d, true)} / {fmtNum(s.risk.beta, 2)}
                    </td>
                  ))}
                </tr>
                <tr>
                  <td>Sharpe Ratio</td>
                  {stocks.map((s) => {
                    const key = `${s.market}:${s.ticker}`;
                    return (
                      <td key={key} className={`mono-cell ${key === bestSharpeKey ? "compare-best-cell" : ""}`}>
                        {fmtNum(s.risk.sharpe_ratio, 2)}
                      </td>
                    );
                  })}
                </tr>
              </tbody>
            </table>
          </div>
        </>
      )}
    </section>
  );
}
