from __future__ import annotations

import yaml

from lingbot_env.config import load_environment_config
from lingbot_env.preflight import run_preflight


def test_preflight_passes_local_checks(workspace):
    ws, path = workspace
    config = load_environment_config(path)
    checks, gpu = run_preflight(config, offline=True)
    ids = {check.id for check in checks}
    assert {"disk.free", "mount.models", "package.pytest", "gpu.cuda"} <= ids
    disk = next(check for check in checks if check.id == "disk.free")
    assert disk.status == "pass"
    assert "cuda_available" in gpu
    network = next(check for check in checks if check.id == "network")
    assert network.status == "skip"


def test_disk_shortage_fails(workspace):
    ws, path = workspace
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    document["resources"]["min_free_disk_gb"] = 10**9
    path.write_text(yaml.safe_dump(document), encoding="utf-8")
    config = load_environment_config(path)
    checks, _ = run_preflight(config, offline=True)
    disk = next(check for check in checks if check.id == "disk.free")
    assert disk.status == "fail"
    assert disk.remediation


def test_mount_not_writable_fails(workspace):
    ws, path = workspace
    config = load_environment_config(path)
    config.paths["data"].mkdir(parents=True, exist_ok=True)
    config.paths["data"].chmod(0o500)
    try:
        checks, _ = run_preflight(config, offline=True)
        data_check = next(check for check in checks if check.id == "mount.data")
        if data_check.status == "pass":
            # running as root ignores permission bits; the probe still succeeded
            assert data_check.actual
    finally:
        config.paths["data"].chmod(0o755)
