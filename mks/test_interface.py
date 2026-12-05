"""The public text testing interface (/test and /api/test/chat): the residents' chat without its voice and
presentation layers, for QA tools, external AI assistants and people testing Amigo.

It calls exactly the production conversation (mks.conversation.chat_events, the same call the resident app's chat
makes): the same retrieval, knowledge base, local model, prompts, language detection and answer checks. Only the
following are its own:

  * sessions: the history of a test conversation is kept here, in memory, for 30 minutes (the resident app keeps it in
    the browser instead); session ids are issued by the server, so a session cannot be guessed or chosen;
  * limits: question length, questions per address, concurrent questions and a time limit per question;
  * nothing is stored: questions are not recorded as knowledge gaps and are not logged.

Administrators switch it off in the portal (Test lab → Public testing page; setting "test_interface").
"""
from __future__ import annotations

import re
import secrets
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout

from .language import SUPPORTED, detect

CALLER = "test-interface"            # conversation.py does not record this caller's questions as knowledge gaps
MAX_QUESTION = 500
SESSION_TTL = 30 * 60
MAX_SESSIONS = 2000
MAX_TURNS = 12                       # messages kept per session (the conversation itself uses the last 12)
TIMEOUT_S = 120
CONCURRENT = 2                       # one GPU: more would only queue inside the model server
QUEUE_WAIT_S = 20
PER_IP = 60                          # questions per address per 5 minutes (nginx: 30 a minute on top)

_SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{16,32}$")
_sessions: "OrderedDict[str, dict]" = OrderedDict()
_lock = threading.Lock()
_slots = threading.BoundedSemaphore(CONCURRENT)
_pool = ThreadPoolExecutor(max_workers=CONCURRENT + 2, thread_name_prefix="test-chat")
_hits: dict[str, list[float]] = {}


class Busy(Exception):
    """Too many questions at once, or from one address."""


def enabled() -> bool:
    from . import appsettings
    return bool(appsettings.get("test_interface").get("enabled", True))


def truthy(v) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "on")


def clean_question(q: str | None) -> str:
    q = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", q or "")
    return re.sub(r"\s+", " ", q).strip()


def norm_language(lang: str | None) -> str | None:
    """'auto' (or nothing) → automatic detection; a supported code → that language, chosen by the tester."""
    lang = (lang or "auto").strip().lower()
    return lang if lang in SUPPORTED else None


# ------------------------------------------------------------------------------------------------ sessions
def _expire(now: float) -> None:
    for sid in [s for s, v in _sessions.items() if now - v["last"] > SESSION_TTL]:
        _sessions.pop(sid, None)
    while len(_sessions) > MAX_SESSIONS:
        _sessions.popitem(last=False)


def session(sid: str | None) -> tuple[str, list[dict], bool]:
    """(session id, its history, whether the given id was unknown or expired). An unknown id starts a new session
    under a new id: ids are never chosen by the caller."""
    now = time.monotonic()
    with _lock:
        _expire(now)
        if sid and _SESSION_ID.match(sid) and sid in _sessions:
            _sessions.move_to_end(sid)
            return sid, list(_sessions[sid]["history"]), False
        new = secrets.token_urlsafe(16)
        _sessions[new] = {"history": [], "last": now}
        return new, [], bool(sid)


def history(sid: str | None) -> list[dict]:
    with _lock:
        s = _sessions.get(sid or "")
        return list(s["history"]) if s else []


def _remember(sid: str, question: str, answer: str | None, extra: dict) -> None:
    with _lock:
        s = _sessions.get(sid)
        if s is None:
            return
        s["history"].append({"role": "user", "content": question})
        s["history"].append({"role": "assistant", "content": answer or "", **extra})
        s["history"] = s["history"][-MAX_TURNS * 2:]
        s["last"] = time.monotonic()


def end(sid: str | None) -> None:
    with _lock:
        _sessions.pop(sid or "", None)


# ------------------------------------------------------------------------------------------------ asking
def _limit(ip: str) -> None:
    now = time.monotonic()
    with _lock:
        q = [t for t in _hits.get(ip, []) if now - t < 300]
        if len(q) >= PER_IP:
            raise Busy("Too many questions from this address; please wait a few minutes.")
        q.append(now)
        _hits[ip] = q
        if len(_hits) > 20000:
            _hits.clear()


def _domains(db, question: str, answer: str, language: str) -> list[dict]:
    """The rights domains the production router (the resident app's rights map) links the question to."""
    from . import rights as R
    try:
        routed = R.route_question(db, question, answer or "")
        ids = routed.get("domains") or []
        if not ids:
            return []
        labels = {d["id"]: d["label"] for d in R.public_view(db, language).get("domains", [])}
        from sqlalchemy import select
        names = dict(db.execute(select(R.RightsDomain.id, R.RightsDomain.name_he)).all())
        return [{"id": i, "name": labels.get(i) or names.get(i, i), "name_he": names.get(i, i)} for i in ids]
    except Exception:  # noqa: BLE001 - the domains are extra information, never a reason to fail the answer
        db.rollback()
        return []


