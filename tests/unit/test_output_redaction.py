from __future__ import annotations

from lingbot_env.report import to_json


def test_manifest_document_is_redacted(monkeypatch):
    monkeypatch.setenv("MODELSCOPE_API_TOKEN", "top-secret")
    document = {
        "container": {"name": "c", "image_ref": "img"},
        "assets": [{"location": "https://user:top-secret@example.com/x", "id": "a"}],
        "note": "top-secret",
    }
    rendered = to_json(document)
    assert "top-secret" not in rendered
    assert "***" in rendered
