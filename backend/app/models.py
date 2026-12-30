import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, ForeignKey, UniqueConstraint, Text, Boolean, Integer, Float
from sqlalchemy.orm import relationship
from app.database import Base

def generate_uuid():
    return str(uuid.uuid4())

def local_now():
    return datetime.now()

def utc_now():
    return datetime.now()

class User(Base):
    __tablename__ = "users"

    user_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    full_name = Column(String(255), nullable=False)
    email = Column(String(255), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    # Relationships
    saved_stocks = relationship("SavedStock", back_populates="user", cascade="all, delete-orphan")
    preferences = relationship("UserPreference", back_populates="user", uselist=False, cascade="all, delete-orphan")
    research_tasks = relationship("ResearchTask", back_populates="user", cascade="all, delete-orphan")
    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")
    collected_market_data = relationship("MarketDataCollection", back_populates="user", cascade="all, delete-orphan")
    fundamental_analyses = relationship("FundamentalAnalysis", back_populates="user", cascade="all, delete-orphan")
    technical_analyses = relationship("TechnicalAnalysis", back_populates="user", cascade="all, delete-orphan")
    news_sentiment_analyses = relationship("NewsSentimentAnalysis", back_populates="user", cascade="all, delete-orphan")
    risk_analyses = relationship("RiskAnalysis", back_populates="user", cascade="all, delete-orphan")
    supervisor_runs = relationship("SupervisorOrchestrationRun", back_populates="user", cascade="all, delete-orphan")
    unified_reports = relationship("UnifiedResearchReport", back_populates="user", cascade="all, delete-orphan")


class UserPreference(Base):
    __tablename__ = "user_preferences"

    preference_id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), unique=True, nullable=False)
    preferred_market = Column(String(20), default="NASDAQ", nullable=False)  # NSE, BSE, NASDAQ, NYSE
    default_analysis_period = Column(String(20), default="1 Year", nullable=False)  # 1 Month, 3 Months, 6 Months, 1 Year, 5 Years
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    user = relationship("User", back_populates="preferences")


class SavedStock(Base):
    __tablename__ = "saved_stocks"

    saved_stock_id = Column(String(36), primary_key=True, default=generate_uuid)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "ticker", name="uq_user_ticker"),
    )

    user = relationship("User", back_populates="saved_stocks")


class ResearchTask(Base):
    __tablename__ = "research_tasks"

    task_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)
    requested_period = Column(String(20), nullable=False)
    status = Column(String(30), default="Pending", nullable=False)  # Pending, Processing, Completed, Failed
    created_at = Column(DateTime, default=utc_now, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="research_tasks")
    report = relationship("ResearchReport", back_populates="task", uselist=False, cascade="all, delete-orphan")


class ResearchReport(Base):
    __tablename__ = "research_reports"

    report_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    task_id = Column(String(36), ForeignKey("research_tasks.task_id", ondelete="CASCADE"), unique=True, nullable=False)
    report_content = Column(Text, nullable=False)
    summary = Column(Text, nullable=True)
    limitations = Column(Text, nullable=True)
    structured_data = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    task = relationship("ResearchTask", back_populates="report")


class UserSession(Base):
    __tablename__ = "user_sessions"

    session_id = Column(String(64), primary_key=True, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    last_activity = Column(DateTime, default=utc_now, nullable=False)
    expires_at = Column(DateTime, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)

    user = relationship("User", back_populates="sessions")


class MarketDataCollection(Base):
    __tablename__ = "market_data_collections"

    collection_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)  # NSE, BSE, NASDAQ, NYSE
    country = Column(String(50), nullable=True)  # India, United States
    start_date = Column(String(30), nullable=True)
    end_date = Column(String(30), nullable=True)
    interval = Column(String(10), default="1d", nullable=False)
    data_source = Column(String(100), default="Yahoo Finance (yfinance API)", nullable=False)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    record_count = Column(Integer, default=0, nullable=False)
    validation_status = Column(String(20), default="PASSED", nullable=False)
    validation_summary = Column(Text, nullable=True)
    ohlcv_data = Column(Text, nullable=True)
    company_profile = Column(Text, nullable=True)
    financial_statements = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="collected_market_data")


class FundamentalAnalysis(Base):
    __tablename__ = "fundamental_analyses"

    analysis_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)  # NSE, BSE, NASDAQ, NYSE
    currency = Column(String(10), default="USD", nullable=False)
    reporting_period = Column(String(50), nullable=True)
    data_source = Column(String(100), default="Yahoo Finance (yfinance API)", nullable=False)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    overall_score = Column(Float, default=0.0, nullable=False)
    overall_verdict = Column(String(50), default="Neutral", nullable=False)
    metrics = Column(Text, nullable=True)  # JSON string of all calculated ratios
    historical_trends = Column(Text, nullable=True)  # JSON string of multi-year performance
    peer_comparison = Column(Text, nullable=True)  # JSON string of peer benchmarks
    risk_observations = Column(Text, nullable=True)  # JSON string of strengths & risks
    missing_data_audit = Column(Text, nullable=True)  # JSON string of data gaps
    executive_summary = Column(Text, nullable=True)  # AI-synthesized narrative
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="fundamental_analyses")


