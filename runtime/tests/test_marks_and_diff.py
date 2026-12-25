"""Tests for structured marks hashing, SVG rendering, causal diff, and audio cues."""

from __future__ import annotations

from pathlib import Path

from eddy.fixtures.rehearsal import seed_erased_line_rehearsal
from eddy.media.marks import compare_editions, render_marks_svg
from eddy.models import MarkDocument, MarkOperation, OperationDerivation, WorkEdition
from eddy.storage.exhibition_db import ExhibitionStore


def test_rehearsal_shared_template_vs_recorded_inheritance(tmp_path: Path) -> None:
    run_dir = seed_erased_line_rehearsal(tmp_path)
    with ExhibitionStore(run_dir) as store:
        margin = store.get_work_edition("ed-margin-1")
        fold = store.get_work_edition("ed-fold-1")
        interval = store.get_work_edition("ed-interval-1")
        envelopes = store.list_public_envelopes()

        assert margin is not None and fold is not None and interval is not None

        # Identical lookalike on shared template with NO exchange
        cmp_conv = compare_editions(margin, fold, envelopes)
        assert cmp_conv.classification == "shared_template_convergence"
        assert cmp_conv.band_position_match is True
        assert cmp_conv.band_width_match is True
        assert cmp_conv.shared_template_id == "sheet-a4-margin-v1"
        assert any(c.transfer_confirmed for c in cmp_conv.audio_cues) is False

        # Relocated 60px gap with verified envelope lineage
        cmp_inh = compare_editions(margin, interval, envelopes)
        assert cmp_inh.classification == "recorded_inheritance"
        assert cmp_inh.band_position_match is False
        assert cmp_inh.band_width_match is True
        assert "env-critic-challenge" in cmp_inh.verified_envelope_ids
        assert any(c.transfer_confirmed for c in cmp_inh.audio_cues) is True


def test_unverified_derivation_claim_is_not_confirmed() -> None:
    left = WorkEdition(
        edition_id="ed-l",
        work_id="w-l",
        run_id="r",
        resident_id="alice",
        title="Sheet A",
        medium="structured_marks",
        version=1,
        created_at="2026-12-25T00:00:00Z",
        marks=MarkDocument(
            operations=[
                MarkOperation(
                    op_id="op-l",
                    kind="band_remove",
                    params={"x0": 200, "x1": 260, "y0": 60, "y1": 440},
                )
            ]
        ),
    )
    right = WorkEdition(
        edition_id="ed-r",
        work_id="w-r",
        run_id="r",
        resident_id="bob",
        title="Sheet B",
        medium="structured_marks",
        version=1,
        created_at="2026-12-25T01:00:00Z",
        marks=MarkDocument(
            operations=[
                MarkOperation(
                    op_id="op-r",
                    kind="band_remove",
                    params={"x0": 300, "x1": 360, "y0": 60, "y1": 440},
                    derived_from=OperationDerivation(
                        parent_work_id="w-l",
                        parent_edition_id="ed-l",
                        parent_op_id="op-l",
                        envelope_id="env-missing",
                        channel="direct_marks",
                    ),
                )
            ]
        ),
    )
    cmp_res = compare_editions(left, right, envelopes=[])
    assert cmp_res.classification == "claimed_unverified"
    assert len(cmp_res.unverified_claims) == 1
    assert any(c.transfer_confirmed for c in cmp_res.audio_cues) is False


def test_svg_rendering_is_monochrome_inert_and_supports_ghost() -> None:
    doc = MarkDocument(
        operations=[
            MarkOperation(op_id="f1", kind="field_lines", params={"count": 6}),
            MarkOperation(op_id="b1", kind="band_remove", params={"x0": 500, "x1": 560}),
            MarkOperation(op_id="d1", kind="detour", params={"x0": 480, "x1": 580, "y": 240}),
            MarkOperation(op_id="a1", kind="annotation", params={"x": 40, "y": 30, "text": "<test>"}),
        ]
    )
    ghost = MarkDocument(
        operations=[
            MarkOperation(op_id="g1", kind="band_remove", params={"x0": 340, "x1": 400}),
            MarkOperation(
                op_id="ga1",
                kind="annotation",
                params={"x": 40, "y": 30, "text": "GHOST_HEADER_SHOULD_NOT_RENDER"},
            ),
        ]
    )
    svg_single = render_marks_svg(doc, title="Study <1>")
    assert svg_single == render_marks_svg(doc, title="Study <1>")
    assert "#08090B" in svg_single
    assert "<script" not in svg_single.lower()
    assert "&lt;test&gt;" in svg_single
    assert 'data-layer="ghost-reference"' not in svg_single

    svg_cmp = render_marks_svg(doc, ghost_doc=ghost, title="Compare")
    assert 'data-layer="ghost-reference"' in svg_cmp
    assert "#5A606D" in svg_cmp
    assert "GHOST_HEADER_SHOULD_NOT_RENDER" not in svg_cmp
