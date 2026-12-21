from types import SimpleNamespace

import pytest

from booking_agent.llm import ClaudeClient, OpenAIClient, TokenUsage, create_llm_client


def test_create_llm_client_rejects_unknown_provider():
    with pytest.raises(ValueError, match="Unsupported LLM provider"):
        create_llm_client("unknown")


def test_openai_client_maps_messages_and_returns_text():
    captured = {}

    def create(**kwargs):
        captured.update(kwargs)
        message = SimpleNamespace(content="hello")
        usage = SimpleNamespace(prompt_tokens=7, completion_tokens=3)
        return SimpleNamespace(choices=[SimpleNamespace(message=message)], usage=usage)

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
    assert client.last_usage == TokenUsage(input_tokens=7, output_tokens=3)
    assert captured["model"] == "gpt-4o-mini"
    assert captured["messages"] == [
        {"role": "system", "content": "system prompt"},
        {"role": "user", "content": "customer message"},
    ]


def test_anthropic_client_records_token_usage():
    response = SimpleNamespace(
        content=[SimpleNamespace(type="text", text="hello")],
        usage=SimpleNamespace(input_tokens=11, output_tokens=4),
    )
    client = ClaudeClient.__new__(ClaudeClient)
    client._client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))

    result = client.complete(
        model="claude-haiku-5-5",
        system="system prompt",
        user="customer message",
        temperature=0.2,
        max_tokens=100,
    )

    assert result == "hello"
    assert client.last_usage == TokenUsage(input_tokens=11, output_tokens=4)
