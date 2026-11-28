"""Prepare / verify orchestration."""

from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable

from .config import EnvironmentConfig
from .errors import LingbotError
from .fetch import ensure_asset, git_head, source_marker_ok
from .identity import verify_container
from .integrity import (
    LockFile,
    load_lock,
    make_locked_asset,
    now_utc,
    parse_sha256sums,
    save_lock,
    sha256_file,
    tree_digest,
    verify_upstream_checksums,
)
from .inventory import AssetEntry, AssetInventory
from .locking import RunLock
from .manifest import (
    ReadinessCheck,
    RunManifest,
    new_run_id,
    project_git_commit,
    utc_now,
    write_manifest,
)
from .packaging import dependency_checks, ensure_dependencies
from .preflight import gpu_info, run_preflight
from .readiness import run_readiness


@dataclass
class Options:
    offline: bool = False
    run_id: str | None = None
    asset_ids: list[str] = field(default_factory=list)
    install_dependencies: bool = True
    verify_identity: bool = True


def _select(inventory: AssetInventory, asset_ids: list[str]) -> list[AssetEntry]:
    if not asset_ids:
        return list(inventory.assets)
    unknown = [a for a in asset_ids if a not in {entry.id for entry in inventory.assets}]
    if unknown:
        raise LingbotError(
            "assets",
            "指定的资产存在于清单中",
            f"未知资产: {', '.join(unknown)}",
            "修正 --asset 参数",
        )
    wanted = set(asset_ids)
    return [entry for entry in inventory.assets if entry.id in wanted]


def _first_failure(checks: Iterable[ReadinessCheck]) -> ReadinessCheck | None:
    for check in checks:
        if check.status == "fail":
            return check
    return None


def _extend_checks(
    manifest: RunManifest, checks: Iterable[ReadinessCheck]
) -> None:
    """Record checks once; readiness re-validates some preflight probes."""
    seen = {entry["id"] for entry in manifest.checks}
    for check in checks:
        if check.id in seen:
            continue
        manifest.checks.append(check.as_dict())
        seen.add(check.id)


def _raise_for(check: ReadinessCheck) -> None:
    raise LingbotError(
        check.id,
        check.expected,
        check.actual,
        check.remediation or "检查配置与环境后重试",
    )


def _verify_asset_content(entry: AssetEntry, target: Path) -> None:
    sums = target / "SHA256SUMS"
    if sums.is_file():
        expected = parse_sha256sums(sums)
        if entry.checksum:
            if entry.checksum["value"] not in expected.values():
                raise LingbotError(
                    f"integrity:{entry.id}",
                    "清单校验值出现在上游 SHA256SUMS 中",
                    entry.checksum["value"],
                    "核对 assets/inventory.yaml 的 checksum",
                )
        bad = [name for name, ok in verify_upstream_checksums(target) if not ok]
        if bad:
            raise LingbotError(
                f"integrity:{entry.id}",
                "全部文件校验通过",
                f"失败文件: {', '.join(bad)}",
                "删除该资产后重新执行 prepare",
            )
        return

    if entry.checksum:
        if target.is_file():
            actual = sha256_file(target)
        elif target.is_dir():
            actual = tree_digest(target)[len("sha256:") :]
        else:
            raise LingbotError(
                f"integrity:{entry.id}",
                "存在可校验的文件或目录",
                f"{target} 不存在",
                "先执行 prepare 获取该资产",
            )
        if actual != entry.checksum["value"]:
            raise LingbotError(
                f"integrity:{entry.id}",
                entry.checksum["value"],
                actual,
                "删除该资产后重新执行 prepare",
            )


def _local_content_ok(entry: AssetEntry, target: Path) -> bool:
    if entry.source.type == "git" and not (
        source_marker_ok(target, entry.source.revision)
        or git_head(target) == entry.source.revision
    ):
        return False
    try:
        _verify_asset_content(entry, target)
        return True
    except LingbotError:
        return False


def _run_dir(config: EnvironmentConfig, run_id: str) -> Path:
    return config.paths["results"] / "environment" / run_id


def _base_manifest(config: EnvironmentConfig, run_id: str, offline: bool) -> RunManifest:
    return RunManifest(
        run_id=run_id,
        mode="offline" if offline else "online",
        started_at=utc_now(),
        git_commit=project_git_commit(config.config_path),
        config_digest=config.config_digest,
        seed=None,
        container={
            "name": config.container_name,
            "image_ref": config.container_image,
            "image_digest": "unknown",
            "workspace": str(config.workspace),
        },
    )


