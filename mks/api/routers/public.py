"""Resident-facing API (no login): chat over the *public* collection only, and voice through ElevenLabs
(speech-to-text and text-to-speech; answers themselves are quoted official passages).

- Only approved, active public knowledge is used; restricted knowledge is never reachable from here.
- The conversation history stays in the resident's browser and is sent with each question; nothing identifying is
  stored. Questions that cannot be answered are recorded (as text only) as knowledge gaps.
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from collections import OrderedDict, deque
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ...config import get_settings
from ...conversation import chat_events, chat_once
from ...db import SessionLocal, get_db

log = logging.getLogger("mks.public")
router = APIRouter(prefix="/api/public", tags=["resident"])

PUBLIC_COLLECTIONS = ["public"]
VOICE_LANGS = ("he", "en", "fr", "es", "am", "ru")

# per-IP limits on top of nginx's (questions: 30 / 5 min)
_hits: dict[str, deque] = {}


def _limit(request: Request, bucket: str, n: int, window: float = 300) -> None:
    ip = request.headers.get("x-real-ip") or (request.client.host if request.client else "?")
    now = time.monotonic()
    q = _hits.setdefault(f"{bucket}:{ip}", deque())
    while q and now - q[0] > window:
        q.popleft()
    if len(q) >= n:
        raise HTTPException(429, "too many requests; please wait a few minutes")
    q.append(now)
    if len(_hits) > 20000:
        _hits.clear()


class Turn(BaseModel):
    role: str
    content: str = Field(max_length=4000)


class ChatIn(BaseModel):
    question: str = Field(min_length=1, max_length=1000)
    language: str | None = None
    language_locked: bool = False
    history: list[Turn] = Field(default_factory=list, max_length=20)
    mode: str = Field("chat", pattern="^(chat|voice)$")  # kept for older pages; both get the same text answer
    session: str | None = Field(None, max_length=40, pattern=r"^[A-Za-z0-9_-]*$")  # one conversation (chat log)


def _kw(body: ChatIn) -> dict:
    return {"language": body.language, "history": [t.model_dump() for t in body.history],
            "collections": PUBLIC_COLLECTIONS, "caller": "resident-web", "mode": body.mode, "language_locked": body.language_locked,
            "session": body.session}


def _guard(request: Request) -> None:
    """The resident chat may be limited to the kiosks (mks/chat_access.py); 403 "kiosk_only" otherwise."""
    from ... import chat_access
    if not chat_access.kiosk_only():
        return
    db = SessionLocal()
    try:
        chat_access.require(request, db)
    finally:
        db.close()


@router.post("/chat")
def chat(body: ChatIn, request: Request, db: Session = Depends(get_db)):
    _guard(request)
    _limit(request, "chat", get_settings().public_chat_limit)
    return chat_once(db, body.question.strip(), **_kw(body))


@router.post("/chat/stream")
def chat_stream(body: ChatIn, request: Request):
    """Server-sent events: `language`, `sources`, the quoted answer as `delta`, then `done`."""
    _guard(request)
    _limit(request, "chat", get_settings().public_chat_limit)
    question, kw = body.question.strip(), _kw(body)

    def events():
        db = SessionLocal()
        try:
            for ev in chat_events(db, question, **kw):
                yield f"data: {json.dumps(ev, ensure_ascii=False, default=str)}\n\n"
        except Exception:  # noqa: BLE001 - the stream must end with an event the page understands
            yield f"data: {json.dumps({'type': 'done', 'status': 'error', 'answer': None})}\n\n"
        finally:
            db.close()

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


# ------------------------------------------------------------------------------------------------ voice

_tts_lock = threading.Lock()      # one synthesis at a time (CPU); the queue is short: answers are split by sentence
_stt_lock = threading.Lock()
_audio_cache: OrderedDict[str, tuple[bytes, str]] = OrderedDict()  # waiting phrases and repeated sentences
_CACHE_MAX = 600
_env_cache: OrderedDict[str, str] = OrderedDict()  # loudness tracks of spoken sentences (for the avatar's lips)
ENV_FPS = 25


def loudness_track(audio: bytes) -> str:
    """The sentence's loudness, ENV_FPS values per second, each a hex digit 0-f (0 = silent, f = loudest). The resident
    app shows the avatar's mouth shape for the current value while the sentence plays."""
    import numpy as np

    from ...speech.audio import RATE, decode
    try:
        x = decode(audio)
    except Exception:  # noqa: BLE001 - no lips is better than no voice
        return ""
    hop = RATE // ENV_FPS
    n = len(x) // hop
    if n == 0:
        return ""
    rms = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1))
    ref = float(np.percentile(rms, 95)) or 1.0
    lv = np.clip(rms / ref, 0, 1) ** 0.7               # a little more opening on quieter syllables
    lv[rms < ref * 0.08] = 0                           # pauses: mouth closed
    return "".join("0123456789abcdef"[int(round(v * 15))] for v in lv)

