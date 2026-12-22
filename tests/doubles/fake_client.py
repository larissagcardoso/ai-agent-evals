from __future__ import annotations

from collections.abc import Callable

from booking_agent.llm import TokenUsage


class FakeClient:
    """Deterministic client for unit tests: returns whatever `responder` builds."""

    def __init__(self, responder: Callable[[str, str], str]) -> None:
        self.responder = responder
        self.calls: list[dict] = []
        self.last_usage: TokenUsage | None = None

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        self.calls.append({"model": model, "user": user, "temperature": temperature})
        self.last_usage = None
        return self.responder(system, user)
