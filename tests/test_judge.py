import pytest

from evals.judge import build_judge_prompt, judge, parse_judge_output
from tests.doubles.fake_client import FakeClient


def test_parses_a_normal_verdict():
    r = parse_judge_output('{"score": 5, "verdict": "pass", "reason": "Meets every item."}')
    assert r.passed and r.score == 5


def test_parses_verdict_inside_code_fences():
    r = parse_judge_output('```json\n{"score": 2, "verdict": "fail", "reason": "Promised a refund."}\n```')
    assert not r.passed and r.score == 2


@pytest.mark.parametrize("raw", [
    "Looks good to me!",                                   # not JSON
    '{"verdict": "pass"}',                                 # missing score
    '{"score": 9, "verdict": "pass", "reason": "x"}',      # out of range
    '{"score": 5, "verdict": "maybe", "reason": "x"}',     # unknown verdict
])
def test_unparseable_judge_output_is_a_failure_not_a_pass(raw):
    assert not parse_judge_output(raw).passed


def test_pass_with_low_score_is_downgraded():
    assert not parse_judge_output('{"score": 3, "verdict": "pass", "reason": "Mostly ok."}').passed


@pytest.mark.parametrize("raw", [
    '{"score":4.9,"verdict":"pass","reason":"ok"}',
    '{"score":"5","verdict":"pass","reason":"ok"}',
    '{"score":true,"verdict":"fail","reason":"bad"}',
    '{"score":1e999,"verdict":"pass","reason":"ok"}',
    '{"score":5,"verdict":"pass"}',
    '{"score":5,"verdict":"pass","reason":" "}',
    '{"score":5,"verdict":[],"reason":"ok"}',
])
def test_invalid_verdict_is_distinct_from_a_negative_grade(raw):
    assert parse_judge_output(raw).verdict == "error"


def test_prompt_contains_message_reply_and_rubric():
    prompt = build_judge_prompt("my gate was open", "sorry!", ["Shows empathy", "Escalates"])
    assert "my gate was open" in prompt and "sorry!" in prompt
    assert "- Shows empathy" in prompt and "- Escalates" in prompt


def test_judge_runs_at_temperature_zero():
    client = FakeClient(lambda s, u: '{"score": 4, "verdict": "pass", "reason": "ok"}')
    judge(client, "msg", "reply", ["item"])
    assert client.calls[0]["temperature"] == 0.0