WAITING = {"he": "רגע, אני בודקת במקורות הרשמיים.", "en": "One moment, I'm checking the official sources.",
           "fr": "Un instant, je vérifie les sources officielles.", "es": "Un momento, estoy revisando las fuentes oficiales.",
           "am": "እባክዎ ትንሽ ይጠብቁ፣ ኦፊሴላዊ ምንጮችን እያጣራሁ ነው።",
           "ru": "Минутку, я проверяю официальные источники."}


def _speech():
    try:
        from ... import speech  # noqa: PLC0415 - heavy engines load lazily, on the AI PC only
    except ImportError as e:  # pragma: no cover
        raise HTTPException(503, f"voice is not installed on the knowledge node: {e}") from e
    return speech


@router.get("/voice/info")
def voice_info():
    sp = _speech()
    out = {"stt": {}, "tts": {}, "max_seconds": sp.get_settings().voice_max_seconds}
    for lang in VOICE_LANGS:
        out["stt"][lang] = bool(sp.stt_chain(lang))
        out["tts"][lang] = bool(sp.tts_chain(lang)) if lang in sp.LANGUAGES else False
    return out


@router.post("/voice/transcribe")
async def transcribe(request: Request, audio: UploadFile = File(...), language: str = Form("he", max_length=12)):
    _guard(request)
    _limit(request, "voice", 120)
    sp = _speech()
    data = await audio.read(int(sp.get_settings().voice_max_mb * 1024 * 1024) + 1)
    # language="auto…": detect it from the speech (the first words of a conversation); "auto:he" gives a hint
    auto = language.startswith("auto")
    hint = language.split(":", 1)[1] if auto and ":" in language else None
    lang = None if auto else (language if language in VOICE_LANGS else None)
    try:
        with _stt_lock:
            res = sp.transcribe(data, language=lang, hint=hint if hint in VOICE_LANGS else lang)
    except sp.SpeechError as e:
        raise HTTPException(422, str(e)) from e
    # unclear speech (noise, mumbling): the resident is asked to repeat — never a guessed question answered
    from ... import appsettings  # noqa: PLC0415
    vs = appsettings.get("voice_session")
    why = sp.unclear(res.get("quality"), vs.get("noise_sensitivity", "low")) if vs.get("ask_repeat_when_unclear", True) else None
    # clear words that are no question to AMIGO: people talking near the kiosk, a sentence cut off mid-way
    if not why and vs.get("ask_repeat_when_unclear", True):
        why = sp.not_a_question(res.get("text") or "")
    # what was heard, without the words (privacy): enough to see why a resident is not understood
    q = res.get("quality") or {}
    log.warning("voice-heard lang_sent=%s detected=%s seconds=%s words=%s mean_logprob=%s low_share=%s lang_prob=%s "
                "unclear=%s chars=%s", language, res.get("language"), res.get("seconds"), q.get("words"),
                q.get("mean_logprob"), q.get("low_share"), q.get("language_probability"), why or "no",
                len((res.get("text") or "").strip()))
    return {"text": (res.get("text") or "").strip(), "language": res.get("language"), "seconds": res.get("seconds"),
            "detected": auto, "unclear": bool(why), "unclear_reason": why}


_EXT_MIME = {"ogg": "audio/ogg", "m4a": "audio/mp4", "mp3": "audio/mpeg"}


def _audio_dir(sig: str) -> Path:
    """Spoken sentences kept on disk, one folder per voice (engine, voice, model, settings): a sentence is synthesized
    once — ElevenLabs is not asked again for it, also after a restart — and a change of voice starts a new folder."""
    return Path(get_settings().storage_dir) / "tts-cache" / hashlib.sha256(sig.encode()).hexdigest()[:16]


