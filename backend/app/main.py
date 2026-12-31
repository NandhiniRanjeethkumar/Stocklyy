
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers import (
    auth,
    research,
    stocks,
    watchlist,
    watchlists,
    preferences,
    company,
    fundamental,
    technical,
    news_sentiment,
    risk,
)

from ml.news_sentiment.download_model import download_finbert_model


app = FastAPI(
    title="Multi-Agent Stock Research Analyst API",
    description="User authentication, research workspace and stock market data",
    version="1.0.0"
)


# Download and verify FinBERT artifacts before serving requests.
@app.on_event("startup")
def initialize_finbert_model():
    download_finbert_model()


# Allow the React development server to communicate with FastAPI
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "https://stocklyy-1.onrender.com"
    ],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Authentication routes
app.include_router(
    auth.router,
    prefix="/auth",
    tags=["Authentication"]
)


# Research routes
app.include_router(
    research.router,
    prefix="/research",
    tags=["Research"]
)


# Stock data routes
app.include_router(
    stocks.router
)


# Watchlist routes (legacy single flat list preserved)
app.include_router(
    watchlist.router,
    prefix="/watchlist",
    tags=["Watchlist"]
)


# Multi-watchlist routes (user-owned named watchlists & items)
app.include_router(
    watchlists.router,
    prefix="/api/watchlists",
    tags=["Watchlists"]
)


# User preferences routes
app.include_router(
    preferences.router,
    prefix="/preferences",
    tags=["Preferences"]
)


# Company profile and financial statements routes
app.include_router(
    company.router
)


# Fundamental Agent analysis routes
app.include_router(
    fundamental.router,
    prefix="/api/fundamental",
    tags=["Fundamental Agent"]
)

app.include_router(
    fundamental.router,
    prefix="/fundamental",
    tags=["Fundamental Agent"],
    include_in_schema=False
)


# Technical Agent analytical routes
app.include_router(
    technical.router,
    prefix="/api/technical",
    tags=["Technical Agent"]
)


# News & Sentiment Agent routes
app.include_router(
    news_sentiment.router,
    prefix="/api/news-sentiment",
    tags=["News & Sentiment Agent"]
)


# Risk Analysis Agent & Devil's Advocate routes
app.include_router(
    risk.router,
    prefix="/api/risk",
    tags=["Risk Analysis Agent"]
)


@app.get("/")
def root():
    return {"message": "Stock Research Analyst API is running"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
