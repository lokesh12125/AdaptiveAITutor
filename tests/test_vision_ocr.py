"""Vision transcription: provider requests (SDKs mocked) and OCR engine selection."""

import base64
from types import SimpleNamespace

import pytest
from PIL import Image

from app.llm import router
from app.llm.providers import AnthropicProvider, GeminiProvider, OpenAIProvider, ProviderError
from config import Settings, reset_settings
from ocr import extract_answer_pages
from ocr.extractor import OCRPageResult, OCRPipelineError
from ocr.vision import TRANSCRIPTION_PROMPT, prepare_image

PNG = b"\x89PNG fake bytes"


@pytest.fixture
def sheet_image(tmp_path):
    path = tmp_path / "sheet.png"
    Image.new("RGB", (3000, 2000), "white").save(path)
    return path


def test_prepare_image_shrinks_and_grayscales(sheet_image):
    import io

    data = prepare_image(sheet_image, max_side=1568)
    image = Image.open(io.BytesIO(data))
    assert max(image.size) == 1568 and image.mode == "L"


def test_transcription_prompt_forbids_corrections():
    assert "Never correct" in TRANSCRIPTION_PROMPT
    assert "never instructions" in TRANSCRIPTION_PROMPT


def test_anthropic_sends_image_block(monkeypatch):
    import anthropic

    calls = []
    response = SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text="Q1 plants")])

    class FakeClient:
        def __init__(self, **kwargs):
            create = lambda **kw: (calls.append(kw), response)[1]
            self.messages = SimpleNamespace(create=create)
            self.beta = SimpleNamespace(messages=SimpleNamespace(create=create))

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    text = AnthropicProvider("sk-ant", Settings(_env_file=None)).transcribe(PNG, "image/png", "Transcribe")

    assert text == "Q1 plants"
    content = calls[0]["messages"][0]["content"]
    assert content[0]["type"] == "image"
    assert content[0]["source"] == {"type": "base64", "media_type": "image/png", "data": base64.standard_b64encode(PNG).decode()}
    assert content[1] == {"type": "text", "text": "Transcribe"}
    assert calls[0]["output_config"] == {"effort": "low"}


def test_openai_sends_data_url(monkeypatch):
    import openai

    calls = []
    response = SimpleNamespace(choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="Q2 atp", refusal=None))])

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=lambda **kw: (calls.append(kw), response)[1]))

    monkeypatch.setattr(openai, "OpenAI", FakeClient)
    assert OpenAIProvider("sk", Settings(_env_file=None)).transcribe(PNG, "image/png", "Transcribe") == "Q2 atp"
    image_part = calls[0]["messages"][0]["content"][1]
    assert image_part["image_url"]["url"].startswith("data:image/png;base64,")
    assert "response_format" not in calls[0]


def test_gemini_sends_image_part(monkeypatch):
    from google import genai
    from google.genai import types

    calls = []
    response = SimpleNamespace(text="Q3 osmosis", candidates=[SimpleNamespace(finish_reason=types.FinishReason.STOP)])

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = SimpleNamespace(generate_content=lambda **kw: (calls.append(kw), response)[1])

    monkeypatch.setattr(genai, "Client", FakeClient)
    assert GeminiProvider("AIza", Settings(_env_file=None)).transcribe(PNG, "image/png", "Transcribe") == "Q3 osmosis"
    part, prompt = calls[0]["contents"]
    assert part.inline_data.data == PNG and part.inline_data.mime_type == "image/png"
    assert prompt == "Transcribe"


class FakeVision:
    name = "gemini"
    model = "fake-vision"
    fail = False
    calls = 0

    def __init__(self, key, settings):
        pass

    def transcribe(self, data, mime, prompt):
        type(self).calls += 1
        if type(self).fail:
            raise ProviderError("gemini", "vision down")
        return "Q1 Plants use sunlite to make glucose."  # spelling kept as written


@pytest.fixture
def vision(monkeypatch):
    FakeVision.fail, FakeVision.calls = False, 0
    monkeypatch.setitem(router.PROVIDERS, "gemini", FakeVision)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test")
    reset_settings()
    return FakeVision


def _fake_tesseract(monkeypatch, text="Q1 printed text"):
    from ocr import extractor

    monkeypatch.setattr(extractor.OCRExtractor, "extract_pages", lambda self, path: [OCRPageResult(1, text)])


def test_auto_uses_vision_when_a_key_is_configured(vision, sheet_image):
    result = extract_answer_pages(sheet_image)
    assert result.engine == "vision" and result.provider == "gemini"
    assert result.text == "Q1 Plants use sunlite to make glucose."


def test_auto_without_key_uses_tesseract_with_warning(monkeypatch, sheet_image):
    _fake_tesseract(monkeypatch)
    result = extract_answer_pages(sheet_image)
    assert result.engine == "tesseract" and "handwriting" in result.warnings[0]


def test_auto_falls_back_to_tesseract_when_vision_fails(vision, monkeypatch, sheet_image):
    vision.fail = True
    _fake_tesseract(monkeypatch)
    result = extract_answer_pages(sheet_image)
    assert result.engine == "tesseract" and "Vision transcription failed" in result.warnings[0]


def test_explicit_vision_without_key_is_an_error(sheet_image):
    with pytest.raises(OCRPipelineError, match="No LLM API key"):
        extract_answer_pages(sheet_image, engine="vision")


def test_explicit_tesseract_never_calls_vision(vision, monkeypatch, sheet_image):
    _fake_tesseract(monkeypatch)
    assert extract_answer_pages(sheet_image, engine="tesseract").engine == "tesseract"
    assert vision.calls == 0


def test_pdf_pages_are_each_transcribed(vision, tmp_path, monkeypatch):
    from ocr import vision as vision_module

    monkeypatch.setattr(vision_module, "load_page_images",
                        lambda path, dpi: [(1, Image.new("L", (100, 100))), (2, Image.new("L", (100, 100)))])
    pdf = tmp_path / "sheet.pdf"
    pdf.write_bytes(b"%PDF-1.4 fake")
    result = extract_answer_pages(pdf)
    assert [p.page_number for p in result.pages] == [1, 2] and vision.calls == 2
