"""Isolated subprocess sandbox for resident-authored p5.js sketches.

Security boundaries:
- Static pre-flight guard rejects network, filesystem, process, and dynamic eval patterns.
- Executes inside a fresh ``node --permission`` subprocess with stripped environment
  (zero EDDY_* or API secrets), bounded stdin/stdout, and a hard wall-clock timeout.
- Runner evaluates user code inside a ``vm.createContext`` with ``codeGeneration`` disabled,
  exposing only deterministic monochrome 2D drawing primitives and returning inert SVG.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import time
from pathlib import Path

from eddy.models import P5RenderReport

_RUNNER_PATH = Path(__file__).resolve().parent / "p5_lite_runner.mjs"
_MAX_SOURCE_BYTES = 65536
_MAX_STDOUT_BYTES = 2 * 1024 * 1024

_FORBIDDEN_PATTERNS: list[tuple[str, str]] = [
    (r"\bfetch\s*\(", "network API (fetch)"),
    (r"\bXMLHttpRequest\b", "network API (XMLHttpRequest)"),
    (r"\bWebSocket\b", "network API (WebSocket)"),
    (r"\brequire\s*\(", "module loader (require)"),
    (r"\bimport\s*\(", "dynamic import"),
    (r"\bimport\s+[\w{*'\" ]", "static import"),
    (r"\bprocess\b", "host process global"),
    (r"\bchild_process\b", "child_process module"),
    (r"\bglobalThis\b", "globalThis escape"),
    (r"\bFunction\s*\(", "Function constructor"),
    (r"\beval\s*\(", "eval"),
    (r"constructor\s*\.\s*constructor", "prototype escape"),
    (r"\bdocument\s*\.", "DOM access"),
    (r"\bwindow\s*\.", "window access"),
]


def validate_p5_source(source: str) -> list[str]:
    """Static pre-flight check rejecting empty, oversized, or forbidden sketch code."""
    violations: list[str] = []
    if not source or not source.strip():
        violations.append("Sketch source must be non-empty.")
        return violations
    if len(source.encode("utf-8")) > _MAX_SOURCE_BYTES:
        violations.append(f"Sketch source exceeds {_MAX_SOURCE_BYTES} bytes.")
    for pattern, label in _FORBIDDEN_PATTERNS:
        if re.search(pattern, source):
            violations.append(f"Forbidden pattern detected: {label}.")
    return violations


def _minimal_env() -> dict[str, str]:
    env: dict[str, str] = {}
    for key in ("PATH", "SystemRoot", "SYSTEMROOT", "WINDIR", "TEMP", "TMP"):
        if key in os.environ:
            env[key] = os.environ[key]
    return env


def render_p5_sketch(
    source: str,
    *,
    out_dir: Path,
    render_id: str,
    width: int = 800,
    height: int = 500,
    seed: int = 42,
    timeout_seconds: float = 5.0,
) -> P5RenderReport:
    """Render a resident's p5-compatible sketch inside an isolated Node permission sandbox."""
    source_hash = hashlib.sha256(source.encode("utf-8")).hexdigest()
    violations = validate_p5_source(source)
    if violations:
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error="; ".join(violations),
        )

    payload = json.dumps(
        {
            "source": source,
            "width": width,
            "height": height,
            "seed": seed,
            "maxPrimitives": 4000,
        }
    ).encode("utf-8")

    cmd = ["node", "--permission", str(_RUNNER_PATH)]
    t0 = time.perf_counter()
    try:
        proc = subprocess.run(
            cmd,
            input=payload,
            capture_output=True,
            env=_minimal_env(),
            timeout=timeout_seconds,
            check=False,
        )
    except subprocess.TimeoutExpired:
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error=f"Sketch render timed out after {timeout_seconds:.1f}s.",
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
    except OSError as exc:
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error=f"Failed to launch sandbox runner: {exc}",
            duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    duration_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    stdout_bytes = proc.stdout[:_MAX_STDOUT_BYTES]
    stdout_text = stdout_bytes.decode("utf-8", errors="replace")
    stderr_text = proc.stderr[:4096].decode("utf-8", errors="replace")

    if len(proc.stdout) > _MAX_STDOUT_BYTES:
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error="Sandbox output exceeded maximum size.",
            stderr=stderr_text,
            duration_ms=duration_ms,
        )

    try:
        parsed = json.loads(stdout_text)
    except json.JSONDecodeError:
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error=f"Invalid sandbox response (exit={proc.returncode}).",
            stdout=stdout_text[:512],
            stderr=stderr_text,
            duration_ms=duration_ms,
        )

    if not parsed.get("ok"):
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error=str(parsed.get("error") or "Sketch execution failed."),
            stderr=stderr_text,
            duration_ms=duration_ms,
        )

    svg = str(parsed.get("svg") or "")
    if "<script" in svg.lower():
        return P5RenderReport(
            ok=False,
            render_id=render_id,
            source_hash=source_hash,
            width=width,
            height=height,
            seed=seed,
            error="Sandbox rejected unsafe SVG containing <script>.",
            duration_ms=duration_ms,
        )

    safe_name = f"{re.sub(r'[^a-zA-Z0-9._-]', '_', render_id)}.svg"
    out_path = Path(out_dir)
    out_path.mkdir(parents=True, exist_ok=True)
    (out_path / safe_name).write_text(svg, encoding="utf-8")

    return P5RenderReport(
        ok=True,
        render_id=render_id,
        source_hash=source_hash,
        width=width,
        height=height,
        seed=seed,
        artifact_filename=safe_name,
        metrics=dict(parsed.get("metrics") or {}),
        stderr=stderr_text,
        duration_ms=duration_ms,
    )