class TechnicalAnalysis(Base):
    __tablename__ = "technical_analyses"

    analysis_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)  # NSE, BSE, NASDAQ, NYSE
    currency = Column(String(10), default="USD", nullable=False)
    period = Column(String(20), default="1 Year", nullable=False)
    forecast_days = Column(Integer, default=14, nullable=False)
    data_source = Column(String(100), default="Yahoo Finance (yfinance API)", nullable=False)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    overall_signal = Column(String(50), default="Mixed Signals", nullable=False)
    technical_score = Column(Float, default=50.0, nullable=False)
    trend_summary = Column(Text, nullable=True)       # JSON
    indicators_snapshot = Column(Text, nullable=True) # JSON
    volatility_metrics = Column(Text, nullable=True)  # JSON
    conditions_detected = Column(Text, nullable=True) # JSON
    chart_series = Column(Text, nullable=True)        # JSON (historical + indicators)
    forecast_data = Column(Text, nullable=True)       # JSON (ML projections + live metrics)
    executive_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="technical_analyses")


class NewsSentimentAnalysis(Base):
    __tablename__ = "news_sentiment_analyses"

    analysis_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)  # NSE, BSE, NASDAQ, NYSE
    data_sources = Column(String(255), default="Yahoo Finance & Permitted Financial Feeds", nullable=False)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    overall_sentiment = Column(String(30), default="Neutral", nullable=False)  # Positive, Negative, Neutral
    sentiment_score = Column(Float, default=0.0, nullable=False)  # -100 to +100
    article_count = Column(Integer, default=0, nullable=False)
    sentiment_breakdown = Column(Text, nullable=True)      # JSON
    event_summaries = Column(Text, nullable=True)          # JSON
    articles = Column(Text, nullable=True)                 # JSON
    official_announcements = Column(Text, nullable=True)   # JSON
    conflicts_and_uncertainties = Column(Text, nullable=True)  # JSON
    executive_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="news_sentiment_analyses")


class RiskAnalysis(Base):
    __tablename__ = "risk_analyses"

    analysis_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)  # NSE, BSE, NASDAQ, NYSE
    period = Column(String(20), default="1 Year", nullable=False)
    data_sources = Column(String(255), default="Cross-Agent Telemetry (Agents 3, 4 & 5)", nullable=False)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    overall_risk_level = Column(String(30), default="Moderate", nullable=False)
    risk_score = Column(Float, default=50.0, nullable=False)           # 0 (Low Risk) to 100 (Critical Risk)
    reliability_score = Column(Float, default=75.0, nullable=False)   # 0 (Low Confidence) to 100 (High Reliability)
    reliability_grade = Column(String(5), default="B", nullable=False)
    volatility_drawdown = Column(Text, nullable=True)      # JSON
    financial_sector_risks = Column(Text, nullable=True)   # JSON
    cross_agent_conflicts = Column(Text, nullable=True)    # JSON
    missing_outdated_audit = Column(Text, nullable=True)   # JSON
    alternative_scenarios = Column(Text, nullable=True)    # JSON
    uncertainty_limitations = Column(Text, nullable=True)  # JSON
    agent_snapshots = Column(Text, nullable=True)          # JSON
    executive_summary = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="risk_analyses")


class SupervisorOrchestrationRun(Base):
    __tablename__ = "supervisor_orchestration_runs"

    run_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    request_prompt = Column(Text, nullable=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)
    period = Column(String(20), default="1 Year", nullable=False)
    max_retries = Column(Integer, default=2, nullable=False)
    status = Column(String(30), default="Completed", nullable=False)  # Completed, Partial (Degraded), Failed
    parsed_intent = Column(Text, nullable=True)          # JSON
    research_plan = Column(Text, nullable=True)          # JSON
    step_statuses = Column(Text, nullable=True)          # JSON
    retry_counts = Column(Text, nullable=True)           # JSON
    execution_trace = Column(Text, nullable=True)        # JSON
    validation_report = Column(Text, nullable=True)      # JSON
    agent_outputs = Column(Text, nullable=True)          # JSON
    conflicting_findings = Column(Text, nullable=True)   # JSON
    unavailable_agents = Column(Text, nullable=True)     # JSON
    final_report = Column(Text, nullable=True)           # JSON
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    completed_at = Column(DateTime, nullable=True)

    user = relationship("User", back_populates="supervisor_runs")


class UnifiedResearchReport(Base):
    __tablename__ = "unified_research_reports"

    report_id = Column(String(36), primary_key=True, default=generate_uuid, index=True)
    user_id = Column(String(36), ForeignKey("users.user_id", ondelete="CASCADE"), nullable=False, index=True)
    supervisor_run_id = Column(String(36), nullable=True)
    ticker = Column(String(20), nullable=False)
    company_name = Column(String(255), nullable=True)
    market = Column(String(20), nullable=False)
    period = Column(String(20), default="1 Year", nullable=False)
    status = Column(String(30), default="Completed", nullable=False)
    company_overview = Column(Text, nullable=True)         # JSON
    fundamental_section = Column(Text, nullable=True)      # JSON
    technical_section = Column(Text, nullable=True)        # JSON
    news_sentiment_section = Column(Text, nullable=True)   # JSON
    risk_assessment_section = Column(Text, nullable=True)  # JSON
    conflicting_findings = Column(Text, nullable=True)     # JSON
    sources_and_timestamps = Column(Text, nullable=True)   # JSON
    limitations_uncertainty = Column(Text, nullable=True)  # JSON
    evidence_classification = Column(Text, nullable=True)  # JSON (Factual vs Calculated vs AI Interpretation)
    markdown_content = Column(Text, nullable=True)         # Full downloadable Markdown document
    executive_takeaway = Column(Text, nullable=True)
    retrieved_at = Column(DateTime, default=utc_now, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    user = relationship("User", back_populates="unified_reports")



