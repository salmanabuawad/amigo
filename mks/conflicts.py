"""Conflict detection and evaluation between sources.

Detection: two chunks from documents of *different sources* that talk about the same thing (full-text search finds
the candidates; their word overlap is at least MKS_CONFLICT_SIMILARITY) but state different figures (amounts,
percentages, ages, dates). No AI: a reviewer decides what the rules below leave open.

Evaluation, in order:
1. applicability — a document that is expired or not yet effective loses;
1a. local jurisdiction — Netanya's own information (MKS_LOCAL_JURISDICTION) prevails over other sites';
2. authority — the lower authority level (1 = legislation) prevails;
3. effective date — at equal authority and jurisdiction, the more recent document prevails;
4. jurisdiction — at equal authority with different jurisdictions the answer depends on the resident's
   case, so the conflict stays open.
Anything not decided by these rules is flagged for administrative review (status `open`).
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit
from datetime import date

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from .config import get_settings
from .content import chunk_text
from .models import Chunk, Conflict, ConflictStatus, Document, DocStatus, KnowledgeSource

_FIGURE = re.compile(r"(?<![\w.])(\d{1,3}(?:[,.]\d{3})+|\d+(?:\.\d+)?)\s*(%|₪|ש\"ח|nis|ils|€|\$|years?|שנים|ans|años)?",
                     re.IGNORECASE)
_DATE = re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}\b|\b(19|20)\d{2}-\d{2}-\d{2}\b")


def figures(t: str) -> set[str]:
    out = {m.group(0) for m in _DATE.finditer(t)}
    for m in _FIGURE.finditer(_DATE.sub(" ", t)):
        num = m.group(1).replace(",", "")
        if len(num) == 4 and num.startswith(("19", "20")) and not m.group(2):
            continue  # bare years are context, not figures
        out.add(num + (m.group(2) or "").lower())
    return out


def _applicable(doc: Document, src: KnowledgeSource, today: date) -> bool:
    if doc.expires_at and doc.expires_at < today:
        return False
    if src.valid_until and src.valid_until < today:
        return False
    if src.valid_from and src.valid_from > today:
        return False
    if doc.effective_date and doc.effective_date > today:
        return False
    return True


def evaluate(doc_a: Document, src_a: KnowledgeSource, doc_b: Document, src_b: KnowledgeSource) -> tuple[int | None, dict]:
    today = date.today()
    ev = {"authority": [src_a.authority_level, src_b.authority_level],
          "effective_dates": [str(doc_a.effective_date or ""), str(doc_b.effective_date or "")],
          "jurisdiction": [src_a.jurisdiction, src_b.jurisdiction]}
    app_a, app_b = _applicable(doc_a, src_a, today), _applicable(doc_b, src_b, today)
    ev["applicable"] = [app_a, app_b]
    if app_a != app_b:
        ev["decided_by"] = "applicability"
        return (doc_a.id if app_a else doc_b.id), ev
    # the city Amigo serves: its own information prevails over other sites' (the owner's rule), then authority
    local = get_settings().local_jurisdiction
    if (src_a.jurisdiction == local) != (src_b.jurisdiction == local):
        ev["decided_by"] = "local_jurisdiction"
        return (doc_a.id if src_a.jurisdiction == local else doc_b.id), ev
    if src_a.authority_level != src_b.authority_level:
        ev["decided_by"] = "authority"
        return (doc_a.id if src_a.authority_level < src_b.authority_level else doc_b.id), ev
    if src_a.jurisdiction != src_b.jurisdiction:
        ev["decided_by"] = None
        ev["reason"] = "same authority level, different jurisdictions: applicability depends on the case"
        return None, ev
    if doc_a.effective_date and doc_b.effective_date and doc_a.effective_date != doc_b.effective_date:
        ev["decided_by"] = "effective_date"
        return (doc_a.id if doc_a.effective_date > doc_b.effective_date else doc_b.id), ev
    ev["decided_by"] = None
    ev["reason"] = "same authority, jurisdiction and effective date"
    return None, ev


_WORD = re.compile(r"[^\W\d_]{3,}")


def words(t: str) -> set[str]:
    return {w.lower() for w in _WORD.findall(t)}


def overlap(a: set[str], b: set[str]) -> float:
    """Jaccard overlap of two passages' words: how much they talk about the same thing."""
    return len(a & b) / len(a | b) if a and b else 0.0


