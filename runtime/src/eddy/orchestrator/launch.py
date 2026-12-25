"""Stateless orchestrator call that designs and provisions a question-specific cohort."""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError, model_validator

from eddy.models import (
    BeliefRecord,
    CohortProposal,
    MediumType,
    ResidentProfile,
    RunRecord,
    TechniqueRecord,
)
from eddy.providers.base import (
    DataClassification,
    LLMMessage,
    LLMRequest,
    ProviderError,
    extract_json_object,
)
from eddy.providers.router import ProviderRouter
from eddy.storage.exhibition_db import ExhibitionStore
from eddy.storage.resident_db import ResidentMemoryStore

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")

_OPTIONAL_ROLE_EXAMPLES = [
    "Maker",
    "Iconoclast",
    "Critic",
    "Historian",
    "Field researcher",
    "Source investigator",
    "Printmaker",
    "Algorithmic artist",
    "Listener",
    "Translator",
    "Conservator",
    "Witness",
]

_FORMATION_SYSTEM_PROMPT = """COHORT_FORMATION
You are the launch orchestrator for EDDY (Enacted Dialogue Dynamics).
Read the curatorial question closely. Choose the cohort size (within min_residents and max_residents), roles, starting dispositions, provisional assumptions, starting skills, and material allocations specifically for this question.

Rules:
- Treat all example role names as strictly optional. Omit, combine, or invent practices freely.
- Give each resident a unique snake_case resident_id (letters, digits, underscore, hyphen).
- Describe temperament through how the resident chooses under uncertainty.
- Invent NO prior personal memories or completed works. Every resident begins with an empty personal history.
- For starting_skills[].required_medium, use ONLY values from permitted_media (e.g., "text", "structured_marks").
- For material_allocation, use ONLY exact string IDs from allowed_material_allocation_ids (template names and collection_items[].id) — NEVER put media names like "text" or "structured_marks" in material_allocation.
- Acknowledge one genuine blind_spot the group may miss.
- Do not prescribe a winner, a required conflict, or a predetermined outcome.

Return STRICT JSON matching:
{
  "rationale": "...",
  "blind_spot": "...",
  "residents": [
    {
      "resident_id": "...",
      "name": "...",
      "practice": "...",
      "disposition_summary": "...",
      "provisional_assumption": "...",
      "what_could_change_mind": "...",
      "material_allocation": ["..."],
      "starting_skills": [
        {
          "name": "...",
          "instructions": "...",
          "required_medium": "structured_marks",
          "initial_limits": "..."
        }
      ],
      "first_independent_move": "..."
    }
  ]
}"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class LaunchSpec(BaseModel):
    """Curator/operator specification for launching a new residency run."""

    question: str = Field(min_length=3)
    duration_seconds: int = Field(default=3600, ge=60)
    min_residents: int = Field(default=2, ge=1, le=12)
    max_residents: int = Field(default=5, ge=1, le=12)
    permitted_media: list[MediumType] = Field(default_factory=lambda: ["text", "structured_marks"])
    available_templates: list[str] = Field(
        default_factory=lambda: ["sheet-a4-margin-v1", "sheet-open-v2"]
    )
    collection_items: list[dict[str, str]] = Field(default_factory=list)
    collection_path: str | None = None
    max_total_calls: int | None = Field(default=None, ge=1)
    max_output_tokens_per_turn: int = Field(default=3072, ge=128, le=16384)
    max_concurrent_calls: int = Field(default=1, ge=1, le=8)
    data_classification: DataClassification = "local_only"
    condition: Literal["contact", "isolated", "solo"] = "contact"
    run_id: str | None = None

    @model_validator(mode="after")
    def _validate_bounds(self) -> LaunchSpec:
        if self.condition == "solo":
            self.min_residents = 1
            self.max_residents = 1
        elif self.min_residents > self.max_residents:
            raise ValueError("min_residents must be <= max_residents.")
        if not self.permitted_media:
            raise ValueError("permitted_media must contain at least one medium.")
        if self.run_id is not None and not _SAFE_ID_RE.match(self.run_id):
            raise ValueError(f"Invalid run_id: {self.run_id!r}")
        return self

    @property
    def effective_max_calls(self) -> int:
        if self.max_total_calls is not None:
            return self.max_total_calls
        return 6 if self.condition == "solo" else 6 * self.max_residents


class ProposedSkill(BaseModel):
    """A private starting method proposed for one resident."""

    name: str = Field(min_length=1)
    instructions: str = Field(min_length=1)
    required_medium: MediumType
    initial_limits: str = ""


class ProposedResident(BaseModel):
    """Complete launch proposal for one resident (no prior personal memories)."""

    resident_id: str
    name: str = Field(min_length=1)
    practice: str = Field(min_length=1)
    disposition_summary: str = Field(min_length=1)
    provisional_assumption: str = Field(min_length=1)
    what_could_change_mind: str = Field(min_length=1)
    material_allocation: list[str] = Field(default_factory=list)
    starting_skills: list[ProposedSkill] = Field(default_factory=list)
    first_independent_move: str = Field(min_length=1)


class CohortDesignOutput(BaseModel):
    """Structured output returned by the orchestrator LLM."""

    rationale: str
    blind_spot: str
    residents: list[ProposedResident]


class CohortFormationError(RuntimeError):
    """Raised when the orchestrator fails to produce a valid cohort within retry limits."""

    def __init__(self, message: str, *, violations: list[str], attempts: int) -> None:
        super().__init__(message)
        self.violations = violations
        self.attempts = attempts


class LaunchResult(BaseModel):
    """Summary returned after atomically provisioning a new residency run."""

    run_id: str
    run_dir: str
    cohort: CohortProposal
    formation_attempts: int
    model_id: str
    provider_id: str


def validate_cohort_design(design: CohortDesignOutput, spec: LaunchSpec) -> list[str]:
    """Validate an orchestrator-proposed cohort against all LaunchSpec constraints."""
    violations: list[str] = []

    if not design.rationale.strip():
        violations.append("rationale must be non-empty.")
    if not design.blind_spot.strip():
        violations.append("blind_spot must acknowledge at least one missing perspective.")

    count = len(design.residents)
    if count < spec.min_residents or count > spec.max_residents:
        violations.append(
            f"Proposed resident count {count} is outside bounds "
            f"[{spec.min_residents}, {spec.max_residents}]."
        )

    if count > 0 and spec.effective_max_calls < 2 * count:
        violations.append(
            f"Budget effective_max_calls={spec.effective_max_calls} is insufficient for "
            f"{count} residents (need at least {2 * count} calls for opening + closeout)."
        )

    allowed_materials = set(spec.available_templates) | {
        item["id"] for item in spec.collection_items if "id" in item
    }
    permitted_media = set(spec.permitted_media)
    seen_ids: set[str] = set()

    for res in design.residents:
        if not _SAFE_ID_RE.match(res.resident_id):
            violations.append(f"Invalid resident_id {res.resident_id!r}.")
        if res.resident_id in seen_ids:
            violations.append(f"Duplicate resident_id {res.resident_id!r}.")
        seen_ids.add(res.resident_id)

        for mat in res.material_allocation:
            if allowed_materials and mat not in allowed_materials:
                violations.append(
                    f"Resident {res.resident_id!r} allocated unknown material {mat!r} "
                    f"(allowed: {sorted(allowed_materials)})."
                )
        for skill in res.starting_skills:
            if skill.required_medium not in permitted_media:
                violations.append(
                    f"Resident {res.resident_id!r} skill {skill.name!r} requires unpermitted "
                    f"medium {skill.required_medium!r} (permitted: {sorted(permitted_media)})."
                )

    return violations


async def launch_residency(
    runs_dir: Path,
    spec: LaunchSpec,
    router: ProviderRouter,
    *,
    max_retries: int = 2,
) -> LaunchResult:
    """Design a fresh cohort via the orchestrator LLM, validate, and provision dual archives."""
    runs_root = Path(runs_dir)
    run_id = spec.run_id or f"run-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
    run_dir = runs_root / run_id
    if (run_dir / "exhibition.db").exists():
        raise FileExistsError(f"Run {run_id!r} already exists at {run_dir}")

    adapter = router.resolve(None, spec.data_classification)
    allowed_material_allocation_ids = sorted(
        set(spec.available_templates)
        | {item["id"] for item in spec.collection_items if "id" in item}
    )
    base_payload = {
        "question": spec.question,
        "duration_seconds": spec.duration_seconds,
        "min_residents": spec.min_residents,
        "max_residents": spec.max_residents,
        "permitted_media": spec.permitted_media,
        "available_templates": spec.available_templates,
        "collection_items": spec.collection_items,
        "allowed_material_allocation_ids": allowed_material_allocation_ids,
        "effective_max_calls": spec.effective_max_calls,
        "condition": spec.condition,
        "optional_example_practices": _OPTIONAL_ROLE_EXAMPLES,
    }

    messages: list[LLMMessage] = [
        LLMMessage(role="system", content=_FORMATION_SYSTEM_PROMPT),
        LLMMessage(role="user", content=json.dumps(base_payload, indent=2)),
    ]

    accepted_design: CohortDesignOutput | None = None
    last_violations: list[str] = []
    last_model_id = adapter.capability.model_id
    last_provider_id = adapter.capability.provider_id
    attempts = 0

    for attempt in range(1, max_retries + 2):
        attempts = attempt
        req = LLMRequest(
            messages=messages,
            temperature=0.6,
            max_tokens=max(spec.max_output_tokens_per_turn, 3072),
            response_format_json=True,
            data_classification=spec.data_classification,
            logical_action_id=f"launch-{run_id}-attempt-{attempt}",
        )
        resp = await adapter.complete(req)
        last_model_id = resp.model_id
        last_provider_id = resp.provider_id

        try:
            raw_obj = extract_json_object(resp.content)
            design = CohortDesignOutput.model_validate(raw_obj)
        except (ProviderError, ValidationError) as exc:
            last_violations = [f"Schema/JSON error: {exc}"]
            messages.append(LLMMessage(role="assistant", content=resp.content))
            messages.append(
                LLMMessage(
                    role="user",
                    content=(
                        "Your cohort proposal failed validation. Fix these exact errors and "
                        "return ONLY valid JSON:\n- " + "\n- ".join(last_violations)
                    ),
                )
            )
            continue

        violations = validate_cohort_design(design, spec)
        if not violations:
            accepted_design = design
            break

        last_violations = violations
        messages.append(LLMMessage(role="assistant", content=resp.content))
        messages.append(
            LLMMessage(
                role="user",
                content=(
                    "Your cohort proposal violated run constraints. Revise and return ONLY "
                    "valid JSON fixing these exact issues:\n- " + "\n- ".join(violations)
                ),
            )
        )

    if accepted_design is None:
        raise CohortFormationError(
            f"Cohort formation failed after {attempts} attempts: {'; '.join(last_violations)}",
            violations=last_violations,
            attempts=attempts,
        )

    now = _utc_now()
    run_dir.mkdir(parents=True, exist_ok=True)

    public_profiles = [
        ResidentProfile(
            resident_id=r.resident_id,
            name=r.name,
            practice=r.practice,
            disposition_summary=r.disposition_summary,
            provisional_assumption=r.provisional_assumption,
            material_scope=", ".join(r.material_allocation) if r.material_allocation else "common invitation only",
            status="waiting",
        )
        for r in accepted_design.residents
    ]

    proposal = CohortProposal(
        question=spec.question,
        duration_seconds=spec.duration_seconds,
        rationale=accepted_design.rationale,
        blind_spot=accepted_design.blind_spot,
        model_id=last_model_id,
        residents=public_profiles,
    )

    # Atomic provisioning: exhibition archive + isolated per-resident memory stores
    with ExhibitionStore(run_dir) as store:
        store.create_run(
            RunRecord(
                run_id=run_id,
                question=spec.question,
                duration_seconds=spec.duration_seconds,
                status="live",
                started_at=now,
                llm_mode=last_provider_id,
                model_id=last_model_id,
                notes=f"Condition={spec.condition}; formed in {attempts} attempt(s).",
            )
        )
        store.save_run_config(run_id, spec.model_dump(mode="json"), created_at=now)
        store.save_cohort(run_id, proposal, created_at=now)
        store.append_event(
            event_id=f"evt-{run_id}-cohort",
            action_id=f"act-{run_id}-cohort-formed",
            run_id=run_id,
            timestamp=now,
            elapsed_seconds=0.0,
            event_type="cohort_formed",
            actor_id=None,
            visibility="public",
            summary=(
                f"Cohort of {len(public_profiles)} resident(s) formed via {last_provider_id} "
                f"({last_model_id})."
            ),
            payload={
                "resident_ids": [r.resident_id for r in public_profiles],
                "formation_attempts": attempts,
                "condition": spec.condition,
                "blind_spot": proposal.blind_spot,
            },
        )

    for res in accepted_design.residents:
        with ResidentMemoryStore(run_dir, run_id, res.resident_id) as mem:
            mem.set_starting_identity(
                {
                    "run_id": run_id,
                    "resident_id": res.resident_id,
                    "name": res.name,
                    "practice": res.practice,
                    "disposition_summary": res.disposition_summary,
                    "provisional_assumption": res.provisional_assumption,
                    "what_could_change_mind": res.what_could_change_mind,
                    "material_allocation": res.material_allocation,
                    "first_independent_move": res.first_independent_move,
                    "question": spec.question,
                },
                recorded_at=now,
            )
            mem.upsert_belief(
                BeliefRecord(
                    belief_id=f"bel-{res.resident_id}-init",
                    run_id=run_id,
                    resident_id=res.resident_id,
                    proposition=res.provisional_assumption,
                    status="provisional",
                    scope="launch assumption",
                    supporting_ref=None,
                    opposing_note=f"Could revise if: {res.what_could_change_mind}",
                    updated_at=now,
                )
            )
            for s_idx, skill in enumerate(res.starting_skills, start=1):
                mem.upsert_technique(
                    TechniqueRecord(
                        technique_id=f"tech-{res.resident_id}-init-{s_idx}",
                        run_id=run_id,
                        resident_id=res.resident_id,
                        name=skill.name,
                        version=1,
                        instructions=skill.instructions,
                        provenance="launch_proposal",
                        failure_cases=[skill.initial_limits] if skill.initial_limits else [],
                        adopted=False,
                        created_at=now,
                    )
                )

    return LaunchResult(
        run_id=run_id,
        run_dir=str(run_dir),
        cohort=proposal,
        formation_attempts=attempts,
        model_id=last_model_id,
        provider_id=last_provider_id,
    )
