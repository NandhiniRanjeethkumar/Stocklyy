"""
forecast.py – Pydantic schemas for the Technical Agent Probabilistic Forecasting API.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field, field_validator

ALLOWED_MARKETS = {"NSE", "BSE", "NASDAQ", "NYSE"}
ALLOWED_PERIODS = {"1y", "2y", "5y"}


class TechnicalForecastRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=25)
    market: Optional[str] = Field(default=None)
    horizon: Literal["1w", "1m"] = Field(default="1w")
    period: str = Field(default="2y")
    history_limit: Optional[int] = Field(default=252, ge=30, le=2000)

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        cleaned = (v or "").strip().upper()
        if not cleaned or not re.match(r"^[A-Z0-9.\-_]{1,25}$", cleaned):
            raise ValueError("Invalid stock symbol format.")
        return cleaned

    @field_validator("market")
    @classmethod
    def validate_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().upper()
        if cleaned not in ALLOWED_MARKETS:
            raise ValueError(f"Unsupported market '{cleaned}'.")
        return cleaned

    @field_validator("period")
    @classmethod
    def validate_period(cls, v: str) -> str:
        cleaned = (v or "2y").strip().lower()
        if cleaned not in ALLOWED_PERIODS:
            raise ValueError(f"Invalid period '{cleaned}'. Choose from: 1y, 2y, 5y.")
        return cleaned


class ForecastPointSchema(BaseModel):
    step: int
    date: str
    point_estimate: float
    lower_80: float
    upper_80: float
    lower_95: float
    upper_95: float


class HistoricalActualPoint(BaseModel):
    date: str
    close: float


class ForecastMethodMetadata(BaseModel):
    method_id: str
    method_name: str
    method_explanation: str
    model_version: str = "m1-phase-e-v1.0"
    model_kind: Literal["trained_ml", "statistical_fallback"] = "statistical_fallback"
    horizon: Optional[str] = None
    prediction_method: Optional[str] = None
    fallback_reason: Optional[str] = None
    training_data_cutoff: str = "2022-06-24"
    ml_gate_outcome: str = "NO VALIDATED ML CHAMPION"
    prediction_intervals: List[str] = Field(default_factory=lambda: ["80%", "95%"])
    phase_e_benchmark: Dict[str, Any] = Field(default_factory=dict)


class ForecastEvaluationMetrics(BaseModel):
    evaluation_scope: str
    validation_sample_count: int
    mae: Optional[float] = None
    rmse: Optional[float] = None
    mase: Optional[float] = None
    directional_accuracy: Optional[float] = None
    coverage_80_pct: Optional[float] = None
    coverage_95_pct: Optional[float] = None
    baseline_comparison_note: str


class ForecastSummaryProjection(BaseModel):
    cutoff_close: float
    horizon_end_estimate: float
    expected_pct_change: float
    interval_95_pct_range: List[float]


class ForecastMetadata(BaseModel):
    symbol: str
    company_name: Optional[str] = None
    market: str
    currency: str
    data_source: str
    forecast_generated_at: str
    historical_data_cutoff: str
    freshness_status: str
    observation_count: int
    horizon_code: str
    horizon_trading_sessions: int
    forecast_target_dates: List[str] = Field(default_factory=list)


class TechnicalForecastResponse(BaseModel):
    success: bool
    agent_name: str
    analysis_mode: str
    forecast_status: str
    mandatory_disclaimer: str
    metadata: Optional[ForecastMetadata] = None
    method: Optional[ForecastMethodMetadata] = None
    historical_actuals: List[HistoricalActualPoint] = Field(default_factory=list)
    forecast_points: List[ForecastPointSchema] = Field(default_factory=list)
    summary_projection: Optional[ForecastSummaryProjection] = None
    evaluation: Optional[ForecastEvaluationMetrics] = None
    limitations: List[str] = Field(default_factory=list)
    error_code: Optional[str] = None
    error: Optional[str] = None
