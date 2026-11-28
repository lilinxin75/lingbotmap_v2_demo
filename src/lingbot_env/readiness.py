"""Readiness checks proving the environment is usable."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from .config import EnvironmentConfig
from .errors import LingbotError
from .integrity import (
    parse_sha256sums,
    sha256_file,
    tree_digest,
    verify_upstream_checksums,
)
from .inventory import AssetInventory, AssetEntry
from .manifest import ReadinessCheck
from .packaging import _venv_python
from .preflight import _writable, gpu_info


def _python(config: EnvironmentConfig) -> Path:
    candidate = _venv_python(config.paths["venv"])
    return candidate if candidate.exists() else Path(sys.executable)


def _import_check(python: Path, module: str, extra_path: Path | None = None) -> tuple[bool, str]:
    code = "import importlib, sys; importlib.import_module(sys.argv[1]); print('ok')"
    command = [str(python), "-c", code, module]
    env = None
    if extra_path is not None:
        import os

        env = dict(os.environ)
        env["PYTHONPATH"] = str(extra_path) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=120, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    if proc.returncode == 0:
        return True, "导入成功"
    detail = (proc.stderr or proc.stdout or "").strip().splitlines()
    return False, detail[-1] if detail else f"退出码 {proc.returncode}"


def _readable(path: Path) -> tuple[bool, str]:
    try:
        if path.is_dir():
            next(iter(path.iterdir()), None)
        else:
            with path.open("rb") as handle:
                handle.read(1)
        return True, "可读"
    except OSError as exc:
        return False, str(exc)


def _check_model_checksum(entry: AssetEntry, target: Path) -> ReadinessCheck:
    try:
        sums = target / "SHA256SUMS"
        if sums.is_file():
            expected = parse_sha256sums(sums)
            if entry.checksum and entry.checksum["value"] not in expected.values():
                raise LingbotError(
                    f"readiness:{entry.id}",
                    "清单校验值出现在上游 SHA256SUMS 中",
                    entry.checksum["value"],
                    "核对资产清单 checksum",
                )
            results = verify_upstream_checksums(target)
            bad = [name for name, ok in results if not ok]
            if bad:
                raise LingbotError(
                    f"readiness:{entry.id}",
                    "全部文件校验通过",
                    f"失败文件: {', '.join(bad)}",
                    "删除该资产后重新获取",
                )
            return ReadinessCheck(
                f"{entry.kind}.{entry.id}", "资产校验通过", "pass", "SHA-256 一致", f"{len(results)} 个文件"
            )
        if entry.checksum:
            if target.is_file():
                actual = sha256_file(target)
            elif target.is_dir():
                actual = tree_digest(target)[len("sha256:") :]
            else:
                actual = None
            ok = actual == entry.checksum["value"]
            return ReadinessCheck(
                f"{entry.kind}.{entry.id}",
                "资产校验通过",
                "pass" if ok else "fail",
                entry.checksum["value"],
                "一致" if ok else (actual or "不存在"),
                None if ok else "删除后重新获取",
            )
        raise LingbotError(
            f"readiness:{entry.id}",
            "存在可校验的文件或 SHA256SUMS",
            "未找到校验依据",
            "补充上游校验文件或在清单登记 checksum",
        )
    except LingbotError as exc:
        return ReadinessCheck(
            f"{entry.kind}.{entry.id}",
            "资产校验通过",
            "fail",
            exc.failure.expected,
            exc.failure.actual,
            exc.failure.remediation,
        )


def run_readiness(
    config: EnvironmentConfig,
    inventory: AssetInventory,
    offline: bool = True,
) -> list[ReadinessCheck]:
    checks: list[ReadinessCheck] = []
    python = _python(config)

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

    for module in ("einops", "flashinfer"):
        ok, detail = _import_check(python, module)
        checks.append(
            ReadinessCheck(
                f"import.{module}",
                f"可导入 {module}",
                "pass" if ok else "fail",
                "导入成功",
                detail,
                None if ok else f"安装 {module} 后重试",
            )
        )

    code_assets = [a for a in inventory.assets if a.kind == "code"]
    for entry in code_assets:
        target = config.target(entry.target)
        if not target.is_dir():
            checks.append(
                ReadinessCheck(
                    f"code.{entry.id}",
                    "代码目录存在",
                    "fail",
                    str(target),
                    "不存在",
                    "执行 prepare 获取代码",
                )
            )
            continue
        package = "lingbot_map2"
        ok, detail = _import_check(python, package, extra_path=target)
        checks.append(
            ReadinessCheck(
                f"code.{entry.id}",
                f"可导入 {package}",
                "pass" if ok else "fail",
                "导入成功",
                detail,
                None if ok else "检查代码依赖与 PYTHONPATH",
            )
        )

    gpu = gpu_info()
    checks.append(
        ReadinessCheck(
            "gpu.cuda",
            "计算框架能识别 GPU",
            "pass" if gpu["cuda_available"] else "fail",
            "CUDA 可用",
            f"cuda_available={gpu['cuda_available']}",
            None if gpu["cuda_available"] else "确认容器 GPU 与驱动",
        )
    )

    for entry in inventory.assets:
        if entry.kind != "dataset":
            continue
        target = config.target(entry.target)
        if not target.exists():
            checks.append(
                ReadinessCheck(
                    f"dataset.{entry.id}.readable",
                    "数据资产存在且可读",
                    "skip" if entry.optional else "fail",
                    str(target),
                    "不存在",
                    None if entry.optional else "执行 prepare 获取该资产",
                )
            )
            continue
        ok, detail = _readable(target)
        checks.append(
            ReadinessCheck(
                f"dataset.{entry.id}.readable",
                "数据资产可读",
                "pass" if ok else "fail",
                "可读",
                detail,
                None if ok else f"检查权限: {target}",
            )
        )

    for entry in inventory.assets:
        if entry.kind not in {"model", "dataset"}:
            continue
        target = config.target(entry.target)
        if not target.exists():
            checks.append(
                ReadinessCheck(
                    f"{entry.kind}.{entry.id}",
                    "资产已就绪",
                    "skip" if entry.optional else "fail",
                    str(target),
                    "不存在",
                    None if entry.optional else "执行 prepare 获取该资产",
                )
            )
            continue
        checks.append(_check_model_checksum(entry, target))

    return checks
