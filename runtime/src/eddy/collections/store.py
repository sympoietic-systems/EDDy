"""JSON-backed local source collection loader with strict allocation checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


class SourcePassage(BaseModel):
    locator: str = Field(min_length=1)
    text: str = Field(min_length=1)


class SourceDocument(BaseModel):
    source_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    author: str = ""
    date: str = ""
    passages: list[SourcePassage] = Field(default_factory=list)


class SourceCollection(BaseModel):
    collection_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    description: str = ""
    documents: list[SourceDocument] = Field(default_factory=list)


def load_collection(path: Path) -> SourceCollection:
    raw = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return SourceCollection.model_validate(raw)


def collection_to_launch_items(col: SourceCollection) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    for doc in col.documents:
        first_excerpt = doc.passages[0].text[:140] if doc.passages else ""
        items.append(
            {
                "id": doc.source_id,
                "title": doc.title,
                "summary": f"{doc.author} ({doc.date}): {first_excerpt}".strip(),
            }
        )
    return items


def lookup_passage(
    collection: SourceCollection,
    source_id: str,
    locator: str | None = None,
    allowed_source_ids: set[str] | None = None,
) -> dict[str, Any] | None:
    """Return one cited passage if permitted by ``allowed_source_ids``."""
    if allowed_source_ids is not None and source_id not in allowed_source_ids:
        return None
    doc = next((d for d in collection.documents if d.source_id == source_id), None)
    if doc is None or not doc.passages:
        return None
    passage = (
        next((p for p in doc.passages if p.locator == locator), None)
        if locator
        else doc.passages[0]
    )
    if passage is None:
        return None
    return {
        "collection_id": collection.collection_id,
        "source_id": doc.source_id,
        "title": doc.title,
        "author": doc.author,
        "date": doc.date,
        "locator": passage.locator,
        "text": passage.text,
    }
