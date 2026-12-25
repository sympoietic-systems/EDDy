"""Fresh-context, single-level temporary specialist commission runner.

Invariants:
- Receives ONLY the explicit brief, specialty, desired_medium, permitted_media,
  and public fields of explicitly attached work editions.
- Never receives parent private memory, sibling histories, or the exhibition archive.
- Cannot delegate further (single level only) and cannot mutate exhibition works directly.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from eddy.models import CommissionRecord, MarkDocument, MediumType, WorkEdition
from eddy.providers.base import (
    DataClassification,
    LLMMessage,
    LLMRequest,
    ProviderError,
    extract_json_object,
)
from eddy.providers.router import ProviderRouter

_SPECIALIST_SYSTEM_PROMPT = """SPECIALIST_COMMISSION
You are a temporary single-level specialist commissioned by one resident in EDDY.
You have NO access to the commissioner's private memory, other residents, or the exhibition archive.
You may NOT delegate further or modify any work directly. Return an attributed proposal only.

Return STRICT JSON matching:
{
  "summary": "...",
  "proposed_medium": "structured_marks" | "text" | "p5_source",
  "text_body": null | "...",
  "marks": null | { ... },
  "p5_source": null | "function setup() { ... }",
  "proposed_technique": null | { "name": "...", "instructions": "...", "failure_cases": ["..."] },
  "validation_limits": "...",
  "failed_attempts": [],
  "open_questions": []
}"""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class SpecialistReturn(BaseModel):
    """Structured return packet handed back to the commissioning resident."""

    summary: str = Field(min_length=1)
    proposed_medium: MediumType = "text"
    text_body: str | None = None
    marks: MarkDocument | None = None
    p5_source: str | None = None
    proposed_technique: dict[str, Any] | None = None
    validation_limits: str = ""
    failed_attempts: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


async def run_specialist_commission(
    *,
    commission_id: str,
    run_id: str,
    parent_resident_id: str,
    specialty: str,
    brief: str,
    desired_medium: MediumType,
    permitted_media: list[MediumType],
    attached_editions: list[WorkEdition],
    router: ProviderRouter,
    data_classification: DataClassification = "local_only",
    max_output_tokens: int = 1200,
) -> CommissionRecord:
    """Execute one isolated, single-level specialist commission and return its attributed packet."""
    created_at = _utc_now()
    attached_public = [
        {
            "edition_id": ed.edition_id,
            "work_id": ed.work_id,
            "title": ed.title,
            "medium": ed.medium,
            "template_id": ed.template_id,
            "public_note": ed.public_note,
            "text_body": ed.text_body,
            "marks": ed.marks.model_dump(mode="json") if ed.marks is not None else None,
        }
        for ed in attached_editions
    ]

    payload = {
        "commission_id": commission_id,
        "specialty": specialty,
        "brief": brief,
        "desired_medium": desired_medium,
        "permitted_media": permitted_media,
        "attached_editions": attached_public,
    }

    adapter = router.resolve(None, data_classification)
    req = LLMRequest(
        messages=[
            LLMMessage(role="system", content=_SPECIALIST_SYSTEM_PROMPT),
            LLMMessage(role="user", content=json.dumps(payload, separators=(",", ":"))),
        ],
        temperature=0.6,
        max_tokens=max_output_tokens,
        response_format_json=True,
        data_classification=data_classification,
        logical_action_id=commission_id,
    )

    try:
        resp = await adapter.complete(req)
        parsed = SpecialistReturn.model_validate(extract_json_object(resp.content))
    except (ProviderError, ValidationError, ValueError) as exc:
        return CommissionRecord(
            commission_id=commission_id,
            run_id=run_id,
            parent_resident_id=parent_resident_id,
            specialty=specialty,
            brief=brief,
            attached_edition_ids=[ed.edition_id for ed in attached_editions],
            desired_medium=desired_medium,
            status="failed",
            created_at=created_at,
            completed_at=_utc_now(),
            validation_limits=f"Specialist failed: {exc}",
            provider_id=adapter.capability.provider_id,
            model_id=adapter.capability.model_id,
        )

    return CommissionRecord(
        commission_id=commission_id,
        run_id=run_id,
        parent_resident_id=parent_resident_id,
        specialty=specialty,
        brief=brief,
        attached_edition_ids=[ed.edition_id for ed in attached_editions],
        desired_medium=parsed.proposed_medium,
        status="returned",
        created_at=created_at,
        completed_at=_utc_now(),
        returned_summary=parsed.summary,
        returned_source_code=parsed.p5_source,
        returned_marks=parsed.marks,
        returned_text=parsed.text_body,
        returned_technique=parsed.proposed_technique,
        validation_limits=parsed.validation_limits,
        provider_id=resp.provider_id,
        model_id=resp.model_id,
    )
