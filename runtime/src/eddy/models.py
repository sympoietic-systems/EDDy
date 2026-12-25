"""Strict domain models for EDDY dual-archive storage, marks, and projections."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

RunStatus = Literal["pending", "live", "delayed", "replay", "closed"]
Visibility = Literal["public", "operator"]
MediumType = Literal["text", "structured_marks", "p5_source"]
EnvelopeType = Literal["request", "offer", "challenge", "teach", "reply", "correction"]
EnvelopeState = Literal[
    "queued",
    "delivered",
    "selected_for_context",
    "inspected",
    "cited",
    "transformed",
    "declined",
    "expired",
    "failed",
]
DerivationChannel = Literal[
    "direct_marks",
    "rendered_image",
    "historian_account",
    "shared_template",
    "independent",
]
MarkOpKind = Literal[
    "field_lines",
    "stroke",
    "band_remove",
    "detour",
    "cut",
    "gap",
    "overlay",
    "annotation",
]
ComparisonClassification = Literal[
    "recorded_inheritance",
    "claimed_unverified",
    "shared_template_convergence",
    "independent",
]
AudioCueKind = Literal["friction_stroke", "interruption_gap", "detour_arc"]
CommissionStatus = Literal["queued", "running", "returned", "admitted", "rejected", "failed"]


class OperationDerivation(BaseModel):
    """Declared provenance link for a single mark operation."""

    parent_work_id: str | None = None
    parent_edition_id: str | None = None
    parent_op_id: str | None = None
    envelope_id: str | None = None
    channel: DerivationChannel = "independent"
    note: str = ""


class MarkOperation(BaseModel):
    """Deterministic operation on a structured monochrome sheet."""

    op_id: str
    kind: MarkOpKind
    params: dict[str, Any] = Field(default_factory=dict)
    derived_from: OperationDerivation | None = None


class MarkDocument(BaseModel):
    """Complete structured-marks work specification."""

    width: int = 800
    height: int = 500
    template_id: str | None = None
    margin_band: tuple[float, float] | None = None
    operations: list[MarkOperation] = Field(default_factory=list)


class ResidentProfile(BaseModel):
    """Public starting portrait for one resident within a single residency."""

    resident_id: str
    name: str
    practice: str
    disposition_summary: str
    provisional_assumption: str
    material_scope: str
    status: str = "resting"


class CohortProposal(BaseModel):
    """Immutable launch rationale saved when a residency begins."""

    question: str
    duration_seconds: int
    rationale: str
    blind_spot: str
    model_id: str
    residents: list[ResidentProfile] = Field(default_factory=list)


class RunRecord(BaseModel):
    """Top-level metadata for a residency run."""

    run_id: str
    question: str
    duration_seconds: int
    status: RunStatus
    started_at: str
    ended_at: str | None = None
    terminal_reason: str | None = None
    llm_mode: str = "mock"
    model_id: str = "fixture"
    notes: str = ""


class Work(BaseModel):
    """Logical work identity spanning one or more editions."""

    work_id: str
    run_id: str
    resident_id: str
    title: str
    medium: MediumType
    created_at: str
    released_public: bool = True


class P5RenderReport(BaseModel):
    """Technical report produced by the isolated p5.js creative coding sandbox."""

    ok: bool
    sandbox_kind: str = "node-permission-p5-lite"
    render_id: str
    source_hash: str
    width: int = 800
    height: int = 500
    seed: int = 42
    artifact_filename: str | None = None
    metrics: dict[str, Any] = Field(default_factory=dict)
    stdout: str = ""
    stderr: str = ""
    error: str | None = None
    duration_ms: float = 0.0


class WorkEdition(BaseModel):
    """Immutable versioned edition of a work."""

    edition_id: str
    work_id: str
    run_id: str
    resident_id: str
    title: str
    medium: MediumType
    version: int
    created_at: str
    released_public: bool = True
    text_body: str | None = None
    marks: MarkDocument | None = None
    parent_edition_ids: list[str] = Field(default_factory=list)
    template_id: str | None = None
    public_note: str = ""
    content_hash: str = ""
    artifact_filename: str | None = None
    render_report: P5RenderReport | None = None


class CommissionRecord(BaseModel):
    """Record of a resident-initiated temporary specialist commission."""

    commission_id: str
    run_id: str
    parent_resident_id: str
    specialty: str
    brief: str
    attached_edition_ids: list[str] = Field(default_factory=list)
    desired_medium: MediumType = "structured_marks"
    status: CommissionStatus = "queued"
    created_at: str
    completed_at: str | None = None
    returned_summary: str = ""
    returned_edition_id: str | None = None
    returned_source_code: str | None = None
    returned_marks: MarkDocument | None = None
    returned_text: str | None = None
    returned_technique: dict[str, Any] | None = None
    validation_limits: str = ""
    decision_note: str = ""
    provider_id: str = ""
    model_id: str = ""


class EnvelopeTransition(BaseModel):
    """One recorded state transition for an addressed exchange envelope."""

    state: EnvelopeState
    timestamp: str
    note: str = ""


class Envelope(BaseModel):
    """Addressed exchange packet between two residents."""

    envelope_id: str
    run_id: str
    sender_id: str
    recipient_id: str
    envelope_type: EnvelopeType
    current_state: EnvelopeState
    created_at: str
    expires_at: str | None = None
    statement: str
    work_edition_id: str | None = None
    reply_to_envelope_id: str | None = None
    relay_permitted: bool = False
    visibility: Visibility = "public"
    technique_payload: dict[str, Any] | None = None
    transitions: list[EnvelopeTransition] = Field(default_factory=list)


class ArchiveEvent(BaseModel):
    """Append-only chronological event in the exhibition archive."""

    seq: int
    event_id: str
    action_id: str
    run_id: str
    timestamp: str
    elapsed_seconds: float
    event_type: str
    actor_id: str | None = None
    visibility: Visibility = "public"
    summary: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ExclusionNote(BaseModel):
    """Exhibition-level note documenting an omitted work or perspective."""

    exclusion_id: str
    run_id: str
    source_edition_id: str | None = None
    omitted_work_id: str | None = None
    omitted_edition_id: str | None = None
    actor_id: str | None = None
    timestamp: str
    reason: str
    visibility: Visibility = "public"


class AudioCue(BaseModel):
    """Normalized tactile listening cue derived from a work's recorded operations."""

    cue_id: str
    op_id: str
    kind: AudioCueKind
    start_t: float
    end_t: float
    x_start: float | None = None
    x_end: float | None = None
    transfer_confirmed: bool = False
    source_edition_id: str | None = None
    envelope_id: str | None = None
    label: str = ""


