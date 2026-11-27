"""Error types shared across the bootstrap pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


class ConfigError(Exception):
    """Configuration or inventory problem (exit code 2)."""


@dataclass
class Failure:
    step: str
    expected: str
    actual: str
    remediation: str

    def as_dict(self) -> dict[str, str]:
        return {
            "step": self.step,
            "expected": self.expected,
            "actual": self.actual,
            "remediation": self.remediation,
        }


class LingbotError(Exception):
    """A runtime failure with an actionable description (exit code 1)."""

    def __init__(self, step: str, expected: str, actual: str, remediation: str):
        super().__init__(f"{step}: expected {expected}, got {actual}")
        self.failure = Failure(step, expected, actual, remediation)

    def as_dict(self) -> dict[str, Any]:
        return self.failure.as_dict()
