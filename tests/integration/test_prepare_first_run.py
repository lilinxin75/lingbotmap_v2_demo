from __future__ import annotations

import json

from lingbot_env.config import load_environment_config
from lingbot_env.inventory import load_inventory
from lingbot_env.manifest import validate_manifest
from lingbot_env.pipeline import Options, prepare
from tests.conftest import make_inventory, make_source, make_workspace, url_asset


def setup_project(tmp_path):
    workspace, config_path = make_workspace(tmp_path)
    source = make_source(tmp_path)
    inventory_path = make_inventory(workspace, [url_asset("sample", source)])
    config = load_environment_config(config_path)
    inventory = load_inventory(inventory_path)
    return workspace, config, inventory


def test_first_run_success(tmp_path, fake_preflight, fake_readiness):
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
    assert manifest.result == "success"
    assert (workspace / "data" / "sample" / "a.txt").read_text(encoding="utf-8") == "alpha"
    manifest_path = run_dir / "manifest.json"
    validate_manifest(json.loads(manifest_path.read_text(encoding="utf-8")))
    lock = json.loads((workspace / "assets" / "inventory.lock.json").read_text(encoding="utf-8"))
    assert "sample" in lock["entries"]
