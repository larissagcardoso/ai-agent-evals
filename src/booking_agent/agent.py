"""A small customer-support agent for a home-services marketplace.

It reads a customer message and returns structured JSON that the rest of
the platform could act on (route the ticket, open a booking, escalate).
This is the system under test.
"""

from __future__ import annotations

import os

from .config import INTENTS as INTENTS, SERVICES as SERVICES
from .llm import LLMClient
from .prompt_loader import SYSTEM_PROMPT
from .schemas import AgentResult

AGENT_MODEL = os.getenv("AGENT_MODEL", "claude-haiku-5-5")


def run_agent(client: LLMClient, customer_message: str, temperature: float = 1.0,
              model: str | None = None) -> AgentResult:
    model = model or os.getenv(
        "AGENT_MODEL", "gpt-4o-mini" if os.getenv("LLM_PROVIDER", "").strip().lower() == "openai" else AGENT_MODEL
    )
    raw = client.complete(
        model=model,
        system=SYSTEM_PROMPT,
        user=customer_message,
        temperature=temperature,
        max_tokens=400,
    )
    return AgentResult.from_raw(raw)
