"""Environment manifest construction and validation."""

from __future__ import annotations

import json
import os
import secrets
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .errors import ConfigError
from .report import redact

SCHEMA_PATH = Path(__file__).resolve().parent / "schemas" / "manifest.schema.json"
UNKNOWN_DIGEST = "unknown"


def new_run_id(now: float | None = None) -> str:
    stamp = time.strftime("%Y%m%dT%H%M%S", time.gmtime(now))
    suffix = secrets.token_hex(2)
    return f"{stamp}-{suffix}"


def utc_now(now: float | None = None) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(now))


def project_git_commit(start: str | Path) -> str:
    """Resolve the commit of the repository containing *start*, or "unknown"."""
    candidate = Path(start).expanduser().resolve()
    if candidate.is_file():
        candidate = candidate.parent
    for root in (candidate, *candidate.parents):
        if (root / ".git").exists():
            try:
                proc = subprocess.run(
                    ["git", "-C", str(root), "rev-parse", "HEAD"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                )
            except (OSError, subprocess.TimeoutExpired):
                return "unknown"
            commit = proc.stdout.strip()
            return commit if proc.returncode == 0 and commit else "unknown"
    return "unknown"


@dataclass
class ReadinessCheck:
    id: str
    description: str
    status: str
    expected: str
    actual: str
    remediation: str | None = None

    def as_dict(self) -> dict[str, str]:
        data = {
            "id": self.id,
            "description": self.description,
            "status": self.status,
            "expected": self.expected,
            "actual": self.actual,
        }
        if self.remediation:
            data["remediation"] = self.remediation
        return data


@dataclass
class RunManifest:
    run_id: str
    mode: str
    started_at: str
    finished_at: str = ""
    result: str = "failed"
    git_commit: str = "unknown"
    config_digest: str = "unknown"
    seed: int | str | None = None
    container: dict[str, str] = field(default_factory=dict)
    packages: list[dict[str, Any]] = field(default_factory=list)
    assets: list[dict[str, Any]] = field(default_factory=list)
    gpu: dict[str, Any] = field(
        default_factory=lambda: {
            "name": "unknown",
            "driver_version": "unknown",
            "memory_total_mb": 0,
            "cuda_available": False,
        }
    )
    checks: list[dict[str, str]] = field(default_factory=list)
    failure: dict[str, str] | None = None
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        data: dict[str, Any] = {
            "schema_version": "1",
            "run_id": self.run_id,
            "started_at": self.started_at,
            "finished_at": self.finished_at or self.started_at,
            "mode": self.mode,
            "result": self.result,
            "git_commit": self.git_commit,
            "config_digest": self.config_digest,
            "seed": self.seed,
            "container": self.container,
            "packages": self.packages,
            "assets": self.assets,
            "gpu": self.gpu,
            "checks": self.checks,
            "duration_seconds": self.duration_seconds,
        }
        if self.failure is not None:
            data["failure"] = self.failure
        return redact(data)


def validate_manifest(document: dict[str, Any]) -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    errors = sorted(Draft202012Validator(schema).iter_errors(document), key=lambda e: list(e.path))
    if errors:
        lines = []
        for error in errors[:10]:
            location = ".".join(str(p) for p in error.path) or "<root>"
            lines.append(f"{location}: {error.message}")
        raise ConfigError("manifest 不符合 schema:\n  " + "\n  ".join(lines))


def write_manifest(directory: Path, manifest: RunManifest) -> Path:
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    document = manifest.to_dict()
    validate_manifest(document)
    target = directory / "manifest.json"
    tmp = target.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, target)
    return target


def latest_manifest(results_dir: Path) -> Path | None:
    results_dir = Path(results_dir) / "environment"
    if not results_dir.is_dir():
        return None
    candidates = [p for p in results_dir.iterdir() if (p / "manifest.json").is_file()]
    if not candidates:
        return None
    return max(candidates, key=lambda p: p.stat().st_mtime) / "manifest.json"
