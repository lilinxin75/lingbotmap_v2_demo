from __future__ import annotations

import json

import pytest

from lingbot_env.errors import LingbotError
from lingbot_env.pipeline import Options, prepare, verify
from tests.integration.test_prepare_first_run import setup_project


def test_modified_asset_is_detected(tmp_path, fake_preflight, fake_readiness):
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

    target = workspace / "data" / "sample" / "a.txt"
    target.write_text("tampered", encoding="utf-8")

    with pytest.raises(LingbotError) as excinfo:
        verify(
            config,
            inventory,
            workspace / "requirements.lock",
            lock,
            Options(verify_identity=False),
            readiness_fn=fake_readiness,
        )
    failure = excinfo.value.failure
    assert failure.step == "asset.sample"
    assert failure.expected.startswith("sha256:")

    manifest_path = getattr(excinfo.value, "manifest_path")
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert document["result"] == "failed"
    assert document["failure"]["step"] == "asset.sample"
