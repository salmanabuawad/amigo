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

import json
import re
import secrets
import uuid
from datetime import datetime, timezone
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


_build_hash: str | None = None


def build_hash() -> str:
    """SHA-256 of the running package's own files (code, data, records, translations): identifies the exact deployed
    artifact, whatever the commit says."""
    global _build_hash
    if _build_hash is None:
        import hashlib
        from pathlib import Path
        root = Path(__file__).resolve().parent
        h = hashlib.sha256()
        for f in sorted(p for p in root.rglob("*") if p.is_file() and p.suffix in (".py", ".json", ".txt", ".md")
                        and "__pycache__" not in p.parts and p.name != "BUILD.json"):
            h.update(str(f.relative_to(root)).encode())
            h.update(f.read_bytes())
        _build_hash = h.hexdigest()[:16]
    return _build_hash


def version_info() -> dict:
    """What is answering: application and pipeline versions, the deployed commit and time, the knowledge versions."""
    from pathlib import Path

    from . import PIPELINE_VERSION, __version__
    from .rights_records import version as records_version
    build = {}
    try:
        build = json.loads((Path(__file__).resolve().parent / "BUILD.json").read_text(encoding="utf-8"))
    except Exception:  # noqa: BLE001 - a development checkout has no build stamp
        pass
    kb = "?"
    try:
        from .conversation import kb_version
        from .db import SessionLocal
        db = SessionLocal()
        try:
            kb = kb_version(db)
        finally:
            db.close()
    except Exception:  # noqa: BLE001
        pass
    return {"application_version": __version__, "pipeline_version": PIPELINE_VERSION,
            "git_commit": build.get("commit", "unknown"), "build_hash": build_hash(), "deployed_at_utc": build.get("deployed_at", "unknown"),
            "knowledge_base_version": f"documents {kb.split('|')[0]} (last change {kb.split('|')[-1][:19]}); "
                                      f"structured records {records_version()}",
            "server_time_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")[:-4] + "Z"}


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


# Named QA sessions (/api/qa/ask, owner 2026-12-08: external black-box QA): the evaluator names its own synthetic
# session ("external-qa-001") so a follow-up can be sent as a plain URL. They live beside the server-issued ones under
# "qa:<name>" (a server id never has a colon), expire the same way, and hold only the QA conversation itself.
QA_SESSION = re.compile(r"^[A-Za-z0-9_.-]{1,64}$")


def qa_session(name: str | None) -> tuple[str, list[dict], bool]:
    """(internal key, history, whether this is a new session) for a caller-named QA session."""
    if not name or not QA_SESSION.match(name):
        return session(None)
    key = f"qa:{name}"
    now = time.monotonic()
    with _lock:
        _expire(now)
        if key in _sessions:
            _sessions.move_to_end(key)
            return key, list(_sessions[key]["history"]), False
        _sessions[key] = {"history": [], "last": now}
        return key, [], True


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
def _unlimited() -> set[str]:
    """Addresses whose QA runs are not rate-limited: MKS_QA_UNLIMITED_IPS (comma-separated), e.g. the AI PC's own
    public address. Everyone else keeps the limits."""
    import os
    return {x.strip() for x in os.environ.get("MKS_QA_UNLIMITED_IPS", "").split(",") if x.strip()}


def _limit(ip: str) -> None:
    if ip == "local" or ip in _unlimited():   # the QA runner on the AI PC (locally or through the public address)
        return
    now = time.monotonic()
    with _lock:
        q = [t for t in _hits.get(ip, []) if now - t < 300]
        if len(q) >= PER_IP:
            raise Busy("Too many questions from this address; please wait a few minutes.")
        q.append(now)
        _hits[ip] = q
        if len(_hits) > 20000:
            _hits.clear()


def _domain_names(db, ids: list[str], language: str) -> list[dict]:
    """The rights domains the pipeline identified, named in the answer's language (the registry's translations)."""
    if not ids:
        return []
    try:
        from .rights_records import domain_labels
        he = dict(domain_labels(db, "he"))
        names = dict(domain_labels(db, language))
        return [{"id": i, "name": names.get(i, i), "name_he": he.get(i, i)} for i in ids]
    except Exception:  # noqa: BLE001 - names are extra information
        db.rollback()
        return [{"id": i, "name": i, "name_he": i} for i in ids]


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
                           answer_path=ev.get("answer_path", "standard"),
                           **{k: ev.get(k) for k in ("intent", "domains", "records", "conflict", "clarification",
                                                     "timings", "followup", "aliyah_date", "response_status",
                                                     "incomplete", "exclusion", "eligibility")})
        out["domain_names"] = _domain_names(db, out.get("domains") or [], out.get("language") or "he")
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


