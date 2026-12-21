"""One adapter for any OpenAI-compatible chat-completions API with tool calling."""
from functools import lru_cache

import httpx2
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class AgentSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    agent_enabled: bool = True
    llm_api_key: SecretStr | None = None
    llm_base_url: str = "https://api.openai.com/v1"
    agent_model: str = ""
    agent_max_tool_calls: int = 8
    agent_request_timeout_seconds: float = 30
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
        """Return the assistant message (content and/or tool_calls)."""
        s = self.settings
        if s.llm_api_key is None or not s.agent_model:
            raise LLMError("Genie is not configured: set LLM_API_KEY and AGENT_MODEL.")
        try:
            response = httpx2.post(
                f"{s.llm_base_url.rstrip('/')}/chat/completions",
                headers={"Authorization": f"Bearer {s.llm_api_key.get_secret_value()}"},
                json={"model": s.agent_model, "messages": messages, "tools": tools},
                timeout=s.agent_request_timeout_seconds)
            response.raise_for_status()
            return response.json()["choices"][0]["message"]
        except (httpx2.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise LLMError("The language model is unavailable. Please try again.") from exc


def get_llm() -> OpenAICompatibleLLM:
    return OpenAICompatibleLLM(get_agent_settings())