def prepare(
    config: EnvironmentConfig,
    inventory: AssetInventory,
    requirements_path: Path,
    lock_path: Path,
    options: Options,
    preflight_fn: Callable[..., tuple[list[ReadinessCheck], dict[str, object]]] | None = None,
    readiness_fn: Callable[..., list[ReadinessCheck]] | None = None,
) -> tuple[RunManifest, Path]:
    preflight_fn = preflight_fn or run_preflight
    readiness_fn = readiness_fn or run_readiness
    run_id = options.run_id or new_run_id()
    manifest = _base_manifest(config, run_id, options.offline)
    run_dir = _run_dir(config, run_id)
    started = time.monotonic()

    try:
        if options.verify_identity:
            manifest.container = verify_container(config)

        with RunLock(config.paths["results"] / "environment" / ".bootstrap.lock"):
            checks, gpu = preflight_fn(config, offline=options.offline)
            manifest.gpu = gpu
            manifest.checks.extend(c.as_dict() for c in checks)
            failure = _first_failure(checks)
            if failure:
                _raise_for(failure)

            lock = load_lock(lock_path)
            changed: dict[str, object] = {}
            for entry in _select(inventory, options.asset_ids):
                target = config.target(entry.target)
                locked = lock.entries.get(entry.id) if lock else None
                if (
                    locked
                    and locked.resolved_revision == entry.source.revision
                    and target.exists()
                    and tree_digest(target) == locked.tree_digest
                ):
                    manifest.assets.append(
                        {
                            "id": entry.id,
                            "kind": entry.kind,
                            "source_type": entry.source.type,
                            "location": entry.source.location,
                            "revision": entry.source.revision,
                            "license": entry.license,
                            "tree_digest": locked.tree_digest,
                            "status": "verified",
                        }
                    )
                    continue

                if target.exists() and _local_content_ok(entry, target):
                    locked_asset = make_locked_asset(entry.source.type, entry.source.revision, target)
                    changed[entry.id] = locked_asset
                    manifest.assets.append(
                        {
                            "id": entry.id,
                            "kind": entry.kind,
                            "source_type": entry.source.type,
                            "location": entry.source.location,
                            "revision": entry.source.revision,
                            "license": entry.license,
                            "tree_digest": locked_asset.tree_digest,
                            "status": "verified",
                        }
                    )
                    continue

                if options.offline:
                    raise LingbotError(
                        f"asset:{entry.id}",
                        "资产已就绪",
                        "目标缺失、版本不符或摘要不一致，且处于离线模式",
                        f"联网执行 prepare 以获取 {entry.id}",
                    )

                ensure_asset(entry, config, offline=False)
                _verify_asset_content(entry, target)
                locked_asset = make_locked_asset(entry.source.type, entry.source.revision, target)
                changed[entry.id] = locked_asset
                manifest.assets.append(
                    {
                        "id": entry.id,
                        "kind": entry.kind,
                        "source_type": entry.source.type,
                        "location": entry.source.location,
                        "revision": entry.source.revision,
                            "license": entry.license,
                        "tree_digest": locked_asset.tree_digest,
                        "status": "verified",
                    }
                )

            if changed:
                lock = lock or LockFile()
                lock.entries.update(changed)
                lock.generated_at = now_utc()
                lock.container_image_digest = manifest.container.get("image_digest", "unknown")
                save_lock(lock_path, lock)

            statuses = ensure_dependencies(
                config, requirements_path, dry_run=not options.install_dependencies
            )
            manifest.packages = statuses
            dep_checks = dependency_checks(statuses)
            manifest.checks.extend(c.as_dict() for c in dep_checks)
            failure = _first_failure(dep_checks)
            if failure:
                _raise_for(failure)

            readiness = readiness_fn(config, inventory, offline=options.offline)
            _extend_checks(manifest, readiness)
            failure = _first_failure(readiness)
            if failure:
                _raise_for(failure)

        manifest.result = "success"
        return manifest, run_dir
    except LingbotError as exc:
        manifest.result = "failed"
        manifest.failure = exc.as_dict()
        exc.manifest_path = run_dir / "manifest.json"
        raise
    except Exception as exc:  # noqa: BLE001 - ensure a valid failure manifest is written
        manifest.result = "failed"
        manifest.failure = {
            "step": "unexpected",
            "expected": "流程正常完成",
            "actual": f"{type(exc).__name__}: {exc}",
            "remediation": "查看日志与堆栈，修复后重试",
        }
        raise
    finally:
        manifest.finished_at = utc_now()
        manifest.duration_seconds = round(time.monotonic() - started, 3)
        write_manifest(run_dir, manifest)


