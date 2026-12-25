"""Typed action vocabulary allowed on each resident turn."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import BaseModel, Field

from eddy.models import EnvelopeType, MarkDocument, MediumType


class MakeWorkAction(BaseModel):
    kind: Literal["make_work"] = "make_work"
    title: str = Field(min_length=1)
    medium: MediumType
    text_body: str | None = None
    marks: MarkDocument | None = None
    template_id: str | None = None
    public_note: str = ""
    release_public: bool = True


class ReviseWorkAction(BaseModel):
    kind: Literal["revise_work"] = "revise_work"
    parent_edition_id: str
    title: str = Field(min_length=1)
    medium: MediumType
    text_body: str | None = None
    marks: MarkDocument | None = None
    envelope_id: str | None = None
    public_note: str = ""
    release_public: bool = True


class SendEnvelopeAction(BaseModel):
    kind: Literal["send_envelope"] = "send_envelope"
    recipient_id: str
    envelope_type: EnvelopeType
    statement: str = Field(min_length=1)
    work_edition_id: str | None = None
    reply_to_envelope_id: str | None = None


class InspectEnvelopeAction(BaseModel):
    kind: Literal["inspect_envelope"] = "inspect_envelope"
    envelope_id: str
    decision: Literal["inspected", "cited", "declined"] = "inspected"
    response_note: str = ""


class UpdateBeliefAction(BaseModel):
    kind: Literal["update_belief"] = "update_belief"
    belief_id: str
    proposition: str
    status: Literal["provisional", "adopted", "narrowed", "suspended", "rejected"]
    scope: str = ""
    opposing_note: str = ""


class UpdateDispositionAction(BaseModel):
    kind: Literal["update_disposition"] = "update_disposition"
    before_text: str
    after_text: str
    encounter_id: str | None = None


class ProposeTechniqueAction(BaseModel):
    kind: Literal["propose_technique"] = "propose_technique"
    name: str
    instructions: str
    failure_cases: list[str] = Field(default_factory=list)
    adopted: bool = False


class RequestSourceAction(BaseModel):
    kind: Literal["request_source"] = "request_source"
    source_id: str = Field(min_length=1)
    locator: str | None = None
    query_note: str = ""


class AbstainAction(BaseModel):
    kind: Literal["abstain"] = "abstain"
    reason: str = ""


TurnAction = Annotated[
    MakeWorkAction
    | ReviseWorkAction
    | SendEnvelopeAction
    | InspectEnvelopeAction
    | UpdateBeliefAction
    | UpdateDispositionAction
    | ProposeTechniqueAction
    | RequestSourceAction
    | AbstainAction,
    Field(discriminator="kind"),
]


class TurnDecision(BaseModel):
    """Parsed JSON decision returned by a resident turn."""

    action: TurnAction
    private_note: str = ""
