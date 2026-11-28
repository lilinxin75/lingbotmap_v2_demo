"""Load and validate config/environment.yaml (EnvironmentConfig)."""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .errors import ConfigError

PATH_KEYS = ("models", "third_party", "data", "results", "venv")
DIGEST_RE = re.compile(r"^sha256:[0-9a-f]{64}$")


@dataclass(frozen=True)
class PackageExpectation:
    name: str
    min_version: str


@dataclass(frozen=True)
class EnvironmentConfig:
    schema_version: str
    container_name: str
    container_image: str
    container_image_digest: str
    workspace: Path
    config_path: Path
    config_digest: str
    paths: dict[str, Path]
    required_packages: list[PackageExpectation]
    min_free_disk_gb: float
    min_gpu_memory_mb: int
    required_hosts: list[str]

    def path(self, key: str) -> Path:
        return self.paths[key]

    def target(self, relative: str) -> Path:
        return self.workspace / relative


def _require(mapping: dict[str, Any], key: str, where: str) -> Any:
    if key not in mapping:
        raise ConfigError(f"{where} 缺少字段 {key}")
    return mapping[key]


def load_environment_config(path: str | Path) -> EnvironmentConfig:
    path = Path(path).expanduser().resolve()
    try:
        text = path.read_text(encoding="utf-8")
        raw = yaml.safe_load(text)
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"配置文件不是合法 YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("environment.yaml 顶层必须是映射")

    schema_version = str(_require(raw, "schema_version", "environment.yaml"))
    container = _require(raw, "container", "environment.yaml")
    paths_raw = _require(raw, "paths", "environment.yaml")
    resources = _require(raw, "resources", "environment.yaml")
    network = raw.get("network") or {}

    workspace = Path(str(_require(container, "workspace", "container"))).expanduser().resolve()
    image = str(_require(container, "image", "container"))
    if image.endswith(":latest") or ":" not in image.rsplit("/", 1)[-1]:
        raise ConfigError("container.image 必须带明确 tag，禁止 latest 或缺省 tag")
    image_digest = str(_require(container, "image_digest", "container")).lower()
    if not DIGEST_RE.match(image_digest):
        raise ConfigError("container.image_digest 必须是 sha256:<64 位十六进制>（章程要求的不可变镜像引用）")

    paths: dict[str, Path] = {}
    for key in PATH_KEYS:
        value = str(_require(paths_raw, key, "paths"))
        resolved = (workspace / value).resolve()
        if workspace not in resolved.parents and resolved != workspace:
            raise ConfigError(f"paths.{key} 必须位于 workspace 之下: {resolved}")
        paths[key] = resolved

    packages: list[PackageExpectation] = []
    for item in raw.get("required_packages") or []:
        if not isinstance(item, dict) or "name" not in item or "min_version" not in item:
            raise ConfigError("required_packages 每项必须包含 name 与 min_version")
        packages.append(PackageExpectation(str(item["name"]), str(item["min_version"])))

    return EnvironmentConfig(
        schema_version=schema_version,
        container_name=str(_require(container, "name", "container")),
        container_image=image,
        container_image_digest=image_digest,
        workspace=workspace,
        config_path=path,
        config_digest="sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest(),
        paths=paths,
        required_packages=packages,
        min_free_disk_gb=float(_require(resources, "min_free_disk_gb", "resources")),
        min_gpu_memory_mb=int(resources.get("min_gpu_memory_mb", 0)),
        required_hosts=[str(h) for h in (network.get("required_hosts") or [])],
    )
