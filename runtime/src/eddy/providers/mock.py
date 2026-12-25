"""Deterministic MockProvider for offline EDDY development and invariant testing."""

from __future__ import annotations

import json
from collections import deque
from typing import Any

from eddy.providers.base import (
    LLMRequest,
    LLMResponse,
    ProviderCapability,
    ProviderError,
    ProviderLocality,
    ProviderPolicyError,
    extract_json_object,
)

_DEFAULT_CAST_TEMPLATES = [
    {
        "resident_id": "observer_field",
        "name": "Field Observer",
        "practice": "Direct observation and structural mark-making",
        "disposition_summary": "Starts from concrete form before adopting any shared terminology.",
        "provisional_assumption": "A visible boundary persists until explicitly displaced.",
        "what_could_change_mind": "A counterexample that preserves spacing without fixed coordinates.",
        "first_independent_move": "Produce an opening study using only its allocated template.",
    },
    {
        "resident_id": "counter_maker",
        "name": "Counter-Maker",
        "practice": "Constraint testing and alternative constructions",
        "disposition_summary": "Questions prevailing premises through competing works rather than memos.",
        "provisional_assumption": "Apparent consensus often reflects shared input constraints.",
        "what_could_change_mind": "Evidence of an explicit revision tied to a delivered critique.",
        "first_independent_move": "Release an independent work testing an opposite assumption.",
    },
    {
        "resident_id": "archivist",
        "name": "Archivist",
        "practice": "Selective attribution, omission, and short accounts",
        "disposition_summary": "Traces what travelled between works while guarding against overclaiming.",
        "provisional_assumption": "Only documented transfers belong in a lineage account.",
        "what_could_change_mind": "A verified envelope showing an inspected work altered a revision.",
        "first_independent_move": "Issue a baseline framing note listing open uncertainties.",
    },
    {
        "resident_id": "translator",
        "name": "Translator",
        "practice": "Cross-medium transposition and loss accounting",
        "disposition_summary": "Tracks what drops out when a gesture moves into a different frame.",
        "provisional_assumption": "Every repetition alters context and meaning.",
        "what_could_change_mind": "A repeatable procedure that transfers cleanly across sheets.",
        "first_independent_move": "Draft an initial index of constraints and expected losses.",
    },
    {
        "resident_id": "conservator",
        "name": "Conservator",
        "practice": "Edition integrity and minimal repair",
        "disposition_summary": "Preserves superseded versions and refuses unverified reconstructions.",
        "provisional_assumption": "Omitted passages leave detectable structural traces.",
        "what_could_change_mind": "Two independent sheets exhibiting the same gap from shared margins.",
        "first_independent_move": "Record baseline dimensions before any exchange opens.",
    },
]


