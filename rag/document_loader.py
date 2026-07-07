from __future__ import annotations

from pathlib import Path
from typing import Union

from ocr import OCRExtractor


TEXT_EXTENSIONS = {".txt", ".md"}
OCR_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}


class UnsupportedDocumentTypeError(ValueError):
    """Raised when a teacher reference document cannot be loaded."""


def load_document_text(file_path: Union[str, Path]) -> str:
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        return path.read_text(encoding="utf-8").strip()

    if suffix in OCR_EXTENSIONS:
        return OCRExtractor().extract_text(path)

    raise UnsupportedDocumentTypeError(
        f"Unsupported document type '{suffix}'. Upload a text, PDF, or image file."
    )
