from __future__ import annotations

import json

import pytest

from lingbot_env.pipeline import Options, prepare
from tests.integration.test_prepare_first_run import setup_project


def test_rerun_skips_fetch(tmp_path, fake_preflight, fake_readiness, monkeypatch):
    workspace, config, inventory = setup_project(tmp_path)
    arguments = (
        config,
        inventory,
        workspace / "requirements.lock",
        workspace / "assets" / "inventory.lock.json",
        Options(install_dependencies=False, verify_identity=False),
    )
    prepare(*arguments, preflight_fn=fake_preflight, readiness_fn=fake_readiness)

    def fail_fetch(*args, **kwargs):
        raise AssertionError("ensure_asset must not be called on an idempotent rerun")

    monkeypatch.setattr("lingbot_env.pipeline.ensure_asset", fail_fetch)
    manifest, run_dir = prepare(*arguments, preflight_fn=fake_preflight, readiness_fn=fake_readiness)
    assert manifest.result == "success"
    assert manifest.assets[0]["status"] == "verified"
    document = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert document["result"] == "success"