def ask(question: str, *, language: str | None, session_id: str | None, ip: str, bypass_cache: bool = False,
        qa_name: str | None = None) -> dict:
    """One question through the production conversation → the testing interface's result (JSON shape). qa_name: a
    caller-named QA session (/api/qa/ask) instead of a server-issued one."""
    t0 = time.perf_counter()
    request_id = uuid.uuid4().hex
    question = clean_question(question)
    if qa_name is not None:
        sid, hist, _new = qa_session(qa_name)
        expired = False
    else:
        sid, hist, expired = session(session_id)
    detected = detect(question) if question else None
    base = {"question": question, "answer": None, "detected_language": detected, "response_language": None,
            "requested_language": language or "auto", "session_id": sid, "response_time_ms": 0,
            "knowledge_sources": [], "detected_rights_domains": [], "detected_intent": None, "status": "error",
            "answer_path": None, "cache_status": None, "timings_ms": {},
            "bypass_cache": bypass_cache, "request_id": request_id,
            "error_message": None}
    if expired:
        base["notice"] = "The session id was unknown or expired (sessions last 30 minutes); a new session was started."

    def stamp(d: dict) -> dict:
        v = version_info()
        return {**d, "generated_at_utc": v["server_time_utc"], "application_version": v["application_version"],
                "pipeline_version": v["pipeline_version"], "git_commit": v["git_commit"],
                "build_hash": v["build_hash"], "knowledge_base_version": v["knowledge_base_version"]}

    def fail(status: str, msg: str) -> dict:
        # a request that produced no answer: status names the failure, response_status is "error"
        return stamp({**base, "status": status, "response_status": "error", "error_message": msg,
                      "response_time_ms": round((time.perf_counter() - t0) * 1000)})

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
    sources: list[dict] = []
    forms: list[dict] = []
    seen = set()
    for s in r.get("sources") or []:
        url = s.get("url") if str(s.get("url") or "").startswith(("https://", "http://")) else None
        key = url or s.get("title")
        if key in seen:                       # one reference per official page; its other reference numbers are kept
            first = next(x for x in sources if (x["url"] or x["title"]) == key)
            if s.get("n") is not None and s.get("n") != first["n"] and s.get("n") not in first["also_n"]:
                first["also_n"].append(s.get("n"))
            continue
        seen.add(key)
        sources.append({"n": s.get("n"), "also_n": [], "title": s.get("title"), "url": url, "kind": s.get("kind") or "info",
                        "authority": s.get("authority"), "effective_date": s.get("effective_date"),
                        "record_id": s.get("record_id"), "excerpt": s.get("excerpt")})
        if s.get("apply_url"):
            forms.append({"title": s.get("title"), "url": s["apply_url"], "kind": "form", "for_n": s.get("n"),
                          "authority": s.get("authority"), "effective_date": s.get("effective_date"),
                          "record_id": s.get("record_id"), "excerpt": ""})
    # application forms are not citations: each gets its own number after the cited references (external QA d03-02,
    # d10-08: the information page and the form shared [1]); a form already listed is not repeated
    n_max = max([x["n"] for x in sources if x["n"] is not None] + [0])
    for f in forms:
        if f["url"] in {x["url"] for x in sources}:
            continue
        n_max += 1
        sources.append({"n": n_max, "also_n": [], **f})
    path = r.get("answer_path")
    out = {**base, "answer": answer, "response_language": lang, "knowledge_sources": sources,
           "detected_rights_domains": r.get("domain_names") or [], "detected_intent": r.get("intent"),
           "structured_records": r.get("records") or [], "conflict": bool(r.get("conflict")),
           "clarification_asked": bool(r.get("clarification")), "pipeline_status": r.get("status") or "error",
           "answer_path": path, "cache_status": "hit" if path == "cache" else ("bypassed" if bypass_cache else "miss"),
           "timings_ms": r.get("timings") or {},
           "aliyah_date_window": r.get("aliyah_date"), "eligibility": r.get("eligibility"),
           "response_status": r.get("response_status") or (
               "insufficient_knowledge" if r.get("status") == "no_knowledge" else "answered"),
           "response_time_ms": round((time.perf_counter() - t0) * 1000)}
    out["status"] = out["response_status"]            # one authoritative status (external QA 37aa86f)
    out = stamp(out)
    _remember(sid, question, answer, {"status": out["status"], "language": lang, "ms": out["response_time_ms"],
                                      "sources": sources, "domains": out["detected_rights_domains"],
                                      "answer_path": out["answer_path"]})
    return out
