"""Resident-facing API (no login): text chat over the *public* collection only. No AI.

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


def _kw(body: ChatIn) -> dict:
    return {"language": body.language, "history": [t.model_dump() for t in body.history],
            "collections": PUBLIC_COLLECTIONS, "caller": "resident-web", "mode": body.mode, "language_locked": body.language_locked}


@router.post("/chat")
def chat(body: ChatIn, request: Request, db: Session = Depends(get_db)):
    _limit(request, "chat", get_settings().public_chat_limit)
    return chat_once(db, body.question.strip(), **_kw(body))


@router.post("/chat/stream")
def chat_stream(body: ChatIn, request: Request):
    """Server-sent events: `language`, `sources`, the quoted answer as `delta`, then `done`."""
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


@router.get("/config")
def config():
    """What the resident app shows: languages and the conversation categories (administrators edit them)."""
    from ... import appsettings  # noqa: PLC0415
    from ...models import LANGUAGES  # noqa: PLC0415

    cats = [c for c in appsettings.get("assistant.categories")["categories"] if c.get("enabled", True)]
    return {"languages": [{"code": k, "name": v} for k, v in LANGUAGES.items()], "categories": cats}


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
