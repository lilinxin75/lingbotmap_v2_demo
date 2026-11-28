from __future__ import annotations

import hashlib
from pathlib import Path

import pytest
import yaml

from lingbot_env.integrity import tree_digest
from lingbot_env.manifest import ReadinessCheck


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def make_workspace(tmp_path: Path, free_disk_gb: int = 1) -> tuple[Path, Path]:
    workspace = tmp_path / "ws"
    workspace.mkdir()
    config = {
        "schema_version": "1",
        "container": {
            "name": "cuda12_8_torch_2_9_1_core_dev",
            "image": "registry.example.com/ros2:260209",
            "image_digest": "sha256:" + "a" * 64,
            "workspace": str(workspace),
        },
        "paths": {
            "models": "models",
            "third_party": "third_party",
            "data": "data",
            "results": "results",
            "venv": ".venv",
        },
        "required_packages": [{"name": "pytest", "min_version": "7.0"}],
        "resources": {"min_free_disk_gb": free_disk_gb, "min_gpu_memory_mb": 0},
        "network": {"required_hosts": []},
    }
    config_path = _write(workspace / "config" / "environment.yaml", yaml.safe_dump(config))
    return workspace, config_path


def make_inventory(workspace: Path, assets: list[dict]) -> Path:
    document = {
        "schema_version": "1",
        "defaults": {"model_source": "modelscope"},
        "assets": assets,
    }
    return _write(workspace / "assets" / "inventory.yaml", yaml.safe_dump(document))


def url_asset(asset_id: str, source: Path, target: str = "data/sample") -> dict:
    return {
        "id": asset_id,
        "kind": "other",
        "name": asset_id,
        "source": {"type": "url", "location": f"file://{source}", "revision": "v1"},
        "target": target,
        "checksum": {
            "algo": "sha256",
            "value": tree_digest(source)[len("sha256:") :],
        },
        "license": "MIT",
    }


def make_source(tmp_path: Path, name: str = "source") -> Path:
    source = tmp_path / name
    source.mkdir()
    (source / "a.txt").write_text("alpha", encoding="utf-8")
    (source / "sub").mkdir()
    (source / "sub" / "b.txt").write_text("beta", encoding="utf-8")
    return source


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def workspace(tmp_path):
    return make_workspace(tmp_path)


@pytest.fixture
def fake_preflight():
    def _fn(config, offline=False):
        return (
            [ReadinessCheck("fake.preflight", "fake", "pass", "ok", "ok")],
            {"name": "fake-gpu", "driver_version": "1.0", "memory_total_mb": 8192, "cuda_available": True},
        )

    return _fn


@pytest.fixture
def fake_readiness():
    def _fn(config, inventory, offline=False):
        return [ReadinessCheck("fake.readiness", "fake", "pass", "ok", "ok")]

    return _fn
