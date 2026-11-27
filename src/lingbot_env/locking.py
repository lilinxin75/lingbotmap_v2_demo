"""Non-blocking process lock for prepare/refresh-lock."""

from __future__ import annotations

import fcntl
from pathlib import Path

from .errors import LingbotError


class RunLock:
    def __init__(self, path: Path):
        self.path = Path(path)
        self._handle = None

    def __enter__(self) -> "RunLock":
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a+")
        try:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            self._handle.close()
            self._handle = None
            raise LingbotError(
                "concurrency",
                "没有其它实例正在运行",
                f"锁已被占用: {self.path}",
                "等待另一个 prepare/refresh-lock 完成后重试",
            ) from exc
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        if self._handle is not None:
            fcntl.flock(self._handle.fileno(), fcntl.LOCK_UN)
            self._handle.close()
            self._handle = None
