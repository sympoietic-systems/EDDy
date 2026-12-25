"""Scratch-built 6k-token turn context assembler enforcing strict resident isolation."""

from __future__ import annotations

import json
import re
from typing import Any

from pydantic import BaseModel, Field

from eddy.models import Envelope, WorkEdition
from eddy.providers.base import LLMMessage
from eddy.storage.resident_db import ResidentMemoryStore

_TURN_SYSTEM_PROMPT = """RESIDENT_TURN
You are one autonomous resident in EDDY (Enacted Dialogue Dynamics).
You have access ONLY to your own private history, starting identity, allocated materials, and addressed incoming envelopes. You cannot see the exhibition archive or other residents' private memories.

Return STRICT JSON matching:
{
  "action": { "kind": "...", ... },
  "private_note": "optional private reflection stored only in your own memory"
}
Allowed action kinds:
- make_work (title, medium, text_body, marks, template_id, public_note, release_public)
- revise_work (parent_edition_id, title, medium, text_body, marks, envelope_id, public_note, release_public)
- send_envelope (recipient_id, envelope_type, statement, work_edition_id, reply_to_envelope_id, technique_id) [Wave 2+ & contact mode only; technique_id requires envelope_type="teach"]
- inspect_envelope (envelope_id, decision: inspected|cited|declined, response_note)
- update_belief (belief_id, proposition, status, scope, opposing_note)
- update_disposition (before_text, after_text, encounter_id)
- propose_technique (name, instructions, failure_cases, adopted)
- recall_memory (query, limit) [searches your own eligible private episodes via FTS5]
- adopt_technique (technique_id, evidence_edition_id, updated_limits) [requires an edition you own]
- request_source (source_id, locator, query_note)
- commission_specialist (specialty, brief, attached_edition_ids, desired_medium)
- admit_commission (commission_id, decision: admitted|rejected, public_title, public_note, adopt_technique)
- abstain (reason)

Work payload rules:
- If medium is "text": set marks to null and put prose in text_body.
- If medium is "structured_marks": marks MUST be a JSON object (never a string or list), e.g.:
  {"width":800,"height":500,"template_id":"sheet-a4-margin-v1","margin_band":[340,400],"operations":[{"op_id":"op-1","kind":"field_lines","params":{"count":16,"x0":72,"x1":728,"y0":80,"y1":420}},{"op_id":"op-2","kind":"band_remove","params":{"x0":340,"x1":400,"y0":70,"y1":430}}]}
  Valid operations[].kind: field_lines, stroke, band_remove, detour, cut, gap, overlay, annotation."""


_STOPWORDS = frozenset(
    {
        "about",
        "after",
        "before",
        "being",
        "between",
        "could",
        "other",
        "should",
        "their",
        "there",
        "these",
        "those",
        "through",
        "under",
        "where",
        "which",
        "while",
        "would",
    }
)


def _extract_recall_keywords(text: str, max_keywords: int = 6) -> list[str]:
    seen: set[str] = set()
    keywords: list[str] = []
    for tok in re.findall(r"[a-zA-Z0-9]+", text.lower()):
        if len(tok) < 5 or tok in _STOPWORDS or tok in seen:
            continue
        seen.add(tok)
        keywords.append(tok)
    keywords.sort(key=len, reverse=True)
    return keywords[:max_keywords]


