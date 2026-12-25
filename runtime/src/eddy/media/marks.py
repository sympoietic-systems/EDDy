"""Structured monochrome marks medium: hashing, SVG rendering, diffing, and audio cues."""

from __future__ import annotations

import hashlib
import json
from xml.sax.saxutils import escape

from eddy.models import (
    AudioCue,
    ComparisonClassification,
    ComparisonResult,
    Envelope,
    MarkDocument,
    VoidBandMatch,
    WorkEdition,
)

_DELIVERED_STATES = {
    "delivered",
    "selected_for_context",
    "inspected",
    "cited",
    "transformed",
}
_VOID_KINDS = {"band_remove", "gap", "cut"}


def canonical_marks_hash(doc: MarkDocument) -> str:
    """Deterministic SHA-256 hash over canonical JSON of a MarkDocument."""
    encoded = json.dumps(doc.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode(
        "utf-8"
    )
    return hashlib.sha256(encoded).hexdigest()


def extract_void_bands(doc: MarkDocument) -> list[tuple[float, float]]:
    """Extract normalized horizontal (x0, x1) void intervals from a MarkDocument."""
    bands: list[tuple[float, float]] = []
    for op in doc.operations:
        if op.kind in _VOID_KINDS:
            x0 = float(op.params.get("x0", 0.0))
            x1 = float(op.params.get("x1", x0))
            if x1 > x0:
                bands.append((round(x0, 2), round(x1, 2)))
    return bands


def _render_operations_group(
    doc: MarkDocument,
    *,
    stroke: str,
    opacity: float,
    stroke_width: float,
    dashed: bool = False,
    include_annotations: bool = True,
) -> list[str]:
    parts: list[str] = []
    dash_attr = ' stroke-dasharray="5 5"' if dashed else ""
    void_bands = extract_void_bands(doc)

    def _split_horizontal(y: float, x_start: float, x_end: float) -> list[tuple[float, float]]:
        segments: list[tuple[float, float]] = [(x_start, x_end)]
        for bx0, bx1 in sorted(void_bands):
            next_segs: list[tuple[float, float]] = []
            for sx0, sx1 in segments:
                if bx1 <= sx0 or bx0 >= sx1:
                    next_segs.append((sx0, sx1))
                else:
                    if sx0 < bx0:
                        next_segs.append((sx0, bx0))
                    if bx1 < sx1:
                        next_segs.append((bx1, sx1))
            segments = next_segs
        return segments

    for op in doc.operations:
        p = op.params
        if op.kind == "field_lines":
            count = int(p.get("count", 18))
            y_start = float(p.get("y0", 70.0))
            y_end = float(p.get("y1", doc.height - 70.0))
            x0 = float(p.get("x0", 64.0))
            x1 = float(p.get("x1", doc.width - 64.0))
            step = (y_end - y_start) / max(count - 1, 1)
            for idx in range(count):
                y = round(y_start + idx * step, 2)
                for sx0, sx1 in _split_horizontal(y, x0, x1):
                    parts.append(
                        f'<line x1="{sx0:.2f}" y1="{y:.2f}" x2="{sx1:.2f}" y2="{y:.2f}" '
                        f'stroke="{stroke}" stroke-width="{stroke_width}" '
                        f'stroke-opacity="{opacity}"{dash_attr} />'
                    )
        elif op.kind == "stroke":
            x0 = float(p.get("x0", 64.0))
            y0 = float(p.get("y0", doc.height / 2))
            x1 = float(p.get("x1", doc.width - 64.0))
            y1 = float(p.get("y1", doc.height / 2))
            w = float(p.get("stroke_width", stroke_width * 1.4))
            parts.append(
                f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" '
                f'stroke="{stroke}" stroke-width="{w:.2f}" '
                f'stroke-opacity="{opacity}"{dash_attr} />'
            )
        elif op.kind in _VOID_KINDS:
            bx0 = float(p.get("x0", 340.0))
            bx1 = float(p.get("x1", 400.0))
            by0 = float(p.get("y0", 60.0))
            by1 = float(p.get("y1", doc.height - 60.0))
            # Paired break ticks at top and bottom of the void band
            for bx in (bx0, bx1):
                parts.append(
                    f'<line x1="{bx:.2f}" y1="{by0 - 8:.2f}" x2="{bx:.2f}" y2="{by0 + 6:.2f}" '
                    f'stroke="{stroke}" stroke-width="{stroke_width * 1.2:.2f}" '
                    f'stroke-opacity="{min(opacity + 0.1, 1.0):.2f}" />'
                )
                parts.append(
                    f'<line x1="{bx:.2f}" y1="{by1 - 6:.2f}" x2="{bx:.2f}" y2="{by1 + 8:.2f}" '
                    f'stroke="{stroke}" stroke-width="{stroke_width * 1.2:.2f}" '
                    f'stroke-opacity="{min(opacity + 0.1, 1.0):.2f}" />'
                )
            parts.append(
                f'<rect x="{bx0:.2f}" y="{by0:.2f}" width="{max(bx1 - bx0, 0.0):.2f}" '
                f'height="{max(by1 - by0, 0.0):.2f}" fill="none" stroke="{stroke}" '
                f'stroke-width="0.75" stroke-dasharray="3 5" stroke-opacity="{opacity * 0.45:.2f}" />'
            )
        elif op.kind == "detour":
            x0 = float(p.get("x0", 480.0))
            x1 = float(p.get("x1", 600.0))
            y = float(p.get("y", doc.height / 2))
            arc = float(p.get("arc_height", 58.0))
            mid = (x0 + x1) / 2.0
            parts.append(
                f'<path d="M {x0:.2f} {y:.2f} C {x0 + 18:.2f} {y - arc:.2f}, '
                f'{mid - 16:.2f} {y - arc:.2f}, {mid:.2f} {y - arc:.2f} '
                f'C {mid + 16:.2f} {y - arc:.2f}, {x1 - 18:.2f} {y - arc:.2f}, '
                f'{x1:.2f} {y:.2f}" fill="none" stroke="{stroke}" '
                f'stroke-width="{stroke_width * 1.35:.2f}" stroke-opacity="{opacity}"{dash_attr} />'
            )
        elif op.kind == "overlay":
            x0 = float(p.get("x0", 64.0))
            y0 = float(p.get("y0", 64.0))
            w = float(p.get("width", doc.width - 128.0))
            h = float(p.get("height", doc.height - 128.0))
            parts.append(
                f'<rect x="{x0:.2f}" y="{y0:.2f}" width="{w:.2f}" height="{h:.2f}" '
                f'fill="none" stroke="{stroke}" stroke-width="0.9" '
                f'stroke-dasharray="2 4" stroke-opacity="{opacity * 0.65:.2f}" />'
            )
        elif op.kind == "annotation" and include_annotations:
            x = float(p.get("x", 64.0))
            y = float(p.get("y", 42.0))
            text = escape(str(p.get("text", "")))
            if text:
                parts.append(
                    f'<text x="{x:.2f}" y="{y:.2f}" fill="{stroke}" fill-opacity="{opacity:.2f}" '
                    f'font-family="JetBrains Mono, Consolas, monospace" font-size="11">{text}</text>'
                )
    return parts


def render_marks_svg(
    doc: MarkDocument,
    ghost_doc: MarkDocument | None = None,
    title: str | None = None,
) -> str:
    """Render a monochrome, inert SVG for a structured-marks sheet (with optional ghost overlay)."""
    w, h = doc.width, doc.height
    lines: list[str] = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" '
            f'role="img" aria-label="{escape(title or "Structured marks sheet")}">'
        ),
        f'<title>{escape(title or "Structured marks sheet")}</title>',
        "<defs>",
        '<pattern id="stipple" width="24" height="24" patternUnits="userSpaceOnUse">',
        '<circle cx="1" cy="1" r="0.85" fill="#FFFFFF" fill-opacity="0.12" />',
        "</pattern>",
        "</defs>",
        f'<rect width="{w}" height="{h}" fill="#08090B" />',
        f'<rect width="{w}" height="{h}" fill="url(#stipple)" />',
        # Corner crosshairs
        (
            f'<path d="M 16 10 V 22 M 10 16 H 22 M {w - 16} 10 V 22 M {w - 22} 16 H {w - 10} '
            f'M 16 {h - 22} V {h - 10} M 10 {h - 16} H 22 M {w - 16} {h - 22} V {h - 10} '
            f'M {w - 22} {h - 16} H {w - 10}" stroke="#FFFFFF" stroke-opacity="0.28" stroke-width="1" />'
        ),
        # Subtle margin datum rule
        (
            f'<line x1="48" y1="{h - 40}" x2="{w - 48}" y2="{h - 40}" '
            'stroke="#FFFFFF" stroke-opacity="0.18" stroke-width="1" />'
        ),
    ]

    if ghost_doc is not None:
        lines.append('<g data-layer="ghost-reference">')
        lines.extend(
            _render_operations_group(
                ghost_doc,
                stroke="#5A606D",
                opacity=0.45,
                stroke_width=1.0,
                dashed=True,
                include_annotations=False,
            )
        )
        lines.append("</g>")

    lines.append('<g data-layer="active-edition">')
    lines.extend(_render_operations_group(doc, stroke="#E8EBF0", opacity=0.92, stroke_width=1.25))
    lines.append("</g>")
    lines.append("</svg>")
    return "\n".join(lines)


