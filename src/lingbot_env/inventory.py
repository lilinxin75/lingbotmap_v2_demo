"""Load and validate assets/inventory.yaml (AssetInventory)."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml
from jsonschema import Draft202012Validator

from .errors import ConfigError

SCHEMA_DIR = Path(__file__).resolve().parent / "schemas"
MODELSCOPE_KINDS = {"model", "dataset"}


@dataclass(frozen=True)
class AssetSource:
    type: str
    location: str
    revision: str
    subset: tuple[str, ...] = ()

    @property
    def is_pending(self) -> bool:
        return self.revision.strip() == "pending"


@dataclass(frozen=True)
class AssetEntry:
    id: str
    kind: str
    name: str
    source: AssetSource
    target: str
    license: str
    checksum: dict[str, str] | None = None
    size_hint_gb: float | None = None
    min_gpu_memory_mb: int | None = None
    exception_reason: str | None = None
    optional: bool = False


@dataclass(frozen=True)
class AssetInventory:
    schema_version: str
    model_source: str
    assets: list[AssetEntry] = field(default_factory=list)

    def get(self, asset_id: str) -> AssetEntry:
        for asset in self.assets:
            if asset.id == asset_id:
                return asset
        raise KeyError(asset_id)


def _load_schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / name).read_text(encoding="utf-8"))


def validate_inventory_document(document: dict[str, Any]) -> None:
    validator = Draft202012Validator(_load_schema("inventory.schema.json"))
    errors = sorted(validator.iter_errors(document), key=lambda e: list(e.path))
    if errors:
        lines = []
        for error in errors[:10]:
            location = ".".join(str(p) for p in error.path) or "<root>"
            lines.append(f"{location}: {error.message}")
        raise ConfigError("资产清单不符合 schema:\n  " + "\n  ".join(lines))


def load_inventory(path: str | Path) -> AssetInventory:
    path = Path(path)
    try:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise ConfigError(f"资产清单不存在: {path}") from exc
    except yaml.YAMLError as exc:
        raise ConfigError(f"资产清单不是合法 YAML: {exc}") from exc
    if not isinstance(raw, dict):
        raise ConfigError("inventory.yaml 顶层必须是映射")
    validate_inventory_document(raw)

    assets: list[AssetEntry] = []
    seen: set[str] = set()
    for item in raw["assets"]:
        asset_id = str(item["id"])
        if asset_id in seen:
            raise ConfigError(f"资产 id 重复: {asset_id}")
        seen.add(asset_id)
        source = item["source"]
        entry = AssetEntry(
            id=asset_id,
            kind=str(item["kind"]),
            name=str(item["name"]),
            source=AssetSource(
                type=str(source["type"]),
                location=str(source["location"]),
                revision=str(source["revision"]),
                subset=tuple(source.get("subset") or ()),
            ),
            target=str(item["target"]),
            license=str(item["license"]),
            checksum=item.get("checksum"),
            size_hint_gb=float(item["size_hint_gb"]) if "size_hint_gb" in item else None,
            min_gpu_memory_mb=int(item["min_gpu_memory_mb"]) if "min_gpu_memory_mb" in item else None,
            exception_reason=item.get("exception_reason"),
            optional=bool(item.get("optional", False)),
        )
        assets.append(entry)

    pending = [a.id for a in assets if a.source.is_pending]
    if pending:
        raise ConfigError("以下资产的 revision 仍为 pending，请先登记不可变版本: " + ", ".join(pending))

    return AssetInventory(
        schema_version=str(raw["schema_version"]),
        model_source=str(raw["defaults"]["model_source"]),
        assets=assets,
    )
