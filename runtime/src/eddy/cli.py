"""Command-line entry point for EDDY."""

from __future__ import annotations

import argparse
import asyncio
import json
from pathlib import Path

import uvicorn

from eddy.api.app import create_app
from eddy.collections.store import collection_to_launch_items, load_collection
from eddy.config import EddySettings
from eddy.export.static_bundle import export_static_replay
from eddy.fixtures.rehearsal import DEFAULT_REHEARSAL_RUN_ID, seed_erased_line_rehearsal
from eddy.orchestrator.launch import LaunchSpec, launch_residency
from eddy.providers.registry import ALL_PROVIDER_IDS, build_adapter, build_provider_router
from eddy.scheduler.runner import ResidencyScheduler


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="eddy", description="EDDY runtime & archive CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    seed_p = sub.add_parser("seed-rehearsal", help="Seed the Stage 1 erased-line rehearsal run.")
    seed_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")
    seed_p.add_argument("--run-id", default=DEFAULT_REHEARSAL_RUN_ID, help="Target run ID.")

    serve_p = sub.add_parser("serve", help="Run the read-only exhibition and operator API.")
    serve_p.add_argument("--host", default=None, help="Override EDDY_HOST.")
    serve_p.add_argument("--port", type=int, default=None, help="Override EDDY_PORT.")
    serve_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")

    launch_p = sub.add_parser(
        "launch", help="Spawn a new residency via the orchestrator LLM and optionally step turns."
    )
    launch_p.add_argument("--question", required=True, help="Curatorial invitation question.")
    launch_p.add_argument("--duration", type=int, default=3600, help="Run duration in seconds.")
    launch_p.add_argument("--min-residents", type=int, default=2)
    launch_p.add_argument("--max-residents", type=int, default=4)
    launch_p.add_argument(
        "--condition", choices=("contact", "isolated", "solo"), default="contact"
    )
    launch_p.add_argument("--collection", type=Path, default=None, help="Local JSON source collection.")
    launch_p.add_argument("--provider", choices=ALL_PROVIDER_IDS, default=None)
    launch_p.add_argument(
        "--orchestrator-provider",
        choices=ALL_PROVIDER_IDS,
        default=None,
        help="Override provider used once for launch cohort formation.",
    )
    launch_p.add_argument(
        "--data-classification",
        choices=("local_only", "cloud_eligible"),
        default="local_only",
        help="Required to be cloud_eligible when routing to nvidia/openrouter/sokaris.",
    )
    launch_p.add_argument("--steps", type=int, default=0, help="Initial turns to execute.")
    launch_p.add_argument("--run-id", default=None, help="Optional explicit run ID.")
    launch_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")

    step_p = sub.add_parser("step", help="Resume an existing residency and execute turns.")
    step_p.add_argument("--run-id", required=True)
    step_p.add_argument("--steps", type=int, default=4)
    step_p.add_argument("--max-tokens", type=int, default=None, help="Override max output tokens per turn.")
    step_p.add_argument("--provider", choices=ALL_PROVIDER_IDS, default=None)
    step_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")

    run_p = sub.add_parser(
        "run", help="Run an existing residency autonomously on a paced clock until deadline or stop."
    )
    run_p.add_argument("--run-id", required=True)
    run_p.add_argument("--interval", type=float, default=5.0, help="Seconds between turns.")
    run_p.add_argument("--max-steps", type=int, default=None, help="Optional step cap.")
    run_p.add_argument("--provider", choices=ALL_PROVIDER_IDS, default=None)
    run_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")

    export_p = sub.add_parser("export", help="Export a dated static replay bundle (public only).")
    export_p.add_argument("--run-id", required=True)
    export_p.add_argument("--out-dir", type=Path, default=Path("./exports"))
    export_p.add_argument("--runs-dir", type=Path, default=None, help="Override EDDY_RUNS_DIR.")

    probe_p = sub.add_parser(
        "probe-llm", help="Check connectivity and models for a configured provider."
    )
    probe_p.add_argument(
        "--provider",
        choices=ALL_PROVIDER_IDS,
        default=None,
        help="Provider to probe (defaults to EDDY_LLM_MODE).",
    )
    probe_p.add_argument("--base-url", default=None, help="Override provider base URL.")

    args = parser.parse_args(argv)
    settings = EddySettings()

    if args.command == "seed-rehearsal":
        target = args.runs_dir if args.runs_dir is not None else settings.runs_dir
        run_dir = seed_erased_line_rehearsal(target, run_id=args.run_id)
        print(f"Seeded rehearsal run '{args.run_id}' at {run_dir}")
        return

    if args.command == "serve":
        if args.runs_dir is not None:
            settings = settings.model_copy(update={"runs_dir": args.runs_dir})
        host = args.host or settings.host
        port = args.port or settings.port
        app = create_app(settings)
        uvicorn.run(app, host=host, port=port)
        return

    if args.command == "launch":
        target = args.runs_dir if args.runs_dir is not None else settings.runs_dir
        router = build_provider_router(
            settings,
            provider_override=args.provider,
            orchestrator_provider_override=args.orchestrator_provider,
        )
        collection_items: list[dict[str, str]] = []
        collection_path_str: str | None = None
        if args.collection is not None:
            col = load_collection(args.collection)
            collection_items = collection_to_launch_items(col)
            collection_path_str = str(args.collection.resolve())

        spec = LaunchSpec(
            question=args.question,
            duration_seconds=args.duration,
            min_residents=args.min_residents,
            max_residents=args.max_residents,
            condition=args.condition,
            data_classification=args.data_classification,
            collection_items=collection_items,
            collection_path=collection_path_str,
            run_id=args.run_id,
        )

        async def _run_launch() -> None:
            res = await launch_residency(target, spec, router)
            print(f"Launched run '{res.run_id}' at {res.run_dir}")
            print(
                f"Cohort ({len(res.cohort.residents)} residents via {res.provider_id}/{res.model_id}, "
                f"attempts={res.formation_attempts}):"
            )
            for r in res.cohort.residents:
                print(f"  - {r.resident_id} ({r.name}): {r.practice}")
            print(f"Blind spot: {res.cohort.blind_spot}")
            if args.steps > 0:
                sched = ResidencyScheduler.resume(Path(res.run_dir), router)
                outcomes = await sched.run_steps(args.steps)
                print(f"Executed {len(outcomes)} turn(s):")
                for o in outcomes:
                    status = "OK" if o.accepted else "REJECTED"
                    print(f"  [W{o.wave} T{o.turn_index} {status}] {o.summary}")

        asyncio.run(_run_launch())
        return

    if args.command == "step":
        target = args.runs_dir if args.runs_dir is not None else settings.runs_dir
        run_dir = Path(target) / args.run_id
        router = build_provider_router(settings, provider_override=args.provider)

        async def _run_step() -> None:
            sched = ResidencyScheduler.resume(run_dir, router)
            outcomes = await sched.run_steps(args.steps, max_tokens_override=args.max_tokens)
            print(f"Executed {len(outcomes)} turn(s) in '{args.run_id}':")
            for o in outcomes:
                status = "OK" if o.accepted else "REJECTED"
                print(f"  [W{o.wave} T{o.turn_index} {status}] {o.summary}")

        asyncio.run(_run_step())
        return

    if args.command == "run":
        target = args.runs_dir if args.runs_dir is not None else settings.runs_dir
        run_dir = Path(target) / args.run_id
        router = build_provider_router(settings, provider_override=args.provider)

        async def _run_auto() -> None:
            sched = ResidencyScheduler.resume(run_dir, router)
            outcomes = await sched.run_autonomous(
                interval_seconds=args.interval,
                max_steps=args.max_steps,
            )
            print(f"Autonomous run finished ({len(outcomes)} turn(s)) for '{args.run_id}'.")

        try:
            asyncio.run(_run_auto())
        except KeyboardInterrupt:
            print(f"Interrupted autonomous run '{args.run_id}'. State checkpointed cleanly.")
        return

    if args.command == "export":
        target = args.runs_dir if args.runs_dir is not None else settings.runs_dir
        bundle_dir = export_static_replay(Path(target) / args.run_id, args.out_dir)
        print(f"Exported static replay bundle to {bundle_dir}")
        return

    if args.command == "probe-llm":
        provider_id = args.provider or settings.llm_mode
        adapter = build_adapter(
            settings,
            provider_id,
            base_url_override=args.base_url,
        )
        result = asyncio.run(adapter.healthcheck())
        print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
