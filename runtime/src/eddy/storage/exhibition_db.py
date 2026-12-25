"""Exhibition archive store (single-writer SQLite WAL).

Invariant: ExhibitionStore never opens or queries any resident's private memory.db.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from eddy.models import (
    ArchiveEvent,
    CohortProposal,
    CommissionRecord,
    Envelope,
    EnvelopeState,
    EnvelopeTransition,
    ExclusionNote,
    MarkDocument,
    P5RenderReport,
    ResidentProfile,
    RunRecord,
    RunStatus,
    Visibility,
    Work,
    WorkEdition,
)


def _compute_content_hash(text_body: str | None, marks: MarkDocument | None) -> str:
    payload = {
        "text_body": text_body,
        "marks": marks.model_dump(mode="json") if marks is not None else None,
    }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class ExhibitionStore:
    """Append-only exhibition & operator archive backed by ``exhibition.db``."""

    def __init__(self, run_dir: Path) -> None:
        self.run_dir = Path(run_dir)
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.run_dir / "exhibition.db"
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._configure_and_migrate()

    def _configure_and_migrate(self) -> None:
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._conn.execute("PRAGMA busy_timeout=5000;")
        self._conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                run_id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                terminal_reason TEXT,
                llm_mode TEXT NOT NULL DEFAULT 'mock',
                model_id TEXT NOT NULL DEFAULT 'fixture',
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS cohorts (
                run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
                question TEXT NOT NULL,
                duration_seconds INTEGER NOT NULL,
                rationale TEXT NOT NULL,
                blind_spot TEXT NOT NULL,
                model_id TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS residents_public (
                resident_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                name TEXT NOT NULL,
                practice TEXT NOT NULL,
                disposition_summary TEXT NOT NULL,
                provisional_assumption TEXT NOT NULL,
                material_scope TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'resting'
            );

            CREATE TABLE IF NOT EXISTS events (
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id TEXT NOT NULL UNIQUE,
                action_id TEXT NOT NULL UNIQUE,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                timestamp TEXT NOT NULL,
                elapsed_seconds REAL NOT NULL,
                event_type TEXT NOT NULL,
                actor_id TEXT,
                visibility TEXT NOT NULL CHECK (visibility IN ('public', 'operator')),
                summary TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_events_run_vis_seq
                ON events(run_id, visibility, seq);

            CREATE TABLE IF NOT EXISTS works (
                work_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                resident_id TEXT NOT NULL,
                title TEXT NOT NULL,
                medium TEXT NOT NULL,
                created_at TEXT NOT NULL,
                released_public INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS work_editions (
                edition_id TEXT PRIMARY KEY,
                work_id TEXT NOT NULL REFERENCES works(work_id),
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                resident_id TEXT NOT NULL,
                title TEXT NOT NULL,
                medium TEXT NOT NULL,
                version INTEGER NOT NULL,
                created_at TEXT NOT NULL,
                released_public INTEGER NOT NULL DEFAULT 1,
                text_body TEXT,
                marks_json TEXT,
                parent_edition_ids_json TEXT NOT NULL,
                template_id TEXT,
                public_note TEXT NOT NULL DEFAULT '',
                content_hash TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS envelopes (
                envelope_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                sender_id TEXT NOT NULL,
                recipient_id TEXT NOT NULL,
                envelope_type TEXT NOT NULL,
                current_state TEXT NOT NULL,
                created_at TEXT NOT NULL,
                expires_at TEXT,
                statement TEXT NOT NULL,
                work_edition_id TEXT,
                reply_to_envelope_id TEXT,
                relay_permitted INTEGER NOT NULL DEFAULT 0,
                visibility TEXT NOT NULL CHECK (visibility IN ('public', 'operator'))
            );

            CREATE TABLE IF NOT EXISTS envelope_transitions (
                transition_id INTEGER PRIMARY KEY AUTOINCREMENT,
                envelope_id TEXT NOT NULL REFERENCES envelopes(envelope_id),
                state TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                note TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS envelope_attachments (
                envelope_id TEXT PRIMARY KEY REFERENCES envelopes(envelope_id),
                technique_json TEXT
            );

            CREATE TABLE IF NOT EXISTS provider_switches (
                switch_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                scope TEXT NOT NULL,
                old_provider TEXT,
                new_provider TEXT NOT NULL,
                effective_at TEXT NOT NULL,
                reason TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS commissions (
                commission_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                parent_resident_id TEXT NOT NULL,
                specialty TEXT NOT NULL,
                brief TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                returned_edition_id TEXT
            );

            CREATE TABLE IF NOT EXISTS run_configs (
                run_id TEXT PRIMARY KEY REFERENCES runs(run_id),
                spec_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS commission_records (
                commission_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                parent_resident_id TEXT NOT NULL,
                status TEXT NOT NULL,
                record_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS edition_artifacts (
                edition_id TEXT PRIMARY KEY REFERENCES work_editions(edition_id),
                artifact_filename TEXT,
                render_report_json TEXT
            );

            CREATE TABLE IF NOT EXISTS exclusions_noted (
                exclusion_id TEXT PRIMARY KEY,
                run_id TEXT NOT NULL REFERENCES runs(run_id),
                source_edition_id TEXT,
                omitted_work_id TEXT,
                omitted_edition_id TEXT,
                actor_id TEXT,
                timestamp TEXT NOT NULL,
                reason TEXT NOT NULL,
                visibility TEXT NOT NULL CHECK (visibility IN ('public', 'operator'))
            );
            """
        )
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> ExhibitionStore:  # noqa: PYI034
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # ------------------------------------------------------------------
    # Write operations
    # ------------------------------------------------------------------

    def create_run(self, run: RunRecord) -> RunRecord:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO runs (
                    run_id, question, duration_seconds, status, started_at,
                    ended_at, terminal_reason, llm_mode, model_id, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.question,
                    run.duration_seconds,
                    run.status,
                    run.started_at,
                    run.ended_at,
                    run.terminal_reason,
                    run.llm_mode,
                    run.model_id,
                    run.notes,
                ),
            )
        return self.get_run(run.run_id)  # type: ignore[return-value]

    def update_run_status(
        self,
        run_id: str,
        status: RunStatus,
        *,
        ended_at: str | None = None,
        terminal_reason: str | None = None,
    ) -> None:
        with self._conn:
            self._conn.execute(
                """
                UPDATE runs
                SET status = ?,
                    ended_at = COALESCE(?, ended_at),
                    terminal_reason = COALESCE(?, terminal_reason)
                WHERE run_id = ?
                """,
                (status, ended_at, terminal_reason, run_id),
            )

    def save_cohort(self, run_id: str, proposal: CohortProposal, created_at: str) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO cohorts (
                    run_id, question, duration_seconds, rationale, blind_spot, model_id, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    proposal.question,
                    proposal.duration_seconds,
                    proposal.rationale,
                    proposal.blind_spot,
                    proposal.model_id,
                    created_at,
                ),
            )
            for res in proposal.residents:
                self._conn.execute(
                    """
                    INSERT OR REPLACE INTO residents_public (
                        resident_id, run_id, name, practice, disposition_summary,
                        provisional_assumption, material_scope, status
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        res.resident_id,
                        run_id,
                        res.name,
                        res.practice,
                        res.disposition_summary,
                        res.provisional_assumption,
                        res.material_scope,
                        res.status,
                    ),
                )

    def update_resident_status(self, resident_id: str, status: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE residents_public SET status = ? WHERE resident_id = ?",
                (status, resident_id),
            )

    def append_event(
        self,
        *,
        event_id: str,
        action_id: str,
        run_id: str,
        timestamp: str,
        elapsed_seconds: float,
        event_type: str,
        actor_id: str | None,
        visibility: Visibility,
        summary: str,
        payload: dict[str, Any] | None = None,
    ) -> ArchiveEvent:
        """Append an event idempotently keyed by ``action_id``."""
        payload_json = json.dumps(payload or {}, sort_keys=True)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO events (
                    event_id, action_id, run_id, timestamp, elapsed_seconds,
                    event_type, actor_id, visibility, summary, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event_id,
                    action_id,
                    run_id,
                    timestamp,
                    elapsed_seconds,
                    event_type,
                    actor_id,
                    visibility,
                    summary,
                    payload_json,
                ),
            )
        row = self._conn.execute(
            "SELECT * FROM events WHERE action_id = ?",
            (action_id,),
        ).fetchone()
        return self._row_to_event(row)

    def save_work_edition(self, edition: WorkEdition) -> WorkEdition:
        """Persist a logical work and immutable edition idempotently."""
        content_hash = edition.content_hash or _compute_content_hash(
            edition.text_body, edition.marks
        )
        marks_json = edition.marks.model_dump_json() if edition.marks is not None else None
        parents_json = json.dumps(edition.parent_edition_ids)
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO works (
                    work_id, run_id, resident_id, title, medium, created_at, released_public
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edition.work_id,
                    edition.run_id,
                    edition.resident_id,
                    edition.title,
                    edition.medium,
                    edition.created_at,
                    1 if edition.released_public else 0,
                ),
            )
            self._conn.execute(
                """
                INSERT OR IGNORE INTO work_editions (
                    edition_id, work_id, run_id, resident_id, title, medium, version,
                    created_at, released_public, text_body, marks_json,
                    parent_edition_ids_json, template_id, public_note, content_hash
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    edition.edition_id,
                    edition.work_id,
                    edition.run_id,
                    edition.resident_id,
                    edition.title,
                    edition.medium,
                    edition.version,
                    edition.created_at,
                    1 if edition.released_public else 0,
                    edition.text_body,
                    marks_json,
                    parents_json,
                    edition.template_id,
                    edition.public_note,
                    content_hash,
                ),
            )
        stored = self.get_work_edition(edition.edition_id, public_only=False)
        assert stored is not None
        return stored

    def create_envelope(self, envelope: Envelope, initial_note: str = "") -> Envelope:
        with self._conn:
            cur = self._conn.execute(
                """
                INSERT OR IGNORE INTO envelopes (
                    envelope_id, run_id, sender_id, recipient_id, envelope_type,
                    current_state, created_at, expires_at, statement, work_edition_id,
                    reply_to_envelope_id, relay_permitted, visibility
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    envelope.envelope_id,
                    envelope.run_id,
                    envelope.sender_id,
                    envelope.recipient_id,
                    envelope.envelope_type,
                    envelope.current_state,
                    envelope.created_at,
                    envelope.expires_at,
                    envelope.statement,
                    envelope.work_edition_id,
                    envelope.reply_to_envelope_id,
                    1 if envelope.relay_permitted else 0,
                    envelope.visibility,
                ),
            )
            if cur.rowcount == 1:
                self._conn.execute(
                    """
                    INSERT INTO envelope_transitions (envelope_id, state, timestamp, note)
                    VALUES (?, ?, ?, ?)
                    """,
                    (envelope.envelope_id, envelope.current_state, envelope.created_at, initial_note),
                )
                if envelope.technique_payload is not None:
                    self._conn.execute(
                        """
                        INSERT OR REPLACE INTO envelope_attachments (envelope_id, technique_json)
                        VALUES (?, ?)
                        """,
                        (envelope.envelope_id, json.dumps(envelope.technique_payload, sort_keys=True)),
                    )
        stored = self.get_exchange_trace(envelope.envelope_id, public_only=False)
        assert stored is not None
        return stored

    def advance_envelope(
        self,
        envelope_id: str,
        state: EnvelopeState,
        timestamp: str,
        note: str = "",
    ) -> Envelope:
        with self._conn:
            self._conn.execute(
                "UPDATE envelopes SET current_state = ? WHERE envelope_id = ?",
                (state, envelope_id),
            )
            self._conn.execute(
                """
                INSERT INTO envelope_transitions (envelope_id, state, timestamp, note)
                VALUES (?, ?, ?, ?)
                """,
                (envelope_id, state, timestamp, note),
            )
        stored = self.get_exchange_trace(envelope_id, public_only=False)
        assert stored is not None
        return stored

    def record_exclusion_note(self, note: ExclusionNote) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR IGNORE INTO exclusions_noted (
                    exclusion_id, run_id, source_edition_id, omitted_work_id,
                    omitted_edition_id, actor_id, timestamp, reason, visibility
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    note.exclusion_id,
                    note.run_id,
                    note.source_edition_id,
                    note.omitted_work_id,
                    note.omitted_edition_id,
                    note.actor_id,
                    note.timestamp,
                    note.reason,
                    note.visibility,
                ),
            )

    def save_run_config(self, run_id: str, spec_dict: dict[str, Any], created_at: str) -> None:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO run_configs (run_id, spec_json, created_at)
                VALUES (?, ?, ?)
                """,
                (run_id, json.dumps(spec_dict, sort_keys=True), created_at),
            )

    def get_run_config(self, run_id: str) -> dict[str, Any] | None:
        row = self._conn.execute(
            "SELECT spec_json FROM run_configs WHERE run_id = ?",
            (run_id,),
        ).fetchone()
        return json.loads(row["spec_json"]) if row else None

    def record_provider_switch(
        self,
        *,
        switch_id: str,
        run_id: str,
        scope: str,
        old_provider: str | None,
        new_provider: str,
        effective_at: str,
        reason: str = "",
    ) -> dict[str, Any]:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO provider_switches (
                    switch_id, run_id, scope, old_provider, new_provider, effective_at, reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (switch_id, run_id, scope, old_provider, new_provider, effective_at, reason),
            )
        row = self._conn.execute(
            "SELECT * FROM provider_switches WHERE switch_id = ?",
            (switch_id,),
        ).fetchone()
        return dict(row)

    def list_provider_switches(self, run_id: str) -> list[dict[str, Any]]:
        rows = self._conn.execute(
            "SELECT * FROM provider_switches WHERE run_id = ? ORDER BY effective_at ASC, rowid ASC",
            (run_id,),
        ).fetchall()
        return [dict(r) for r in rows]

    def save_commission(self, rec: CommissionRecord) -> CommissionRecord:
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO commission_records (
                    commission_id, run_id, parent_resident_id, status, record_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    rec.commission_id,
                    rec.run_id,
                    rec.parent_resident_id,
                    rec.status,
                    rec.model_dump_json(),
                    rec.created_at,
                ),
            )
        return rec

    def get_commission(self, commission_id: str) -> CommissionRecord | None:
        row = self._conn.execute(
            "SELECT record_json FROM commission_records WHERE commission_id = ?",
            (commission_id,),
        ).fetchone()
        return CommissionRecord.model_validate_json(row["record_json"]) if row else None

    def list_commissions(self, run_id: str) -> list[CommissionRecord]:
        rows = self._conn.execute(
            "SELECT record_json FROM commission_records WHERE run_id = ? ORDER BY created_at ASC, rowid ASC",
            (run_id,),
        ).fetchall()
        return [CommissionRecord.model_validate_json(r["record_json"]) for r in rows]

    def save_edition_artifact(
        self,
        edition_id: str,
        artifact_filename: str | None,
        render_report: P5RenderReport | None,
    ) -> None:
        report_json = render_report.model_dump_json() if render_report is not None else None
        with self._conn:
            self._conn.execute(
                """
                INSERT OR REPLACE INTO edition_artifacts (
                    edition_id, artifact_filename, render_report_json
                ) VALUES (?, ?, ?)
                """,
                (edition_id, artifact_filename, report_json),
            )

    # ------------------------------------------------------------------
    # Read-only public projections
    # ------------------------------------------------------------------

    def get_run(self, run_id: str | None = None) -> RunRecord | None:
        if run_id is not None:
            row = self._conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        else:
            row = self._conn.execute("SELECT * FROM runs LIMIT 1").fetchone()
        if row is None:
            return None
        return RunRecord(**dict(row))

    def get_cohort(self, run_id: str) -> CohortProposal | None:
        row = self._conn.execute("SELECT * FROM cohorts WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            return None
        res_rows = self._conn.execute(
            "SELECT * FROM residents_public WHERE run_id = ? ORDER BY rowid ASC",
            (run_id,),
        ).fetchall()
        residents = [
            ResidentProfile(
                resident_id=r["resident_id"],
                name=r["name"],
                practice=r["practice"],
                disposition_summary=r["disposition_summary"],
                provisional_assumption=r["provisional_assumption"],
                material_scope=r["material_scope"],
                status=r["status"],
            )
            for r in res_rows
        ]
        return CohortProposal(
            question=row["question"],
            duration_seconds=row["duration_seconds"],
            rationale=row["rationale"],
            blind_spot=row["blind_spot"],
            model_id=row["model_id"],
            residents=residents,
        )

    def list_public_events(self, after_seq: int = 0) -> list[ArchiveEvent]:
        rows = self._conn.execute(
            """
            SELECT * FROM events
            WHERE visibility = 'public' AND seq > ?
            ORDER BY seq ASC
            """,
            (after_seq,),
        ).fetchall()
        return [self._row_to_event(r) for r in rows]

    def list_public_works(self) -> list[Work]:
        rows = self._conn.execute(
            "SELECT * FROM works WHERE released_public = 1 ORDER BY created_at ASC"
        ).fetchall()
        return [
            Work(
                work_id=r["work_id"],
                run_id=r["run_id"],
                resident_id=r["resident_id"],
                title=r["title"],
                medium=r["medium"],
                created_at=r["created_at"],
                released_public=bool(r["released_public"]),
            )
            for r in rows
        ]

    def list_public_editions(self) -> list[WorkEdition]:
        rows = self._conn.execute(
            "SELECT * FROM work_editions WHERE released_public = 1 ORDER BY created_at ASC"
        ).fetchall()
        return [self._row_to_edition(r) for r in rows]

    def get_work_edition(self, edition_id: str, public_only: bool = True) -> WorkEdition | None:
        if public_only:
            row = self._conn.execute(
                "SELECT * FROM work_editions WHERE edition_id = ? AND released_public = 1",
                (edition_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM work_editions WHERE edition_id = ?",
                (edition_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_edition(row)

    def list_public_envelopes(self) -> list[Envelope]:
        rows = self._conn.execute(
            "SELECT * FROM envelopes WHERE visibility = 'public' ORDER BY created_at ASC"
        ).fetchall()
        return [self._row_to_envelope(r) for r in rows]

    def list_envelopes_for_recipient(
        self,
        recipient_id: str,
        states: tuple[str, ...] | None = None,
    ) -> list[Envelope]:
        if states:
            placeholders = ", ".join("?" for _ in states)
            rows = self._conn.execute(
                f"""
                SELECT * FROM envelopes
                WHERE recipient_id = ? AND current_state IN ({placeholders})
                ORDER BY created_at ASC
                """,
                (recipient_id, *states),
            ).fetchall()
        else:
            rows = self._conn.execute(
                "SELECT * FROM envelopes WHERE recipient_id = ? ORDER BY created_at ASC",
                (recipient_id,),
            ).fetchall()
        return [self._row_to_envelope(r) for r in rows]

    def get_exchange_trace(self, envelope_id: str, public_only: bool = True) -> Envelope | None:
        if public_only:
            row = self._conn.execute(
                "SELECT * FROM envelopes WHERE envelope_id = ? AND visibility = 'public'",
                (envelope_id,),
            ).fetchone()
        else:
            row = self._conn.execute(
                "SELECT * FROM envelopes WHERE envelope_id = ?",
                (envelope_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_envelope(row)

    def list_public_exclusions(self) -> list[ExclusionNote]:
        rows = self._conn.execute(
            "SELECT * FROM exclusions_noted WHERE visibility = 'public' ORDER BY timestamp ASC"
        ).fetchall()
        return [
            ExclusionNote(
                exclusion_id=r["exclusion_id"],
                run_id=r["run_id"],
                source_edition_id=r["source_edition_id"],
                omitted_work_id=r["omitted_work_id"],
                omitted_edition_id=r["omitted_edition_id"],
                actor_id=r["actor_id"],
                timestamp=r["timestamp"],
                reason=r["reason"],
                visibility=r["visibility"],
            )
            for r in rows
        ]

    def get_resident_public_trail(self, resident_id: str) -> dict[str, Any] | None:
        res_row = self._conn.execute(
            "SELECT * FROM residents_public WHERE resident_id = ?",
            (resident_id,),
        ).fetchone()
        if res_row is None:
            return None
        events = self._conn.execute(
            """
            SELECT * FROM events
            WHERE visibility = 'public' AND actor_id = ?
            ORDER BY seq ASC
            """,
            (resident_id,),
        ).fetchall()
        editions = self._conn.execute(
            """
            SELECT * FROM work_editions
            WHERE released_public = 1 AND resident_id = ?
            ORDER BY created_at ASC
            """,
            (resident_id,),
        ).fetchall()
        envelopes = self._conn.execute(
            """
            SELECT * FROM envelopes
            WHERE visibility = 'public' AND (sender_id = ? OR recipient_id = ?)
            ORDER BY created_at ASC
            """,
            (resident_id, resident_id),
        ).fetchall()
        return {
            "resident": ResidentProfile(
                resident_id=res_row["resident_id"],
                name=res_row["name"],
                practice=res_row["practice"],
                disposition_summary=res_row["disposition_summary"],
                provisional_assumption=res_row["provisional_assumption"],
                material_scope=res_row["material_scope"],
                status=res_row["status"],
            ).model_dump(mode="json"),
            "events": [self._row_to_event(r).model_dump(mode="json") for r in events],
            "editions": [self._row_to_edition(r).model_dump(mode="json") for r in editions],
            "envelopes": [self._row_to_envelope(r).model_dump(mode="json") for r in envelopes],
        }

    def get_public_snapshot(self) -> dict[str, Any]:
        run = self.get_run()
        if run is None:
            raise ValueError(f"No run found in {self.db_path}")
        cohort = self.get_cohort(run.run_id)
        events = self.list_public_events(0)
        return {
            "run": run.model_dump(mode="json"),
            "cohort": cohort.model_dump(mode="json") if cohort is not None else None,
            "works": [w.model_dump(mode="json") for w in self.list_public_works()],
            "editions": [e.model_dump(mode="json") for e in self.list_public_editions()],
            "envelopes": [env.model_dump(mode="json") for env in self.list_public_envelopes()],
            "events": [ev.model_dump(mode="json") for ev in events],
            "exclusions_noted": [x.model_dump(mode="json") for x in self.list_public_exclusions()],
            "provider_switches": self.list_provider_switches(run.run_id),
            "commissions": [c.model_dump(mode="json") for c in self.list_commissions(run.run_id)],
            "last_seq": events[-1].seq if events else 0,
        }

    def get_operator_audit(self) -> dict[str, Any]:
        integrity = self._conn.execute("PRAGMA integrity_check;").fetchone()[0]
        counts = {}
        for table in (
            "runs",
            "cohorts",
            "residents_public",
            "events",
            "works",
            "work_editions",
            "envelopes",
            "envelope_transitions",
            "provider_switches",
            "commissions",
            "exclusions_noted",
        ):
            counts[table] = self._conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        op_events = self._conn.execute(
            "SELECT COUNT(*) FROM events WHERE visibility = 'operator'"
        ).fetchone()[0]
        private_editions = self._conn.execute(
            "SELECT COUNT(*) FROM work_editions WHERE released_public = 0"
        ).fetchone()[0]
        return {
            "db_path": str(self.db_path),
            "integrity_check": integrity,
            "table_counts": counts,
            "operator_only_events": op_events,
            "unreleased_editions": private_editions,
        }

    # ------------------------------------------------------------------
    # Row mappers
    # ------------------------------------------------------------------

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> ArchiveEvent:
        return ArchiveEvent(
            seq=row["seq"],
            event_id=row["event_id"],
            action_id=row["action_id"],
            run_id=row["run_id"],
            timestamp=row["timestamp"],
            elapsed_seconds=row["elapsed_seconds"],
            event_type=row["event_type"],
            actor_id=row["actor_id"],
            visibility=row["visibility"],
            summary=row["summary"],
            payload=json.loads(row["payload_json"]),
        )

    def _row_to_edition(self, row: sqlite3.Row) -> WorkEdition:
        marks_raw = row["marks_json"]
        marks = MarkDocument.model_validate_json(marks_raw) if marks_raw else None
        art_row = self._conn.execute(
            "SELECT artifact_filename, render_report_json FROM edition_artifacts WHERE edition_id = ?",
            (row["edition_id"],),
        ).fetchone()
        artifact_filename = art_row["artifact_filename"] if art_row else None
        render_report = (
            P5RenderReport.model_validate_json(art_row["render_report_json"])
            if (art_row and art_row["render_report_json"])
            else None
        )
        return WorkEdition(
            edition_id=row["edition_id"],
            work_id=row["work_id"],
            run_id=row["run_id"],
            resident_id=row["resident_id"],
            title=row["title"],
            medium=row["medium"],
            version=row["version"],
            created_at=row["created_at"],
            released_public=bool(row["released_public"]),
            text_body=row["text_body"],
            marks=marks,
            parent_edition_ids=json.loads(row["parent_edition_ids_json"]),
            template_id=row["template_id"],
            public_note=row["public_note"],
            content_hash=row["content_hash"],
            artifact_filename=artifact_filename,
            render_report=render_report,
        )

    def _row_to_envelope(self, row: sqlite3.Row) -> Envelope:
        trans_rows = self._conn.execute(
            """
            SELECT state, timestamp, note FROM envelope_transitions
            WHERE envelope_id = ? ORDER BY transition_id ASC
            """,
            (row["envelope_id"],),
        ).fetchall()
        transitions = [
            EnvelopeTransition(state=t["state"], timestamp=t["timestamp"], note=t["note"])
            for t in trans_rows
        ]
        att_row = self._conn.execute(
            "SELECT technique_json FROM envelope_attachments WHERE envelope_id = ?",
            (row["envelope_id"],),
        ).fetchone()
        technique_payload = (
            json.loads(att_row["technique_json"])
            if (att_row and att_row["technique_json"])
            else None
        )
        return Envelope(
            envelope_id=row["envelope_id"],
            run_id=row["run_id"],
            sender_id=row["sender_id"],
            recipient_id=row["recipient_id"],
            envelope_type=row["envelope_type"],
            current_state=row["current_state"],
            created_at=row["created_at"],
            expires_at=row["expires_at"],
            statement=row["statement"],
            work_edition_id=row["work_edition_id"],
            reply_to_envelope_id=row["reply_to_envelope_id"],
            relay_permitted=bool(row["relay_permitted"]),
            visibility=row["visibility"],
            technique_payload=technique_payload,
            transitions=transitions,
        )
