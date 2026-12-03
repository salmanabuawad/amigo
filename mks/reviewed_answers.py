"""Reviewed answers: answers to the most common questions, written from the official sources and approved by staff,
returned as they are (no model judgment), so a resident gets the same answer every time, at once, in any language.

Source: AMIGO_COMPACT_KB (fast.sqlite) — 48 draft answers grounded in the official snapshot of 2026-12-03, with their
question phrasings in five languages — shipped as mks/data/reviewed_answers.json (deploy/tools/build_reviewed_answers.py).

Governance (enforced here):
  * a draft is never served: an answer is served only after staff approve it, and only while its text and sources are
    exactly what was approved (any edit sends it back to draft);
  * in another language, only an approved translation of the current Hebrew text is served (local AI drafts it);
  * a question gets a reviewed answer only on a clear match: an exact phrasing, or a close meaning match (bge-m3 on the
    PC's GPU) to a bank question the answer covers, with no different answer nearly as close; a follow-up in a
    conversation goes to the regular answer pipeline;
  * the answer carries its official sources and their snapshot date, and never confirms personal eligibility.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from .db import Base

log = logging.getLogger("mks.reviewed")
DATA_FILE = Path(__file__).resolve().parent / "data" / "reviewed_answers.json"
LANGS = ("he", "en", "fr", "es", "ru", "am")
NAMES = {"en": "English", "fr": "French", "es": "Spanish", "ru": "Russian", "am": "Amharic"}
_J = JSONB().with_variant(JSON(), "sqlite")
SEM_MATCH, SEM_MARGIN = 0.86, 0.03     # bge-m3 cosine to a covered bank question; lead over a different answer
SEM_SURE_ALONE = 0.90                  # this close, an uncovered neighbouring question does not block the match


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ReviewedAnswer(Base):
    __tablename__ = "reviewed_answers"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    question_he: Mapped[str] = mapped_column(Text, default="")
    answer_he: Mapped[str] = mapped_column(Text, default="")
    procedure: Mapped[str | None] = mapped_column(Text, nullable=True)
    documents: Mapped[str | None] = mapped_column(Text, nullable=True)
    agency: Mapped[str | None] = mapped_column(String(300), nullable=True)
    source_refs: Mapped[list] = mapped_column(_J, default=list)       # [{"url", "downloaded_at", "source_id"}]
    question_ids: Mapped[list] = mapped_column(_J, default=list)      # bank questions it answers
    domain: Mapped[str | None] = mapped_column(String(8), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft | approved | disabled
    approved_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    approved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    origin: Mapped[str] = mapped_column(String(40), default="file")
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReviewedTranslation(Base):
    __tablename__ = "reviewed_answer_translations"
    answer_id: Mapped[str] = mapped_column(ForeignKey("reviewed_answers.id", ondelete="CASCADE"), primary_key=True)
    lang: Mapped[str] = mapped_column(String(8), primary_key=True)
    text: Mapped[str] = mapped_column(Text)
    src_hash: Mapped[str] = mapped_column(String(64))                 # the Hebrew text it translates
    status: Mapped[str] = mapped_column(String(20), default="machine")  # machine | approved
    engine: Mapped[str] = mapped_column(String(120), default="")
    updated_by: Mapped[str] = mapped_column(String(120), default="system")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def _h(text: str) -> str:
    return hashlib.sha256(unicodedata.normalize("NFC", (text or "").strip()).encode()).hexdigest()


def content_hash(a: ReviewedAnswer) -> str:
    """What staff approve: the Hebrew answer and its sources."""
    return _h(a.answer_he + "\n" + json.dumps(sorted(r.get("url", "") for r in a.source_refs or []), ensure_ascii=False))


def norm(text: str) -> str:
    """The package's own normalization (fast.sqlite aliases): words only, NFKC, case-folded."""
    return " ".join(re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text or "").casefold()))


# ------------------------------------------------------------------------------------------ file → database
def load_file() -> dict:
    return json.loads(DATA_FILE.read_text(encoding="utf-8"))


def seed(db: Session) -> int:
    """Add the file's answers the database does not have, as drafts (never changes an existing one)."""
    have = set(db.scalars(select(ReviewedAnswer.id)))
    n = 0
    for r in load_file()["answers"]:
        if r["id"] in have:
            continue
        db.add(ReviewedAnswer(
            id=r["id"], question_he=r.get("question_he") or "", answer_he=r.get("answer_he") or "",
            procedure=r.get("procedure"), documents=r.get("required_documents"), agency=r.get("responsible_agency"),
            source_refs=[{k: x.get(k) for k in ("url", "downloaded_at", "source_id")} for x in r.get("source_refs") or []],
            question_ids=list(r.get("question_ids") or []),
            domain=None if r.get("domain_id") is None else str(r["domain_id"]), status="draft"))
        n += 1
    db.flush()
    return n


