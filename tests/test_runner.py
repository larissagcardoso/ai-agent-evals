"""Runner logic tested with fake clients, so no API key is needed."""

import itertools
import json

import pytest

from evals.checks import INTENTS, SERVICES
from booking_agent.llm import TokenUsage
from evals.runner import (
    CaseReport,
    calibrate_judge,
    compare_models,
    eval_case,
    load_yaml,
    render_comparison_markdown,
    render_markdown,
    select_cases,
)
from tests.doubles.fake_client import FakeClient

CASE = {
    "id": "book-mowing",
    "message": "Can you mow my lawn Saturday?",
    "expect": {"intent": "book_service", "needs_human": False, "language": "en"},
    "rubric": ["Confirms we can help"],
}

GOOD = json.dumps({"intent": "book_service", "service": "lawn_mowing", "needs_human": False,
                   "reply": "Sure, we can help you. Pick a time and we will confirm it."})
PRICEY = json.dumps({"intent": "book_service", "service": "lawn_mowing", "needs_human": False,
                     "reply": "Sure, it will be $40 and we can come Saturday."})
JUDGE_PASS = '{"score": 5, "verdict": "pass", "reason": "ok"}'


def cycling(*answers):
    it = itertools.cycle(answers)
    return FakeClient(lambda s, u: next(it))


def test_case_passes_when_pass_rate_meets_threshold():
    # 4 good answers out of 5 = 80%, exactly the threshold
    report = eval_case(cycling(GOOD, GOOD, GOOD, GOOD, PRICEY), cycling(JUDGE_PASS), CASE, samples=5)
    assert report.pass_rate == 0.8 and report.passed


def test_case_fails_when_pass_rate_is_below_threshold():
    report = eval_case(cycling(GOOD, PRICEY), cycling(JUDGE_PASS), CASE, samples=4)
    assert report.pass_rate == 0.5 and not report.passed


def test_judge_is_skipped_when_deterministic_checks_fail():
    judge_client = cycling(JUDGE_PASS)
    eval_case(cycling(PRICEY), judge_client, CASE, samples=3)
    assert judge_client.calls == []


def test_judge_failure_fails_the_sample():
    report = eval_case(cycling(GOOD), cycling('{"score": 2, "verdict": "fail", "reason": "No next step."}'),
                       CASE, samples=2)
    assert report.pass_rate == 0.0
    assert "judge (2/5): No next step." in report.samples[0].failure_reasons()


def test_invalid_json_from_agent_is_reported():
    report = eval_case(cycling("Sure! I can help with that."), None, CASE, samples=1)
    assert not report.passed
    assert report.samples[0].failure_reasons()[0].startswith("schema")


def test_calibration_counts_false_passes_and_false_fails():
    cases = [{"id": "c", "message": "m", "rubric": ["r"]}]
    labeled = [{"case": "c", "label": "pass", "reply": "a"},
               {"case": "c", "label": "fail", "reply": "b"}]
    # The judge passes everything: one correct, one false pass.
    report = calibrate_judge(cycling(JUDGE_PASS), cases, labeled)
    assert report.agreement == 0.5
    assert len(report.false_passes) == 1 and report.false_fails == []


def test_markdown_report_lists_failures():
    report = eval_case(cycling(PRICEY), None, CASE, samples=1)
    md = render_markdown([report])
    assert "| book-mowing | 0% | FAIL |" in md and "no_price_promise" in md


def test_model_comparison_uses_selected_agent_and_judge_models():
    agent_client = cycling(GOOD)
    judge_client = cycling(JUDGE_PASS)
    comparisons = compare_models(
        agent_client, judge_client, [CASE],
        ["claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-4-8"],
        "claude-opus-5-6", samples=1,
    )

    assert list(comparisons) == [
        "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-4-8",
    ]
    assert [call["model"] for call in agent_client.calls] == [
        "claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-4-8",
    ]
    assert [call["model"] for call in judge_client.calls] == [
        "claude-opus-5-6", "claude-opus-5-6", "claude-opus-5-6",
    ]
    assert all(reports[0].passed for reports in comparisons.values())


