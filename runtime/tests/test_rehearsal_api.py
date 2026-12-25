"""Integration tests for the read-only Exhibition API, SSE stream, and operator auth."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from eddy.api.app import create_app
from eddy.config import EddySettings
from eddy.fixtures.rehearsal import (
    DEFAULT_REHEARSAL_RUN_ID,
    PRINTMAKER_PRIVATE_CANARY,
    seed_erased_line_rehearsal,
)


def _make_client(tmp_path: Path) -> TestClient:
    seed_erased_line_rehearsal(tmp_path)
    settings = EddySettings(runs_dir=tmp_path, operator_token="secret-test-token")
    return TestClient(create_app(settings))


def test_public_snapshot_and_leak_protection(tmp_path: Path) -> None:
    client = _make_client(tmp_path)

    assert client.get("/healthz").json()["status"] == "ok"

    runs = client.get("/api/runs").json()["runs"]
    assert len(runs) == 1
    assert runs[0]["run_id"] == DEFAULT_REHEARSAL_RUN_ID

    resp = client.get(f"/api/runs/{DEFAULT_REHEARSAL_RUN_ID}/snapshot")
    assert resp.status_code == 200
    snap = resp.json()

    # Canary & operator-only events must never appear publicly
    raw = resp.text
    assert PRINTMAKER_PRIVATE_CANARY not in raw
    assert "operator_only_marker" not in raw

    assert snap["cohort"]["blind_spot"]
    assert len(snap["cohort"]["residents"]) == 4
    assert len(snap["editions"]) == 4
    assert len(snap["exclusions_noted"]) == 1
    assert snap["exclusions_noted"][0]["omitted_edition_id"] == "ed-fold-1"


def test_compare_svg_trail_and_exchange_endpoints(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    rid = DEFAULT_REHEARSAL_RUN_ID

    conv = client.get(f"/api/runs/{rid}/compare?left=ed-margin-1&right=ed-fold-1").json()
    assert conv["classification"] == "shared_template_convergence"
    assert any(c["transfer_confirmed"] for c in conv["audio_cues"]) is False

    inh = client.get(f"/api/runs/{rid}/compare?left=ed-margin-1&right=ed-interval-1").json()
    assert inh["classification"] == "recorded_inheritance"
    assert any(c["transfer_confirmed"] for c in inh["audio_cues"]) is True

    svg_resp = client.get(
        f"/api/runs/{rid}/works/work-interval/editions/ed-interval-1/svg?compare_with=ed-margin-1"
    )
    assert svg_resp.status_code == 200
    assert "image/svg+xml" in svg_resp.headers["content-type"]
    assert svg_resp.headers["content-security-policy"] == "sandbox"
    assert 'data-layer="ghost-reference"' in svg_resp.text

    trail = client.get(f"/api/runs/{rid}/residents/printmaker/trail").json()
    assert trail["resident"]["resident_id"] == "printmaker"
    assert PRINTMAKER_PRIVATE_CANARY not in str(trail)

    inspected = client.get(f"/api/runs/{rid}/exchanges/env-critic-challenge").json()
    assert inspected["current_state"] == "inspected"
    assert [t["state"] for t in inspected["transitions"]] == [
        "queued",
        "delivered",
        "selected_for_context",
        "inspected",
    ]

    unread = client.get(f"/api/runs/{rid}/exchanges/env-unread-review").json()
    assert unread["current_state"] == "delivered"
    assert [t["state"] for t in unread["transitions"]] == ["queued", "delivered"]


def test_sse_stream_respects_after_seq_and_operator_auth(tmp_path: Path) -> None:
    client = _make_client(tmp_path)
    rid = DEFAULT_REHEARSAL_RUN_ID

    full_stream = client.get(f"/api/runs/{rid}/stream?once=true")
    assert full_stream.status_code == 200
    assert "text/event-stream" in full_stream.headers["content-type"]
    event_count = full_stream.text.count("event: archive_event")
    assert event_count >= 7
    assert "operator_only_marker" not in full_stream.text

    tail_stream = client.get(f"/api/runs/{rid}/stream?once=true&after_seq=5")
    assert tail_stream.status_code == 200
    assert tail_stream.text.count("event: archive_event") < event_count

    # Operator routes reject missing/wrong token
    assert client.get(f"/operator/runs/{rid}/audit").status_code == 401
    assert (
        client.get(
            f"/operator/runs/{rid}/audit", headers={"X-Operator-Token": "wrong"}
        ).status_code
        == 401
    )

    ok_audit = client.get(
        f"/operator/runs/{rid}/audit",
        headers={"X-Operator-Token": "secret-test-token"},
    )
    assert ok_audit.status_code == 200
    body = ok_audit.json()
    assert body["integrity_check"] == "ok"
    assert body["operator_only_events"] == 1


def test_optional_static_web_dist_serving(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    dist_dir = tmp_path / "dist"
    (dist_dir / "assets").mkdir(parents=True)
    (dist_dir / "index.html").write_text("<!doctype html><html><body>EDDY UI</body></html>", encoding="utf-8")
    (dist_dir / "assets" / "app.js").write_text("console.log('ok');", encoding="utf-8")

    seed_erased_line_rehearsal(runs_dir)
    settings = EddySettings(
        runs_dir=runs_dir,
        operator_token="secret-test-token",
        web_dist_dir=dist_dir,
    )
    client = TestClient(create_app(settings))

    index_resp = client.get("/")
    assert index_resp.status_code == 200
    assert "text/html" in index_resp.headers["content-type"]
    assert "EDDY UI" in index_resp.text
    assert client.get("/assets/app.js").status_code == 200
    assert client.get("/api/runs").status_code == 200
    assert client.get(f"/operator/runs/{DEFAULT_REHEARSAL_RUN_ID}/audit").status_code == 401
