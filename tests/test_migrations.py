"""Alembic migrations stay in sync with the models and adopt pre-Alembic databases."""

import sqlite3

import pytest
from sqlalchemy import create_engine, inspect

from config import reset_settings
from database.models import Base
from database.session import current_revision, init_db, reset_engine

pytestmark = pytest.mark.skipif(
    bool(__import__("os").environ.get("TEST_DATABASE_URL")),
    reason="Uses throwaway SQLite files",
)


@pytest.fixture
def fresh_db(tmp_path, monkeypatch):
    path = tmp_path / "fresh.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{path}")
    reset_settings()
    reset_engine()
    yield path
    reset_engine()


def _head() -> str:
    from alembic.script import ScriptDirectory

    from database.session import _alembic_config

    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def test_migrations_create_exactly_the_models_schema(fresh_db):
    from alembic.autogenerate import compare_metadata
    from alembic.runtime.migration import MigrationContext

    init_db()
    assert current_revision() == _head()
    engine = create_engine(f"sqlite:///{fresh_db}")
    with engine.connect() as conn:
        diff = compare_metadata(MigrationContext.configure(conn), Base.metadata)
    engine.dispose()
    assert diff == [], f"Models and migrations differ; run `alembic revision --autogenerate`: {diff}"


def test_downgrade_to_base_and_back(fresh_db):
    from alembic import command

    from database.session import _alembic_config, get_engine

    init_db()
    cfg = _alembic_config()
    with get_engine().begin() as conn:
        cfg.attributes["connection"] = conn
        command.downgrade(cfg, "base")
    assert set(inspect(get_engine()).get_table_names()) <= {"alembic_version"}
    init_db()
    assert "jobs" in inspect(get_engine()).get_table_names()


def test_pre_alembic_database_is_adopted(fresh_db):
    # Schema of the original project (before any of the upgrades), with one row.
    conn = sqlite3.connect(fresh_db)
    conn.executescript("""
        CREATE TABLE users (id VARCHAR(36) PRIMARY KEY, username VARCHAR(100) NOT NULL UNIQUE,
            password_hash VARCHAR(255) NOT NULL, display_name VARCHAR(150) NOT NULL,
            role VARCHAR(20) NOT NULL, email VARCHAR(255), created_at DATETIME NOT NULL,
            is_active BOOLEAN NOT NULL);
        CREATE TABLE evaluations (id VARCHAR(36) PRIMARY KEY, user_id VARCHAR(36),
            question TEXT NOT NULL, model_answer TEXT NOT NULL, student_answer TEXT NOT NULL,
            final_score FLOAT, grade VARCHAR(5), status VARCHAR(20) NOT NULL,
            created_at DATETIME NOT NULL);
        INSERT INTO evaluations VALUES ('e1', NULL, 'What is osmosis?', 'm', 's', 6.5, 'C',
            'completed', '2026-01-01 10:00:00');
    """)
    conn.close()

    init_db()

    assert current_revision() == _head()
    engine = create_engine(f"sqlite:///{fresh_db}")
    columns = {c["name"] for c in inspect(engine).get_columns("evaluations")}
    assert {"question_key", "needs_review", "teacher_score", "submission_id"} <= columns
    assert {"exams", "submissions", "jobs"} <= set(inspect(engine).get_table_names())
    with engine.connect() as c:
        row = c.exec_driver_sql("SELECT final_score, question_key FROM evaluations WHERE id='e1'").one()
    engine.dispose()
    assert row[0] == 6.5 and row[1]  # data kept, new key backfilled
    init_db()  # second start: normal upgrade path, no errors
