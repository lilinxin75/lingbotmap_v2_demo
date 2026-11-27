from __future__ import annotations

import pytest

from lingbot_env.config import load_environment_config
from lingbot_env.errors import ConfigError, LingbotError
from lingbot_env.inventory import load_inventory
from lingbot_env.locking import RunLock
from tests.conftest import make_inventory, make_source, url_asset


def test_missing_config_file(tmp_path):
    with pytest.raises(ConfigError):
        load_environment_config(tmp_path / "missing.yaml")


def test_exception_reason_requires_alternative_source(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("sample", make_source(tmp_path))
    asset["exception_reason"] = "not on ModelScope"
    asset["source"]["type"] = "modelscope"
    asset["source"]["location"] = "org/model"
    path = make_inventory(ws, [asset])
    with pytest.raises(ConfigError):
        load_inventory(path)


def test_pending_revision_lists_asset(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("sample", make_source(tmp_path))
    asset["source"]["revision"] = "pending"
    path = make_inventory(ws, [asset])
    with pytest.raises(ConfigError) as excinfo:
        load_inventory(path)
    assert "sample" in str(excinfo.value)


def test_lock_conflict_is_actionable(tmp_path):
    path = tmp_path / "lock"
    with RunLock(path):
        with pytest.raises(LingbotError) as excinfo:
            with RunLock(path):
                pass
    assert excinfo.value.failure.remediation
