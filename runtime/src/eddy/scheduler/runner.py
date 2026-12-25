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
from eddy.providers.base import (
    LLMMessage,
    LLMRequest,
    ProviderError,
    ProviderPolicyError,
    extract_json_object,
)
from eddy.providers.router import ProviderRouter
from eddy.scheduler.actions import (
    AbstainAction,
    AdmitCommissionAction,
    AdoptTechniqueAction,
    CommissionSpecialistAction,
    InspectEnvelopeAction,
    MakeWorkAction,
    ProposeTechniqueAction,
    RecallMemoryAction,
    RequestSourceAction,
    ReviseWorkAction,
    SendEnvelopeAction,
    TurnDecision,
    UpdateBeliefAction,
    UpdateDispositionAction,
)
from eddy.scheduler.context import assemble_turn_context
from eddy.specialists.runner import run_specialist_commission
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore
from eddy.studio.sandbox import render_p5_sketch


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
        max_tokens_override: int | None = None,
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
                max_tokens_override=max_tokens_override,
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
        max_tokens_override: int | None = None,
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
            messages = list(ctx.messages)
            error_msg: str | None = None
            decision: TurnDecision | None = None
            provider_id = adapter.capability.provider_id
            model_id = adapter.capability.model_id
            latency_ms = 0.0
            completion_tokens = 0
            finish_reason = ""
            repair_attempts = 0
            max_repairs = 1
            turn_max_tokens = max_tokens_override or self.spec.max_output_tokens_per_turn

            for attempt in range(max_repairs + 1):
                req_action_id = (
                    action_id if attempt == 0 else f"{action_id}-repair-{attempt}"
                )
                req = LLMRequest(
                    messages=messages,
                    temperature=0.7 if attempt == 0 else 0.2,
                    max_tokens=turn_max_tokens,
                    response_format_json=True,
                    data_classification=self.spec.data_classification,
                    logical_action_id=req_action_id,
                )
                raw_content = ""
                try:
                    resp = await adapter.complete(req)
                    raw_content = resp.content
                    provider_id = resp.provider_id
                    model_id = resp.model_id
                    latency_ms += resp.latency_ms
                    completion_tokens += resp.completion_tokens
                    finish_reason = resp.finish_reason
                    raw_obj = extract_json_object(resp.content)
                    decision = TurnDecision.model_validate(raw_obj)
                    error_msg = None
                    break
                except ProviderPolicyError:
                    raise
                except (ProviderError, ValidationError, json.JSONDecodeError) as exc:
                    error_msg = str(exc)
                    if attempt < max_repairs:
                        repair_attempts += 1
                        if raw_content:
                            messages.append(LLMMessage(role="assistant", content=raw_content))
                        messages.append(
                            LLMMessage(
                                role="user",
                                content=(
                                    "Your previous response could not be parsed as a valid "
                                    f"TurnDecision JSON object ({error_msg}). Return ONLY a "
                                    "single valid JSON object matching the required schema."
                                ),
                            )
                        )

            accepted = False
            action_kind = "invalid"
            summary = ""

            ts = _utc_now()
            elapsed = self._wall_elapsed_seconds(started_at)

            with ExhibitionStore(self.run_dir) as store, ResidentMemoryStore(
                self.run_dir, self.run_id, resident_id
            ) as mem:
                extra_payload: dict[str, object] = {}
                consolidated_summary_id: str | None = None
                if decision is not None:
                    action_kind = decision.action.kind
                    accepted, summary, error_msg, extra_payload = await self._apply_action(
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
                    if accepted:
                        consolidated = mem.consolidate_episodes(
                            f"sum-{resident_id}-t{turn_index:04d}",
                            max_episodes=4,
                        )
                        if consolidated is not None:
                            consolidated_summary_id = consolidated["summary_id"]
                else:
                    summary = f"{resident_id} turn {turn_index} failed: {error_msg}"

                # Store turn outcome event publicly (never includes private_note!)
                store.update_resident_status(resident_id, "resting")
                public_payload: dict[str, object] = {
                    "turn_index": turn_index,
                    "wave": wave,
                    "action_kind": action_kind,
                    "accepted": accepted,
                    "provider_id": provider_id,
                    "model_id": model_id,
                    **extra_payload,
                }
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
                    payload=public_payload,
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
                        "latency_ms": round(latency_ms, 2),
                        "completion_tokens": completion_tokens,
                        "finish_reason": finish_reason,
                        "repair_attempts": repair_attempts,
                        "consolidated_summary_id": consolidated_summary_id,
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

    async def _apply_action(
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
    ) -> tuple[bool, str, str | None, dict[str, object]]:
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
                return False, f"Refused unpermitted medium {act.medium!r}.", "unpermitted_medium", {}
            work_id = f"work-{resident_id}-t{turn_index}"
            ed_id = f"ed-{resident_id}-t{turn_index}-v1"
            render_report = None
            artifact_filename = None
            if act.medium == "p5_source":
                if not act.p5_source:
                    return False, "Refused p5_source work: missing p5_source code.", "missing_source", {}
                render_report = render_p5_sketch(
                    act.p5_source,
                    out_dir=self.run_dir / "artifacts",
                    render_id=ed_id,
                    seed=act.seed,
                )
                if not render_report.ok:
                    return (
                        False,
                        f"p5.js render failed for {act.title}: {render_report.error}",
                        "render_failed",
                        {},
                    )
                artifact_filename = render_report.artifact_filename
            content_hash = (
                render_report.source_hash
                if render_report is not None
                else (canonical_marks_hash(act.marks) if act.marks is not None else "")
            )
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
                    text_body=act.p5_source if act.medium == "p5_source" else act.text_body,
                    marks=act.marks,
                    template_id=tpl,
                    public_note=act.public_note,
                    content_hash=content_hash,
                )
            )
            if render_report is not None:
                store.save_edition_artifact(ed_id, artifact_filename, render_report)
            _record_private_episode(f"Made {act.title}", f"Created edition {ed_id}.", ed_id)
            return (
                True,
                f"{resident_id} released {act.title} ({ed_id}).",
                None,
                {"work_id": work_id, "edition_id": ed_id},
            )

        if isinstance(act, ReviseWorkAction):
            if act.medium not in self.spec.permitted_media:
                return False, f"Refused unpermitted medium {act.medium!r}.", "unpermitted_medium", {}
            parent = store.get_work_edition(act.parent_edition_id, public_only=False)
            if parent is None:
                return (
                    False,
                    f"Refused revision: parent edition {act.parent_edition_id!r} not found.",
                    "missing_parent",
                    {},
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
                    {},
                )
            ed_id = f"ed-{resident_id}-t{turn_index}-v{parent.version + 1}"
            render_report = None
            artifact_filename = None
            if act.medium == "p5_source":
                if not act.p5_source:
                    return False, "Refused p5_source revision: missing p5_source code.", "missing_source", {}
                render_report = render_p5_sketch(
                    act.p5_source,
                    out_dir=self.run_dir / "artifacts",
                    render_id=ed_id,
                    seed=act.seed,
                )
                if not render_report.ok:
                    return (
                        False,
                        f"p5.js render failed for {act.title}: {render_report.error}",
                        "render_failed",
                        {},
                    )
                artifact_filename = render_report.artifact_filename
            content_hash = (
                render_report.source_hash
                if render_report is not None
                else (canonical_marks_hash(act.marks) if act.marks is not None else "")
            )
            tpl = act.marks.template_id if act.marks else None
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
                    text_body=act.p5_source if act.medium == "p5_source" else act.text_body,
                    marks=act.marks,
                    parent_edition_ids=[parent.edition_id],
                    template_id=tpl,
                    public_note=act.public_note,
                    content_hash=content_hash,
                )
            )
            if render_report is not None:
                store.save_edition_artifact(ed_id, artifact_filename, render_report)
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
            return (
                True,
                f"{resident_id} released revision {act.title} ({ed_id}).",
                None,
                {"work_id": parent.work_id, "edition_id": ed_id},
            )

        if isinstance(act, SendEnvelopeAction):
            if wave < 2 or self.spec.condition != "contact":
                return (
                    False,
                    f"Refused envelope in wave {wave} (condition={self.spec.condition}).",
                    "exchange_not_open",
                    {},
                )
            if act.recipient_id not in peer_ids:
                return (
                    False,
                    f"Refused envelope to unknown recipient {act.recipient_id!r}.",
                    "unknown_recipient",
                    {},
                )
            technique_payload: dict[str, object] | None = None
            if act.technique_id is not None:
                if act.envelope_type != "teach":
                    return (
                        False,
                        "Refused envelope: technique_id may only be attached to teach envelopes.",
                        "technique_requires_teach",
                        {},
                    )
                tech = mem.get_technique(act.technique_id)
                if tech is None:
                    return (
                        False,
                        f"Refused envelope: technique {act.technique_id!r} not found in private memory.",
                        "technique_not_found",
                        {},
                    )
                technique_payload = {
                    "source_technique_id": tech.technique_id,
                    "name": tech.name,
                    "version": tech.version,
                    "instructions": tech.instructions,
                    "failure_cases": list(tech.failure_cases),
                }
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
                    technique_payload=technique_payload,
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
                {"envelope_id": env_id, "recipient_id": act.recipient_id},
            )

        if isinstance(act, InspectEnvelopeAction):
            env = store.get_exchange_trace(act.envelope_id, public_only=False)
            if env is None or env.recipient_id != resident_id:
                return (
                    False,
                    f"Refused inspect: envelope {act.envelope_id!r} not addressed to {resident_id}.",
                    "envelope_not_accessible",
                    {},
                )
            store.advance_envelope(act.envelope_id, act.decision, ts, act.response_note)
            if (
                act.decision in ("inspected", "cited")
                and env.envelope_type == "teach"
                and env.technique_payload
            ):
                tp = env.technique_payload
                mem.upsert_technique(
                    TechniqueRecord(
                        technique_id=f"tech-{resident_id}-from-{env.envelope_id}",
                        run_id=self.run_id,
                        resident_id=resident_id,
                        name=str(tp.get("name") or "received_technique"),
                        version=1,
                        instructions=str(tp.get("instructions") or ""),
                        provenance=f"teach:{env.envelope_id}:from:{env.sender_id}",
                        failure_cases=list(tp.get("failure_cases") or []),
                        adopted=False,
                        created_at=ts,
                    )
                )
            _record_private_episode(
                f"Envelope {act.envelope_id} -> {act.decision}",
                act.response_note or env.statement,
                act.envelope_id,
            )
            return (
                True,
                f"{resident_id} marked {act.envelope_id} as {act.decision}.",
                None,
                {"envelope_id": act.envelope_id, "decision": act.decision},
            )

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
            return True, f"{resident_id} updated a private belief ({act.status}).", None, {}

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
            return True, f"{resident_id} recorded a disposition revision (v{next_ver}).", None, {}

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
            return True, f"{resident_id} recorded a private technique ({act.name}).", None, {}

        if isinstance(act, RecallMemoryAction):
            hits = mem.search_episodes(act.query, limit=act.limit)
            hit_summary = (
                f"Found {len(hits)} matching episode(s): "
                + ", ".join(f"{h.episode_id} ({h.title})" for h in hits)
                if hits
                else "Found 0 matching episodes."
            )
            _record_private_episode(f"Recalled memory: {act.query}", hit_summary)
            return (
                True,
                f"{resident_id} searched private memory ({len(hits)} hit(s)).",
                None,
                {"recall_hits": len(hits)},
            )

        if isinstance(act, AdoptTechniqueAction):
            tech = mem.get_technique(act.technique_id)
            if tech is None:
                return (
                    False,
                    f"Refused adoption: technique {act.technique_id!r} not found.",
                    "technique_not_found",
                    {},
                )
            ed = store.get_work_edition(act.evidence_edition_id, public_only=False)
            if ed is None or ed.resident_id != resident_id:
                return (
                    False,
                    f"Refused adoption: edition {act.evidence_edition_id!r} not owned by {resident_id}.",
                    "evidence_edition_not_owned",
                    {},
                )
            updated_cases = list(tech.failure_cases)
            if act.updated_limits.strip():
                updated_cases.append(act.updated_limits.strip())
            updated = tech.model_copy(
                update={
                    "adopted": True,
                    "version": tech.version + 1,
                    "failure_cases": updated_cases,
                }
            )
            mem.upsert_technique(updated)
            _record_private_episode(
                f"Adopted technique {updated.name} (v{updated.version})",
                f"Validated on own edition {ed.edition_id}.",
                source_ref=ed.edition_id,
            )
            return (
                True,
                f"{resident_id} adopted a private technique (v{updated.version}) after trial on {ed.edition_id}.",
                None,
                {"evidence_edition_id": ed.edition_id},
            )

        if isinstance(act, RequestSourceAction):
            if not self.spec.collection_path:
                return (
                    False,
                    f"Refused source lookup {act.source_id!r}: no local collection attached.",
                    "source_unavailable",
                    {},
                )
            col_path = Path(self.spec.collection_path)
            if not col_path.is_file():
                return (
                    False,
                    f"Refused source lookup {act.source_id!r}: collection file not found.",
                    "source_unavailable",
                    {},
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
                    {},
                )
            ref = f"{passage['source_id']}#{passage['locator']}"
            _record_private_episode(
                f"Retrieved source {ref} ({passage['title']})",
                passage["text"],
                source_ref=ref,
            )
            return True, f"{resident_id} retrieved {ref}.", None, {}

        if isinstance(act, CommissionSpecialistAction):
            if act.desired_medium not in self.spec.permitted_media:
                return (
                    False,
                    f"Refused commission: unpermitted medium {act.desired_medium!r}.",
                    "unpermitted_medium",
                    {},
                )
            existing = store.list_commissions(self.run_id)
            open_mine = [
                c
                for c in existing
                if c.parent_resident_id == resident_id and c.status in ("queued", "running")
            ]
            open_all = [c for c in existing if c.status in ("queued", "running")]
            if len(open_mine) >= 1 or len(open_all) >= 3:
                return (
                    False,
                    "Refused commission: open commission limit reached.",
                    "commission_limit",
                    {},
                )
            # Only editions owned by or delivered to parent may be attached
            delivered_ids = {env.work_edition_id for env in inbox if env.work_edition_id}
            all_del = store.list_envelopes_for_recipient(
                resident_id,
                states=("delivered", "selected_for_context", "inspected", "cited", "transformed"),
            )
            delivered_ids |= {e.work_edition_id for e in all_del if e.work_edition_id}
            attached_editions: list[WorkEdition] = []
            for eid in act.attached_edition_ids:
                ed = store.get_work_edition(eid, public_only=False)
                if ed is None or (ed.resident_id != resident_id and ed.edition_id not in delivered_ids):
                    return (
                        False,
                        f"Refused commission: edition {eid!r} not accessible to {resident_id}.",
                        "edition_not_accessible",
                        {},
                    )
                attached_editions.append(ed)

            commission_id = f"com-{self.run_id}-{turn_index:04d}-{uuid.uuid4().hex[:4]}"
            rec = await run_specialist_commission(
                commission_id=commission_id,
                run_id=self.run_id,
                parent_resident_id=resident_id,
                specialty=act.specialty,
                brief=act.brief,
                desired_medium=act.desired_medium,
                permitted_media=self.spec.permitted_media,
                attached_editions=attached_editions,
                router=self.router,
                data_classification=self.spec.data_classification,
                max_output_tokens=max(self.spec.max_output_tokens_per_turn, 1200),
            )
            store.save_commission(rec)
            _record_private_episode(
                f"Commission {commission_id} returned ({rec.status})",
                rec.returned_summary or rec.validation_limits,
                source_ref=commission_id,
            )
            return (
                rec.status == "returned",
                f"{resident_id} commissioned {act.specialty} ({commission_id} -> {rec.status}).",
                None if rec.status == "returned" else "commission_failed",
                {"commission_id": commission_id, "status": rec.status},
            )

        if isinstance(act, AdmitCommissionAction):
            rec = store.get_commission(act.commission_id)
            if rec is None or rec.parent_resident_id != resident_id:
                return (
                    False,
                    f"Refused admission: commission {act.commission_id!r} not owned by {resident_id}.",
                    "commission_not_accessible",
                    {},
                )
            if rec.status != "returned":
                return (
                    False,
                    f"Refused admission: commission {act.commission_id!r} is in status {rec.status!r}.",
                    "commission_invalid_state",
                    {},
                )
            rec.status = act.decision
            rec.decision_note = act.public_note
            if act.decision == "rejected":
                store.save_commission(rec)
                _record_private_episode(
                    f"Rejected commission {rec.commission_id}",
                    act.public_note or "Declined specialist proposal.",
                    source_ref=rec.commission_id,
                )
                return (
                    True,
                    f"{resident_id} rejected commission {rec.commission_id}.",
                    None,
                    {"commission_id": rec.commission_id, "decision": act.decision},
                )

            # Admitted: credit parent + specialist on a newly created public WorkEdition
            work_id = f"work-{resident_id}-com-{turn_index}"
            ed_id = f"ed-{resident_id}-com-{turn_index}-v1"
            render_report = None
            artifact_filename = None
            if rec.desired_medium == "p5_source" and rec.returned_source_code:
                render_report = render_p5_sketch(
                    rec.returned_source_code,
                    out_dir=self.run_dir / "artifacts",
                    render_id=ed_id,
                )
                if render_report.ok:
                    artifact_filename = render_report.artifact_filename
            content_hash = (
                render_report.source_hash
                if render_report is not None
                else (canonical_marks_hash(rec.returned_marks) if rec.returned_marks else "")
            )
            title = act.public_title or f"Commissioned Study ({rec.specialty})"
            note = (
                f"{act.public_note} " if act.public_note else ""
            ) + f"[Commission {rec.commission_id} by {rec.specialty} specialist, admitted by {resident_id}.]"
            store.save_work_edition(
                WorkEdition(
                    edition_id=ed_id,
                    work_id=work_id,
                    run_id=self.run_id,
                    resident_id=resident_id,
                    title=title,
                    medium=rec.desired_medium,
                    version=1,
                    created_at=ts,
                    released_public=True,
                    text_body=rec.returned_source_code if rec.desired_medium == "p5_source" else rec.returned_text,
                    marks=rec.returned_marks,
                    parent_edition_ids=rec.attached_edition_ids,
                    template_id=rec.returned_marks.template_id if rec.returned_marks else None,
                    public_note=note.strip(),
                    content_hash=content_hash,
                )
            )
            if render_report is not None:
                store.save_edition_artifact(ed_id, artifact_filename, render_report)
            rec.returned_edition_id = ed_id
            store.save_commission(rec)

            if act.adopt_technique and rec.returned_technique:
                tech = rec.returned_technique
                mem.upsert_technique(
                    TechniqueRecord(
                        technique_id=f"tech-{resident_id}-com-{turn_index}",
                        run_id=self.run_id,
                        resident_id=resident_id,
                        name=str(tech.get("name") or f"{rec.specialty}_candidate"),
                        version=1,
                        instructions=str(tech.get("instructions") or ""),
                        provenance=f"commission:{rec.commission_id}",
                        failure_cases=list(tech.get("failure_cases") or []),
                        adopted=False,  # Starts as un-adopted candidate until tested on new material
                        created_at=ts,
                    )
                )
            _record_private_episode(
                f"Admitted commission {rec.commission_id} as {ed_id}",
                note.strip(),
                source_ref=ed_id,
            )
            return (
                True,
                f"{resident_id} admitted commission {rec.commission_id} as {ed_id}.",
                None,
                {
                    "commission_id": rec.commission_id,
                    "decision": act.decision,
                    "edition_id": ed_id,
                },
            )

        if isinstance(act, AbstainAction):
            _record_private_episode("Abstained", act.reason or "No action taken this turn.")
            return True, f"{resident_id} abstained this turn.", None, {}

        return False, f"Unhandled action kind: {act}", "unhandled_action", {}
