from __future__ import annotations

import pytest

from lingbot_env.errors import ConfigError
from lingbot_env.inventory import load_inventory
from tests.conftest import make_inventory, make_source, url_asset


def test_loads_valid_inventory(workspace, tmp_path):
    ws, _ = workspace
    path = make_inventory(ws, [url_asset("sample", make_source(tmp_path))])
    inventory = load_inventory(path)
    assert inventory.assets[0].id == "sample"
    assert inventory.assets[0].source.revision == "v1"


def test_pending_revision_rejected(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("sample", make_source(tmp_path))
    asset["source"]["revision"] = "pending"
    path = make_inventory(ws, [asset])
    with pytest.raises(ConfigError):
        load_inventory(path)


def test_model_must_use_modelscope_without_exception(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("model", make_source(tmp_path), target="models/model")
    asset["kind"] = "model"
    path = make_inventory(ws, [asset])
    with pytest.raises(ConfigError):
        load_inventory(path)


def test_model_allows_exception(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("model", make_source(tmp_path), target="models/model")
    asset["kind"] = "model"
    asset["exception_reason"] = "not available on ModelScope"
    path = make_inventory(ws, [asset])
    inventory = load_inventory(path)
    assert inventory.assets[0].exception_reason


def test_asset_without_checksum_rejected(workspace, tmp_path):
    ws, _ = workspace
    asset = url_asset("sample", make_source(tmp_path))
    del asset["checksum"]
    path = make_inventory(ws, [asset])
    with pytest.raises(ConfigError):
        load_inventory(path)


def test_duplicate_ids_rejected(workspace, tmp_path):
    ws, _ = workspace
    source = make_source(tmp_path)
    path = make_inventory(ws, [url_asset("dup", source), url_asset("dup", source)])
    with pytest.raises(ConfigError):
        load_inventory(path)
