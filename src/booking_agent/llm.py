"""Thin wrappers around LLM APIs so tests can swap in a fake client."""

from __future__ import annotations

import os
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
            max_tokens=max_tokens,
        )
        return "".join(block.text for block in response.content if block.type == "text")


class OpenAIClient:
    """Real client. Needs OPENAI_API_KEY in the environment."""

    def __init__(self) -> None:
        import openai  # imported here so unit tests run without the SDK

        self._client = openai.OpenAI()

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        response = self._client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            temperature=temperature,
            max_tokens=max_tokens,
        )
        return response.choices[0].message.content or ""


def create_llm_client(provider: str | None = None) -> LLMClient:
    """Create the configured real client or raise for an unknown provider."""
    selected = (provider or os.getenv("LLM_PROVIDER", "anthropic")).strip().lower()
    if selected == "anthropic":
        return ClaudeClient()
    if selected == "openai":
        return OpenAIClient()
    raise ValueError(f"Unsupported LLM provider: {selected}. Use 'anthropic' or 'openai'.")


class FakeClient:
    """Deterministic client for unit tests: returns whatever `responder` builds."""

    def __init__(self, responder: Callable[[str, str], str]) -> None:
        self.responder = responder
        self.calls: list[dict] = []

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        self.calls.append({"model": model, "user": user, "temperature": temperature})
        return self.responder(system, user)
