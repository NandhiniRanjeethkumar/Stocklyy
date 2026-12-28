"""
watchlists.py – Pydantic schemas for user-owned multi-watchlists API.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field, field_validator


ALLOWED_WATCHLIST_MARKETS = {"NSE", "BSE", "NASDAQ", "NYSE"}


def _clean_watchlist_name(v: str) -> str:
    cleaned = re.sub(r"\s+", " ", (v or "")).strip()
    if not cleaned:
        raise ValueError("Watchlist name cannot be empty or whitespace only.")
    if len(cleaned) > 80:
        raise ValueError("Watchlist name cannot exceed 80 characters.")
    return cleaned


class WatchlistCreateRequest(BaseModel):
    """Payload to create a new private watchlist (ownership strictly derived from JWT)."""

    name: str = Field(..., min_length=1, max_length=80, examples=["Core India Tech"])

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _clean_watchlist_name(v)


class WatchlistRenameRequest(BaseModel):
    """Payload to rename an existing watchlist owned by the authenticated user."""

    name: str = Field(..., min_length=1, max_length=80, examples=["Large Cap Leaders"])

    @field_validator("name")
    @classmethod
    def validate_name(cls, v: str) -> str:
        return _clean_watchlist_name(v)


class WatchlistItemCreateRequest(BaseModel):
    """Payload to add a verified company/ticker to a watchlist (zero price fetching)."""

    ticker: str = Field(..., min_length=1, max_length=25, examples=["TCS.NS"])
    market: Optional[str] = Field(
        default=None,
        description="Exchange code (NSE, BSE, NASDAQ, NYSE). Inferred from .NS/.BO or defaults to NSE.",
        examples=["NSE"],
    )
    company_name: str = Field(
        ...,
        min_length=1,
        max_length=255,
        description="Verified company name (typically obtained from stock search). Server never fabricates names.",
        examples=["Tata Consultancy Services"],
    )

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        cleaned = (v or "").strip().upper()
        if not cleaned:
            raise ValueError("Ticker symbol cannot be empty or whitespace only.")
        if not re.match(r"^[A-Z0-9.\-_]{1,25}$", cleaned):
            raise ValueError(
                f"Invalid ticker format '{cleaned}'. Allowed characters: letters, digits, dots, hyphens, underscores."
            )
        return cleaned

    @field_validator("market")
    @classmethod
    def validate_market(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        cleaned = str(v).strip().upper()
        if cleaned not in ALLOWED_WATCHLIST_MARKETS:
            raise ValueError(
                f"Unsupported market '{cleaned}'. Allowed markets: {', '.join(sorted(ALLOWED_WATCHLIST_MARKETS))}."
            )
        return cleaned

    @field_validator("company_name")
    @classmethod
    def validate_company_name(cls, v: str) -> str:
        cleaned = re.sub(r"\s+", " ", (v or "")).strip()
        if not cleaned:
            raise ValueError(
                "Company name must be provided explicitly; empty company names cannot be fabricated."
            )
        if len(cleaned) > 255:
            raise ValueError("Company name cannot exceed 255 characters.")
        return cleaned


class WatchlistItemResponse(BaseModel):
    item_id: str
    watchlist_id: str
    ticker: str
    market: str
    company_name: str
    added_at: str


class WatchlistResponse(BaseModel):
    watchlist_id: str
    name: str
    item_count: int
    supports_comparison: bool
    created_at: str
    updated_at: str
    items: List[WatchlistItemResponse] = Field(default_factory=list)


class WatchlistDeleteResponse(BaseModel):
    message: str
    watchlist_id: str


class WatchlistItemDeleteResponse(BaseModel):
    message: str
    watchlist_id: str
    item_id: str


class NormalisedPoint(BaseModel):
    date: str
    normalised_value: float
    pct_change_from_start: float


class NormalisedCompanySeries(BaseModel):
    item_id: str
    ticker: str
    market: str
    company_name: str
    first_valid_date: str
    latest_valid_date: str
    starting_adjusted_close: float
    latest_adjusted_close: float
    period_return_pct: float
    observation_count: int
    missing_timeline_dates_count: int
    points: List[NormalisedPoint] = Field(default_factory=list)


class AlignedComparisonRow(BaseModel):
    date: str
    values: Dict[str, Optional[float]] = Field(default_factory=dict)


class NormalisationMetadata(BaseModel):
    base_value: float = 100.0
    formula: str = "normalised_value = (current_adjusted_close / first_valid_adjusted_close) * 100.0"
    price_basis: str = "auto_adjust=True (corporate-action adjusted daily closes)"
    missing_date_policy: str = "no_price_fabrication_preserve_null"
    scale_separation_note: str = (
        "Normalised series use a common 100.0 starting index for relative comparison; "
        "raw prices and technical indicators are returned separately per company."
    )


class CompanyComparisonResult(BaseModel):
    item_id: str
    ticker: str
    stored_ticker: str
    market: str
    company_name: str
    status: str  # "OK" | "FAILED"
    error_code: Optional[str] = None
    error: Optional[str] = None
    technical_analysis: Optional[Dict[str, Any]] = None


class WatchlistComparisonResponse(BaseModel):
    success: bool
    watchlist_id: str
    watchlist_name: str
    period: str
    series_limit: Optional[int] = None
    comparison_status: str
    comparison_ready: bool
    message: Optional[str] = None
    total_items: int
    succeeded_count: int
    failed_count: int
    normalisation_metadata: NormalisationMetadata
    comparison_dates: List[str] = Field(default_factory=list)
    normalised_series: List[NormalisedCompanySeries] = Field(default_factory=list)
    aligned_timeline: List[AlignedComparisonRow] = Field(default_factory=list)
    companies: List[CompanyComparisonResult] = Field(default_factory=list)
