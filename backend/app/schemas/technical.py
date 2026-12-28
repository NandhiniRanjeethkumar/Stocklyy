"""
technical.py – Pydantic schemas for the non-ML Technical Agent API.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


ALLOWED_MARKETS = {"NSE", "BSE", "NASDAQ", "NYSE"}
ALLOWED_LOOKBACK_PERIODS = {"1y", "2y", "5y"}


class TechnicalAnalysisRequest(BaseModel):
    """Request payload for Technical Agent indicator measurement endpoint."""

    symbol: str = Field(
        ...,
        min_length=1,
        max_length=25,
        description="Stock ticker symbol (e.g. RELIANCE.NS, TCS.NS, AAPL).",
        examples=["RELIANCE.NS"],
    )
    market: Optional[str] = Field(
        default=None,
        description="Optional exchange override (NSE, BSE, NASDAQ, NYSE). Inferred from .NS/.BO suffix or defaults to NSE.",
        examples=["NSE"],
    )
    period: str = Field(
        default="2y",
        description="Historical lookback period ensuring indicator warm-up (1y, 2y, or 5y).",
        examples=["2y"],
    )
    include_series: bool = Field(
        default=False,
        description="When true, include chronological historical OHLCV and technical indicator series for charting.",
        examples=[False],
    )
    series_limit: Optional[int] = Field(
        default=None,
        ge=1,
        le=2000,
        description="Optional cap returning the trailing N chronological series points after full warm-up computation.",
        examples=[252],
    )

    @field_validator("symbol")
    @classmethod
    def validate_symbol(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Stock symbol cannot be empty or whitespace only.")
        cleaned = v.strip().upper()
        if not re.match(r"^[A-Z0-9.\-_]{1,25}$", cleaned):
            raise ValueError(
                f"Invalid symbol format '{cleaned}'. Allowed characters: letters, digits, dots, hyphens, underscores."
            )
        return cleaned

    @field_validator("market")
    @classmethod
    def validate_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().upper()
        if cleaned not in ALLOWED_MARKETS:
            raise ValueError(
                f"Unsupported market '{cleaned}'. Allowed markets: {', '.join(sorted(ALLOWED_MARKETS))}."
            )
        return cleaned

    @field_validator("period")
    @classmethod
    def validate_period(cls, v: str) -> str:
        cleaned = (v or "2y").strip().lower()
        if cleaned not in ALLOWED_LOOKBACK_PERIODS:
            raise ValueError(
                f"Invalid period '{cleaned}'. Choose from: {', '.join(sorted(ALLOWED_LOOKBACK_PERIODS))}."
            )
        return cleaned


class HistoricalDateRange(BaseModel):
    start_date: str
    end_date: str


class TechnicalMetadata(BaseModel):
    symbol: str
    company_name: Optional[str] = None
    market: str
    data_source: str
    analysis_timestamp: str
    latest_data_timestamp: str
    latest_bar_date: str
    freshness_status: str
    historical_date_range: HistoricalDateRange
    observation_count: int
    data_quality_status: str
    validation_warnings: List[str] = Field(default_factory=list)


class LatestMarketValues(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int


class TechnicalIndicators(BaseModel):
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_12: Optional[float] = None
    ema_26: Optional[float] = None
    ema_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    bollinger_middle: Optional[float] = None
    bollinger_upper: Optional[float] = None
    bollinger_lower: Optional[float] = None
    atr_14: Optional[float] = None
    atr_pct_14: Optional[float] = None
    volatility_20: Optional[float] = None
    volatility_20_annualized: Optional[float] = None
    volatility_60: Optional[float] = None
    volatility_60_annualized: Optional[float] = None
    daily_return: Optional[float] = None
    return_5d: Optional[float] = None
    return_20d: Optional[float] = None


class IndicatorAvailabilityItem(BaseModel):
    available: bool
    required_bars: int
    observed_bars: int
    reason: Optional[str] = None


class TrendAnalysisResult(BaseModel):
    classification: str
    explanation: str
    contributing_indicators: List[str] = Field(default_factory=list)
    supporting_signals: List[str] = Field(default_factory=list)
    conflicting_signals: List[str] = Field(default_factory=list)
    unavailable_indicators: List[str] = Field(default_factory=list)
    rules_evaluated: Dict[str, str] = Field(default_factory=dict)


class VolatilityAnalysisSummary(BaseModel):
    return_definition: str
    annualization_convention: str
    volatility_20: Optional[float] = None
    volatility_20_annualized: Optional[float] = None
    volatility_60: Optional[float] = None
    volatility_60_annualized: Optional[float] = None
    volatility_ratio_20_to_60: Optional[float] = None
    atr_14: Optional[float] = None
    atr_pct_14: Optional[float] = None
    volatility_regime: str
    regime_rule: str
    explanation: str
    unavailable_metrics: List[str] = Field(default_factory=list)


class TechnicalConditionItem(BaseModel):
    condition_id: str
    condition_name: str
    detected: bool
    state: str
    relationship_type: str
    relevant_values: Dict[str, Any] = Field(default_factory=dict)
    explanation: str
    data_available: bool
    required_bars: int
    observed_bars: int
    availability_reason: Optional[str] = None


class TechnicalSeriesPoint(BaseModel):
    date: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    sma_20: Optional[float] = None
    sma_50: Optional[float] = None
    sma_200: Optional[float] = None
    ema_12: Optional[float] = None
    ema_26: Optional[float] = None
    ema_50: Optional[float] = None
    rsi_14: Optional[float] = None
    macd: Optional[float] = None
    macd_signal: Optional[float] = None
    macd_histogram: Optional[float] = None
    bollinger_upper: Optional[float] = None
    bollinger_middle: Optional[float] = None
    bollinger_lower: Optional[float] = None
    atr_14: Optional[float] = None
    volatility_20: Optional[float] = None
    volatility_20_annualized: Optional[float] = None
    volatility_60: Optional[float] = None
    volatility_60_annualized: Optional[float] = None
    daily_return: Optional[float] = None
    return_5d: Optional[float] = None
    return_20d: Optional[float] = None


class TechnicalSeriesMetadata(BaseModel):
    returned_points: int
    total_computed_points: int
    truncated_to_limit: bool
    date_format: str = "YYYY-MM-DD"
    ordering: str = "chronological_ascending"
    units: Dict[str, str] = Field(default_factory=dict)


class TechnicalAnalysisResponse(BaseModel):
    """Structured analytical measurement envelope (zero predictions or trade recommendations)."""

    success: bool
    agent_name: str = "Technical Agent"
    analysis_mode: str = "deterministic_measurement_non_ml"
    disclaimer: str
    metadata: Optional[TechnicalMetadata] = None
    latest_market_values: Optional[LatestMarketValues] = None
    indicators: Optional[TechnicalIndicators] = None
    indicator_availability: Optional[Dict[str, IndicatorAvailabilityItem]] = None
    trend_analysis: Optional[TrendAnalysisResult] = None
    volatility_summary: Optional[VolatilityAnalysisSummary] = None
    technical_conditions: List[TechnicalConditionItem] = Field(default_factory=list)
    chart_series: Optional[List[TechnicalSeriesPoint]] = None
    chart_series_metadata: Optional[TechnicalSeriesMetadata] = None
    error_code: Optional[str] = None
    error: Optional[str] = None
