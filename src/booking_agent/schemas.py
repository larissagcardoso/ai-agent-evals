"""Preserve raw model output for independent validation by the eval suite."""

from __future__ import annotations

import json
from dataclasses import dataclass


@dataclass
class AgentResult:
    raw: str
    parsed: dict | None
    error: str | None = None

    @classmethod
    def from_raw(cls, raw: str) -> AgentResult:
        text = raw.strip()
        if text.startswith("```"):
            text = text.partition("\n")[2].rsplit("```", 1)[0].strip()
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError as exc:
            return cls(raw, None, f"invalid JSON: {exc}")
        return cls(raw, parsed)