class VoidBandMatch(BaseModel):
    """Geometric comparison of a void/gap interval between two editions."""

    left_band: tuple[float, float]
    right_band: tuple[float, float]
    left_width: float
    right_width: float
    exact_position_match: bool
    width_match: bool


class ComparisonResult(BaseModel):
    """Causal + geometric comparison between two work editions."""

    left_edition_id: str
    right_edition_id: str
    left_title: str
    right_title: str
    classification: ComparisonClassification
    explanation: str
    shared_template_id: str | None = None
    band_position_match: bool = False
    band_width_match: bool = False
    matched_bands: list[VoidBandMatch] = Field(default_factory=list)
    verified_envelope_ids: list[str] = Field(default_factory=list)
    unverified_claims: list[dict[str, Any]] = Field(default_factory=list)
    audio_cues: list[AudioCue] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Private resident memory models (never exposed through public endpoints)
# ---------------------------------------------------------------------------


class EpisodeRecord(BaseModel):
    """A single private experience in one resident's isolated store."""

    episode_id: str
    run_id: str
    resident_id: str
    created_at: str
    title: str
    content: str
    tags: list[str] = Field(default_factory=list)
    source_ref: str | None = None
    excluded: bool = False


class BeliefRecord(BaseModel):
    """A scoped proposition held privately by one resident."""

    belief_id: str
    run_id: str
    resident_id: str
    proposition: str
    status: Literal["provisional", "adopted", "narrowed", "suspended", "rejected"]
    scope: str = ""
    supporting_ref: str | None = None
    opposing_note: str = ""
    updated_at: str


class DispositionVersion(BaseModel):
    """Versioned shift in a resident's current practice/disposition."""

    version: int
    run_id: str
    resident_id: str
    encounter_id: str | None = None
    before_text: str
    after_text: str
    recorded_at: str


class TechniqueRecord(BaseModel):
    """A private procedural technique belonging exclusively to one resident."""

    technique_id: str
    run_id: str
    resident_id: str
    name: str
    version: int = 1
    instructions: str
    provenance: str = "self"
    failure_cases: list[str] = Field(default_factory=list)
    adopted: bool = False
    created_at: str


class ExclusionTombstone(BaseModel):
    """Content-free record proving a forgotten episode stays excluded."""

    episode_id: str
    run_id: str
    resident_id: str
    excluded_at: str
    reason: str
