from dataclasses import dataclass, field
import json
import os
from pathlib import Path
import urllib.error
import urllib.request
from typing import Any, Protocol

import anthropic


class LLMClient(Protocol):
    def ask(self, prompt: str) -> str: ...


@dataclass(frozen=True)
class Completion:
    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


def load_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _api_key(name: str) -> str:
    api_key = os.environ.get(name)
    if not api_key:
        raise RuntimeError(f"{name} is not set; add it to the .env file")
    return api_key


def _post_json(url: str, body: dict[str, Any], headers: dict[str, str], timeout: float, service: str) -> Any:
    request = urllib.request.Request(
        url,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", **headers},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"{service} API error {error.code}: {error.read().decode()}") from error


class GeminiClient:
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def __init__(self, model: str, temperature: float = 0.0, timeout: float = 60.0) -> None:
        self._api_key = _api_key("GEMINI_API_KEY")
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    def ask(self, prompt: str) -> str:
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": self.temperature,
                "responseMimeType": "application/json",
            },
        }
        data = _post_json(
            self.URL.format(model=self.model),
            body,
            {"x-goog-api-key": self._api_key},
            self.timeout,
            "Gemini",
        )
        parts = data["candidates"][0]["content"]["parts"]
        return "".join(part.get("text", "") for part in parts)


class OpenRouterClient:
    URL = "https://openrouter.ai/api/v1/chat/completions"

    def __init__(self, model: str, temperature: float = 0.0, timeout: float = 60.0) -> None:
        self._api_key = _api_key("OPENROUTER_API_KEY")
        self.model = model
        self.temperature = temperature
        self.timeout = timeout

    def ask(self, prompt: str) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": self.temperature,
            "response_format": {"type": "json_object"},
        }
        data = _post_json(
            self.URL,
            body,
            {"Authorization": f"Bearer {self._api_key}"},
            self.timeout,
            "OpenRouter",
        )
        if "error" in data:
            raise RuntimeError(f"OpenRouter API error: {data['error']}")
        return data["choices"][0]["message"]["content"] or ""


class AnthropicClient:
    # sonnet-5-5 rejects "disabled", needs "between_tools" when thinking is off
    _THINKING_OFF = {"claude-sonnet-5-5": {"type": "between_tools"}}

    def __init__(
        self,
        model: str,
        effort: str = "high",
        thinking: str = "off",
        max_tokens: int = 4096,
        max_retries: int = 8,
        timeout: float = 300.0,
    ) -> None:
        if thinking not in {"off", "adaptive"}:
            raise ValueError(f"thinking must be 'off' or 'adaptive', not {thinking!r}")
        self._client = anthropic.Anthropic(
            api_key=_api_key("ANTHROPIC_API_KEY"), max_retries=max_retries, timeout=timeout
        )
        self.model = model
        self.effort = effort
        self.thinking = thinking
        self.max_tokens = max_tokens

    def _thinking_parameter(self) -> dict[str, str]:
        if self.thinking == "adaptive":
            return {"type": "adaptive"}
        return self._THINKING_OFF.get(self.model, {"type": "disabled"})

    def complete(self, prompt: str) -> Completion:
        try:
            with self._client.messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                thinking=self._thinking_parameter(),
                output_config={"effort": self.effort},
                messages=[{"role": "user", "content": prompt}],
            ) as stream:
                response = stream.get_final_message()
                request_id = stream.request_id
        except anthropic.APIStatusError as error:
            raise RuntimeError(f"Anthropic API error {error.status_code}: {error.message}") from error
        except anthropic.APIConnectionError as error:
            raise RuntimeError(f"Anthropic API connection error: {error}") from error
        text = "".join(block.text for block in response.content if block.type == "text")
        return Completion(
            text,
            {
                "model_version": response.model,
                "stop_reason": response.stop_reason,
                "input_tokens": response.usage.input_tokens,
                "output_tokens": response.usage.output_tokens,
                "request_id": request_id,
            },
        )

    def ask(self, prompt: str) -> str:
        return self.complete(prompt).text
