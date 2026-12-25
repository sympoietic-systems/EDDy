"""Tests for real-LLM JSON hardening, turn schema-repair retry, and /operator-ui serving."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from eddy.api.app import create_app
from eddy.config import EddySettings
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.base import extract_json_object
from eddy.providers.mock import MockProvider
from eddy.providers.router import ProviderRouter
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.exhibition_db import ExhibitionStore


def test_extract_json_object_strips_think_blocks() -> None:
    raw = (
        '<think>Consider emitting {"bad": 1} first, then refine.</think>\n'
        '{"action": {"kind": "abstain", "reason": "ok"}, "private_note": "hi"}'
    )
    parsed = extract_json_object(raw)
    assert parsed["action"]["kind"] == "abstain"
    assert parsed["action"]["reason"] == "ok"


@pytest.mark.asyncio
async def test_turn_schema_repair_retry_recovers_malformed_output(tmp_path: Path) -> None:
    mock = MockProvider()
    router = ProviderRouter({"mock": mock}, default_provider_id="mock")
    spec = LaunchSpec(question="Repair retry test", condition="solo")
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)

    # First attempt returns unparseable text; second returns valid TurnDecision
    mock._scripted.append("I forgot to emit JSON this time.")
    mock._scripted.append(
        json.dumps({"action": {"kind": "abstain", "reason": "recovered after repair"}})
    )

    sched = ResidencyScheduler.resume(run_dir, router)
    outcomes = await sched.run_steps(1)
    assert outcomes[0].accepted is True
    assert outcomes[0].action_kind == "abstain"

    with ExhibitionStore(run_dir) as store:
        row = store._conn.execute(
            "SELECT payload_json FROM events WHERE visibility = 'operator' ORDER BY seq DESC LIMIT 1"
        ).fetchone()
        assert row is not None
        payload = json.loads(row["payload_json"])
        assert payload["repair_attempts"] == 1


@pytest.mark.asyncio
async def test_turn_schema_repair_fails_cleanly_after_one_retry(tmp_path: Path) -> None:
    mock = MockProvider()
    router = ProviderRouter({"mock": mock}, default_provider_id="mock")
    spec = LaunchSpec(question="Repair exhaustion test", condition="solo")
    launch = await launch_residency(tmp_path, spec, router)
    run_dir = Path(launch.run_dir)

    mock._scripted.append("not json 1")
    mock._scripted.append("not json 2")

    sched = ResidencyScheduler.resume(run_dir, router)
    outcomes = await sched.run_steps(1)
    assert outcomes[0].accepted is False
    assert outcomes[0].action_kind == "invalid"


def test_operator_ui_route_served_when_built(tmp_path: Path) -> None:
    dist_dir = tmp_path / "dist"
    dist_dir.mkdir(parents=True)
    (dist_dir / "index.html").write_text("<html><body>EXHIBITION</body></html>", encoding="utf-8")
    (dist_dir / "operator-ui.html").write_text(
        "<html><body>OPERATOR_UI</body></html>", encoding="utf-8"
    )

    settings = EddySettings(
        _env_file=None,
        runs_dir=tmp_path / "runs",
        operator_token="tok",
        web_dist_dir=dist_dir,
    )
    client = TestClient(create_app(settings))
    resp = client.get("/operator-ui")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    assert "OPERATOR_UI" in resp.text
    assert client.get("/").text == "<html><body>EXHIBITION</body></html>"
