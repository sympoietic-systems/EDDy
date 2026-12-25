"""Exports a self-contained, leak-free static replay bundle from ``exhibition.db``.

Invariant: Never opens or reads any resident's private ``memory.db``.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from eddy.media.marks import compare_editions, render_marks_svg
from eddy.storage.exhibition_db import ExhibitionStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def export_static_replay(run_dir: Path, out_dir: Path) -> Path:
    """Write a dated static replay bundle containing snapshot, SVGs, comparisons, and manifest."""
    run_path = Path(run_dir)
    if not (run_path / "exhibition.db").is_file():
        raise FileNotFoundError(f"No exhibition.db found at {run_path}")

    exported_at = _utc_now()
    with ExhibitionStore(run_path) as store:
        snap = store.get_public_snapshot()
        audit = store.get_operator_audit()
        envelopes = store.list_public_envelopes()
        editions = store.list_public_editions()

    run_info = dict(snap["run"])
    original_started = run_info.get("started_at")
    original_ended = run_info.get("ended_at")
    run_id = str(run_info["run_id"])
    run_info["status"] = "replay"
    snap["run"] = run_info
    snap["exported_at"] = exported_at

    bundle_dir = Path(out_dir) / run_id
    svg_dir = bundle_dir / "svg"
    svg_dir.mkdir(parents=True, exist_ok=True)

    (bundle_dir / "snapshot.json").write_text(json.dumps(snap, indent=2), encoding="utf-8")

    marks_editions = [ed for ed in editions if ed.medium == "structured_marks" and ed.marks is not None]
    svg_files: list[str] = []
    for ed in marks_editions:
        assert ed.marks is not None
        svg_text = render_marks_svg(ed.marks, title=ed.title)
        rel_name = f"svg/{ed.edition_id}.svg"
        (bundle_dir / rel_name).write_text(svg_text, encoding="utf-8")
        svg_files.append(rel_name)

    comparisons: list[dict] = []
    for i, left_ed in enumerate(marks_editions):
        for right_ed in marks_editions[i + 1 :]:
            comparisons.append(compare_editions(left_ed, right_ed, envelopes).model_dump(mode="json"))
    (bundle_dir / "comparisons.json").write_text(
        json.dumps(comparisons, indent=2), encoding="utf-8"
    )

    manifest = {
        "run_id": run_id,
        "question": run_info["question"],
        "exported_at": exported_at,
        "original_started_at": original_started,
        "original_ended_at": original_ended,
        "edition_count": len(editions),
        "event_count": len(snap["events"]),
        "comparison_count": len(comparisons),
        "svg_files": svg_files,
        "integrity_check": audit["integrity_check"],
    }
    (bundle_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return bundle_dir
