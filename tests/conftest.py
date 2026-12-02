"""
Shared test setup.

* No real API keys are used: provider keys are cleared before anything reads
  settings, so a developer's .env can never trigger paid network calls.
* Embeddings are replaced with a deterministic bag-of-words hash, so tests
  run offline without downloading a sentence-transformer model.
* Each test gets its own SQLite database and vector-store directory.
"""

import hashlib
import os
import re
import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

for _key in ("GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY"):
    os.environ[_key] = ""

FAKE_DIM = 64


def fake_embed(text: str) -> np.ndarray:
    vector = np.zeros(FAKE_DIM, dtype=np.float32)
    for token in re.findall(r"[a-z0-9]+", (text or "").lower()):
        bucket = int(hashlib.md5(token.encode()).hexdigest(), 16) % FAKE_DIM
        vector[bucket] += 1.0
    norm = np.linalg.norm(vector)
    return vector / norm if norm else vector


@pytest.fixture(autouse=True)
def fake_embeddings(monkeypatch):
    from app import embedding

    monkeypatch.setattr(embedding, "get_embedding", fake_embed)
    monkeypatch.setattr(
        embedding,
        "get_embeddings_batch",
        lambda texts: np.vstack([fake_embed(t) for t in texts]) if texts
        else np.zeros((0, FAKE_DIM), dtype=np.float32),
    )
    monkeypatch.setattr(embedding, "get_embedding_dimension", lambda: FAKE_DIM)
    monkeypatch.setattr(embedding, "get_model_name", lambda: "fake-hash-embedding")


# Set TEST_DATABASE_URL (e.g. postgresql+psycopg://user:pw@localhost/test) to run
# the suite against PostgreSQL. Its tables are emptied before every test.
TEST_DATABASE_URL = os.environ.get("TEST_DATABASE_URL")


@pytest.fixture(scope="session")
def migrated_template(tmp_path_factory):
    """Run the Alembic migrations once; tests start from a copy (or a truncated PostgreSQL)."""
    from sqlalchemy import create_engine, text

    from config import reset_settings
    from database.models import Base
    from database.session import init_db, reset_engine

    if TEST_DATABASE_URL:
        engine = create_engine(TEST_DATABASE_URL)
        Base.metadata.drop_all(engine)
        with engine.begin() as conn:
            conn.execute(text("DROP TABLE IF EXISTS alembic_version"))
        engine.dispose()
        url, path = TEST_DATABASE_URL, None
    else:
        path = tmp_path_factory.mktemp("template") / "template.db"
        url = f"sqlite:///{path}"
    previous = os.environ.get("DATABASE_URL")
    os.environ["DATABASE_URL"] = url
    reset_settings()
    reset_engine()
    init_db()
    reset_engine()
    if previous is None:
        os.environ.pop("DATABASE_URL", None)
    else:
        os.environ["DATABASE_URL"] = previous
    return path


def _empty_postgres() -> None:
    from sqlalchemy import text

    from database.models import Base
    from database.session import get_engine

    names = ", ".join(f'"{t.name}"' for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE TABLE {names} RESTART IDENTITY CASCADE"))


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch, migrated_template):
    import shutil

    from config import reset_settings
    from database.session import init_db, reset_engine
    from rag.vector_store import clear_store_cache

    if TEST_DATABASE_URL:
        monkeypatch.setenv("DATABASE_URL", TEST_DATABASE_URL)
    else:
        shutil.copy(migrated_template, tmp_path / "test.db")
        monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("VECTOR_STORE_DIR", str(tmp_path / "vector_store"))
    monkeypatch.setenv("ALLOW_RULE_BASED_FALLBACK", "true")
    monkeypatch.setenv("CALIBRATION_PATH", str(tmp_path / "calibration.json"))
    # One grading per answer unless a test asks for more (keeps call counts simple).
    monkeypatch.setenv("GRADING_SAMPLES", "1")
    monkeypatch.setenv("SECOND_OPINION_PROVIDER", "")
    # Most tests exercise features, not access control; tests/test_auth.py turns it on.
    monkeypatch.setenv("AUTH_ENABLED", "false")
    monkeypatch.setenv("DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("UPLOAD_DIR", str(tmp_path / "data" / "uploads"))
    # Jobs are run explicitly in tests (Worker().run_once()), not by a thread.
    monkeypatch.setenv("EMBEDDED_WORKER", "false")
    from app.auth import login_throttle

    login_throttle.reset()
    reset_settings()
    reset_engine()
    clear_store_cache()
    if TEST_DATABASE_URL:
        _empty_postgres()
    init_db()
    yield
    reset_engine()
    clear_store_cache()
    reset_settings()


CRITERION_KEYS = ("correctness", "completeness", "technical_depth", "relevance", "clarity", "examples", "originality")


def make_llm_json(score: float = 7.5, verdict: str = "partially_correct", **overrides) -> dict:
    """A valid rubric evaluation: every criterion = `score` unless overridden by key."""
    criteria = {
        k: {"score": overrides.pop(k, score), "evidence": "", "reason": f"{k} reason"} for k in CRITERION_KEYS
    }
    data = {
        "criteria": criteria,
        "key_points": [
            {"point": "Light energy is converted", "status": "covered", "evidence": ""},
            {"point": "chlorophyll", "status": "missing", "evidence": ""},
        ],
        "verdict": verdict,
        "verdict_reason": "Covers the main idea but misses chlorophyll.",
        "strengths": ["Mentions sunlight"],
        "weaknesses": ["Does not mention chlorophyll"],
        "improvements": ["Explain the role of chlorophyll."],
        "feedback": "Good answer; mention chlorophyll.",
        "model_answer": "",
        "manipulation_detected": False,
        "manipulation_note": "",
    }
    data.update(overrides)
    return data


VALID_LLM_JSON = make_llm_json()


def _quote_from(user_prompt: str) -> str:
    """First few words of the student answer in a grading prompt (a real quote)."""
    import re as _re

    match = _re.search(r"<student_answer>\n(.*?)\n</student_answer>", user_prompt, _re.S)
    words = (match.group(1) if match else "").split()
    return " ".join(words[:4])


class RecordingProvider:
    """Stand-in LLM provider that records prompts and returns a fixed evaluation.

    Like a real grader, it quotes the actual student answer as evidence for
    the criteria that need it.
    """

    name = "gemini"
    calls: list = []
    reply: dict = VALID_LLM_JSON
    error: Exception = None

    def __init__(self, api_key, settings):
        self.api_key = api_key

    @property
    def model(self):
        return "fake-model"

    def evaluate(self, system_prompt, user_prompt):
        import copy

        from app.llm.schema import LLMEvaluation

        type(self).calls.append({"api_key": self.api_key, "system": system_prompt, "user": user_prompt})
        if type(self).error is not None:
            raise type(self).error
        reply = copy.deepcopy(type(self).reply)
        quote = _quote_from(user_prompt)
        for key in ("correctness", "completeness", "technical_depth", "examples"):
            if not reply["criteria"][key]["evidence"]:
                reply["criteria"][key]["evidence"] = quote
        return LLMEvaluation.model_validate(reply)


@pytest.fixture
def recording_provider(monkeypatch):
    """Route 'gemini' to RecordingProvider and give it a configured key."""
    from app.llm import router
    from config import reset_settings

    RecordingProvider.calls = []
    RecordingProvider.reply = dict(VALID_LLM_JSON)
    RecordingProvider.error = None
    monkeypatch.setitem(router.PROVIDERS, "gemini", RecordingProvider)
    monkeypatch.setenv("GEMINI_API_KEY", "AIza-test-key")
    reset_settings()
    return RecordingProvider
