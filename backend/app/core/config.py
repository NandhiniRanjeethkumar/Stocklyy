
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET_KEY: str
    GOOGLE_CLIENT_ID: str

    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30

    # News & Sentiment Agent external provider configuration (optional; never exposed in responses)
    FINNHUB_API_KEY: str = ""
    EODHD_API_KEY: str = ""
    SEC_EDGAR_USER_AGENT: str = "StocklyResearchAgent/1.0 research@stockly.local"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