def _envelope_was_delivered_to(env: Envelope, recipient_id: str) -> bool:
    if env.recipient_id != recipient_id:
        return False
    if env.current_state in _DELIVERED_STATES:
        return True
    return any(t.state in _DELIVERED_STATES for t in env.transitions)


def build_audio_cues(
    doc: MarkDocument,
    *,
    transfer_confirmed: bool = False,
    source_edition_id: str | None = None,
    envelope_id: str | None = None,
) -> list[AudioCue]:
    """Map a sheet's strokes and voids to normalized [0.0, 1.0] tactile audio cues."""
    width = float(max(doc.width, 1))
    bands = sorted(extract_void_bands(doc))
    cues: list[AudioCue] = []
    cursor = 0.0
    cue_idx = 0

    for bx0, bx1 in bands:
        sx0 = max(min(bx0 / width, 1.0), 0.0)
        sx1 = max(min(bx1 / width, 1.0), sx0)
        if sx0 > cursor:
            cue_idx += 1
            cues.append(
                AudioCue(
                    cue_id=f"cue-{cue_idx}",
                    op_id="field_lines",
                    kind="friction_stroke",
                    start_t=round(cursor, 4),
                    end_t=round(sx0, 4),
                    x_start=round(cursor * width, 2),
                    x_end=round(bx0, 2),
                    transfer_confirmed=False,
                    label="dry stroke",
                )
            )
        cue_idx += 1
        cues.append(
            AudioCue(
                cue_id=f"cue-{cue_idx}",
                op_id="void_band",
                kind="interruption_gap",
                start_t=round(sx0, 4),
                end_t=round(sx1, 4),
                x_start=round(bx0, 2),
                x_end=round(bx1, 2),
                transfer_confirmed=transfer_confirmed,
                source_edition_id=source_edition_id if transfer_confirmed else None,
                envelope_id=envelope_id if transfer_confirmed else None,
                label="inherited interruption" if transfer_confirmed else "interruption gap",
            )
        )
        cursor = sx1

    if cursor < 1.0:
        cue_idx += 1
        cues.append(
            AudioCue(
                cue_id=f"cue-{cue_idx}",
                op_id="field_lines",
                kind="friction_stroke",
                start_t=round(cursor, 4),
                end_t=1.0,
                x_start=round(cursor * width, 2),
                x_end=round(width, 2),
                transfer_confirmed=False,
                label="dry stroke resume",
            )
        )

    for op in doc.operations:
        if op.kind == "detour":
            cue_idx += 1
            dx0 = float(op.params.get("x0", 0.0))
            dx1 = float(op.params.get("x1", dx0 + 40.0))
            cues.append(
                AudioCue(
                    cue_id=f"cue-{cue_idx}",
                    op_id=op.op_id,
                    kind="detour_arc",
                    start_t=round(max(min(dx0 / width, 1.0), 0.0), 4),
                    end_t=round(max(min(dx1 / width, 1.0), 0.0), 4),
                    x_start=round(dx0, 2),
                    x_end=round(dx1, 2),
                    transfer_confirmed=transfer_confirmed,
                    source_edition_id=source_edition_id if transfer_confirmed else None,
                    envelope_id=envelope_id if transfer_confirmed else None,
                    label="detour arc",
                )
            )
    return cues