# ------------------------------------------------------------------------------------------ matching
_alias_index: dict[str, str] | None = None
_qtext_index: dict[str, set[str]] | None = None


def _indexes() -> tuple[dict[str, str], dict[str, set[str]]]:
    """normalized phrasing → answer id (the package's aliases), and normalized bank question text → question ids."""
    global _alias_index, _qtext_index
    if _alias_index is None:
        _alias_index = {}
        for a in load_file()["aliases"]:
            _alias_index.setdefault(a["text"], a["answer_id"])
        _qtext_index = {}
        from .rights import QUESTIONS_FILE
        if QUESTIONS_FILE.exists():
            for q in json.loads(QUESTIONS_FILE.read_text(encoding="utf-8"))["questions"]:
                for texts in q["texts"].values():
                    for t in texts:
                        _qtext_index.setdefault(norm(t), set()).add(q["id"])
    return _alias_index, _qtext_index or {}


def find(db: Session, question: str) -> tuple[ReviewedAnswer | None, str]:
    """(answer, how) for a resident's question: an exact phrasing, or a clear meaning match on the GPU."""
    answers = {a.id: a for a in db.scalars(select(ReviewedAnswer).where(ReviewedAnswer.status != "disabled"))}
    if not answers:
        return None, ""
    by_q: dict[str, str] = {}
    for a in answers.values():
        for qid in a.question_ids or []:
            by_q.setdefault(qid, a.id)
    aliases, qtexts = _indexes()
    n = norm(question)
    if n in aliases and aliases[n] in answers:
        return answers[aliases[n]], "exact"
    for a in answers.values():                     # the card's own question
        if a.question_he and norm(a.question_he) == n:
            return a, "exact"
    for qid in qtexts.get(n, ()):
        if qid in by_q:
            return answers[by_q[qid]], "exact"
    from .rights import semantic_bank
    sb = semantic_bank()
    if sb is None:
        return None, ""
    hits = sb.search(question, k=5)
    if not hits or hits[0][1] < SEM_MATCH:
        return None, ""
    aid = by_q.get(hits[0][0])
    if not aid:
        return None, ""
    # no different (or unanswered) bank question nearly as close: otherwise the intent is not clear
    for qid, s in hits[1:]:
        other = by_q.get(qid)
        if s >= hits[0][1] - SEM_MARGIN and other != aid and (other is not None or hits[0][1] < SEM_SURE_ALONE):
            return None, ""     # a different card nearly as close (or, for a weaker match, an uncovered question)
    return answers[aid], f"meaning {hits[0][1]:.2f}"


def served_text(db: Session, a: ReviewedAnswer, lang: str) -> str | None:
    """The approved text in that language, or None (not approved, changed since approval, or no approved translation)."""
    if a.status != "approved" or a.approved_hash != content_hash(a):
        return None
    if lang == "he":
        return a.answer_he
    t = db.get(ReviewedTranslation, (a.id, lang))
    if t is None or t.status != "approved" or t.src_hash != _h(a.answer_he):
        return None
    return t.text


def match(db: Session, question: str, language: str, history: list | None) -> tuple[ReviewedAnswer, str, str] | None:
    """(answer, text, how) when the first question of a conversation has an approved answer in its language."""
    if history:
        return None
    a, how = find(db, question)
    if a is None:
        return None
    text = served_text(db, a, language)
    if not text:
        log.info("reviewed answer %s matched (%s) but not approved for %s", a.id, how, language)
        return None
    return a, text, how


def events(db: Session, a: ReviewedAnswer, text: str, question: str, language: str):
    """The same events as the regular pipeline: the official sources, the text, done."""
    from .models import Document
    sources = []
    for i, r in enumerate(a.source_refs or [], 1):
        url = r.get("url") or ""
        doc = db.scalar(select(Document).where(Document.url == url).limit(1)) if url else None
        sources.append({"n": i, "title": (doc.title.strip() if doc and doc.title else (a.agency or url))[:200], "url": url,
                        "authority": "Official government publications", "effective_date": (r.get("downloaded_at") or "")[:10],
                        "under_review": False, "excerpt": ""})
    yield {"type": "sources", "verified": True, "sources": sources, "under_review": False, "query": question, "language": language}
    yield {"type": "delta", "text": text}
    yield {"type": "done", "status": "answered", "answer": text, "language": language, "followups": [],
           "outcome": "answered", "answer_path": "reviewed", "reviewed_answer": a.id}


