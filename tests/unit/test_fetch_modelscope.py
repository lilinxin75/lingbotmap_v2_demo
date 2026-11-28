from __future__ import annotations

import os
from pathlib import Path

import pytest

from lingbot_env.errors import LingbotError
from lingbot_env.fetch import fetch_modelscope
from lingbot_env.inventory import AssetEntry, AssetSource


def _entry(target: str) -> AssetEntry:
    return AssetEntry(
        id="model",
        kind="model",
        name="model",
        source=AssetSource("modelscope", "org/model", "rev1"),
        target=target,
        license="MIT",
    )


def _fake_modelscope(tmp_path: Path, monkeypatch) -> None:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    script = bin_dir / "modelscope"
    script.write_text(
        "#!/usr/bin/env bash\n"
        'local_dir=""\n'
        'while [ $# -gt 0 ]; do\n'
        '  case "$1" in --local_dir) shift; local_dir="$1";; esac\n'
        "  shift\n"
        "done\n"
        'mkdir -p "$local_dir"\n'
        'echo weights > "$local_dir/model_weights.pt"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")


def test_modelscope_uses_staging_and_replaces_target(tmp_path, monkeypatch):
    _fake_modelscope(tmp_path, monkeypatch)
    target = tmp_path / "models" / "model"
    fetch_modelscope(_entry("models/model"), target, offline=False)
    assert (target / "model_weights.pt").is_file()
    assert not (tmp_path / "models" / ".model.staging").exists()


def test_modelscope_offline_fails(tmp_path):
    with pytest.raises(LingbotError):
        fetch_modelscope(_entry("models/model"), tmp_path / "models" / "model", offline=True)