def _same_publisher(url_a: str | None, url_b: str | None) -> bool:
    if not url_a or not url_b:
        return False
    return urlsplit(url_a).netloc.lower() == urlsplit(url_b).netloc.lower()


def detect_for_version(db: Session, doc: Document, src: KnowledgeSource, chunks: list[Chunk]) -> list[Conflict]:
    """Compare a new version's chunks with active chunks of *other* documents. Returns created conflicts."""
    s = get_settings()
    created: list[Conflict] = []
    seen_pairs: set[int] = set()
    for c in chunks:
        ctext = chunk_text(c)
        fa = figures(ctext)
        wa = words(ctext)
        if not fa or not wa:
            continue
        # candidates: the passages of other sources that share most of this passage's longest words
        key = sorted(wa, key=len, reverse=True)[:16]
        tsq = func.to_tsquery("simple", " | ".join(key))
        rows = db.execute(
            select(Chunk)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.active, Chunk.document_id != doc.id, Chunk.source_id != src.id, Document.status == DocStatus.active,
                   Document.original_id.is_(None), Document.duplicate_of_id.is_(None), Chunk.tsv.op("@@")(tsq))
            .order_by(func.ts_rank(Chunk.tsv, tsq).desc()).limit(5)).scalars().all()
        for other in rows:
            if other.document_id in seen_pairs:
                continue
            otext = chunk_text(other)
            sim = overlap(wa, words(otext))
            if sim < s.conflict_similarity:
                continue
            fb = figures(otext)
            if not fb or fa == fb or not (fa ^ fb):
                continue
            # skip when one statement's figures are a subset of the other's (more detail, not a contradiction)
            if fa <= fb or fb <= fa:
                continue
            exists = db.scalar(select(Conflict.id).where(
                Conflict.status.in_([ConflictStatus.open, ConflictStatus.auto_resolved]),
                or_(and_(Conflict.document_a_id == doc.id, Conflict.document_b_id == other.document_id),
                    and_(Conflict.document_a_id == other.document_id, Conflict.document_b_id == doc.id))))
            if exists:
                continue
            odoc_ = db.get(Document, other.document_id)
            if _same_publisher(doc.url, odoc_.url):
                # two pages of one website (e.g. the municipality's discount page and its tax order) are one publisher
                # saying different things about different cases, not contradicting sources; skipping them also keeps
                # a site crawl from making hundreds of model calls
                continue
            desc = "different figures in similar statements from different sources"
            odoc = db.get(Document, other.document_id)
            osrc = db.get(KnowledgeSource, odoc.source_id)
            preferred, ev = evaluate(doc, src, odoc, osrc)
            ev["similarity"] = round(float(sim), 3)
            ev["figures"] = [sorted(fa), sorted(fb)]
            conf = Conflict(document_a_id=doc.id, document_b_id=odoc.id, chunk_a_id=c.id, chunk_b_id=other.id,
                            excerpt_a=ctext[:1500], excerpt_b=otext[:1500], description=desc, evaluation=ev,
                            preferred_document_id=preferred,
                            status=ConflictStatus.auto_resolved if preferred else ConflictStatus.open)
            db.add(conf)
            created.append(conf)
            seen_pairs.add(other.document_id)
    db.flush()
    return created


def suppressed_documents(db: Session, doc_ids: list[int]) -> tuple[set[int], dict[int, list[int]]]:
    """For retrieval: documents that lose a decided conflict against another retrieved document,
    and open conflicts among the retrieved documents (doc -> conflict ids)."""
    if not doc_ids:
        return set(), {}
    rows = db.scalars(select(Conflict).where(
        Conflict.document_a_id.in_(doc_ids), Conflict.document_b_id.in_(doc_ids),
        Conflict.status.in_([ConflictStatus.open, ConflictStatus.auto_resolved, ConflictStatus.resolved]))).all()
    losers: set[int] = set()
    open_: dict[int, list[int]] = {}
    for c in rows:
        if c.status == ConflictStatus.open:
            open_.setdefault(c.document_a_id, []).append(c.id)
            open_.setdefault(c.document_b_id, []).append(c.id)
        elif c.preferred_document_id:
            losers.add(c.document_b_id if c.preferred_document_id == c.document_a_id else c.document_a_id)
    return losers, open_

