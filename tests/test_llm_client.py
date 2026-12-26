import json

import httpx2
import pytest
from pydantic import SecretStr

from app.agent import llm_client
from app.agent.llm_client import AgentSettings, LLMError, OpenAICompatibleLLM


def configured_settings(**kwargs):
    return AgentSettings(
        _env_file=None,
        llm_api_key=SecretStr("test-primary"),
        llm_base_url="https://primary.example/v1",
        agent_model="primary-model",
        llm_fallback_api_key=SecretStr("test-fallback"),
        llm_fallback_base_url="https://fallback.example/v1",
        llm_fallback_model="fallback-model",
        llm_retry_backoff_seconds=0.1,
        **kwargs,
    )


def success_response(model: str) -> httpx2.Response:
    return httpx2.Response(200, json={"choices": [{"message": {"content": model}}]},
                           request=httpx2.Request("POST", "https://fallback.example/v1/chat/completions"))


def test_complete_retries_transient_then_uses_configured_fallback(monkeypatch):
    calls = []
    sleeps = []

    def post(url, **kwargs):
        calls.append(url)
        if url.startswith("https://primary") and len(calls) == 1:
            request = httpx2.Request("POST", url)
            return httpx2.Response(429, headers={"Retry-After": "0.25"}, request=request)
        if url.startswith("https://primary"):
            request = httpx2.Request("POST", url)
            return httpx2.Response(503, request=request)
        return success_response("fallback-model")

    monkeypatch.setattr(llm_client.httpx2, "post", post)
    monkeypatch.setattr(llm_client.time, "sleep", sleeps.append)
    result = OpenAICompatibleLLM(configured_settings()).complete([], [])

    assert result["content"] == "fallback-model"
    assert calls == [
        "https://primary.example/v1/chat/completions",
        "https://primary.example/v1/chat/completions",
        "https://fallback.example/v1/chat/completions",
    ]
    assert sleeps == [0.25]


def test_complete_limits_retries_for_all_providers(monkeypatch):
    calls = []

    def post(url, **kwargs):
        calls.append(url)
        return httpx2.Response(503, request=httpx2.Request("POST", url))

    monkeypatch.setattr(llm_client.httpx2, "post", post)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _: None)
    with pytest.raises(LLMError):
        OpenAICompatibleLLM(configured_settings()).complete([], [])
    assert len(calls) == 4


def test_streaming_falls_back_before_emitting_and_never_retries_after_delta(monkeypatch):
    calls = []

    class Stream:
        def __init__(self, status, lines=()):
            self.response = httpx2.Response(status, request=httpx2.Request("POST", "https://x"))
            self.lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def raise_for_status(self):
            self.response.raise_for_status()

        def iter_lines(self):
            yield from self.lines

    def stream(method, url, **kwargs):
        calls.append(url)
        if url.startswith("https://primary"):
            return Stream(429)
        chunks = ["data: " + json.dumps({"choices": [{"delta": {"content": "ok"}}]}),
                  "data: [DONE]"]
        return Stream(200, chunks)

    monkeypatch.setattr(llm_client.httpx2, "stream", stream)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _: None)
    emitted = []
    result = OpenAICompatibleLLM(configured_settings()).complete_streaming([], [], emitted.append)
    assert result["content"] == "ok"
    assert emitted == ["ok"]
    assert calls == ["https://primary.example/v1/chat/completions",
                     "https://primary.example/v1/chat/completions",
                     "https://fallback.example/v1/chat/completions"]


def test_streaming_handles_tool_calls_without_index(monkeypatch):
    class Stream:
        def __init__(self, status, lines=()):
            self.response = httpx2.Response(status, request=httpx2.Request("POST", "https://x"))
            self.lines = lines

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def raise_for_status(self):
            self.response.raise_for_status()

        def iter_lines(self):
            yield from self.lines

    def stream(method, url, **kwargs):
        if url.startswith("https://primary"):
            return Stream(429)
        chunks = [
            "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [{
                "id": "call_1", "type": "function",
                "extra_content": {"google": {"thought_signature": "sig_1"}},
                "function": {"name": "search_restaurants", "arguments": '{"city":"Pune"}'},
            }]}}]}),
            "data: " + json.dumps({"choices": [{"delta": {"tool_calls": [{
                "id": "call_2", "type": "function",
                "function": {"name": "get_menu", "arguments": '{"restaurant_id":"R001"}'},
            }]}}]}),
            "data: [DONE]",
        ]
        return Stream(200, chunks)

    monkeypatch.setattr(llm_client.httpx2, "stream", stream)
    monkeypatch.setattr(llm_client.time, "sleep", lambda _: None)
    result = OpenAICompatibleLLM(configured_settings()).complete_streaming([], [], lambda _: None)
    assert result["content"] == ""
    assert result["tool_calls"] == [
        {
            "id": "call_1",
            "type": "function",
            "extra_content": {"google": {"thought_signature": "sig_1"}},
            "function": {"name": "search_restaurants", "arguments": '{"city":"Pune"}'},
        },
        {
            "id": "call_2",
            "type": "function",
            "function": {"name": "get_menu", "arguments": '{"restaurant_id":"R001"}'},
        },
    ]

