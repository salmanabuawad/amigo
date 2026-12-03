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
    """Create the pgvector extension and all tables (idempotent)."""
    from . import appsettings, avatar, avatar_gen, models, reviewed_answers, rights, welcome  # noqa: F401 - register models

    eng = get_engine()
    with eng.begin() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
    Base.metadata.create_all(eng)
    with eng.begin() as c:
        # approximate-nearest-neighbour index on active chunks; full-text index for hybrid retrieval
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_embedding ON chunks "
                       "USING hnsw (embedding vector_cosine_ops)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_chunks_tsv ON chunks USING gin (tsv)"))
        c.execute(text("CREATE INDEX IF NOT EXISTS ix_documents_external_id ON documents (external_id)"))
        # columns added after the first release (create_all does not alter existing tables)
        c.execute(text("ALTER TABLE welcome_recordings ADD COLUMN IF NOT EXISTS video_enc bytea"))
        c.execute(text("ALTER TABLE welcome_recordings ADD COLUMN IF NOT EXISTS video_engine varchar(80) DEFAULT ''"))
        c.execute(text("ALTER TABLE welcome_recordings ADD COLUMN IF NOT EXISTS likeness_consent_id integer "
                       "REFERENCES voice_consents(id)"))
        c.execute(text("ALTER TABLE voice_consents ADD COLUMN IF NOT EXISTS allows_likeness boolean DEFAULT false"))
        c.execute(text("ALTER TABLE avatar_clips ADD COLUMN IF NOT EXISTS meta jsonb DEFAULT '{}'::jsonb"))
        c.execute(text("ALTER TABLE welcome_recordings ADD COLUMN IF NOT EXISTS preview_enc bytea"))
