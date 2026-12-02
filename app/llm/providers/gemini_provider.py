"""
app/llm/providers/gemini_provider.py
------------------------------------
Gemini via the `google-genai` SDK: JSON response schemas for grading and
rubric generation, and image input for transcription.
"""

from __future__ import annotations

from app.llm.providers.base import LLMProvider, ProviderError
from app.llm.schema import EVALUATION_SPEC, OutputSpec

_RETRY_STATUS_CODES = [408, 429, 500, 502, 503, 504]


class GeminiProvider(LLMProvider):
    name = "gemini"

    @property
    def model(self) -> str:
        return self.settings.gemini_model

    def _complete(self, system_prompt: str, user_prompt: str, spec: OutputSpec = EVALUATION_SPEC) -> str:
        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=system_prompt,
            max_output_tokens=self.settings.llm_max_tokens,
            response_mime_type="application/json",
            response_schema=spec.gemini_model,
        )
        if self.settings.llm_temperature is not None:
            config.temperature = self.settings.llm_temperature
        return self._send(user_prompt, config)

    def _transcribe(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        from google.genai import types

        config = types.GenerateContentConfig(max_output_tokens=self.settings.llm_max_tokens)
        if self.settings.llm_temperature is not None:
            config.temperature = 0.0
        contents = [types.Part.from_bytes(data=image_bytes, mime_type=mime_type), prompt]
        return self._send(contents, config)

    def _send(self, contents, config) -> str:
        try:
            from google import genai
            from google.genai import errors, types
        except ImportError as exc:  # pragma: no cover - dependency missing
            raise ProviderError(self.name, "package 'google-genai' is not installed") from exc

        client = genai.Client(
            api_key=self.api_key,
            http_options=types.HttpOptions(
                timeout=int(self.settings.llm_timeout_seconds * 1000),
                retry_options=types.HttpRetryOptions(
                    attempts=self.settings.llm_max_retries + 1,
                    http_status_codes=_RETRY_STATUS_CODES,
                ),
            ),
        )
        try:
            response = client.models.generate_content(model=self.model, contents=contents, config=config)
        except errors.ClientError as exc:
            if exc.code in (401, 403) or "API key" in str(exc.message):
                raise ProviderError(self.name, "invalid API key") from exc
            if exc.code == 404:
                raise ProviderError(self.name, f"model '{self.model}' not found") from exc
            if exc.code == 429:
                raise ProviderError(self.name, "rate limited or out of quota") from exc
            raise ProviderError(self.name, f"API error {exc.code}: {exc.message}") from exc
        except errors.APIError as exc:
            raise ProviderError(self.name, f"API error {exc.code}: {exc.message}") from exc
        except Exception as exc:  # network / timeout errors from the HTTP layer
            raise ProviderError(self.name, f"request failed: {exc}") from exc

        candidates = response.candidates or []
        finish = candidates[0].finish_reason if candidates else None
        if finish == types.FinishReason.MAX_TOKENS:
            raise ProviderError(self.name, "reply was truncated (raise LLM_MAX_TOKENS)")
        if finish == types.FinishReason.SAFETY or not candidates:
            raise ProviderError(self.name, "the model declined this request")
        return response.text or ""
