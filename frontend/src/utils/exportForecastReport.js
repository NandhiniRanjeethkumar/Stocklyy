import { MANDATORY_FORECAST_DISCLAIMER } from "../constants/forecastDisclaimer";

/**
 * Build and download a Markdown forecast summary report containing the mandatory
 * verbatim forecast warning immediately above and inside the forecast details.
 * Refuses to fabricate exports when `forecast?.forecast_status !== "AVAILABLE"`.
 */
export function buildForecastMarkdownReport({ symbol, companyName, market, forecast }) {
  if (!forecast || forecast.forecast_status !== "AVAILABLE") {
    throw new Error(
      "Cannot export forecast report: validated forecast results are not available."
    );
  }

  const lines = [
    `# Stockly Forecast Research Export — ${companyName || symbol} (${symbol})`,
    "",
    `> **${MANDATORY_FORECAST_DISCLAIMER}**`,
    "",
    `- **Market:** ${market || forecast?.metadata?.market || "—"}`,
    `- **Horizon:** ${forecast?.metadata?.horizon_trading_sessions || "—"} trading sessions (${forecast?.metadata?.horizon_code || "—"})`,
    `- **Historical Cutoff Date:** ${forecast?.metadata?.historical_data_cutoff || "—"}`,
    `- **Model & Version:** ${forecast?.method?.method_name || "—"} (${forecast?.method?.model_version || "—"})`,
    `- **Model Classification:** ${forecast?.method?.model_kind || "—"}`,
    `- **Prediction Method:** ${forecast?.method?.prediction_method || "—"}`,
    ...(forecast?.method?.fallback_reason
      ? [`- **Fallback Reason:** ${forecast.method.fallback_reason}`]
      : []),
    "",
    "## Forecast Trajectory & Uncertainty Bounds",
    "",
    "| Step | Date | Estimate | Lower 80% | Upper 80% | Lower 95% | Upper 95% |",
    "| --- | --- | ---: | ---: | ---: | ---: | ---: |",
  ];

  for (const pt of forecast.forecast_points || []) {
    lines.push(
      `| ${pt.step} | ${pt.date} | ${pt.point_estimate} | ${pt.lower_80} | ${pt.upper_80} | ${pt.lower_95} | ${pt.upper_95} |`
    );
  }

  lines.push("");
  lines.push(`**Disclaimer Reminder:** ${MANDATORY_FORECAST_DISCLAIMER}`);
  return lines.join("\n");
}

export function downloadForecastMarkdownReport(params) {
  const md = buildForecastMarkdownReport(params);
  const blob = new Blob([md], { type: "text/markdown;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `${(params.symbol || "STOCK").replace(/[^A-Z0-9._-]/gi, "_")}_forecast_report.md`;
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
  URL.revokeObjectURL(url);
}
