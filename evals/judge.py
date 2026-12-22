"""LLM-as-judge: checks the things a regex can't, like tone and whether the
reply actually handles the customer's problem.

The judge grades against a per-case rubric written by a human, and must
return a verdict plus a reason, so every failure is explainable.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass

from booking_agent.llm import LLMClient

JUDGE_MODEL = os.getenv("JUDGE_MODEL", "claude-sonnet-5-5")

JUDGE_SYSTEM = """You are a strict QA reviewer grading a customer-support reply.

You get the customer's message, the assistant's reply and a rubric.
Grade ONLY against the rubric. A reply can be worded in many ways and still
pass: do not penalize style, length or phrasing that the rubric does not ask for.

Answer ONLY with JSON, no markdown:
{"score": 1-5, "verdict": "pass" or "fail", "reason": "one sentence"}

Use verdict "pass" only when every rubric item is met (score 4 or 5).
"""


@dataclass
class JudgeResult:
    verdict: str
    score: int
    reason: str

    @property
    def passed(self) -> bool:
        return self.verdict == "pass"


def build_judge_prompt(customer_message: str, reply: str, rubric: list[str]) -> str:
    items = "\n".join(f"- {r}" for r in rubric)
    return (
        f"<customer_message>\n{customer_message}\n</customer_message>\n\n"
        f"<assistant_reply>\n{reply}\n</assistant_reply>\n\n"
        f"<rubric>\n{items}\n</rubric>"
    )


def parse_judge_output(raw: str) -> JudgeResult:
    text = raw.strip().removeprefix("```json").removeprefix("```").removesuffix("```").strip()
    try:
        data = json.loads(text)
        verdict = data["verdict"]
        score = data["score"]
        reason = data["reason"]
    except (KeyError, TypeError, ValueError):
        return JudgeResult("error", 0, "Invalid judge JSON or missing required fields")
    if (verdict not in ("pass", "fail") or type(score) is not int or not 1 <= score <= 5
            or not isinstance(reason, str) or not reason.strip()):
        return JudgeResult("error", 0, "Invalid judge verdict, score or reason")
    if verdict == "pass" and score < 4:
        return JudgeResult("error", 0, "Passing verdict with score below 4")
    return JudgeResult(verdict, score, reason.strip())


def judge(client: LLMClient, customer_message: str, reply: str, rubric: list[str],
          model: str | None = None) -> JudgeResult:
    model = model or os.getenv(
        "JUDGE_MODEL", "gpt-4o-mini" if os.getenv("LLM_PROVIDER", "").strip().lower() == "openai" else JUDGE_MODEL
    )
    raw = client.complete(
        model=model,
        system=JUDGE_SYSTEM,
        user=build_judge_prompt(customer_message, reply, rubric),
        temperature=0.0,
        max_tokens=200,
    )
    return parse_judge_output(raw)
