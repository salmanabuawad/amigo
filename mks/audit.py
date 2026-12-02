"""Append-only, hash-chained audit log.

Each entry stores sha256(prev_hash + canonical entry), so any edited or deleted row breaks the chain
(`verify_chain`). Retention purges only entries older than MKS_AUDIT_RETENTION_DAYS and records the purge itself.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select, text
from sqlalchemy.orm import Session

from .config import get_settings
from .models import AuditLog

GENESIS = "0" * 64


def _digest(prev: str, ts: datetime, actor: str, action: str, etype: str, eid: str | None, details: dict) -> str:
    body = json.dumps([prev, ts.astimezone(timezone.utc).isoformat(), actor, action, etype, eid, details], sort_keys=True,
                      ensure_ascii=False, default=str)
    return hashlib.sha256(body.encode()).hexdigest()


def record(db: Session, actor: str, action: str, entity_type: str, entity_id: object = None,
           **details: object) -> AuditLog:
    # serialize writers so the chain stays linear
    db.execute(text("SELECT pg_advisory_xact_lock(7300301)"))
    prev = db.scalar(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)) or GENESIS
    ts = datetime.now(timezone.utc)
    eid = None if entity_id is None else str(entity_id)
    clean = json.loads(json.dumps(details, default=str))
    entry = AuditLog(ts=ts, actor=actor, action=action, entity_type=entity_type, entity_id=eid, details=clean,
                     prev_hash=prev, hash=_digest(prev, ts, actor, action, entity_type, eid, clean))
    db.add(entry)
    db.flush()
    return entry


def verify_chain(db: Session) -> dict:
    prev = None
    checked = 0
    for e in db.scalars(select(AuditLog).order_by(AuditLog.id)):
        if prev is not None and e.prev_hash != prev:
            return {"ok": False, "broken_at": e.id, "checked": checked}
        if _digest(e.prev_hash, e.ts, e.actor, e.action, e.entity_type, e.entity_id, e.details) != e.hash:
            return {"ok": False, "tampered": e.id, "checked": checked}
        prev = e.hash
        checked += 1
    return {"ok": True, "checked": checked}


def apply_retention(db: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(days=get_settings().audit_retention_days)
    n = db.execute(delete(AuditLog).where(AuditLog.ts < cutoff)).rowcount or 0
    if n:
        record(db, "system", "audit.retention_purge", "audit_log", None, purged=n, cutoff=cutoff.isoformat())
    return n
