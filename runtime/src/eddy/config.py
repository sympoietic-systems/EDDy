"""Host-agnostic runtime configuration for EDDY."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class EddySettings(BaseSettings):
    """Settings loaded from environment variables prefixed with ``EDDY_``."""

    model_config = SettingsConfigDict(
        env_prefix="EDDY_",
        env_file=".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    llm_mode: Literal["mock", "openai_compat"] = "mock"
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_api_key: str = ""
    llm_model: str = ""

    runs_dir: Path = Path("./runs")
    host: str = "127.0.0.1"
    port: int = 8010
    # Auth token for /operator/* routes (replace before any shared deployment)
    operator_token: str = "change-me-local"
    cors_origins: list[str] = ["http://127.0.0.1:4180", "http://localhost:4180"]
    web_dist_dir: Path | None = None
