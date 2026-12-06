"""
LLM Backend Abstraction

Supports multiple API providers with a unified interface:
- Anthropic (Claude) via anthropic SDK
- Ollama Cloud (DeepSeek, etc.) via OpenAI-compatible REST API
"""
import time
import httpx

try:
    import anthropic
    HAS_ANTHROPIC = True
except ImportError:
    HAS_ANTHROPIC = False


class LLMBackend:
    """Base interface for LLM backends"""

    def chat(self, system: str, messages: list[dict], max_tokens: int = 1024,
             temperature: float | None = None, timeout: float = 90.0) -> str:
        raise NotImplementedError

    @property
    def is_available(self) -> bool:
        raise NotImplementedError


class AnthropicBackend(LLMBackend):
    """Anthropic Claude API backend"""

    def __init__(self, api_key: str, model: str = "claude-sonnet-4-20250514"):
        self.model = model
        self.client = None
        if HAS_ANTHROPIC and api_key:
            self.client = anthropic.Anthropic(api_key=api_key)

    @property
    def is_available(self) -> bool:
        return self.client is not None

    def chat(self, system: str, messages: list[dict], max_tokens: int = 1024,
             temperature: float | None = None, timeout: float = 90.0) -> str:
        kwargs = dict(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=messages,
            timeout=timeout,
        )
        if temperature is not None:
            kwargs["temperature"] = temperature

        response = self.client.messages.create(**kwargs)
        return response.content[0].text


class OllamaCloudBackend(LLMBackend):
    """Ollama Cloud API backend (OpenAI-compatible)"""

    def __init__(self, api_key: str, model: str = "deepseek-v3.1:671b-cloud",
                 api_base: str = "https://ollama.com"):
        self.model = model
        self.api_key = api_key
        self.api_base = api_base.rstrip("/")
        self._client = httpx.Client(timeout=120.0)

    @property
    def is_available(self) -> bool:
        return bool(self.api_key)

    def chat(self, system: str, messages: list[dict], max_tokens: int = 1024,
             temperature: float | None = None, timeout: float = 90.0) -> str:
        # Build OpenAI-compatible message list
        oai_messages = []
        if system:
            oai_messages.append({"role": "system", "content": system})
        oai_messages.extend(messages)

        payload = {
            "model": self.model,
            "messages": oai_messages,
            "max_tokens": max_tokens,
            "stream": False,
        }
        if temperature is not None:
            payload["temperature"] = temperature

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        response = self._client.post(
            f"{self.api_base}/v1/chat/completions",
            json=payload,
            headers=headers,
            timeout=timeout,
        )
        response.raise_for_status()
        data = response.json()
        return data["choices"][0]["message"]["content"]

    def __del__(self):
        if hasattr(self, "_client"):
            self._client.close()


def create_backend(provider: str, **kwargs) -> LLMBackend:
    """Factory for creating backends.

    Args:
        provider: 'anthropic' or 'ollama'
        **kwargs: passed to the backend constructor
    """
    if provider == "anthropic":
        return AnthropicBackend(**kwargs)
    elif provider == "ollama":
        return OllamaCloudBackend(**kwargs)
    else:
        raise ValueError(f"Unknown provider: {provider}. Use 'anthropic' or 'ollama'.")
