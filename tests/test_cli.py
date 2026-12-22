import json
import sys

import pytest

from evals import compare, run
from evals.runner import load_yaml
from tests.doubles.fake_client import FakeClient


@pytest.mark.parametrize("cli", [run, compare])
@pytest.mark.parametrize("mode, expected", [("pass", 0), ("bad-service", 1), ("invalid-judge", 2)])
def test_cli_reports_in_nested_directories(cli, mode, expected, monkeypatch, tmp_path):
    out = tmp_path / "new" / "reports" / "eval.md"
    argv = ["eval", "--out", str(out), "--case", "book-mowing", "--samples", "1"]
    if cli is run:
        argv.append("--calibrate")
    monkeypatch.setattr(sys, "argv", argv)
    labels = load_yaml("judge_calibration.yaml")
    answers = iter(item["label"] for item in labels)

    def respond(system, user):
        if "strict QA" in system:
            verdict = next(answers, "pass")
            if mode == "invalid-judge" and verdict == "fail":
                return "invalid"
            return json.dumps({"verdict": verdict, "reason": "test",
                               "score": 5 if verdict == "pass" else 2})
        return json.dumps({"intent": "book_service", "needs_human": False,
                           "service": "pest_control" if mode == "bad-service" else "lawn_mowing",
                           "reply": "We can help you with lawn mowing."})

    client = FakeClient(respond)
    monkeypatch.setattr(cli, "create_llm_client", lambda provider: client)
    assert cli.main() == expected
    md = out.read_text(encoding="utf-8")
    models = 1 if cli is run else len(compare.DEFAULT_AGENT_MODELS)
    if mode == "invalid-judge":
        assert len(client.calls) == len(labels)
        assert "50%" in md and "judge errors" in md
    elif mode == "bad-service":
        assert len(client.calls) == len(labels) + models
        assert "FAIL" in md and "service" in md
    else:
        assert len(client.calls) == len(labels) + 2 * models
        assert "PASS" in md


def test_no_judge_cannot_start_calibration(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["eval", "--no-judge", "--calibrate"])
    with pytest.raises(SystemExit) as exc:
        run.main()
    assert exc.value.code == 2
