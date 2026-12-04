"""Resident conversations: small talk, staff-approved answers and quoted official passages. No AI.

The conversation history lives in the resident's browser and is sent with each question (nothing identifying is
stored on the server). Every factual answer is the approved official text itself, quoted with its source: nothing is
generated, rewritten or translated.
"""
from __future__ import annotations

import logging
import re
from collections.abc import Iterator

from sqlalchemy.orm import Session

from .language import resolve_language
from .config import get_settings
from .retrieval import _link_list, extract_answer, record_gap, retrieve

log = logging.getLogger("mks.conversation")
MAX_TURNS = 6
K = 5

_SMALLTALK = {
    "greeting": re.compile(r"^\s*(שלום|היי|הי|בוקר טוב|ערב טוב|אהלן|hi|hello|hey|good (morning|evening)|bonjour|salut|"
                           r"hola|buenos d[ií]as|ሰላም|ጤና ይስጥልኝ|привет|здравствуйте|добрый день)[\s!.,]*$", re.I),
    "thanks": re.compile(r"^\s*(תודה( רבה)?|תנקס|thanks?( you)?( very much)?|thx|merci( beaucoup)?|gracias|"
                         r"አመሰግናለሁ|спасибо( большое)?)[\s!.,]*$", re.I),
}
_REPLY = {
    "greeting": {"he": "שלום! אני אמיגו נתניה, העוזרת של עיריית נתניה. על מה תרצו לשאול?",
                 "en": "Hi! I'm Amigo Netanya, Netanya municipality's assistant. What would you like to know?",
                 "fr": "Bonjour ! Je suis Amigo Netanya, l'assistante de la mairie de Netanya. Que voulez-vous savoir ?",
                 "es": "¡Hola! Soy Amigo Netanya, la asistente de la municipalidad de Netanya. ¿Qué te gustaría saber?",
                 "am": "ሰላም! እኔ አሚጎ ናታንያ ነኝ፣ የናታንያ ማዘጋጃ ቤት ረዳት። ምን ማወቅ ይፈልጋሉ?",
                 "ru": "Здравствуйте! Я Амиго Нетания, помощница мэрии Нетании. Что вы хотите узнать?"},
    "thanks": {"he": "בשמחה! אם יש עוד שאלה, אני כאן.", "en": "You're welcome! I'm here if you have another question.",
               "fr": "Avec plaisir ! Je suis là si vous avez une autre question.",
               "es": "¡Con gusto! Aquí estoy si tienes otra pregunta.",
               "am": "ምንም አይደለም! ሌላ ጥያቄ ካለዎት እዚህ ነኝ።",
               "ru": "Пожалуйста! Если будут ещё вопросы, я здесь."},
}


def _sources(hits) -> list[dict]:
    out = []
    for i, h in enumerate(hits):
        out.append({"n": i + 1, "title": h.title, "url": h.url, "authority": h.authority,
                    "authority_level": h.authority_level, "effective_date": h.effective_date,
                    "excerpt": h.text[:400], "under_review": bool(h.open_conflicts) or getattr(h, "verification_status", None) == "partial",
                    # additive (the resident app's knowledge graph maps a source to its organization and service)
                    "source_id": h.source_id, "document_id": h.document_id, "category": getattr(h, "category", None)})
    return out


def _clean_history(history: list[dict] | None) -> list[dict]:
    out = []
    for m in (history or [])[-MAX_TURNS * 2:]:
        role = m.get("role")
        content = str(m.get("content") or "").strip()
        if role in ("user", "assistant") and content:
            out.append({"role": role, "content": content[:800]})
    return out


def search_question(question: str, history: list[dict]) -> str:
    """A short follow-up ('and for kids?') is searched together with the resident's previous question."""
    users = [m["content"] for m in history if m["role"] == "user"]
    return f"{users[-1]} {question}" if users and len(question) < 60 else question


def chat_events(db: Session, question: str, *, language: str | None, history: list[dict] | None,
                collections: list[str], caller: str, mode: str = "chat", language_locked: bool = False) -> Iterator[dict]:
    """Events: {"type": "language"} → {"type": "sources", ...} → {"type": "delta", "text"} → {"type": "done", ...}."""
    language = resolve_language(question, language, locked=language_locked)
    hist = _clean_history(history)
    yield {"type": "language", "language": language}
    for kind, pat in _SMALLTALK.items():
        if pat.match(question):
            text = _REPLY[kind].get(language, _REPLY[kind]["en"])
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "smalltalk", "answer": text, "language": language}
            return

    # Reviewed answers: written and approved by staff, returned exactly as approved
    from . import reviewed_answers
    try:
        hit = reviewed_answers.match(db, question, language, history)
    except Exception:
        log.exception("reviewed answers unavailable; falling back to search")
        db.rollback()
        hit = None
    if hit:
        ra, text, how = hit
        log.info("resident reviewed answer %s (%s) lang=%s", ra.id, how, language)
        yield from reviewed_answers.events(db, ra, text, question, language)
        return

    # Direct FAQs: fresh, approved, exact first-turn matches only
    from . import smart_faq
    try:
        entry = smart_faq.match(question, language, history=history, collections=collections,
                                approvals=smart_faq.read_approvals(get_settings().smart_faq_approvals))
        source = smart_faq.approved_source(db, entry) if entry else None
    except Exception:
        log.exception("FAQ gate unavailable; falling back to search")
        db.rollback()
        source = None
    if source:
        yield from smart_faq.events(entry, source, question)
        return

    query = search_question(question, hist)
    hits = retrieve(db, query, collections=collections, k=K, language=language, strict_freshness=True)
    # a conflict among the leading passages is material: say nothing rather than quote a disputed text
    material_conflict = any(h.open_conflicts for h in hits[:2])
    hits = [h for h in hits if not h.pending and not h.open_conflicts and (h.curated_record or not _link_list(h.text, h.url or ""))]
    if material_conflict or not hits:
        record_gap(db, query, language=language, best_score=hits[0].score if hits else None, reported_by=caller,
                   category="unresolved_source_conflict" if material_conflict else "no_approved_evidence")
        db.commit()
        yield {"type": "sources", "verified": False, "sources": [], "under_review": material_conflict,
               "query": query, "language": language}
        yield {"type": "done", "status": "no_knowledge", "answer": None, "language": language,
               "outcome": "missing_information"}
        return
    shown = hits[:3]
    refs = _sources(shown)
    yield {"type": "sources", "verified": True, "sources": refs, "under_review": any(r["under_review"] for r in refs),
           "query": query, "language": language}
    answer = extract_answer(shown)
    yield {"type": "delta", "text": answer}
    partial = any(getattr(h, "verification_status", None) == "partial" for h in shown)
    yield {"type": "done", "status": "partial" if partial else "answered", "answer": answer, "language": language,
           "answer_path": "quoted"}


def chat_once(db: Session, question: str, **kw) -> dict:
    """Non-streaming form of chat_events (API clients, tests)."""
    out: dict = {"sources": [], "under_review": False}
    for ev in chat_events(db, question, **kw):
        if ev["type"] == "sources":
            if ev.get("verified"):
                out.update(sources=ev["sources"], under_review=ev["under_review"])
        elif ev["type"] == "done":
            out.update(status=ev["status"], answer=ev["answer"], language=ev["language"],
                       followups=ev.get("followups", []), outcome=ev.get("outcome", "answered"),
                       answer_path=ev.get("answer_path", "standard"))
    return out
