from __future__ import annotations

import hashlib

import pytest

from lingbot_env.errors import LingbotError
from lingbot_env.integrity import tree_digest
from lingbot_env.inventory import AssetEntry, AssetSource
from lingbot_env.pipeline import _verify_asset_content


def _entry(target: str, checksum: dict, source_type: str = "git") -> AssetEntry:
    return AssetEntry(
        id="asset",
        kind="code" if source_type == "git" else "other",
        name="asset",
        source=AssetSource(source_type, "location", "revision"),
        target=target,
        license="MIT",
        checksum=checksum,
    )


def test_directory_checksum_uses_tree_digest(tmp_path):
    root = tmp_path / "asset"
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("alpha", encoding="utf-8")
    (root / "sub" / "b.txt").write_text("beta", encoding="utf-8")
    checksum = {"algo": "sha256", "value": tree_digest(root)[len("sha256:") :]}

    _verify_asset_content(_entry("asset", checksum), root)

    (root / "a.txt").write_text("tampered", encoding="utf-8")
    with pytest.raises(LingbotError):
        _verify_asset_content(_entry("asset", checksum), root)


def test_file_checksum_still_used(tmp_path):
    target = tmp_path / "weights.pt"
    target.write_bytes(b"weights")
    checksum = {
        "algo": "sha256",
        "value": hashlib.sha256(b"weights").hexdigest(),
    }

    _verify_asset_content(_entry("models/weights.pt", checksum, "url"), target)
