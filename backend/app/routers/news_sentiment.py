"""
News and Sentiment Analysis Router
Agent 5: Endpoints for executing financial news & corporate announcement analysis,
retrieving sentiment model benchmark details, listing history, and managing saved reports.
"""

from datetime import datetime, timezone
import json
from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import get_current_user
from app.models import NewsSentimentAnalysis, User
from app.schemas import NewsSentimentAnalyzeRequest, NewsSentimentSummary
from app.services.market_data import DEFAULT_TICKERS
from app.services.news_sentiment_agent import (
    get_sentiment_benchmark_summary,
    run_news_sentiment_analysis,
)

router = APIRouter(prefix="/api/news-sentiment", tags=["Agent 5: News & Sentiment Analysis"])


@router.get("/model-info")
def get_sentiment_model_benchmark():
    """Returns Financial PhraseBank dataset stats and multi-model NLP benchmark results."""
    return get_sentiment_benchmark_summary()


@router.post("/analyze", status_code=status.HTTP_201_CREATED)
def perform_news_sentiment_analysis(
    payload: NewsSentimentAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Executes Agent 5 News & Sentiment Analysis:
    - Retrieves recent financial news from permitted public sources
    - Extracts official company announcements / SEC filings
    - Classifies sentiment (Positive, Negative, Neutral) via trained NLP models
    - Detects & summarizes Earnings, Acquisitions / M&A, and Regulatory events
    - Attaches source links & publication dates
    - Identifies conflicting reports & uncertain / speculative claims
    Upserts the report in PostgreSQL per (user, ticker, market) to avoid duplicate cards.
    """
    market_upper = payload.market.strip().upper()
    clean_ticker = payload.ticker.strip().upper()

    market_stocks = [s for s in DEFAULT_TICKERS if s["market"].upper() == market_upper]
    if not any(s["ticker"].upper() == clean_ticker for s in market_stocks):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Company symbol '{payload.ticker}' is not listed on the {market_upper} exchange. Please select a valid company.",
        )

    try:
        analysis_data = run_news_sentiment_analysis(
            ticker=clean_ticker,
            market=market_upper,
            company_name=payload.company_name,
            max_articles=payload.max_articles or 20,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to retrieve financial news for sentiment analysis: {exc}",
        )

    now_utc = datetime.now(timezone.utc)
    existing_rows = (
        db.query(NewsSentimentAnalysis)
        .filter(
            NewsSentimentAnalysis.user_id == current_user.user_id,
            NewsSentimentAnalysis.ticker == analysis_data["ticker"],
            NewsSentimentAnalysis.market == analysis_data["market"],
        )
        .order_by(NewsSentimentAnalysis.retrieved_at.desc())
        .all()
    )

    if existing_rows:
        db_entry = existing_rows[0]
        for dup in existing_rows[1:]:
            db.delete(dup)
        db_entry.company_name = analysis_data["company_name"]
        db_entry.data_sources = analysis_data["data_sources"]
        db_entry.retrieved_at = now_utc
        db_entry.overall_sentiment = analysis_data["overall_sentiment"]
        db_entry.sentiment_score = analysis_data["sentiment_score"]
        db_entry.article_count = analysis_data["article_count"]
        db_entry.sentiment_breakdown = json.dumps(analysis_data["sentiment_breakdown"])
        db_entry.event_summaries = json.dumps(analysis_data["event_summaries"])
        db_entry.official_announcements = json.dumps(analysis_data["official_announcements"])
        db_entry.conflicts_and_uncertainties = json.dumps(analysis_data["conflicts_and_uncertainties"])
        db_entry.articles = json.dumps(analysis_data["articles"])
        db_entry.executive_summary = analysis_data["executive_summary"]
    else:
        db_entry = NewsSentimentAnalysis(
            user_id=current_user.user_id,
            ticker=analysis_data["ticker"],
            company_name=analysis_data["company_name"],
            market=analysis_data["market"],
            data_sources=analysis_data["data_sources"],
            retrieved_at=now_utc,
            overall_sentiment=analysis_data["overall_sentiment"],
            sentiment_score=analysis_data["sentiment_score"],
            article_count=analysis_data["article_count"],
            sentiment_breakdown=json.dumps(analysis_data["sentiment_breakdown"]),
            event_summaries=json.dumps(analysis_data["event_summaries"]),
            official_announcements=json.dumps(analysis_data["official_announcements"]),
            conflicts_and_uncertainties=json.dumps(analysis_data["conflicts_and_uncertainties"]),
            articles=json.dumps(analysis_data["articles"]),
            executive_summary=analysis_data["executive_summary"],
            created_at=now_utc,
        )
        db.add(db_entry)

    db.commit()
    db.refresh(db_entry)

    return {
        "analysis_id": db_entry.analysis_id,
        **analysis_data,
    }


@router.get("/history", response_model=List[NewsSentimentSummary])
def get_news_sentiment_history(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves latest unique news & sentiment reports per (ticker, market)."""
    records = (
        db.query(NewsSentimentAnalysis)
        .filter(NewsSentimentAnalysis.user_id == current_user.user_id)
        .order_by(NewsSentimentAnalysis.retrieved_at.desc())
        .all()
    )
    seen = set()
    unique = []
    for r in records:
        key = (r.ticker.strip().upper(), r.market.strip().upper())
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


@router.get("/{analysis_id}")
def get_news_sentiment_detail(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Retrieves full details of a saved news & sentiment analysis report."""
    rec = (
        db.query(NewsSentimentAnalysis)
        .filter(
            NewsSentimentAnalysis.analysis_id == analysis_id,
            NewsSentimentAnalysis.user_id == current_user.user_id,
        )
        .first()
    )

    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="News sentiment report not found or unauthorized.",
        )

    return {
        "analysis_id": rec.analysis_id,
        "ticker": rec.ticker,
        "company_name": rec.company_name,
        "market": rec.market,
        "data_sources": rec.data_sources,
        "retrieved_at_utc": rec.retrieved_at.isoformat(),
        "retrieved_at_local": rec.retrieved_at.strftime("%Y-%m-%d %H:%M:%S"),
        "overall_sentiment": rec.overall_sentiment,
        "sentiment_score": rec.sentiment_score,
        "article_count": rec.article_count,
        "sentiment_breakdown": json.loads(rec.sentiment_breakdown) if rec.sentiment_breakdown else {},
        "event_summaries": json.loads(rec.event_summaries) if rec.event_summaries else [],
        "official_announcements": json.loads(rec.official_announcements) if rec.official_announcements else [],
        "conflicts_and_uncertainties": json.loads(rec.conflicts_and_uncertainties) if rec.conflicts_and_uncertainties else {},
        "articles": json.loads(rec.articles) if rec.articles else [],
        "model_benchmark": get_sentiment_benchmark_summary(),
        "executive_summary": rec.executive_summary,
    }


@router.delete("/{analysis_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_news_sentiment_analysis(
    analysis_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes a saved news & sentiment report."""
    rec = (
        db.query(NewsSentimentAnalysis)
        .filter(
            NewsSentimentAnalysis.analysis_id == analysis_id,
            NewsSentimentAnalysis.user_id == current_user.user_id,
        )
        .first()
    )

    if not rec:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="News sentiment report not found.",
        )

    db.delete(rec)
    db.commit()
    return None