# ------------------------------------------------------------------------------------------ administration
def edit(a: ReviewedAnswer, body: dict, actor: str) -> None:
    for k in ("question_he", "answer_he", "procedure", "documents", "agency"):
        if k in body:
            v = str(body[k] or "").strip()
            if k == "answer_he" and not v:
                raise ValueError("the Hebrew answer is required")
            setattr(a, k, v or (None if k in ("procedure", "documents", "agency") else ""))
    if "source_refs" in body:
        refs = []
        for r in body["source_refs"] or []:
            url = str((r or {}).get("url") or "").strip()
            if not url.startswith("https://"):
                raise ValueError("every source must be an https:// address")
            refs.append({"url": url, "downloaded_at": (r or {}).get("downloaded_at"), "source_id": (r or {}).get("source_id")})
        if not refs:
            raise ValueError("an answer needs at least one official source")
        a.source_refs = refs
    if a.status == "approved" and a.approved_hash != content_hash(a):
        a.status = "draft"                     # an edited answer must be approved again
    a.updated_by, a.updated_at = actor, utcnow()


def approve(a: ReviewedAnswer, actor: str) -> None:
    if not a.answer_he.strip() or not a.source_refs:
        raise ValueError("an answer needs a Hebrew text and an official source")
    a.status, a.approved_hash, a.approved_by, a.approved_at = "approved", content_hash(a), actor, utcnow()
    a.updated_by, a.updated_at = actor, utcnow()


PROMPT = ("Translate this answer of a municipal information service for new immigrants in Netanya from Hebrew into "
          "{lang}. Keep every fact, number, date, condition and office name exactly; do not add or drop anything; keep "
          "Israeli terms recognisable (arnona, sal klita, ulpan, kupat holim). Address the resident politely. "
          "Output only the translation.")


def translate(db: Session, a: ReviewedAnswer, langs: list[str], *, llm=None, actor: str = "system") -> dict:
    """Local-model drafts for the languages without a current translation (approved ones are kept)."""
    from .ai.local import get_llm
    from .rights import script_ok

    llm = llm or get_llm()
    done = {}
    for lang in langs:
        if lang not in NAMES:
            continue
        t = db.get(ReviewedTranslation, (a.id, lang))
        if t is not None and t.src_hash == _h(a.answer_he) and t.status == "approved":
            continue
        out = llm.chat([{"role": "system", "content": PROMPT.format(lang=NAMES[lang])},
                        {"role": "user", "content": a.answer_he}], max_tokens=700, temperature=0.0)
        out = (out or "").strip()
        if not out or not script_ok(lang, a.answer_he, out):
            done[lang] = "failed"
            continue
        if t is None:
            t = ReviewedTranslation(answer_id=a.id, lang=lang, text=out, src_hash=_h(a.answer_he))
            db.add(t)
        t.text, t.src_hash, t.status, t.engine = out, _h(a.answer_he), "machine", getattr(llm, "model", "local")
        t.updated_by, t.updated_at = actor, utcnow()
        done[lang] = "ok"
    db.flush()
    return done


def set_translation(db: Session, a: ReviewedAnswer, lang: str, text: str, approve_it: bool, actor: str) -> ReviewedTranslation:
    if lang not in NAMES:
        raise ValueError("unknown language")
    text = (text or "").strip()
    if not text:
        raise ValueError("empty translation")
    t = db.get(ReviewedTranslation, (a.id, lang))
    if t is None:
        t = ReviewedTranslation(answer_id=a.id, lang=lang, text=text, src_hash=_h(a.answer_he), engine="manual")
        db.add(t)
    elif t.text != text:
        t.engine = "manual"
    t.text, t.src_hash, t.status = text, _h(a.answer_he), ("approved" if approve_it else "machine")
    t.updated_by, t.updated_at = actor, utcnow()
    db.flush()
    return t


def answer_dict(db: Session, a: ReviewedAnswer) -> dict:
    trs = {t.lang: t for t in db.scalars(select(ReviewedTranslation).where(ReviewedTranslation.answer_id == a.id))}
    cur = _h(a.answer_he)
    return {
        "id": a.id, "question_he": a.question_he, "answer_he": a.answer_he, "procedure": a.procedure, "documents": a.documents,
        "agency": a.agency, "source_refs": a.source_refs, "question_ids": a.question_ids, "domain": a.domain,
        "status": a.status, "changed_since_approval": a.status == "approved" and a.approved_hash != content_hash(a),
        "approved_by": a.approved_by, "approved_at": a.approved_at.isoformat() if a.approved_at else None,
        "updated_by": a.updated_by, "origin": a.origin,
        "translations": {lang: {"text": t.text, "status": t.status if t.src_hash == cur else "outdated", "engine": t.engine}
                         for lang, t in trs.items()},
        "served_in": [lang for lang in LANGS if served_text(db, a, lang)],
    }
