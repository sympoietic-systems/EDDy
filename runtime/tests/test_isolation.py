"""Tests for per-resident physical isolation, tombstoned forgetting, and idempotency."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from eddy.models import EpisodeRecord, RunRecord
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore, TombstonedEpisodeError


def test_cross_resident_and_exhibition_isolation(tmp_path: Path) -> None:
    run_id = "run-isolation-01"
    run_dir = tmp_path / run_id
    secret = "CANARY_SECRET_RESIDENT_A_99Z"

    with ExhibitionStore(run_dir) as exh:
        exh.create_run(
            RunRecord(
                run_id=run_id,
                question="Isolation check",
                duration_seconds=3600,
                status="live",
                started_at="2026-12-25T00:00:00Z",
            )
        )

    with ResidentMemoryStore(run_dir, run_id, "res-a") as mem_a:
        mem_a.add_episode(
            EpisodeRecord(
                episode_id="ep-a-1",
                run_id=run_id,
                resident_id="res-a",
                created_at="2026-12-25T00:01:00Z",
                title="Private trial",
                content=f"Observed slip containing {secret}.",
                tags=["private"],
            )
        )
        mem_a.save_draft(
            draft_id="draft-a-1",
            title="Unreleased draft",
            medium="text",
            body=f"Draft secret {secret}",
        )
        assert len(mem_a.search_episodes(secret)) == 1

    with ResidentMemoryStore(run_dir, run_id, "res-b") as mem_b:
        assert mem_b.search_episodes(secret) == []
        assert mem_b.list_eligible_episodes() == []
        assert mem_a_path_is_separate(mem_b.db_path, run_dir, "res-a")

    with ExhibitionStore(run_dir) as exh:
        snapshot_json = json.dumps(exh.get_public_snapshot())
        assert secret not in snapshot_json


def mem_a_path_is_separate(res_b_db: Path, run_dir: Path, res_a_id: str) -> bool:
    return res_b_db.resolve() != (run_dir / "residents" / res_a_id / "memory.db").resolve()


def test_local_forgetting_tombstone_and_summary_invalidation(tmp_path: Path) -> None:
    run_id = "run-forget-01"
    run_dir = tmp_path / run_id
    marker = "FORGOTTEN_MARKER_42X"

    with (
        ResidentMemoryStore(run_dir, run_id, "res-a") as mem_a,
        ResidentMemoryStore(run_dir, run_id, "res-b") as mem_b,
    ):
        ep_a = EpisodeRecord(
            episode_id="ep-forget-1",
            run_id=run_id,
            resident_id="res-a",
            created_at="2026-12-25T00:02:00Z",
            title="Slip note",
            content=f"Detail {marker} should be removed locally.",
            tags=["slip"],
        )
        ep_b = EpisodeRecord(
            episode_id="ep-b-keep",
            run_id=run_id,
            resident_id="res-b",
            created_at="2026-12-25T00:03:00Z",
            title="Received copy",
            content="Independent encounter kept by B.",
            tags=["exchange"],
        )
        mem_a.add_episode(ep_a)
        mem_b.add_episode(ep_b)
        mem_a.save_summary(
            summary_id="sum-a-1",
            source_episode_ids=["ep-forget-1"],
            text=f"Summary referencing {marker}.",
        )

        tombstone = mem_a.exclude_episode("ep-forget-1", reason="user_requested_forget")
        assert tombstone.episode_id == "ep-forget-1"
        assert mem_a.search_episodes(marker) == []
        assert mem_a.list_eligible_episodes() == []

        stale_summary = mem_a.get_summary("sum-a-1")
        assert stale_summary is not None
        assert stale_summary["stale"] is True
        assert stale_summary["text"] == ""

        # Stale retry cannot resurrect tombstoned episode
        with pytest.raises(TombstonedEpisodeError):
            mem_a.add_episode(ep_a)

        # Summary cannot reference tombstoned episode
        with pytest.raises(TombstonedEpisodeError):
            mem_a.save_summary(
                summary_id="sum-a-2",
                source_episode_ids=["ep-forget-1"],
                text="Should fail",
            )

        # Recipient B is completely unaffected
        assert len(mem_b.search_episodes("Independent")) == 1
        assert len(mem_b.list_eligible_episodes()) == 1


def test_exhibition_event_idempotency(tmp_path: Path) -> None:
    run_id = "run-idemp-01"
    run_dir = tmp_path / run_id
    with ExhibitionStore(run_dir) as exh:
        exh.create_run(
            RunRecord(
                run_id=run_id,
                question="Idempotency test",
                duration_seconds=600,
                status="live",
                started_at="2026-12-25T00:00:00Z",
            )
        )
        ev1 = exh.append_event(
            event_id="evt-1",
            action_id="act-same-1",
            run_id=run_id,
            timestamp="2026-12-25T00:01:00Z",
            elapsed_seconds=60,
            event_type="work_released",
            actor_id="printmaker",
            visibility="public",
            summary="First write",
            payload={"edition": "ed-1"},
        )
        ev2 = exh.append_event(
            event_id="evt-1-retry",
            action_id="act-same-1",
            run_id=run_id,
            timestamp="2026-12-25T00:01:05Z",
            elapsed_seconds=65,
            event_type="work_released",
            actor_id="printmaker",
            visibility="public",
            summary="Duplicate retry",
            payload={"edition": "ed-1"},
        )
        assert ev1.seq == ev2.seq
        assert ev1.event_id == ev2.event_id
        assert len(exh.list_public_events()) == 1
