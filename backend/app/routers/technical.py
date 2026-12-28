"""
technical.py – FastAPI router for non-ML Technical Agent
========================================================
Endpoints:
  POST /api/technical/analyze - Compute deterministic technical indicators from live OHLCV data
"""

import logging
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.security import get_current_user
from app.models.user import User
from app.schemas.forecast import (
    TechnicalForecastRequest,
    TechnicalForecastResponse,
)
from app.schemas.technical import (
    TechnicalAnalysisRequest,
    TechnicalAnalysisResponse,
)
from app.services.forecast_service import generate_stock_forecast
from app.services.technical_agent_service import (
    MEASUREMENT_DISCLAIMER,
    analyze_stock_technicals,
)
from ml.technical_agent.forecasting import MANDATORY_FORECAST_DISCLAIMER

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
    response_model=TechnicalAnalysisResponse,
    summary="Calculate technical analysis measurements",
    description=(
        "Fetches historical OHLCV market data, validates integrity and freshness, and "
        "calculates deterministic trend, momentum, volatility, and return indicators "
        "without ML price prediction or buy/sell advice."
    ),
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Technical indicators calculated successfully"},
        400: {"description": "Data validation, insufficient history, or stale data failure"},
        401: {"description": "Authentication required"},
        404: {"description": "Ticker not found or empty dataset returned"},
        422: {"description": "Invalid request payload"},
        502: {"description": "Market data provider timeout or external error"},
        500: {"description": "Internal calculation failure"},
    },
)
def analyze_technical_endpoint(
    request: TechnicalAnalysisRequest,
    current_user: User = Depends(get_current_user),
):
    """Protected endpoint computing non-ML technical indicator measurements for a symbol."""
    try:
        result = analyze_stock_technicals(
            symbol=request.symbol,
            market=request.market,
            period=request.period,
            include_series=request.include_series,
            series_limit=request.series_limit,
        )
    except Exception as exc:
        logger.error(
            f"Unexpected exception analyzing technicals for {request.symbol}: {exc}",
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "agent_name": "Technical Agent",
                "analysis_mode": "deterministic_measurement_non_ml",
                "disclaimer": MEASUREMENT_DISCLAIMER,
                "error_code": "INTERNAL_ERROR",
                "error": "An unexpected error occurred while calculating technical indicators.",
            },
        )

    if not result.get("success"):
        err_code = result.get("error_code") or "BAD_REQUEST"
        http_status = _ERROR_STATUS_MAP.get(err_code, status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=http_status, content=result)

    return JSONResponse(status_code=status.HTTP_200_OK, content=result)


@router.post(
    "/forecast",
    response_model=TechnicalForecastResponse,
    summary="Generate probabilistic statistical stock-price forecast",
    description=(
        "Fetches validated historical adjusted closes, enforces chronological history "
        "requirements (1w >= 126 bars, 1m >= 252 bars), and runs the Phase-E-validated "
        "Shrunk Log-Return Drift + Conformal Interval forecaster with mandatory disclaimer."
    ),
    status_code=status.HTTP_200_OK,
    responses={
        200: {"description": "Probabilistic forecast generated successfully"},
        400: {"description": "Insufficient history, validation error, or stale data"},
        401: {"description": "Authentication required"},
        404: {"description": "Ticker not found or empty dataset"},
        422: {"description": "Invalid request payload"},
        502: {"description": "Market data provider timeout or external error"},
        500: {"description": "Internal forecasting failure"},
    },
)
def forecast_technical_endpoint(
    request: TechnicalForecastRequest,
    current_user: User = Depends(get_current_user),
):
    """Protected endpoint returning central forecast trajectory + 80%/95% intervals."""
    try:
        result = generate_stock_forecast(
            symbol=request.symbol,
            market=request.market,
            horizon=request.horizon,
            period=request.period,
            history_limit=request.history_limit,
        )
    except Exception as exc:
        logger.error(
            f"Unexpected exception forecasting technicals for {request.symbol}: {exc}",
            exc_info=True,
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "agent_name": "Technical Agent Forecasting Module",
                "analysis_mode": "statistical_forecasting_probabilistic",
                "forecast_status": "UNAVAILABLE",
                "mandatory_disclaimer": MANDATORY_FORECAST_DISCLAIMER,
                "error_code": "INTERNAL_ERROR",
                "error": "An unexpected error occurred while generating the forecast.",
            },
        )

    if not result.get("success"):
        err_code = result.get("error_code") or "BAD_REQUEST"
        http_status = _ERROR_STATUS_MAP.get(err_code, status.HTTP_400_BAD_REQUEST)
        return JSONResponse(status_code=http_status, content=result)

    return JSONResponse(status_code=status.HTTP_200_OK, content=result)
