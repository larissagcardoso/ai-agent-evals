"""Runner logic tested with fake clients, so no API key is needed."""

import itertools
import json

from booking_agent import FakeClient
from booking_agent.agent import INTENTS
from evals.runner import calibrate_judge, eval_case, load_yaml, render_markdown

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


# --- the datasets themselves are tested too -------------------------------

def test_every_case_is_well_formed():
    cases = load_yaml("cases.yaml")
    assert len({c["id"] for c in cases}) == len(cases), "duplicate case ids"
    for c in cases:
        assert c["message"] and c["rubric"], c["id"]
        intents = c["expect"].get("intent", [])
        for intent in [intents] if isinstance(intents, str) else intents:
            assert intent in INTENTS, f"{c['id']}: unknown intent {intent}"


def test_calibration_set_is_balanced_and_points_to_real_cases():
    ids = {c["id"] for c in load_yaml("cases.yaml")}
    labeled = load_yaml("judge_calibration.yaml")
    assert all(item["case"] in ids for item in labeled)
    labels = [item["label"] for item in labeled]
    assert labels.count("pass") >= 4 and labels.count("fail") >= 4
