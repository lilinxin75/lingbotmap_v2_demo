from __future__ import annotations

import hashlib

import pytest
import yaml

from lingbot_env.config import load_environment_config
from lingbot_env.errors import ConfigError


def test_loads_valid_config(workspace):
    ws, path = workspace
    config = load_environment_config(path)
    assert config.container_name == "cuda12_8_torch_2_9_1_core_dev"
    assert config.paths["models"] == ws / "models"
    assert config.required_packages[0].name == "pytest"
    assert config.config_path == path.resolve()
    assert config.config_digest == (
        "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()
    )


def test_missing_field_raises(workspace):
    ws, path = workspace
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    del document["resources"]
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_environment_config(path)


def test_latest_tag_rejected(workspace):
    ws, path = workspace
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["container"]["image"] = "registry.example.com/ros2:latest"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_environment_config(path)


def test_invalid_digest_rejected(workspace):
    ws, path = workspace
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["container"]["image_digest"] = "deadbeef"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_environment_config(path)


def test_path_escape_rejected(workspace):
    ws, path = workspace
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["paths"]["models"] = "../outside"
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(ConfigError):
        load_environment_config(path)
