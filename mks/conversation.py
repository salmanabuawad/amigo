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

# The written answer's length (owner 2026-12-08: "correct and not too long", "do not cut answers in the middle"):
# facts completed after the model's answer are added only while it stays within these, citations not counted, and
# only as whole sentences: a fact that does not fit is left out (the follow-up offer covers the rest), never cut.
ANSWER_MAX_CHARS = 450
ANSWER_MAX_SENTENCES = 4
STRUCTURED_MAX_CHARS = 450     # a record answer longer than this goes to the model (written in 2–4 sentences)
COMPLETION_MAX_CHARS = 250       # a completed fact longer than this is a table, not a sentence to read aloud
_CITE = re.compile(r"\s*\[\d+(?:\s*,\s*\d+)*\]")


def _fits(written: list[str], sentence: str) -> bool:
    body = [_CITE.sub("", s) for s in [*written, sentence]]
    return len(" ".join(body)) <= ANSWER_MAX_CHARS and len(body) <= ANSWER_MAX_SENTENCES
MAX_TURNS = 6
NO_GAP_CALLERS = {"test-interface"}   # the public testing page stores nothing it is asked
K = 5

_SMALLTALK = {
    "greeting": re.compile(r"^\s*(שלום|היי|הי|בוקר טוב|ערב טוב|אהלן|hi|hello|hey|good (morning|evening)|bonjour|salut|"
                           r"hola|buenos d[ií]as|ሰላም|ጤና ይስጥልኝ|привет|здравствуйте|добрый день)[\s!.,]*$", re.I),
    "thanks": re.compile(r"^\s*(תודה( רבה)?|תנקס|thanks?( you)?( very much)?|thx|merci( beaucoup)?|gracias|"
                         r"አመሰግናለሁ|спасибо( большое)?)"
                         # "Merci pour ces renseignements" was answered "no information" (the kiosk, 2026-12-09)
                         r"([\s,]+(על|for|pour|por|за)\s+(ה?מידע|ה?עזרה|ה?הסבר|ה?תשובה|the |your |this |all )?\s*"
                         r"(info\w*|help|answer|explanation|ces |les |vos |votre |cette |la |el |las |su |"
                         r"renseignements?|informations?|aide|r[ée]ponse|informaci[óo]n|ayuda|respuesta|информаци\w*|"
                         r"помощ\w*|ответ\w*)?\s*(renseignements?|informations?|r[ée]ponses?|informaci[óo]n|ayuda|respuesta)?)?"
                         r"[\s!.,]*$", re.I),
    # declining AMIGO's offer ("לבדוק אותן איתכם?" → "לא, תודה"): a short reply, never the words echoed back
    # (owner 2026-12-09, the "final" kiosk)
    "no_thanks": re.compile(r"^\s*(לא[,.]?\s*(תודה( רבה)?|צריך|עכשיו|זהו)?|זהו( תודה)?|no[,.]?\s*(thanks?( you)?|thank you|"
                            r"that'?s (all|it)|not now)?|non[,.]?\s*(merci|c'est tout)?|no[,.]?\s*(gracias|es todo)?|"
                            r"нет[,.]?\s*(спасибо|не надо)?|አይ[,.]?\s*(አመሰግናለሁ)?|አያስፈልግም)[\s!.,]*$", re.I),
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
    "no_thanks": {"he": "בסדר גמור. אם תרצו לשאול על זכות אחרת, אני כאן.",
                  "en": "All right. If you'd like to ask about another right, I'm here.",
                  "fr": "Très bien. Si vous voulez poser une question sur un autre droit, je suis là.",
                  "es": "De acuerdo. Si quiere preguntar por otro derecho, aquí estoy.",
                  "am": "እሺ። ስለ ሌላ መብት መጠየቅ ከፈለጉ እዚህ ነኝ።",
                  "ru": "Хорошо. Если захотите спросить о другом праве, я здесь."},
}


