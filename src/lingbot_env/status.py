"""Status command: summarize the most recent manifest."""

from __future__ import annotations

import json
from pathlib import Path

from .errors import LingbotError
from .manifest import latest_manifest


def status(results_dir: Path) -> tuple[dict[str, object], Path]:
    path = latest_manifest(results_dir)
    if path is None:
        raise LingbotError(
            "status",
            "存在历史运行清单",
            f"{Path(results_dir) / 'environment'} 下没有 manifest.json",
            "先执行 prepare",
        )
    return json.loads(path.read_text(encoding="utf-8")), path
