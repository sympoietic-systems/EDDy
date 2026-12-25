"""Tests for modular multi-provider registry, role-based routing, and policy checks."""

from __future__ import annotations

from pathlib import Path

import pytest

from eddy.config import EddySettings
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.base import ProviderPolicyError
from eddy.providers.mock import MockProvider
from eddy.providers.openai_compat import OpenAICompatProvider
from eddy.providers.registry import ALL_PROVIDER_IDS, PROVIDER_PRESETS, build_provider_router
from eddy.providers.router import ProviderRouter
from eddy.storage.exhibition_db import ExhibitionStore


def _make_settings(**overrides) -> EddySettings:
    return EddySettings(_env_file=None, **overrides)


def test_registry_registers_all_five_providers_with_expected_metadata() -> None:
    cfg = _make_settings(
        llm_mode="mock",
        llm_model="test-resident-model",
        llm_base_url="http://127.0.0.1:9000/v1",
        llm_api_key="local-key",
        nvidia_api_key="nv-key",
        openrouter_api_key="or-key",
        sokaris_api_key="sk-key",
    )
    router = build_provider_router(cfg)

    for pid in ALL_PROVIDER_IDS:
        assert pid in router.providers

    assert isinstance(router.providers["mock"], MockProvider)
    assert router.providers["mock"].capability.locality == "local"

    expected = {
        "openai_compat": ("http://127.0.0.1:9000/v1", "local-key", "local"),
        "nvidia": (PROVIDER_PRESETS["nvidia"].base_url, "nv-key", "cloud"),
        "openrouter": (PROVIDER_PRESETS["openrouter"].base_url, "or-key", "cloud"),
        "sokaris": (PROVIDER_PRESETS["sokaris"].base_url, "sk-key", "cloud"),
    }
    for pid, (url, key, locality) in expected.items():
        adapter = router.providers[pid]
        assert isinstance(adapter, OpenAICompatProvider)
        assert adapter.base_url == url
        assert adapter.api_key == key
        assert adapter.capability.locality == locality
        assert adapter.capability.model_id == "test-resident-model"


def test_orchestrator_vs_resident_split_same_provider() -> None:
    cfg = _make_settings(
        llm_mode="nvidia",
        llm_model="z-ai/glm-5.3-flash",
        orchestrator_provider="nvidia",
        orchestrator_model="moonshotai/kimi-k3.1-pro",
        nvidia_api_key="nv-key",
    )
    router = build_provider_router(cfg)

    orch = router.resolve(None, "cloud_eligible")
    res = router.resolve("resident_1", "cloud_eligible")

    assert isinstance(orch, OpenAICompatProvider)
    assert isinstance(res, OpenAICompatProvider)
    assert orch.capability.provider_id == "nvidia:orchestrator"
    assert orch.capability.model_id == "moonshotai/kimi-k3.1-pro"
    assert res.capability.provider_id == "nvidia"
    assert res.capability.model_id == "z-ai/glm-5.3-flash"


def test_orchestrator_vs_resident_split_cross_provider() -> None:
    cfg = _make_settings(
        llm_mode="openrouter",
        llm_model="qwen/qwen4-35b-a3b",
        orchestrator_provider="sokaris",
        orchestrator_model="claude-sonnet-5-5",
        openrouter_api_key="or-key",
        sokaris_api_key="sk-key",
    )
    router = build_provider_router(cfg)

    orch = router.resolve(None, "cloud_eligible")
    res = router.resolve("resident_1", "cloud_eligible")

    assert isinstance(orch, OpenAICompatProvider)
    assert isinstance(res, OpenAICompatProvider)
    assert orch.base_url == PROVIDER_PRESETS["sokaris"].base_url
    assert orch.api_key == "sk-key"
    assert orch.capability.model_id == "claude-sonnet-5-5"
    assert res.base_url == PROVIDER_PRESETS["openrouter"].base_url
    assert res.api_key == "or-key"
    assert res.capability.model_id == "qwen/qwen4-35b-a3b"


@pytest.mark.parametrize("cloud_provider", ["nvidia", "openrouter", "sokaris"])
def test_local_only_policy_blocks_all_cloud_providers(cloud_provider: str) -> None:
    cfg = _make_settings(llm_mode=cloud_provider)
    router = build_provider_router(cfg)

    with pytest.raises(ProviderPolicyError):
        router.resolve("resident_1", "local_only")
    with pytest.raises(ProviderPolicyError):
        router.resolve(None, "local_only")

    assert router.resolve("resident_1", "cloud_eligible").capability.provider_id == cloud_provider
    assert router.resolve(None, "cloud_eligible").capability.provider_id == cloud_provider


def test_no_extra_orchestrator_adapter_when_matching_default() -> None:
    cfg = _make_settings(
        llm_mode="mock",
        llm_model="",
        orchestrator_provider="",
        orchestrator_model="",
    )
    router = build_provider_router(cfg)
    assert router.orchestrator_provider_id is None
    assert "orchestrator" not in router.providers
    assert router.resolve(None, "local_only").capability.provider_id == "mock"


@pytest.mark.asyncio
async def test_record_switch_supports_orchestrator_scope(tmp_path: Path) -> None:
    router = ProviderRouter(
        {
            "mock": MockProvider(provider_id="mock", model_id="mock-default"),
            "orch_b": MockProvider(provider_id="orch_b", model_id="mock-orch-b"),
        },
        default_provider_id="mock",
    )
    launch = await launch_residency(
        tmp_path,
        LaunchSpec(question="Switch orchestrator test", min_residents=2, max_residents=2),
        router,
    )
    with ExhibitionStore(Path(launch.run_dir)) as store:
        row = router.record_switch(
            store,
            launch.run_id,
            scope="orchestrator",
            new_provider_id="orch_b",
            reason="upgrade launch model",
        )
    assert row["scope"] == "orchestrator"
    assert row["old_provider"] == "mock"
    assert row["new_provider"] == "orch_b"
    assert router.resolve(None, "local_only").capability.provider_id == "orch_b"
    assert router.resolve("resident_1", "local_only").capability.provider_id == "mock"


def test_extra_headers_merged_without_overriding_auth() -> None:
    adapter = OpenAICompatProvider(
        base_url="https://example.com/v1",
        api_key="real-key",
        model_id="m",
        extra_headers={
            "HTTP-Referer": "https://eddy.local",
            "Authorization": "Bearer wrong",
            "Content-Type": "text/plain",
        },
    )
    headers = adapter._headers()
    assert headers["HTTP-Referer"] == "https://eddy.local"
    assert headers["Authorization"] == "Bearer real-key"
    assert headers["Content-Type"] == "application/json"


def test_provider_override_mock_overrides_cloud_orchestrator() -> None:
    cfg = _make_settings(
        llm_mode="nvidia",
        llm_model="nvidia/nemotron-3.5-super-vl-120b-a12b",
        orchestrator_provider="nvidia",
        orchestrator_model="thinkingmachines/inkling-2-small",
        nvidia_api_key="nv-key",
    )
    router = build_provider_router(cfg, provider_override="mock")
    assert router.orchestrator_provider_id is None
    assert router.resolve(None, "local_only").capability.provider_id == "mock"
    assert router.resolve("resident_1", "local_only").capability.provider_id == "mock"
