"""Command-line entry point for EDDY."""

from __future__ import annotations

import argparse
from pathlib import Path

import uvicorn

from eddy.api.app import create_app
from eddy.config import EddySettings
from eddy.fixtures.rehearsal import DEFAULT_REHEARSAL_RUN_ID, seed_erased_line_rehearsal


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


if __name__ == "__main__":
    main()