def _est_tokens(text: str) -> int:
    return max((len(text) + 3) // 4, 1)


def _trim_text(text: str, max_tokens: int) -> str:
    max_chars = max_tokens * 4
    if len(text) <= max_chars:
        return text
    return text[: max(max_chars - 3, 0)] + "..."


class AssembledContext(BaseModel):
    """Budgeted turn prompt with full accounting of included/excluded refs."""

    messages: list[LLMMessage]
    token_estimate: int
    budget_tokens: int
    included_refs: list[str] = Field(default_factory=list)
    excluded_refs: list[str] = Field(default_factory=list)
    selected_envelope_ids: list[str] = Field(default_factory=list)


def assemble_turn_context(
    *,
    resident_id: str,
    question: str,
    condition: str,
    permitted_media: list[str],
    wave: int,
    turn_index: int,
    peer_ids: list[str],
    mem: ResidentMemoryStore,
    own_editions: list[WorkEdition],
    inbox_envelopes: list[Envelope],
    budget_tokens: int = 6000,
) -> AssembledContext:
    """Build one resident's turn context strictly from scratch within ``budget_tokens``."""
    included_refs: list[str] = []
    excluded_refs: list[str] = []

    # Per-section token caps modeled on docs/09-memory-and-exchange.md
    cap_rules = 700
    cap_identity = 600
    cap_recent_work = 1300
    cap_episodes = 1000
    cap_summaries = 400
    cap_techniques = 700
    cap_inbox = 500

    system_text = _trim_text(_TURN_SYSTEM_PROMPT, cap_rules)
    used_tokens = _est_tokens(system_text)

    identity = mem.get_starting_identity() or {"resident_id": resident_id, "question": question}
    material_allocation = list(identity.get("material_allocation") or [])
    beliefs = mem.list_beliefs()
    id_block: dict[str, Any] = {
        "practice": identity.get("practice"),
        "disposition_summary": identity.get("disposition_summary"),
        "provisional_assumption": identity.get("provisional_assumption"),
        "first_independent_move": identity.get("first_independent_move"),
        "beliefs": [],
    }
    id_budget_rem = cap_identity - _est_tokens(json.dumps(id_block))
    for b in beliefs:
        item = {
            "belief_id": b.belief_id,
            "proposition": b.proposition,
            "status": b.status,
            "opposing_note": b.opposing_note,
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= id_budget_rem:
            id_block["beliefs"].append(item)
            id_budget_rem -= cost
            included_refs.append(b.belief_id)
        else:
            excluded_refs.append(b.belief_id)

    # Recent own editions (newest first for packing, reversed for chronological reading)
    ed_items: list[dict[str, Any]] = []
    work_rem = cap_recent_work
    for ed in reversed(own_editions):
        item = {
            "edition_id": ed.edition_id,
            "work_id": ed.work_id,
            "title": ed.title,
            "medium": ed.medium,
            "template_id": ed.template_id,
            "public_note": _trim_text(ed.public_note, 80),
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= work_rem:
            ed_items.append(item)
            work_rem -= cost
            included_refs.append(ed.edition_id)
        else:
            excluded_refs.append(ed.edition_id)
    ed_items.reverse()

    # Eligible private episodes (excludes tombstoned/forgotten automatically)
    # Prioritize targeted FTS5 recall from top incoming envelope or run question.
    recall_seed = inbox_envelopes[0].statement if inbox_envelopes else question
    recalled_eps: list[Any] = []
    recalled_ids: set[str] = set()
    for kw in _extract_recall_keywords(recall_seed):
        if len(recalled_eps) >= 3:
            break
        for hit in mem.search_episodes(kw, limit=3):
            if hit.episode_id not in recalled_ids:
                recalled_ids.add(hit.episode_id)
                recalled_eps.append(hit)
                if len(recalled_eps) >= 3:
                    break

    all_eligible_eps = mem.list_eligible_episodes()
    ordered_candidates = list(recalled_eps) + [
        ep for ep in reversed(all_eligible_eps) if ep.episode_id not in recalled_ids
    ]

    selected_eps: list[tuple[str, dict[str, Any]]] = []
    ep_rem = cap_episodes
    for ep in ordered_candidates:
        item = {
            "episode_id": ep.episode_id,
            "title": ep.title,
            "content": _trim_text(ep.content, 160),
            "created_at": ep.created_at,
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= ep_rem:
            selected_eps.append((ep.created_at, item))
            ep_rem -= cost
            included_refs.append(ep.episode_id)
        else:
            excluded_refs.append(ep.episode_id)
    selected_eps.sort(key=lambda pair: (pair[0], pair[1]["episode_id"]))
    ep_items = [pair[1] for pair in selected_eps]

    # Non-stale consolidated summaries (never includes tombstoned episodes)
    summary_items: list[dict[str, Any]] = []
    summary_rem = cap_summaries
    for summary in reversed(mem.list_fresh_summaries()):
        item = {
            "summary_id": summary["summary_id"],
            "source_episode_ids": summary["source_episode_ids"],
            "text": _trim_text(summary["text"], 160),
            "updated_at": summary["updated_at"],
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= summary_rem:
            summary_items.append(item)
            summary_rem -= cost
            included_refs.append(summary["summary_id"])
        else:
            excluded_refs.append(summary["summary_id"])
    summary_items.reverse()

    # Private techniques (never global)
    tech_items: list[dict[str, Any]] = []
    tech_rem = cap_techniques
    for tech in mem.list_techniques():
        item = {
            "technique_id": tech.technique_id,
            "name": tech.name,
            "instructions": _trim_text(tech.instructions, 120),
            "adopted": tech.adopted,
            "failure_cases": tech.failure_cases[:2],
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= tech_rem:
            tech_items.append(item)
            tech_rem -= cost
            included_refs.append(tech.technique_id)
        else:
            excluded_refs.append(tech.technique_id)

    # Incoming addressed envelopes (at most 2, capped to 500 tokens)
    inbox_items: list[dict[str, Any]] = []
    selected_env_ids: list[str] = []
    inbox_rem = cap_inbox
    for env in inbox_envelopes:
        if len(inbox_items) >= 2:
            excluded_refs.append(env.envelope_id)
            continue
        item = {
            "envelope_id": env.envelope_id,
            "sender_id": env.sender_id,
            "envelope_type": env.envelope_type,
            "statement": _trim_text(env.statement, 150),
            "work_edition_id": env.work_edition_id,
            "current_state": env.current_state,
        }
        cost = _est_tokens(json.dumps(item))
        if cost <= inbox_rem:
            inbox_items.append(item)
            selected_env_ids.append(env.envelope_id)
            included_refs.append(env.envelope_id)
            inbox_rem -= cost
        else:
            excluded_refs.append(env.envelope_id)

    contact_open = wave >= 2 and condition == "contact"
    reachable_peers = peer_ids if contact_open else []
    payload: dict[str, Any] = {
        "resident_id": resident_id,
        "question": question,
        "condition": condition,
        "permitted_media": permitted_media,
        "wave": wave,
        "turn_index": turn_index,
        "material_allocation": material_allocation,
        "peer_ids": reachable_peers,
        "contact_window": {
            "open": contact_open,
            "reachable_peers": reachable_peers,
            "note": (
                "Exchange is optional; you may send an offer, challenge, request, "
                "or teach envelope, or continue working alone."
            ),
        },
        "identity": id_block,
        "own_editions": ed_items,
        "summaries": summary_items,
        "episodes": ep_items,
        "techniques": tech_items,
        "inbox": inbox_items,
    }
    user_text = json.dumps(payload, separators=(",", ":"))

    # Final hard ceiling guard
    total_tokens = used_tokens + _est_tokens(user_text)
    if total_tokens > budget_tokens:
        # Progressively drop oldest episodes, then techniques, then summaries
        while total_tokens > budget_tokens and payload["episodes"]:
            dropped = payload["episodes"].pop(0)
            excluded_refs.append(dropped["episode_id"])
            if dropped["episode_id"] in included_refs:
                included_refs.remove(dropped["episode_id"])
            user_text = json.dumps(payload, separators=(",", ":"))
            total_tokens = used_tokens + _est_tokens(user_text)
        while total_tokens > budget_tokens and payload["techniques"]:
            dropped = payload["techniques"].pop(0)
            excluded_refs.append(dropped["technique_id"])
            if dropped["technique_id"] in included_refs:
                included_refs.remove(dropped["technique_id"])
            user_text = json.dumps(payload, separators=(",", ":"))
            total_tokens = used_tokens + _est_tokens(user_text)
        while total_tokens > budget_tokens and payload["summaries"]:
            dropped = payload["summaries"].pop(0)
            excluded_refs.append(dropped["summary_id"])
            if dropped["summary_id"] in included_refs:
                included_refs.remove(dropped["summary_id"])
            user_text = json.dumps(payload, separators=(",", ":"))
            total_tokens = used_tokens + _est_tokens(user_text)

    return AssembledContext(
        messages=[
            LLMMessage(role="system", content=system_text),
            LLMMessage(role="user", content=user_text),
        ],
        token_estimate=total_tokens,
        budget_tokens=budget_tokens,
        included_refs=included_refs,
        excluded_refs=excluded_refs,
        selected_envelope_ids=selected_env_ids,
    )
