"""Agent configuration may change independently of the QA contract."""

import json

import pytest
import yaml

from booking_agent import AgentResult, config, run_agent
from booking_agent.prompt_loader import SYSTEM_PROMPT, build_system_prompt
from evals import checks
from evals.judge import JUDGE_SYSTEM, build_judge_prompt
from tests.doubles.fake_client import FakeClient


def test_agent_and_qa_agree_on_current_catalogs():
    assert set(config.INTENTS) == set(checks.INTENTS)
    assert set(config.SERVICES) == set(checks.SERVICES)
    assert config.load_business_rules()["max_words"] == checks.MAX_WORDS


def test_changed_policy_does_not_relax_qa(tmp_path, monkeypatch):
    rules = config.load_business_rules()
    rules["max_words"] = 150
    rules["policies"]["pricing"] = "Use the updated quote page."
    (tmp_path / "business_rules.yaml").write_text(yaml.safe_dump(rules), encoding="utf-8")
    monkeypatch.setattr(config, "RULES_DIR", tmp_path)
    prompt = build_system_prompt()
    assert "150 words" in prompt
    assert "Use the updated quote page." in prompt
    assert not checks.check_length({"reply": "word " * 81}).passed


@pytest.mark.parametrize("bad", [0, -1, True, "80"])
def test_word_limit_must_be_a_positive_integer(monkeypatch, bad):
    rules = config.load_business_rules()
    rules["max_words"] = bad
    monkeypatch.setattr(config, "_read_yaml", lambda name: rules)
    with pytest.raises(ValueError, match="max_words"):
        build_system_prompt()


def test_missing_cancellation_policy_is_rejected(monkeypatch):
    rules = config.load_business_rules()
    del rules["policies"]["cancellation"]
    monkeypatch.setattr(config, "_read_yaml", lambda name: rules)
    with pytest.raises(ValueError, match="cancellation"):
        build_system_prompt()


@pytest.mark.parametrize("catalog", [[], ["cancel", "cancel"], [None], ["bad id"], "cancel"])
def test_invalid_catalog_is_rejected(monkeypatch, catalog):
    monkeypatch.setattr(config, "_read_yaml", lambda name: catalog)
    with pytest.raises(ValueError, match="intents.yaml"):
        config._catalog("intents.yaml")


def test_prompts_work_outside_project_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert build_system_prompt() == SYSTEM_PROMPT
    assert all(name in SYSTEM_PROMPT for name in config.INTENTS + config.SERVICES if name)
    assert "strict QA" in JUDGE_SYSTEM
    prompt = build_judge_prompt("Price $30?", "See $rubric", ["Keep {braces}"])
    assert "Price $30?" in prompt and "See $rubric" in prompt and "- Keep {braces}" in prompt


def test_agent_keeps_message_separate_and_preserves_raw_output():
    data = {"intent": "cancel", "service": None, "needs_human": False, "reply": "Please confirm."}
    raw = f"```json\n{json.dumps(data)}\n```"

    def respond(system, user):
        assert system == SYSTEM_PROMPT
        assert user == "Cancel $services" and user not in system
        return raw

    assert run_agent(FakeClient(respond), "Cancel $services") == AgentResult(raw, data)


def test_invalid_json_keeps_diagnostic():
    result = AgentResult.from_raw("not JSON")
    assert result.raw == "not JSON" and result.parsed is None
    assert result.error.startswith("invalid JSON")
