from __future__ import annotations

from pathlib import Path

from lingbot_env.integrity import (
    LockFile,
    load_lock,
    make_locked_asset,
    save_lock,
    tree_digest,
)


def test_tree_digest_is_stable_and_content_sensitive(tmp_path: Path):
    root = tmp_path / "asset"
    (root / "sub").mkdir(parents=True)
    (root / "a.txt").write_text("alpha", encoding="utf-8")
    (root / "sub" / "b.txt").write_text("beta", encoding="utf-8")
    first = tree_digest(root)
    assert first == tree_digest(root)
    (root / "a.txt").write_text("changed", encoding="utf-8")
    assert tree_digest(root) != first
    assert first.startswith("sha256:")


def test_git_directory_is_excluded(tmp_path: Path):
    root = tmp_path / "asset"
    (root / ".git").mkdir(parents=True)
    (root / "a.txt").write_text("alpha", encoding="utf-8")
    before = tree_digest(root)
    (root / ".git" / "HEAD").write_text("ref", encoding="utf-8")
    assert tree_digest(root) == before


def test_lock_roundtrip(tmp_path: Path):
    target = tmp_path / "asset"
    target.mkdir()
    (target / "a.txt").write_text("alpha", encoding="utf-8")
    lock = LockFile(generated_at="2026-11-27T00:00:00Z", container_image_digest="sha256:" + "a" * 64)
    lock.entries["asset"] = make_locked_asset("url", "v1", target)
    path = tmp_path / "lock.json"
    save_lock(path, lock)
    loaded = load_lock(path)
    assert loaded is not None
    assert loaded.entries["asset"].resolved_revision == "v1"
    assert loaded.entries["asset"].tree_digest == tree_digest(target)