class MockProvider:
    """Offline stateless provider returning valid cohort designs and turn decisions."""

    def __init__(
        self,
        *,
        provider_id: str = "mock",
        model_id: str = "mock-eddy-v1",
        locality: ProviderLocality = "local",
        scripted_responses: list[str] | None = None,
    ) -> None:
        self.capability = ProviderCapability(
            provider_id=provider_id,
            model_id=model_id,
            locality=locality,
            max_context_tokens=16384,
            max_output_tokens=2048,
            supports_json_mode=True,
            supports_vision=False,
        )
        self._scripted: deque[str] = deque(scripted_responses or [])

    def _build_cohort_response(self, payload: dict[str, Any]) -> str:
        min_r = int(payload.get("min_residents", 2))
        max_r = int(payload.get("max_residents", 4))
        condition = str(payload.get("condition", "contact"))
        permitted_media: list[str] = list(payload.get("permitted_media") or ["text"])
        templates: list[str] = list(payload.get("available_templates") or [])
        collection_ids = [
            str(item.get("id")) for item in (payload.get("collection_items") or []) if item.get("id")
        ]
        allowed_materials = templates + collection_ids
        preferred_medium = "structured_marks" if "structured_marks" in permitted_media else permitted_media[0]

        if condition == "solo":
            count = 1
        else:
            count = min(max_r, max(min_r, 3))

        residents = []
        for idx in range(count):
            base = _DEFAULT_CAST_TEMPLATES[idx % len(_DEFAULT_CAST_TEMPLATES)]
            suffix = "" if idx < len(_DEFAULT_CAST_TEMPLATES) else f"_{idx + 1}"
            alloc: list[str] = []
            if allowed_materials:
                alloc = [allowed_materials[idx % len(allowed_materials)]]
            residents.append(
                {
                    "resident_id": f"{base['resident_id']}{suffix}",
                    "name": f"{base['name']}{'' if not suffix else f' {idx + 1}'}",
                    "practice": base["practice"],
                    "disposition_summary": base["disposition_summary"],
                    "provisional_assumption": base["provisional_assumption"],
                    "what_could_change_mind": base["what_could_change_mind"],
                    "material_allocation": alloc,
                    "starting_skills": [
                        {
                            "name": f"{base['resident_id']}_baseline_method",
                            "instructions": f"Apply {base['practice'].lower()} carefully with provenance.",
                            "required_medium": preferred_medium,
                            "initial_limits": "Does not establish external causality without recorded delivery.",
                        }
                    ],
                    "first_independent_move": base["first_independent_move"],
                }
            )

        question = str(payload.get("question", ""))
        design = {
            "rationale": (
                f"Selected {count} distinct practices for '{question}' so opening work remains "
                "independent before any exchange begins."
            ),
            "blind_spot": "No dedicated acoustic or external field-recording resident in this cohort.",
            "residents": residents,
        }
        return json.dumps(design)

    def _build_turn_response(self, payload: dict[str, Any]) -> str:
        resident_id = str(payload.get("resident_id", "resident"))
        wave = int(payload.get("wave", 1))
        condition = str(payload.get("condition", "contact"))
        permitted_media: list[str] = list(payload.get("permitted_media") or ["text"])
        inbox: list[dict[str, Any]] = list(payload.get("inbox") or [])
        peer_ids: list[str] = list(payload.get("peer_ids") or [])
        own_editions: list[dict[str, Any]] = list(payload.get("own_editions") or [])
        alloc: list[str] = list(payload.get("material_allocation") or [])
        turn_index = int(payload.get("turn_index", 1))

        private_note = f"PRIVATE_NOTE_{resident_id}_W{wave}_T{turn_index}"
        template_id = alloc[0] if alloc else None
        use_marks = "structured_marks" in permitted_media

        # Wave 1: independent opening work (zero envelopes)
        if wave == 1:
            if use_marks:
                shift = (turn_index * 30) % 180
                bx0 = 260 + shift
                bx1 = bx0 + 60
                decision: dict[str, Any] = {
                    "action": {
                        "kind": "make_work",
                        "title": f"Opening Study ({resident_id})",
                        "medium": "structured_marks",
                        "template_id": template_id,
                        "marks": {
                            "width": 800,
                            "height": 500,
                            "template_id": template_id,
                            "margin_band": [bx0, bx1],
                            "operations": [
                                {
                                    "op_id": f"op-field-{resident_id}-1",
                                    "kind": "field_lines",
                                    "params": {"count": 14, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                                },
                                {
                                    "op_id": f"op-void-{resident_id}-1",
                                    "kind": "band_remove",
                                    "params": {"x0": bx0, "x1": bx1, "y0": 70, "y1": 430},
                                },
                                {
                                    "op_id": f"op-label-{resident_id}-1",
                                    "kind": "annotation",
                                    "params": {
                                        "x": 72,
                                        "y": 48,
                                        "text": f"{resident_id.upper()} // W1 // {bx0}-{bx1}",
                                    },
                                },
                            ],
                        },
                        "public_note": f"Initial independent study by {resident_id}.",
                        "release_public": True,
                    },
                    "private_note": private_note,
                }
            else:
                decision = {
                    "action": {
                        "kind": "make_work",
                        "title": f"Opening Note ({resident_id})",
                        "medium": "text",
                        "text_body": f"Initial independent proposition drafted by {resident_id}.",
                        "public_note": "Opening text position.",
                        "release_public": True,
                    },
                    "private_note": private_note,
                }
            return json.dumps(decision)

        # Wave 2+: process delivered inbox envelope first if present
        if inbox:
            env = inbox[0]
            env_id = str(env.get("envelope_id"))
            work_ed_id = env.get("work_edition_id")
            if work_ed_id and use_marks and turn_index % 2 == 0:
                bx0 = 480 + ((turn_index * 15) % 80)
                bx1 = bx0 + 60
                decision = {
                    "action": {
                        "kind": "revise_work",
                        "parent_edition_id": work_ed_id,
                        "envelope_id": env_id,
                        "title": f"Response Study ({resident_id}, W{wave})",
                        "medium": "structured_marks",
                        "marks": {
                            "width": 800,
                            "height": 500,
                            "template_id": "sheet-open-v2",
                            "margin_band": [bx0, bx1],
                            "operations": [
                                {
                                    "op_id": f"op-field-{resident_id}-w{wave}",
                                    "kind": "field_lines",
                                    "params": {"count": 14, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                                },
                                {
                                    "op_id": f"op-void-{resident_id}-w{wave}",
                                    "kind": "band_remove",
                                    "params": {"x0": bx0, "x1": bx1, "y0": 70, "y1": 430},
                                    "derived_from": {
                                        "parent_edition_id": work_ed_id,
                                        "envelope_id": env_id,
                                        "channel": "direct_marks",
                                        "note": f"Reused void width after inspecting {env_id}.",
                                    },
                                },
                                {
                                    "op_id": f"op-detour-{resident_id}-w{wave}",
                                    "kind": "detour",
                                    "params": {"x0": bx0 - 20, "x1": bx1 + 20, "y": 250, "arc_height": 52},
                                },
                            ],
                        },
                        "public_note": f"Derived response after inspecting {env_id}.",
                        "release_public": True,
                    },
                    "private_note": private_note,
                }
            else:
                decision = {
                    "action": {
                        "kind": "inspect_envelope",
                        "envelope_id": env_id,
                        "decision": "inspected",
                        "response_note": f"{resident_id} reviewed envelope {env_id}.",
                    },
                    "private_note": private_note,
                }
            return json.dumps(decision)

        # Contact condition: send an envelope to a rotating peer
        if condition == "contact" and peer_ids:
            recipient = peer_ids[(turn_index - 1) % len(peer_ids)]
            attached = own_editions[-1]["edition_id"] if own_editions else None
            env_type = "challenge" if wave % 2 == 1 else "offer"
            decision = {
                "action": {
                    "kind": "send_envelope",
                    "recipient_id": recipient,
                    "envelope_type": env_type,
                    "statement": (
                        f"Sharing {attached or 'a working question'} for inspection from {resident_id}."
                    ),
                    "work_edition_id": attached,
                },
                "private_note": private_note,
            }
            return json.dumps(decision)

        # Isolated / solo fallback: internal belief update
        decision = {
            "action": {
                "kind": "update_belief",
                "belief_id": f"bel-{resident_id}-w{wave}",
                "proposition": f"Refined working criterion on wave {wave} without peer exchange.",
                "status": "narrowed",
                "scope": "local run",
                "opposing_note": "No external counterexample delivered yet.",
            },
            "private_note": private_note,
        }
        return json.dumps(decision)

    def _build_specialist_response(self, payload: dict[str, Any]) -> str:
        specialty = str(payload.get("specialty", "specialist"))
        desired = str(payload.get("desired_medium", "structured_marks"))
        if desired == "p5_source":
            p5_code = (
                "function setup() {\n"
                "  createCanvas(800, 500);\n"
                "  randomSeed(42);\n"
                "  background('#08090B');\n"
                "  stroke('#E8EBF0');\n"
                "  strokeWeight(1.25);\n"
                "  noFill();\n"
                "  for (let i = 0; i < 14; i++) {\n"
                "    const y = 80 + i * 26;\n"
                "    line(72, y, 470, y);\n"
                "    line(530, y, 728, y);\n"
                "  }\n"
                "  bezier(450, 236, 480, 176, 520, 176, 550, 236);\n"
                "}\n"
            )
            return json.dumps(
                {
                    "summary": f"Specialist ({specialty}) prepared a displaced 60px gap p5.js sketch.",
                    "proposed_medium": "p5_source",
                    "p5_source": p5_code,
                    "proposed_technique": {
                        "name": "displaced_interval_sketch",
                        "instructions": "Keep gap width constant while shifting start X across templates.",
                        "failure_cases": ["Fails on open canvas bounds where gap clips past width."],
                    },
                    "validation_limits": "Verified geometry only via isolated monochrome SVG runner.",
                }
            )
        if desired == "text":
            return json.dumps(
                {
                    "summary": f"Specialist ({specialty}) returned a bounded text analysis.",
                    "proposed_medium": "text",
                    "text_body": "Independent analysis of the attached edition only.",
                    "validation_limits": "No access to parent private notes or unattached works.",
                }
            )
        return json.dumps(
            {
                "summary": f"Specialist ({specialty}) returned a candidate void-preserving study.",
                "proposed_medium": "structured_marks",
                "marks": {
                    "width": 800,
                    "height": 500,
                    "template_id": "sheet-open-v2",
                    "margin_band": [470, 530],
                    "operations": [
                        {
                            "op_id": "op-spec-field",
                            "kind": "field_lines",
                            "params": {"count": 14, "x0": 72, "x1": 728, "y0": 80, "y1": 420},
                        },
                        {
                            "op_id": "op-spec-void",
                            "kind": "band_remove",
                            "params": {"x0": 470, "x1": 530, "y0": 70, "y1": 430},
                        },
                    ],
                },
                "proposed_technique": {
                    "name": "gap_width_transfer",
                    "instructions": "Measure void width before shifting horizontal anchor.",
                    "failure_cases": ["Requires closed left/right field boundaries."],
                },
                "validation_limits": "Candidate only; requires parent trial and admission.",
            }
        )

    async def complete(self, req: LLMRequest) -> LLMResponse:
        if req.data_classification == "local_only" and self.capability.locality != "local":
            raise ProviderPolicyError(
                f"Blocked local_only request {req.logical_action_id!r} from routing "
                f"to non-local provider {self.capability.provider_id!r}."
            )

        if self._scripted:
            content = self._scripted.popleft()
        else:
            system_text = "\n".join(m.content for m in req.messages if m.role == "system")
            user_text = "\n".join(m.content for m in req.messages if m.role == "user")
            try:
                payload = extract_json_object(user_text)
            except ProviderError:
                payload = {}

            if "COHORT_FORMATION" in system_text:
                content = self._build_cohort_response(payload)
            elif "SPECIALIST_COMMISSION" in system_text:
                content = self._build_specialist_response(payload)
            else:
                content = self._build_turn_response(payload)

        prompt_tokens = sum(len(m.content) // 4 for m in req.messages)
        completion_tokens = max(len(content) // 4, 1)
        return LLMResponse(
            content=content,
            model_id=self.capability.model_id,
            provider_id=self.capability.provider_id,
            locality=self.capability.locality,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=1.0,
            finish_reason="stop",
        )

    async def healthcheck(self) -> dict[str, Any]:
        return {
            "ok": True,
            "provider_id": self.capability.provider_id,
            "model_id": self.capability.model_id,
            "locality": self.capability.locality,
            "models": [self.capability.model_id],
        }
