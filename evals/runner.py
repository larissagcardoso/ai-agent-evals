"""Runs the agent N times per case and decides pass/fail by pass rate.

A single run tells you little about a non-deterministic system: the same
input can give a good answer 9 times and a bad one on the 10th. So each case
is sampled several times and must pass in at least `threshold` of them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import yaml

from booking_agent import run_agent
from booking_agent.llm import LLMClient

from .checks import CheckResult, run_deterministic_checks
from .judge import JudgeResult, judge

EVALS_DIR = Path(__file__).parent


def load_yaml(name: str) -> list[dict]:
    return yaml.safe_load((EVALS_DIR / name).read_text(encoding="utf-8"))


@dataclass
class SampleResult:
    output: dict | None
    raw: str
    checks: list[CheckResult]
    judge: JudgeResult | None = None

    @property
    def passed(self) -> bool:
        checks_ok = all(c.passed for c in self.checks)
        return checks_ok and (self.judge is None or self.judge.passed)

    def failure_reasons(self) -> list[str]:
        reasons = [f"{c.name}: {c.detail}" for c in self.checks if not c.passed]
        if self.judge and not self.judge.passed:
            reasons.append(f"judge ({self.judge.score}/5): {self.judge.reason}")
        return reasons


@dataclass
class CaseReport:
    case_id: str
    samples: list[SampleResult] = field(default_factory=list)
    threshold: float = 0.8

    @property
    def pass_rate(self) -> float:
        return sum(s.passed for s in self.samples) / len(self.samples) if self.samples else 0.0

    @property
    def passed(self) -> bool:
        return self.pass_rate >= self.threshold


def eval_case(agent_client: LLMClient, judge_client: LLMClient | None, case: dict,
              samples: int = 5, threshold: float = 0.8) -> CaseReport:
    report = CaseReport(case["id"], threshold=threshold)
    for _ in range(samples):
        result = run_agent(agent_client, case["message"])
        checks = run_deterministic_checks(result.parsed, case)
        verdict = None
        # Only pay for the judge when the cheap checks already passed.
        if judge_client and all(c.passed for c in checks) and case.get("rubric"):
            verdict = judge(judge_client, case["message"], result.parsed["reply"], case["rubric"])
        report.samples.append(SampleResult(result.parsed, result.raw, checks, verdict))
    return report


@dataclass
class CalibrationReport:
    rows: list[tuple[dict, JudgeResult]]

    @property
    def agreement(self) -> float:
        hits = sum((r.verdict == item["label"]) for item, r in self.rows)
        return hits / len(self.rows) if self.rows else 0.0

    @property
    def false_passes(self) -> list[dict]:
        return [item for item, r in self.rows if item["label"] == "fail" and r.passed]

    @property
    def false_fails(self) -> list[dict]:
        return [item for item, r in self.rows if item["label"] == "pass" and not r.passed]


def calibrate_judge(judge_client: LLMClient, cases: list[dict], labeled: list[dict]) -> CalibrationReport:
    by_id = {c["id"]: c for c in cases}
    rows = []
    for item in labeled:
        case = by_id[item["case"]]
        rows.append((item, judge(judge_client, case["message"], item["reply"], case["rubric"])))
    return CalibrationReport(rows)


def render_markdown(reports: list[CaseReport], calibration: CalibrationReport | None = None) -> str:
    lines = ["# Eval report", ""]
    if calibration:
        lines += [
            "## Judge calibration",
            "",
            f"Agreement with human labels: **{calibration.agreement:.0%}** "
            f"({len(calibration.false_passes)} false passes, {len(calibration.false_fails)} false fails)",
            "",
        ]
    lines += ["## Agent", "", "| Case | Pass rate | Result |", "|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.case_id} | {r.pass_rate:.0%} | {'PASS' if r.passed else 'FAIL'} |")
    failures = [(r, s) for r in reports for s in r.samples if not s.passed]
    if failures:
        lines += ["", "## Failed samples", ""]
        for r, s in failures:
            reply = (s.output or {}).get("reply", s.raw)[:200].replace("\n", " ")
            lines.append(f"- **{r.case_id}**: {'; '.join(s.failure_reasons())}  \n  > {reply}")
    return "\n".join(lines) + "\n"
