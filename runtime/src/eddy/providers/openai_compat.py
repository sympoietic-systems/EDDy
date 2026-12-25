"""OpenAI-compatible stateless HTTP adapter (llama-server, cloud gateways, etc.)."""

from __future__ import annotations

import time
from typing import Any

import httpx

from eddy.providers.base import (
    LLMRequest,
    LLMResponse,
    ProviderCapability,
    ProviderError,
    ProviderLocality,
    ProviderPolicyError,
)


class OpenAICompatProvider:
    """Stateless client for ``/v1/chat/completions`` endpoints."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str = "",
        model_id: str = "",
        provider_id: str = "openai_compat",
        locality: ProviderLocality = "local",
        max_context_tokens: int = 8192,
        max_output_tokens: int = 2048,
        supports_json_mode: bool = True,
        supports_vision: bool = False,
        timeout_seconds: float = 120.0,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.timeout_seconds = timeout_seconds
        self.extra_headers = dict(extra_headers) if extra_headers else {}
        self.capability = ProviderCapability(
            provider_id=provider_id,
            model_id=model_id,
            locality=locality,
            max_context_tokens=max_context_tokens,
            max_output_tokens=max_output_tokens,
            supports_json_mode=supports_json_mode,
            supports_vision=supports_vision,
        )

    def _headers(self) -> dict[str, str]:
        headers = {k: v for k, v in self.extra_headers.items()}
        headers["Content-Type"] = "application/json"
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    async def _resolve_model(self, client: httpx.AsyncClient) -> str:
        if self.capability.model_id:
            return self.capability.model_id
        try:
            resp = await client.get(f"{self.base_url}/models", headers=self._headers())
            resp.raise_for_status()
            data = resp.json()
            models = data.get("data", [])
            if models and isinstance(models[0], dict) and models[0].get("id"):
                resolved = str(models[0]["id"])
                self.capability.model_id = resolved
                return resolved
        except Exception as exc:
            raise ProviderError(f"Failed to resolve model from {self.base_url}/models: {exc}") from exc
        raise ProviderError(f"No models reported by {self.base_url}/models")

    async def complete(self, req: LLMRequest) -> LLMResponse:
        # Enforce locality policy BEFORE any network I/O
        if req.data_classification == "local_only" and self.capability.locality != "local":
            raise ProviderPolicyError(
                f"Blocked local_only request {req.logical_action_id!r} from routing "
                f"to non-local provider {self.capability.provider_id!r}."
            )

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
            model_id = await self._resolve_model(client)
            payload: dict[str, Any] = {
                "model": model_id,
                "messages": [m.model_dump() for m in req.messages],
                "temperature": req.temperature,
                "max_tokens": min(req.max_tokens, self.capability.max_output_tokens),
            }
            if req.response_format_json and self.capability.supports_json_mode:
                payload["response_format"] = {"type": "json_object"}

            try:
                resp = await client.post(
                    f"{self.base_url}/chat/completions",
                    headers=self._headers(),
                    json=payload,
                )
                resp.raise_for_status()
                body = resp.json()
            except httpx.HTTPError as exc:
                detail = str(exc)
                msg = f"{type(exc).__name__}: {detail}" if detail else type(exc).__name__
                raise ProviderError(
                    f"Provider {self.capability.provider_id!r} HTTP error ({msg})"
                ) from exc
            except ValueError as exc:
                raise ProviderError(
                    f"Provider {self.capability.provider_id!r} returned non-JSON body: {exc}"
                ) from exc

        latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        choices = body.get("choices") or []
        if not choices:
            raise ProviderError(f"Provider {self.capability.provider_id!r} returned empty choices.")
        choice = choices[0]
        content = str(choice.get("message", {}).get("content") or "")
        usage = body.get("usage") or {}
        return LLMResponse(
            content=content,
            model_id=str(body.get("model") or model_id),
            provider_id=self.capability.provider_id,
            locality=self.capability.locality,
            prompt_tokens=int(usage.get("prompt_tokens") or 0),
            completion_tokens=int(usage.get("completion_tokens") or 0),
            latency_ms=latency_ms,
            finish_reason=str(choice.get("finish_reason") or "stop"),
        )

    async def healthcheck(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "ok": False,
            "provider_id": self.capability.provider_id,
            "base_url": self.base_url,
            "locality": self.capability.locality,
            "models": [],
        }
        async with httpx.AsyncClient(timeout=min(self.timeout_seconds, 10.0)) as client:
            try:
                resp = await client.get(f"{self.base_url}/models", headers=self._headers())
                resp.raise_for_status()
                data = resp.json()
                result["models"] = [m.get("id") for m in data.get("data", []) if isinstance(m, dict)]
                result["ok"] = True
            except (httpx.HTTPError, ValueError) as exc:
                result["error"] = str(exc)
                return result

            # Optional llama-server /props probe (strip trailing /v1 if present)
            props_base = self.base_url.removesuffix("/v1")
            try:
                props_resp = await client.get(f"{props_base}/props", headers=self._headers())
                if props_resp.status_code == 200:
                    props = props_resp.json()
                    result["props_summary"] = {
                        k: props[k]
                        for k in ("total_slots", "default_generation_settings", "modalities")
                        if k in props
                    }
            except (httpx.HTTPError, ValueError) as exc:
                result["props_error"] = str(exc)
        return result
