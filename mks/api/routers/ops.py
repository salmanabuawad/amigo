"""Auth, dashboard, monitoring (errors, jobs), knowledge gaps, audit, test lab, users, collections, API clients."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone  # noqa: F401

from fastapi.responses import Response
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from ... import audit, retrieval
from ...ai.local import LLMUnavailable, get_llm
from ...config import get_settings
from ...db import get_db
from ...models import (
    AUTHORITY_LEVELS, LANGUAGES, ApiClient, ApprovalRequest, ApprovalStatus, AuditLog, Chunk, Collection, Conflict,
    ConflictStatus, Document, DocStatus, EligibilityRule, Job, KnowledgeGap, KnowledgeSource, ProcessingError, Role,
    SourceType, SyncRun, User, Visibility,
)
from ...security.auth import Principal, current_user, hash_password, issue_token, new_api_key, require, verify_password

router = APIRouter(tags=["administration"])


# ------------------------------------------------------------------------------------------------ auth


class LoginIn(BaseModel):
    username: str
    password: str


_failed: dict[str, list[datetime]] = {}


@router.post("/api/auth/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    recent = [t for t in _failed.get(body.username, []) if t > now - timedelta(minutes=15)]
    if len(recent) >= 10:
        raise HTTPException(429, "too many failed attempts; try again later")
    u = db.scalar(select(User).where(User.username == body.username))
    if not u or not u.active or not verify_password(body.password, u.password_hash):
        _failed[body.username] = recent + [now]
        audit.record(db, f"user:{body.username}", "auth.login_failed", "user", u.id if u else None)
        db.commit()
        raise HTTPException(401, "invalid username or password")
    _failed.pop(body.username, None)
    audit.record(db, f"user:{u.username}", "auth.login", "user", u.id)
    db.commit()
    return {"token": issue_token(u), "user": {"id": u.id, "username": u.username, "display_name": u.display_name,
                                              "role": u.role.value}}


@router.get("/api/auth/me")
def me(p: Principal = Depends(current_user)):
    from ...security.auth import PERMISSIONS
    return {"id": p.id, "username": p.name, "role": p.role.value,
            "permissions": sorted(k for k, roles in PERMISSIONS.items() if p.role in roles)}


# ------------------------------------------------------------------------------------------------ metadata


@router.get("/api/admin/meta")
def meta(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    cats = sorted({c for (cs,) in db.execute(select(KnowledgeSource.categories)) for c in (cs or [])})
    return {"source_types": [t.value for t in SourceType], "authority_levels": AUTHORITY_LEVELS,
            "languages": LANGUAGES, "categories": cats, "roles": [r.value for r in Role],
            "collections": [{"key": c.key, "name": c.name, "visibility": c.visibility.value}
                            for c in db.scalars(select(Collection).order_by(Collection.key))]}


# ------------------------------------------------------------------------------------------------ dashboard


@router.get("/api/admin/dashboard")
def dashboard(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    today = date.today()
    live_src = KnowledgeSource.removed_at.is_(None)
    total = db.scalar(select(func.count()).select_from(KnowledgeSource).where(live_src))
    active = db.scalar(select(func.count()).select_from(KnowledgeSource).where(live_src, KnowledgeSource.enabled))
    indexed = db.scalar(select(func.count(func.distinct(Chunk.document_id))).where(Chunk.active))
    by_lang = dict(db.execute(select(Document.language, func.count()).where(Document.status == DocStatus.active)
                              .group_by(Document.language)).all())
    by_cat = dict(db.execute(select(func.unnest(KnowledgeSource.categories).label("c"), func.count(Document.id))
                             .join(Document, Document.source_id == KnowledgeSource.id)
                             .where(Document.status == DocStatus.active).group_by("c")).all())
    by_authority = dict(db.execute(select(KnowledgeSource.authority_level, func.count(Document.id))
                                   .join(Document, Document.source_id == KnowledgeSource.id)
                                   .where(Document.status == DocStatus.active)
                                   .group_by(KnowledgeSource.authority_level)).all())
    last_sync = db.scalar(select(func.max(KnowledgeSource.last_sync_at)).where(live_src))
    next_sync = db.scalar(select(func.min(KnowledgeSource.next_sync_at)).where(live_src, KnowledgeSource.enabled))
    since = datetime.now(timezone.utc) - timedelta(days=7)
    failed_runs = db.scalar(select(func.count()).select_from(SyncRun).where(SyncRun.status == "failed",
                                                                           SyncRun.started_at >= since))
    failing_sources = db.scalar(select(func.count()).select_from(KnowledgeSource)
                                .where(live_src, KnowledgeSource.last_sync_status == "failed"))
    expired = db.scalar(select(func.count()).select_from(Document).where(Document.status == DocStatus.expired))
    expiring = db.scalar(select(func.count()).select_from(Document).where(
        Document.status == DocStatus.active, Document.expires_at.is_not(None),
        Document.expires_at <= today + timedelta(days=30)))
    open_conflicts = db.scalar(select(func.count()).select_from(Conflict).where(Conflict.status == ConflictStatus.open))
    pending = dict(db.execute(select(ApprovalRequest.kind, func.count()).where(
        ApprovalRequest.status == ApprovalStatus.pending).group_by(ApprovalRequest.kind)).all())
    gaps = db.scalars(select(KnowledgeGap).where(KnowledgeGap.status == "open")
                      .order_by(KnowledgeGap.occurrences.desc(), KnowledgeGap.last_seen.desc()).limit(10)).all()
    open_gaps = db.scalar(select(func.count()).select_from(KnowledgeGap).where(KnowledgeGap.status == "open"))
    failed_7d = db.scalar(select(func.count()).select_from(KnowledgeGap).where(
        KnowledgeGap.status == "open", KnowledgeGap.last_seen >= since,
        or_(KnowledgeGap.category.is_(None), KnowledgeGap.category == "unanswered")))
    live_7d = db.scalar(select(func.count()).select_from(KnowledgeGap).where(
        KnowledgeGap.status == "open", KnowledgeGap.last_seen >= since, KnowledgeGap.category.like("live:%")))
    # outdated: a scheduled source whose last successful sync is older than two intervals (or that never synced)
    now_ = datetime.now(timezone.utc)
    outdated = sum(1 for s_ in db.scalars(select(KnowledgeSource).where(live_src, KnowledgeSource.enabled,
                                                                       KnowledgeSource.sync_interval_minutes.is_not(None)))
                   if not s_.last_sync_at or s_.last_sync_status == "failed"
                   or now_ - s_.last_sync_at > timedelta(minutes=2 * s_.sync_interval_minutes))
    errors = db.scalar(select(func.count()).select_from(ProcessingError).where(~ProcessingError.resolved))
    stale_tr = db.scalar(select(func.count()).select_from(Document).where(Document.translation_stale))
    rules = dict(db.execute(select(EligibilityRule.status, func.count()).group_by(EligibilityRule.status)).all())
    jobs = dict(db.execute(select(Job.status, func.count()).where(Job.status.in_(["queued", "running"]))
                           .group_by(Job.status)).all())
    upcoming = [{"id": s.id, "name": s.name, "next_sync_at": s.next_sync_at, "last_sync_at": s.last_sync_at,
                 "last_sync_status": s.last_sync_status}
                for s in db.scalars(select(KnowledgeSource).where(live_src, KnowledgeSource.enabled,
                                                                  KnowledgeSource.next_sync_at.is_not(None))
                                    .order_by(KnowledgeSource.next_sync_at).limit(8))]
    return {
        "sources": {"total": total, "active": active, "inactive": total - active},
        "indexed_documents": indexed,
        "coverage": {"by_language": {(k or "unknown"): v for k, v in by_lang.items()},
                     "by_category": by_cat, "by_authority": {str(k): v for k, v in by_authority.items()},
                     "languages_without_content": [l for l in LANGUAGES if not by_lang.get(l)]},
        "sync": {"last": last_sync, "next": next_sync, "failed_last_7_days": failed_runs,
                 "sources_failing": failing_sources, "upcoming": upcoming, "jobs": {k.value: v for k, v in jobs.items()}},
        "expired_documents": expired, "expiring_30_days": expiring,
        "open_conflicts": open_conflicts,
        "pending_approvals": {"total": sum(pending.values()), **{k.value: v for k, v in pending.items()}},
        "open_errors": errors, "stale_translations": stale_tr,
        "rules": {k.value: v for k, v in rules.items()},
        "outdated_sources": outdated,
        "knowledge_gaps": {"open": open_gaps, "failed_7_days": failed_7d, "live_lookup_7_days": live_7d, "top": [{"id": g.id, "question": g.question, "language": g.language,
                                                       "occurrences": g.occurrences, "last_seen": g.last_seen}
                                                      for g in gaps]},
    }


# ------------------------------------------------------------------------------------------------ monitoring


@router.get("/api/admin/errors")
def errors(source_id: int | None = None, stage: str | None = None, resolved: bool = False, limit: int = 200,
           db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    stmt = select(ProcessingError, KnowledgeSource.name).outerjoin(KnowledgeSource).where(
        ProcessingError.resolved == resolved).order_by(ProcessingError.id.desc())
    if source_id:
        stmt = stmt.where(ProcessingError.source_id == source_id)
    if stage:
        stmt = stmt.where(ProcessingError.stage == stage)
    return [{"id": e.id, "source_id": e.source_id, "source": name, "stage": e.stage, "target": e.target,
             "message": e.message, "created_at": e.created_at, "resolved": e.resolved}
            for e, name in db.execute(stmt.limit(min(limit, 1000)))]


@router.post("/api/admin/errors/{eid}/resolve")
def resolve_error(eid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    e = db.get(ProcessingError, eid)
    if not e:
        raise HTTPException(404, "not found")
    e.resolved = True
    audit.record(db, p.actor, "error.resolved", "processing_error", e.id)
    db.commit()
    return {"ok": True}


@router.get("/api/admin/jobs")
def jobs(status: str | None = None, kind: str | None = None, source_id: int | None = None, limit: int = 100,
         db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    stmt = select(Job).order_by(Job.id.desc())
    if status:
        stmt = stmt.where(Job.status == status)
    if kind:
        stmt = stmt.where(Job.kind == kind)
    if source_id:
        stmt = stmt.where(Job.source_id == source_id)
    return [{"id": j.id, "kind": j.kind, "source_id": j.source_id, "status": j.status.value, "attempts": j.attempts,
             "error": j.error, "result": j.result, "requested_by": j.requested_by, "created_at": j.created_at,
             "started_at": j.started_at, "finished_at": j.finished_at}
            for j in db.scalars(stmt.limit(min(limit, 500)))]


@router.get("/api/admin/health")
def health(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    s = get_settings()
    llm = "disabled"
    if s.llm_enabled:
        try:
            get_llm().chat([{"role": "user", "content": "ping"}], max_tokens=1)
            llm = "ok"
        except LLMUnavailable as e:
            llm = f"unavailable: {e}"[:300]
    from ...ai.embeddings import get_embedder
    try:
        get_embedder().embed(["ping"])
        emb = "ok"
    except Exception as e:  # noqa: BLE001
        emb = f"unavailable: {e}"[:300]
    from ...security.crypto import encryption_available
    last_job = db.scalar(select(func.max(Job.finished_at)))
    import time as _t

    from ...ai.local import LocalLLM
    backoff = max(0, round(LocalLLM._down_until - _t.monotonic()))
    return {"database": "ok", "llm": llm, "llm_background_backoff_s": backoff, "llm_endpoint": s.llm_base_url, "embeddings": emb,
            "embedding_model": s.embedding_model, "encryption": encryption_available(),
            "antivirus": "clamav" if s.clamd_host else "builtin checks only", "last_job_finished": last_job}


# ------------------------------------------------------------------------------------------------ gaps


@router.get("/api/admin/gaps")
def gaps(status: str = "open", limit: int = 200, db: Session = Depends(get_db),
         p: Principal = Depends(require("dashboard.read"))):
    return [{"id": g.id, "question": g.question, "language": g.language, "category": g.category,
             "occurrences": g.occurrences, "best_score": g.best_score, "reported_by": g.reported_by,
             "status": g.status, "first_seen": g.first_seen, "last_seen": g.last_seen}
            for g in db.scalars(select(KnowledgeGap).where(KnowledgeGap.status == status)
                                .order_by(KnowledgeGap.occurrences.desc(), KnowledgeGap.last_seen.desc())
                                .limit(min(limit, 1000)))]


class GapPatch(BaseModel):
    status: str = Field(pattern="^(open|addressed|dismissed)$")


@router.patch("/api/admin/gaps/{gid}")
def patch_gap(gid: int, body: GapPatch, db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    g = db.get(KnowledgeGap, gid)
    if not g:
        raise HTTPException(404, "not found")
    g.status = body.status
    audit.record(db, p.actor, "gap.updated", "knowledge_gap", g.id, status=body.status)
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------------------------------------ audit


@router.get("/api/admin/audit")
def audit_log(action: str | None = None, actor: str | None = None, entity_type: str | None = None,
              entity_id: str | None = None, before_id: int | None = None, limit: int = 100,
              db: Session = Depends(get_db), p: Principal = Depends(require("audit.read"))):
    stmt = select(AuditLog).order_by(AuditLog.id.desc())
    if action:
        stmt = stmt.where(AuditLog.action.ilike(f"{action}%"))
    if actor:
        stmt = stmt.where(AuditLog.actor.ilike(f"%{actor}%"))
    if entity_type:
        stmt = stmt.where(AuditLog.entity_type == entity_type)
    if entity_id:
        stmt = stmt.where(AuditLog.entity_id == entity_id)
    if before_id:
        stmt = stmt.where(AuditLog.id < before_id)
    return [{"id": a.id, "ts": a.ts, "actor": a.actor, "action": a.action, "entity_type": a.entity_type,
             "entity_id": a.entity_id, "details": a.details}
            for a in db.scalars(stmt.limit(min(limit, 500)))]


@router.get("/api/admin/audit/verify")
def audit_verify(db: Session = Depends(get_db), p: Principal = Depends(require("audit.read"))):
    return audit.verify_chain(db)


# ------------------------------------------------------------------------------------------------ test lab


class TestIn(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    source_id: int | None = None
    include_pending: bool = True
    collections: list[str] | None = None


@router.post("/api/admin/test/answer")
def test_answer(body: TestIn, db: Session = Depends(get_db), p: Principal = Depends(require("test.answer"))):
    """Answer a question; with a source_id, compare answers with and without that source."""
    if body.source_id:
        if not db.get(KnowledgeSource, body.source_id):
            raise HTTPException(404, "source not found")
        res = retrieval.source_impact(db, body.question, body.source_id, include_pending=body.include_pending)
    else:
        res = retrieval.answer(db, body.question, collections=body.collections, use_cache=False, caller="test-lab",
                               record_gaps=False)
    audit.record(db, p.actor, "test.answer", "source", body.source_id, question=body.question[:300])
    db.commit()
    return res


@router.post("/api/admin/test/retrieve")
def test_retrieve(body: TestIn, db: Session = Depends(get_db), p: Principal = Depends(require("test.answer"))):
    hits = retrieval.retrieve(db, body.question, collections=body.collections,
                              include_pending_source_id=body.source_id if body.include_pending else None)
    return [h.__dict__ for h in hits]


# ------------------------------------------------------------------------------------------------ users


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=120, pattern=r"^[A-Za-z0-9_.@-]+$")
    display_name: str = ""
    role: Role
    password: str = Field(min_length=12)


class UserPatch(BaseModel):
    display_name: str | None = None
    role: Role | None = None
    active: bool | None = None
    password: str | None = Field(None, min_length=12)


def _user_out(u: User) -> dict:
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role.value,
            "active": u.active, "created_at": u.created_at}


@router.get("/api/admin/users")
def users(db: Session = Depends(get_db), p: Principal = Depends(require("users.manage"))):
    return [_user_out(u) for u in db.scalars(select(User).order_by(User.username))]


@router.post("/api/admin/users", status_code=201)
def create_user(body: UserIn, db: Session = Depends(get_db), p: Principal = Depends(require("users.manage"))):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "username exists")
    u = User(username=body.username, display_name=body.display_name, role=body.role,
             password_hash=hash_password(body.password))
    db.add(u)
    db.flush()
    audit.record(db, p.actor, "user.created", "user", u.id, username=u.username, role=u.role.value)
    db.commit()
    return _user_out(u)


@router.patch("/api/admin/users/{uid}")
def patch_user(uid: int, body: UserPatch, db: Session = Depends(get_db), p: Principal = Depends(require("users.manage"))):
    u = db.get(User, uid)
    if not u:
        raise HTTPException(404, "not found")
    if u.id == p.id and (body.active is False or (body.role and body.role != Role.admin)):
        raise HTTPException(409, "you cannot disable or demote yourself")
    ch = body.model_dump(exclude_unset=True)
    if "password" in ch:
        u.password_hash = hash_password(ch.pop("password"))
        ch["password"] = "changed"
    for k, v in ch.items():
        if k != "password":
            setattr(u, k, v)
    audit.record(db, p.actor, "user.updated", "user", u.id, changes={k: str(v) for k, v in ch.items()})
    db.commit()
    return _user_out(u)


# ------------------------------------------------------------------------------------------------ collections


class CollectionIn(BaseModel):
    key: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9_-]+$")
    name: str
    description: str = ""
    visibility: Visibility = Visibility.public


@router.get("/api/admin/collections")
def collections(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    counts = dict(db.execute(select(KnowledgeSource.collection_id, func.count()).where(
        KnowledgeSource.removed_at.is_(None)).group_by(KnowledgeSource.collection_id)).all())
    return [{"id": c.id, "key": c.key, "name": c.name, "description": c.description,
             "visibility": c.visibility.value, "sources": counts.get(c.id, 0)}
            for c in db.scalars(select(Collection).order_by(Collection.key))]


@router.post("/api/admin/collections", status_code=201)
def create_collection(body: CollectionIn, db: Session = Depends(get_db),
                      p: Principal = Depends(require("collections.manage"))):
    if db.scalar(select(Collection).where(Collection.key == body.key)):
        raise HTTPException(409, "collection exists")
    c = Collection(**body.model_dump())
    db.add(c)
    db.flush()
    audit.record(db, p.actor, "collection.created", "collection", c.id, key=c.key, visibility=c.visibility.value)
    db.commit()
    return {"id": c.id, "key": c.key}


# ------------------------------------------------------------------------------------------------ API clients


class ClientIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    collections: list[str]


@router.get("/api/admin/clients")
def clients(db: Session = Depends(get_db), p: Principal = Depends(require("clients.manage"))):
    return [{"id": c.id, "name": c.name, "key_prefix": c.key_prefix, "collections": c.collections,
             "active": c.active, "created_at": c.created_at}
            for c in db.scalars(select(ApiClient).order_by(ApiClient.name))]


@router.post("/api/admin/clients", status_code=201)
def create_client(body: ClientIn, db: Session = Depends(get_db), p: Principal = Depends(require("clients.manage"))):
    known = set(db.scalars(select(Collection.key)))
    if not body.collections or set(body.collections) - known:
        raise HTTPException(422, f"collections must be a non-empty subset of {sorted(known)}")
    if db.scalar(select(ApiClient).where(ApiClient.name == body.name)):
        raise HTTPException(409, "client exists")
    full, prefix, hashed = new_api_key()
    c = ApiClient(name=body.name, key_prefix=prefix, key_hash=hashed, collections=body.collections)
    db.add(c)
    db.flush()
    audit.record(db, p.actor, "client.created", "api_client", c.id, name=c.name, collections=c.collections)
    db.commit()
    return {"id": c.id, "name": c.name, "api_key": full, "note": "shown once; store it in the consuming application"}


@router.post("/api/admin/clients/{cid}/revoke")
def revoke_client(cid: int, db: Session = Depends(get_db), p: Principal = Depends(require("clients.manage"))):
    c = db.get(ApiClient, cid)
    if not c:
        raise HTTPException(404, "not found")
    c.active = False
    audit.record(db, p.actor, "client.revoked", "api_client", c.id)
    db.commit()
    return {"ok": True}



# ------------------------------------------------------------------------------------------------ assistant settings


@router.get("/api/admin/settings/{key}")
def get_setting(key: str, db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    from ... import appsettings
    if key not in appsettings.DEFAULTS:
        raise HTTPException(404, "unknown setting")
    from ...appsettings import AppSetting
    row = db.get(AppSetting, key)
    return {"key": key, "value": appsettings.public_view(key, appsettings.get(key, db)), "updated_by": row.updated_by if row else None,
            "updated_at": row.updated_at if row else None, "icons": appsettings.ICONS, "colors": appsettings.COLORS,
            "languages": LANGUAGES}


@router.put("/api/admin/settings/{key}")
def put_setting(key: str, body: dict, db: Session = Depends(get_db),
                p: Principal = Depends(require("collections.manage"))):
    from ... import appsettings
    if key not in appsettings.DEFAULTS:
        raise HTTPException(404, "unknown setting")
    from ...ai.local import ExternalAIRefused
    try:
        value = appsettings.put(db, key, body, p.actor)
    except (ValueError, KeyError, ExternalAIRefused) as e:
        raise HTTPException(422, str(e)) from e
    value = appsettings.public_view(key, value)
    audit.record(db, p.actor, "settings.updated", "setting", key, value=value)
    db.commit()
    return {"key": key, "value": value}


@router.delete("/api/admin/settings/{key}")
def reset_setting(key: str, db: Session = Depends(get_db), p: Principal = Depends(require("collections.manage"))):
    from ... import appsettings
    if key not in appsettings.DEFAULTS:
        raise HTTPException(404, "unknown setting")
    value = appsettings.reset(db, key)
    audit.record(db, p.actor, "settings.reset", "setting", key)
    db.commit()
    return {"key": key, "value": appsettings.public_view(key, value)}


@router.get("/api/admin/ai/models")
def ai_models(p: Principal = Depends(require("dashboard.read"))):
    """Models the local model server offers (OpenAI-compatible /v1/models), and what Amigo uses now."""
    import httpx

    from ...ai.local import get_llm
    s = get_settings()
    llm = get_llm()
    out = {"active": {"base_url": llm.base_url, "model": llm.model}, "defaults": {"base_url": s.llm_base_url,
           "model": s.llm_model}, "embedding": {"model": s.embedding_model, "dim": s.embedding_dim},
           "available": [], "error": None}
    try:
        r = httpx.get(f"{llm.base_url}/models", timeout=5)
        r.raise_for_status()
        out["available"] = [{"id": m.get("id"), "status": (m.get("status") or {}).get("value")}
                            for m in r.json().get("data", [])]
    except (httpx.HTTPError, ValueError) as e:
        out["error"] = str(e)[:300]
    return out


@router.get("/api/admin/voice/status")
def voice_status(p: Principal = Depends(require("dashboard.read"))):
    """Which voice speaks each language now (first in the chain), and the ElevenLabs configuration (no key)."""
    from ... import speech
    from ...speech.tts import eleven_config

    c = eleven_config()
    return {"active": {lang: [x.name for x in speech.tts_chain(lang)] for lang in speech.LANGUAGES},
            "elevenlabs": {"enabled": c["enabled"], "key_set": bool(c["api_key"]), "model": c["model"],
                           "voice_id": c["voice_id"], "languages": c["languages"]}}


@router.post("/api/admin/voice/test")
def voice_test(body: dict, p: Principal = Depends(require("collections.manage"))):
    """Synthesize a short sentence with ElevenLabs only (no fallback) to check the key, model and voice."""
    import time as _t

    from ...speech import SpeechError
    from ...speech.tts import ElevenLabsTTS

    lang = body.get("language") if body.get("language") in LANGUAGES else "en"
    text = {"he": "שלום, אני אמיגו.", "en": "Hi, I'm Amigo.", "fr": "Bonjour, je suis Amigo.",
            "es": "Hola, soy Amigo.", "ru": "Привет, я Амиго.", "am": "ሰላም፣ እኔ አሚጎ ነኝ።"}[lang]
    t = ElevenLabsTTS()
    ok, why = t.available()
    if not ok:
        return {"ok": False, "language": lang, "error": why}
    start = _t.monotonic()
    try:
        audio = t.synthesize(text, lang)
    except SpeechError as e:
        return {"ok": False, "language": lang, "error": str(e)[:300]}
    return {"ok": True, "language": lang, "bytes": len(audio), "seconds": round(_t.monotonic() - start, 2)}


PERSONA_PROMPT = """You configure the voice of AMIGO, the friendly voice assistant of Netanya municipality for new immigrants.
The administrator describes the avatar's character. Choose the best matching voice from the list (by its labels and
description) and ElevenLabs voice settings:
- stability 0-1 (lower = more expressive and emotional, higher = calmer and more consistent),
- similarity_boost 0-1 (how closely to keep the original voice; 0.6-0.85 is usual),
- style 0-1 (style exaggeration; keep 0-0.4 for clear speech),
- speed 0.7-1.2 (1 = normal; immigrants learning the language often need 0.9-1.0).
The voice will speak Hebrew, English, French, Spanish, Russian and Amharic, so prefer multilingual-friendly voices
with a neutral accent unless the description asks otherwise. Never choose a voice that imitates a real person.
Answer with JSON only: {"voice_id": "...", "stability": 0.5, "similarity_boost": 0.75, "style": 0.2, "speed": 1.0,
"use_speaker_boost": true, "reason": "one sentence in English"}"""


_TRAITS = {
    "gender": {"female": r"\b(female|woman|women|lady|girl|she|her)\b|אישה|נשי|בחורה|ילדה|женщ|девуш|femme|mujer",
               "male": r"\b(male|man|men|gentleman|guy|boy|he|his)\b|גבר|גברי|בחור|мужч|парень|homme|hombre"},
    "age": {"middle_aged": r"middle[- ]?aged?|\b(4\d|5\d)s?\b|mature|בגיל העמידה|מבוגרת?|среднего возраста|d'âge mûr|mediana edad",
            "old": r"\b(old|elderly|senior|grand(mother|father|ma|pa))\b|\b(6\d|7\d)s?\b|קשיש|סבתא|סבא|пожил",
            "young": r"\b(young|youthful|teen|20s|twenties|30s)\b|צעיר|молод|jeune|joven"},
}


def _filter_voices(voices: list[dict], desc: str) -> list[dict]:
    """Keep the voices whose labels match the gender and age the description asks for (when any match): the local
    model reads labels unreliably, so the hard traits are filtered here and the model only chooses among them."""
    import re as _re
    d = desc.lower()
    out = voices
    for trait, options in _TRAITS.items():
        wanted = [k for k, rx in options.items() if _re.search(rx, d)]
        if len(wanted) == 1:
            match = [v for v in out if (v["labels"].get(trait) or "").replace("-", "_") == wanted[0]]
            if match:
                out = match
    return out


@router.post("/api/admin/voice/persona")
def voice_persona(body: dict, p: Principal = Depends(require("collections.manage"))):
    """The local AI turns the avatar's described character into an ElevenLabs voice and voice settings (a proposal;
    the administrator previews it and saves)."""
    import json as _json

    from ... import appsettings
    from ...ai.local import LLMUnavailable, get_llm
    from ...speech import SpeechError
    from ...speech.tts import eleven_voices

    desc = str(body.get("description") or "").strip()
    if not 10 <= len(desc) <= 1500:
        raise HTTPException(422, "describe the avatar in 10-1500 characters")
    try:
        voices = eleven_voices()
    except SpeechError as e:
        raise HTTPException(409, str(e)) from e
    if not voices:
        raise HTTPException(409, "the ElevenLabs account has no voices")
    voices = _filter_voices(voices, desc)
    catalog = [{"voice_id": v["voice_id"], "name": v["name"], **v["labels"],
                **({"about": v["description"]} if v["description"] else {})} for v in voices[:80]]
    try:
        out = get_llm().chat_json([{"role": "system", "content": PERSONA_PROMPT},
                                   {"role": "user", "content": f"Avatar character:\n{desc}\n\nVoices:\n"
                                    + _json.dumps(catalog, ensure_ascii=False)}],
                                  max_tokens=300, temperature=0.0, interactive=True)
    except LLMUnavailable as e:
        raise HTTPException(503, f"local AI unavailable: {e}") from e
    if not isinstance(out, dict):
        raise HTTPException(502, "the local AI did not return a proposal")
    ids = {v["voice_id"]: v for v in voices}
    vid = out.get("voice_id") if out.get("voice_id") in ids else None
    if vid is None:  # the model invented an id: fall back to the closest name match, else the first voice
        name = str(out.get("voice_id") or out.get("name") or "").lower()
        vid = next((v["voice_id"] for v in voices if v["name"] and v["name"].lower() in name), voices[0]["voice_id"])
    return {"voice_id": vid, "voice": ids[vid], "voice_settings": appsettings.clean_voice_settings(out),
            "reason": str(out.get("reason") or "")[:600], "persona": desc}


@router.post("/api/admin/voice/preview")
def voice_preview(body: dict, p: Principal = Depends(require("collections.manage"))):
    """A short sample in a proposed ElevenLabs voice and settings (OGG), before saving."""
    from ... import appsettings
    from ...speech import SpeechError
    from ...speech.tts import ElevenLabsTTS, eleven_config

    lang = body.get("language") if body.get("language") in LANGUAGES else "he"
    text = {"he": "שלום! אני אמיגו, ואני כאן כדי לעזור לכם בכל שאלה על החיים בנתניה.",
            "en": "Hi! I'm Amigo, and I'm here to help you with anything about life in Netanya.",
            "fr": "Bonjour ! Je suis Amigo, et je suis là pour vous aider pour tout ce qui concerne la vie à Netanya.",
            "es": "¡Hola! Soy Amigo y estoy aquí para ayudarte con todo sobre la vida en Netanya.",
            "ru": "Привет! Я Амиго, и я помогу вам во всём, что касается жизни в Нетании.",
            "am": "ሰላም! እኔ አሚጎ ነኝ፣ ስለ ናታንያ ኑሮ ማንኛውንም ነገር ልረዳችሁ እዚህ ነኝ።"}[lang]
    vid = str(body.get("voice_id") or "") or eleven_config()["voice_id"]
    t = ElevenLabsTTS()
    ok, why = t.available()
    if not ok:
        raise HTTPException(409, why)
    vs = appsettings.clean_voice_settings(body.get("voice_settings") or {})
    try:
        audio = t.synthesize_with(text, lang, vid, vs or None)
    except SpeechError as e:
        raise HTTPException(409, str(e)) from e
    return Response(audio, media_type="audio/ogg", headers={"Cache-Control": "no-store"})


@router.get("/api/admin/knowledge/health")
def knowledge_health(db: Session = Depends(get_db), p: Principal = Depends(require("dashboard.read"))):
    """Per source: freshness (last successful sync vs. its interval), indexed documents, open errors."""
    now = datetime.now(timezone.utc)
    out = []
    for s in db.scalars(select(KnowledgeSource).where(KnowledgeSource.removed_at.is_(None)).order_by(KnowledgeSource.id)):
        last_ok = db.scalar(select(func.max(SyncRun.finished_at)).where(SyncRun.source_id == s.id,
                                                                        SyncRun.status.in_(["ok", "partial"])))
        docs = db.scalar(select(func.count()).select_from(Document).where(Document.source_id == s.id,
                                                                          Document.status == DocStatus.active))
        indexed = db.scalar(select(func.count(func.distinct(Chunk.document_id))).where(Chunk.source_id == s.id,
                                                                                       Chunk.active))
        errors = db.scalar(select(func.count()).select_from(ProcessingError).where(
            ProcessingError.source_id == s.id, ~ProcessingError.resolved))
        age_h = round((now - last_ok).total_seconds() / 3600, 1) if last_ok else None
        interval_h = (s.sync_interval_minutes or 0) / 60 or None
        if not s.enabled:
            state = "disabled"
        elif last_ok is None:
            state = "never_synced" if s.status.value not in ("queued", "syncing") else s.status.value
        elif interval_h and age_h > 2 * interval_h:
            state = "stale"
        elif errors:
            state = "errors"
        else:
            state = "fresh"
        out.append({"id": s.id, "name": s.name, "type": s.type.value, "authority_level": s.authority_level,
                    "enabled": s.enabled, "status": s.status.value, "state": state, "last_success": last_ok,
                    "age_hours": age_h, "interval_hours": interval_h, "next_sync_at": s.next_sync_at,
                    "documents_active": docs, "documents_indexed": indexed, "open_errors": errors})
    return out
