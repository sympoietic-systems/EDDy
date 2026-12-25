# Sympoietic Systems · Residency

Research dossier and runtime implementation for **Sympoietic Systems · Residency**.
Start with the curatorial and technical dossier in [docs/README.md](docs/README.md).

## Repository Layout

```text
docs/          Research dossier, visual protocol, and reference imagery
runtime/       Python runtime (FastAPI, SQLite WAL/FTS5, scheduler, providers)
  src/ssresidency/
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
2. Copy `.env.example` to `.env` and adjust settings for your machine. By default, local development uses `SSR_LLM_MODE=mock`.
3. Run tests:
   ```powershell
   .venv\Scripts\pytest
   ```

## Deploying to Spark

Keep host addresses and SSH details out of this repository. Pass the SSH target via `$env:SPARK_SSH_HOST` (or `-SparkHost`) when deploying a clean commit:

```powershell
$env:SPARK_SSH_HOST = "user@your-spark-host"
pwsh -File scripts/deploy-spark.ps1
```

See `scripts/deploy-spark.ps1` for optional flags (`-RemoteDir`, `-Branch`, `-SkipSync`).
On Spark, store run databases and scratch outputs outside the repo under `D:\Projects\_runs\ssresidency\`.
