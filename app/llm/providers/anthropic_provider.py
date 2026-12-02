"""
app/llm/providers/anthropic_provider.py
---------------------------------------
Claude via the Anthropic SDK: structured outputs (`output_config.format`) for
grading and rubric generation, and image input for transcription.
"""

from __future__ import annotations

import base64

from app.llm.providers.base import LLMProvider, ProviderError
from app.llm.schema import EVALUATION_SPEC, OutputSpec

# Models that support the server-side refusal fallback. On these, a policy
# decline is retried automatically on a fallback model inside the same call.
_FALLBACK_MODELS = {
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
}
_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    @property
    def model(self) -> str:
        return self.settings.anthropic_model

    def _complete(self, system_prompt: str, user_prompt: str, spec: OutputSpec = EVALUATION_SPEC) -> str:
        return self._send(
            system=system_prompt,
            messages=[{"role": "user", "content": user_prompt}],
            output_config={
                "effort": self.settings.anthropic_effort,
                "format": {"type": "json_schema", "schema": spec.json_schema},
            },
        )

    def _transcribe(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        image = {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": mime_type,
                "data": base64.standard_b64encode(image_bytes).decode("ascii"),
            },
        }
        return self._send(
            messages=[{"role": "user", "content": [image, {"type": "text", "text": prompt}]}],
            output_config={"effort": self.settings.anthropic_vision_effort},
        )

    def _send(self, **request) -> str:
        try:
            import anthropic
        except ImportError as exc:  # pragma: no cover - dependency missing
            raise ProviderError(self.name, "package 'anthropic' is not installed") from exc

        client = anthropic.Anthropic(
            api_key=self.api_key,
            timeout=self.settings.llm_timeout_seconds,
            max_retries=self.settings.llm_max_retries,
        )
        request = dict(model=self.model, max_tokens=self.settings.anthropic_max_tokens, **request)

        try:
            if self.model in _FALLBACK_MODELS:
                response = client.beta.messages.create(
                    **request, betas=[_FALLBACK_BETA], fallbacks="default"
                )
            else:
                response = client.messages.create(**request)
        except anthropic.AuthenticationError as exc:
            raise ProviderError(self.name, "invalid API key") from exc
        except anthropic.NotFoundError as exc:
            raise ProviderError(self.name, f"model '{self.model}' not found") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError(self.name, "rate limited (retries exhausted)") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(self.name, f"API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError(self.name, f"connection error: {exc}") from exc

        if response.stop_reason == "refusal":
            raise ProviderError(self.name, "the model declined this request")
        if response.stop_reason == "max_tokens":
            raise ProviderError(self.name, "reply was truncated (raise ANTHROPIC_MAX_TOKENS)")

        text = "".join(b.text for b in response.content if b.type == "text")
        if not text:
            raise ProviderError(self.name, "reply contained no text block")
        return text
