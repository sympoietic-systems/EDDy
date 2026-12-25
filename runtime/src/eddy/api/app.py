"""Read-only Exhibition FastAPI app with SSE stream and token-gated operator routes."""

from __future__ import annotations

import asyncio
import json
import re
import secrets
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from eddy.config import EddySettings
from eddy.fixtures.rehearsal import DEFAULT_REHEARSAL_RUN_ID, seed_erased_line_rehearsal
from eddy.media.marks import compare_editions, render_marks_svg
from eddy.orchestrator.launch import CohortFormationError, LaunchSpec, launch_residency
from eddy.providers.registry import build_provider_router
from eddy.scheduler.runner import ResidencyScheduler
from eddy.storage.exhibition_db import ExhibitionStore


class ProviderSwitchPayload(BaseModel):
    scope: str = "default"
    new_provider: str
    reason: str = ""


def _build_router(
    cfg: EddySettings,
    provider_override: str | None = None,
    orchestrator_provider_override: str | None = None,
):
    try:
        return build_provider_router(
            cfg,
            provider_override=provider_override,
            orchestrator_provider_override=orchestrator_provider_override,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _resolve_run_dir(runs_dir: Path, run_id: str) -> Path:
    candidate = (runs_dir / run_id).resolve()
    base = runs_dir.resolve()
    if base not in candidate.parents or not (candidate / "exhibition.db").exists():
        raise HTTPException(status_code=404, detail=f"Run {run_id!r} not found.")
    return candidate


def _format_sse_event(event_id: str, event_type: str, data: dict) -> str:
    payload = json.dumps(data, separators=(",", ":"))
    return f"id: {event_id}\nevent: {event_type}\ndata: {payload}\n\n"


def create_app(settings: EddySettings | None = None) -> FastAPI:
    """Create the EDDY FastAPI application."""
    cfg = settings or EddySettings()
    runs_dir = Path(cfg.runs_dir)

    app = FastAPI(
        title="EDDY — Enacted Dialogue Dynamics",
        version="0.1.0",
        description="Read-only exhibition projection and token-gated operator API.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Operator-Token", "Last-Event-ID"],
    )

    def _require_operator(
        x_operator_token: str | None = Header(default=None, alias="X-Operator-Token"),
    ) -> None:
        if not x_operator_token or not secrets.compare_digest(
            x_operator_token, cfg.operator_token
        ):
            raise HTTPException(status_code=401, detail="Invalid or missing operator token.")

    # ------------------------------------------------------------------
    # Public read-only exhibition endpoints (zero mutation/telemetry)
    # ------------------------------------------------------------------

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok", "service": "eddy"}

    @app.get("/api/runs")
    def list_runs() -> dict[str, list[dict]]:
        if not runs_dir.exists():
            return {"runs": []}
        found: list[dict] = []
        for child in sorted(runs_dir.iterdir()):
            if child.is_dir() and (child / "exhibition.db").exists():
                with ExhibitionStore(child) as store:
                    run = store.get_run()
                    if run is not None:
                        found.append(run.model_dump(mode="json"))
        return {"runs": found}

    @app.get("/api/runs/{run_id}/snapshot")
    def get_snapshot(run_id: str) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            return store.get_public_snapshot()

    @app.get("/api/runs/{run_id}/stream")
    async def stream_events(
        run_id: str,
        request: Request,
        after_seq: int | None = Query(default=None, ge=0),
        once: bool = Query(default=False),
        last_event_id: str | None = Header(default=None, alias="Last-Event-ID"),
    ) -> StreamingResponse:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        cursor = 0
        if after_seq is not None:
            cursor = after_seq
        elif last_event_id and last_event_id.isdigit():
            cursor = int(last_event_id)

        async def _event_gen() -> AsyncIterator[str]:
            nonlocal cursor
            with ExhibitionStore(run_dir) as store:
                run = store.get_run(run_id)
                events = store.list_public_events(cursor)
                for ev in events:
                    cursor = ev.seq
                    yield _format_sse_event(str(ev.seq), "archive_event", ev.model_dump(mode="json"))
                yield f": heartbeat last_seq={cursor}\n\n"
                if once or (run is not None and run.status in ("replay", "closed")):
                    return

            # Live polling tail for active runs
            while not await request.is_disconnected():
                await asyncio.sleep(1.5)
                with ExhibitionStore(run_dir) as store:
                    new_events = store.list_public_events(cursor)
                    for ev in new_events:
                        cursor = ev.seq
                        yield _format_sse_event(
                            str(ev.seq), "archive_event", ev.model_dump(mode="json")
                        )
                    yield f": heartbeat last_seq={cursor}\n\n"
                    run = store.get_run(run_id)
                    if run is not None and run.status in ("replay", "closed"):
                        return

        return StreamingResponse(
            _event_gen(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.get("/api/runs/{run_id}/works/{work_id}/editions/{edition_id}/svg")
    def get_edition_svg(
        run_id: str,
        work_id: str,
        edition_id: str,
        compare_with: str | None = Query(default=None),
    ) -> Response:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            ed = store.get_work_edition(edition_id, public_only=True)
            if ed is None or ed.work_id != work_id:
                raise HTTPException(status_code=404, detail="Public work edition not found.")
            if ed.marks is None:
                raise HTTPException(
                    status_code=400, detail="Edition does not contain structured marks."
                )
            ghost_doc = None
            if compare_with:
                ghost = store.get_work_edition(compare_with, public_only=True)
                if ghost is None or ghost.marks is None:
                    raise HTTPException(
                        status_code=404,
                        detail=f"Comparison edition {compare_with!r} with marks not found.",
                    )
                ghost_doc = ghost.marks
            svg = render_marks_svg(ed.marks, ghost_doc=ghost_doc, title=ed.title)
        return Response(
            content=svg,
            media_type="image/svg+xml",
            headers={
                "Content-Security-Policy": "sandbox",
                "X-Content-Type-Options": "nosniff",
            },
        )

    @app.get("/api/runs/{run_id}/compare")
    def compare(
        run_id: str,
        left: str = Query(...),
        right: str = Query(...),
    ) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            left_ed = store.get_work_edition(left, public_only=True)
            right_ed = store.get_work_edition(right, public_only=True)
            if left_ed is None or right_ed is None:
                raise HTTPException(status_code=404, detail="One or both public editions not found.")
            envelopes = store.list_public_envelopes()
            return compare_editions(left_ed, right_ed, envelopes).model_dump(mode="json")

    @app.get("/api/runs/{run_id}/residents/{resident_id}/trail")
    def get_resident_trail(run_id: str, resident_id: str) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            trail = store.get_resident_public_trail(resident_id)
            if trail is None:
                raise HTTPException(status_code=404, detail=f"Resident {resident_id!r} not found.")
            return trail

    @app.get("/api/runs/{run_id}/exchanges/{envelope_id}")
    def get_exchange(run_id: str, envelope_id: str) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            env = store.get_exchange_trace(envelope_id, public_only=True)
            if env is None:
                raise HTTPException(status_code=404, detail=f"Exchange {envelope_id!r} not found.")
            return env.model_dump(mode="json")

    @app.get("/api/runs/{run_id}/commissions/{commission_id}")
    def get_commission(run_id: str, commission_id: str) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            rec = store.get_commission(commission_id)
            if rec is None or rec.run_id != run_id:
                raise HTTPException(
                    status_code=404, detail=f"Commission {commission_id!r} not found."
                )
            return rec.model_dump(mode="json")

    _safe_artifact_re = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}\.(svg|png)$")

    @app.get("/api/runs/{run_id}/artifacts/{filename}")
    def get_artifact(run_id: str, filename: str) -> Response:
        if not _safe_artifact_re.match(filename):
            raise HTTPException(status_code=400, detail="Invalid artifact filename.")
        run_dir = _resolve_run_dir(runs_dir, run_id)
        art_dir = (run_dir / "artifacts").resolve()
        target = (art_dir / filename).resolve()
        if art_dir not in target.parents or not target.is_file():
            raise HTTPException(status_code=404, detail=f"Artifact {filename!r} not found.")
        media = "image/svg+xml" if filename.endswith(".svg") else "image/png"
        return Response(
            content=target.read_bytes(),
            media_type=media,
            headers={
                "Content-Security-Policy": "sandbox",
                "X-Content-Type-Options": "nosniff",
            },
        )

    # ------------------------------------------------------------------
    # Separate token-gated operator routes
    # ------------------------------------------------------------------

    @app.post("/operator/rehearsal/seed", dependencies=[Depends(_require_operator)])
    def operator_seed_rehearsal(run_id: str = Query(default=DEFAULT_REHEARSAL_RUN_ID)) -> dict:
        run_dir = seed_erased_line_rehearsal(runs_dir, run_id=run_id)
        return {"seeded": True, "run_id": run_id, "run_dir": str(run_dir)}

    @app.get("/operator/runs/{run_id}/audit", dependencies=[Depends(_require_operator)])
    def operator_audit_run(run_id: str) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        with ExhibitionStore(run_dir) as store:
            return store.get_operator_audit()

    @app.post("/operator/runs/launch", dependencies=[Depends(_require_operator)])
    async def operator_launch_run(
        spec: LaunchSpec,
        provider: str | None = Query(default=None),
        orchestrator_provider: str | None = Query(default=None),
        initial_steps: int = Query(default=0, ge=0, le=100),
    ) -> dict:
        router = _build_router(
            cfg,
            provider_override=provider,
            orchestrator_provider_override=orchestrator_provider,
        )
        try:
            result = await launch_residency(runs_dir, spec, router)
        except CohortFormationError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "error": str(exc),
                    "violations": exc.violations,
                    "attempts": exc.attempts,
                },
            ) from exc
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

        outcomes: list[dict] = []
        if initial_steps > 0:
            scheduler = ResidencyScheduler.resume(Path(result.run_dir), router)
            step_results = await scheduler.run_steps(initial_steps)
            outcomes = [o.model_dump(mode="json") for o in step_results]

        return {
            "launch": result.model_dump(mode="json"),
            "steps": outcomes,
        }

    @app.post("/operator/runs/{run_id}/step", dependencies=[Depends(_require_operator)])
    async def operator_step_run(
        run_id: str,
        steps: int = Query(default=1, ge=1, le=100),
        provider: str | None = Query(default=None),
    ) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        router = _build_router(cfg, provider_override=provider)
        scheduler = ResidencyScheduler.resume(run_dir, router)
        outcomes = await scheduler.run_steps(steps)
        with ExhibitionStore(run_dir) as store:
            run = store.get_run(run_id)
            status = run.status if run else "unknown"
        return {
            "run_id": run_id,
            "status": status,
            "steps": [o.model_dump(mode="json") for o in outcomes],
        }

    @app.post("/operator/runs/{run_id}/provider-switch", dependencies=[Depends(_require_operator)])
    def operator_provider_switch(
        run_id: str,
        payload: ProviderSwitchPayload,
    ) -> dict:
        run_dir = _resolve_run_dir(runs_dir, run_id)
        router = _build_router(cfg)
        if payload.new_provider not in router.providers:
            raise HTTPException(
                status_code=400, detail=f"Unknown provider {payload.new_provider!r}."
            )
        with ExhibitionStore(run_dir) as store:
            switch_row = router.record_switch(
                store,
                run_id,
                scope=payload.scope,
                new_provider_id=payload.new_provider,
                reason=payload.reason,
            )
        return {"switched": True, "switch": switch_row}

    # Optional static serving for built monochrome investigation UI (web/dist)
    candidate_dist = cfg.web_dist_dir
    if candidate_dist is None:
        repo_dist = Path(__file__).resolve().parents[4] / "web" / "dist"
        if (repo_dist / "index.html").is_file():
            candidate_dist = repo_dist

    if candidate_dist is not None and (candidate_dist / "index.html").is_file():
        assets_dir = candidate_dist / "assets"
        if assets_dir.is_dir():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="web-assets")

        index_file = candidate_dist / "index.html"

        @app.get("/", include_in_schema=False)
        def serve_index() -> FileResponse:
            return FileResponse(str(index_file), media_type="text/html")

        operator_ui_file = candidate_dist / "operator-ui.html"
        if operator_ui_file.is_file():

            @app.get("/operator-ui", include_in_schema=False)
            def serve_operator_ui() -> FileResponse:
                return FileResponse(str(operator_ui_file), media_type="text/html")

    return app
