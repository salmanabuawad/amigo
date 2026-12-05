from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from .config import get_settings


class Base(DeclarativeBase):
    pass


@lru_cache
def get_engine() -> Engine:
    return create_engine(get_settings().database_url, pool_pre_ping=True, future=True)


@lru_cache
def _sessionmaker() -> sessionmaker[Session]:
    return sessionmaker(bind=get_engine(), expire_on_commit=False)


def SessionLocal() -> Session:  # noqa: N802 - mirrors the SQLAlchemy idiom
    return _sessionmaker()()


@contextmanager
def session_scope() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_schema() -> None:
    """Create all tables (idempotent) and remove what the AI features left behind."""
    from . import appsettings, kiosk, models, reviewed_answers, rights, welcome  # noqa: F401 - register models

    eng = get_engine()
    Base.metadata.create_all(eng)
    with eng.begin() as c:
        # no AI: no embeddings (vector search), no answer-engine index; full-text search only
        c.execute(text("DROP INDEX IF EXISTS ix_chunks_embedding"))
        c.execute(text("ALTER TABLE chunks DROP COLUMN IF EXISTS embedding"))
        c.execute(text("DROP TABLE IF EXISTS amigo_rights, amigo_rights_versions"))
        c.execute(text("DELETE FROM app_settings WHERE key IN ('ai.models', 'voice.elevenlabs', 'avatar')"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_tsv ON chunks USING gin (tsv)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_external_id ON documents (external_id)"))
