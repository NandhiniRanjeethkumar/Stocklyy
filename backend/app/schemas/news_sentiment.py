"""Pydantic schemas for News & Sentiment Agent routes."""

from __future__ import annotations

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class NewsSentimentRequest(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=30, description="Stock ticker (e.g. RELIANCE.NS, AAPL, INFY)")
    market: Optional[str] = Field(default=None, description="Exchange market: NSE, BSE, NASDAQ, NYSE")
    window_days: int = Field(default=30, ge=1, le=90, description="Lookback window in days (1..90, e.g. 7, 30, 90)")
    max_items_per_source: int = Field(default=15, ge=1, le=30, description="Maximum items retrieved per provider")
    include_ir_discovery: bool = Field(default=True, description="Whether to probe official corporate website for IR RSS/Atom feeds")
    ir_feed_url: Optional[str] = Field(default=None, description="Optional explicit official corporate IR RSS/Atom URL")
    include_items: bool = Field(default=True, description="Whether to return classified item list alongside aggregated summaries")


class NewsSentimentResponse(BaseModel):
    success: bool
    agent_name: str
    sentiment_status: str
    disclaimer: str
    metadata: Dict[str, Any] = Field(default_factory=dict)
    model: Dict[str, Any] = Field(default_factory=dict)
    summary: Dict[str, Any] = Field(default_factory=dict)
    provider_statuses: List[Dict[str, Any]] = Field(default_factory=list)
    items: List[Dict[str, Any]] = Field(default_factory=list)
    error_code: Optional[str] = None
    error: Optional[str] = None
