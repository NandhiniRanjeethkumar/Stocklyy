import { AlertTriangle } from "lucide-react";
import { MANDATORY_FORECAST_DISCLAIMER } from "../../constants/forecastDisclaimer";

/**
 * Reusable amber/yellow warning block required everywhere an AI-generated forecast
 * graph, detail panel, exported report, or forecast-bearing research report is rendered.
 * Never hidden inside tooltips or footnotes.
 */
export default function ForecastDisclaimer({ className = "" }) {
  return (
    <div
      role="note"
      aria-label="Mandatory AI Forecast Warning"
      className={`ta-forecast-disclaimer ${className}`.trim()}
    >
      <div className="ta-forecast-disclaimer-icon" aria-hidden="true">
        <AlertTriangle size={18} />
      </div>
      <div className="ta-forecast-disclaimer-body">
        <strong>AI FORECAST WARNING</strong>
        <p>{MANDATORY_FORECAST_DISCLAIMER}</p>
      </div>
    </div>
  );
}
