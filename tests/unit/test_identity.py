from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from lingbot_env.config import load_environment_config
from lingbot_env.errors import LingbotError
from lingbot_env.identity import verify_container
from tests.conftest import make_workspace


def _completed(command, stdout=""):
    return subprocess.CompletedProcess(command, 0, stdout, "")


def test_identity_match(workspace, tmp_path):
    if not Path("/.dockerenv").exists():
        pytest.skip("not running inside a container")
    ws, config_path = workspace
    config = load_environment_config(config_path)

    def runner(command):
        if command[:2] == ["docker", "inspect"]:
            fmt = command[command.index("--format") + 1]
            if fmt == "{{.Name}}":
                return _completed(command, "/" + config.container_name)
            return _completed(command, config.container_image)
        if command[:3] == ["docker", "image", "inspect"]:
            return _completed(command, "sha256:" + "a" * 64)
        return _completed(command, "")

    info = verify_container(config, runner=runner)
    assert info["name"] == config.container_name
    assert info["image_digest"].startswith("sha256:")


def test_identity_digest_mismatch_fails(workspace):
    if not Path("/.dockerenv").exists():
        pytest.skip("not running inside a container")
    ws, config_path = workspace
    config = load_environment_config(config_path)

    def runner(command):
        if command[:2] == ["docker", "inspect"]:
            fmt = command[command.index("--format") + 1]
            if fmt == "{{.Name}}":
                return _completed(command, "/" + config.container_name)
            return _completed(command, config.container_image)
        if command[:3] == ["docker", "image", "inspect"]:
            return _completed(command, "sha256:" + "b" * 64)
        return _completed(command, "")

    with pytest.raises(LingbotError) as excinfo:
        verify_container(config, runner=runner)
    assert "digest" in excinfo.value.failure.expected


def test_identity_mismatch_fails_closed(workspace):
    if not Path("/.dockerenv").exists():
        pytest.skip("not running inside a container")
    ws, config_path = workspace
    config = load_environment_config(config_path)

    def runner(command):
        if command[:2] == ["docker", "inspect"]:
            fmt = command[command.index("--format") + 1]
            return _completed(command, "/wrong-name" if fmt == "{{.Name}}" else config.container_image)
        return _completed(command, "sha256:" + "a" * 64)

    with pytest.raises(LingbotError) as excinfo:
        verify_container(config, runner=runner)
    assert excinfo.value.failure.step == "identity"
