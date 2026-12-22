"""Load the agent's catalogs and policies from the installed package."""

import re
from importlib.resources import files

import yaml

RULES_DIR = files("booking_agent").joinpath("rules")


def _read_yaml(name: str):
    try:
        return yaml.safe_load(RULES_DIR.joinpath(name).read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in {name}") from exc


def _catalog(name: str) -> list[str]:
    values = _read_yaml(name)
    if not isinstance(values, list) or not values or not all(
        isinstance(v, str) and re.fullmatch(r"[a-z][a-z0-9_]*", v) for v in values
    ):
        raise ValueError(f"{name} must contain a non-empty list of identifiers")
    if len(set(values)) != len(values):
        raise ValueError(f"Duplicate identifier in {name}")
    return values


def load_business_rules() -> dict:
    rules = _read_yaml("business_rules.yaml")
    if not isinstance(rules, dict) or set(rules) != {"max_words", "tone", "policies"}:
        raise ValueError("business_rules.yaml requires max_words, tone and policies")
    if type(rules["max_words"]) is not int or rules["max_words"] < 1:
        raise ValueError("max_words must be a positive integer")
    policies = rules["policies"]
    required = {"pricing", "cancellation", "escalation", "scope", "language"}
    if not isinstance(policies, dict) or not required.issubset(policies):
        raise ValueError(f"Missing required policies in business_rules.yaml: {sorted(required)}")
    if not all(isinstance(v, str) and v.strip() for v in [rules["tone"], *policies.values()]):
        raise ValueError("Tone and policies must be non-empty strings")
    return rules


INTENTS = _catalog("intents.yaml")
SERVICES = [*_catalog("services.yaml"), None]
