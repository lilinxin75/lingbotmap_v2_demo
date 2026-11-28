from __future__ import annotations

import json

import pytest

from lingbot_env.errors import ConfigError
from lingbot_env.manifest import validate_manifest
from lingbot_env.pipeline import Options, prepare
from tests.integration.test_prepare_first_run import setup_project


def test_success_manifest_matches_schema(tmp_path, fake_preflight, fake_readiness):
    workspace, config, inventory = setup_project(tmp_path)
    manifest, run_dir = prepare(
        config,
        inventory,
        workspace / "requirements.lock",
        workspace / "assets" / "inventory.lock.json",
        Options(install_dependencies=False, verify_identity=False),
        preflight_fn=fake_preflight,
        readiness_fn=fake_readiness,
    )
    document = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    validate_manifest(document)
    assert set(
        ["run_id", "started_at", "finished_at", "mode", "result", "git_commit", "config_digest", "seed", "container", "packages", "assets", "gpu", "checks", "duration_seconds"]
    ) <= set(document)
    assert document["git_commit"] == "unknown" or len(document["git_commit"]) >= 7
    assert document["config_digest"].startswith("sha256:")
    assert document["seed"] is None


def test_invalid_result_is_rejected():
    document = {
        "schema_version": "1",
        "run_id": "20261127T000000-abcd",
        "started_at": "2026-11-27T00:00:00Z",
        "finished_at": "2026-11-27T00:00:01Z",
        "mode": "online",
        "result": "weird",
        "git_commit": "unknown",
        "config_digest": "sha256:" + "a" * 64,
        "seed": None,
        "container": {
            "name": "c",
            "image_ref": "i",
            "image_digest": "unknown",
            "workspace": "/w",
        },
        "packages": [],
        "assets": [],
        "gpu": {"name": "g", "driver_version": "1", "memory_total_mb": 0, "cuda_available": False},
        "checks": [],
        "duration_seconds": 1.0,
    }
    with pytest.raises(ConfigError):
        validate_manifest(document)
