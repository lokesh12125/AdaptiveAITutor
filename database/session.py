"""
database/session.py
-------------------
Database engine creation, session management, and initialization.
Uses SQLite by default for zero-config deployment.
"""

from __future__ import annotations

import logging
from contextlib import contextmanager
from pathlib import Path
from typing import Generator, Optional

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from config import get_settings
from database.models import Base

logger = logging.getLogger("ExplainGrade.database")

_engine = None
_SessionFactory = None


def reset_engine() -> None:
    """Dispose the cached engine and session factory (tests / config changes)."""
    global _engine, _SessionFactory
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _SessionFactory = None


def get_engine():
    """Create or return the cached SQLAlchemy engine."""
    global _engine
    if _engine is None:
        settings = get_settings()
        _engine = create_engine(
            settings.database_url,
            echo=settings.debug,
            connect_args={"check_same_thread": False} if "sqlite" in settings.database_url else {},
            pool_pre_ping=True,
        )
        # Enable WAL mode for SQLite (better concurrent read performance)
        if "sqlite" in settings.database_url:
            @event.listens_for(_engine, "connect")
            def _set_sqlite_pragma(dbapi_conn, connection_record):
                cursor = dbapi_conn.cursor()
                cursor.execute("PRAGMA journal_mode=WAL")
                cursor.execute("PRAGMA foreign_keys=ON")
                cursor.close()
    return _engine


def _get_session_factory() -> sessionmaker:
    """Create or return the cached session factory."""
    global _SessionFactory
    if _SessionFactory is None:
        _SessionFactory = sessionmaker(bind=get_engine(), expire_on_commit=False)
    return _SessionFactory


@contextmanager
def get_session() -> Generator[Session, None, None]:
    """Context manager yielding a database session with automatic commit/rollback."""
    session = _get_session_factory()()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


_PROJECT_ROOT = Path(__file__).resolve().parent.parent
_LEGACY_TABLES = {"evaluations", "users", "documents"}


def _alembic_config():
    from alembic.config import Config

    cfg = Config(str(_PROJECT_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(_PROJECT_ROOT / "migrations"))
    return cfg


def init_db() -> None:
    """
    Bring the database schema up to date. Safe to call on every start-up.

    * New database: apply every Alembic migration.
    * Database already under Alembic: apply pending migrations.
    * Database created before migrations existed (by `create_all`): add the
      missing tables and columns once, then record it as being at the latest
      migration so future changes go through Alembic.
    """
    from alembic import command

    engine = get_engine()
    cfg = _alembic_config()
    tables = set(inspect(engine).get_table_names())

    with engine.begin() as connection:
        cfg.attributes["connection"] = connection
        if "alembic_version" not in tables and tables & _LEGACY_TABLES:
            Base.metadata.create_all(bind=connection)
            _add_missing_columns(connection)
            command.stamp(cfg, "head")
            logger.info("Existing database adopted into Alembic migrations (stamped at head).")
        else:
            command.upgrade(cfg, "head")

    _backfill_question_keys()
    logger.info("Database schema is up to date.")
    # First users are created by app.auth.ensure_initial_users() at API start-up.


def current_revision() -> Optional[str]:
    """The Alembic revision the database is at (None if unmanaged)."""
    from alembic.runtime.migration import MigrationContext

    with get_engine().connect() as connection:
        return MigrationContext.configure(connection).get_current_revision()


def _backfill_question_keys() -> None:
    """Fill question_key for evaluations stored before the column existed."""
    from database.models import Evaluation
    from database.repository import question_key

    with get_session() as session:
        rows = session.query(Evaluation).filter(Evaluation.question_key.is_(None)).all()
        for row in rows:
            row.question_key = question_key(row.question)
        if rows:
            logger.info("Backfilled question keys for %d evaluations.", len(rows))


def _add_missing_columns(conn) -> None:
    """
    One-time bridge for databases created before Alembic: add nullable columns
    that exist in the models but not in the database. All later schema changes
    are Alembic migrations.
    """
    inspector = inspect(conn)
    existing_tables = set(inspector.get_table_names())
    for table in Base.metadata.sorted_tables:
        if table.name not in existing_tables:
            continue
        present = {col["name"] for col in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name in present:
                continue
            if not column.nullable:
                logger.warning(
                    "Column %s.%s is missing and NOT NULL; add it with a migration.",
                    table.name, column.name,
                )
                continue
            col_type = column.type.compile(dialect=conn.dialect)
            conn.execute(text(f'ALTER TABLE "{table.name}" ADD COLUMN "{column.name}" {col_type}'))
            logger.info("Added missing column %s.%s", table.name, column.name)
