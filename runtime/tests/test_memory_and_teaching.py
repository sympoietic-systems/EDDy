"""Tests for Phase 6: active FTS5 memory recall, consolidation summaries, and teach transfer."""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from eddy.models import EpisodeRecord, TechniqueRecord
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.base import (
    LLMRequest,
    LLMResponse,
    ProviderCapability,
)
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.scheduler.context import _TURN_SYSTEM_PROMPT, _est_tokens, assemble_turn_context
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore


class ScriptedTurnProvider:
    """Deterministic provider delegating launch prompts to MockProvider and turns to a callback."""

    def __init__(self, turn_fn: Callable[[dict[str, object], LLMRequest], dict[str, object]]) -> None:
        self._mock = MockProvider()
        self._turn_fn = turn_fn
        self.capability = ProviderCapability(
            provider_id="scripted",
            model_id="scripted-v1",
            locality="local",
            supports_json_mode=True,
        )

    async def complete(self, req: LLMRequest) -> LLMResponse:
        system = req.messages[0].content if req.messages else ""
        if "RESIDENT_TURN" not in system:
            return await self._mock.complete(req)
        payload = json.loads(req.messages[1].content)
        decision = self._turn_fn(payload, req)
        return LLMResponse(
            content=json.dumps(decision),
            provider_id=self.capability.provider_id,
            model_id=self.capability.model_id,
            locality=self.capability.locality,
        )

    async def healthcheck(self) -> dict[str, Any]:
        return {"ok": True, "provider_id": self.capability.provider_id}


def _make_turn_router(
    turn_fn: Callable[[dict[str, object], LLMRequest], dict[str, object]],
) -> ProviderRouter:
    return ProviderRouter({"scripted": ScriptedTurnProvider(turn_fn)}, default_provider_id="scripted")


@pytest.mark.asyncio
async def test_recall_memory_uses_fts5_and_honors_forgetting_tombstones(tmp_path: Path) -> None:
    queries = [
        "calibration",
        "glyph",
        "calibration, (v2): *note*",
    ]
    call_idx = 0

    def turn_fn(_payload: dict[str, object], _req: LLMRequest) -> dict[str, object]:
        nonlocal call_idx
        q = queries[min(call_idx, len(queries) - 1)]
        call_idx += 1
        return {
            "action": {"kind": "recall_memory", "query": q, "limit": 5},
            "private_note": f"PRIVATE_RECALL_{q}",
        }

    router = _make_turn_router(turn_fn)
    spec = LaunchSpec(question="Recall test", min_residents=1, max_residents=1, condition="solo")
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)
    res_id = launch.cohort.residents[0].resident_id

    with ResidentMemoryStore(run_dir, launch.run_id, res_id) as mem:
        mem.add_episode(
            EpisodeRecord(
                episode_id="ep-seed-cal",
                run_id=launch.run_id,
                resident_id=res_id,
                created_at="2026-01-01T00:00:00Z",
                title="Scar-mark calibration note",
                content="Observed calibration shift v2 on margin band.",
                tags=["note"],
            )
        )
        mem.add_episode(
            EpisodeRecord(
                episode_id="ep-seed-forgot",
                run_id=launch.run_id,
                resident_id=res_id,
                created_at="2026-01-01T00:01:00Z",
                title="Forgotten secret glyph",
                content="This secret glyph must stay forgotten.",
                tags=["secret"],
            )
        )
        mem.exclude_episode("ep-seed-forgot", reason="user_request")

    sched = ResidencyScheduler.resume(run_dir, router)
    outcomes = await sched.run_steps(3)
    assert all(o.accepted for o in outcomes)

    with ExhibitionStore(run_dir) as store:
        events = [e for e in store.list_public_events(0) if e.event_type == "turn_completed"]
        assert len(events) == 3
        assert events[0].payload["recall_hits"] == 1
        assert events[1].payload["recall_hits"] == 0
        assert events[2].payload["recall_hits"] == 1
        public_dump = json.dumps(store.get_public_snapshot())
        assert "calibration" not in public_dump.lower()
        assert "glyph" not in public_dump.lower()
        assert "PRIVATE_RECALL_" not in public_dump


