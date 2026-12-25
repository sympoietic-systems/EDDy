"""Modular provider registry and role-based router factory."""

from __future__ import annotations

from pydantic import BaseModel, Field

from eddy.config import EddySettings
from eddy.providers.base import ProviderAdapter, ProviderLocality
from eddy.providers.mock import MockProvider
from eddy.providers.openai_compat import OpenAICompatProvider
from eddy.providers.router import ProviderRouter


class ProviderSpec(BaseModel):
    """Static metadata and defaults for an OpenAI-compatible provider endpoint."""

    provider_id: str
    base_url: str
    locality: ProviderLocality
    default_context_tokens: int = 8192
    default_output_tokens: int = 2048
    extra_headers: dict[str, str] = Field(default_factory=dict)


PROVIDER_PRESETS: dict[str, ProviderSpec] = {
    "openai_compat": ProviderSpec(
        provider_id="openai_compat",
        base_url="http://127.0.0.1:8080/v1",
        locality="local",
        default_context_tokens=8192,
        default_output_tokens=2048,
    ),
    "nvidia": ProviderSpec(
        provider_id="nvidia",
        base_url="https://integrate.api.nvidia.com/v1",
        locality="cloud",
        default_context_tokens=131072,
        default_output_tokens=4096,
    ),
    "openrouter": ProviderSpec(
        provider_id="openrouter",
        base_url="https://openrouter.ai/api/v1",
        locality="cloud",
        default_context_tokens=131072,
        default_output_tokens=4096,
    ),
    "sokaris": ProviderSpec(
        provider_id="sokaris",
        base_url="https://token.sokaris.com.cn/v1",
        locality="cloud",
        default_context_tokens=131072,
        default_output_tokens=4096,
    ),
}

ALL_PROVIDER_IDS: tuple[str, ...] = ("mock", "openai_compat", "nvidia", "openrouter", "sokaris")


def _provider_connection(settings: EddySettings, provider_id: str) -> tuple[str, str]:
    if provider_id == "openai_compat":
        return settings.llm_base_url, settings.llm_api_key
    if provider_id == "nvidia":
        return settings.nvidia_base_url, settings.nvidia_api_key
    if provider_id == "openrouter":
        return settings.openrouter_base_url, settings.openrouter_api_key
    if provider_id == "sokaris":
        return settings.sokaris_base_url, settings.sokaris_api_key
    raise ValueError(f"Unknown OpenAI-compatible provider {provider_id!r}.")


def build_adapter(
    settings: EddySettings,
    provider_id: str,
    *,
    model_override: str = "",
    adapter_id: str | None = None,
    base_url_override: str | None = None,
) -> ProviderAdapter:
    """Build a single stateless provider adapter from settings and preset metadata."""
    if provider_id == "mock":
        return MockProvider(provider_id=adapter_id or "mock")

    if provider_id not in PROVIDER_PRESETS:
        raise ValueError(
            f"Unknown provider {provider_id!r}. Valid options: {', '.join(ALL_PROVIDER_IDS)}."
        )

    preset = PROVIDER_PRESETS[provider_id]
    configured_url, api_key = _provider_connection(settings, provider_id)
    base_url = base_url_override or configured_url or preset.base_url
    model_id = model_override or settings.llm_model

    return OpenAICompatProvider(
        base_url=base_url,
        api_key=api_key,
        model_id=model_id,
        provider_id=adapter_id or preset.provider_id,
        locality=preset.locality,
        max_context_tokens=preset.default_context_tokens,
        max_output_tokens=preset.default_output_tokens,
        extra_headers=preset.extra_headers or None,
    )


def build_provider_router(
    settings: EddySettings,
    *,
    provider_override: str | None = None,
    orchestrator_provider_override: str | None = None,
) -> ProviderRouter:
    """Register all modular providers and configure optional orchestrator routing."""
    providers: dict[str, ProviderAdapter] = {
        pid: build_adapter(settings, pid) for pid in ALL_PROVIDER_IDS
    }

    default_id = provider_override or settings.llm_mode
    if default_id not in providers:
        raise ValueError(
            f"Unknown provider {default_id!r}. Valid options: {', '.join(ALL_PROVIDER_IDS)}."
        )

    if orchestrator_provider_override is not None:
        orch_target = orchestrator_provider_override
        orch_model = settings.orchestrator_model or settings.llm_model
    elif provider_override is not None:
        orch_target = provider_override
        orch_model = (
            (settings.orchestrator_model or settings.llm_model)
            if provider_override == settings.orchestrator_provider
            else settings.llm_model
        )
    else:
        orch_target = settings.orchestrator_provider or default_id
        orch_model = settings.orchestrator_model or settings.llm_model

    if orch_target not in providers:
        raise ValueError(
            f"Unknown orchestrator provider {orch_target!r}. "
            f"Valid options: {', '.join(ALL_PROVIDER_IDS)}."
        )

    orchestrator_provider_id: str | None = None

    if not (orch_target == "mock" and default_id == "mock") and (
        orch_target != default_id or orch_model != settings.llm_model
    ):
        providers["orchestrator"] = build_adapter(
            settings,
            orch_target,
            model_override=orch_model,
            adapter_id=f"{orch_target}:orchestrator",
        )
        orchestrator_provider_id = "orchestrator"

    return ProviderRouter(
        providers=providers,
        default_provider_id=default_id,
        orchestrator_provider_id=orchestrator_provider_id,
    )
