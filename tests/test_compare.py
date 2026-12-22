import sys
from unittest.mock import Mock

import anthropic
import pytest

from evals import compare
from tests.doubles.fake_client import FakeClient


@pytest.mark.parametrize("status, detail, expected", [
    (400, "Your credit balance is too low to access the Anthropic API.", "buy_credits"),
    (400, "Invalid model", "model configuration"),
    (402, "Payment required", "Plans & Billing"),
    (401, "Invalid key", "ANTHROPIC_API_KEY"),
])
def test_api_failure_during_calibration(tmp_path, monkeypatch, capsys, status, detail, expected):
    out = tmp_path / "reports" / "model-comparison.md"
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setattr(sys, "argv", ["compare", "--out", str(out)])

    def reject(system, user):
        response = Mock(status_code=status, headers={})
        raise anthropic.APIStatusError(
            f"{detail} private-payload", response=response, body=None
        )

    client = FakeClient(reject)
    monkeypatch.setattr(compare, "create_llm_client", lambda provider: client)
    assert compare.main() == 3
    assert len(client.calls) == 1
    report = out.read_text(encoding="utf-8")
    error = capsys.readouterr().err
    assert error.startswith("::error::")
    assert "incomplete" in report
    for text in (report, error):
        assert "judge calibration" in text
        assert expected in text
        assert "private-payload" not in text
        assert ("buy_credits" in text) == (expected == "buy_credits")


def test_credit_failure_after_calibration_replaces_stale_report(tmp_path, monkeypatch):
    out = tmp_path / "comparison.md"
    out.write_text("Old PASS", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["compare", "--out", str(out)])
    monkeypatch.setattr(compare, "calibrate_judge", lambda *a, **kw: Mock(agreement=1.0))

    def reject(system, user):
        raise anthropic.BadRequestError(
            "Your credit balance is too low to access the Anthropic API.",
            response=Mock(status_code=400, headers={}), body=None,
        )

    monkeypatch.setattr(compare, "create_llm_client", lambda provider: FakeClient(reject))
    assert compare.main() == 3
    report = out.read_text(encoding="utf-8")
    assert "Stopped during model comparison" in report
    assert "buy_credits" in report
    assert "Old PASS" not in report
