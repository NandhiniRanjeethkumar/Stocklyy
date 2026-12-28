"""
risk.py — Pydantic schemas for the Risk Analysis Agent & Devil's Advocate API.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Optional
from pydantic import AliasChoices, BaseModel, ConfigDict, Field, field_validator

ALLOWED_MARKETS = {"NSE", "BSE", "NASDAQ", "NYSE"}
ALLOWED_LOOKBACK_PERIODS = {"1y", "2y", "5y"}


class RiskAnalysisRequest(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    symbol: str = Field(
        ...,
        validation_alias=AliasChoices("symbol", "ticker"),
        min_length=1,
        max_length=25,
        description="Stock ticker symbol (e.g. RELIANCE.NS, TCS, AAPL).",
    )
    market: Optional[str] = Field(
        default=None,
        description="Exchange market: NSE, BSE, NASDAQ, or NYSE.",
    )
    horizon: Literal["1w", "1m"] = Field(
        default="1m",
        description="Selected analysis horizon ('1w' = 5 sessions, '1m' = 21 sessions).",
    )
    period: str = Field(
        default="2y",
        description="Historical OHLCV lookback window ('1y', '2y', or '5y'). Default '2y' supports 252d rolling risk & GARCH fit.",
    )
    upstream_outputs: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Optional actual outputs from Fundamental, Technical, Forecast, or News agents for Devil's Advocate checks.",
    )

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
            raise ValueError(f"Unsupported market '{cleaned}'. Allowed markets: {', '.join(sorted(ALLOWED_MARKETS))}.")
        return cleaned

    @field_validator("period")
    @classmethod
    def validate_period(cls, v: str) -> str:
        cleaned = (v or "2y").strip().lower()
        if cleaned not in ALLOWED_LOOKBACK_PERIODS:
            raise ValueError(f"Invalid period '{cleaned}'. Choose from: 1y, 2y, 5y.")
        return cleaned


class RiskAnalysisResponse(BaseModel):
    success: bool
    agent_name: str
    analysis_mode: str
    risk_status: str
    disclaimer: str
    overall_risk_level: Optional[str] = None
    metadata: Dict[str, Any] = Field(default_factory=dict)
    model_metadata: Dict[str, Any] = Field(default_factory=dict)
    historical_risk_metrics: Dict[str, Any] = Field(default_factory=dict)
    ml_volatility_21d: Dict[str, Any] = Field(default_factory=dict)
    tail_risk_5d_5pct: Dict[str, Any] = Field(default_factory=dict)
    deterministic_fallbacks: Dict[str, Any] = Field(default_factory=dict)
    downside_scenarios: List[Dict[str, Any]] = Field(default_factory=list)
    scenario_stress_90d: Dict[str, Any] = Field(default_factory=dict)
    risk_factors: List[Dict[str, Any]] = Field(default_factory=list)
    devils_advocate: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    unavailable_outputs: List[Dict[str, Any]] = Field(default_factory=list)
    error_code: Optional[str] = None
    error: Optional[str] = None