def compare_editions(
    left: WorkEdition,
    right: WorkEdition,
    envelopes: list[Envelope],
) -> ComparisonResult:
    """Compare two work editions geometrically and causally against recorded envelopes."""
    env_by_id = {e.envelope_id: e for e in envelopes}
    matched_bands: list[VoidBandMatch] = []
    band_position_match = False
    band_width_match = False

    if left.marks is not None and right.marks is not None:
        left_bands = extract_void_bands(left.marks)
        right_bands = extract_void_bands(right.marks)
        for lb in left_bands:
            lw = round(lb[1] - lb[0], 2)
            for rb in right_bands:
                rw = round(rb[1] - rb[0], 2)
                exact_pos = abs(lb[0] - rb[0]) <= 2.0 and abs(lb[1] - rb[1]) <= 2.0
                same_width = abs(lw - rw) <= 2.0
                if exact_pos or same_width:
                    matched_bands.append(
                        VoidBandMatch(
                            left_band=lb,
                            right_band=rb,
                            left_width=lw,
                            right_width=rw,
                            exact_position_match=exact_pos,
                            width_match=same_width,
                        )
                    )
                    if exact_pos:
                        band_position_match = True
                    if same_width:
                        band_width_match = True

    verified_envelope_ids: list[str] = []
    unverified_claims: list[dict[str, str | None]] = []
    has_direct_claim = False
    has_verified_lineage = False

    if right.marks is not None:
        for op in right.marks.operations:
            deriv = op.derived_from
            if deriv is None or deriv.parent_edition_id != left.edition_id:
                continue
            has_direct_claim = True
            same_author_self_revision = left.resident_id == right.resident_id
            env = env_by_id.get(deriv.envelope_id) if deriv.envelope_id else None
            env_delivered = env is not None and _envelope_was_delivered_to(env, right.resident_id)

            if env_delivered or (same_author_self_revision and deriv.envelope_id is None):
                has_verified_lineage = True
                if env is not None and env.envelope_id not in verified_envelope_ids:
                    verified_envelope_ids.append(env.envelope_id)
            else:
                unverified_claims.append(
                    {
                        "op_id": op.op_id,
                        "parent_edition_id": deriv.parent_edition_id,
                        "envelope_id": deriv.envelope_id,
                        "reason": (
                            "Declared envelope was not found or never reached delivered/inspected "
                            f"state for {right.resident_id}."
                        ),
                    }
                )

    left_tpl = left.template_id or (left.marks.template_id if left.marks else None)
    right_tpl = right.template_id or (right.marks.template_id if right.marks else None)
    shared_template = left_tpl if (left_tpl and left_tpl == right_tpl) else None

    if has_verified_lineage:
        classification: ComparisonClassification = "recorded_inheritance"
        env_note = (
            f" via verified envelope {', '.join(verified_envelope_ids)}"
            if verified_envelope_ids
            else " via self-revision lineage"
        )
        explanation = (
            f"{right.title} explicitly derives at least one operation from {left.title}{env_note}."
        )
    elif has_direct_claim and unverified_claims:
        classification = "claimed_unverified"
        explanation = (
            f"{right.title} claims derivation from {left.title}, but no delivered/inspected "
            "envelope verifies that transfer."
        )
    elif shared_template and (band_position_match or band_width_match):
        classification = "shared_template_convergence"
        explanation = (
            f"{right.title} and {left.title} match geometrically on shared template "
            f"'{shared_template}' with no recorded exchange between their makers."
        )
    else:
        classification = "independent"
        explanation = (
            f"No recorded exchange or shared template links {left.title} and {right.title}."
        )

    audio_cues: list[AudioCue] = []
    if right.marks is not None:
        audio_cues = build_audio_cues(
            right.marks,
            transfer_confirmed=(classification == "recorded_inheritance"),
            source_edition_id=left.edition_id if classification == "recorded_inheritance" else None,
            envelope_id=verified_envelope_ids[0] if verified_envelope_ids else None,
        )

    return ComparisonResult(
        left_edition_id=left.edition_id,
        right_edition_id=right.edition_id,
        left_title=left.title,
        right_title=right.title,
        classification=classification,
        explanation=explanation,
        shared_template_id=shared_template,
        band_position_match=band_position_match,
        band_width_match=band_width_match,
        matched_bands=matched_bands,
        verified_envelope_ids=verified_envelope_ids,
        unverified_claims=unverified_claims,
        audio_cues=audio_cues,
    )
