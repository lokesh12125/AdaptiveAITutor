from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Union, Optional


class OCRPipelineError(RuntimeError):
    """Raised when PDF conversion or OCR extraction fails."""


class UnsupportedFileTypeError(OCRPipelineError):
    """Raised when the input file is not a supported PDF or image."""


@dataclass(frozen=True)
class OCRPageResult:
    page_number: int
    text: str


class OCRExtractor:
    """Converts PDFs to images and extracts text using pytesseract."""

    IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"}

    def __init__(
        self,
        dpi: int = 300,
        language: str = "eng",
        tesseract_config: str = "--psm 6",
        poppler_path: Optional[str] = None,
    ) -> None:
        self.dpi = dpi
        self.language = language
        self.tesseract_config = tesseract_config
        self.poppler_path = poppler_path

    def extract_text(self, file_path: Union[str, Path]) -> str:
        """Extract all text from a PDF or image file."""
        pages = self.extract_pages(file_path)
        return "\n\n".join(page.text for page in pages if page.text).strip()

    def extract_pages(self, file_path: Union[str, Path]) -> list[OCRPageResult]:
        """Extract OCR text page-by-page from a PDF or single image."""
        path = Path(file_path)
        self._validate_input(path)

        suffix = path.suffix.lower()
        if suffix == ".pdf":
            return self._extract_pdf_pages(path)
        if suffix in self.IMAGE_EXTENSIONS:
            return [OCRPageResult(page_number=1, text=self._ocr_image(path))]

        raise UnsupportedFileTypeError(
            f"Unsupported file type '{suffix}'. Use a PDF or image file."
        )

    def _extract_pdf_pages(self, pdf_path: Path) -> list[OCRPageResult]:
        convert_from_path = self._load_pdf_converter()

        with TemporaryDirectory(prefix="explaingrade_ocr_") as temp_dir:
            try:
                image_paths = convert_from_path(
                    str(pdf_path),
                    dpi=self.dpi,
                    fmt="png",
                    output_folder=temp_dir,
                    paths_only=True,
                    poppler_path=self.poppler_path,
                )
            except Exception as exc:
                raise OCRPipelineError(
                    "Could not convert PDF to images. Make sure Poppler is installed "
                    "and available on PATH, or pass poppler_path to OCRExtractor."
                ) from exc

            return [
                OCRPageResult(page_number=index, text=self._ocr_image(image_path))
                for index, image_path in enumerate(image_paths, start=1)
            ]

    def _ocr_image(self, image_path: Union[str, Path]) -> str:
        Image, ImageOps, pytesseract = self._load_ocr_dependencies()

        try:
            with Image.open(image_path) as image:
                prepared_image = ImageOps.autocontrast(image.convert("L"))
                text = pytesseract.image_to_string(
                    prepared_image,
                    lang=self.language,
                    config=self.tesseract_config,
                )
        except Exception as exc:
            raise OCRPipelineError(
                "Could not extract text from image. Make sure Tesseract OCR is "
                "installed and available on PATH."
            ) from exc

        return self._normalize_text(text)

    def _validate_input(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(f"Input file does not exist: {path}")
        if not path.is_file():
            raise OCRPipelineError(f"Input path is not a file: {path}")

    def _normalize_text(self, text: str) -> str:
        lines = (line.strip() for line in text.splitlines())
        return "\n".join(line for line in lines if line)

    def _load_pdf_converter(self):
        try:
            from pdf2image import convert_from_path
        except ImportError as exc:
            raise OCRPipelineError(
                "Missing dependency 'pdf2image'. Install project requirements first."
            ) from exc

        return convert_from_path

    def _load_ocr_dependencies(self):
        try:
            from PIL import Image, ImageOps
            import pytesseract
        except ImportError as exc:
            raise OCRPipelineError(
                "Missing OCR dependencies. Install 'Pillow' and 'pytesseract'."
            ) from exc

        return Image, ImageOps, pytesseract
