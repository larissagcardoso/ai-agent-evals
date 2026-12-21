"""Thin wrappers around LLM APIs so tests can swap in a fake client."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Callable, Protocol

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class TokenUsage:
    input_tokens: int
    output_tokens: int


class LLMClient(Protocol):
    last_usage: TokenUsage | None

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str: ...


class ClaudeClient:
    """Real client. Needs ANTHROPIC_API_KEY in the environment."""

    def __init__(self) -> None:
        import anthropic  # imported here so unit tests run without the SDK

        self._client = anthropic.Anthropic()
        self.last_usage: TokenUsage | None = None

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        response = self._client.messages.create(
            model=model,
            system=system,
            messages=[{"role": "user", "content": user}],
            max_tokens=max_tokens,
        )
        usage = getattr(response, "usage", None)
        self.last_usage = (
            TokenUsage(usage.input_tokens, usage.output_tokens) if usage else None
        )
        return "".join(block.text for block in response.content if block.type == "text")


class OpenAIClient:
    """Real client. Needs OPENAI_API_KEY in the environment."""

    def __init__(self) -> None:
        import openai  # imported here so unit tests run without the SDK

        self._client = openai.OpenAI()
        self.last_usage: TokenUsage | None = None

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
        usage = getattr(response, "usage", None)
        self.last_usage = (
            TokenUsage(usage.prompt_tokens, usage.completion_tokens) if usage else None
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
        self.last_usage: TokenUsage | None = None

    def complete(self, *, model: str, system: str, user: str,
                 temperature: float, max_tokens: int) -> str:
        self.calls.append({"model": model, "user": user, "temperature": temperature})
        self.last_usage = None
        return self.responder(system, user)
