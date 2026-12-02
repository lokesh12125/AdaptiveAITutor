"""
app/llm/providers/base.py
-------------------------
Common interface for LLM providers.

A provider does two things:
  * structured JSON calls (grading, rubric generation): it sends a system and
    user prompt with an OutputSpec, and the base class validates the reply and
    retries once when it is malformed;
  * image transcription (handwritten answer sheets): it returns plain text.

Transport-level retries (rate limits, 5xx, timeouts) are handled by each
vendor SDK, configured from `LLM_MAX_RETRIES`.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.llm.schema import EVALUATION_SPEC, LLMEvaluation, LLMOutputError, OutputSpec, parse_structured
from config import Settings

logger = logging.getLogger("ExplainGrade.llm")


class ProviderError(RuntimeError):
    """A provider could not produce a usable result."""

    def __init__(self, provider: str, message: str) -> None:
        super().__init__(f"{provider}: {message}")
        self.provider = provider
        self.message = message


class LLMProvider(ABC):
    """Base class for one LLM vendor."""

    name: str = "base"
    #: Malformed-output retries on top of the SDK's own transport retries.
    output_retries: int = 1

    def __init__(self, api_key: str, settings: Settings) -> None:
        self.api_key = api_key
        self.settings = settings

    @property
    @abstractmethod
    def model(self) -> str:
        """Model identifier used for requests."""

    @abstractmethod
    def _complete(self, system_prompt: str, user_prompt: str, spec: OutputSpec = EVALUATION_SPEC) -> str:
        """Send one structured-output request; return the raw JSON text.

        Implementations raise ProviderError for refusals, truncation, auth and
        API failures.
        """

    @abstractmethod
    def _transcribe(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        """Send one image with an instruction; return the model's plain-text reply."""

    def complete_structured(self, system_prompt: str, user_prompt: str, spec: OutputSpec) -> BaseModel:
        last_error = None
        for attempt in range(self.output_retries + 1):
            raw = self._complete(system_prompt, user_prompt, spec)
            try:
                return parse_structured(raw, spec.model)
            except LLMOutputError as exc:
                last_error = exc
                logger.warning(
                    "%s returned malformed %s output (attempt %d): %s",
                    self.name, spec.name, attempt + 1, exc,
                )
        raise ProviderError(self.name, f"malformed output: {last_error}")

    def evaluate(self, system_prompt: str, user_prompt: str) -> LLMEvaluation:
        return self.complete_structured(system_prompt, user_prompt, EVALUATION_SPEC)

    def transcribe(self, image_bytes: bytes, mime_type: str, prompt: str) -> str:
        text = self._transcribe(image_bytes, mime_type, prompt)
        if not text or not text.strip():
            raise ProviderError(self.name, "transcription came back empty")
        return text.strip()
