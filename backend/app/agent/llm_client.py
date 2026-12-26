"""One adapter for any OpenAI-compatible chat-completions API with tool calling."""
import json
import logging
import os
import time
from functools import lru_cache
from collections.abc import Callable

import httpx2
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("twiggy.agent")
TRANSIENT_STATUS_CODES = {408, 429, 500, 502, 503, 504}


def _is_transient(exc: httpx2.HTTPError) -> bool:
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None)
    return status in TRANSIENT_STATUS_CODES or isinstance(
        exc, (httpx2.TimeoutException, httpx2.NetworkError))


def _retry_delay(exc: httpx2.HTTPError, attempt: int, settings: "AgentSettings") -> float:
    response = getattr(exc, "response", None)
    retry_after = getattr(response, "headers", {}).get("Retry-After")
    if retry_after is not None:
        try:
            return min(settings.llm_retry_after_cap_seconds, max(0.0, float(retry_after)))
        except ValueError:
            pass
    return min(settings.llm_retry_after_cap_seconds,
               settings.llm_retry_backoff_seconds * (2 ** (attempt - 1)))


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_enabled: bool = True
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1"
    agent_model: str = ""
    agent_max_tool_calls: int = 8
    agent_request_timeout_seconds: float = 30
    llm_max_retries: int = Field(default=1, ge=0, le=2)
    llm_retry_backoff_seconds: float = Field(default=0.5, ge=0, le=5)
    llm_retry_after_cap_seconds: float = Field(default=10, ge=0, le=30)
    llm_fallback_api_key: SecretStr | None = None
    llm_fallback_base_url: str = ""
    llm_fallback_model: str = ""
    # Operator-controlled only: the user's bearer token is sent here.
    mcp_server_url: str = "http://127.0.0.1:8000/mcp"


@lru_cache
def get_agent_settings() -> AgentSettings:
    return AgentSettings()


class LLMError(Exception):
    pass


class OpenAICompatibleLLM:
    def __init__(self, settings: AgentSettings) -> None:
        self.settings = settings

    def complete(self, messages: list[dict], tools: list[dict]) -> dict:
        """Return the assistant message, trying the fallback provider if the main one fails."""
        s = self.settings
        providers = [(s.llm_base_url, s.llm_api_key, s.agent_model),
                     (s.llm_fallback_base_url, s.llm_fallback_api_key, s.llm_fallback_model)]
        ready = [(url, key, model) for url, key, model in providers if url and key and model]
        if not ready:
            raise LLMError("Genie is not configured: set LLM_API_KEY and AGENT_MODEL.")
        for url, key, model in ready:
            for attempt in range(s.llm_max_retries + 1):
                try:
                    response = httpx2.post(
                        f"{url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {key.get_secret_value()}"},
                        json={"model": model, "messages": _adapt(messages, url), "tools": tools},
                        timeout=s.agent_request_timeout_seconds)
                    response.raise_for_status()
                    body = response.json()
                    if path := os.getenv("LLM_USAGE_LOG"):
                        with open(path, "a") as log:
                            log.write(json.dumps(body.get("usage") or {}) + "\n")
                    return body["choices"][0]["message"]
                except httpx2.HTTPError as exc:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                    logger.warning("LLM %s failed: %s %s", model, type(exc).__name__, status or "")
                    if not _is_transient(exc) or attempt >= s.llm_max_retries:
                        break
                    time.sleep(_retry_delay(exc, attempt + 1, s))
                except (KeyError, IndexError, ValueError) as exc:
                    logger.warning("LLM %s returned an invalid response: %s", model, type(exc).__name__)
                    break
        raise LLMError("The language model is unavailable. Please try again.")

    def complete_streaming(self, messages: list[dict], tools: list[dict],
                           on_text: Callable[[str], None]) -> dict:
        """Stream text deltas while rebuilding a normal tool-call response."""
        s = self.settings
        providers = [(s.llm_base_url, s.llm_api_key, s.agent_model),
                     (s.llm_fallback_base_url, s.llm_fallback_api_key, s.llm_fallback_model)]
        ready = [(url, key, model) for url, key, model in providers if url and key and model]
        if not ready:
            raise LLMError("Genie is not configured: set LLM_API_KEY and AGENT_MODEL.")
        for url, key, model in ready:
            for attempt in range(s.llm_max_retries + 1):
                content: list[str] = []
                calls: dict[int, dict] = {}
                emitted = False
                try:
                    with httpx2.stream(
                        "POST", f"{url.rstrip('/')}/chat/completions",
                        headers={"Authorization": f"Bearer {key.get_secret_value()}"},
                        json={"model": model, "messages": _adapt(messages, url), "tools": tools,
                              "stream": True}, timeout=s.agent_request_timeout_seconds) as response:
                        response.raise_for_status()
                        for line in response.iter_lines():
                            if not line.startswith("data:"):
                                continue
                            raw = line[5:].strip()
                            if raw == "[DONE]":
                                break
                            chunk = json.loads(raw)
                            for choice in chunk.get("choices", []):
                                delta = choice.get("delta") or {}
                                if text := delta.get("content"):
                                    emitted = True
                                    content.append(text)
                                    on_text(text)
                                for position, part in enumerate(delta.get("tool_calls", [])):
                                    emitted = True
                                    part_index = part.get("index")
                                    if part_index is not None:
                                        index = part_index
                                    elif part.get("id"):
                                        # Gemini omits `index` on streamed tool calls.
                                        existing = next(
                                            (i for i, c in calls.items() if c["id"] == part["id"]),
                                            None)
                                        index = (existing if existing is not None
                                                 else max(calls, default=-1) + 1)
                                    else:
                                        index = position if not calls else max(calls)
                                    call = calls.setdefault(index, {"id": "", "type": "function",
                                                                     "function": {"name": "", "arguments": ""}})
                                    if part.get("id"):
                                        call["id"] = part["id"]
                                    if part.get("extra_content"):
                                        call["extra_content"] = part["extra_content"]
                                    function = part.get("function") or {}
                                    call["function"]["name"] += function.get("name") or ""
                                    call["function"]["arguments"] += function.get("arguments") or ""
                    return {"content": "".join(content),
                            "tool_calls": [calls[index] for index in sorted(calls)]}
                except (httpx2.HTTPError, KeyError, IndexError, ValueError) as exc:
                    status = getattr(getattr(exc, "response", None), "status_code", None)
                    logger.warning("LLM streaming %s failed: %s %s", model,
                                   type(exc).__name__, status or "")
                    # Retrying after a visible delta would duplicate user-visible output.
                    if emitted or not isinstance(exc, httpx2.HTTPError) or not _is_transient(exc):
                        break
                    if attempt < s.llm_max_retries:
                        time.sleep(_retry_delay(exc, attempt + 1, s))
                        continue
                    break
        raise LLMError("The language model is unavailable. Please try again.")


def _adapt(messages: list[dict], url: str) -> list[dict]:
    """Make earlier tool calls acceptable to the provider we are about to call."""
    google = "googleapis.com" in url
    adapted = []
    for message in messages:
        if message.get("tool_calls"):
            calls = []
            for call in message["tool_calls"]:
                extra = call.get("extra_content")
                call = {k: v for k, v in call.items() if k != "extra_content"}
                if google:  # Gemini requires a thought signature on every earlier tool call.
                    call["extra_content"] = extra or {
                        "google": {"thought_signature": "skip_thought_signature_validator"}}
                calls.append(call)
            message = {**message, "tool_calls": calls}
        adapted.append(message)
    return adapted


def get_llm() -> OpenAICompatibleLLM:
    return OpenAICompatibleLLM(get_agent_settings())
