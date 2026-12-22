"""Compare Anthropic agent models using one calibrated judge."""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import anthropic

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


def _api_error_message(exc: anthropic.APIError) -> str:
    # Only expose controlled text in CI logs and artifacts, never raw API payloads.
    if not isinstance(exc, anthropic.APIStatusError):
        return "Anthropic API request failed. Check connectivity and provider availability."
    status = exc.status_code
    if status == 400 and "credit balance is too low" in str(exc).lower():
        return (
            "Insufficient Anthropic API credits (HTTP 400). Check the organization linked "
            "to ANTHROPIC_API_KEY and add credits at https://platform.claude.com/buy_credits "
            "before rerunning."
        )
    if status == 402:
        return "Anthropic billing error (HTTP 402). Check Plans & Billing in the Claude Console."
    if status in (401, 403):
        return f"Anthropic access denied (HTTP {status}). Check ANTHROPIC_API_KEY and model access."
    return f"Anthropic API request failed (HTTP {status}). Check the model configuration and API status."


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

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    stage = "judge calibration"
    try:
        client = create_llm_client("anthropic")
        calibration = calibrate_judge(
            client, all_cases, load_yaml("judge_calibration.yaml"), judge_model=args.judge_model
        )
        print(f"Judge agreement with human labels: {calibration.agreement:.0%}")
        if calibration.agreement < MIN_JUDGE_AGREEMENT:
            print("Judge is not reliable enough; no model comparison was run.")
            out.write_text(
                render_comparison_markdown({}, args.judge_model, calibration), encoding="utf-8"
            )
            return 2

        stage = "model comparison"
        comparisons = compare_models(
            client, client, cases, agent_models, args.judge_model, args.samples, args.threshold
        )
    except anthropic.APIError as exc:
        message = f"Stopped during {stage}. {_api_error_message(exc)}"
        prefix = "::error::" if os.getenv("GITHUB_ACTIONS") == "true" else "Error: "
        print(prefix + message, file=sys.stderr)
        out.write_text(f"# Model comparison incomplete\n\n{message}\n", encoding="utf-8")
        return 3

    for model, reports in comparisons.items():
        passed = sum(report.passed for report in reports)
        total_samples = sum(len(report.samples) for report in reports)
        passed_samples = sum(sample.passed for report in reports for sample in report.samples)
        rate = passed_samples / total_samples if total_samples else 0
        print(f"{model}: {rate:.0%} overall; {passed}/{len(reports)} cases meet threshold")

    out.write_text(
        render_comparison_markdown(comparisons, args.judge_model, calibration), encoding="utf-8"
    )
    print(f"\nComparison report written to {args.out}")
    return 0 if all(report.passed for reports in comparisons.values() for report in reports) else 1


if __name__ == "__main__":
    raise SystemExit(main())
