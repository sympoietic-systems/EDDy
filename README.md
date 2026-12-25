# EDDY — Enacted Dialogue Dynamics

Autonomous sympoietic residency runtime, dual-archive provenance store, and read-only investigation interface (conceived in the Sympoietic Systems · Residency dossier).
Start with the curatorial and technical dossier in [docs/README.md](docs/README.md).

## Repository Layout

```text
docs/          Research dossier, visual protocol, and reference imagery
runtime/       Python runtime (FastAPI, SQLite WAL/FTS5, scheduler, providers)
  src/eddy/
  tests/
web/           Read-only monochrome investigation UI (planned)
collections/   Bounded local source collections for residency trials
scripts/       Host-agnostic deployment and maintenance helpers
```

Runtime state (`runs/`, `*.db*`), virtual environments (`.venv/`), and secrets (`.env`) stay outside Git.

## Local Development

1. Create an isolated environment and install dependencies:
   ```powershell
   uv venv .venv
   uv pip install --python .venv\Scripts\python.exe -e ".[dev]"
   ```
2. Copy `.env.example` to `.env` and adjust settings for your machine. By default, local development uses `EDDY_LLM_MODE=mock`. See [docs/13-provider-and-model-catalog.md](docs/13-provider-and-model-catalog.md) for modular provider switching (`nvidia`, `openrouter`, `sokaris`), live probe results, and orchestrator/resident split configuration.
3. Run tests:
   ```powershell
   .venv\Scripts\pytest
   ```

## Git Remote & Spark Deployment

The primary remote is `origin` (`https://github.com/sympoietic-systems/EDDY.git`). Push feature/chore branches to `origin`, then pull on Spark—or deploy any clean committed branch directly via `git bundle` over SCP.

Keep host addresses and SSH details out of this repository. Pass the SSH target via `$env:SPARK_SSH_HOST` (or `-SparkHost`):

```powershell
$env:SPARK_SSH_HOST = "user@your-spark-host"
pwsh -File scripts/deploy-spark.ps1
```

See `scripts/deploy-spark.ps1` for optional flags (`-RemoteDir`, `-Branch`, `-SkipSync`).
On Spark, clone/deploy to `D:\Projects\EDDY` and store run databases and scratch outputs outside the repo under `D:\Projects\_runs\eddy\`.
