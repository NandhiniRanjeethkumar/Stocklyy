
from pydantic import BaseModel, Field
from datetime import datetime
from typing import Any, Dict, List, Literal, Optional
from uuid import UUID

ActivityTypeLiteral = Literal[
    "COMPANY_SEARCHED",
    "ADDED_TO_WATCHLIST",
    "TECHNICAL_ANALYSIS_VIEWED",
    "WATCHLIST_COMPARISON_VIEWED",
]


class ResearchTaskCreate(BaseModel):
    company_name: str = Field(min_length=1, max_length=255)
    ticker: str = Field(min_length=1, max_length=20)
    market: str = Field(min_length=1, max_length=100)
    analysis_period: str = Field(min_length=1, max_length=100)
    data_retrieved_at: datetime | None = None


class ResearchTaskResponse(BaseModel):
    task_id: UUID
    company_name: str
    ticker: str
    market: str
    analysis_period: str
    status: Literal["PENDING", "PROCESSING", "COMPLETED", "FAILED"]
    started_at: datetime
    completed_at: datetime | None = None
    data_retrieved_at: datetime | None = None

    class Config:
        from_attributes = True


class ResearchReportResponse(BaseModel):
    report_id: UUID
    task_id: UUID
    report_content: str
    summary: str | None = None
    limitations: str | None = None
    created_at: datetime

    class Config:
        from_attributes = True


class UserActivityCreate(BaseModel):
    activity_type: ActivityTypeLiteral
    company_name: str = Field(min_length=1, max_length=255)
    ticker: str = Field(min_length=1, max_length=80)
    market: Optional[str] = Field(default=None, max_length=40)
    watchlist_id: Optional[UUID] = None
    watchlist_name: Optional[str] = Field(default=None, max_length=120)


class UserActivityResponse(BaseModel):
    activity_id: UUID
    activity_type: ActivityTypeLiteral
    company_name: str
    ticker: str
    market: Optional[str] = None
    watchlist_id: Optional[UUID] = None
    watchlist_name: Optional[str] = None
    created_at: datetime

    class Config:
        from_attributes = True


class OrchestratorResearchRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=30, description="Stock ticker (e.g. RELIANCE.NS, AAPL, TCS, INFY)")
    market: Optional[str] = Field(default=None, description="Exchange market: NSE, BSE, NASDAQ, NYSE")
    company_name: Optional[str] = Field(default=None, max_length=255, description="Optional company display name")
    analysis_period: Literal["1mo", "3mo", "6mo", "1y", "2y", "5y"] = Field(default="1y")
    news_window_days: int = Field(default=30, ge=1, le=90)
    news_max_items_per_source: int = Field(default=10, ge=1, le=30)
    include_technical_series: bool = Field(default=False)
    include_forecast: bool = Field(default=True)
    forecast_horizon: Literal["1w", "1m"] = Field(default="1w")
    include_news_items: bool = Field(default=True)
    include_risk: bool = Field(default=True, description="Whether to run Risk Analysis Agent and Devil's Advocate contradiction engine")
    agent_timeout_sec: float = Field(default=75.0, ge=1.0, le=120.0, description="Per-agent parallel execution timeout in seconds")
    persist_history: bool = Field(default=True, description="Whether to persist task & report into user research history")


class OrchestratorResearchResponse(BaseModel):
    success: bool
    orchestrator: str
    orchestration_status: str
    disclaimer: str
    company: Dict[str, Any] = Field(default_factory=dict)
    agent_statuses: Dict[str, Any] = Field(default_factory=dict)
    combined_summary: Dict[str, Any] = Field(default_factory=dict)
    fundamental_analysis: Optional[Dict[str, Any]] = None
    technical_analysis: Optional[Dict[str, Any]] = None
    technical_forecast: Optional[Dict[str, Any]] = None
    news_and_sentiment: Optional[Dict[str, Any]] = None
    risk_analysis: Optional[Dict[str, Any]] = None
    devils_advocate: Optional[Dict[str, Any]] = None
    data_sources: List[Dict[str, Any]] = Field(default_factory=list)
    timestamps: Dict[str, Any] = Field(default_factory=dict)
    limitations: List[str] = Field(default_factory=list)
    errors: List[Dict[str, Any]] = Field(default_factory=list)
    persistence: Dict[str, Any] = Field(default_factory=dict)
    error_code: Optional[str] = None
    error: Optional[str] = None
