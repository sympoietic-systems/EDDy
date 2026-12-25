"""Tests for bounded local collections, autonomous clock loop, and static replay export."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path

import pytest

from eddy.collections.store import collection_to_launch_items, load_collection
from eddy.export.static_bundle import export_static_replay
from eddy.fixtures.rehearsal import PRINTMAKER_PRIVATE_CANARY, seed_erased_line_rehearsal
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.resident_db import ResidentMemoryStore


@pytest.mark.asyncio
async def test_request_source_enforces_allocation_and_records_provenance(tmp_path: Path) -> None:
    col_path = Path(__file__).resolve().parents[2] / "collections" / "erased-line-v1.json"
    col = load_collection(col_path)
    spec = LaunchSpec(
        question="Verify bounded source lookup",
        min_residents=2,
        max_residents=2,
        collection_items=collection_to_launch_items(col),
        collection_path=str(col_path),
    )

    # Cohort design allocates only src-scar01-note to res_1, then turn 1 requests allowed passage,
    # turn 2 requests unallocated src-pask-colloquy (must be refused).
    cohort_json = json.dumps(
        {
            "rationale": "Test allocation enforcement.",
            "blind_spot": "Minimal 2-resident fixture.",
            "residents": [
                {
                    "resident_id": "res_1",
                    "name": "Reader One",
                    "practice": "Source verification",
                    "disposition_summary": "Checks citations carefully.",
                    "provisional_assumption": "Only allocated sources are reachable.",
                    "what_could_change_mind": "Missing passage locator.",
                    "material_allocation": ["src-scar01-note"],
                    "starting_skills": [],
                    "first_independent_move": "Request allocated passage.",
                },
                {
                    "resident_id": "res_2",
                    "name": "Reader Two",
                    "practice": "Counter-check",
                    "disposition_summary": "Attempts out-of-scope lookup.",
                    "provisional_assumption": "Allocation boundaries hold.",
                    "what_could_change_mind": "Unallocated source returned.",
                    "material_allocation": ["src-template-spec"],
                    "starting_skills": [],
                    "first_independent_move": "Try reading unallocated document.",
                },
            ],
        }
    )
    turn1_ok = json.dumps(
        {
            "action": {
                "kind": "request_source",
                "source_id": "src-scar01-note",
                "locator": "p1",
                "query_note": "Check retrospective record.",
            }
        }
    )
    turn2_denied = json.dumps(
        {
            "action": {
                "kind": "request_source",
                "source_id": "src-pask-colloquy",
                "locator": "p1",
                "query_note": "Should be denied.",
            }
        }
    )

    router = ProviderRouter(
        {"mock": MockProvider(scripted_responses=[cohort_json, turn1_ok, turn2_denied])},
        default_provider_id="mock",
    )
    launch = await launch_residency(tmp_path, spec, router)
    sched = ResidencyScheduler.resume(Path(launch.run_dir), router)
    outcomes = await sched.run_steps(2)

    assert outcomes[0].accepted is True
    assert "src-scar01-note#p1" in outcomes[0].summary
    assert outcomes[1].accepted is False
    assert outcomes[1].error == "source_unavailable"

    with ResidentMemoryStore(Path(launch.run_dir), launch.run_id, "res_1") as mem1:
        hits = mem1.search_episodes("Biennale")
        assert len(hits) == 1
        assert hits[0].source_ref == "src-scar01-note#p1"

    with ResidentMemoryStore(Path(launch.run_dir), launch.run_id, "res_2") as mem2:
        assert mem2.list_eligible_episodes() == []


@pytest.mark.asyncio
async def test_autonomous_clock_loop_respects_max_steps_and_stop_event(tmp_path: Path) -> None:
    router = ProviderRouter({"mock": MockProvider()}, default_provider_id="mock")
    spec = LaunchSpec(question="Clock loop test", min_residents=2, max_residents=2)
    launch = await launch_residency(tmp_path, spec, router)

    sched = ResidencyScheduler.resume(Path(launch.run_dir), router)
    outcomes = await sched.run_autonomous(interval_seconds=0.01, max_steps=3)
    assert [o.turn_index for o in outcomes] == [1, 2, 3]

    stop_ev = asyncio.Event()
    stop_ev.set()
    stopped_outcomes = await sched.run_autonomous(interval_seconds=1.0, stop_event=stop_ev)
    assert stopped_outcomes == []


def test_static_replay_export_is_self_contained_and_leak_free(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    exports_dir = tmp_path / "exports"
    run_dir = seed_erased_line_rehearsal(runs_dir)

    bundle_dir = export_static_replay(run_dir, exports_dir)
    manifest = json.loads((bundle_dir / "manifest.json").read_text(encoding="utf-8"))
    snapshot_text = (bundle_dir / "snapshot.json").read_text(encoding="utf-8")
    snapshot = json.loads(snapshot_text)
    comparisons_text = (bundle_dir / "comparisons.json").read_text(encoding="utf-8")
    comparisons = json.loads(comparisons_text)

    assert manifest["integrity_check"] == "ok"
    assert snapshot["run"]["status"] == "replay"
    assert (bundle_dir / "svg" / "ed-margin-1.svg").is_file()
    assert (bundle_dir / "svg" / "ed-interval-1.svg").is_file()

    classes = {c["classification"] for c in comparisons}
    assert "shared_template_convergence" in classes
    assert "recorded_inheritance" in classes

    # Zero private canary leakage anywhere in bundle
    for file_path in bundle_dir.rglob("*"):
        if file_path.is_file():
            assert PRINTMAKER_PRIVATE_CANARY not in file_path.read_text(encoding="utf-8")
