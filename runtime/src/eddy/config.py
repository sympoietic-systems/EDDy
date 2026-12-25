"""Host-agnostic runtime configuration for EDDY."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["mock", "openai_compat", "nvidia", "openrouter", "sokaris"]


class EddySettings(BaseSettings):
    """Settings loaded from environment variables prefixed with ``EDDY_``."""

    model_config = SettingsConfigDict(
        env_prefix="EDDY_",
        env_file=".env",
        env_file_encoding="utf-8-sig",
        extra="ignore",
    )

    # Active default (resident / general-use) provider & model
    llm_mode: ProviderName = "mock"
    llm_base_url: str = "http://127.0.0.1:8080/v1"
    llm_api_key: str = ""
    llm_model: str = ""

    # Optional launch orchestrator override (empty falls back to llm_mode / llm_model)
    orchestrator_provider: Literal["", "mock", "openai_compat", "nvidia", "openrouter", "sokaris"] = ""
    orchestrator_model: str = ""

    # Cloud provider credentials & base URLs
    nvidia_api_key: str = ""
    nvidia_base_url: str = "https://integrate.api.nvidia.com/v1"

    openrouter_api_key: str = ""
    openrouter_base_url: str = "https://openrouter.ai/api/v1"

    sokaris_api_key: str = ""
    sokaris_base_url: str = "https://token.sokaris.com.cn/v1"

    runs_dir: Path = Path("./runs")
    host: str = "127.0.0.1"
    port: int = 8010
    # Auth token for /operator/* routes (replace before any shared deployment)
    operator_token: str = "change-me-local"
    cors_origins: list[str] = ["http://127.0.0.1:4180", "http://localhost:4180"]
    web_dist_dir: Path | None = None
