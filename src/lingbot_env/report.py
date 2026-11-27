"""Redaction and serialization helpers."""

from __future__ import annotations

import json
import os
import re
from typing import Any

SECRET_KEY_RE = re.compile(r"(TOKEN|SECRET|PASSWORD|API_KEY|ACCESS_KEY|PRIVATE_KEY)", re.IGNORECASE)
URL_CREDENTIAL_RE = re.compile(r"(?P<scheme>[a-zA-Z][\w+.-]*://)(?P<user>[^/@\s:]+):(?P<password>[^/@\s]+)@")
MASK = "***"


def _secret_values() -> list[str]:
    values = []
    for key, value in os.environ.items():
        if value and len(value) >= 4 and SECRET_KEY_RE.search(key):
            values.append(value)
    return sorted(set(values), key=len, reverse=True)


def redact_text(text: str) -> str:
    for secret in _secret_values():
        text = text.replace(secret, MASK)
    return URL_CREDENTIAL_RE.sub(lambda m: f"{m.group('scheme')}{m.group('user')}:{MASK}@", text)


def redact(value: Any) -> Any:
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {redact_text(str(k)): redact(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact(v) for v in value]
    return value


def to_json(value: Any) -> str:
    return json.dumps(redact(value), ensure_ascii=False, indent=2, sort_keys=True)
