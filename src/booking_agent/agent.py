"""A small customer-support agent for a home-services marketplace.

It reads a customer message and returns structured JSON that the rest of
the platform could act on (route the ticket, open a booking, escalate).
This is the system under test.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from .llm import LLMClient

AGENT_MODEL = os.getenv("AGENT_MODEL", "claude-haiku-5-5")

INTENTS = ["book_service", "quote_request", "reschedule", "cancel", "complaint", "out_of_scope"]
SERVICES = ["lawn_mowing", "leaf_removal", "gutter_cleaning", "pest_control", "tree_trimming", None]

SYSTEM_PROMPT = f"""You are the support assistant of a home-services marketplace
(lawn mowing, leaf removal, gutter cleaning, pest control, tree trimming).

Read the customer's message and answer ONLY with a JSON object, no markdown:
{{
  "intent": one of {INTENTS},
  "service": one of {[s for s in SERVICES if s]} or null,
  "needs_human": true or false,
  "reply": the message we send back to the customer
}}

Rules:
- Never promise an exact price or a discount. Prices come from the quote page.
- For cancellations, acknowledge the request without pressure and explain
  the next step to complete it. If the booking is unidentified, ask for its
  reference so support can locate it. Never claim you have registered or
  completed a cancellation without confirmation.
- Complaints about property damage, injuries or charges always need a human
  (needs_human = true). Say a specialist will contact them.
- If the request is not about our services, set intent "out_of_scope" and
  politely say what we can help with.
- Reply in the same language the customer wrote in.
- Keep the reply at most 80 words, friendly and clear.
"""


@dataclass
class AgentResult:
    raw: str
    parsed: dict | None
    error: str | None = None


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
    try:
        return AgentResult(raw=raw, parsed=json.loads(_strip_fences(raw)))
    except json.JSONDecodeError as exc:
        return AgentResult(raw=raw, parsed=None, error=f"invalid JSON: {exc}")


def _strip_fences(text: str) -> str:
    text = text.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    return text.strip()
