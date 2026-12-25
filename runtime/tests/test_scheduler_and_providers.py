"""Tests for turn scheduler, wave isolation, context budgeting, providers, and operator API."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eddy.api.app import create_app
from eddy.config import EddySettings
from eddy.models import EpisodeRecord
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.base import LLMMessage, LLMRequest, ProviderPolicyError
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.scheduler.context import assemble_turn_context
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore


@pytest.mark.asyncio
async def test_contact_vs_isolated_vs_solo_waves(tmp_path: Path) -> None:
    # 1. Contact mode: Wave 1 zero envelopes, Wave 2+ sends envelopes & keeps private notes isolated
    contact_router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    contact_spec = LaunchSpec(
        question="Contact wave test",
        min_residents=3,
        max_residents=3,
        condition="contact",
    )
    launch_c = await launch_residency(tmp_path / "contact", contact_spec, contact_router)
    sched_c = ResidencyScheduler.resume(Path(launch_c.run_dir), contact_router)
    outcomes_c = await sched_c.run_steps(8)
    assert len(outcomes_c) == 8
    assert all(o.accepted for o in outcomes_c)
    assert not any(o.action_kind == "send_envelope" for o in outcomes_c if o.wave == 1)
    assert any(o.action_kind == "send_envelope" for o in outcomes_c if o.wave >= 2)

    with ExhibitionStore(Path(launch_c.run_dir)) as store:
        snap = store.get_public_snapshot()
        snap_text = json.dumps(snap)
        assert "PRIVATE_NOTE_" not in snap_text
        assert len(store.list_public_envelopes()) >= 1
        completed = [ev for ev in snap["events"] if ev["event_type"] == "turn_completed"]
        assert any("edition_id" in ev["payload"] for ev in completed)
        assert any("envelope_id" in ev["payload"] for ev in completed)

    first_res = launch_c.cohort.residents[0].resident_id
    second_res = launch_c.cohort.residents[1].resident_id
    with ResidentMemoryStore(Path(launch_c.run_dir), launch_c.run_id, first_res) as mem1:
        assert len(mem1.search_episodes(f"PRIVATE_NOTE_{first_res}_W1")) == 1
        assert mem1.search_episodes(f"PRIVATE_NOTE_{second_res}_W1") == []

    # 2. Isolated mode: zero envelopes across all waves
    iso_router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    iso_spec = LaunchSpec(
        question="Isolated wave test",
        min_residents=3,
        max_residents=3,
        condition="isolated",
    )
    launch_i = await launch_residency(tmp_path / "isolated", iso_spec, iso_router)
    sched_i = ResidencyScheduler.resume(Path(launch_i.run_dir), iso_router)
    await sched_i.run_steps(6)
    with ExhibitionStore(Path(launch_i.run_dir)) as store:
        assert store.list_public_envelopes() == []

    # 3. Solo mode: 1 resident, zero envelopes
    solo_router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    solo_spec = LaunchSpec(question="Solo wave test", condition="solo")
    launch_s = await launch_residency(tmp_path / "solo", solo_spec, solo_router)
    assert len(launch_s.cohort.residents) == 1
    sched_s = ResidencyScheduler.resume(Path(launch_s.run_dir), solo_router)
    await sched_s.run_steps(3)
    with ExhibitionStore(Path(launch_s.run_dir)) as store:
        assert store.list_public_envelopes() == []


@pytest.mark.asyncio
async def test_local_only_policy_blocks_cloud_provider() -> None:
    cloud_mock = MockProvider(provider_id="cloud-sim", model_id="cloud-v1", locality="cloud")
    local_mock = MockProvider(provider_id="local-sim", model_id="local-v1", locality="local")
    router = ProviderRouter(
        {"local": local_mock, "cloud": cloud_mock}, default_provider_id="cloud"
    )
    with pytest.raises(ProviderPolicyError):
        router.resolve("res-1", "local_only")

    with pytest.raises(ProviderPolicyError):
        await cloud_mock.complete(
            LLMRequest(
                messages=[LLMMessage(role="user", content="test")],
                data_classification="local_only",
                logical_action_id="act-1",
            )
        )

    # Cloud-eligible requests are permitted
    assert router.resolve("res-1", "cloud_eligible").capability.provider_id == "cloud-sim"


@pytest.mark.asyncio
async def test_mid_run_provider_switch_forgetting_and_resume(tmp_path: Path) -> None:
    mock_a = MockProvider(provider_id="mock", model_id="mock-a")
    mock_b = MockProvider(provider_id="mock_b", model_id="mock-b")
    router = ProviderRouter({"mock": mock_a, "mock_b": mock_b}, default_provider_id="mock")
    spec = LaunchSpec(question="Resume test", min_residents=2, max_residents=2, condition="contact")
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)

    sched = ResidencyScheduler.resume(run_dir, router)
    first_batch = await sched.run_steps(3)
    assert len(first_batch) == 3

    res0 = launch.cohort.residents[0].resident_id
    with ResidentMemoryStore(run_dir, launch.run_id, res0) as mem:
        ep_id = mem.list_eligible_episodes()[0].episode_id
        mem.exclude_episode(ep_id, reason="mid_run_forget")

    with ExhibitionStore(run_dir) as store:
        router.record_switch(
            store,
            launch.run_id,
            scope="default",
            new_provider_id="mock_b",
            reason="mid-run test switch",
        )

    resumed = ResidencyScheduler.resume(run_dir, router)
    second_batch = await resumed.run_steps(3)
    assert [o.turn_index for o in second_batch] == [4, 5, 6]
    assert all(o.model_id == "mock-b" for o in second_batch)

    with ExhibitionStore(run_dir) as store:
        snap = store.get_public_snapshot()
        seqs = [ev["seq"] for ev in snap["events"]]
        assert seqs == sorted(set(seqs))
        assert len(snap["provider_switches"]) == 1

    with ResidentMemoryStore(run_dir, launch.run_id, res0) as mem:
        assert mem.is_tombstoned(ep_id)


def test_context_assembler_enforces_budget_and_logs_exclusions(tmp_path: Path) -> None:
    run_id = "run-ctx-01"
    with ResidentMemoryStore(tmp_path, run_id, "res-a") as mem:
        mem.set_starting_identity({"resident_id": "res-a", "practice": "Testing"})
        for idx in range(25):
            mem.add_episode(
                EpisodeRecord(
                    episode_id=f"ep-{idx:02d}",
                    run_id=run_id,
                    resident_id="res-a",
                    created_at=f"2026-12-25T00:{idx:02d}:00Z",
                    title=f"Episode {idx}",
                    content="word " * 180,
                )
            )
        ctx = assemble_turn_context(
            resident_id="res-a",
            question="Budget test",
            condition="contact",
            permitted_media=["text"],
            wave=2,
            turn_index=3,
            peer_ids=["res-b"],
            mem=mem,
            own_editions=[],
            inbox_envelopes=[],
            budget_tokens=6000,
        )
    assert ctx.token_estimate <= 6000
    assert len(ctx.excluded_refs) > 0
    assert len(ctx.included_refs) > 0


def test_operator_launch_and_step_api(tmp_path: Path) -> None:
    settings = EddySettings(runs_dir=tmp_path, operator_token="op-secret-123", llm_mode="mock")
    client = TestClient(create_app(settings))
    payload = {
        "question": "What survives across isolated revisions?",
        "duration_seconds": 3600,
        "min_residents": 2,
        "max_residents": 3,
        "condition": "contact",
    }

    assert client.post("/operator/runs/launch", json=payload).status_code == 401

    resp = client.post(
        "/operator/runs/launch?provider=mock&initial_steps=2",
        json=payload,
        headers={"X-Operator-Token": "op-secret-123"},
    )
    assert resp.status_code == 200
    body = resp.json()
    run_id = body["launch"]["run_id"]
    assert len(body["steps"]) == 2

    step_resp = client.post(
        f"/operator/runs/{run_id}/step?steps=2&provider=mock",
        headers={"X-Operator-Token": "op-secret-123"},
    )
    assert step_resp.status_code == 200
    assert len(step_resp.json()["steps"]) == 2

    snap = client.get(f"/api/runs/{run_id}/snapshot")
    assert snap.status_code == 200
    assert snap.json()["run"]["run_id"] == run_id
    assert "PRIVATE_NOTE_" not in snap.text