def _run(question: str, language: str | None, hist: list[dict], use_cache: bool = True) -> dict:
    from .conversation import chat_events
    from .db import SessionLocal
    db = SessionLocal()
    try:
        out: dict = {"sources": []}
        for ev in chat_events(db, question, language=language, history=[{"role": m["role"], "content": m["content"]}
                                                                      for m in hist],
                              collections=["public"], caller=CALLER, mode="chat", language_locked=language is not None,
                              use_cache=use_cache):
            if ev["type"] == "sources" and ev.get("verified"):
                out["sources"] = ev["sources"]
            elif ev["type"] == "done":
                out.update(status=ev["status"], answer=ev.get("answer"), language=ev.get("language"),
                           answer_path=ev.get("answer_path", "standard"))
        out["domains"] = _domains(db, question, out.get("answer") or "", out.get("language") or "he")
        return out
    finally:
        db.close()


NO_ANSWER = {
    "he": "לא מצאתי מידע רשמי שעונה על השאלה הזאת.",
    "en": "I could not find official information that answers this question.",
    "fr": "Je n'ai pas trouvé d'information officielle qui réponde à cette question.",
    "es": "No encontré información oficial que responda a esta pregunta.",
    "ru": "Я не нашла официальной информации, отвечающей на этот вопрос.",
    "am": "ይህን ጥያቄ የሚመልስ ኦፊሴላዊ መረጃ አላገኘሁም።",
}


def ask(question: str, *, language: str | None, session_id: str | None, ip: str, bypass_cache: bool = False) -> dict:
    """One question through the production conversation → the testing interface's result (JSON shape)."""
    t0 = time.perf_counter()
    question = clean_question(question)
    sid, hist, expired = session(session_id)
    detected = detect(question) if question else None
    base = {"question": question, "answer": None, "detected_language": detected, "response_language": None,
            "requested_language": language or "auto", "session_id": sid, "response_time_ms": 0,
            "knowledge_sources": [], "detected_rights_domains": [], "status": "error", "answer_path": None,
            "bypass_cache": bypass_cache,
            "error_message": None}
    if expired:
        base["notice"] = "The session id was unknown or expired (sessions last 30 minutes); a new session was started."

    def fail(status: str, msg: str) -> dict:
        return {**base, "status": status, "error_message": msg,
                "response_time_ms": round((time.perf_counter() - t0) * 1000)}

    if not question:
        return fail("invalid", "Please enter a question.")
    if len(question) > MAX_QUESTION:
        return fail("invalid", f"Questions are limited to {MAX_QUESTION} characters.")
    try:
        _limit(ip)
    except Busy as e:
        return fail("rate_limited", str(e))
    if not _slots.acquire(timeout=QUEUE_WAIT_S):
        return fail("busy", "Amigo is answering other questions; please try again in a moment.")
    fut = None
    try:
        fut = _pool.submit(_run, question, language, hist, not bypass_cache)
        r = fut.result(timeout=TIMEOUT_S)
    except FutureTimeout:
        return fail("timeout", f"No answer within {TIMEOUT_S} seconds; please try again.")
    except Exception:  # noqa: BLE001 - never show internals
        return fail("error", "Something went wrong while answering; please try again.")
    finally:
        if fut is not None and not fut.done():
            fut.add_done_callback(lambda _f: _slots.release())      # the slot frees when the work really ends
        else:
            _slots.release()
    lang = r.get("language") or detected or "he"
    answer = r.get("answer")
    if r.get("status") == "no_knowledge" and not answer:
        answer = NO_ANSWER.get(lang, NO_ANSWER["en"])
    sources = [{"n": s.get("n"), "title": s.get("title"), "url": s.get("url") if str(s.get("url") or "").startswith(
        ("https://", "http://")) else None, "authority": s.get("authority"), "effective_date": s.get("effective_date"),
        "excerpt": s.get("excerpt")} for s in r.get("sources") or []]
    out = {**base, "answer": answer, "response_language": lang, "knowledge_sources": sources,
           "detected_rights_domains": r.get("domains") or [], "status": r.get("status") or "error",
           "answer_path": r.get("answer_path"),
           "response_time_ms": round((time.perf_counter() - t0) * 1000)}
    _remember(sid, question, answer, {"status": out["status"], "language": lang, "ms": out["response_time_ms"],
                                      "sources": sources, "domains": out["detected_rights_domains"],
                                      "answer_path": out["answer_path"]})
    return out
