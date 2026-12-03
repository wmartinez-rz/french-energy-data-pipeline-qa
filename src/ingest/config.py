"""Typed configuration loaded from environment variables and `.env`."""

from __future__ import annotations

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for the ingestion pipeline."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    postgres_host: str = Field(default="localhost")
    postgres_port: int = Field(default=5433, ge=1, le=65535)
    postgres_db: str = Field(default="energy_fr")
    postgres_user: str = Field(default="energy_user")
    postgres_password: str = Field(default="energy_dev_password")
    postgres_sslmode: str = Field(default="prefer")

    eco2mix_api_url: str = Field(
        default=(
            "https://odre.opendatasoft.com/api/explore/v2.1/"
            "catalog/datasets/eco2mix-regional-tr/records"
        )
    )
    regions_geojson_url: str = Field(
        default=(
            "https://raw.githubusercontent.com/gregoiredavid/"
            "france-geojson/master/regions-version-simplifiee.geojson"
        )
    )

    ingest_default_days: int = Field(default=7, ge=1, le=60)
    http_timeout_seconds: float = Field(default=30.0, gt=0)
    http_max_retries: int = Field(default=3, ge=1, le=10)
    log_level: str = Field(default="INFO")

    @property
    def postgres_dsn(self) -> str:
        """Build a PostgreSQL connection URI for psycopg."""
        return (
            f"postgresql://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
            f"?sslmode={self.postgres_sslmode}"
        )


def get_settings() -> Settings:
    """Instantiate and return application settings."""
    return Settings()
