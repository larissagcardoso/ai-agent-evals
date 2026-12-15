"""Thin wrapper around the Claude API so tests can swap in a fake client."""

from __future__ import annotations

from typing import Callable, Protocol


class LLMClient(Protocol):
    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str: ...


class ClaudeClient:
    """Real client. Needs ANTHROPIC_API_KEY in the environment."""

    def __init__(self) -> None:
        import anthropic  # imported here so unit tests run without the SDK

        self._client = anthropic.Anthropic()

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        response = self._client.messages.create(
            model=model,
            system=system,
            messages=[{"role": "user", "content": user}],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return "".join(block.text for block in response.content if block.type == "text")


class FakeClient:
    """Deterministic client for unit tests: returns whatever `responder` builds."""

    def __init__(self, responder: Callable[[str, str], str]) -> None:
        self.responder = responder
        self.calls: list[dict] = []

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        self.calls.append({"model": model, "user": user, "temperature": temperature})
        return self.responder(system, user)
