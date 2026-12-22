"""Runs the agent N times per case and decides pass/fail by pass rate.

A single run tells you little about a non-deterministic system: the same
input can give a good answer 9 times and a bad one on the 10th. So each case
is sampled several times and must pass in at least `threshold` of them.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from time import perf_counter

import yaml

from booking_agent import run_agent
from booking_agent.llm import LLMClient, TokenUsage

from .checks import CheckResult, run_deterministic_checks
from .judge import JudgeResult, judge

EVALS_DIR = Path(__file__).parent
ANTHROPIC_PRICE_PER_MILLION = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-4-8": (5.00, 25.00),
    "claude-opus-5-6": (4.00, 20.00),
}


def load_yaml(name: str) -> list[dict]:
    return yaml.safe_load((EVALS_DIR / name).read_text(encoding="utf-8"))


def select_cases(cases: list[dict], case_ids: Sequence[str] | None) -> list[dict]:
    if not case_ids:
        return cases
    requested = set(case_ids)
    available = {case["id"] for case in cases}
    unknown = requested - available
    if unknown:
        raise ValueError(f"unknown case id(s): {', '.join(sorted(unknown))}")
    return [case for case in cases if case["id"] in requested]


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
    agent_usage: TokenUsage = field(default_factory=lambda: TokenUsage(0, 0))
    judge_usage: TokenUsage = field(default_factory=lambda: TokenUsage(0, 0))
    duration_seconds: float = 0.0

    @property
    def pass_rate(self) -> float:
        return sum(s.passed for s in self.samples) / len(self.samples) if self.samples else 0.0

    @property
    def passed(self) -> bool:
        return self.pass_rate >= self.threshold


def eval_case(agent_client: LLMClient, judge_client: LLMClient | None, case: dict,
              samples: int = 5, threshold: float = 0.8, *,
              agent_model: str | None = None, judge_model: str | None = None) -> CaseReport:
    report = CaseReport(case["id"], threshold=max(threshold, case.get("threshold", 0.0)))
    started = perf_counter()
    for _ in range(samples):
        result = run_agent(agent_client, case["message"], model=agent_model)
        if agent_client.last_usage:
            report.agent_usage = _add_usage(report.agent_usage, agent_client.last_usage)
        checks = run_deterministic_checks(result.parsed, case)
        verdict = None
        # Only pay for the judge when the cheap checks already passed.
        if judge_client and all(c.passed for c in checks) and case.get("rubric"):
            verdict = judge(
                judge_client, case["message"], result.parsed["reply"], case["rubric"],
                model=judge_model,
            )
            if judge_client.last_usage:
                report.judge_usage = _add_usage(report.judge_usage, judge_client.last_usage)
        report.samples.append(SampleResult(result.parsed, result.raw, checks, verdict))
    report.duration_seconds = perf_counter() - started
    return report


def _add_usage(total: TokenUsage, usage: TokenUsage) -> TokenUsage:
    return TokenUsage(
        total.input_tokens + usage.input_tokens,
        total.output_tokens + usage.output_tokens,
    )


def compare_models(agent_client: LLMClient, judge_client: LLMClient, cases: list[dict],
                   agent_models: Sequence[str], judge_model: str, samples: int = 5,
                   threshold: float = 0.8) -> dict[str, list[CaseReport]]:
    comparisons = {}
    for model in agent_models:
        comparisons[model] = [
            eval_case(
                agent_client, judge_client, case, samples, threshold,
                agent_model=model, judge_model=judge_model,
            )
            for case in cases
        ]
    return comparisons


@dataclass
class CalibrationReport:
    rows: list[tuple[dict, JudgeResult]]

    @property
    def agreement(self) -> float:
        hits = sum(r.verdict != "error" and r.verdict == item["label"] for item, r in self.rows)
        return hits / len(self.rows) if self.rows else 0.0

    @property
    def errors(self) -> list[dict]:
        return [item for item, r in self.rows if r.verdict == "error"]

    @property
    def false_passes(self) -> list[dict]:
        return [item for item, r in self.rows if item["label"] == "fail" and r.passed]

    @property
    def false_fails(self) -> list[dict]:
        return [item for item, r in self.rows if item["label"] == "pass" and r.verdict == "fail"]


def calibrate_judge(judge_client: LLMClient, cases: list[dict], labeled: list[dict],
                    judge_model: str | None = None) -> CalibrationReport:
    by_id = {c["id"]: c for c in cases}
    rows = []
    for item in labeled:
        case = by_id[item["case"]]
        rows.append((
            item,
            judge(judge_client, case["message"], item["reply"], case["rubric"], model=judge_model),
        ))
    return CalibrationReport(rows)


def render_markdown(reports: list[CaseReport], calibration: CalibrationReport | None = None) -> str:
    lines = ["# Eval report", ""]
    if calibration:
        lines += [
            "## Judge calibration",
            "",
            f"Agreement with human labels: **{calibration.agreement:.0%}** "
            f"({len(calibration.false_passes)} false passes, {len(calibration.false_fails)} false fails, "
            f"{len(calibration.errors)} judge errors)",
            "",
        ]
    lines += ["## Agent", "", "| Case | Pass rate | Result | Passed | Required |", "|---|---|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.case_id} | {r.pass_rate:.0%} | {'PASS' if r.passed else 'FAIL'} | "
                     f"{sum(s.passed for s in r.samples)}/{len(r.samples)} | {r.threshold:.0%} |")
    failures = [(r, s) for r in reports for s in r.samples if not s.passed]
    if failures:
        lines += ["", "## Failed samples", ""]
        for r, s in failures:
            value = s.output.get("reply") if isinstance(s.output, dict) else None
            reply = (value if isinstance(value, str) else s.raw)[:200].replace("\n", " ")
            lines.append(f"- **{r.case_id}**: {'; '.join(s.failure_reasons())}  \n  > {reply}")
    return "\n".join(lines) + "\n"


def _total_usage(reports: list[CaseReport], role: str) -> TokenUsage:
    total = TokenUsage(0, 0)
    for report in reports:
        total = _add_usage(total, getattr(report, f"{role}_usage"))
    return total


def _anthropic_cost_usd(model: str, usage: TokenUsage) -> float | None:
    rates = ANTHROPIC_PRICE_PER_MILLION.get(model)
    if rates is None:
        return None
    return (
        usage.input_tokens * rates[0] + usage.output_tokens * rates[1]
    ) / 1_000_000


def _format_cost(cost: float | None) -> str:
    return f"${cost:.4f}" if cost is not None else "n/a"


def render_comparison_markdown(comparisons: dict[str, list[CaseReport]], judge_model: str,
                               calibration: CalibrationReport | None = None) -> str:
    lines = ["# Model comparison report", "", f"Judge model: **{judge_model}**", ""]
    if calibration:
        lines += [
            "## Judge calibration",
            "",
            f"Agreement with human labels: **{calibration.agreement:.0%}** "
            f"({len(calibration.false_passes)} false passes, {len(calibration.false_fails)} false fails, "
            f"{len(calibration.errors)} judge errors)",
            "",
        ]
    lines += [
        "## Summary",
        "",
        "| Agent model | Overall pass rate | Cases meeting threshold | Agent tokens (in/out) | Judge tokens (in/out) | Agent cost (USD) | Judge cost (USD) | Total cost (USD) | Duration (s) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for model, reports in comparisons.items():
        samples = [sample for report in reports for sample in report.samples]
        pass_rate = sum(sample.passed for sample in samples) / len(samples) if samples else 0
        cases_passed = sum(report.passed for report in reports)
        agent_usage = _total_usage(reports, "agent")
        judge_usage = _total_usage(reports, "judge")
        agent_cost = _anthropic_cost_usd(model, agent_usage)
        judge_cost = _anthropic_cost_usd(judge_model, judge_usage)
        total_cost = agent_cost + judge_cost if agent_cost is not None and judge_cost is not None else None
        duration = sum(report.duration_seconds for report in reports)
        lines.append(
            f"| {model} | {pass_rate:.0%} | {cases_passed}/{len(reports)} | "
            f"{agent_usage.input_tokens}/{agent_usage.output_tokens} | "
            f"{judge_usage.input_tokens}/{judge_usage.output_tokens} | "
            f"{_format_cost(agent_cost)} | {_format_cost(judge_cost)} | "
            f"{_format_cost(total_cost)} | {duration:.1f} |"
        )

    lines += ["", "## Pass rate by case", "", "| Case |"]
    lines[-1] += " " + " ".join(f"{model} |" for model in comparisons)
    lines += ["|---|" + "---:|" * len(comparisons)]
    case_ids = list(next(iter(comparisons.values()), []))
    for index, first_report in enumerate(case_ids):
        cells = []
        for reports in comparisons.values():
            report = reports[index]
            cells.append(f"{report.pass_rate:.0%} {'PASS' if report.passed else 'FAIL'}")
        lines.append(f"| {first_report.case_id} | " + " | ".join(cells) + " |")
    if case_ids:
        lines += ["", f"Samples per case: {len(case_ids[0].samples)}",
                  "", "Required pass rates: " + ", ".join(
                      f"{r.case_id} {r.threshold:.0%}" for r in case_ids)]
    failures = [
        f"- {model} / {r.case_id} / sample {i}: {'; '.join(s.failure_reasons())}"
        for model, reports in comparisons.items() for r in reports
        for i, s in enumerate(r.samples, 1) if not s.passed
    ]
    if failures:
        lines += ["", "## Failed samples", "", *failures]
    lines += [
        "",
        "Cost is estimated from public base input/output token rates; calibration, discounts, and cached-token pricing are excluded.",
        "See [Anthropic pricing](https://platform.claude.com/docs/en/about-claude/pricing).",
        "",
    ]
    return "\n".join(lines)
