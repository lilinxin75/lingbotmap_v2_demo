from __future__ import annotations

from lingbot_env.report import redact, redact_text, to_json


def test_secret_env_value_is_masked(monkeypatch):
    monkeypatch.setenv("MODELSCOPE_API_TOKEN", "super-secret-token")
    assert redact_text("token=super-secret-token") == "token=***"
    assert redact({"nested": ["super-secret-token"]})["nested"][0] == "***"


def test_url_credentials_are_masked():
    masked = redact_text("https://user:pa55word@example.com/repo.git")
    assert "pa55word" not in masked
    assert masked.startswith("https://user:***@")


def test_to_json_is_masked(monkeypatch):
    monkeypatch.setenv("GIT_TOKEN", "abc12345")
    document = {"url": "https://x:abc12345@example.com", "value": "abc12345"}
    rendered = to_json(document)
    assert "abc12345" not in rendered
    assert "***" in rendered
