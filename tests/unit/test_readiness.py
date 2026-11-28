from __future__ import annotations

import shutil

from lingbot_env.config import load_environment_config
from lingbot_env.inventory import load_inventory
from lingbot_env.readiness import run_readiness
from tests.conftest import make_inventory, make_source, url_asset


def _fake_gpu(monkeypatch) -> None:
    monkeypatch.setattr(
        "lingbot_env.readiness.gpu_info",
        lambda: {
            "name": "fake",
            "driver_version": "1.0",
            "memory_total_mb": 8192,
            "cuda_available": True,
        },
    )


def test_readiness_checks_mount_writable(workspace, tmp_path, monkeypatch):
    ws, path = workspace
    config = load_environment_config(path)
    inventory = load_inventory(
        make_inventory(ws, [url_asset("sample", make_source(tmp_path))])
    )
    _fake_gpu(monkeypatch)

    checks = {check.id: check for check in run_readiness(config, inventory, offline=True)}
    for key in ("models", "third_party", "data", "results"):
        assert checks[f"mount.{key}"].status == "pass"


def test_readiness_reports_unwritable_mount(workspace, tmp_path, monkeypatch):
    ws, path = workspace
    config = load_environment_config(path)
    inventory = load_inventory(
        make_inventory(ws, [url_asset("sample", make_source(tmp_path))])
    )
    config.paths["models"].write_text("not a directory", encoding="utf-8")
    _fake_gpu(monkeypatch)

    checks = {check.id: check for check in run_readiness(config, inventory, offline=True)}
    check = checks["mount.models"]
    assert check.status == "fail"
    assert check.remediation


def test_readiness_checks_dataset_readable(workspace, tmp_path, monkeypatch):
    ws, path = workspace
    config = load_environment_config(path)
    source = make_source(tmp_path)
    asset = url_asset("ds", source, target="data/ds")
    asset["kind"] = "dataset"
    asset["exception_reason"] = "not available on ModelScope"
    inventory = load_inventory(make_inventory(ws, [asset]))
    shutil.copytree(source, ws / "data" / "ds")
    _fake_gpu(monkeypatch)

    checks = {check.id: check for check in run_readiness(config, inventory, offline=True)}
    assert checks["dataset.ds.readable"].status == "pass"
    assert checks["dataset.ds"].status == "pass"
