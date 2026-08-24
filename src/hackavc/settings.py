"""Runtime configuration, read from the environment."""

from __future__ import annotations

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings.

    Values come from environment variables (or a local ``.env``), so the same
    image runs against Postgres in Compose and against anything else in prod.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "postgresql+asyncpg://hackavc:hackavc@localhost:5432/hackavc"
    log_level: str = "INFO"
    sql_echo: bool = False

    # How long the API waits for Postgres to accept connections at startup.
    db_connect_attempts: int = 30
    db_connect_delay_seconds: float = 1.0


def get_settings() -> Settings:
    """Build settings from the current environment."""
    return Settings()
