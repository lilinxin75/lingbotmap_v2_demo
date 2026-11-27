"""Preflight checks: GPU, disk, mounts, packages and network reachability."""

from __future__ import annotations

import json
import shutil
import socket
import subprocess
import sys
from importlib import metadata
from importlib.metadata import packages_distributions
from pathlib import Path

from packaging.version import InvalidVersion, Version

from .config import EnvironmentConfig
from .manifest import ReadinessCheck

DISTRIBUTION_ALIASES = {"yaml": "PyYAML", "PIL": "Pillow", "cv2": "opencv-python"}


def gpu_info(python: str = sys.executable) -> dict[str, object]:
    script = (
        "import json\n"
        "try:\n"
        "    import torch\n"
        "    available = bool(torch.cuda.is_available())\n"
        "    info = {'cuda_available': available, 'name': 'unknown', 'memory_total_mb': 0}\n"
        "    if available:\n"
        "        props = torch.cuda.get_device_properties(0)\n"
        "        info['name'] = props.name\n"
        "        info['memory_total_mb'] = int(props.total_memory / 1024 / 1024)\n"
        "except Exception as exc:\n"
        "    info = {'cuda_available': False, 'name': 'unknown', 'memory_total_mb': 0, 'error': str(exc)}\n"
        "try:\n"
        "    import subprocess\n"
        "    out = subprocess.run(['nvidia-smi','--query-gpu=driver_version','--format=csv,noheader'],\n"
        "                         capture_output=True, text=True, timeout=10)\n"
        "    info['driver_version'] = out.stdout.strip().splitlines()[0] if out.returncode == 0 and out.stdout.strip() else 'unknown'\n"
        "except Exception:\n"
        "    info['driver_version'] = 'unknown'\n"
        "print(json.dumps(info))\n"
    )
    try:
        proc = subprocess.run([python, "-c", script], capture_output=True, text=True, timeout=60)
        if proc.returncode == 0:
            data = json.loads(proc.stdout.strip().splitlines()[-1])
            return {
                "name": str(data.get("name", "unknown")),
                "driver_version": str(data.get("driver_version", "unknown")),
                "memory_total_mb": int(data.get("memory_total_mb", 0)),
                "cuda_available": bool(data.get("cuda_available", False)),
            }
    except (subprocess.TimeoutExpired, json.JSONDecodeError, IndexError):
        pass
    return {"name": "unknown", "driver_version": "unknown", "memory_total_mb": 0, "cuda_available": False}


def _installed_version(name: str) -> str | None:
    candidates = [name]
    if name in DISTRIBUTION_ALIASES:
        candidates.append(DISTRIBUTION_ALIASES[name])
    candidates.extend(packages_distributions().get(name, []))
    for candidate in candidates:
        try:
            return metadata.version(candidate)
        except metadata.PackageNotFoundError:
            continue
    return None


def _version_at_least(actual: str, minimum: str) -> bool:
    try:
        return Version(actual) >= Version(minimum)
    except InvalidVersion:
        return actual == minimum


def _writable(path: Path) -> tuple[bool, str]:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".write-probe"
        probe.write_text("ok", encoding="utf-8")
        probe.unlink()
        return True, "可写"
    except OSError as exc:
        return False, str(exc)


def _host_reachable(host: str, timeout: float = 3.0) -> bool:
    try:
        with socket.create_connection((host, 443), timeout=timeout):
            return True
    except OSError:
        return False


def run_preflight(config: EnvironmentConfig, offline: bool = False) -> tuple[list[ReadinessCheck], dict[str, object]]:
    checks: list[ReadinessCheck] = []
    gpu = gpu_info()

    checks.append(
        ReadinessCheck(
            "gpu.cuda",
            "计算框架能识别 GPU",
            "pass" if gpu["cuda_available"] else "fail",
            "CUDA 可用",
            f"cuda_available={gpu['cuda_available']}",
            None if gpu["cuda_available"] else "确认容器以 --gpus 启动且驱动正常（nvidia-smi）",
        )
    )
    if config.min_gpu_memory_mb:
        enough = int(gpu["memory_total_mb"]) >= config.min_gpu_memory_mb
        checks.append(
            ReadinessCheck(
                "gpu.memory",
                "GPU 显存满足最低要求",
                "pass" if enough else "fail",
                f"≥ {config.min_gpu_memory_mb} MiB",
                f"{gpu['memory_total_mb']} MiB",
                None if enough else "更换更大显存的 GPU 或调整资产清单",
            )
        )

    disk = shutil.disk_usage(config.workspace)
    free_gb = disk.free / (1024**3)
    enough_disk = free_gb >= config.min_free_disk_gb
    checks.append(
        ReadinessCheck(
            "disk.free",
            "磁盘可用空间满足要求",
            "pass" if enough_disk else "fail",
            f"≥ {config.min_free_disk_gb} GB",
            f"{free_gb:.1f} GB",
            None if enough_disk else "清理磁盘或降低资产体积",
        )
    )

    for key in ("models", "third_party", "data", "results"):
        ok, detail = _writable(config.paths[key])
        checks.append(
            ReadinessCheck(
                f"mount.{key}",
                f"{key} 目录可写",
                "pass" if ok else "fail",
                "可写",
                detail,
                None if ok else f"检查挂载与权限: {config.paths[key]}",
            )
        )

    for expected in config.required_packages:
        actual = _installed_version(expected.name)
        ok = actual is not None and _version_at_least(actual, expected.min_version)
        checks.append(
            ReadinessCheck(
                f"package.{expected.name}",
                f"{expected.name} 版本不低于 {expected.min_version}",
                "pass" if ok else "fail",
                f"≥ {expected.min_version}",
                actual or "未安装",
                None if ok else "使用声明的镜像重建容器，或调整 config 中的基线版本",
            )
        )

    if offline:
        checks.append(
            ReadinessCheck("network", "离线模式不检查网络", "skip", "不检查", "offline")
        )
    else:
        for host in config.required_hosts:
            ok = _host_reachable(host)
            checks.append(
                ReadinessCheck(
                    f"network.{host}",
                    f"可访问 {host}",
                    "pass" if ok else "fail",
                    "TCP 443 可达",
                    "可达" if ok else "不可达",
                    None if ok else "检查网络、代理或改用 --offline（缓存已就绪时）",
                )
            )

    return checks, gpu
