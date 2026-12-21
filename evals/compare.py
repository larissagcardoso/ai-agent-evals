"""Compare Anthropic agent models using one calibrated judge."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from booking_agent import create_llm_client  # noqa: E402

from .runner import (  # noqa: E402
    calibrate_judge,
    compare_models,
    load_yaml,
    render_comparison_markdown,
    select_cases,
)

DEFAULT_AGENT_MODELS = (
    "claude-haiku-5-5",
    "claude-sonnet-5-5",
    "claude-opus-4-8",
)
DEFAULT_JUDGE_MODEL = "claude-opus-5-6"
MIN_JUDGE_AGREEMENT = 0.9


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--agent-model", action="append", dest="agent_models",
                        help="agent model to compare; repeat for each model")
    parser.add_argument("--judge-model", default=DEFAULT_JUDGE_MODEL,
                        help=f"fixed judge model (default: {DEFAULT_JUDGE_MODEL})")
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--threshold", type=float, default=0.8)
    parser.add_argument("--case", action="append", help="run only these case ids")
    parser.add_argument("--out", default="reports/model-comparison.md")
    args = parser.parse_args()

    agent_models = args.agent_models or DEFAULT_AGENT_MODELS
    if len(agent_models) < 2:
        parser.error("provide at least two --agent-model values to compare")
    if len(set(agent_models)) != len(agent_models):
        parser.error("agent model IDs must be unique")
    if args.samples < 1:
        parser.error("--samples must be at least 1")
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")

    all_cases = load_yaml("cases.yaml")
    try:
        cases = select_cases(all_cases, args.case)
    except ValueError as exc:
        parser.error(str(exc))

    client = create_llm_client("anthropic")
    calibration = calibrate_judge(
        client, all_cases, load_yaml("judge_calibration.yaml"), judge_model=args.judge_model
    )
    print(f"Judge agreement with human labels: {calibration.agreement:.0%}")
    if calibration.agreement < MIN_JUDGE_AGREEMENT:
        print("Judge is not reliable enough; no model comparison was run.")
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(
            render_comparison_markdown({}, args.judge_model, calibration), encoding="utf-8"
        )
        return 2

    comparisons = compare_models(
        client, client, cases, agent_models, args.judge_model, args.samples, args.threshold
    )
    for model, reports in comparisons.items():
        passed = sum(report.passed for report in reports)
        total_samples = sum(len(report.samples) for report in reports)
        passed_samples = sum(sample.passed for report in reports for sample in report.samples)
        rate = passed_samples / total_samples if total_samples else 0
        print(f"{model}: {rate:.0%} overall; {passed}/{len(reports)} cases meet threshold")

    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(
        render_comparison_markdown(comparisons, args.judge_model, calibration), encoding="utf-8"
    )
    print(f"\nComparison report written to {args.out}")
    return 0 if all(report.passed for reports in comparisons.values() for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