@pytest.mark.asyncio
async def test_periodic_consolidation_and_tombstone_invalidation(tmp_path: Path) -> None:
    def turn_fn(payload: dict[str, object], _req: LLMRequest) -> dict[str, object]:
        t = payload["turn_index"]
        return {
            "action": {
                "kind": "make_work",
                "title": f"Sheet {t}",
                "medium": "text",
                "text_body": f"Body text for turn {t} with unique marker SECRET_SUM_TOKEN_{t}.",
            },
            "private_note": f"PRIVATE_SUM_BODY_{t}",
        }

    router = _make_turn_router(turn_fn)
    spec = LaunchSpec(question="Consolidation test", min_residents=1, max_residents=1, condition="solo")
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)
    res_id = launch.cohort.residents[0].resident_id

    sched = ResidencyScheduler.resume(run_dir, router)
    outcomes = await sched.run_steps(4)
    assert all(o.accepted for o in outcomes)

    with ResidentMemoryStore(run_dir, launch.run_id, res_id) as mem:
        fresh = mem.list_fresh_summaries()
        assert len(fresh) == 1
        summary_id = fresh[0]["summary_id"]
        assert len(fresh[0]["source_episode_ids"]) == 4
        assert "Sheet 1" in fresh[0]["text"]
        assert "PRIVATE_SUM_BODY_" in fresh[0]["text"]

    # Operator telemetry records summary_id only, never summary text
    with ExhibitionStore(run_dir) as store:
        rows = store._conn.execute(
            "SELECT payload_json FROM events WHERE visibility = 'operator' AND event_type = 'turn_telemetry'"
        ).fetchall()
        telemetry = [json.loads(r["payload_json"]) for r in rows]
        consolidated_ids = [t.get("consolidated_summary_id") for t in telemetry]
        assert summary_id in consolidated_ids
        assert "PRIVATE_SUM_BODY_" not in json.dumps(telemetry)
        assert "Consolidated episodes:" not in json.dumps(telemetry)

    # Excluding one source episode invalidates the summary immediately
    with ResidentMemoryStore(run_dir, launch.run_id, res_id) as mem:
        victim_id = fresh[0]["source_episode_ids"][0]
        mem.exclude_episode(victim_id, reason="forgetting_test")
        assert mem.list_fresh_summaries() == []
        stale = mem.get_summary(summary_id)
        assert stale is not None
        assert stale["stale"] is True
        assert stale["text"] == ""


