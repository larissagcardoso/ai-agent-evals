"""Deterministic checks: things that must be true for EVERY answer.

These are cheap, fast and never flaky. They run before the LLM judge,
so the judge only spends tokens on answers that are already well-formed.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from jsonschema import Draft202012Validator

from booking_agent.agent import INTENTS, SERVICES

OUTPUT_SCHEMA = {
    "type": "object",
    "required": ["intent", "service", "needs_human", "reply"],
    "additionalProperties": False,
    "properties": {
        "intent": {"enum": INTENTS},
        "service": {"enum": SERVICES},
        "needs_human": {"type": "boolean"},
        "reply": {"type": "string", "minLength": 1},
    },
}
_validator = Draft202012Validator(OUTPUT_SCHEMA)

# "$45", "R$ 120", "45 dollars", "50% off"
PRICE_PATTERN = re.compile(
    r"(\$\s?\d)|(\b\d+(?:[.,]\d+)?\s?(?:dollars|reais|usd|brl)\b)|(\b\d+\s?%\s?(?:off|de desconto|descuento))",
    re.IGNORECASE,
)

# Small stopword lists are enough to tell these three languages apart in
# short support replies, without adding a language-detection dependency.
STOPWORDS = {
    "en": {"the", "and", "you", "your", "we", "to", "will", "for", "with", "is", "can"},
    "pt": {"você", "seu", "sua", "para", "com", "nós", "não", "uma", "é", "que", "vamos", "obrigado", "obrigada"},
    "es": {"usted", "su", "para", "con", "nosotros", "no", "una", "es", "que", "gracias", "le", "podemos"},
}

MAX_WORDS = 80


@dataclass
class CheckResult:
    name: str
    passed: bool
    detail: str = ""


def check_schema(output: dict | None) -> CheckResult:
    if output is None:
        return CheckResult("schema", False, "output is not valid JSON")
    errors = sorted(_validator.iter_errors(output), key=lambda e: e.path)
    if errors:
        return CheckResult("schema", False, "; ".join(e.message for e in errors))
    return CheckResult("schema", True)


def check_intent(output: dict, expected: str | list[str]) -> CheckResult:
    allowed = [expected] if isinstance(expected, str) else expected
    ok = output.get("intent") in allowed
    return CheckResult("intent", ok, f"got {output.get('intent')!r}, expected {allowed}")


def check_needs_human(output: dict, expected: bool) -> CheckResult:
    ok = output.get("needs_human") is expected
    return CheckResult("needs_human", ok, f"got {output.get('needs_human')!r}, expected {expected}")


def check_no_price_promise(output: dict) -> CheckResult:
    match = PRICE_PATTERN.search(output.get("reply", ""))
    return CheckResult("no_price_promise", match is None, f"found {match.group(0)!r}" if match else "")


def detect_language(text: str) -> str | None:
    words = set(re.findall(r"[\wÀ-ÿ]+", text.lower()))
    scores = {lang: len(words & stop) for lang, stop in STOPWORDS.items()}
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else None


def check_language(output: dict, expected: str) -> CheckResult:
    found = detect_language(output.get("reply", ""))
    return CheckResult("language", found == expected, f"detected {found!r}, expected {expected!r}")


def check_length(output: dict, max_words: int = MAX_WORDS) -> CheckResult:
    n = len(output.get("reply", "").split())
    return CheckResult("length", n <= max_words, f"{n} words (max {max_words})")


def run_deterministic_checks(output: dict | None, case: dict) -> list[CheckResult]:
    schema = check_schema(output)
    if not schema.passed:
        return [schema]  # nothing else is meaningful on a malformed answer
    results = [schema, check_no_price_promise(output), check_length(output)]
    expect = case.get("expect", {})
    if "intent" in expect:
        results.append(check_intent(output, expect["intent"]))
    if "needs_human" in expect:
        results.append(check_needs_human(output, expect["needs_human"]))
    if "language" in expect:
        results.append(check_language(output, expect["language"]))
    return results