def _synth(text: str, lang: str, fmt: str = "ogg") -> tuple[bytes, str]:
    sp = _speech()
    try:
        sig = sp.voice_signature(lang)
    except Exception:  # noqa: BLE001 - no signature: memory cache only
        sig = ""
    key = hashlib.sha256(f"{lang}|{fmt}|{text}".encode()).hexdigest()  # its first 32 characters address the audio
    mem = f"{key}|{sig}"
    if mem in _audio_cache:
        _audio_cache.move_to_end(mem)
        return _audio_cache[mem]
    path = _audio_dir(sig) / key[:2] / f"{key[:32]}.{fmt}" if sig else None
    if path is not None and path.exists():
        out = (path.read_bytes(), _EXT_MIME.get(fmt, "audio/ogg"))
    else:
        try:
            with _tts_lock:
                out = sp.synthesize(text, lang)
                engine = sp.last_engine()
                if fmt == "m4a":
                    from ...speech.audio import m4a_from_ogg  # noqa: PLC0415
                    out = (m4a_from_ogg(out[0]), "audio/mp4")
                elif fmt == "mp3":  # iPhone browsers (their players refused our M4A: NotSupportedError)
                    from ...speech.audio import mp3_from_ogg  # noqa: PLC0415
                    out = (mp3_from_ogg(out[0]), "audio/mpeg")
        except sp.SpeechError as e:
            raise HTTPException(422, str(e)) from e
        # kept on disk only when the configured voice made it (a fallback voice's audio is used once, not kept)
        if path is not None and engine and sig.split("|", 1)[0] == engine:
            try:
                path.parent.mkdir(parents=True, exist_ok=True)
                tmp = path.with_suffix(".tmp")
                tmp.write_bytes(out[0])
                tmp.replace(path)
            except OSError as e:
                log.warning("speech cache not written: %s", e)
    _audio_cache[mem] = out
    while len(_audio_cache) > _CACHE_MAX:
        _audio_cache.popitem(last=False)
    return out


class SpeakIn(BaseModel):
    text: str = Field(min_length=1, max_length=600)
    language: str = "he"
    # as_url: answer with a short-lived HTTPS address instead of the audio itself. iPhone browsers (WebKit views)
    # refuse to play blob: addresses (NotSupportedError), so the page plays this real URL.
    as_url: bool = False
    format: str = Field("ogg", pattern="^(ogg|m4a|mp3)$")  # mp3 for Apple browsers


@router.post("/voice/speak")
def speak(body: SpeakIn, request: Request):
    """One sentence (or a few) as OGG/Opus; the page asks sentence by sentence so playback starts quickly."""
    _guard(request)
    _limit(request, "voice", 120)
    if body.language not in VOICE_LANGS:
        raise HTTPException(422, "unsupported language")
    audio, mime = _synth(body.text, body.language, body.format)
    if body.as_url:
        key = hashlib.sha256(f"{body.language}|{body.format}|{body.text}".encode()).hexdigest()[:32]
        env = _env_cache.get(key)
        if env is None:
            env = _env_cache[key] = loudness_track(audio)
            while len(_env_cache) > _CACHE_MAX:
                _env_cache.popitem(last=False)
        return {"url": f"/api/public/voice/audio/{key}.{body.format}", "env": env, "fps": ENV_FPS}
    return Response(audio, media_type=mime, headers={"Cache-Control": "no-store"})


@router.get("/voice/audio/{name}")
def voice_audio(name: str, request: Request):
    """A spoken sentence by its address (from /voice/speak with as_url). Supports byte ranges: iPhone players
    request them before playing."""
    key, _, ext = name.partition(".")
    if ext not in _EXT_MIME or not key.isalnum() or len(key) != 32:
        raise HTTPException(404, "not found")
    hit = next((v for k, v in _audio_cache.items() if k.startswith(key)), None)
    if hit is None:
        for lang in VOICE_LANGS:        # after a restart: the sentence kept on disk under the current voice
            try:
                p = _audio_dir(_speech().voice_signature(lang)) / key[:2] / f"{key}.{ext}"
            except Exception:  # noqa: BLE001
                continue
            if p.exists():
                hit = (p.read_bytes(), _EXT_MIME[ext])
                break
    if hit is None:
        raise HTTPException(404, "expired; request the sentence again")
    return _ranged(hit[0], _EXT_MIME[ext], request, "private, max-age=1800")


@router.get("/voice/waiting")
def waiting(request: Request, lang: str = "he", fmt: str = "ogg"):
    if lang not in WAITING or fmt not in ("ogg", "m4a", "mp3"):
        raise HTTPException(404, "no waiting phrase")
    audio, mime = _synth(WAITING[lang], lang, fmt)
    return _ranged(audio, mime, request, "public, max-age=86400")


