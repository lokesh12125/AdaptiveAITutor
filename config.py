"""
config.py
---------
Central configuration for ExplainGrade-AI.

Every tunable value lives here and is read from environment variables or a
`.env` file (see `.env.example`). Modules call `get_settings()` instead of
hard-coding values, so changing `.env` actually changes behaviour.
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings

SUPPORTED_PROVIDERS = ("gemini", "openai", "anthropic")


class Settings(BaseSettings):
    """Application-wide settings loaded from env vars / .env file."""

    # ── Application ──────────────────────────
    app_name: str = "ExplainGrade-AI"
    app_version: str = "3.0.0"
    debug: bool = False
    log_level: str = "INFO"

    # ── API Keys ─────────────────────────────
    gemini_api_key: Optional[str] = Field(None, alias="GEMINI_API_KEY")
    openai_api_key: Optional[str] = Field(None, alias="OPENAI_API_KEY")
    anthropic_api_key: Optional[str] = Field(None, alias="ANTHROPIC_API_KEY")

    # ── LLM routing ──────────────────────────
    # Comma-separated order in which providers with a configured key are tried.
    llm_provider_order: Optional[str] = "gemini,openai,anthropic"
    # When no LLM provider is available, evaluations fail with a clear error
    # (no made-up scores). Set true only for offline demos: answers are then
    # given a keyword-overlap estimate that is clearly labelled as such.
    allow_rule_based_fallback: bool = False
    llm_timeout_seconds: float = 90.0
    llm_max_retries: int = 2

    # ── Grading reliability (Phase 2) ────────
    # Independent gradings per answer (run in parallel). The median is used and
    # their spread measures agreement. 1 = single grading (cheapest).
    grading_samples: int = 3
    # Optional extra grading from a different provider, e.g. "openai".
    second_opinion_provider: Optional[str] = None
    # Gradings this far apart (0-10 scale) send the answer to teacher review.
    review_spread_threshold: float = 2.0
    # Teacher-graded answers to the same question shown to the grader as
    # calibration examples (0 disables).
    few_shot_examples: int = 3
    # Apply a fitted calibration (data/calibration.json) to final scores when
    # one exists and it beat the uncalibrated formula in cross-validation.
    use_calibration: bool = True
    calibration_min_samples: int = 10
    calibration_path: Path = Path("data/calibration.json")

    # ── LLM models ───────────────────────────
    gemini_model: str = "gemini-2.5-flash"
    openai_model: str = "gpt-4o-mini"
    anthropic_model: str = "claude-opus-5-5"
    # Claude: thinking depth ("low" | "medium" | "high" | "xhigh" | "max").
    anthropic_effort: str = "medium"
    # Transcribing an answer sheet is a simple task; low effort keeps it fast and cheap.
    anthropic_vision_effort: str = "low"
    anthropic_max_tokens: int = 16000
    # Gemini / OpenAI sampling settings (Claude models do not accept temperature).
    # Leave LLM_TEMPERATURE empty for OpenAI reasoning models that reject it.
    llm_temperature: Optional[float] = 0.2
    llm_max_tokens: int = 8192

    # ── Backend ──────────────────────────────
    backend_host: str = "0.0.0.0"
    backend_port: int = 8000
    backend_url: str = "http://localhost:8000"
    # Comma-separated list of allowed origins, or "*" for any origin.
    cors_origins: Optional[str] = "*"
    max_upload_mb: int = 20

    # ── Database ─────────────────────────────
    database_url: str = "sqlite:///data/explaingrade.db"

    # ── Scoring Weights ──────────────────────
    # The final score is the rubric total. Embedding similarity is used for the
    # off-topic check and confidence; give it weight here only for experiments.
    similarity_weight: float = 0.0
    llm_weight: float = 1.0

    # ── Embedding ────────────────────────────
    embedding_model: str = "all-MiniLM-L6-v2"

    # ── Answer checks ────────────────────────
    min_answer_words: int = 3
    max_answer_chars: int = 8000
    # Answers whose meaning is this far from both question and reference are
    # irrelevant without asking the LLM; up to the soft threshold the LLM is
    # told to check relevance carefully.
    offtopic_hard_threshold: float = 0.12
    offtopic_soft_threshold: float = 0.25
    # Share of an answer's 3-word phrases found in the reference that counts as copying.
    copy_reference_threshold: float = 0.75
    # Evaluations a student may request per hour (teachers are not limited).
    student_evaluations_per_hour: int = 60
    allow_student_signup: bool = True

    # ── RAG ───────────────────────────────────
    default_collection: str = "default"
    vector_store_dir: Path = Path("data/vector_store")
    default_chunk_size: int = 900
    default_overlap: int = 120
    max_retrieval_results: int = 10
    # Chunks used as grading context per evaluation, and the minimum cosine
    # similarity a chunk needs to be passed to the grader.
    rag_top_k: int = 3
    rag_min_relevance: float = 0.35

    # ── OCR ───────────────────────────────────
    # "auto": vision LLM when an API key is configured, else Tesseract.
    # "vision": always a vision LLM. "tesseract": never send images to an LLM.
    ocr_engine: str = "auto"
    ocr_dpi: int = 300
    ocr_language: str = "eng"
    # Longest image side sent to a vision model (pixels).
    vision_image_max_side: int = 1568

    # ── Background jobs ──────────────────────
    # Run a job worker thread inside the API process. Set false when running
    # dedicated workers with `python -m app.worker`.
    embedded_worker: bool = True
    job_poll_seconds: float = 1.0
    # A running job with no progress for this long is treated as interrupted.
    job_stale_seconds: int = 900
    max_job_files: int = 200

    # ── Exams & class analytics (Phase 3) ────
    pass_mark_percent: float = 40.0
    # Copy check between students' answers to the same question: flag a pair
    # when this share of their 3-word phrases (excluding phrases taken from the
    # model answer) is shared...
    copy_check_phrase_overlap: float = 0.45
    # ...or when embeddings are near-identical and some phrases are shared.
    copy_check_cosine: float = 0.97
    copy_check_min_words: int = 8

    # ── Auth ──────────────────────────────────
    # Every API endpoint except /, /health and login requires a bearer token.
    # Set AUTH_ENABLED=false only for local experiments: every caller is then
    # treated as an administrator.
    auth_enabled: bool = True
    # Signs login tokens. If unset (or shorter than 32 characters), a random
    # secret is generated once and kept in data/.jwt_secret.
    secret_key: Optional[str] = None
    access_token_minutes: int = 480
    login_max_attempts: int = 5
    login_lockout_seconds: int = 300
    # First start with an empty user table: create this admin account. Without
    # ADMIN_PASSWORD a random one is generated and written to
    # data/initial_admin_password.txt.
    admin_username: str = "admin"
    admin_password: Optional[str] = None
    # Create demo accounts (admin/teacher/student with published passwords) on
    # an empty database. For local demos only.
    seed_demo_users: bool = False

    # ── Paths ─────────────────────────────────
    data_dir: Path = Path("data")
    upload_dir: Path = Path("data/uploads")
    reports_dir: Path = Path("data/reports")
    dataset_path: Path = Path("data/dataset.json")

    model_config = {
        "env_file": ".env",
        "env_file_encoding": "utf-8",
        "case_sensitive": False,
        "extra": "ignore",
        "populate_by_name": True,
        # `KEY=` (empty) in .env means "not set" rather than an empty string.
        "env_parse_none_str": "",
    }

    # ── Derived helpers ──────────────────────

    @property
    def provider_order(self) -> List[str]:
        names = [p.strip().lower() for p in (self.llm_provider_order or "").split(",") if p.strip()]
        return [p for p in names if p in SUPPORTED_PROVIDERS]

    @property
    def cors_origin_list(self) -> List[str]:
        origins = [o.strip() for o in (self.cors_origins or "").split(",") if o.strip()]
        return origins or ["*"]

    @property
    def scoring_weights(self) -> tuple:
        """(similarity_weight, llm_weight), normalised to sum to 1."""
        sim = max(0.0, float(self.similarity_weight))
        llm = max(0.0, float(self.llm_weight))
        total = sim + llm
        if total <= 0:
            return 0.4, 0.6
        return sim / total, llm / total

    def api_key_for(self, provider: str) -> Optional[str]:
        key = {
            "gemini": self.gemini_api_key,
            "openai": self.openai_api_key,
            "anthropic": self.anthropic_api_key,
        }.get(provider)
        key = (key or "").strip()
        # Ignore unset values and untouched placeholders copied from .env.example.
        if not key or key.lower().startswith("your_"):
            return None
        return key


# ── Singleton ────────────────────────────────

_settings: Optional[Settings] = None


def get_settings() -> Settings:
    """Return the cached application settings (singleton)."""
    global _settings
    if _settings is None:
        _settings = Settings()
        for directory in (
            _settings.data_dir,
            _settings.upload_dir,
            _settings.reports_dir,
            _settings.vector_store_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
    return _settings


def reset_settings() -> None:
    """Drop the cached settings so the next call re-reads the environment (tests)."""
    global _settings
    _settings = None
