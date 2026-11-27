"""Import a host-side ModelScope cache into the mounted workspace (host-side)."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path


def directory_size(path: Path) -> int:
    total = 0
    for item in Path(path).rglob("*"):
        if item.is_file():
            total += item.stat().st_size
    return total


def import_cache(source: Path, target: Path, factor: float = 1.1) -> bool:
    """Copy source to target when target is absent. Returns True if copied."""
    source = Path(source)
    target = Path(target)
    if not source.is_dir() or target.exists():
        return False

    required = int(directory_size(source) * factor)
    free = shutil.disk_usage(target.parent if target.parent.exists() else target.anchor).free
    if free < required:
        raise SystemExit(
            f"磁盘空间不足: 需要约 {required // (1024**3)} GB，可用 {free // (1024**3)} GB"
        )

    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(source, target, symlinks=True)
    return True


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import a local ModelScope cache into the workspace")
    parser.add_argument("--source", required=True)
    parser.add_argument("--target", required=True)
    parser.add_argument("--factor", type=float, default=1.1)
    args = parser.parse_args(argv)
    copied = import_cache(Path(args.source), Path(args.target), args.factor)
    print("copied" if copied else "skipped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