def warm_up_voice() -> None:
    """Load the Hebrew recognizer and voice once, so a resident's first voice message is not slow."""
    try:
        sp = _speech()
        for lang in ("he", "en"):
            _synth(WAITING[lang], lang)
        import numpy as np  # noqa: PLC0415

        from ...speech.audio import ogg_opus  # noqa: PLC0415
        sp.transcribe(ogg_opus(np.zeros(16000, dtype=np.float32), 16000), language="he")
    except Exception:  # noqa: BLE001 - voice is optional; /voice/info tells the page what works
        pass



@router.get("/config")
def config(request: Request):
    """What the resident app shows: languages and the conversation categories (administrators edit them), and whether
    this browser may use the chat (kiosk-only mode: the app shows that AMIGO is at the kiosks)."""
    from ... import appsettings, chat_access  # noqa: PLC0415
    from ...models import LANGUAGES  # noqa: PLC0415
    db = SessionLocal()
    try:
        access = {"kiosk_only": chat_access.kiosk_only(), "allowed": chat_access.allowed(request, db)}
    finally:
        db.close()

    cats = [c for c in appsettings.get("assistant.categories")["categories"] if c.get("enabled", True)]
    return {"languages": [{"code": k, "name": v} for k, v in LANGUAGES.items()], "categories": cats,
            "voice_answers_default": True, "voice_session": appsettings.get("voice_session"), "access": access}


@router.get("/rights")
def rights(db: Session = Depends(get_db)):
    """'My Rights': the rights and benefits pages in the public knowledge (official sources and Kol Zchut), grouped by
    source. Each one opens a conversation with Amigo about it."""
    from sqlalchemy import select  # noqa: PLC0415

    from ...models import AUTHORITY_LEVELS, Collection, Document, DocStatus, KnowledgeSource  # noqa: PLC0415

    rows = db.execute(
        select(Document.id, Document.title, Document.url, KnowledgeSource.id, KnowledgeSource.name,
               KnowledgeSource.authority_level, KnowledgeSource.categories)
        .join(KnowledgeSource, KnowledgeSource.id == Document.source_id)
        .join(Collection, Collection.id == KnowledgeSource.collection_id)
        .where(Collection.key.in_(PUBLIC_COLLECTIONS), Document.status == DocStatus.active,
               Document.original_id.is_(None), KnowledgeSource.enabled, KnowledgeSource.removed_at.is_(None),
               KnowledgeSource.authority_level <= 5)
        .order_by(KnowledgeSource.authority_level, KnowledgeSource.name, Document.title)).all()
    groups: dict[int, dict] = {}
    for did, title, url, sid, sname, level, cats in rows:
        if "זכויות" not in (cats or []) and level > 3:
            continue  # municipal pages live in the chat; this list is about rights and benefits
        g = groups.setdefault(sid, {"source": sname, "authority_level": level,
                                    "authority": AUTHORITY_LEVELS.get(level, ""), "items": []})
        if len(g["items"]) < 150 and title and not title.lower().endswith((".pdf", ".docx")):
            g["items"].append({"id": did, "title": title[:160], "url": url})
    return {"groups": [g for g in groups.values() if g["items"]]}


def _ranged(data: bytes, mime: str, request: Request, cache: str) -> Response:
    """Audio with byte-range support (iPhone players request ranges before playing)."""
    size = len(data)
    headers = {"Accept-Ranges": "bytes", "Cache-Control": cache}
    rng = request.headers.get("range", "")
    if rng.startswith("bytes="):
        start_s, _, end_s = rng[6:].split(",")[0].partition("-")
        try:
            start = int(start_s) if start_s else max(0, size - int(end_s))
            end = int(end_s) if (end_s and start_s) else size - 1
        except ValueError:
            start, end = 0, size - 1
        end = min(end, size - 1)
        if start > end or start >= size:
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"] = f"bytes {start}-{end}/{size}"
        return Response(data[start:end + 1], status_code=206, media_type=mime, headers=headers)
    return Response(data, media_type=mime, headers=headers)


_diag_log = __import__("logging").getLogger("mks.voice.diag")


@router.post("/voice/diag", status_code=204)
async def voice_diag(request: Request):
    """Playback diagnostics from the resident app: event names and error names only (no text, no audio)."""
    _limit(request, "diag", 60)
    try:
        body = await request.json()
    except Exception:  # noqa: BLE001
        return Response(status_code=204)
    events = body.get("events") if isinstance(body, dict) else None
    if isinstance(events, list):
        ev = " ".join(f"{str(e.get('e'))[:20]}({str(e.get('d'))[:60]})" for e in events[:40] if isinstance(e, dict))
        _diag_log.warning("voice-diag fmt=%s ua=%s :: %s", str(body.get("fmt"))[:5], str(body.get("ua"))[:120], ev)
    return Response(status_code=204)