@pytest.mark.asyncio
async def test_teach_envelope_transfers_unadopted_copy_and_requires_trial_to_adopt(
    tmp_path: Path,
) -> None:
    seen_env_ids: list[str] = []
    state: dict[str, object] = {}

    def turn_fn(payload: dict[str, object], _req: LLMRequest) -> dict[str, object]:
        turn = int(payload["turn_index"])
        peers = list(payload["peer_ids"])
        inbox = list(payload["inbox"])

        # Wave 1: A creates work + we seed a technique for A; B creates own work
        if turn == 1:
            state["res_a"] = payload["resident_id"]
            return {
                "action": {
                    "kind": "make_work",
                    "title": "A Original Study",
                    "medium": "text",
                    "text_body": "Baseline study by A.",
                }
            }
        if turn == 2:
            state["res_b"] = payload["resident_id"]
            return {
                "action": {
                    "kind": "make_work",
                    "title": "B Baseline Sheet",
                    "medium": "text",
                    "text_body": "Baseline sheet owned by B.",
                }
            }
        # Wave 2, T3 (A): illegal technique_id on offer envelope
        if turn == 3:
            return {
                "action": {
                    "kind": "send_envelope",
                    "recipient_id": peers[0],
                    "envelope_type": "offer",
                    "statement": "Should fail because type is offer.",
                    "technique_id": state["tech_a_id"],
                }
            }
        # Wave 2, T4 (B): abstain once to let A send teach next
        if turn == 4:
            return {"action": {"kind": "abstain", "reason": "Waiting."}}
        # Wave 3, T5 (A): unknown technique_id on teach envelope
        if turn == 5:
            return {
                "action": {
                    "kind": "send_envelope",
                    "recipient_id": peers[0],
                    "envelope_type": "teach",
                    "statement": "Should fail unknown tech.",
                    "technique_id": "tech-does-not-exist",
                }
            }
        # Wave 3, T6 (B): abstain
        if turn == 6:
            return {"action": {"kind": "abstain", "reason": "Waiting."}}
        # Wave 4, T7 (A): valid teach envelope #1 (B will decline)
        if turn == 7:
            return {
                "action": {
                    "kind": "send_envelope",
                    "recipient_id": peers[0],
                    "envelope_type": "teach",
                    "statement": "Try offset ruling technique.",
                    "technique_id": state["tech_a_id"],
                }
            }
        # Wave 4, T8 (B): decline teach envelope #1
        if turn == 8:
            env = inbox[0]
            seen_env_ids.append(env["envelope_id"])
            return {
                "action": {
                    "kind": "inspect_envelope",
                    "envelope_id": env["envelope_id"],
                    "decision": "declined",
                    "response_note": "Not testing this yet.",
                }
            }
        # Wave 5, T9 (A): valid teach envelope #2 (B will inspect)
        if turn == 9:
            return {
                "action": {
                    "kind": "send_envelope",
                    "recipient_id": peers[0],
                    "envelope_type": "teach",
                    "statement": "Second offer of offset ruling technique.",
                    "technique_id": state["tech_a_id"],
                }
            }
        # Wave 5, T10 (B): inspect teach envelope #2 -> creates unadopted copy
        if turn == 10:
            env = inbox[0]
            seen_env_ids.append(env["envelope_id"])
            return {
                "action": {
                    "kind": "inspect_envelope",
                    "envelope_id": env["envelope_id"],
                    "decision": "inspected",
                    "response_note": "Copying as candidate.",
                }
            }
        # Wave 6, T11 (A): abstain
        if turn == 11:
            return {"action": {"kind": "abstain", "reason": "Waiting."}}
        # Wave 6, T12 (B): attempt adoption with A's edition (must fail)
        if turn == 12:
            return {
                "action": {
                    "kind": "adopt_technique",
                    "technique_id": f"tech-{state['res_b']}-from-{seen_env_ids[1]}",
                    "evidence_edition_id": state["ed_a_id"],
                    "updated_limits": "Should fail.",
                }
            }
        # Wave 7, T13 (A): abstain
        if turn == 13:
            return {"action": {"kind": "abstain", "reason": "Waiting."}}
        # Wave 7, T14 (B): adopt using B's own edition (must succeed)
        return {
            "action": {
                "kind": "adopt_technique",
                "technique_id": f"tech-{state['res_b']}-from-{seen_env_ids[1]}",
                "evidence_edition_id": state["ed_b_id"],
                "updated_limits": "Smears near gutter.",
            }
        }

    router = _make_turn_router(turn_fn)
    spec = LaunchSpec(
        question="Teach transfer test",
        min_residents=2,
        max_residents=2,
        condition="contact",
        max_total_calls=20,
    )
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)
    sched = ResidencyScheduler.resume(run_dir, router)

    # Wave 1
    out1 = await sched.run_steps(2)
    assert all(o.accepted for o in out1)
    res_a = str(state["res_a"])
    res_b = str(state["res_b"])
    state["tech_a_id"] = f"tech-{res_a}-seed"
    with ExhibitionStore(run_dir) as store:
        eds = store.list_public_editions()
        state["ed_a_id"] = next(e.edition_id for e in eds if e.resident_id == res_a)
        state["ed_b_id"] = next(e.edition_id for e in eds if e.resident_id == res_b)
    with ResidentMemoryStore(run_dir, launch.run_id, res_a) as mem_a:
        mem_a.upsert_technique(
            TechniqueRecord(
                technique_id=str(state["tech_a_id"]),
                run_id=launch.run_id,
                resident_id=res_a,
                name="Offset Ruling",
                version=1,
                instructions="Rule every third line with 4px offset.",
                provenance="self",
                failure_cases=["Drifts on wet paper"],
                adopted=True,
                created_at="2026-01-01T00:00:00Z",
            )
        )

    # Wave 2 & 3: refusals
    out_refusals = await sched.run_steps(4)
    assert out_refusals[0].accepted is False and out_refusals[0].error == "technique_requires_teach"
    assert out_refusals[2].accepted is False and out_refusals[2].error == "technique_not_found"

    # Wave 4: valid teach #1 persisted in envelope_attachments, declined by B -> no copy
    out_w4 = await sched.run_steps(2)
    assert all(o.accepted for o in out_w4)
    with ExhibitionStore(run_dir) as store:
        env1 = store.get_exchange_trace(seen_env_ids[0], public_only=False)
        assert env1 is not None and env1.technique_payload is not None
        assert env1.technique_payload["name"] == "Offset Ruling"
    with ResidentMemoryStore(run_dir, launch.run_id, res_b) as mem_b:
        assert mem_b.get_technique(f"tech-{res_b}-from-{seen_env_ids[0]}") is None
        assert not any(t.provenance.startswith("teach:") for t in mem_b.list_techniques())

    # Wave 5: valid teach #2 inspected by B -> unadopted copy created
    out_w5 = await sched.run_steps(2)
    assert all(o.accepted for o in out_w5)
    copied_id = f"tech-{res_b}-from-{seen_env_ids[1]}"
    with ResidentMemoryStore(run_dir, launch.run_id, res_b) as mem_b:
        copied = mem_b.get_technique(copied_id)
        assert copied is not None
        assert copied.adopted is False
        assert copied.version == 1
        assert copied.provenance == f"teach:{seen_env_ids[1]}:from:{res_a}"

    # Wave 6: adopt with A's edition fails
    out_w6 = await sched.run_steps(2)
    assert out_w6[1].accepted is False and out_w6[1].error == "evidence_edition_not_owned"

    # Wave 7: adopt with B's own edition succeeds
    out_w7 = await sched.run_steps(2)
    assert out_w7[1].accepted is True
    with ResidentMemoryStore(run_dir, launch.run_id, res_b) as mem_b:
        adopted = mem_b.get_technique(copied_id)
        assert adopted is not None
        assert adopted.adopted is True
        assert adopted.version == 2
        assert "Drifts on wet paper" in adopted.failure_cases
        assert "Smears near gutter." in adopted.failure_cases


