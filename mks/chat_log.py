"""The chat log: each resident question and the answer given, for the team to check later (owner 2026-12-08).

Written once per answer (the `done` event of mks.conversation.chat_events, the cached answers included), on its own
database session so a failure here never touches the resident's answer. Automated checks (caller "kb-eval") are not
written. Rows older than chat_log_days (default 90) are deleted; 0 turns the log off. Read in the portal's
Conversations page (/api/admin/chat-log, permission audit.read): residents' questions can hold personal details.
"""
from __future__ import annotations

import logging
import socket
import time
from datetime import timedelta

from sqlalchemy import delete

from .config import get_settings
from .db import SessionLocal
from .models import ChatLog, utcnow

log = logging.getLogger("mks.chat_log")

NOT_LOGGED = {"kb-eval", "test-interface"}   # automated checks; the public test page stores nothing (test_interface.py)
_NODE = socket.gethostname()[:40]
_last_purge = 0.0


def record(question: str, done: dict, *, history: list[dict] | None, caller: str, mode: str,
           session: str | None, ms: int | None) -> None:
    days = get_settings().chat_log_days
    if days <= 0 or caller in NOT_LOGGED or not (question or "").strip():
        return
    earlier = [m.get("content") for m in (history or []) if m.get("role") == "user" and m.get("content")]
    try:
        with SessionLocal() as db:
            db.add(ChatLog(
                session=(session or "")[:40] or None, caller=(caller or "")[:40], mode=(mode or "chat")[:10],
                language=done.get("language"), question=question.strip()[:2000],
                previous=str(earlier[-1])[:2000] if earlier else None,
                answer=(done.get("answer") or None), status=done.get("status"),
                answer_path=done.get("answer_path"), intent=done.get("intent"),
                records=[str(r) for r in (done.get("records") or [])][:10], node=_NODE, ms=ms))
            _purge(db, days)
            db.commit()
    except Exception:  # noqa: BLE001 - the log must never affect the answer
        log.warning("chat log: could not record the question", exc_info=True)


def _purge(db, days: int) -> None:
    """At most once an hour: delete what is older than the retention."""
    global _last_purge
    if time.monotonic() - _last_purge < 3600:
        return
    _last_purge = time.monotonic()
    db.execute(delete(ChatLog).where(ChatLog.at < utcnow() - timedelta(days=days)))
