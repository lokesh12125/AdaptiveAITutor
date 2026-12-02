"""LLM provider implementations, one module per vendor SDK."""

from app.llm.providers.anthropic_provider import AnthropicProvider
from app.llm.providers.base import LLMProvider, ProviderError
from app.llm.providers.gemini_provider import GeminiProvider
from app.llm.providers.openai_provider import OpenAIProvider

PROVIDERS: dict = {
    GeminiProvider.name: GeminiProvider,
    OpenAIProvider.name: OpenAIProvider,
    AnthropicProvider.name: AnthropicProvider,
}

__all__ = [
    "AnthropicProvider",
    "GeminiProvider",
    "LLMProvider",
    "OpenAIProvider",
    "PROVIDERS",
    "ProviderError",
]
