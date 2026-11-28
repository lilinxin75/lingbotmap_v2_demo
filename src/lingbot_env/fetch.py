"""Asset acquisition: git/tarball, ModelScope and local URL sources."""

from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from .config import EnvironmentConfig
from .errors import LingbotError
from .inventory import AssetEntry

LFS_MAGIC = b"version https://git-lfs.github.com/spec/"
MARKER_NAME = ".lingbot-source.json"


def _run(command: list[str], step: str, remediation: str, timeout: int | None = None) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(command, capture_output=True, text=True, timeout=timeout)
    except FileNotFoundError as exc:
        raise LingbotError(step, f"命令可用: {command[0]}", "命令不存在", remediation) from exc
    except subprocess.TimeoutExpired as exc:
        raise LingbotError(step, "命令在超时内完成", f"超时 {timeout}s", remediation) from exc
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "").strip().splitlines()
        raise LingbotError(step, "命令成功", detail[-1] if detail else f"退出码 {proc.returncode}", remediation)
    return proc


def git_head(path: Path) -> str | None:
    try:
        proc = subprocess.run(
            ["git", "-C", str(path), "rev-parse", "HEAD"], capture_output=True, text=True, timeout=30
        )
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return proc.stdout.strip() if proc.returncode == 0 else None


_git_head = git_head


def source_marker_ok(target: Path, revision: str) -> bool:
    marker = Path(target) / MARKER_NAME
    if not marker.is_file():
        return False
    try:
        return json.loads(marker.read_text(encoding="utf-8")).get("revision") == revision
    except (OSError, json.JSONDecodeError):
        return False


