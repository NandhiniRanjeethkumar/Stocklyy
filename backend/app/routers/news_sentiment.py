"""
news_sentiment.py — FastAPI router for News & Sentiment Agent
=============================================================
Endpoints:
  POST /api/news-sentiment/analyze   - Retrieve live news & official announcements and run FinBERT
  GET  /api/news-sentiment/providers - List configured/credential-gated news & filing providers
"""

import logging
from fastapi import APIRouter, Depends, status
from fastapi.responses import JSONResponse

from app.core.security import get_current_user
from app.models.user import User
from app.schemas.news_sentiment import NewsSentimentRequest, NewsSentimentResponse
from app.services.news_sentiment_service import (
    SENTIMENT_DISCLAIMER,
    analyze_news_sentiment,
    list_provider_permissions,
)

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get(
    "/providers",
    summary="List News & Official Announcement Providers and Licensing Permissions",
    status_code=status.HTTP_200_OK,
)
def get_news_providers_endpoint(current_user: User = Depends(get_current_user)):
    return {"providers": list_provider_permissions()}


@router.post(
    "/analyze",
    response_model=NewsSentimentResponse,
    summary="Acquire live financial news & official announcements and run Task 13.2 FinBERT sentiment",
    status_code=status.HTTP_200_OK,
)
def analyze_news_sentiment_endpoint(
    request: NewsSentimentRequest,
    current_user: User = Depends(get_current_user),
):
    try:
        result = analyze_news_sentiment(
            symbol=request.symbol,
            market=request.market,
            window_days=request.window_days,
            max_items_per_source=request.max_items_per_source,
            include_ir_discovery=request.include_ir_discovery,
            ir_feed_url=request.ir_feed_url,
            include_items=request.include_items,
        )
    except Exception as exc:
        logger.error(f"Unexpected exception analyzing news sentiment for {request.symbol}: {exc}", exc_info=True)
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content={
                "success": False,
                "agent_name": "News & Sentiment Agent",
                "sentiment_status": "INTERNAL_ERROR",
                "disclaimer": SENTIMENT_DISCLAIMER,
                "error_code": "INTERNAL_ERROR",
                "error": "An unexpected error occurred while retrieving and classifying news sentiment.",
            },
        )

    if not result.get("success"):
        err_code = result.get("error_code")
        http_status = (
            status.HTTP_500_INTERNAL_SERVER_ERROR
            if err_code == "MODEL_INTEGRITY_ERROR"
            else status.HTTP_400_BAD_REQUEST
        )
        return JSONResponse(status_code=http_status, content=result)
    return JSONResponse(status_code=status.HTTP_200_OK, content=result)