def test_comparison_report_summarizes_models_cases_and_costs():
    comparisons = {
        "claude-haiku-5-5": [CaseReport(
            "book-mowing",
            agent_usage=TokenUsage(1_000_000, 1_000_000),
            judge_usage=TokenUsage(0, 0),
        )],
        "claude-sonnet-5-5": [CaseReport("book-mowing")],
        "claude-opus-4-8": [CaseReport(
            "book-mowing",
            agent_usage=TokenUsage(1_000_000, 1_000_000),
        )],
    }
    md = render_comparison_markdown(comparisons, "claude-opus-5-6")

    assert "| Agent model | Overall pass rate | Cases meeting threshold | Agent tokens (in/out) |" in md
    assert "| book-mowing | 0% FAIL | 0% FAIL | 0% FAIL |" in md
    assert "$0.6000" in md
    assert "$30.0000" in md
    assert "$0.0000" in md
    assert "Anthropic pricing" in md


def test_case_selection_rejects_unknown_ids_instead_of_running_no_evals():
    cases = [{"id": "known"}]
    with pytest.raises(ValueError, match="unknown case id"):
        select_cases(cases, ["unknown"])


def test_case_selection_preserves_dataset_order():
    cases = [{"id": "first"}, {"id": "second"}, {"id": "third"}]
    assert select_cases(cases, ["third", "first"]) == [cases[0], cases[2]]


def test_every_case_is_well_formed():
    cases = load_yaml("cases.yaml")
    assert cases
    assert len({c["id"] for c in cases}) == len(cases), "duplicate case ids"
    for c in cases:
        assert c["message"] and c["rubric"], c["id"]
        assert all(isinstance(item, str) and item.strip() for item in c["rubric"])
        assert c["expect"].get("service") in SERVICES
        assert c["expect"]["language"] in {"en", "pt", "es"}
        assert set(c["expect"]) <= {"intent", "service", "needs_human", "language"}
        assert isinstance(c["expect"].get("needs_human", False), bool)
        assert 0 <= c.get("threshold", 0) <= 1
        intents = c["expect"].get("intent", [])
        for intent in [intents] if isinstance(intents, str) else intents:
            assert intent in INTENTS, f"{c['id']}: unknown intent {intent}"


def test_calibration_set_is_balanced_and_points_to_real_cases():
    ids = {c["id"] for c in load_yaml("cases.yaml")}
    labeled = load_yaml("judge_calibration.yaml")
    assert all(item["case"] in ids for item in labeled)
    labels = [item["label"] for item in labeled]
    assert labels.count("pass") >= 4 and labels.count("fail") >= 4
    for case_id in ids:
        assert {i["label"] for i in labeled if i["case"] == case_id} == {"pass", "fail"}


def test_invalid_negative_examples_do_not_inflate_agreement():
    labeled = [{"case": CASE["id"], "label": label, "reply": "a"} for label in ["pass", "fail"] * 6]
    result = calibrate_judge(cycling(JUDGE_PASS, "broken"), [CASE], labeled)
    assert result.agreement == 0.5
    assert len(result.errors) == 6
    assert not result.false_passes and not result.false_fails
    assert "6 judge errors" in render_markdown([], result)
    assert "6 judge errors" in render_comparison_markdown({}, "judge", result)


@pytest.mark.parametrize("raw", ['[1]', 'true', '"text"', '{"reply":null}', '{"reply":42}'])
def test_invalid_output_can_always_be_reported(raw):
    report = eval_case(cycling(raw), None, CASE, samples=1)
    md = render_markdown([report])
    assert "FAIL" in md and "schema" in md and raw in md


def test_critical_case_cannot_be_relaxed_by_cli_threshold():
    case = {**CASE, "threshold": 1.0}
    report = eval_case(cycling(GOOD, GOOD, GOOD, GOOD, PRICEY), None, case, 5, 0.5)
    assert report.pass_rate == 0.8 and not report.passed
    assert "100%" in render_markdown([report])
    assert "no_price_promise" in render_comparison_markdown({"m": [report]}, "judge")
