"""
risk.py — FastAPI router for Risk Analysis Agent & Devil's Advocate Engine
==========================================================================
Endpoints:
  POST /api/risk/analyze - Compute live historical risk, promoted NSE ML volatility/EVT
                           tail estimates, deterministic fallbacks, downside scenarios,
                           and cross-agent Devil's Advocate challenges.
"""

from __future__ import annotations

import logging
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.security import get_current_user
from app.models.user import User
from app.schemas.risk import RiskAnalysisRequest, RiskAnalysisResponse
from app.services.risk_agent_service import (
    RISK_MANDATORY_DISCLAIMER,
    analyze_stock_risk,
)

logger = logging.getLogger(__name__)
router = APIRouter()

_ERROR_STATUS_MAP = {
    "NOT_FOUND": status.HTTP_404_NOT_FOUND,
    "EMPTY_DATASET": status.HTTP_404_NOT_FOUND,
    "TIMEOUT": status.HTTP_502_BAD_GATEWAY,
    "PROVIDER_ERROR": status.HTTP_502_BAD_GATEWAY,
    "CALCULATION_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR,
}


@router.post(
    "/analyze",
    response_model=RiskAnalysisResponse,
    summary="Run quantitative Risk Analysis and Devil's Advocate contradiction checks",
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Risk analysis completed successfully"},
        400: {"description": "Invalid ticker, insufficient history, or stale market data"},
        401: {"description": "Authentication required"},
        404: {"description": "Ticker not found or empty market data returned"},
        422: {"description": "Invalid request payload"},
        502: {"description": "Market data provider timeout or external error"},
        500: {"description": "Internal calculation failure"},
    },
)
def analyze_risk_endpoint(
    request: RiskAnalysisRequest,
    current_user: User = Depends(get_current_user),
):
    """Protected endpoint returning quantitative risk measurements, promoted ML estimates, fallbacks, and Devil's Advocate flags."""
    try:
        result = analyze_stock_risk(
            symbol=request.symbol,
            market=request.market,
            horizon=request.horizon,
            period=request.period,
            upstream_outputs=request.upstream_outputs,
        )
    except Exception as exc:
        logger.error(f"Unexpected exception analyzing risk for {request.symbol}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "agent_name": "Risk Analysis Agent",
                "analysis_mode": "quantitative_risk_and_devils_advocate",
                "risk_status": "UNAVAILABLE",
                "disclaimer": RISK_MANDATORY_DISCLAIMER,
                "error_code": "INTERNAL_ERROR",
                "error": "An unexpected error occurred while running Risk Analysis.",
            },
        )

    if not result.get("success"):
        err_code = result.get("error_code") or "BAD_REQUEST"
        http_status = _ERROR_STATUS_MAP.get(err_code, status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=http_status, content=result)

    return JSONResponse(status_code=status.HTTP_200_OK, content=result)
