"""Run live evals against the configured LLM provider."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from booking_agent import create_llm_client  # noqa: E402

from .runner import calibrate_judge, eval_case, load_yaml, render_markdown, select_cases  # noqa: E402

MIN_JUDGE_AGREEMENT = 0.9


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples", type=int, default=5)
    parser.add_argument("--threshold", type=float, default=0.8, help="min pass rate per case")
    parser.add_argument("--case", action="append", help="run only these case ids")
    parser.add_argument("--calibrate", action="store_true", help="validate the judge before the evals")
    parser.add_argument("--no-judge", action="store_true", help="deterministic checks only")
    parser.add_argument("--out", default="reports/latest.md")
    parser.add_argument("--provider", choices=["anthropic", "openai"],
                        help="LLM provider (default: LLM_PROVIDER or anthropic)")
    parser.add_argument("--agent-model", help="model used by the agent")
    parser.add_argument("--judge-model", help="model used by the judge")
    args = parser.parse_args()

    if args.samples < 1:
        parser.error("--samples must be at least 1")
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be between 0 and 1")

    if args.provider:
        os.environ["LLM_PROVIDER"] = args.provider
    if args.agent_model:
        os.environ["AGENT_MODEL"] = args.agent_model
    if args.judge_model:
        os.environ["JUDGE_MODEL"] = args.judge_model

    try:
        cases = select_cases(load_yaml("cases.yaml"), args.case)
    except ValueError as exc:
        parser.error(str(exc))
    client = create_llm_client(args.provider)

    calibration = None
    if args.calibrate:
        calibration = calibrate_judge(client, load_yaml("cases.yaml"), load_yaml("judge_calibration.yaml"))
        print(f"Judge agreement with human labels: {calibration.agreement:.0%}")
        if calibration.agreement < MIN_JUDGE_AGREEMENT:
            print("Judge is not reliable enough; fix the judge prompt or rubric before trusting the evals.")
            Path(args.out).parent.mkdir(exist_ok=True)
            Path(args.out).write_text(render_markdown([], calibration), encoding="utf-8")
            return 2

    reports = []
    for case in cases:
        report = eval_case(client, None if args.no_judge else client, case, args.samples, args.threshold)
        print(f"{'PASS' if report.passed else 'FAIL'}  {case['id']:<20} {report.pass_rate:.0%}")
        reports.append(report)

    Path(args.out).parent.mkdir(exist_ok=True)
    Path(args.out).write_text(render_markdown(reports, calibration), encoding="utf-8")
    print(f"\nReport written to {args.out}")
    return 0 if all(r.passed for r in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
