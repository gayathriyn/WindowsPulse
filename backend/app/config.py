"""Application configuration, loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BACKEND_DIR / "data"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WINDOWSPULSE_", env_file=".env", extra="ignore"
    )

    app_name: str = "WindowsPulse"
    version: str = "1.0.0"
    environment: str = "development"

    # SQLite by default. Swap this URL for PostgreSQL later without changing code.
    database_url: str = f"sqlite:///{(DATA_DIR / 'windowspulse.db').as_posix()}"
    sql_echo: bool = False

    # Telemetry pipeline
    monitor_enabled: bool = True
    sampling_interval_seconds: float = 2.0
    process_snapshot_interval_seconds: float = 30.0
    retention_hours: int = 72
    cleanup_interval_seconds: float = 3600.0
    max_process_snapshots: int = 40
    event_import_limit: int = 200

    # API
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    log_level: str = "INFO"

    # Reports
    report_dir: str = str(DATA_DIR / "reports")

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
