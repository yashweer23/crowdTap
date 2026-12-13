from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[3] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "crowdTap"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    cors_origins: list[str] = Field(default_factory=list)
    postgres_host: str = "localhost"
    postgres_port: int = Field(default=5432, ge=1, le=65535)
    postgres_db: str = "crowdpulse"
    postgres_user: str = "crowdpulse"
    postgres_password: SecretStr = Field(min_length=1)
    readiness_timeout_seconds: float = Field(default=3.0, ge=1, le=30)

    wikipedia_user_agent: str = Field(
        default="crowdTap/0.2 (English Wikipedia topic research; local development)",
        min_length=10, max_length=300, pattern=r"^[^\r\n]+$",
    )
    wikipedia_timeout_seconds: float = Field(default=6.0, ge=1, le=8)
    wikipedia_max_retries: int = Field(default=1, ge=0, le=2)

    pageviews_max_span_days: int = Field(default=366, ge=1, le=1096)
    pageviews_chunk_days: int = Field(default=90, ge=1, le=180)
    pageviews_budget_seconds: float = Field(default=25, ge=5, le=30)
    pageviews_recent_days: int = Field(default=7, ge=1, le=30)
    pageviews_freshness_seconds: int = Field(default=3600, ge=60, le=86400)
    pageviews_missing_retry_seconds: int = Field(default=21600, ge=60, le=86400)

    @property
    def database_url(self) -> URL:
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