def verify(
    config: EnvironmentConfig,
    inventory: AssetInventory,
    requirements_path: Path,
    lock_path: Path,
    options: Options,
    readiness_fn: Callable[..., list[ReadinessCheck]] | None = None,
) -> tuple[RunManifest, Path]:
    readiness_fn = readiness_fn or run_readiness
    run_id = options.run_id or new_run_id()
    manifest = _base_manifest(config, run_id, offline=True)
    run_dir = _run_dir(config, run_id)
    started = time.monotonic()
    try:
        if options.verify_identity:
            manifest.container = verify_container(config)
        manifest.gpu = gpu_info()
        lock = load_lock(lock_path)
        checks: list[ReadinessCheck] = []
        for entry in _select(inventory, options.asset_ids):
            target = config.target(entry.target)
            if not target.exists():
                checks.append(
                    ReadinessCheck(
                        f"asset.{entry.id}",
                        "资产存在",
                        "skip" if entry.optional else "fail",
                        str(target),
                        "不存在",
                        None if entry.optional else "执行 prepare 获取该资产",
                    )
                )
                manifest.assets.append(
                    {
                        "id": entry.id,
                        "kind": entry.kind,
                        "source_type": entry.source.type,
                        "location": entry.source.location,
                        "revision": entry.source.revision,
                            "license": entry.license,
                        "status": "failed" if not entry.optional else "skipped",
                    }
                )
                continue
            locked = lock.entries.get(entry.id) if lock else None
            actual = tree_digest(target)
            if locked and locked.tree_digest != actual:
                checks.append(
                    ReadinessCheck(
                        f"asset.{entry.id}",
                        "目录摘要与锁定一致",
                        "fail",
                        locked.tree_digest,
                        actual,
                        "资产被修改；删除后重新执行 prepare，或确认变更后执行 refresh-lock",
                    )
                )
                manifest.assets.append(
                    {
                        "id": entry.id,
                        "kind": entry.kind,
                        "source_type": entry.source.type,
                        "location": entry.source.location,
                        "revision": entry.source.revision,
                            "license": entry.license,
                        "tree_digest": actual,
                        "status": "failed",
                    }
                )
                continue
            checks.append(
                ReadinessCheck(
                    f"asset.{entry.id}",
                    "资产摘要匹配" if locked else "资产存在且可计算摘要",
                    "pass",
                    locked.tree_digest if locked else "unlocked",
                    actual,
                )
            )
            manifest.assets.append(
                {
                    "id": entry.id,
                    "kind": entry.kind,
                    "source_type": entry.source.type,
                    "location": entry.source.location,
                    "revision": entry.source.revision,
                            "license": entry.license,
                    "tree_digest": actual,
                    "status": "verified",
                }
            )
        manifest.checks.extend(c.as_dict() for c in checks)
        failure = _first_failure(checks)
        if failure:
            _raise_for(failure)

        statuses = ensure_dependencies(config, requirements_path, dry_run=True)
        manifest.packages = statuses
        dep_checks = dependency_checks(statuses)
        manifest.checks.extend(c.as_dict() for c in dep_checks)
        failure = _first_failure(dep_checks)
        if failure:
            _raise_for(failure)

        readiness = readiness_fn(config, inventory, offline=True)
        _extend_checks(manifest, readiness)
        failure = _first_failure(readiness)
        if failure:
            _raise_for(failure)
        manifest.result = "success"
        return manifest, run_dir
    except LingbotError as exc:
        manifest.result = "failed"
        manifest.failure = exc.as_dict()
        exc.manifest_path = run_dir / "manifest.json"
        raise
    except Exception as exc:  # noqa: BLE001 - ensure a valid failure manifest is written
        manifest.result = "failed"
        manifest.failure = {
            "step": "unexpected",
            "expected": "流程正常完成",
            "actual": f"{type(exc).__name__}: {exc}",
            "remediation": "查看日志与堆栈，修复后重试",
        }
        raise
    finally:
        manifest.finished_at = utc_now()
        manifest.duration_seconds = round(time.monotonic() - started, 3)
        write_manifest(run_dir, manifest)


def refresh_lock(
    config: EnvironmentConfig,
    inventory: AssetInventory,
    lock_path: Path,
    asset_ids: list[str],
) -> LockFile:
    with RunLock(config.paths["results"] / "environment" / ".bootstrap.lock"):
        lock = load_lock(lock_path) or LockFile()
        for entry in _select(inventory, asset_ids):
            target = config.target(entry.target)
            if not target.exists():
                raise LingbotError(
                    f"lock:{entry.id}",
                    "资产存在",
                    str(target),
                    "先执行 prepare 获取该资产",
                )
            lock.entries[entry.id] = make_locked_asset(entry.source.type, entry.source.revision, target)
        lock.generated_at = now_utc()
        save_lock(lock_path, lock)
        return lock