_NO_WRITE = {
    "en": "I could not phrase an answer right now. The official sources are listed below; the municipality's Klita "
          "department can help: 09-9678142.",
    "fr": "Je n'ai pas pu formuler de réponse pour le moment. Les sources officielles sont indiquées ci-dessous ; le "
          "département Klita de la mairie peut vous aider : 09-9678142.",
    "es": "No pude formular una respuesta en este momento. Las fuentes oficiales aparecen abajo; el departamento de "
          "integración de la municipalidad puede ayudarle: 09-9678142.",
    "ru": "Сейчас не удалось сформулировать ответ. Официальные источники указаны ниже; отдел абсорбции мэрии поможет: "
          "09-9678142.",
    "am": "አሁን መልስ ማዘጋጀት አልቻልኩም። ኦፊሴላዊ ምንጮቹ ከታች ተዘርዝረዋል፤ የማዘጋጃ ቤቱ የክሊታ ክፍል ሊረዳዎት ይችላል፦ 09-9678142።",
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


CACHE_FORMAT = "4"       # bump to drop every cached answer (answer format or pipeline changed)
CACHEABLE_INTENTS = {"overview", "ambiguous", "specific", "procedure", "municipal"}


def _cache_key(db: Session, question: str, language: str | None, locked: bool, collections: list[str]) -> str:
    """Question, requested language, collections, the knowledge base's version (documents) and the structured
    records' version: any knowledge change makes every earlier answer unreachable."""
    from .reviewed_answers import norm
    from .rights_records import version as records_version
    raw = "|".join([CACHE_FORMAT, norm(question), language or "", str(locked), ",".join(sorted(collections)),
                    kb_version(db), records_version()])
    return hashlib.sha256(raw.encode()).hexdigest()


def cacheable(done: dict) -> bool:
    """Only a complete, verified, general answer is replayed: never an incomplete or unverified one, one with an
    unresolved conflict, a personal-eligibility answer, one that asks the resident a question, or a follow-up."""
    return (done.get("type") == "done" and done.get("status") == "answered" and bool(done.get("answer"))
            and done.get("intent") in CACHEABLE_INTENTS and not done.get("followup") and not done.get("conflict")
            and not done.get("clarification") and not done.get("incomplete")
            and done.get("answer_path") in ("llm", "registry", "structured"))


def chat_events(db: Session, question: str, *, language: str | None, history: list[dict] | None,
                collections: list[str], caller: str, mode: str = "chat", language_locked: bool = False,
                use_cache: bool = True, session: str | None = None) -> Iterator[dict]:
    """The answer events, from the answer cache when the same first question was answered before (use_cache=False:
    always answered afresh, and the fresh answer replaces the cached one). Each question and its answer is written to
    the chat log (mks/chat_log.py)."""
    from . import chat_log
    t0 = perf_counter()
    for ev in _answer_events(db, question, language=language, history=history, collections=collections, caller=caller,
                             mode=mode, language_locked=language_locked, use_cache=use_cache):
        if ev.get("type") == "done":
            chat_log.record(question, ev, history=history, caller=caller, mode=mode, session=session,
                            ms=round((perf_counter() - t0) * 1000))
        yield ev


def _answer_events(db: Session, question: str, *, language: str | None, history: list[dict] | None,
                   collections: list[str], caller: str, mode: str = "chat", language_locked: bool = False,
                   use_cache: bool = True) -> Iterator[dict]:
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
        if ev.get("type") == "done":
            ev = {**ev, "response_status": response_status(ev)}
        events.append(ev)
        yield ev
    done = events[-1] if events else {}
    if key and cacheable(done):
        _answer_cache[key] = [e for e in events if e["type"] != "done"] + [
            {**done, "answer_path": "cache", "timings": {"total_ms": 0}}]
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
    """Events: {"type": "language"} → {"type": "sources", ...} → {"type": "delta", "text"} → {"type": "done", ...}.

    The pipeline: language → conversation context (follow-ups) → intent and rights domains → (general question: the
    15 domains from the registry) → structured rights records + retrieved passages → conflict and eligibility checks
    → the local model's answer, each sentence validated → clarifying question / further details offered."""
    timer = Timer()
    hist = _clean_history(history)
    # a follow-up that does not show its language ("3", "Llegué en mayo de 2024") continues in the conversation's
    from .language import detect
    if not language_locked and not language and hist and not detect(question):
        last_user = next((m["content"] for m in reversed(hist) if m["role"] == "user" and detect(m["content"])), "")
        language = detect(last_user) or None
    language = resolve_language(question, language, locked=language_locked)
    timer.mark("language_ms")
    yield {"type": "language", "language": language}
    # 0. an obvious emergency: the national emergency numbers at once, before anything else (mks/scope.py)
    from . import scope
    if scope.emergency(question):
        text = scope.reply(scope.EMERGENCY_REPLY, language)
        yield {"type": "delta", "text": text}
        yield {"type": "done", "status": "answered", "answer": text, "language": language, "answer_path": "emergency",
               "intent": "safety_critical", "timings": timer.done()}
        return
    for kind, pat in _SMALLTALK.items():
        if pat.match(question):
            text = _REPLY[kind].get(language, _REPLY[kind]["en"])
            yield {"type": "delta", "text": text}
            # "smalltalk": which one — the resident app ends the session after a thank-you
            yield {"type": "done", "status": "smalltalk", "answer": text, "language": language, "smalltalk": kind}
            return

    # the resident describes their situation without asking ("I arrived from France two months ago with my wife and
    # three children"): a personal checklist of the rights to check, most urgent first (mks/profile.py)
    from . import profile as PR
    prof = PR.build([m["content"] for m in hist if m["role"] == "user"] + [question])
    # … or a returning resident asks generally what they are entitled to: the returning residents' rights
    if PR.describes_situation(question, PR.build([question])) or (
            PR.build([question]).get("returning") and PR.general_question(question)):
        text = PR.checklist(prof, language)
        if text:
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "answered", "answer": text, "language": language, "answer_path": "discovery",
                   "intent": "rights_discovery", "profile": PR.describe(prof), "timings": timer.done()}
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

    from . import intent as I
    from . import llm
    from . import rights_records as RR
    t = timer
    # 1. conversation context: a follow-up ("and how long do I get it?") is rewritten by the model as a question that
    # stands on its own; a bare number after the overview picks that rights domain
    resolved = question
    from_list = PR.picked(question, hist)
    picked = None if from_list else I.picked_domain(question, hist)
    if from_list:
        resolved = from_list
    if picked:
        names = dict(RR.domain_labels(db, "he"))
        resolved = names.get(picked, question)
    elif hist and llm.available() and not from_list:
        resolved = llm.standalone(question, hist)
    t.mark("context_ms")
    # 2. intent and rights domains (deterministic: the registry's keywords and word patterns)
    it = I.Intent("specific", [picked], True) if picked else I.classify(db, resolved, hist)
    named_subject = bool(it.domains)            # the question itself names a rights subject (before records add one)
    t.mark("intent_ms")
    meta = {"intent": it.kind, "domains": it.domains, "followup": it.followup or bool(hist)}

    # 3. a general rights question: the 15 rights domains, from the registry (not a similarity search)
    if it.kind in ("overview", "ambiguous"):
        text = RR.overview(db, language, ambiguous=it.kind == "ambiguous")
        yield {"type": "sources", "verified": True, "language": language, "under_review": False, "query": resolved,
               "sources": [{"n": 1, "title": RR.OVERVIEW_TITLE.get(language, RR.OVERVIEW_TITLE["en"]),
                            "url": "https://www.gov.il/he/pages/new-olim-rights-guide", "kind": "info",
                            "authority": "\u05DE\u05E9\u05E8\u05D3 \u05D4\u05E2\u05DC\u05D9\u05D9\u05D4 \u05D5\u05D4\u05E7\u05DC\u05D9\u05D8\u05D4", "authority_level": 3, "effective_date": None,
                            "excerpt": "", "under_review": False, "source_id": None, "document_id": None,
                            "category": "overview"}]}
        yield {"type": "delta", "text": text}
        yield {"type": "done", "status": "answered", "answer": text, "language": language, "answer_path": "registry",
               **meta, "timings": t.done()}
        return

    # 4. retrieval: the structured records of the right, and the official passages that explain it
    query = search_question(resolved, [] if resolved != question or picked or it.own_subject else hist)
    if language != "he" and not re.search(r"[\u0590-\u05FF]", resolved):
        query = f"{query} {llm.to_hebrew(query)}".strip()      # the sources are Hebrew: search in Hebrew too
    from .retrieval import _NAMES_CITY
    recs = RR.find(query, it.domains, city_named=bool(_NAMES_CITY.search(f"{question} {resolved}")))
    prev_users = [m["content"] for m in hist if m["role"] == "user"]
    if not recs and prev_users:
        # a follow-up ("and how long can I use that benefit?", often in another language) that names no right keeps
        # the conversation's subject: searched again with the previous question
        prev = prev_users[-1]
        prev_q = search_question(prev, [])
        if not re.search(r"[\u0590-\u05FF]", prev_q):
            prev_q = f"{prev_q} {llm.to_hebrew(prev_q)}".strip()
        recs = RR.find(f"{prev_q} {query}", it.domains,
                       city_named=bool(_NAMES_CITY.search(f"{prev} {question} {resolved}")))
        if recs:
            meta["carried_subject"] = True
    # a general municipal service request that names no immigrant right (a streetlight, garbage, parking fines…):
    # AMIGO's purpose and the municipal hotline, briefly — not the nearest immigrant passage (mks/scope.py)
    if scope.municipal_service(question) and (not named_subject or (set(map(str, it.domains)) <= {"15"} and not recs)):
        text = scope.reply(scope.OUT_OF_SCOPE_REPLY, language)
        yield {"type": "delta", "text": text}
        yield {"type": "done", "status": "answered", "answer": text, "language": language, "answer_path": "out_of_scope",
               **{**meta, "intent": "out_of_scope"}, "timings": t.done()}
        return
    classified = it.kind                     # what the question itself said, before any record matched
    if recs:                                 # the record is more precise than the keywords about the domain
        it.domains = list(dict.fromkeys([str(recs[0].get("domain"))] + it.domains))
        if it.kind == "unknown" or (it.kind == "municipal" and not str(recs[0].get("geography", "")).endswith("netanya")):
            it.kind = "specific"
        meta.update(intent=it.kind, domains=it.domains)
    # 6. eligibility by aliyah date: when the resident said when they immigrated, only the variants for that date
    told_texts = [question] + [m["content"] for m in hist if m["role"] == "user"]
    aliyah = RR.aliyah_date(told_texts)
    if aliyah:
        meta["aliyah_date"] = f"{aliyah[0].isoformat()}..{aliyah[1].isoformat()}"
    # applicability: only the variants that can apply to this resident reach the answer — aliyah window, validity
    # (no expired scheme), property type (home / business); mks/applicability.py (external QA d10-08)
    from . import applicability as APP
    recs = [APP.filter_record(r, told_texts, aliyah) for r in recs]
    if recs and recs[0].get("_exclusion"):
        meta["exclusion"] = recs[0]["_exclusion"]
    recs = [RR.for_audience(r, told_texts) for r in recs]      # an oleh's question: no returning-resident rules
    # resident context (BUG-004/006): what they said about themselves decides a right's stated exclusions
    have = RR.circumstances(told_texts)
    if recs and have:
        # every matched right is checked; the one the stated circumstance excludes is the one asked about → first
        for i, r in enumerate(list(recs)):
            excl = RR.excluded_variants(r, have)
            if excl:
                # only the excluded rule reaches the answer: other groups' rules are not this resident's (external
                # QA d02-09: military-service eligibility added to a public-housing exclusion)
                recs[i] = {**r, "variants": [excl[0][0]], "_exclusion": excl[0][1]}
                meta["exclusion"] = excl[0][1]
                recs.insert(0, recs.pop(i))
                break
    if recs:
        applies = RR.applies_to_resident(recs[0], told_texts)
        if applies:
            # the rules that mention the resident's situation are the ones for them (a single mother: the
            # single-parent period, not the other groups')
            mine = [v for v in recs[0].get("variants") or []
                    if any(a in " ".join(str(v.get(f) or "") for f in ("group_he", "duration_he", "benefit_he")) for a in applies)]
            recs[0] = {**recs[0], "_applies": applies, **({"variants": mine} if mine else {})}
    # a right for a special group (disability, seniors, soldiers, single parents…) is not the answer to a general
    # question: the general right found with it comes first ("how do I apply for the arnona discount" is the olim
    # discount, not the single-parent one)
    if len(recs) > 1 and (g0 := RR.special_group(recs[0])) and not RR.mentions_group(told_texts, g0):
        general = next((i for i, r in enumerate(recs) if not RR.special_group(r)), None)
        if general:
            recs.insert(0, recs.pop(general))
    # a right for a special group (disability, seniors, soldiers…) is a second reference only when the question says so
    if len(recs) > 1:
        recs = [recs[0]] + [r for r in recs[1:] if not (g := RR.special_group(r)) or RR.mentions_group(told_texts, g)]
    from . import answer_builder as AB
    local = get_settings().local_jurisdiction
    # the search's relevance order stands (it already favours the city's own record when the city is named)
    # the stated aliyah date fits none of the first right's rules but another right found does (2026-12-08: "I made
    # aliyah in 2023, how much less income tax?" — the 2026–2030 exemption first, the credit points fit 2023)
    if recs and recs[0].get("_date_no_match"):
        fits = next((i for i, r in enumerate(recs) if not r.get("_date_no_match")), None)
        if fits:
            recs.insert(0, recs.pop(fits))
    if recs:
        # deterministic eligibility status of the right asked about (mks/eligibility.py): reported, never guessed
        from . import eligibility as EL
        meta["eligibility"] = {"right": recs[0]["id"], "status": EL.evaluate(recs[0], prof, told_texts)}
        if meta["eligibility"]["status"] == "APPLICATION_DEADLINE_PASSED":
            # the stated aliyah date is past the right's period: the direct answer is that, never the benefit
            from . import structured_answer as SA
            try:
                rname = SA._tr(recs[0].get("name_he") or "", language)
            except Exception:  # noqa: BLE001
                rname = recs[0].get("name_he") or ""
            text = EL.EXPIRED.get(language, EL.EXPIRED["en"]).format(name=rname) + " [1]"
            yield {"type": "sources", "verified": True, "sources": RR.sources([recs[0]]), "under_review": False,
                   "query": query, "language": language, "final": True}
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "answered", "answer": text, "language": language,
                   "answer_path": "eligibility_expired", **meta, "records": [recs[0]["id"]], "timings": t.done()}
            return
    if recs:
        primary = recs[0]
        if primary.get("_date_no_match"):          # the stated aliyah date falls in none of the right's rule windows
            text = AB.DATE_NO_MATCH.get(language, AB.DATE_NO_MATCH["en"])
            yield {"type": "sources", "verified": True, "sources": RR.sources([primary]), "under_review": False,
                   "query": query, "language": language}
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "partial", "answer": text, "language": language,
                   "answer_path": "date_no_match", **meta, "records": [primary["id"]], "timings": t.done()}
            return
        # a verified right asked about directly: the answer is the record's own verified facts for what the question
        # asks (amount, period, documents, how to apply, contact, eligibility), in the resident's language, with no
        # model call (mks/structured_answer.py; external QA d69d807 P1). Only when the question itself named a right
        # (not a record found for an unrelated question — QA oos-17/18), on a first question or a clear follow-up, and
        # not for a stated exclusion (the model explains it). Otherwise, or when a field or translation is missing,
        # the model writes the answer as before.
        # the search must be sure of the right: it covers enough of the question and clearly leads the next record
        # (measured on the 196 QA questions with an expected record: 99 of 155 right matches pass, 8 of 40 wrong ones;
        # below it the model sees both records and the passages)
        sure = primary.get("_cover", 0) >= SURE_COVER and primary.get("_lead", 0) >= SURE_LEAD
        # a question with several parts — several people ("me and my brother, a returning resident"), or several
        # rights ("how long for National Insurance, and for health insurance?") — each part composed from its own
        # verified record (mks/multipart.py); otherwise the paths below
        if not picked and _structured_answers_on(db) and classified in ("specific", "procedure", "personal", "municipal", "unknown"):
            from . import multipart as MP
            mp = None
            if primary.get("_cover", 0) >= SURE_COVER:
                mp = MP.answer_people(question, primary, query, language, it.domains)
            if mp is None:
                mp = MP.answer_rights(question, language, it.domains, told_texts, aliyah,
                                      lambda q: llm.to_hebrew(search_question(q, [])),
                                      city_named=bool(_NAMES_CITY.search(f"{question} {resolved}")))
            if mp:
                text, mrecs = mp
                t.mark("context_ms")
                yield {"type": "sources", "verified": True, "sources": RR.sources(mrecs), "under_review":
                       any(not c.get("resolved") for r in mrecs for c in r.get("conflicts") or []), "query": query,
                       "language": language, "final": True}
                yield {"type": "delta", "text": text}
                meta.update(records=[r["id"] for r in mrecs], conflict=False, clarification=False)
                yield {"type": "done", "status": "answered", "answer": text, "language": language,
                       "answer_path": "multipart", **meta, "timings": t.done()}
                return
        # a yes/no question, or one that checks a figure ("is it 90%?", "open on Fridays?"), is answered by the model:
        # its first word is the yes or no (QA 2026-12-08: record answers never said it)
        record_question = ((sure or meta.get("exclusion")) and classified in ("specific", "procedure", "personal", "municipal")
                           and not picked and _structured_answers_on(db))
        # answer validation for a record answer too: a question that names no rights subject is answered from this
        # record only if the record is about what it asks (QA 2026-12-08: free public transport → the welfare record)
        if (record_question and not named_subject and not meta.get("carried_subject") and _BENEFIT_Q.search(question)
                and llm.available() and not llm.covers(question, RR.text_for_grounding([primary]))):
            text = NOT_COVERED.get(language, NOT_COVERED["en"])
            meta["not_covered"] = [primary["id"]]
            yield {"type": "sources", "verified": True, "sources": [], "under_review": False, "query": query,
                   "language": language}
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "no_knowledge", "answer": text, "language": language,
                   "answer_path": "not_covered", "outcome": "missing_information", **meta, "timings": t.done()}
            return
        claim_check = bool(_YES_NO.search(question) and _CLAIM.search(question))
        if record_question and claim_check:
            recs = [primary]          # the model checks the claim about THIS right only (rent ≠ arnona)
        if record_question and not claim_check:
            from . import structured_answer as SA
            text = SA.compose(primary, f"{question} {resolved}", it.kind, language, told_texts,
                              search=f"{question} {resolved} {query}", aliyah=aliyah)
            # a record answer too long to be read aloud (all the tax months bands, both rent periods, every mortgage
            # group) is written by the model instead, within the answer's length (owner 2026-12-08: "English answers
            # are not good", "check tax discounts answers")
            # form-like sentences ("Period: …", "Group: fact; fact") are rewritten one at a time as plain sentences,
            # every number kept, else left as written; contact details and the resident's personal dates are never
            # rewritten (QA 2026-12-08: an address and a personal period lost their meaning when rewritten)
            # (only a record answer that will be used — one too long to read aloud goes to the model anyway, so
            # rewriting it first would be wasted model calls: measured 2–3 s per question)
            if (text and llm.labelled(text) and not meta.get("exclusion") and "contact" not in SA.aspects(question)
                    and language in llm.REPHRASE_LANGUAGES and len(_CITE.sub("", text)) <= STRUCTURED_MAX_CHARS):
                parts = re.split(r"(?<=\][.!?።])\s+(?=\S)", text)      # the record answer's own sentence ends
                out = []
                for part in parts:
                    plain = llm.rephrase(part, language) if llm.labelled(part) else None
                    out.append(plain or part)
                    meta["rephrased"] = meta.get("rephrased", 0) + bool(plain)
                text = " ".join(out)
            if text and len(_CITE.sub("", text)) > STRUCTURED_MAX_CHARS and not meta.get("exclusion"):
                meta["structured_too_long"] = len(text)
                text = None
                recs = [primary]          # the model writes THIS right's answer, not another record's (rent ≠ arnona)
            if text:
                t.mark("context_ms")
                ask = RR.clarification(recs, told_texts, language) if it.kind == "personal" else None
                # owner 2026-12-09: no closing "you can also ask me about the documents / whom to contact" (redundant)
                more = None if ask else PR.offer(prof, language, [primary["id"]], [m["content"] for m in hist])
                notice = AB.conflict_notice(primary, language)
                conflict = notice is not None
                yield {"type": "sources", "verified": True, "sources": RR.sources([primary]), "under_review":
                       any(not c.get("resolved") for c in primary.get("conflicts") or []), "query": query,
                       "language": language, "final": True}
                yield {"type": "delta", "text": text}
                answer = text
                for x in (notice, ask, more):
                    if x:
                        answer += "\n\n" + x
                        yield {"type": "delta", "text": "\n\n" + x}
                meta.update(records=[primary["id"]], conflict=conflict, clarification=bool(ask))
                yield {"type": "done", "status": "partial" if conflict else "answered", "answer": answer,
                       "language": language, "answer_path": "structured", **meta, "timings": t.done()}
                return
        # (the patch's "one record only" is not kept: the QA showed the second record often holds the answer, e.g. the
        # Klita department's phone; 5 regressions. Records for another group are already excluded by the search.)
    hits = retrieve(db, query, collections=collections, k=K, language=language, strict_freshness=True)
    t.mark("retrieval_ms")
    # a conflict among the leading passages is material: say nothing rather than quote a disputed text
    material_conflict = any(h.open_conflicts for h in hits[:2]) and not recs
    hits = [h for h in hits if not h.pending and not h.open_conflicts and (
        h.curated_record or h.source_type not in ("url", "website_section") or not _link_list(h.text, h.url or ""))]
    if material_conflict or (not hits and not recs):
        if caller not in NO_GAP_CALLERS:
            record_gap(db, query, language=language, best_score=hits[0].score if hits else None, reported_by=caller,
                       category="unresolved_source_conflict" if material_conflict else "no_approved_evidence")
            db.commit()
        yield {"type": "sources", "verified": False, "sources": [], "under_review": material_conflict,
               "query": query, "language": language}
        yield {"type": "done", "status": "no_knowledge", "answer": None, "language": language,
               "outcome": "missing_information", **meta, "timings": t.done()}
        return
    shown = hits[:3]
    # Netanya first (the owner's rule): when the best passage is the city's own, the answer and its sources use only
    # the city's passages, so another site's figures on the same subject cannot creep in
    if shown and shown[0].jurisdiction == local:
        shown = [h for h in shown if h.jurisdiction == local]
    if recs:
        # the records carry the facts; up to two passages add context (the patch's "no passages" lost facts that are only
        # in the knowledge base — the rights fair, the driving-license rule: 5 regressions in the QA) — only passages on
        # the same right's subject: one whose title belongs to another rights domain is left out (BUG-001: a customs
        # question answered from an arnona passage)
        from . import rights as R
        router = R.router_for(db)
        doms = {str(recs[0].get("domain"))} | {str(x) for x in it.domains}

        def same_topic(h) -> bool:
            """the passage belongs to a domain the question is about (the record's, or the question's own)"""
            routed = router.route(h.title or "").get("domains") or []
            return not routed or bool(doms & {str(x) for x in routed})
        shown = [h for h in shown if same_topic(h)][:2]
    # answer validation (owner 2026-12-08): a question that names no rights subject is answered only if the chosen
    # references are about what it asks — an unknown or made-up benefit gets an honest "no information", not the
    # nearest right's text (QA: "free public transport for olim?" was answered with the welfare services)
    if not named_subject and not meta.get("carried_subject") and _BENEFIT_Q.search(question) and llm.available():
        ref_text = "\n".join([RR.text_for_grounding(recs)] + [f"{h.title}\n{h.text[:700]}" for h in shown])
        if not llm.covers(f"{question} {resolved if resolved != question else ''}".strip(), ref_text):
            text = NOT_COVERED.get(language, NOT_COVERED["en"])
            meta["not_covered"] = [r["id"] for r in recs][:3]
            yield {"type": "sources", "verified": True, "sources": [], "under_review": False, "query": query,
                   "language": language}
            yield {"type": "delta", "text": text}
            yield {"type": "done", "status": "no_knowledge", "answer": text, "language": language,
                   "answer_path": "not_covered", "outcome": "missing_information", **meta, "timings": t.done()}
            return
    refs = RR.sources(recs) + [{**s, "n": s["n"] + len(recs)} for s in _sources(shown)]
    # a disputed core fact (amount, period, eligibility) makes the answer partial; a disputed phone number does not
    conflict = bool(recs) and AB.conflict_notice(recs[0], language) is not None
    yield {"type": "sources", "verified": True, "sources": refs, "under_review": any(r["under_review"] for r in refs),
           "query": query, "language": language}
    partial = conflict or any(getattr(h, "verification_status", None) == "partial" for h in shown)
    told = [question] + [m["content"] for m in hist if m["role"] == "user"]
    ask = RR.clarification(recs, told, language) if it.kind == "personal" and not meta.get("exclusion") else None
    more = None if ask else PR.offer(prof, language, [r["id"] for r in recs], [m["content"] for m in hist])
    notice = AB.conflict_notice(recs[0], language) if recs else None      # the uncertainty, said by the code
    extra = [x for x in (notice, ask, more) if x]
    meta.update(records=[r["id"] for r in recs], conflict=conflict, clarification=bool(ask))

    # 5. the local model writes the answer from the records and passages; every sentence is checked
    if llm.available():
        written = []
        timing: dict = {}
        gen: dict = {}
        try:
            sources_text = "\n".join([question, resolved, RR.text_for_grounding(recs)]
                                     + [f"{h.title}\n{h.text}" for h in shown])
            asked = resolved + (YES_NO_HINT if _YES_NO.search(question) and _CLAIM.search(question) else "")
            for sentence in llm.sentences(llm.stream(asked, language, shown, records=recs, intent=it.kind, info=gen),
                                          sources_text, language, timing=timing, info=gen):
                if (not written and recs and _REFUSAL.search(sentence) and not re.search(r"\[\d", sentence)
                        and recs[0].get("_cover", 0) >= SURE_COVER and recs[0].get("_lead", 0) >= SURE_LEAD):
                    # the model says it has no information although a verified record of the right was found: the
                    # record's own verified text answers instead (nothing has been sent or spoken yet)
                    from . import structured_answer as SA
                    det = SA.compose(recs[0], f"{question} {resolved}", it.kind, language, told_texts, search=query,
                                     aliyah=aliyah)
                    if det is None:
                        facts = [f for f, _ in RR.key_facts(recs[0], "specific", query)][:3]
                        got = SA.fact_sentences(facts, language) if facts else None
                        det = " ".join(got) if got else None
                    if det:
                        meta["refusal_replaced"] = True
                        written.append(det)
                        yield {"type": "delta", "text": det + " "}
                        break
                if _repeats(sentence, written):          # BUG-008: the same fact said twice
                    continue
                sentence = RR.transliterate(sentence, language)
                written.append(sentence)
                yield {"type": "delta", "text": sentence + " "}
        except Exception:  # noqa: BLE001 - the model failed mid-way: the quoted passages follow
            log.warning("answer writing failed; quoting the passages")
        t.add(timing)
        if gen.get("truncated"):
            meta["truncated_fragment_dropped"] = True       # the answer ends on its last complete sentence
        if not written:                       # nothing usable (all sentences rejected, or refused): one more try
            try:
                for sentence in llm.sentences(llm.stream(resolved, language, shown, records=recs, intent=it.kind),
                                              sources_text, language):
                    written.append(sentence)
                    yield {"type": "delta", "text": sentence + " "}
            except Exception:  # noqa: BLE001
                log.warning("answer writing failed twice")
        # completeness: the key facts of the right's record must be in the answer; a short second call adds the missing
        # only an answer that used the record (cites it) is completed or offered more; a "no information" answer is not
        # (2026-12-08: cites THIS record — an answer about the fair [2] got the top record's medical-course facts [1])
        cited_ns = {int(n) for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", " ".join(written))
                    for n in re.findall(r"\d+", grp)}
        rec_ns = {r["n"] for r in refs if recs and r.get("record_id") == recs[0]["id"]}
        used_record = bool(recs) and bool(cited_ns) and (bool(cited_ns & rec_ns) or not rec_ns)
        # an answer that starts by saying the references do not cover the question is not completed with the record's
        # figures (2026-12-08: "no information for returning residents" was followed by the olim's 90% lines)
        used_record = used_record and not (written and _REFUSAL.search(written[0]))
        if not used_record:
            extra = [x for x in extra if x is not more]
        if written and recs and used_record:
            c0 = perf_counter()
            missing = RR.missing_facts(RR.key_facts(recs[0], it.kind, f"{question} {resolved} {query}"),
                                       " ".join(written), f"{question} {resolved} {query}")
            if it.kind in ("procedure", "personal") and RR.documents_missing(recs[0], " ".join(written)):
                missing.append("המסמכים הנדרשים: " + "; ".join(recs[0]["documents_he"]))
            if missing:
                from . import structured_answer as SA
                # the missing facts in the record's own verified words (no second model call); the model completes
                # only when a fact has no verified translation
                # the right's own benefit and period first, then conditions; each fact in its verified translation
                # when there is one, the model only for the rest
                core0 = {str(v.get(f)) for v in recs[0].get("variants") or [] for f in ("benefit_he", "duration_he") if v.get(f)}
                is_core = lambda m: any(m == c or m.endswith(": " + c) for c in core0)   # noqa: E731
                todo = sorted(missing, key=lambda m: not is_core(m))[:4]
                # when the answer already states a rule's benefit (of this record or of another one it cites), only
                # that rule's own missing facts are completed: never other groups' rules appended after the answer
                # (owner 2026-12-08: the olim answer got the income-test table's 90% and "all residents" lines)
                said = " ".join(written)
                covered = [v for r in recs for v in RR.covered_variants(r, said)]
                if covered:
                    todo = [m for m in todo if m.startswith("המסמכים הנדרשים: ")
                            or any(RR.variant_of(recs[0], m) is v for v in covered)]
                same = bool(refs) and refs[0].get("record_id") == recs[0]["id"]
                # each fact as whole sentences, added only within the answer's length (_fits); a fact left out for
                # length is not a missing fact (the follow-up offer covers it) — 2026-12-08
                groups: list[tuple[list[str], list[str]]] = []      # (facts, their sentences)
                rest = []
                for m in todo:
                    one = SA.fact_sentences([m], language) if same else None
                    (groups.append(([m], one)) if one is not None else rest.append(m))
                if rest:
                    groups.append((rest, llm.complete(" ".join(written), rest, language, sources_text)))
                skipped: set[str] = set()
                for facts, sentences in groups:
                    for sentence in sentences:
                        asked = it.kind == "procedure" and facts[0].startswith("המסמכים הנדרשים: ")  # what was asked
                        if not asked and (len(_CITE.sub("", sentence)) > COMPLETION_MAX_CHARS
                                          or not _fits(written, sentence)):
                            skipped.update(facts)
                            meta["completion_skipped_long"] = meta.get("completion_skipped_long", 0) + 1
                            continue
                        written.append(sentence)
                        yield {"type": "delta", "text": sentence + " "}
                remaining = RR.missing_facts(RR.key_facts(recs[0], it.kind, f"{question} {resolved} {query}"),
                                             " ".join(written), f"{question} {resolved} {query}")
                meta["completed_facts"] = max(0, len(missing) - len(remaining))
                # partial only when the right's own benefit or period is still missing; an eligibility clause or
                # another office's phone left out does not make the answer partial (the resident got the answer)
                core = {str(v.get(f)) for v in recs[0].get("variants") or [] for f in ("benefit_he", "duration_he") if v.get(f)}
                core_left = [m for m in remaining if any(m == c or m.endswith(": " + c) for c in core)
                             and m not in skipped
                             # an answer stating one rule's benefit is not partial for the other groups' rules
                             and (not covered or any(RR.variant_of(recs[0], m) is v for v in covered))]
                meta["incomplete"] = bool(core_left)        # recorded, and never cached
                meta["facts_left"] = len(remaining)
                partial = partial or bool(core_left)
            t.add({"completion_ms": round((perf_counter() - c0) * 1000)})
        if written and recs and used_record:
            # a cap that limits the stated benefit is always said as a condition (external QA d10-08, boundary tests)
            caps_left = RR.unstated_caps(recs[0], " ".join(written))
            if caps_left:
                from . import structured_answer as SA
                det = SA.fact_sentences(caps_left[:2], language)
                for sentence in det if det is not None else llm.complete(" ".join(written), caps_left[:2], language, sources_text):
                    written.append(sentence)
                    yield {"type": "delta", "text": sentence + " "}
        if written:
            answer = " ".join(written)
            # BUG-009: the sources the answer actually cites (records first, then passages)
            cited = {int(n) for grp in re.findall(r"\[(\d+(?:\s*,\s*\d+)*)\]", answer) for n in re.findall(r"\d+", grp)}
            if cited:
                yield {"type": "sources", "verified": True, "sources": [r for r in refs if r["n"] in cited],
                       "under_review": any(r["under_review"] for r in refs if r["n"] in cited), "query": query,
                       "language": language, "final": True}
            for x in extra:
                answer += "\n\n" + x
                yield {"type": "delta", "text": "\n\n" + x}
            if partial and not conflict:
                answer += "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])
                yield {"type": "delta", "text": "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])}
            yield {"type": "done", "status": "partial" if partial else "answered", "answer": answer,
                   "language": language, "answer_path": "llm", **meta, "timings": t.done()}
            return
    if recs and language != "he":           # never raw Hebrew record text for a resident of another language
        answer = _NO_WRITE.get(language, _NO_WRITE["en"])
    else:
        answer = RR.fallback_text(recs) if recs else extract_answer(shown)
    if partial:
        answer += "\n\n" + _PARTIAL_NOTICE.get(language, _PARTIAL_NOTICE["en"])
    yield {"type": "delta", "text": answer}
    yield {"type": "done", "status": "partial" if partial else "answered", "answer": answer, "language": language,
           "answer_path": "quoted", **meta, "timings": t.done()}


SURE_COVER, SURE_LEAD = 0.4, 1.3


def _structured_answers_on(db) -> bool:
    try:
        from . import appsettings
        return bool(appsettings.get("answers", db).get("structured_deterministic", True))
    except Exception:  # noqa: BLE001 - the default: on
        return True


def _repeats(sentence: str, earlier: list[str]) -> bool:
    """The same fact again: the same numbers and mostly the same words as an earlier sentence."""
    def words(t):
        return set(re.findall(r"[^\W\d_]{3,}", re.sub(r"\[[\d,\s]+\]", "", t.lower())))
    def nums(t):
        return set(re.findall(r"\d[\d,.:/-]*\d|\d", re.sub(r"\[[\d,\s]+\]", "", t)))
    w, n = words(sentence), nums(sentence)
    for e in earlier:
        we = words(e)
        if n and n == nums(e) and w and len(w & we) / len(w | we) >= 0.5:
            return True
        if w and len(w & we) / len(w | we) >= 0.6:
            return True
    return False


class Timer:
    """Milliseconds per pipeline stage (language, context, intent, retrieval, model, validation, total)."""

    def __init__(self):
        self.t0 = self.last = perf_counter()
        self.ms: dict = {}

    def mark(self, name: str) -> None:
        now = perf_counter()
        self.ms[name] = round((now - self.last) * 1000, 1)
        self.last = now

    def add(self, d: dict) -> None:
        self.ms.update(d)
        self.last = perf_counter()

    def done(self) -> dict:
        return {**self.ms, "total_ms": round((perf_counter() - self.t0) * 1000, 1)}


# "I have no information about that" (in the answer languages)
YES_NO_HINT = ("\n(This is a yes/no question or it checks a figure: the answer's first word is \"Yes\" or \"No\" in the "
               "answer's language, then the correct facts — e.g. \"No — in Netanya it is 81%; up to 90% is only the "
               "national ceiling\".)")
# a yes/no question that checks a figure, a claim or a day ("is it 90%?", "12 months?", "I heard…", "open on Friday?")
_CLAIM = re.compile(r"\d|%|\b(right|true|correct|heard|friday|saturday|sunday|weekend)\b|נכון|שמעתי|שישי|שבת|"
                    r"vrai|entendu|vendredi|samedi|verdad|o[ií]do|viernes|s[aá]bado|правда|верно|слышал|пятниц|суббот|"
                    r"እውነት|ሰማሁ|ዓርብ|ቅዳሜ", re.I)
# a question that asks whether a benefit exists ("free…", "a grant…", "a discount…", "am I entitled…"): the kind of
# question a made-up benefit comes in, checked by answer validation when it names no known rights subject
_BENEFIT_Q = re.compile(r"\b(free|grant|discount|subsid\w*|benefit|entitled|allowance|voucher|exempt\w*|reimburs\w*)\b|"
                        r"(?<![א-ת])(חינם|בחינם|מענק|הנחה|הנחות|הטבה|הטבות|זכאי|זכאית|מגיע|מגיעה|סבסוד|פטור|החזר|שובר)(?![א-ת])|"
                        r"\b(gratuit\w*|subvention|réduction|aide financière|droit à|exonér\w*|gratis|gratuit[oa]s?|"
                        r"subsidio|descuento|beneficio|derecho a|exenci[oó]n)\b|"
                        r"бесплатн\w*|грант|скидк\w*|льгот\w*|пособи\w*|полага\w*|субсиди\w*|"
                        r"ነጻ|ቅናሽ|ድጎማ|ጥቅማጥቅም", re.I)
NOT_COVERED = {
    "he": "אין לי מידע רשמי על כך. לבירור זכויות עולים אפשר לפנות לאגף הקליטה בעיריית נתניה, טלפון 09-9678142.",
    "en": "I don't have official information about that. For questions about immigrants' rights you can contact "
          "Netanya municipality's Klita department, phone 09-9678142.",
    "fr": "Je n'ai pas d'information officielle à ce sujet. Pour vos droits d'immigrant, contactez le département "
          "Klita de la mairie de Netanya, téléphone 09-9678142.",
    "es": "No tengo información oficial sobre eso. Para consultas sobre derechos de inmigrantes puede contactar al "
          "departamento Klita de la municipalidad de Netanya, teléfono 09-9678142.",
    "ru": "У меня нет официальной информации об этом. По вопросам прав репатриантов обращайтесь в отдел абсорбции "
          "муниципалитета Нетании, телефон 09-9678142.",
    "am": "ስለዚህ ኦፊሴላዊ መረጃ የለኝም። ስለ ስደተኞች መብቶች ለመጠየቅ የናታንያ ማዘጋጃ ቤት የክሊታ ክፍልን በስልክ 09-9678142 ማግኘት ይችላሉ።",
}
_YES_NO = re.compile(
    r"^\s*(is|are|do|does|did|can|could|will|would|should|may|am)\b|\b(is (that|it|this) (right|true|correct))\b|"
    r"(?<![א-ת])האם(?![א-ת])|נכון ש|זה נכון|"
    r"^\s*(est-ce|est-il|peut-on|puis-je|ai-je|y a-t-il)\b|c'est vrai|"
    r"^\s*¿?\s*(es|está|puedo|tengo|hay|son)\b|es verdad|"
    r"\bли\b|это правда|верно ли|"
    r"ነው\?|ነውን|ይቻላል\?", re.I)


_REFUSAL = re.compile(r"אין (לי|בידי) מידע|לא מצאתי|אין מידע|(אינם|אינו|אינה|לא) (מכיל|מכילים|מכילה|כולל|כוללים|מזכיר|מזכירים|מציין|מציינים|מכסה|מכסים|מתייחס|מתייחסים)|no information|not (contain|provide|mention|include|specify)|"
                      r"(don't|do not) have (any )?information|n'(ai|a) pas d'information|ne (contient|fournit|mentionne|précise) pas|"
                      r"aucune information|no (tengo|contiene|proporciona|menciona|especifica|incluye)|no hay información|"
                      r"не содерж|нет информации|не указ|не уточня|не предоставля|መረጃ የለ|አልተገለጸም|አይገልጽም|አልተጠቀሰም", re.I)


def response_status(done: dict) -> str:
    """One status per answer (external QA): answered · partially_answered · clarification_required ·
    insufficient_knowledge · out_of_scope · error. A clarifying question or a partial answer is never "answered"."""
    st, intent = done.get("status"), done.get("intent")
    if st == "error":
        return "error"
    if intent == "ambiguous" or done.get("answer_path") == "date_no_match":
        return "clarification_required" if intent == "ambiguous" else "partially_answered"
    if st == "no_knowledge":
        return "out_of_scope" if (intent in (None, "unknown") and not done.get("domains")) else "insufficient_knowledge"
    if st == "partial" or done.get("incomplete") or done.get("conflict"):
        return "partially_answered"
    if done.get("clarification"):
        return "partially_answered"      # the general rule is given; the resident's own answer needs a detail
    return "answered"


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
                       answer_path=ev.get("answer_path", "standard"),
                       **{k: ev.get(k) for k in ("intent", "domains", "followup", "records", "conflict",
                                                 "clarification", "timings", "response_status") if k in ev})
    return out
