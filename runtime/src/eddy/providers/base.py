"""Shared provider contracts, policy errors, and strict JSON extraction."""

from __future__ import annotations

import json
import re
from typing import Any, Literal, Protocol

from pydantic import BaseModel

ProviderLocality = Literal["local", "cloud"]
DataClassification = Literal["local_only", "cloud_eligible"]


class ProviderError(RuntimeError):
    """Raised when a provider call fails due to transport, timeout, or invalid output."""


class ProviderPolicyError(ProviderError):
    """Raised when routing violates data classification locality rules."""


class ProviderCapability(BaseModel):
    """Declared capabilities for one configured LLM provider endpoint."""

    provider_id: str
    model_id: str
    locality: ProviderLocality = "local"
    max_context_tokens: int = 8192
    max_output_tokens: int = 2048
    supports_json_mode: bool = True
    supports_vision: bool = False


class LLMMessage(BaseModel):
    """Single chat message sent to a stateless provider adapter."""

    role: Literal["system", "user", "assistant"]
    content: str


class LLMRequest(BaseModel):
    """Stateless per-turn request envelope."""

    messages: list[LLMMessage]
    temperature: float = 0.7
    max_tokens: int = 800
    response_format_json: bool = True
    data_classification: DataClassification = "local_only"
    logical_action_id: str


class LLMResponse(BaseModel):
    """Normalized provider response with accounting metadata."""

    content: str
    model_id: str
    provider_id: str
    locality: ProviderLocality
    prompt_tokens: int = 0
    completion_tokens: int = 0
    latency_ms: float = 0.0
    finish_reason: str = "stop"


class ProviderAdapter(Protocol):
    """Stateless adapter interface implemented by Mock and OpenAI-compatible backends."""

    capability: ProviderCapability

    async def complete(self, req: LLMRequest) -> LLMResponse: ...

    async def healthcheck(self) -> dict[str, Any]: ...


_THINK_BLOCK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)
_FENCE_RE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract and parse the first JSON object from a model response."""
    cleaned = _THINK_BLOCK_RE.sub("", text).strip()
    stripped = cleaned
    if stripped.startswith("{"):
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    fence_match = _FENCE_RE.search(cleaned)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # Balanced-brace fallback scanning from first '{'
    start = cleaned.find("{")
    if start != -1:
        decoder = json.JSONDecoder()
        try:
            parsed, _ = decoder.raw_decode(cleaned[start:])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    raise ProviderError(f"Could not extract valid JSON object from response: {cleaned[:240]!r}")
