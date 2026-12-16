from types import SimpleNamespace

import pytest

from booking_agent.llm import OpenAIClient, create_llm_client


def test_create_llm_client_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        create_llm_client("unknown")


def test_openai_client_maps_messages_and_returns_text():
    captured = {}

    def create(**kwargs):
        captured.update(kwargs)
        message = SimpleNamespace(content="hello")
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = OpenAIClient.__new__(OpenAIClient)
    client._client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create))
    )

    result = client.complete(
        model="gpt-4o-mini",
        system="system prompt",
        user="customer message",
        temperature=0.2,
        max_tokens=100,
    )

    assert result == "hello"
    assert captured["model"] == "gpt-4o-mini"
    assert captured["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "customer message"},
    ]
