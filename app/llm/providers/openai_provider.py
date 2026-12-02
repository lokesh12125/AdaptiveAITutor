"""
app/llm/providers/openai_provider.py
------------------------------------
OpenAI via Chat Completions: strict JSON schema responses for grading and
rubric generation, and image input for transcription.
"""

from __future__ import annotations

import base64

from app.llm.providers.base import LLMProvider, ProviderError
from app.llm.schema import EVALUATION_SPEC, OutputSpec


class OpenAIProvider(LLMProvider):
    name = "openai"

    @property
    def model(self) -> str:
        return self.settings.openai_model

    def _complete(self, system_prompt: str, user_prompt: str, spec: OutputSpec = EVALUATION_SPEC) -> str:
        request = dict(
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            response_format={
                "type": "json_schema",
                "json_schema": {"name": spec.name, "schema": spec.json_schema, "strict": True},
            },
        )
        if self.settings.llm_temperature is not None:
            request["temperature"] = self.settings.llm_temperature
        return self._send(request)

    def _transcribe(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        data_url = f"data:{mime_type};base64,{base64.standard_b64encode(image_bytes).decode('ascii')}"
        request = dict(messages=[{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": data_url, "detail": "high"}},
            ],
        }])
        if self.settings.llm_temperature is not None:
            request["temperature"] = 0.0
        return self._send(request)

    def _send(self, request: dict) -> str:
        try:
            import openai
        except ImportError as exc:  # pragma: no cover - dependency missing
            raise ProviderError(self.name, "package 'openai' is not installed") from exc

        client = openai.OpenAI(
            api_key=self.api_key,
            timeout=self.settings.llm_timeout_seconds,
            max_retries=self.settings.llm_max_retries,
        )
        try:
            response = client.chat.completions.create(
                model=self.model, max_completion_tokens=self.settings.llm_max_tokens, **request
            )
        except openai.AuthenticationError as exc:
            raise ProviderError(self.name, "invalid API key") from exc
        except openai.NotFoundError as exc:
            raise ProviderError(self.name, f"model '{self.model}' not found") from exc
        except openai.RateLimitError as exc:
            raise ProviderError(self.name, "rate limited or out of quota") from exc
        except openai.APIStatusError as exc:
            raise ProviderError(self.name, f"API error {exc.status_code}: {exc.message}") from exc
        except openai.APIConnectionError as exc:
            raise ProviderError(self.name, f"connection error: {exc}") from exc

        choice = response.choices[0]
        if getattr(choice.message, "refusal", None):
            raise ProviderError(self.name, f"the model declined: {choice.message.refusal}")
        if choice.finish_reason == "length":
            raise ProviderError(self.name, "reply was truncated (raise LLM_MAX_TOKENS)")
        return choice.message.content or ""
