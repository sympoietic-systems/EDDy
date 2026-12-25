"""Fair rotating turn scheduler with wave isolation and crash-safe resumption."""

from __future__ import annotations

import asyncio
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

from pydantic import BaseModel, ValidationError

from eddy.collections.store import load_collection, lookup_passage
from eddy.media.marks import canonical_marks_hash
from eddy.models import (
    BeliefRecord,
    DispositionVersion,
    Envelope,
    EpisodeRecord,
    TechniqueRecord,
    WorkEdition,
)
from eddy.orchestrator.launch import LaunchSpec
from eddy.providers.base import LLMRequest, ProviderError, extract_json_object
from eddy.providers.router import ProviderRouter
from eddy.scheduler.actions import (
    AbstainAction,
    InspectEnvelopeAction,
    MakeWorkAction,
    ProposeTechniqueAction,
    RequestSourceAction,
    ReviseWorkAction,
    SendEnvelopeAction,
    TurnDecision,
    UpdateBeliefAction,
    UpdateDispositionAction,
)
from eddy.scheduler.context import assemble_turn_context
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse_ts(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


class TurnOutcome(BaseModel):
    """Structured result recorded for one executed scheduler turn."""

    turn_index: int
    wave: int
    resident_id: str
    action_id: str
    action_kind: str
    accepted: bool
    summary: str
    provider_id: str
    model_id: str
    error: str | None = None


class ResidencyScheduler:
    """Runs persistent residents in fair rotating waves over stateless providers."""

    def __init__(
        self,
        run_dir: Path,
        run_id: str,
        spec: LaunchSpec,
        router: ProviderRouter,
    ) -> None:
        self.run_dir = Path(run_dir)
        self.run_id = run_id
        self.spec = spec
        self.router = router
        self._sem = asyncio.Semaphore(spec.max_concurrent_calls)

    @classmethod
    def resume(cls, run_dir: Path, router: ProviderRouter) -> ResidencyScheduler:
        """Restore a scheduler strictly from persisted ``exhibition.db`` state."""
        run_path = Path(run_dir)
        with ExhibitionStore(run_path) as store:
            run = store.get_run()
            if run is None:
                raise ValueError(f"No run found at {run_path}")
            raw_cfg = store.get_run_config(run.run_id)
            if raw_cfg is None:
                raise ValueError(f"Run {run.run_id!r} has no persisted launch config.")
            spec = LaunchSpec.model_validate(raw_cfg)
        return cls(run_path, run.run_id, spec, router)

    def _completed_turn_count(self, store: ExhibitionStore) -> int:
        events = store.list_public_events(0)
        return sum(1 for ev in events if ev.action_id.startswith(f"turn-{self.run_id}-"))

    def _wall_elapsed_seconds(self, started_at: str) -> float:
        delta = datetime.now(timezone.utc) - _parse_ts(started_at)
        return max(round(delta.total_seconds(), 2), 0.0)

    def close_run(self, reason: str = "completed") -> None:
        """Idempotently close the residency and record the terminal event."""
        now = _utc_now()
        with ExhibitionStore(self.run_dir) as store:
            run = store.get_run(self.run_id)
            if run is None or run.status == "closed":
                return
            elapsed = self._wall_elapsed_seconds(run.started_at)
            store.update_run_status(
                self.run_id, "closed", ended_at=now, terminal_reason=reason
            )
            store.append_event(
                event_id=f"evt-{self.run_id}-closed",
                action_id=f"act-{self.run_id}-closed",
                run_id=self.run_id,
                timestamp=now,
                elapsed_seconds=elapsed,
                event_type="run_closed",
                actor_id=None,
                visibility="public",
                summary=f"Run closed: {reason}",
                payload={"reason": reason},
            )

    async def run_steps(
        self,
        max_steps: int,
        *,
        respect_wall_clock: bool = True,
    ) -> list[TurnOutcome]:
        """Execute up to ``max_steps`` fair rotating resident turns."""
        if max_steps <= 0:
            return []

        with ExhibitionStore(self.run_dir) as store:
            run = store.get_run(self.run_id)
            cohort = store.get_cohort(self.run_id)
            if run is None or cohort is None:
                raise ValueError(f"Run {self.run_id!r} missing metadata or cohort.")
            if run.status == "closed":
                return []
            resident_ids = [r.resident_id for r in cohort.residents]
            started_at = run.started_at
            completed_turns = self._completed_turn_count(store)

        if not resident_ids:
            self.close_run("no_residents")
            return []

        outcomes: list[TurnOutcome] = []
        n_res = len(resident_ids)

        for _ in range(max_steps):
            if respect_wall_clock and self._wall_elapsed_seconds(started_at) >= self.spec.duration_seconds:
                self.close_run("wall_deadline_reached")
                break
            if completed_turns >= self.spec.effective_max_calls:
                self.close_run("call_budget_exhausted")
                break

            turn_index = completed_turns + 1
            wave = ((turn_index - 1) // n_res) + 1
            resident_id = resident_ids[(turn_index - 1) % n_res]
            peer_ids = [rid for rid in resident_ids if rid != resident_id]
            action_id = f"turn-{self.run_id}-{turn_index:04d}-{resident_id}"

            outcome = await self._execute_single_turn(
                turn_index=turn_index,
                wave=wave,
                resident_id=resident_id,
                peer_ids=peer_ids,
                started_at=started_at,
                action_id=action_id,
            )
            outcomes.append(outcome)
            completed_turns += 1

        return outcomes

    async def run_autonomous(
        self,
        *,
        interval_seconds: float = 5.0,
        max_steps: int | None = None,
        stop_event: asyncio.Event | None = None,
        respect_wall_clock: bool = True,
    ) -> list[TurnOutcome]:
        """Run turns continuously on a paced clock until deadline, budget, max_steps, or stop."""
        collected: list[TurnOutcome] = []
        steps_taken = 0

        while True:
            if stop_event is not None and stop_event.is_set():
                break
            if max_steps is not None and steps_taken >= max_steps:
                break

            batch = await self.run_steps(1, respect_wall_clock=respect_wall_clock)
            if not batch:
                break
            collected.extend(batch)
            steps_taken += len(batch)

            if max_steps is not None and steps_taken >= max_steps:
                break

            if interval_seconds > 0:
                if stop_event is not None:
                    try:
                        await asyncio.wait_for(stop_event.wait(), timeout=interval_seconds)
                        break
                    except asyncio.TimeoutError:
                        pass
                else:
                    await asyncio.sleep(interval_seconds)

        return collected

    async def _execute_single_turn(
        self,
        *,
        turn_index: int,
        wave: int,
        resident_id: str,
        peer_ids: list[str],
        started_at: str,
        action_id: str,
    ) -> TurnOutcome:
        async with self._sem:
            with ExhibitionStore(self.run_dir) as store:
                all_public_editions = store.list_public_editions()
                own_editions = [e for e in all_public_editions if e.resident_id == resident_id]
                inbox = store.list_envelopes_for_recipient(
                    resident_id, states=("delivered", "selected_for_context")
                )

            with ResidentMemoryStore(self.run_dir, self.run_id, resident_id) as mem:
                ctx = assemble_turn_context(
                    resident_id=resident_id,
                    question=self.spec.question,
                    condition=self.spec.condition,
                    permitted_media=self.spec.permitted_media,
                    wave=wave,
                    turn_index=turn_index,
                    peer_ids=peer_ids,
                    mem=mem,
                    own_editions=own_editions,
                    inbox_envelopes=inbox,
                )

            # Record selection state in exhibition archive for delivered envelopes entered in context
            now = _utc_now()
            if ctx.selected_envelope_ids:
                with ExhibitionStore(self.run_dir) as store:
                    for env_id in ctx.selected_envelope_ids:
                        env = store.get_exchange_trace(env_id, public_only=False)
                        if env is not None and env.current_state == "delivered":
                            store.advance_envelope(
                                env_id,
                                "selected_for_context",
                                now,
                                f"Included in {resident_id} turn {turn_index}.",
                            )

            adapter = self.router.resolve(resident_id, self.spec.data_classification)
            req = LLMRequest(
                messages=ctx.messages,
                temperature=0.7,
                max_tokens=self.spec.max_output_tokens_per_turn,
                response_format_json=True,
                data_classification=self.spec.data_classification,
                logical_action_id=action_id,
            )

            error_msg: str | None = None
            decision: TurnDecision | None = None
            provider_id = adapter.capability.provider_id
            model_id = adapter.capability.model_id
            latency_ms = 0.0

            try:
                resp = await adapter.complete(req)
                provider_id = resp.provider_id
                model_id = resp.model_id
                latency_ms = resp.latency_ms
                raw_obj = extract_json_object(resp.content)
                decision = TurnDecision.model_validate(raw_obj)
            except (ProviderError, ValidationError, json.JSONDecodeError) as exc:
                error_msg = str(exc)

            accepted = False
            action_kind = "invalid"
            summary = ""

            ts = _utc_now()
            elapsed = self._wall_elapsed_seconds(started_at)

            with ExhibitionStore(self.run_dir) as store, ResidentMemoryStore(
                self.run_dir, self.run_id, resident_id
            ) as mem:
                if decision is not None:
                    action_kind = decision.action.kind
                    accepted, summary, error_msg = self._apply_action(
                        store=store,
                        mem=mem,
                        resident_id=resident_id,
                        peer_ids=peer_ids,
                        wave=wave,
                        turn_index=turn_index,
                        ts=ts,
                        decision=decision,
                        inbox=inbox,
                    )
                else:
                    summary = f"{resident_id} turn {turn_index} failed: {error_msg}"

                # Store turn outcome event publicly (never includes private_note!)
                store.update_resident_status(resident_id, "resting")
                store.append_event(
                    event_id=f"evt-{action_id}",
                    action_id=action_id,
                    run_id=self.run_id,
                    timestamp=ts,
                    elapsed_seconds=elapsed,
                    event_type="turn_completed" if accepted else "turn_rejected",
                    actor_id=resident_id,
                    visibility="public",
                    summary=summary,
                    payload={
                        "turn_index": turn_index,
                        "wave": wave,
                        "action_kind": action_kind,
                        "accepted": accepted,
                        "provider_id": provider_id,
                        "model_id": model_id,
                    },
                )

                # Store operator-only telemetry event with context accounting
                store.append_event(
                    event_id=f"evt-op-{action_id}",
                    action_id=f"op-{action_id}",
                    run_id=self.run_id,
                    timestamp=ts,
                    elapsed_seconds=elapsed,
                    event_type="turn_telemetry",
                    actor_id=resident_id,
                    visibility="operator",
                    summary=f"Turn {turn_index} telemetry ({provider_id}/{model_id}).",
                    payload={
                        "turn_index": turn_index,
                        "included_refs": ctx.included_refs,
                        "excluded_refs": ctx.excluded_refs,
                        "token_estimate": ctx.token_estimate,
                        "provider_id": provider_id,
                        "model_id": model_id,
                        "latency_ms": latency_ms,
                        "error": error_msg,
                    },
                )

            return TurnOutcome(
                turn_index=turn_index,
                wave=wave,
                resident_id=resident_id,
                action_id=action_id,
                action_kind=action_kind,
                accepted=accepted,
                summary=summary,
                provider_id=provider_id,
                model_id=model_id,
                error=error_msg,
            )

    def _apply_action(
        self,
        *,
        store: ExhibitionStore,
        mem: ResidentMemoryStore,
        resident_id: str,
        peer_ids: list[str],
        wave: int,
        turn_index: int,
        ts: str,
        decision: TurnDecision,
        inbox: list[Envelope],
    ) -> tuple[bool, str, str | None]:
        act = decision.action

        def _record_private_episode(title: str, content: str, source_ref: str | None = None) -> None:
            note = decision.private_note.strip()
            body = f"{content}\n{note}" if note else content
            mem.add_episode(
                EpisodeRecord(
                    episode_id=f"ep-{resident_id}-t{turn_index:04d}",
                    run_id=self.run_id,
                    resident_id=resident_id,
                    created_at=ts,
                    title=title,
                    content=body,
                    tags=[act.kind, f"wave-{wave}"],
                    source_ref=source_ref,
                )
            )

        if isinstance(act, MakeWorkAction):
            if act.medium not in self.spec.permitted_media:
                return False, f"Refused unpermitted medium {act.medium!r}.", "unpermitted_medium"
            work_id = f"work-{resident_id}-t{turn_index}"
            ed_id = f"ed-{resident_id}-t{turn_index}-v1"
            content_hash = canonical_marks_hash(act.marks) if act.marks is not None else ""
            tpl = act.template_id or (act.marks.template_id if act.marks else None)
            store.save_work_edition(
                WorkEdition(
                    edition_id=ed_id,
                    work_id=work_id,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    title=act.title,
                    medium=act.medium,
                    version=1,
                    created_at=ts,
                    released_public=act.release_public,
                    text_body=act.text_body,
                    marks=act.marks,
                    template_id=tpl,
                    public_note=act.public_note,
                    content_hash=content_hash,
                )
            )
            _record_private_episode(f"Made {act.title}", f"Created edition {ed_id}.", ed_id)
            return True, f"{resident_id} released {act.title} ({ed_id}).", None

        if isinstance(act, ReviseWorkAction):
            if act.medium not in self.spec.permitted_media:
                return False, f"Refused unpermitted medium {act.medium!r}.", "unpermitted_medium"
            parent = store.get_work_edition(act.parent_edition_id, public_only=False)
            if parent is None:
                return (
                    False,
                    f"Refused revision: parent edition {act.parent_edition_id!r} not found.",
                    "missing_parent",
                )
            delivered_edition_ids = {env.work_edition_id for env in inbox if env.work_edition_id}
            all_delivered_envs = store.list_envelopes_for_recipient(
                resident_id,
                states=("delivered", "selected_for_context", "inspected", "cited", "transformed"),
            )
            delivered_edition_ids |= {
                env.work_edition_id for env in all_delivered_envs if env.work_edition_id
            }
            if parent.resident_id != resident_id and parent.edition_id not in delivered_edition_ids:
                return (
                    False,
                    f"Refused revision: {parent.edition_id} was never delivered to {resident_id}.",
                    "parent_not_delivered",
                )
            ed_id = f"ed-{resident_id}-t{turn_index}-v{parent.version + 1}"
            content_hash = canonical_marks_hash(act.marks) if act.marks is not None else ""
            tpl = act.template_id if hasattr(act, "template_id") else (act.marks.template_id if act.marks else None)
            store.save_work_edition(
                WorkEdition(
                    edition_id=ed_id,
                    work_id=parent.work_id,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    title=act.title,
                    medium=act.medium,
                    version=parent.version + 1,
                    created_at=ts,
                    released_public=act.release_public,
                    text_body=act.text_body,
                    marks=act.marks,
                    parent_edition_ids=[parent.edition_id],
                    template_id=tpl,
                    public_note=act.public_note,
                    content_hash=content_hash,
                )
            )
            if act.envelope_id:
                env = store.get_exchange_trace(act.envelope_id, public_only=False)
                if env is not None and env.recipient_id == resident_id:
                    store.advance_envelope(
                        act.envelope_id, "transformed", ts, f"Used in revision {ed_id}."
                    )
            _record_private_episode(
                f"Revised {parent.title} -> {act.title}",
                f"Produced revision {ed_id} from {parent.edition_id}.",
                ed_id,
            )
            return True, f"{resident_id} released revision {act.title} ({ed_id}).", None

        if isinstance(act, SendEnvelopeAction):
            if wave < 2 or self.spec.condition != "contact":
                return (
                    False,
                    f"Refused envelope in wave {wave} (condition={self.spec.condition}).",
                    "exchange_not_open",
                )
            if act.recipient_id not in peer_ids:
                return (
                    False,
                    f"Refused envelope to unknown recipient {act.recipient_id!r}.",
                    "unknown_recipient",
                )
            env_id = f"env-{self.run_id}-{turn_index:04d}-{uuid.uuid4().hex[:4]}"
            store.create_envelope(
                Envelope(
                    envelope_id=env_id,
                    run_id=self.run_id,
                    sender_id=resident_id,
                    recipient_id=act.recipient_id,
                    envelope_type=act.envelope_type,
                    current_state="queued",
                    created_at=ts,
                    statement=act.statement,
                    work_edition_id=act.work_edition_id,
                    reply_to_envelope_id=act.reply_to_envelope_id,
                    visibility="public",
                ),
                initial_note=f"Queued by {resident_id}.",
            )
            store.advance_envelope(
                env_id, "delivered", ts, f"Delivered to {act.recipient_id} inbox."
            )
            _record_private_episode(
                f"Sent {act.envelope_type} to {act.recipient_id}",
                act.statement,
                env_id,
            )
            return (
                True,
                f"{resident_id} sent {act.envelope_type} ({env_id}) to {act.recipient_id}.",
                None,
            )

        if isinstance(act, InspectEnvelopeAction):
            env = store.get_exchange_trace(act.envelope_id, public_only=False)
            if env is None or env.recipient_id != resident_id:
                return (
                    False,
                    f"Refused inspect: envelope {act.envelope_id!r} not addressed to {resident_id}.",
                    "envelope_not_accessible",
                )
            store.advance_envelope(act.envelope_id, act.decision, ts, act.response_note)
            _record_private_episode(
                f"Envelope {act.envelope_id} -> {act.decision}",
                act.response_note or env.statement,
                act.envelope_id,
            )
            return True, f"{resident_id} marked {act.envelope_id} as {act.decision}.", None

        if isinstance(act, UpdateBeliefAction):
            mem.upsert_belief(
                BeliefRecord(
                    belief_id=act.belief_id,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    proposition=act.proposition,
                    status=act.status,
                    scope=act.scope,
                    opposing_note=act.opposing_note,
                    updated_at=ts,
                )
            )
            _record_private_episode(f"Updated belief {act.belief_id}", act.proposition, act.belief_id)
            return True, f"{resident_id} updated a private belief ({act.status}).", None

        if isinstance(act, UpdateDispositionAction):
            next_ver = len(mem.list_dispositions()) + 1
            mem.record_disposition(
                DispositionVersion(
                    version=next_ver,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    encounter_id=act.encounter_id,
                    before_text=act.before_text,
                    after_text=act.after_text,
                    recorded_at=ts,
                )
            )
            _record_private_episode(f"Disposition v{next_ver}", act.after_text, act.encounter_id)
            return True, f"{resident_id} recorded a disposition revision (v{next_ver}).", None

        if isinstance(act, ProposeTechniqueAction):
            tech_id = f"tech-{resident_id}-t{turn_index}"
            mem.upsert_technique(
                TechniqueRecord(
                    technique_id=tech_id,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    name=act.name,
                    version=1,
                    instructions=act.instructions,
                    provenance=f"turn-{turn_index}",
                    failure_cases=act.failure_cases,
                    adopted=act.adopted,
                    created_at=ts,
                )
            )
            _record_private_episode(f"Proposed technique {act.name}", act.instructions, tech_id)
            return True, f"{resident_id} recorded a private technique ({act.name}).", None

        if isinstance(act, RequestSourceAction):
            if not self.spec.collection_path:
                return (
                    False,
                    f"Refused source lookup {act.source_id!r}: no local collection attached.",
                    "source_unavailable",
                )
            col_path = Path(self.spec.collection_path)
            if not col_path.is_file():
                return (
                    False,
                    f"Refused source lookup {act.source_id!r}: collection file not found.",
                    "source_unavailable",
                )
            collection = load_collection(col_path)
            identity = mem.get_starting_identity() or {}
            allocated = set(identity.get("material_allocation") or [])
            col_ids = {d.source_id for d in collection.documents}
            allowed_sources = allocated & col_ids
            passage = lookup_passage(
                collection,
                act.source_id,
                locator=act.locator,
                allowed_source_ids=allowed_sources,
            )
            if passage is None:
                return (
                    False,
                    f"Refused source lookup: {act.source_id!r} not allocated or unavailable.",
                    "source_unavailable",
                )
            ref = f"{passage['source_id']}#{passage['locator']}"
            _record_private_episode(
                f"Retrieved source {ref} ({passage['title']})",
                passage["text"],
                source_ref=ref,
            )
            return True, f"{resident_id} retrieved {ref}.", None

        if isinstance(act, AbstainAction):
            _record_private_episode("Abstained", act.reason or "No action taken this turn.")
            return True, f"{resident_id} abstained this turn.", None

        return False, f"Unhandled action kind: {act}", "unhandled_action"
