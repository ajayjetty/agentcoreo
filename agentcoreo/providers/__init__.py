"""Model adapters and the factory that builds one from settings."""
from __future__ import annotations

from typing import Callable, Dict, Optional

from .anthropic import AnthropicProvider
from .base import Provider, ProviderError, safe_base_url
from .fake import FakeProvider
from .ollama import OllamaProvider
from .openai_compat import OpenAICompatProvider

PROVIDERS = ("fake", "anthropic", "openai_compat", "ollama")


def build_provider(settings: Dict[str, str], get_key: Callable[[str], Optional[str]]) -> Provider:
    kind = settings.get("provider", "fake")
    model = settings.get("model", "")
    base_url = settings.get("base_url", "")
    if base_url and not safe_base_url(base_url):
        raise ProviderError("The base URL must be https, or http on this computer.")
    if kind == "fake":
        return FakeProvider()
    if kind == "anthropic":
        key = get_key("anthropic")
        if not key:
            raise ProviderError("No Anthropic API key is saved. Add one in Settings.")
        if not model:
            raise ProviderError("No model is set. Add one in Settings.")
        return AnthropicProvider(key, model, base_url or "https://api.anthropic.com")
    if kind == "openai_compat":
        if not base_url or not model:
            raise ProviderError("Set the base URL and model in Settings.")
        return OpenAICompatProvider(get_key("openai_compat") or "", model, base_url)
    if kind == "ollama":
        if not model:
            raise ProviderError("No model is set. Add one in Settings.")
        return OllamaProvider(model, base_url or "http://127.0.0.1:11434")
    raise ProviderError("Unknown provider: %s" % kind)


__all__ = ["Provider", "ProviderError", "FakeProvider", "AnthropicProvider", "OpenAICompatProvider",
           "OllamaProvider", "build_provider", "PROVIDERS"]
