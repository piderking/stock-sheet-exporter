"""Application configuration loaded from environment variables."""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the Stock Sheet Exporter service."""

    app_title: str = "Stock Sheet Exporter"
    data_provider: str = "live"
    cache_ttl_seconds: int = 300
    max_symbols_per_request: int = 100
    fetch_concurrency: int = 8
    http_timeout_seconds: float = 15.0

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Return a cached Settings instance."""
    return Settings()
