"""Tests for isolated specialist commissions and the node --permission p5.js sandbox."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eddy.api.app import create_app
from eddy.config import EddySettings
from eddy.models import EpisodeRecord
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.base import LLMRequest, LLMResponse
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore
from eddy.studio.sandbox import render_p5_sketch


class _SpyMockProvider(MockProvider):
    def __init__(self, scripted_responses: list[str] | None = None) -> None:
        super().__init__(scripted_responses=scripted_responses)
        self.recorded_requests: list[LLMRequest] = []

    async def complete(self, req: LLMRequest) -> LLMResponse:
        self.recorded_requests.append(req)
        return await super().complete(req)


@pytest.mark.asyncio
async def test_specialist_commission_is_strictly_isolated_and_requires_parent_admission(
    tmp_path: Path,
) -> None:
    canary = "PARENT_PRIVATE_CANARY_88K"
    spy = _SpyMockProvider()
    router = ProviderRouter({"mock": spy}, default_provider_id="mock")
    spec = LaunchSpec(
        question="Test specialist isolation and admission",
        min_residents=1,
        max_residents=1,
        condition="solo",
        permitted_media=["text", "structured_marks", "p5_source"],
    )
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)
    res_id = launch.cohort.residents[0].resident_id

    # Seed private canary into parent's isolated memory.db
    with ResidentMemoryStore(run_dir, launch.run_id, res_id) as mem:
        mem.add_episode(
            EpisodeRecord(
                episode_id="ep-parent-secret",
                run_id=launch.run_id,
                resident_id=res_id,
                created_at="2026-12-25T00:01:00Z",
                title="Private workshop note",
                content=f"Do not leak {canary} to specialist.",
            )
        )

    # Turn 1: commission p5 specialist
    spy._scripted.append(
        json.dumps(
            {
                "action": {
                    "kind": "commission_specialist",
                    "specialty": "creative_coder",
                    "brief": "Explore a displaced 60px gap with a curved detour.",
                    "attached_edition_ids": [],
                    "desired_medium": "p5_source",
                }
            }
        )
    )
    sched = ResidencyScheduler.resume(run_dir, router)
    t1 = await sched.run_steps(1)
    assert t1[0].accepted is True

    # Verify specialist request never saw parent's private canary
    spec_reqs = [
        r
        for r in spy.recorded_requests
        if any("SPECIALIST_COMMISSION" in m.content for m in r.messages)
    ]
    assert len(spec_reqs) == 1
    assert canary not in json.dumps([m.model_dump() for m in spec_reqs[0].messages])

    with ExhibitionStore(run_dir) as store:
        comms = store.list_commissions(launch.run_id)
        assert len(comms) == 1
        assert comms[0].status == "returned"
        assert store.list_public_editions() == []
        com1_id = comms[0].commission_id

    # Turn 2: admit first commission and store candidate technique privately
    spy._scripted.append(
        json.dumps(
            {
                "action": {
                    "kind": "admit_commission",
                    "commission_id": com1_id,
                    "decision": "admitted",
                    "public_title": "Admitted Interval Sketch",
                    "public_note": "Accepted after reviewing geometry.",
                    "adopt_technique": True,
                }
            }
        )
    )
    t2 = await sched.run_steps(1)
    assert t2[0].accepted is True

    with ExhibitionStore(run_dir) as store:
        updated = store.get_commission(com1_id)
        assert updated is not None and updated.status == "admitted"
        editions = store.list_public_editions()
        assert len(editions) == 1
        assert editions[0].medium == "p5_source"
        assert editions[0].artifact_filename is not None
        assert editions[0].render_report is not None
        assert editions[0].render_report.ok is True

    with ResidentMemoryStore(run_dir, launch.run_id, res_id) as mem:
        techs = mem.list_techniques()
        assert any(t.provenance == f"commission:{com1_id}" and t.adopted is False for t in techs)

    # Turn 3 & 4: commission a second specialist and reject it
    spy._scripted.append(
        json.dumps(
            {
                "action": {
                    "kind": "commission_specialist",
                    "specialty": "research_critic",
                    "brief": "Provide an alternative note.",
                    "desired_medium": "text",
                }
            }
        )
    )
    await sched.run_steps(1)
    with ExhibitionStore(run_dir) as store:
        com2_id = next(
            c.commission_id for c in store.list_commissions(launch.run_id) if c.commission_id != com1_id
        )

    spy._scripted.append(
        json.dumps(
            {
                "action": {
                    "kind": "admit_commission",
                    "commission_id": com2_id,
                    "decision": "rejected",
                    "public_note": "Not aligned with current sheet.",
                }
            }
        )
    )
    await sched.run_steps(1)

    with ExhibitionStore(run_dir) as store:
        c2 = store.get_commission(com2_id)
        assert c2 is not None and c2.status == "rejected"
        assert len(store.list_public_editions()) == 1


def test_p5_sandbox_renders_monochrome_svg_and_blocks_escapes(tmp_path: Path) -> None:
    good_sketch = """
    function setup() {
      createCanvas(800, 500);
      randomSeed(7);
      background('#08090B');
      stroke('#E8EBF0');
      strokeWeight(1.2);
      noFill();
      for (let i = 0; i < 8; i++) {
        line(60, 80 + i * 35, 320, 80 + i * 35);
        line(390, 80 + i * 35, 740, 80 + i * 35);
      }
      bezier(300, 220, 340, 140, 370, 140, 410, 220);
    }
    """
    rep = render_p5_sketch(good_sketch, out_dir=tmp_path, render_id="sketch-good")
    assert rep.ok is True
    assert rep.artifact_filename == "sketch-good.svg"
    assert rep.metrics["is_blank"] is False
    assert rep.metrics["primitive_count"] == 17
    svg_text = (tmp_path / "sketch-good.svg").read_text(encoding="utf-8")
    assert "#08090B" in svg_text
    assert "<script" not in svg_text.lower()

    blank_rep = render_p5_sketch(
        "function setup() { createCanvas(400, 300); background('#08090B'); }",
        out_dir=tmp_path,
        render_id="sketch-blank",
    )
    assert blank_rep.ok is True
    assert blank_rep.metrics["is_blank"] is True

    evil_rep = render_p5_sketch(
        "function setup() { fetch('http://127.0.0.1:8010/healthz'); }",
        out_dir=tmp_path,
        render_id="sketch-evil",
    )
    assert evil_rep.ok is False
    assert evil_rep.error is not None and "fetch" in evil_rep.error

    loop_rep = render_p5_sketch(
        "function setup() { while (true) {} }",
        out_dir=tmp_path,
        render_id="sketch-loop",
        timeout_seconds=1.0,
    )
    assert loop_rep.ok is False
    assert loop_rep.error is not None


@pytest.mark.asyncio
async def test_end_to_end_p5_work_and_artifact_endpoint(tmp_path: Path) -> None:
    p5_code = (
        "function setup() { createCanvas(800, 500); background('#08090B'); "
        "stroke('#E8EBF0'); line(80, 250, 720, 250); }"
    )
    spy = _SpyMockProvider()
    router = ProviderRouter({"mock": spy}, default_provider_id="mock")
    spec = LaunchSpec(
        question="p5 artifact endpoint test",
        condition="solo",
        permitted_media=["text", "structured_marks", "p5_source"],
    )
    launch = await launch_residency(tmp_path, spec, router)
    spy._scripted.append(
        json.dumps(
            {
                "action": {
                    "kind": "make_work",
                    "title": "Single Horizon",
                    "medium": "p5_source",
                    "p5_source": p5_code,
                    "public_note": "Direct isolated p5 render.",
                }
            }
        )
    )
    sched = ResidencyScheduler.resume(Path(launch.run_dir), router)
    outcomes = await sched.run_steps(1)
    assert outcomes[0].accepted is True

    settings = EddySettings(runs_dir=tmp_path, operator_token="tok")
    client = TestClient(create_app(settings))
    snap = client.get(f"/api/runs/{launch.run_id}/snapshot").json()
    art_name = snap["editions"][0]["artifact_filename"]
    assert art_name

    art_resp = client.get(f"/api/runs/{launch.run_id}/artifacts/{art_name}")
    assert art_resp.status_code == 200
    assert "image/svg+xml" in art_resp.headers["content-type"]
    assert art_resp.headers["content-security-policy"] == "sandbox"
    assert "#08090B" in art_resp.text

    # Traversal attempt rejected
    assert client.get(f"/api/runs/{launch.run_id}/artifacts/../exhibition.db").status_code in (400, 404)
