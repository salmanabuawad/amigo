"""Reading / writing document content with encryption for confidential sources, and answer-cache invalidation."""
from __future__ import annotations

import hashlib
import re
from datetime import datetime, timezone

from sqlalchemy import or_, update
from sqlalchemy.orm import Session

from .models import AnswerCache, Chunk, DocumentVersion, KnowledgeSource
from .security.crypto import decrypt_text, encrypt_text


def content_hash(text: str) -> str:
    norm = re.sub(r"\s+", " ", text).strip().lower()
    return hashlib.sha256(norm.encode()).hexdigest()


def set_version_text(v: DocumentVersion, text: str, confidential: bool) -> None:
    if confidential:
        v.text, v.text_encrypted = None, encrypt_text(text)
    else:
        v.text, v.text_encrypted = text, None


def version_text(v: DocumentVersion) -> str:
    return v.text if v.text is not None else decrypt_text(v.text_encrypted)


def chunk_text(c: Chunk) -> str:
    return c.text if c.text is not None else decrypt_text(c.text_encrypted)


def is_confidential(src: KnowledgeSource) -> bool:
    return bool(src.confidential)


def invalidate_cache(db: Session, *, source_ids: list[int] | None = None, document_ids: list[int] | None = None,
                     everything: bool = False) -> int:
    now = datetime.now(timezone.utc)
    q = update(AnswerCache).where(AnswerCache.invalidated_at.is_(None))
    conds = []
    if source_ids:
        conds.append(AnswerCache.source_ids.overlap(source_ids))
    if document_ids:
        conds.append(AnswerCache.document_ids.overlap(document_ids))
    if not everything:
        if not conds:
            return 0
        q = q.where(or_(*conds))
    return db.execute(q.values(invalidated_at=now)).rowcount or 0