def _write_marker(target: Path, entry: AssetEntry, method: str) -> None:
    (target / MARKER_NAME).write_text(
        json.dumps(
            {
                "source": entry.source.location,
                "revision": entry.source.revision,
                "method": method,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )


def _github_tarball_url(location: str, revision: str) -> str | None:
    if "github.com/" not in location:
        return None
    path = location.split("github.com/", 1)[1].strip("/")
    if path.endswith(".git"):
        path = path[:-4]
    parts = path.split("/")
    if len(parts) < 2:
        return None
    return f"https://codeload.github.com/{parts[0]}/{parts[1]}/tar.gz/{revision}"


def _download_tarball(url: str, destination: Path, attempts: int = 4) -> None:
    last_error: Exception | None = None
    for attempt in range(1, attempts + 1):
        request = urllib.request.Request(
            url, headers={"User-Agent": "lingbot-env/0.1", "Accept-Encoding": "identity"}
        )
        try:
            with urllib.request.urlopen(request, timeout=300) as response, destination.open("wb") as handle:
                shutil.copyfileobj(response, handle, length=1024 * 1024)
            return
        except (
            http.client.IncompleteRead,
            urllib.error.URLError,
            TimeoutError,
            OSError,
        ) as exc:
            last_error = exc
            destination.unlink(missing_ok=True)
            if attempt < attempts:
                time.sleep(2 * attempt)
    raise LingbotError(
        "fetch",
        "代码压缩包下载完整",
        f"{type(last_error).__name__}: {last_error}",
        "重试 prepare；若持续失败，检查到 codeload.github.com 的网络质量",
    )


def _extract_tarball(archive: Path, destination: Path) -> None:
    staging = destination / "extract"
    staging.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive, "r:gz") as handle:
        handle.extractall(staging, filter="data")
    entries = [item for item in staging.iterdir()]
    if len(entries) != 1 or not entries[0].is_dir():
        raise LingbotError(
            "fetch",
            "tarball 内含单一顶层目录",
            f"实际顶层项: {[e.name for e in entries]}",
            "确认仓库结构与下载地址",
        )
    os.replace(entries[0], destination / "code")


def check_lfs_pointers(root: Path, limit_files: int = 5000) -> None:
    checked = 0
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        checked += 1
        if checked > limit_files:
            break
        try:
            if path.stat().st_size > 4096:
                continue
            with path.open("rb") as handle:
                if handle.read(len(LFS_MAGIC)) == LFS_MAGIC:
                    raise LingbotError(
                        "fetch",
                        "源码中不含 Git LFS 指针",
                        f"发现 LFS 指针文件: {path.relative_to(root)}",
                        "在容器内安装 git-lfs 后重试，或改用非 LFS 发布物",
                    )
        except OSError:
            continue


def fetch_git(entry: AssetEntry, target: Path, offline: bool) -> None:
    revision = entry.source.revision
    if source_marker_ok(target, revision):
        return
    if _git_head(target) == revision:
        _write_marker(target, entry, "git")
        return
    if offline:
        raise LingbotError(
            "fetch",
            f"{entry.id} 已就绪",
            "目标缺失或版本不符，且处于离线模式",
            "联网执行 prepare，或先补齐该资产",
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mkdtemp(prefix=f".{entry.id}-", dir=target.parent))
    try:
        tarball_url = _github_tarball_url(entry.source.location, revision)
        if tarball_url:
            archive = tmp / "repo.tar.gz"
            _download_tarball(tarball_url, archive)
            _extract_tarball(archive, tmp)
            checkout = tmp / "code"
            method = "tarball"
        else:
            checkout = tmp / "repo"
            _run(
                ["git", "clone", "--quiet", entry.source.location, str(checkout)],
                f"fetch:{entry.id}",
                "检查网络、仓库地址与访问权限",
                timeout=600,
            )
            _run(
                ["git", "-C", str(checkout), "checkout", "--detach", revision],
                f"fetch:{entry.id}",
                f"确认提交 {revision} 存在且有权限",
                timeout=120,
            )
            method = "git"

        head = _git_head(checkout)
        if method == "git" and head != revision:
            raise LingbotError(
                f"fetch:{entry.id}",
                f"HEAD = {revision}",
                f"HEAD = {head}",
                "检查资产清单中的 revision",
            )
        check_lfs_pointers(checkout)
        _write_marker(checkout, entry, method)
        if target.exists():
            shutil.rmtree(target)
        os.replace(checkout, target)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def fetch_modelscope(entry: AssetEntry, target: Path, offline: bool) -> None:
    if offline:
        raise LingbotError(
            "fetch",
            f"{entry.id} 已就绪",
            "目标缺失，且处于离线模式",
            "联网执行 prepare，或先复制本地缓存到目标目录",
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    staging = target.parent / f".{entry.id}.staging"
    staging.mkdir(parents=True, exist_ok=True)
    flag = "--dataset" if entry.kind == "dataset" else "--model"
    command = [
        "modelscope",
        "download",
        flag,
        entry.source.location,
        "--revision",
        entry.source.revision,
        "--local_dir",
        str(staging),
    ]
    for pattern in entry.source.subset:
        command.extend(["--include", pattern])
    _run(
        command,
        f"fetch:{entry.id}",
        "确认 ModelScope 可访问、token 有效且 revision 存在（staging 目录会保留以支持续传）",
    )
    if not any(staging.iterdir()):
        raise LingbotError(
            f"fetch:{entry.id}",
            "下载目录非空",
            f"{staging} 为空",
            "检查 ModelScope 返回内容与 --include 规则",
        )
    if target.exists():
        shutil.rmtree(target)
    os.replace(staging, target)


def fetch_url(entry: AssetEntry, target: Path) -> None:
    location = entry.source.location
    if not location.startswith("file://"):
        raise LingbotError(
            f"fetch:{entry.id}",
            "支持的本地 file:// 来源",
            location,
            "ModelScope 资产改用 modelscope 来源，或提供 file:// 路径",
        )
    source = Path(location[len("file://") :])
    if not source.exists():
        raise LingbotError(f"fetch:{entry.id}", f"来源存在: {source}", "不存在", "检查资产清单 location")
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():
        shutil.rmtree(target) if target.is_dir() else target.unlink()
    if source.is_dir():
        shutil.copytree(source, target)
    else:
        target.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target / source.name)


def ensure_asset(entry: AssetEntry, config: EnvironmentConfig, offline: bool) -> Path:
    target = config.target(entry.target)
    if entry.source.type == "git":
        fetch_git(entry, target, offline)
    elif entry.source.type == "modelscope":
        fetch_modelscope(entry, target, offline)
    elif entry.source.type == "url":
        fetch_url(entry, target)
    else:
        raise LingbotError(
            f"fetch:{entry.id}",
            "source.type ∈ {git, modelscope, url}",
            entry.source.type,
            "修正资产清单",
        )
    return target
