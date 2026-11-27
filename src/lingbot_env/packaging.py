"""Dependency verification and missing-only installation into an isolated venv."""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .config import EnvironmentConfig
from .errors import LingbotError
from .manifest import ReadinessCheck

REQUIREMENT_RE = re.compile(r"^(?P<name>[A-Za-z0-9_.-]+)==(?P<version>[^\s;#]+)")


@dataclass(frozen=True)
class Requirement:
    name: str
    version: str


def parse_requirements(path: Path) -> list[Requirement]:
    requirements: list[Requirement] = []
    if not Path(path).is_file():
        return requirements
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        match = REQUIREMENT_RE.match(line)
        if not match:
            raise LingbotError(
                "dependencies",
                "requirements.lock 每行形如 name==version",
                line,
                "修正 requirements.lock",
            )
        requirements.append(Requirement(match.group("name"), match.group("version")))
    return requirements


def _venv_python(venv: Path) -> Path:
    return venv / "bin" / "python"


def _installed(python: Path, name: str) -> str | None:
    code = (
        "import importlib.metadata as m, sys\n"
        "try:\n"
        "    print(m.version(sys.argv[1]))\n"
        "except Exception:\n"
        "    raise SystemExit(3)\n"
    )
    proc = subprocess.run([str(python), "-c", code, name], capture_output=True, text=True, timeout=60)
    return proc.stdout.strip() if proc.returncode == 0 and proc.stdout.strip() else None


def ensure_venv(config: EnvironmentConfig) -> Path:
    venv = config.paths["venv"]
    python = _venv_python(venv)
    if python.exists():
        return python
    proc = subprocess.run(
        [sys.executable, "-m", "venv", "--system-site-packages", str(venv)],
        capture_output=True,
        text=True,
        timeout=300,
    )
    if proc.returncode != 0:
        raise LingbotError(
            "dependencies",
            "创建 venv 成功",
            (proc.stderr or proc.stdout).strip().splitlines()[-1] if proc.stderr or proc.stdout else "未知错误",
            "确认 python3-venv 可用，或检查 .venv 目录权限",
        )
    return python


def ensure_dependencies(
    config: EnvironmentConfig,
    requirements_path: Path,
    dry_run: bool = False,
) -> list[dict[str, object]]:
    requirements = parse_requirements(requirements_path)
    if not requirements:
        return []

    venv = config.paths["venv"]
    python = _venv_python(venv) if _venv_python(venv).exists() else Path(sys.executable)
    missing: list[Requirement] = []
    statuses: list[dict[str, object]] = []
    for requirement in requirements:
        actual = _installed(python, requirement.name)
        ok = actual == requirement.version
        if not ok:
            missing.append(requirement)
        statuses.append(
            {
                "name": requirement.name,
                "expected_min": requirement.version,
                "actual": actual,
                "status": "pass" if ok else "fail",
            }
        )

    if not missing or dry_run:
        return statuses

    python = ensure_venv(config)
    pip = [str(python), "-m", "pip", "install", "--no-input", "--disable-pip-version-check"]
    for requirement in missing:
        proc = subprocess.run(
            pip + [f"{requirement.name}=={requirement.version}"],
            capture_output=True,
            text=True,
            timeout=1800,
        )
        if proc.returncode != 0:
            detail = (proc.stderr or proc.stdout or "").strip().splitlines()
            raise LingbotError(
                "dependencies",
                f"安装 {requirement.name}=={requirement.version}",
                detail[-1] if detail else f"退出码 {proc.returncode}",
                "检查网络与 pip 源；FlashInfer 可改用官方索引重试",
            )
        actual = _installed(python, requirement.name)
        for status in statuses:
            if status["name"] == requirement.name:
                status["actual"] = actual
                status["status"] = "pass" if actual == requirement.version else "fail"
    return statuses


def dependency_checks(statuses: list[dict[str, object]]) -> list[ReadinessCheck]:
    checks: list[ReadinessCheck] = []
    for status in statuses:
        ok = status["status"] == "pass"
        checks.append(
            ReadinessCheck(
                f"dependency.{status['name']}",
                f"依赖 {status['name']} 版本符合锁定值",
                "pass" if ok else "fail",
                str(status["expected_min"]),
                str(status["actual"]),
                None if ok else f"在容器内安装 {status['name']}=={status['expected_min']}",
            )
        )
    return checks
