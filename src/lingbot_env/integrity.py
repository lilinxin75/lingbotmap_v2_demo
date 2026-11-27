"""Directory digests, upstream checksum verification and lock files."""

from __future__ import annotations

import hashlib
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .errors import ConfigError, LingbotError

EXCLUDED_DIRS = {".git", "__pycache__", ".pytest_cache", ".ruff_cache", ".venv"}
EXCLUDED_FILES = {".DS_Store", ".msc", ".mv", ".mdl"}


def sha256_file(path: Path, chunk_size: int = 4 * 1024 * 1024) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(chunk_size)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def _iter_files(root: Path) -> Iterable[Path]:
    for current, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in EXCLUDED_DIRS)
        for name in sorted(filenames):
            if name in EXCLUDED_FILES:
                continue
            path = Path(current) / name
            if path.is_file():
                yield path


def tree_digest(root: Path) -> str:
    """SHA-256 over sorted relative paths and their file digests."""
    root = Path(root)
    if not root.is_dir():
        raise LingbotError(
            "integrity",
            f"目录存在: {root}",
            "目录不存在",
            "先执行 prepare 获取资产，再计算摘要",
        )
    digest = hashlib.sha256()
    for path in _iter_files(root):
        relative = path.relative_to(root).as_posix()
        digest.update(hashlib.sha256(relative.encode("utf-8")).digest())
        digest.update(bytes.fromhex(sha256_file(path)))
    return "sha256:" + digest.hexdigest()


def tree_stats(root: Path) -> tuple[int, int]:
    files = list(_iter_files(root))
    return len(files), sum(p.stat().st_size for p in files)


def parse_sha256sums(path: Path) -> dict[str, str]:
    expected: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 2:
            raise ConfigError(f"SHA256SUMS 行格式无效: {line}")
        expected[parts[-1].lstrip("*")] = parts[0].lower()
    return expected


def verify_upstream_checksums(target: Path, expected: dict[str, str] | None = None) -> list[tuple[str, bool]]:
    """Verify files listed in target/SHA256SUMS. Returns (name, ok) pairs."""
    sums = target / "SHA256SUMS"
    if not sums.is_file():
        raise LingbotError(
            "integrity",
            f"存在 {sums}",
            "未找到上游校验文件",
            "重新获取该资产，或在上游仓库确认校验文件路径",
        )
    expected_map = parse_sha256sums(sums)
    if expected:
        missing = set(expected) - set(expected_map)
        if missing:
            raise LingbotError(
                "integrity",
                "清单校验值出现在上游 SHA256SUMS",
                f"未找到: {', '.join(sorted(missing))}",
                "核对资产清单的 checksum 是否指向正确的文件",
            )
    results: list[tuple[str, bool]] = []
    for name, value in expected_map.items():
        candidate = target / name
        ok = candidate.is_file() and sha256_file(candidate) == value
        results.append((name, ok))
    return results


@dataclass
class LockedAsset:
    source_type: str
    resolved_revision: str
    tree_digest: str
    file_count: int
    total_bytes: int
    fetched_at: str

    def as_dict(self) -> dict[str, object]:
        return {
            "source_type": self.source_type,
            "resolved_revision": self.resolved_revision,
            "tree_digest": self.tree_digest,
            "file_count": self.file_count,
            "total_bytes": self.total_bytes,
            "fetched_at": self.fetched_at,
        }


@dataclass
class LockFile:
    schema_version: str = "1"
    generated_at: str = ""
    container_image_digest: str = ""
    entries: dict[str, LockedAsset] = field(default_factory=dict)

    def as_dict(self) -> dict[str, object]:
        return {
            "schema_version": self.schema_version,
            "generated_at": self.generated_at,
            "container_image_digest": self.container_image_digest,
            "entries": {k: v.as_dict() for k, v in sorted(self.entries.items())},
        }


def now_utc() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


def load_lock(path: Path) -> LockFile | None:
    path = Path(path)
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    entries = {
        key: LockedAsset(
            source_type=str(value["source_type"]),
            resolved_revision=str(value["resolved_revision"]),
            tree_digest=str(value["tree_digest"]),
            file_count=int(value["file_count"]),
            total_bytes=int(value["total_bytes"]),
            fetched_at=str(value["fetched_at"]),
        )
        for key, value in (raw.get("entries") or {}).items()
    }
    return LockFile(
        schema_version=str(raw.get("schema_version", "1")),
        generated_at=str(raw.get("generated_at", "")),
        container_image_digest=str(raw.get("container_image_digest", "")),
        entries=entries,
    )


def save_lock(path: Path, lock: LockFile) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(lock.as_dict(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def make_locked_asset(source_type: str, revision: str, target: Path) -> LockedAsset:
    count, total = tree_stats(Path(target))
    return LockedAsset(
        source_type=source_type,
        resolved_revision=revision,
        tree_digest=tree_digest(Path(target)),
        file_count=count,
        total_bytes=total,
        fetched_at=now_utc(),
    )
