"""Tests for orchestrator cohort formation, validation retries, and isolated provisioning."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eddy.orchestrator.launch import CohortFormationError, LaunchSpec, launch_residency
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore


def _make_design(count: int, required_medium: str = "structured_marks") -> str:
    residents = [
        {
            "resident_id": f"res_{i}",
            "name": f"Resident {i}",
            "practice": f"Practice {i}",
            "disposition_summary": "Checks constraints before revising.",
            "provisional_assumption": f"Assumption {i}",
            "what_could_change_mind": "A counterexample work.",
            "material_allocation": ["sheet-a4-margin-v1"],
            "starting_skills": [
                {
                    "name": f"skill_{i}",
                    "instructions": "Work carefully.",
                    "required_medium": required_medium,
                    "initial_limits": "Unverified outside template.",
                }
            ],
            "first_independent_move": "Draft an opening sheet.",
        }
        for i in range(1, count + 1)
    ]
    return json.dumps(
        {
            "rationale": f"Chose {count} practices for this question.",
            "blind_spot": "No external field listener included.",
            "residents": residents,
        }
    )


@pytest.mark.asyncio
async def test_launch_provisions_isolated_stores_and_empty_histories(tmp_path: Path) -> None:
    spec = LaunchSpec(
        question="How does a shared rule change when contested?",
        duration_seconds=3600,
        min_residents=2,
        max_residents=4,
    )
    router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    result = await launch_residency(tmp_path, spec, router)

    assert result.formation_attempts == 1
    assert 2 <= len(result.cohort.residents) <= 4
    assert result.cohort.blind_spot

    run_dir = Path(result.run_dir)
    with ExhibitionStore(run_dir) as store:
        snap = store.get_public_snapshot()
        assert snap["run"]["status"] == "live"
        assert snap["events"][0]["event_type"] == "cohort_formed"
        assert store.get_run_config(result.run_id) is not None

    for res in result.cohort.residents:
        with ResidentMemoryStore(run_dir, result.run_id, res.resident_id) as mem:
            assert mem.get_starting_identity() is not None
            assert len(mem.list_beliefs()) == 1
            assert mem.list_beliefs()[0].status == "provisional"
            assert len(mem.list_techniques()) == 1
            assert mem.list_techniques()[0].adopted is False
            # Empty personal history at launch
            assert mem.list_eligible_episodes() == []


@pytest.mark.asyncio
async def test_launch_validation_retries_then_succeeds(tmp_path: Path) -> None:
    scripted = [
        _make_design(count=5),  # Too many (max_residents=3)
        _make_design(count=2, required_medium="p5_source"),  # Unpermitted medium
        _make_design(count=2, required_medium="structured_marks"),  # Valid
    ]
    router = ProviderRouter(
        {"mock": MockProvider(scripted_responses=scripted)}, default_provider_id="mock"
    )
    spec = LaunchSpec(
        question="Retry validation test",
        min_residents=2,
        max_residents=3,
        permitted_media=["text", "structured_marks"],
    )
    result = await launch_residency(tmp_path, spec, router, max_retries=2)
    assert result.formation_attempts == 3
    assert len(result.cohort.residents) == 2


@pytest.mark.asyncio
async def test_launch_infeasible_raises_without_fallback(tmp_path: Path) -> None:
    scripted = [_make_design(count=6) for _ in range(3)]
    router = ProviderRouter(
        {"mock": MockProvider(scripted_responses=scripted)}, default_provider_id="mock"
    )
    spec = LaunchSpec(
        question="Always invalid",
        run_id="run-invalid-01",
        min_residents=2,
        max_residents=3,
    )
    with pytest.raises(CohortFormationError) as exc_info:
        await launch_residency(tmp_path, spec, router, max_retries=2)
    assert exc_info.value.attempts == 3
    assert exc_info.value.violations
    # No fallback stock cohort written to disk
    assert not (tmp_path / "run-invalid-01" / "exhibition.db").exists()


@pytest.mark.asyncio
async def test_repeated_question_starts_fresh_run(tmp_path: Path) -> None:
    router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    spec = LaunchSpec(question="Can a line be erased?", min_residents=2, max_residents=3)

    r1 = await launch_residency(tmp_path, spec, router)
    r2 = await launch_residency(tmp_path, spec, router)
    assert r1.run_id != r2.run_id
    for r in (r1, r2):
        res_id = r.cohort.residents[0].resident_id
        with ResidentMemoryStore(Path(r.run_dir), r.run_id, res_id) as mem:
            assert mem.list_eligible_episodes() == []
