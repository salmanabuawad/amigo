"""Resident conversations: small talk, staff-approved answers, and answers written by the local language model from
the official passages retrieval found (each sentence checked against them); the passages are quoted when the model is
unavailable.

The conversation history lives in the resident's browser and is sent with each question (nothing identifying is
stored on the server). Every factual answer is the approved official text itself, quoted with its source: nothing is
generated, rewritten or translated.
"""
from __future__ import annotations

import hashlib
import logging
import re
from collections import OrderedDict
from collections.abc import Iterator
from time import perf_counter

from sqlalchemy import text as sql
from sqlalchemy.orm import Session

from .language import resolve_language
from .config import get_settings
from .retrieval import _link_list, extract_answer, record_gap, retrieve

log = logging.getLogger("mks.conversation")
MAX_TURNS = 6
NO_GAP_CALLERS = {"test-interface"}   # the public testing page stores nothing it is asked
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


_PARTIAL_NOTICE = {
    "he": "המידע חלקי; עדיין לא ניתן לקבוע זכאות סופית.",
    "en": "This information is incomplete; final eligibility has not been established.",
    "fr": "Ces informations sont partielles ; votre éligibilité reste à confirmer.",
    "es": "La información es parcial; aún no se ha confirmado su elegibilidad.",
    "ru": "Информация неполная; окончательное право на льготу не подтверждено.",
    "am": "መረጃው ሙሉ አይደለም፤ ብቁነትዎ ገና አልተረጋገጠም።",
}

# ------------------------------------------------------------------ answer cache
# A first question already answered from the same knowledge base is replayed at once. The key includes the knowledge
# base's version (its active documents), so any change to the knowledge clears it.
_answer_cache: "OrderedDict[str, list[dict]]" = OrderedDict()
_kb_version: tuple[float, str] = (0.0, "")
CACHE_MAX = 3000


def kb_version(db: Session) -> str:
    global _kb_version
    now = perf_counter()
    if now - _kb_version[0] > 30:
        row = db.execute(sql("select count(*), coalesce(max(updated_at)::text, '') from documents where status = 'active'")).one()
        _kb_version = (now, f"{row[0]}|{row[1]}")
    return _kb_version[1]


def _cache_key(db: Session, question: str, language: str | None, locked: bool, collections: list[str]) -> str:
    from .reviewed_answers import norm
    raw = "|".join([norm(question), language or "", str(locked), ",".join(sorted(collections)), kb_version(db)])
    return hashlib.sha256(raw.encode()).hexdigest()


def chat_events(db: Session, question: str, *, language: str | None, history: list[dict] | None,
                collections: list[str], caller: str, mode: str = "chat", language_locked: bool = False,
                use_cache: bool = True) -> Iterator[dict]:
    """The answer events, from the answer cache when the same first question was answered before (use_cache=False:
    always answered afresh, and the fresh answer replaces the cached one)."""
    key = None
    if not history and get_settings().answer_cache:
        try:
            key = _cache_key(db, question, language, language_locked, collections)
        except Exception:  # noqa: BLE001 - no cache, the regular path
            db.rollback()
    if key and use_cache and key in _answer_cache:
        _answer_cache.move_to_end(key)
        yield from (dict(e) for e in _answer_cache[key])
        return
    events = []
    for ev in _chat_events(db, question, language=language, history=history, collections=collections, caller=caller,
                           mode=mode, language_locked=language_locked):
        events.append(ev)
        yield ev
    done = events[-1] if events else {}
    if key and done.get("type") == "done" and done.get("status") in ("answered", "partial") and done.get("answer"):
        _answer_cache[key] = [e for e in events if e["type"] != "done"] + [{**done, "answer_path": "cache"}]
        while len(_answer_cache) > CACHE_MAX:
            _answer_cache.popitem(last=False)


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
    """A short follow-up ('and for kids?') is searched together with the resident's previous question; a question in
    another language also gets the Hebrew terms of the olim glossary (mks/glossary.py), since the sources are Hebrew."""
    from .glossary import hebrew_terms
    users = [m["content"] for m in history if m["role"] == "user"]
    q = f"{users[-1]} {question}" if users and len(question) < 60 else question
    return f"{q} {hebrew_terms(q)}".strip()


def _chat_events(db: Session, question: str, *, language: str | None, history: list[dict] | None,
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

    from . import llm
    # a follow-up ("and how long do I get it?") is rewritten by the model as a question that stands on its own, for the
    # search and for the answer; without the model it is searched together with the earlier question
    resolved = question
    if hist and llm.available():
        resolved = llm.standalone(question, hist)
        query = search_question(resolved, [])
    else:
        query = search_question(question, hist)
    if language != "he" and not re.search(r"[\u0590-\u05FF]", resolved):
        query = f"{query} {llm.to_hebrew(query)}".strip()      # the sources are Hebrew: search in Hebrew too
    hits = retrieve(db, query, collections=collections, k=K, language=language, strict_freshness=True)
    # a conflict among the leading passages is material: say nothing rather than quote a disputed text
    material_conflict = any(h.open_conflicts for h in hits[:2])
    hits = [h for h in hits if not h.pending and not h.open_conflicts and (
        h.curated_record or h.source_type not in ("url", "website_section") or not _link_list(h.text, h.url or ""))]
    if material_conflict or not hits:
        if caller not in NO_GAP_CALLERS:
            record_gap(db, query, language=language, best_score=hits[0].score if hits else None, reported_by=caller,
                       category="unresolved_source_conflict" if material_conflict else "no_approved_evidence")
            db.commit()
        yield {"type": "sources", "verified": False, "sources": [], "under_review": material_conflict,
               "query": query, "language": language}
        yield {"type": "done", "status": "no_knowledge", "answer": None, "language": language,
               "outcome": "missing_information"}
        return
    shown = hits[:3]
    # Netanya first (the owner's rule): when the best passage is the city's own, the answer and its sources use only
    # the city's passages, so another site's figures on the same subject cannot creep in
    local = get_settings().local_jurisdiction
    if shown[0].jurisdiction == local:
        shown = [h for h in shown if h.jurisdiction == local]
    refs = _sources(shown)
    yield {"type": "sources", "verified": True, "sources": refs, "under_review": any(r["under_review"] for r in refs),
           "query": query, "language": language}
    partial = any(getattr(h, "verification_status", None) == "partial" for h in shown)
    # the local model writes the answer from these passages (each sentence checked); without it, they are quoted
    if llm.available():
        written = []
        try:
            sources_text = question + "\n" + resolved + "\n" + "\n".join(f"{h.title}\n{h.text}" for h in shown)
            for sentence in llm.sentences(llm.stream(resolved, language, shown), sources_text, language):
                written.append(sentence)
                yield {"type": "delta", "text": sentence + " "}
        except Exception:  # noqa: BLE001 - the model failed mid-way: the quoted passages follow
            log.warning("answer writing failed; quoting the passages")
        if written:
            answer = " ".join(written)
            if partial:
                answer += "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])
                yield {"type": "delta", "text": "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])}
            yield {"type": "done", "status": "partial" if partial else "answered", "answer": answer,
                   "language": language, "answer_path": "llm"}
            return
    answer = extract_answer(shown)
    if partial:
        answer += "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])
    yield {"type": "delta", "text": answer}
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
