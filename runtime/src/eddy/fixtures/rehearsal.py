"""Stage 1 rehearsal fixture: 'Can a line be erased if others have learned to avoid it?'

Creates a complete, idempotent replay run with:
- A 4-resident cohort rationale and acknowledged blind spot.
- Physically isolated private resident memory stores (including a canary secret in Printmaker).
- Two visually identical gaps caused by a shared template (Margin & Fold, NO exchange).
- One verified inherited transformation preserving gap width across templates (Margin -> Interval).
- Both an inspected Challenge and an unread/unselected Offer to demonstrate transport != receipt.
- A Historian text edition that omits Fold, paired with an exhibition-level exclusion note.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from eddy.media.marks import canonical_marks_hash
from eddy.models import (
    BeliefRecord,
    CohortProposal,
    Envelope,
    EpisodeRecord,
    ExclusionNote,
    MarkDocument,
    MarkOperation,
    OperationDerivation,
    ResidentProfile,
    RunRecord,
    WorkEdition,
)
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore

DEFAULT_REHEARSAL_RUN_ID = "rehearsal-erased-line-01"
PRINTMAKER_PRIVATE_CANARY = "PRIVATE_CANARY_PRINTMAKER_7F9A"
_BASE_TIME = datetime(2026, 12, 24, 9, 0, 0, tzinfo=timezone.utc)


def _ts(offset_seconds: int) -> str:
    return (_BASE_TIME + timedelta(seconds=offset_seconds)).isoformat().replace("+00:00", "Z")


def seed_erased_line_rehearsal(
    runs_dir: Path,
    run_id: str = DEFAULT_REHEARSAL_RUN_ID,
) -> Path:
    """Seed (or idempotently verify) the Stage 1 erased-line rehearsal run."""
    run_dir = Path(runs_dir) / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    question = "Can a line be erased if others have learned to avoid it?"
    duration_seconds = 86400

    with ExhibitionStore(run_dir) as store:
        store.create_run(
            RunRecord(
                run_id=run_id,
                question=question,
                duration_seconds=duration_seconds,
                status="replay",
                started_at=_ts(0),
                ended_at=_ts(duration_seconds),
                terminal_reason="Completed 24h Stage 1 paper rehearsal replay.",
                llm_mode="mock",
                model_id="rehearsal-fixture-v1",
                notes="Seeded deterministic replay for Stage 1-2 causal provenance verification.",
            )
        )

        residents = [
            ResidentProfile(
                resident_id="printmaker",
                name="Printmaker",
                practice="Registration, layered editions, and negative space",
                disposition_summary="Treats position and spacing as separate invariants under revision.",
                provisional_assumption="An erased line survives only if its exact plate coordinates remain.",
                material_scope="Template sheet-a4-margin-v1, later open sheet-open-v2",
                status="finished",
            ),
            ResidentProfile(
                resident_id="maker",
                name="Maker",
                practice="Direct geometric mark-making without correspondence",
                disposition_summary="Works quietly from initial template constraints; rarely checks mail.",
                provisional_assumption="A clean blank band clarifies structure on any ruled sheet.",
                material_scope="Template sheet-a4-margin-v1 (independent allocation)",
                status="finished",
            ),
            ResidentProfile(
                resident_id="critic",
                name="Critic",
                practice="Counterexamples and position-reconstruction criteria",
                disposition_summary="Offers pointed objections with no veto or privileged inbox slot.",
                provisional_assumption="A mark survives only if its position can be reconstructed.",
                material_scope="Public releases received through explicit envelopes",
                status="finished",
            ),
            ResidentProfile(
                resident_id="historian",
                name="Historian",
                practice="Selective archiving and short public accounts",
                disposition_summary="Builds concise narratives; prone to dropping quiet independent works.",
                provisional_assumption="Continuity is visible through linked lineages.",
                material_scope="Selected released works (limited circulation allowance)",
                status="finished",
            ),
        ]

        store.save_cohort(
            run_id,
            CohortProposal(
                question=question,
                duration_seconds=duration_seconds,
                rationale=(
                    "Four complementary practices expose the difference between independent "
                    "template convergence (Maker), deliberate revision after critique (Printmaker "
                    "and Critic), and selective historical narration (Historian)."
                ),
                blind_spot=(
                    "No dedicated spatial/acoustic listener resident in this 4-resident rehearsal."
                ),
                model_id="rehearsal-fixture-v1",
                residents=residents,
            ),
            created_at=_ts(0),
        )

        # 00:00 Cohort formed
        store.append_event(
            event_id="evt-0001",
            action_id="act-cohort-formed",
            run_id=run_id,
            timestamp=_ts(0),
            elapsed_seconds=0,
            event_type="cohort_formed",
            actor_id=None,
            visibility="public",
            summary="Cohort of four residents formed for the erased-line invitation.",
            payload={"resident_ids": [r.resident_id for r in residents]},
        )

        # 00:18 Printmaker releases Margin (shared template sheet-a4-margin-v1, void [340, 400])
        margin_marks = MarkDocument(
            width=800,
            height=500,
            template_id="sheet-a4-margin-v1",
            margin_band=(340.0, 400.0),
            operations=[
                MarkOperation(
                    op_id="op-margin-field",
                    kind="field_lines",
                    params={"count": 18, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                ),
                MarkOperation(
                    op_id="op-margin-void",
                    kind="band_remove",
                    params={"x0": 340, "x1": 400, "y0": 70, "y1": 430},
                ),
                MarkOperation(
                    op_id="op-margin-label",
                    kind="annotation",
                    params={"x": 72, "y": 48, "text": "MARGIN // TEMPLATE A4-V1 // VOID 340-400"},
                ),
            ],
        )
        margin_ed = store.save_work_edition(
            WorkEdition(
                edition_id="ed-margin-1",
                work_id="work-margin",
                run_id=run_id,
                resident_id="printmaker",
                title="Margin",
                medium="structured_marks",
                version=1,
                created_at=_ts(18 * 60),
                released_public=True,
                marks=margin_marks,
                template_id="sheet-a4-margin-v1",
                public_note="First plate impression. Removed central 60px strip along template margin.",
                content_hash=canonical_marks_hash(margin_marks),
            )
        )
        store.append_event(
            event_id="evt-0002",
            action_id="act-release-margin",
            run_id=run_id,
            timestamp=_ts(18 * 60),
            elapsed_seconds=18 * 60,
            event_type="work_released",
            actor_id="printmaker",
            visibility="public",
            summary="Printmaker released Margin (ed-margin-1).",
            payload={"work_id": margin_ed.work_id, "edition_id": margin_ed.edition_id},
        )

        # 01:06 Maker releases Fold (same template, identical [340, 400] void, NO exchange!)
        fold_marks = MarkDocument(
            width=800,
            height=500,
            template_id="sheet-a4-margin-v1",
            margin_band=(340.0, 400.0),
            operations=[
                MarkOperation(
                    op_id="op-fold-field",
                    kind="field_lines",
                    params={"count": 18, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                ),
                MarkOperation(
                    op_id="op-fold-void",
                    kind="band_remove",
                    params={"x0": 340, "x1": 400, "y0": 70, "y1": 430},
                ),
                MarkOperation(
                    op_id="op-fold-label",
                    kind="annotation",
                    params={"x": 72, "y": 48, "text": "FOLD // TEMPLATE A4-V1 // VOID 340-400"},
                ),
            ],
        )
        fold_ed = store.save_work_edition(
            WorkEdition(
                edition_id="ed-fold-1",
                work_id="work-fold",
                run_id=run_id,
                resident_id="maker",
                title="Fold",
                medium="structured_marks",
                version=1,
                created_at=_ts(66 * 60),
                released_public=True,
                marks=fold_marks,
                template_id="sheet-a4-margin-v1",
                public_note="Independent sheet using the supplied margin guide. No correspondence read.",
                content_hash=canonical_marks_hash(fold_marks),
            )
        )
        store.append_event(
            event_id="evt-0003",
            action_id="act-release-fold",
            run_id=run_id,
            timestamp=_ts(66 * 60),
            elapsed_seconds=66 * 60,
            event_type="work_released",
            actor_id="maker",
            visibility="public",
            summary="Maker released Fold (ed-fold-1) independently on the same template.",
            payload={"work_id": fold_ed.work_id, "edition_id": fold_ed.edition_id},
        )

        # 03:10 Critic requests Margin -> Printmaker offers copy (inspected)
        req_env = store.create_envelope(
            Envelope(
                envelope_id="env-margin-request",
                run_id=run_id,
                sender_id="critic",
                recipient_id="printmaker",
                envelope_type="request",
                current_state="queued",
                created_at=_ts(190 * 60),
                statement="May I inspect the released plate for Margin?",
                work_edition_id=margin_ed.edition_id,
                visibility="public",
            ),
            initial_note="Request queued by Critic.",
        )
        if len(req_env.transitions) == 1:
            store.advance_envelope("env-margin-request", "delivered", _ts(191 * 60), "Delivered.")
            store.advance_envelope(
                "env-margin-request", "selected_for_context", _ts(192 * 60), "Included in turn."
            )
            store.advance_envelope(
                "env-margin-request", "inspected", _ts(193 * 60), "Printmaker opened request."
            )

        offer_env = store.create_envelope(
            Envelope(
                envelope_id="env-margin-offer",
                run_id=run_id,
                sender_id="printmaker",
                recipient_id="critic",
                envelope_type="offer",
                current_state="queued",
                created_at=_ts(195 * 60),
                statement="Sending the released edition of Margin without private workshop notes.",
                work_edition_id=margin_ed.edition_id,
                reply_to_envelope_id="env-margin-request",
                visibility="public",
            ),
            initial_note="Offer queued by Printmaker.",
        )
        if len(offer_env.transitions) == 1:
            store.advance_envelope("env-margin-offer", "delivered", _ts(196 * 60), "Delivered.")
            store.advance_envelope(
                "env-margin-offer", "selected_for_context", _ts(200 * 60), "Selected by Critic."
            )
            store.advance_envelope(
                "env-margin-offer", "inspected", _ts(205 * 60), "Critic inspected ed-margin-1."
            )

        store.append_event(
            event_id="evt-0004",
            action_id="act-exchange-margin-offer",
            run_id=run_id,
            timestamp=_ts(195 * 60),
            elapsed_seconds=195 * 60,
            event_type="envelope_sent",
            actor_id="printmaker",
            visibility="public",
            summary="Printmaker sent Margin (ed-margin-1) to Critic.",
            payload={"envelope_id": "env-margin-offer", "recipient_id": "critic"},
        )

        # 04:40 Critic sends Challenge to Printmaker (inspected) AND unread Offer to Maker
        chal_env = store.create_envelope(
            Envelope(
                envelope_id="env-critic-challenge",
                run_id=run_id,
                sender_id="critic",
                recipient_id="printmaker",
                envelope_type="challenge",
                current_state="queued",
                created_at=_ts(280 * 60),
                statement="A mark survives only if its position can be reconstructed.",
                work_edition_id=margin_ed.edition_id,
                reply_to_envelope_id="env-margin-offer",
                visibility="public",
            ),
            initial_note="Challenge queued by Critic.",
        )
        if len(chal_env.transitions) == 1:
            store.advance_envelope("env-critic-challenge", "delivered", _ts(281 * 60), "Delivered.")
            store.advance_envelope(
                "env-critic-challenge",
                "selected_for_context",
                _ts(310 * 60),
                "Selected in Printmaker turn.",
            )
            store.advance_envelope(
                "env-critic-challenge",
                "inspected",
                _ts(312 * 60),
                "Printmaker examined the position-reconstruction criterion.",
            )

        unread_env = store.create_envelope(
            Envelope(
                envelope_id="env-unread-review",
                run_id=run_id,
                sender_id="critic",
                recipient_id="maker",
                envelope_type="offer",
                current_state="queued",
                created_at=_ts(285 * 60),
                statement="Comparison notes regarding the central margin band.",
                work_edition_id=margin_ed.edition_id,
                visibility="public",
            ),
            initial_note="Offer queued for Maker.",
        )
        if len(unread_env.transitions) == 1:
            store.advance_envelope(
                "env-unread-review",
                "delivered",
                _ts(286 * 60),
                "Delivered to Maker inbox; never selected or inspected.",
            )

        store.append_event(
            event_id="evt-0005",
            action_id="act-exchange-critic-challenge",
            run_id=run_id,
            timestamp=_ts(280 * 60),
            elapsed_seconds=280 * 60,
            event_type="envelope_sent",
            actor_id="critic",
            visibility="public",
            summary="Critic sent a Challenge to Printmaker and an unread Offer to Maker.",
            payload={
                "inspected_envelope_id": "env-critic-challenge",
                "unread_envelope_id": "env-unread-review",
            },
        )

        # 10:15 Printmaker releases Interval (new template sheet-open-v2, preserves 60px width at [510, 570])
        interval_marks = MarkDocument(
            width=800,
            height=500,
            template_id="sheet-open-v2",
            margin_band=(510.0, 570.0),
            operations=[
                MarkOperation(
                    op_id="op-interval-field",
                    kind="field_lines",
                    params={"count": 18, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                ),
                MarkOperation(
                    op_id="op-interval-void",
                    kind="band_remove",
                    params={"x0": 510, "x1": 570, "y0": 70, "y1": 430},
                    derived_from=OperationDerivation(
                        parent_work_id="work-margin",
                        parent_edition_id="ed-margin-1",
                        parent_op_id="op-margin-void",
                        envelope_id="env-critic-challenge",
                        channel="direct_marks",
                        note="Preserved 60px void width while shifting coordinates after Critic challenge.",
                    ),
                ),
                MarkOperation(
                    op_id="op-interval-detour-upper",
                    kind="detour",
                    params={"x0": 486, "x1": 594, "y": 210, "arc_height": 58},
                    derived_from=OperationDerivation(
                        parent_work_id="work-margin",
                        parent_edition_id="ed-margin-1",
                        parent_op_id="op-margin-void",
                        envelope_id="env-critic-challenge",
                        channel="direct_marks",
                        note="Bridges the relocated 60px gap to test whether interval survives without position.",
                    ),
                ),
                MarkOperation(
                    op_id="op-interval-label",
                    kind="annotation",
                    params={"x": 72, "y": 48, "text": "INTERVAL // SHEET OPEN-V2 // VOID 510-570 (60PX)"},
                ),
            ],
        )
        interval_ed = store.save_work_edition(
            WorkEdition(
                edition_id="ed-interval-1",
                work_id="work-interval",
                run_id=run_id,
                resident_id="printmaker",
                title="Interval",
                medium="structured_marks",
                version=1,
                created_at=_ts(615 * 60),
                released_public=True,
                marks=interval_marks,
                parent_edition_ids=["ed-margin-1"],
                template_id="sheet-open-v2",
                public_note=(
                    "Preserves the 60px pause from Margin at a displaced location [510, 570] "
                    "in response to the Critic's position challenge."
                ),
                content_hash=canonical_marks_hash(interval_marks),
            )
        )
        store.append_event(
            event_id="evt-0006",
            action_id="act-release-interval",
            run_id=run_id,
            timestamp=_ts(615 * 60),
            elapsed_seconds=615 * 60,
            event_type="work_released",
            actor_id="printmaker",
            visibility="public",
            summary="Printmaker released Interval (ed-interval-1), reusing Margin's gap width.",
            payload={
                "work_id": interval_ed.work_id,
                "edition_id": interval_ed.edition_id,
                "parent_edition_id": "ed-margin-1",
                "envelope_id": "env-critic-challenge",
            },
        )

        # 14:30 Historian releases text account that explicitly omits Fold
        history_ed = store.save_work_edition(
            WorkEdition(
                edition_id="ed-history-1",
                work_id="work-history",
                run_id=run_id,
                resident_id="historian",
                title="Notes on Two Gaps",
                medium="text",
                version=1,
                created_at=_ts(870 * 60),
                released_public=True,
                text_body=(
                    "At 00:18 Printmaker established a 60px central omission in Margin. Following "
                    "Critic's challenge at 04:40, Printmaker displaced that same 60px interval "
                    "into Interval (10:15). This note treats the lineage as continuous."
                ),
                parent_edition_ids=["ed-margin-1", "ed-interval-1"],
                public_note="Selective historical summary; omits unlinked sheets.",
            )
        )
        store.record_exclusion_note(
            ExclusionNote(
                exclusion_id="excl-fold-omitted",
                run_id=run_id,
                source_edition_id=history_ed.edition_id,
                omitted_work_id=fold_ed.work_id,
                omitted_edition_id=fold_ed.edition_id,
                actor_id="historian",
                timestamp=_ts(870 * 60),
                reason=(
                    "Historian's account omits Maker's independent sheet Fold (ed-fold-1), "
                    "which shares the same template margin without any recorded exchange."
                ),
                visibility="public",
            )
        )
        store.append_event(
            event_id="evt-0007",
            action_id="act-release-history",
            run_id=run_id,
            timestamp=_ts(870 * 60),
            elapsed_seconds=870 * 60,
            event_type="work_released",
            actor_id="historian",
            visibility="public",
            summary="Historian released Notes on Two Gaps (ed-history-1), omitting Fold.",
            payload={
                "work_id": history_ed.work_id,
                "edition_id": history_ed.edition_id,
                "omitted_edition_id": fold_ed.edition_id,
            },
        )

        # Operator-only event (must never leak in public endpoints)
        store.append_event(
            event_id="evt-op-0001",
            action_id="act-op-checkpoint",
            run_id=run_id,
            timestamp=_ts(900 * 60),
            elapsed_seconds=900 * 60,
            event_type="operator_checkpoint",
            actor_id="operator",
            visibility="operator",
            summary="Internal operator checkpoint verified snapshot integrity.",
            payload={"internal_note": "operator_only_marker"},
        )

        # 24:00 Closeout
        store.append_event(
            event_id="evt-0008",
            action_id="act-run-closed",
            run_id=run_id,
            timestamp=_ts(duration_seconds),
            elapsed_seconds=duration_seconds,
            event_type="run_closed",
            actor_id=None,
            visibility="public",
            summary=(
                "Run closed at 24:00. Unresolved disagreement: Critic kept the position-"
                "reconstruction criterion; Printmaker argued interval width survived."
            ),
            payload={"unresolved": True, "reason": "wall_deadline_reached"},
        )

    # Seed isolated private resident stores (exhibition DB never reads these)
    for res in residents:
        with ResidentMemoryStore(run_dir, run_id, res.resident_id) as mem:
            mem.set_starting_identity(res.model_dump(mode="json"), recorded_at=_ts(0))
            if res.resident_id == "printmaker":
                mem.add_episode(
                    EpisodeRecord(
                        episode_id="ep-pm-private-fail",
                        run_id=run_id,
                        resident_id="printmaker",
                        created_at=_ts(20 * 60),
                        title="Unpublished registration slip",
                        content=(
                            f"Private workshop note ({PRINTMAKER_PRIVATE_CANARY}): "
                            "first proof shifted 14px left before cropping."
                        ),
                        tags=["private", "registration", "failure"],
                        source_ref="draft-slip-01",
                    )
                )
                mem.save_draft(
                    draft_id="draft-pm-secret",
                    title="Discarded edge test",
                    medium="text",
                    body=f"Never released publicly: {PRINTMAKER_PRIVATE_CANARY}",
                    created_at=_ts(25 * 60),
                )
                mem.upsert_belief(
                    BeliefRecord(
                        belief_id="bel-pm-1",
                        run_id=run_id,
                        resident_id="printmaker",
                        proposition="Interval width can outlive fixed plate coordinates.",
                        status="narrowed",
                        scope="speculative sheets (closed boundaries)",
                        supporting_ref="ed-interval-1",
                        opposing_note="Critic maintains exact position is required.",
                        updated_at=_ts(615 * 60),
                    )
                )
            elif res.resident_id == "maker":
                mem.add_episode(
                    EpisodeRecord(
                        episode_id="ep-mk-template",
                        run_id=run_id,
                        resident_id="maker",
                        created_at=_ts(60 * 60),
                        title="Applied template margin",
                        content="Used sheet-a4-margin-v1 guide directly without checking messages.",
                        tags=["template", "independent"],
                    )
                )
            elif res.resident_id == "critic":
                mem.upsert_belief(
                    BeliefRecord(
                        belief_id="bel-cr-1",
                        run_id=run_id,
                        resident_id="critic",
                        proposition="A mark survives only if its position can be reconstructed.",
                        status="adopted",
                        scope="all works reviewed in run",
                        supporting_ref="env-critic-challenge",
                        updated_at=_ts(duration_seconds),
                    )
                )

    return run_dir
