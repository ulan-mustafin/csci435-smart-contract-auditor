import io
from types import SimpleNamespace
import json
import os
import urllib.request
from pathlib import Path

import pytest

from smart_contract_auditor import llm_client
from smart_contract_auditor.llm_client import AnthropicClient, OpenRouterClient, load_env_file


def fake_urlopen(answer: dict, requests: list) -> object:
    def urlopen(request: urllib.request.Request, timeout: float) -> io.BytesIO:
        requests.append(request)
        return io.BytesIO(json.dumps(answer).encode())

    return urlopen


def test_openrouter_sends_prompt_and_returns_content(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    requests: list = []
    answer = {"choices": [{"message": {"content": '{"vulnerabilities": []}'}}]}
    monkeypatch.setattr(llm_client.urllib.request, "urlopen", fake_urlopen(answer, requests))

    result = OpenRouterClient(model="openai/gpt-4o-mini").ask("Review this")

    assert result == '{"vulnerabilities": []}'
    request = requests[0]
    body = json.loads(request.data)
    assert request.full_url == OpenRouterClient.URL
    assert request.get_header("Authorization") == "Bearer test-key"
    assert body["model"] == "openai/gpt-4o-mini"
    assert body["messages"] == [{"role": "user", "content": "Review this"}]
    assert body["temperature"] == 0.0


def test_openrouter_reports_error_in_body(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENROUTER_API_KEY", "test-key")
    answer = {"error": {"code": 429, "message": "Rate limited"}}
    monkeypatch.setattr(llm_client.urllib.request, "urlopen", fake_urlopen(answer, []))

    with pytest.raises(RuntimeError, match="Rate limited"):
        OpenRouterClient(model="m").ask("x")


def test_openrouter_requires_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        OpenRouterClient(model="m")


def test_load_env_file_keeps_existing_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("EXISTING_KEY", "from-shell")
    monkeypatch.setenv("NEW_KEY", "")
    monkeypatch.delenv("NEW_KEY")
    env_file = tmp_path / ".env"
    env_file.write_text('# comment\nNEW_KEY="from-file"\nEXISTING_KEY=from-file\n', encoding="utf-8")

    load_env_file(env_file)

    assert os.environ["NEW_KEY"] == "from-file"
    assert os.environ["EXISTING_KEY"] == "from-shell"


class FakeAnthropic:
    requests: list[dict] = []

    def __init__(self, **options) -> None:
        self.options = options
        self.messages = SimpleNamespace(stream=self.stream)

    def stream(self, **request):
        FakeAnthropic.requests.append(request)
        message = self.message(request)

        class Stream:
            def __enter__(self):
                return SimpleNamespace(get_final_message=lambda: message, request_id="req_1")

            def __exit__(self, *exc):
                return False

        return Stream()

    @staticmethod
    def message(request):
        return SimpleNamespace(
            content=[SimpleNamespace(type="text", text='{"vulnerabilities": []}')],
            model=request["model"],
            stop_reason="end_turn",
            usage=SimpleNamespace(input_tokens=10, output_tokens=5),
        )


@pytest.mark.parametrize(
    "model, thinking, expected",
    [
        ("claude-sonnet-5-5", "off", {"type": "between_tools"}),
        ("claude-haiku-5-5", "off", {"type": "disabled"}),
        ("claude-sonnet-5-5", "adaptive", {"type": "adaptive"}),
    ],
)
def test_anthropic_request_and_metadata(
    monkeypatch: pytest.MonkeyPatch, model: str, thinking: str, expected: dict
) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    monkeypatch.setattr(llm_client.anthropic, "Anthropic", FakeAnthropic)
    FakeAnthropic.requests = []

    completion = AnthropicClient(model, effort="high", thinking=thinking).complete("Review this")

    request = FakeAnthropic.requests[0]
    assert request["thinking"] == expected
    assert request["output_config"] == {"effort": "high"}
    assert request["messages"] == [{"role": "user", "content": "Review this"}]
    assert "temperature" not in request
    assert completion.text == '{"vulnerabilities": []}'
    assert completion.metadata == {
        "model_version": model, "stop_reason": "end_turn",
        "input_tokens": 10, "output_tokens": 5, "request_id": "req_1",
    }


def test_anthropic_requires_key_and_valid_thinking(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm_client.anthropic, "Anthropic", FakeAnthropic)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        AnthropicClient("claude-haiku-5-5")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    with pytest.raises(ValueError):
        AnthropicClient("claude-haiku-5-5", thinking="sometimes")
