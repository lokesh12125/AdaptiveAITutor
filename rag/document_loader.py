from __future__ import annotations

import logging
import shutil
import subprocess
from pathlib import Path
from typing import Union

from ocr import OCRExtractor

logger = logging.getLogger("ExplainGrade.rag")

TEXT_EXTENSIONS = {".txt", ".md"}
OCR_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}
# A PDF with less embedded text than this per page is treated as scanned.
_MIN_CHARS_PER_PAGE = 40


class UnsupportedDocumentTypeError(ValueError):
    """Raised when a teacher reference document cannot be loaded."""


def load_document_text(file_path: Union[str, Path]) -> str:
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        return path.read_text(encoding="utf-8").strip()

    if suffix == ".pdf":
        embedded = _pdf_embedded_text(path)
        if embedded:
            return embedded

    if suffix in OCR_EXTENSIONS:
        return OCRExtractor().extract_text(path)

    raise UnsupportedDocumentTypeError(
        f"Unsupported document type '{suffix}'. Upload a text, PDF, or image file."
    )


def _pdf_embedded_text(path: Path) -> str:
    """Text layer of a typed PDF via Poppler's pdftotext ('' if scanned or unavailable)."""
    if not shutil.which("pdftotext"):
        return ""
    try:
        completed = subprocess.run(
            ["pdftotext", "-layout", str(path), "-"],
            capture_output=True, text=True, timeout=120, check=True,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.info("pdftotext could not read %s: %s", path.name, exc)
        return ""
    text = completed.stdout.strip()
    pages = max(1, completed.stdout.count("\f"))
    if len(text) < _MIN_CHARS_PER_PAGE * pages:
        return ""  # scanned PDF: fall back to OCR
    # Turn layout whitespace into paragraphs the chunker can split on.
    paragraphs = []
    for block in text.replace("\f", "\n\n").split("\n\n"):
        joined = " ".join(line.strip() for line in block.splitlines() if line.strip())
        if joined:
            paragraphs.append(joined)
    return "\n\n".join(paragraphs)
