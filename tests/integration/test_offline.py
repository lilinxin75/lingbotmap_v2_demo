from __future__ import annotations

import json

import pytest

from lingbot_env.errors import LingbotError
from lingbot_env.manifest import validate_manifest
from lingbot_env.pipeline import Options, prepare
from tests.integration.test_prepare_first_run import setup_project


def test_offline_missing_asset_fails_with_manifest(tmp_path, fake_preflight, fake_readiness):
    workspace, config, inventory = setup_project(tmp_path)
    options = Options(offline=True, install_dependencies=False, verify_identity=False)
    with pytest.raises(LingbotError) as excinfo:
        prepare(
            config,
            inventory,
            workspace / "requirements.lock",
            workspace / "assets" / "inventory.lock.json",
            options,
            preflight_fn=fake_preflight,
            readiness_fn=fake_readiness,
        )
    manifest_path = getattr(excinfo.value, "manifest_path")
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert document["result"] == "failed"
    assert document["mode"] == "offline"
    assert "sample" in document["failure"]["step"]
    validate_manifest(document)


def test_offline_after_success_passes(tmp_path, fake_preflight, fake_readiness):
    workspace, config, inventory = setup_project(tmp_path)
    lock = workspace / "assets" / "inventory.lock.json"
    prepare(
        config,
        inventory,
        workspace / "requirements.lock",
        lock,
        Options(install_dependencies=False, verify_identity=False),
        preflight_fn=fake_preflight,
        readiness_fn=fake_readiness,
    )
    manifest, _ = prepare(
        config,
        inventory,
        workspace / "requirements.lock",
        lock,
        Options(offline=True, install_dependencies=False, verify_identity=False),
        preflight_fn=fake_preflight,
        readiness_fn=fake_readiness,
    )
    assert manifest.result == "success"
    assert manifest.mode == "offline"
