from __future__ import annotations

import pytest

from lingbot_env.errors import LingbotError
from lingbot_env.integrity import LockFile, load_lock, save_lock
from lingbot_env.locking import RunLock


def test_lock_contention_raises(tmp_path):
    path = tmp_path / "bootstrap.lock"
    with RunLock(path):
        with pytest.raises(LingbotError):
            with RunLock(path):
                pass


def test_lock_released_after_exit(tmp_path):
    path = tmp_path / "bootstrap.lock"
    with RunLock(path):
        pass
    with RunLock(path):
        pass


def test_missing_lock_returns_none(tmp_path):
    assert load_lock(tmp_path / "nope.json") is None


def test_lock_file_roundtrip(tmp_path):
    lock = LockFile(generated_at="2026-11-27T00:00:00Z", container_image_digest="unknown")
    save_lock(tmp_path / "lock.json", lock)
    loaded = load_lock(tmp_path / "lock.json")
    assert loaded is not None
    assert loaded.container_image_digest == "unknown"