def test_targeted_fts5_recall_surfaces_relevant_older_episode_in_context(tmp_path: Path) -> None:
    assert _est_tokens(_TURN_SYSTEM_PROMPT) <= 700
    run_id = "run-fts-ctx"
    res_id = "res-alpha"

    with ResidentMemoryStore(tmp_path, run_id, res_id) as mem:
        mem.add_episode(
            EpisodeRecord(
                episode_id="ep-old-cobalt",
                run_id=run_id,
                resident_id=res_id,
                created_at="2026-01-01T00:00:00Z",
                title="Cobalt margin trace",
                content="Recorded rare cobalt pigment bleed along left margin.",
                tags=["pigment"],
            )
        )
        mem.add_episode(
            EpisodeRecord(
                episode_id="ep-old-cobalt-forgotten",
                run_id=run_id,
                resident_id=res_id,
                created_at="2026-01-01T00:00:01Z",
                title="Cobalt forgotten note",
                content="Cobalt secret that must not return.",
            )
        )
        mem.exclude_episode("ep-old-cobalt-forgotten", reason="forgot")
        for i in range(15):
            mem.add_episode(
                EpisodeRecord(
                    episode_id=f"ep-filler-{i:02d}",
                    run_id=run_id,
                    resident_id=res_id,
                    created_at=f"2026-01-01T00:{i + 2:02d}:00Z",
                    title=f"Routine sheet filler {i}",
                    content=("Ordinary horizontal ruling line without pigment. " * 14).strip(),
                )
            )

        from eddy.models import Envelope

        inbox = [
            Envelope(
                envelope_id="env-1",
                run_id=run_id,
                sender_id="res-beta",
                recipient_id=res_id,
                envelope_type="request",
                current_state="delivered",
                created_at="2026-01-02T00:00:00Z",
                statement="Did you notice cobalt residue on the earliest sheet?",
            )
        ]

        ctx_w1 = assemble_turn_context(
            resident_id=res_id,
            question="How do margins hold memory?",
            condition="contact",
            permitted_media=["text", "structured_marks"],
            wave=1,
            turn_index=1,
            peer_ids=["res-beta"],
            mem=mem,
            own_editions=[],
            inbox_envelopes=[],
        )
        w1_payload = json.loads(ctx_w1.messages[1].content)
        assert w1_payload["contact_window"]["open"] is False
        assert w1_payload["contact_window"]["reachable_peers"] == []

        ctx_w2 = assemble_turn_context(
            resident_id=res_id,
            question="How do margins hold memory?",
            condition="contact",
            permitted_media=["text", "structured_marks"],
            wave=2,
            turn_index=4,
            peer_ids=["res-beta"],
            mem=mem,
            own_editions=[],
            inbox_envelopes=inbox,
        )
        w2_payload = json.loads(ctx_w2.messages[1].content)
        assert w2_payload["contact_window"]["open"] is True
        assert w2_payload["contact_window"]["reachable_peers"] == ["res-beta"]
        ep_ids = [ep["episode_id"] for ep in w2_payload["episodes"]]
        assert "ep-old-cobalt" in ep_ids
        assert "ep-old-cobalt-forgotten" not in ep_ids
        assert "ep-old-cobalt" in ctx_w2.included_refs
        assert "ep-old-cobalt-forgotten" not in ctx_w2.included_refs
        assert ctx_w2.token_estimate <= ctx_w2.budget_tokens
