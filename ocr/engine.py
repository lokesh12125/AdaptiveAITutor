"""
ocr/engine.py
-------------
Chooses how an uploaded answer sheet is turned into text.

    auto       vision LLM if an API key is configured, otherwise Tesseract;
               if vision fails, falls back to Tesseract with a warning
    vision     vision LLM only (error if unavailable)
    tesseract  Tesseract only (images are never sent to an LLM)

Plain-text uploads (.txt, .md) are read directly.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional

from ocr.extractor import OCRExtractor, OCRPageResult, OCRPipelineError, UnsupportedFileTypeError

logger = logging.getLogger("ExplainGrade.ocr")

ENGINES = ("auto", "vision", "tesseract")
TEXT_EXTENSIONS = {".txt", ".md"}


@dataclass
class ExtractionResult:
    pages: List[OCRPageResult]
    engine: str                       # "vision" | "tesseract" | "text"
    provider: Optional[str] = None
    model: Optional[str] = None
    warnings: list = field(default_factory=list)

    @property
    def text(self) -> str:
        return "\n\n".join(p.text for p in self.pages if p.text).strip()

    def info(self) -> dict:
        return {"engine": self.engine, "provider": self.provider, "model": self.model, "warnings": self.warnings}


def extract_answer_pages(path, engine: Optional[str] = None) -> ExtractionResult:
    from config import get_settings
    from ocr.vision import configured_vision_providers, load_page_images, transcribe_pages

    settings = get_settings()
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        text = path.read_text(encoding="utf-8", errors="replace").strip()
        return ExtractionResult(pages=[OCRPageResult(page_number=1, text=text)], engine="text")

    if suffix != ".pdf" and suffix not in OCRExtractor.IMAGE_EXTENSIONS:
        raise UnsupportedFileTypeError(f"Unsupported file type '{suffix}'. Use a PDF, image or text file.")

    engine = (engine or settings.ocr_engine or "auto").strip().lower()
    if engine not in ENGINES:
        raise UnsupportedFileTypeError(f"Unknown OCR engine '{engine}'. Use one of: {', '.join(ENGINES)}.")

    warnings: list = []
    use_vision = engine == "vision" or (engine == "auto" and configured_vision_providers(settings))
    if use_vision:
        try:
            images = load_page_images(path, dpi=min(settings.ocr_dpi, 200))
            result = transcribe_pages(images, settings)
            return ExtractionResult(
                pages=result.pages, engine="vision", provider=result.provider, model=result.model
            )
        except OCRPipelineError as exc:
            if engine == "vision":
                raise
            logger.warning("Vision OCR failed, falling back to Tesseract: %s", exc)
            warnings.append(f"Vision transcription failed ({exc}); used Tesseract instead.")

    pages = OCRExtractor(dpi=settings.ocr_dpi, language=settings.ocr_language).extract_pages(path)
    if engine == "auto" and not use_vision:
        warnings.append(
            "Read with Tesseract, which handles handwriting poorly. "
            "Configure an LLM API key to use vision transcription."
        )
    return ExtractionResult(pages=pages, engine="tesseract", warnings=warnings)
