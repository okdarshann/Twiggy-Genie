"""One adapter for any OpenAI-compatible chat-completions API with tool calling."""
import logging
from functools import lru_cache

import httpx2
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

logger = logging.getLogger("twiggy.agent")


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_enabled: bool = True
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.groq.com/openai/v1"
    agent_model: str = ""
    agent_max_tool_calls: int = 8
    agent_request_timeout_seconds: float = 30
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
            try:
                response = httpx2.post(
                    f"{url.rstrip('/')}/chat/completions",
                    headers={"Authorization": f"Bearer {key.get_secret_value()}"},
                    json={"model": model, "messages": _adapt(messages, url), "tools": tools},
                    timeout=s.agent_request_timeout_seconds)
                response.raise_for_status()
                return response.json()["choices"][0]["message"]
            except (httpx2.HTTPError, KeyError, IndexError, ValueError) as exc:
                status = getattr(getattr(exc, "response", None), "status_code", None)
                logger.warning("LLM %s failed: %s %s", model, type(exc).__name__, status or "")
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
