"""Compose the static system prompt once, without customer input."""

from importlib.resources import files
from string import Template

from .config import INTENTS, SERVICES, load_business_rules


def build_system_prompt() -> str:
    template = files("booking_agent").joinpath("prompts").joinpath("system_prompt.md")
    rules = load_business_rules()
    services = [s for s in SERVICES if s is not None]
    policies = "\n".join("- " + text.replace("\n", "\n  ") for text in rules["policies"].values())
    return Template(template.read_text(encoding="utf-8")).substitute(
        service_names=", ".join(s.replace("_", " ") for s in services),
        services=services,
        intents=INTENTS,
        policies=policies,
        max_words=rules["max_words"],
        tone=rules["tone"],
    )


SYSTEM_PROMPT = build_system_prompt()
