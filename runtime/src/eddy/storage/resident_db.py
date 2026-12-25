"""Isolated per-resident private memory store (SQLite WAL + FTS5).

Invariants:
- Lookup key is physically isolated to ``<run_dir>/residents/<resident_id>/memory.db``.
- Every table also carries ``run_id`` and ``resident_id`` CHECK constraints.
- Local forgetting writes a content-free tombstone, scrubs FTS5 + episode content,
  invalidates dependent summaries, and blocks re-insertion of tombstoned IDs.
"""

from __future__ import annotations

import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from eddy.models import (
    BeliefRecord,
    DispositionVersion,
    EpisodeRecord,
    ExclusionTombstone,
    TechniqueRecord,
)

_SAFE_ID_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}$")


class TombstonedEpisodeError(ValueError):
    """Raised when attempting to write or restore an explicitly forgotten episode."""


def _validate_identifier(value: str, label: str) -> str:
    if not _SAFE_ID_RE.match(value):
        raise ValueError(f"Invalid {label}: {value!r}")
    return value


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


class ResidentMemoryStore:
    """Private memory store for exactly one resident in exactly one residency."""

    def __init__(self, run_dir: Path, run_id: str, resident_id: str) -> None:
        self.run_id = _validate_identifier(run_id, "run_id")
        self.resident_id = _validate_identifier(resident_id, "resident_id")
        self.resident_dir = Path(run_dir) / "residents" / self.resident_id
        self.workspace_dir = self.resident_dir / "workspace"
        self.resident_dir.mkdir(parents=True, exist_ok=True)
        self.workspace_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.resident_dir / "memory.db"
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._configure_and_migrate()

    def _configure_and_migrate(self) -> None:
        rid = self.run_id
        res = self.resident_id
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self._conn.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS starting_identity (
                run_id TEXT PRIMARY KEY CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                portrait_json TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS dispositions (
                version INTEGER PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                encounter_id TEXT,
                before_text TEXT NOT NULL,
                after_text TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS beliefs (
                belief_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                proposition TEXT NOT NULL,
                status TEXT NOT NULL,
                scope TEXT NOT NULL DEFAULT '',
                supporting_ref TEXT,
                opposing_note TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS episodes (
                episode_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                created_at TEXT NOT NULL,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                tags_json TEXT NOT NULL DEFAULT '[]',
                source_ref TEXT,
                excluded INTEGER NOT NULL DEFAULT 0
            );

            CREATE VIRTUAL TABLE IF NOT EXISTS episodes_fts USING fts5(
                episode_id UNINDEXED,
                title,
                content,
                tags
            );

            CREATE TABLE IF NOT EXISTS exclusion_tombstones (
                episode_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                excluded_at TEXT NOT NULL,
                reason TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS techniques (
                technique_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                name TEXT NOT NULL,
                version INTEGER NOT NULL DEFAULT 1,
                instructions TEXT NOT NULL,
                provenance TEXT NOT NULL DEFAULT 'self',
                failure_cases_json TEXT NOT NULL DEFAULT '[]',
                adopted INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS drafts (
                draft_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                title TEXT NOT NULL,
                medium TEXT NOT NULL,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS summaries (
                summary_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL CHECK (run_id = '{rid}'),
                resident_id TEXT NOT NULL CHECK (resident_id = '{res}'),
                source_episode_ids_json TEXT NOT NULL,
                text TEXT NOT NULL,
                stale INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> ResidentMemoryStore:  # noqa: PYI034
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Identity, dispositions, beliefs, techniques, drafts
    # ------------------------------------------------------------------

    def set_starting_identity(self, portrait: dict[str, Any], recorded_at: str | None = None) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO starting_identity (run_id, resident_id, portrait_json, recorded_at)
                VALUES (?, ?, ?, ?)
                """,
                (self.run_id, self.resident_id, json.dumps(portrait, sort_keys=True), recorded_at or _utc_now()),
            )

    def get_starting_identity(self) -> dict[str, Any] | None:
        row = self._conn.execute("SELECT portrait_json FROM starting_identity").fetchone()
        return json.loads(row["portrait_json"]) if row else None

    def list_dispositions(self) -> list[DispositionVersion]:
        rows = self._conn.execute(
            "SELECT * FROM dispositions ORDER BY version ASC"
        ).fetchall()
        return [DispositionVersion(**dict(r)) for r in rows]

    def list_beliefs(self) -> list[BeliefRecord]:
        rows = self._conn.execute(
            "SELECT * FROM beliefs ORDER BY updated_at DESC, belief_id ASC"
        ).fetchall()
        return [BeliefRecord(**dict(r)) for r in rows]

    def list_techniques(self) -> list[TechniqueRecord]:
        rows = self._conn.execute(
            "SELECT * FROM techniques ORDER BY created_at ASC, technique_id ASC"
        ).fetchall()
        return [
            TechniqueRecord(
                technique_id=r["technique_id"],
                run_id=r["run_id"],
                resident_id=r["resident_id"],
                name=r["name"],
                version=r["version"],
                instructions=r["instructions"],
                provenance=r["provenance"],
                failure_cases=json.loads(r["failure_cases_json"]),
                adopted=bool(r["adopted"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_technique(self, technique_id: str) -> TechniqueRecord | None:
        row = self._conn.execute(
            "SELECT * FROM techniques WHERE technique_id = ?",
            (technique_id,),
        ).fetchone()
        if row is None:
            return None
        return TechniqueRecord(
            technique_id=row["technique_id"],
            run_id=row["run_id"],
            resident_id=row["resident_id"],
            name=row["name"],
            version=row["version"],
            instructions=row["instructions"],
            provenance=row["provenance"],
            failure_cases=json.loads(row["failure_cases_json"]),
            adopted=bool(row["adopted"]),
            created_at=row["created_at"],
        )

    def record_disposition(self, version: DispositionVersion) -> None:
        self._assert_owner(version.run_id, version.resident_id)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO dispositions (
                    version, run_id, resident_id, encounter_id, before_text, after_text, recorded_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    version.version,
                    self.run_id,
                    self.resident_id,
                    version.encounter_id,
                    version.before_text,
                    version.after_text,
                    version.recorded_at,
                ),
            )

    def upsert_belief(self, belief: BeliefRecord) -> None:
        self._assert_owner(belief.run_id, belief.resident_id)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO beliefs (
                    belief_id, run_id, resident_id, proposition, status,
                    scope, supporting_ref, opposing_note, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    belief.belief_id,
                    self.run_id,
                    self.resident_id,
                    belief.proposition,
                    belief.status,
                    belief.scope,
                    belief.supporting_ref,
                    belief.opposing_note,
                    belief.updated_at,
                ),
            )

    def upsert_technique(self, technique: TechniqueRecord) -> None:
        self._assert_owner(technique.run_id, technique.resident_id)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO techniques (
                    technique_id, run_id, resident_id, name, version, instructions,
                    provenance, failure_cases_json, adopted, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    technique.technique_id,
                    self.run_id,
                    self.resident_id,
                    technique.name,
                    technique.version,
                    technique.instructions,
                    technique.provenance,
                    json.dumps(technique.failure_cases),
                    1 if technique.adopted else 0,
                    technique.created_at,
                ),
            )

    def save_draft(
        self,
        *,
        draft_id: str,
        title: str,
        medium: str,
        body: str,
        created_at: str | None = None,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO drafts (draft_id, run_id, resident_id, title, medium, body, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (draft_id, self.run_id, self.resident_id, title, medium, body, created_at or _utc_now()),
            )

    # ------------------------------------------------------------------
    # Episodes, FTS5 search, summaries, and tombstoned local forgetting
    # ------------------------------------------------------------------

    def add_episode(self, episode: EpisodeRecord) -> EpisodeRecord:
        self._assert_owner(episode.run_id, episode.resident_id)
        if self.is_tombstoned(episode.episode_id):
            raise TombstonedEpisodeError(
                f"Episode {episode.episode_id!r} is tombstoned for resident {self.resident_id!r}."
            )
        tags_json = json.dumps(episode.tags)
        tags_text = " ".join(episode.tags)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO episodes (
                    episode_id, run_id, resident_id, created_at, title,
                    content, tags_json, source_ref, excluded
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    episode.episode_id,
                    self.run_id,
                    self.resident_id,
                    episode.created_at,
                    episode.title,
                    episode.content,
                    tags_json,
                    episode.source_ref,
                ),
            )
            self._conn.execute(
                "DELETE FROM episodes_fts WHERE episode_id = ?",
                (episode.episode_id,),
            )
            self._conn.execute(
                "INSERT INTO episodes_fts (episode_id, title, content, tags) VALUES (?, ?, ?, ?)",
                (episode.episode_id, episode.title, episode.content, tags_text),
            )
        return episode

    def is_tombstoned(self, episode_id: str) -> bool:
        row = self._conn.execute(
            "SELECT 1 FROM exclusion_tombstones WHERE episode_id = ?",
            (episode_id,),
        ).fetchone()
        return row is not None

    def save_summary(
        self,
        *,
        summary_id: str,
        source_episode_ids: list[str],
        text: str,
        updated_at: str | None = None,
    ) -> None:
        if any(self.is_tombstoned(ep_id) for ep_id in source_episode_ids):
            raise TombstonedEpisodeError(
                f"Summary {summary_id!r} references a tombstoned episode."
            )
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO summaries (
                    summary_id, run_id, resident_id, source_episode_ids_json,
                    text, stale, updated_at
                ) VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (
                    summary_id,
                    self.run_id,
                    self.resident_id,
                    json.dumps(source_episode_ids),
                    text,
                    updated_at or _utc_now(),
                ),
            )

    def get_summary(self, summary_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT * FROM summaries WHERE summary_id = ?",
            (summary_id,),
        ).fetchone()
        if row is None:
            return None
        return {
            "summary_id": row["summary_id"],
            "source_episode_ids": json.loads(row["source_episode_ids_json"]),
            "text": row["text"],
            "stale": bool(row["stale"]),
            "updated_at": row["updated_at"],
        }

    def list_fresh_summaries(self) -> list[dict[str, Any]]:
        """Return non-stale summaries that reference no tombstoned episodes."""
        rows = self._conn.execute(
            "SELECT * FROM summaries WHERE stale = 0 ORDER BY updated_at ASC, summary_id ASC"
        ).fetchall()
        tombstoned = {
            r["episode_id"]
            for r in self._conn.execute("SELECT episode_id FROM exclusion_tombstones").fetchall()
        }
        results: list[dict[str, Any]] = []
        for row in rows:
            src_ids = json.loads(row["source_episode_ids_json"])
            if any(ep_id in tombstoned for ep_id in src_ids):
                continue
            results.append(
                {
                    "summary_id": row["summary_id"],
                    "source_episode_ids": src_ids,
                    "text": row["text"],
                    "stale": False,
                    "updated_at": row["updated_at"],
                }
            )
        return results

    def consolidate_episodes(
        self,
        summary_id: str,
        max_episodes: int = 4,
    ) -> dict[str, Any] | None:
        """Synthesize oldest un-summarized eligible episodes into a factual summary."""
        if max_episodes <= 0:
            return None
        eligible = self.list_eligible_episodes()
        covered: set[str] = set()
        for summary in self.list_fresh_summaries():
            covered.update(summary["source_episode_ids"])
        unsummarized = [ep for ep in eligible if ep.episode_id not in covered]
        if len(unsummarized) < max_episodes:
            return None
        batch = unsummarized[:max_episodes]
        lines: list[str] = []
        for ep in batch:
            snippet = ep.content.replace("\n", " ").strip()
            if len(snippet) > 120:
                snippet = snippet[:117] + "..."
            meta_parts = [ep.created_at]
            if ep.source_ref:
                meta_parts.append(f"ref={ep.source_ref}")
            if ep.tags:
                meta_parts.append("tags=" + ",".join(ep.tags))
            lines.append(f"- {ep.title} ({'; '.join(meta_parts)}): {snippet}")
        text = "Consolidated episodes:\n" + "\n".join(lines)
        self.save_summary(
            summary_id=summary_id,
            source_episode_ids=[ep.episode_id for ep in batch],
            text=text,
        )
        return self.get_summary(summary_id)

    def exclude_episode(
        self,
        episode_id: str,
        reason: str = "excluded_by_resident",
        excluded_at: str | None = None,
    ) -> ExclusionTombstone:
        """Locally forget an episode with content-free tombstone and summary invalidation."""
        ts = excluded_at or _utc_now()
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO exclusion_tombstones (
                    episode_id, run_id, resident_id, excluded_at, reason
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (episode_id, self.run_id, self.resident_id, ts, reason),
            )
            self._conn.execute(
                """
                UPDATE episodes
                SET title = '', content = '', tags_json = '[]', source_ref = NULL, excluded = 1
                WHERE episode_id = ?
                """,
                (episode_id,),
            )
            self._conn.execute(
                "DELETE FROM episodes_fts WHERE episode_id = ?",
                (episode_id,),
            )
            summaries = self._conn.execute(
                "SELECT summary_id, source_episode_ids_json FROM summaries"
            ).fetchall()
            for s in summaries:
                source_ids = json.loads(s["source_episode_ids_json"])
                if episode_id in source_ids:
                    self._conn.execute(
                        "UPDATE summaries SET stale = 1, text = '', updated_at = ? WHERE summary_id = ?",
                        (ts, s["summary_id"]),
                    )
        row = self._conn.execute(
            "SELECT * FROM exclusion_tombstones WHERE episode_id = ?",
            (episode_id,),
        ).fetchone()
        return ExclusionTombstone(**dict(row))

    def search_episodes(self, query: str, limit: int = 20) -> list[EpisodeRecord]:
        """Search eligible (non-excluded, non-tombstoned) private episodes via FTS5."""
        cleaned = query.strip()
        if not cleaned:
            return []
        tokens = re.findall(r"\w+", cleaned)
        terms = [f'"{tok}"' for tok in tokens if tok]
        if not terms:
            return []
        fts_query = " AND ".join(terms)
        rows = self._conn.execute(
            """
            SELECT e.*
            FROM episodes_fts f
            JOIN episodes e ON e.episode_id = f.episode_id
            WHERE episodes_fts MATCH ?
              AND e.excluded = 0
              AND e.episode_id NOT IN (SELECT episode_id FROM exclusion_tombstones)
            ORDER BY bm25(episodes_fts)
            LIMIT ?
            """,
            (fts_query, limit),
        ).fetchall()
        return [
            EpisodeRecord(
                episode_id=r["episode_id"],
                run_id=r["run_id"],
                resident_id=r["resident_id"],
                created_at=r["created_at"],
                title=r["title"],
                content=r["content"],
                tags=json.loads(r["tags_json"]),
                source_ref=r["source_ref"],
                excluded=bool(r["excluded"]),
            )
            for r in rows
        ]

    def list_eligible_episodes(self) -> list[EpisodeRecord]:
        rows = self._conn.execute(
            """
            SELECT * FROM episodes
            WHERE excluded = 0
              AND episode_id NOT IN (SELECT episode_id FROM exclusion_tombstones)
            ORDER BY created_at ASC
            """
        ).fetchall()
        return [
            EpisodeRecord(
                episode_id=r["episode_id"],
                run_id=r["run_id"],
                resident_id=r["resident_id"],
                created_at=r["created_at"],
                title=r["title"],
                content=r["content"],
                tags=json.loads(r["tags_json"]),
                source_ref=r["source_ref"],
                excluded=bool(r["excluded"]),
            )
            for r in rows
        ]

    def _assert_owner(self, run_id: str, resident_id: str) -> None:
        if run_id != self.run_id or resident_id != self.resident_id:
            raise ValueError(
                f"Owner mismatch: expected ({self.run_id}, {self.resident_id}), "
                f"got ({run_id}, {resident_id})"
            )
