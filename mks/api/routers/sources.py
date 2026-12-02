"""Knowledge sources: CRUD, enable/disable/remove, sync, uploads, preview."""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import audit
from ...ai import language as lang_ai
from ...ai.rules import candidate_sentences
from ...config import get_settings
from ...connectors.base import ConfigError, Item, ItemError, SyncContext
from ...connectors.registry import get_connector
from ...db import get_db
from ...extract import ExtractionError, by_filename
from ...lifecycle import enable, enqueue, take_offline
from ...models import (
    AUTHORITY_LEVELS, LANGUAGES, Chunk, Collection, Document, DocStatus, KnowledgeSource, ProcessingError,
    SourceStatus, SourceType, StoredFile, SyncRun, Visibility,
)
from ...security import injection, malware
from ...security.auth import Principal, require
from ...security.crypto import EncryptionUnavailable, encrypt_bytes, encrypt_json
from ...security.ssrf import UnsafeURL

router = APIRouter(prefix="/api/admin/sources", tags=["sources"])


class SourceIn(BaseModel):
    name: str = Field(min_length=2, max_length=300)
    description: str = ""
    type: SourceType
    config: dict = {}
    collection: str = "public"
    categories: list[str] = []
    languages: list[str] = []
    authority_level: int = Field(6, ge=1, le=6)
    jurisdiction: str = "municipal"
    confidential: bool = False
    enabled: bool = True
    approval_policy: str = "significant"
    sync_interval_minutes: int | None = Field(None, ge=15, le=60 * 24 * 90)
    valid_from: date | None = None
    valid_until: date | None = None
    secrets: dict | None = None  # write-only

    @field_validator("languages")
    @classmethod
    def _langs(cls, v):
        bad = [x for x in v if x not in LANGUAGES]
        if bad:
            raise ValueError(f"unsupported languages {bad}; supported: {list(LANGUAGES)}")
        return v

    @field_validator("approval_policy")
    @classmethod
    def _policy(cls, v):
        if v not in ("significant", "all", "none"):
            raise ValueError("approval_policy must be significant, all or none")
        return v


class SourcePatch(BaseModel):
    name: str | None = None
    description: str | None = None
    config: dict | None = None
    collection: str | None = None
    categories: list[str] | None = None
    languages: list[str] | None = None
    authority_level: int | None = Field(None, ge=1, le=6)
    jurisdiction: str | None = None
    approval_policy: str | None = None
    sync_interval_minutes: int | None = Field(None, ge=0, le=60 * 24 * 90)  # 0 = manual only
    valid_from: date | None = None
    valid_until: date | None = None
    secrets: dict | None = None


def source_out(db: Session, s: KnowledgeSource) -> dict:
    counts = dict(db.execute(select(Document.status, func.count()).where(Document.source_id == s.id)
                             .group_by(Document.status)).all())
    return {
        "id": s.id, "name": s.name, "description": s.description, "type": s.type.value, "config": s.config,
        "has_secrets": s.secrets_encrypted is not None, "collection": s.collection.key,
        "collection_visibility": s.collection.visibility.value, "categories": s.categories,
        "languages": s.languages, "authority_level": s.authority_level,
        "authority": AUTHORITY_LEVELS[s.authority_level], "jurisdiction": s.jurisdiction,
        "confidential": s.confidential, "enabled": s.enabled, "status": s.status.value,
        "approval_policy": s.approval_policy, "sync_interval_minutes": s.sync_interval_minutes,
        "last_sync_at": s.last_sync_at, "last_sync_status": s.last_sync_status, "next_sync_at": s.next_sync_at,
        "valid_from": s.valid_from, "valid_until": s.valid_until, "created_by": s.created_by,
        "created_at": s.created_at, "updated_at": s.updated_at, "removed_at": s.removed_at,
        "documents": {k.value: v for k, v in counts.items()},
        "open_errors": db.scalar(select(func.count()).select_from(ProcessingError)
                                 .where(ProcessingError.source_id == s.id, ~ProcessingError.resolved)),
    }


def _get(db: Session, sid: int, p: Principal | None = None) -> KnowledgeSource:
    s = db.get(KnowledgeSource, sid)
    if s is None:
        raise HTTPException(404, "source not found")
    if p is not None and s.collection.visibility == Visibility.restricted and not p.can("content.restricted") \
            and not p.can("sources.write"):
        raise HTTPException(403, "restricted collection")
    return s


def _collection(db: Session, key: str) -> Collection:
    c = db.scalar(select(Collection).where(Collection.key == key))
    if c is None:
        raise HTTPException(422, f"unknown collection '{key}'")
    return c


# settings every source type has, read by the ingestion pipeline rather than by the connector
PIPELINE_KEYS = {"rules_extraction": ("llm", "heuristic", "card", "off"), "rules_max_per_document": None}


def _validate_config(t: SourceType, config: dict) -> dict:
    try:
        out = get_connector(t).validate_config(dict(config))
    except (ConfigError, UnsafeURL, ValueError) as e:
        raise HTTPException(422, f"invalid configuration: {e}") from e
    for key, allowed in PIPELINE_KEYS.items():
        if key not in config:
            continue
        v = config[key]
        if allowed and v not in allowed:
            raise HTTPException(422, f"invalid configuration: {key} must be one of {', '.join(allowed)}")
        if key == "rules_max_per_document":
            try:
                v = max(0, min(50, int(v)))
            except (TypeError, ValueError) as e:
                raise HTTPException(422, f"invalid configuration: {key} must be a number") from e
        out[key] = v
    return out


@router.get("")
def list_sources(include_removed: bool = False, type: SourceType | None = None, enabled: bool | None = None,
                 q: str | None = None, db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    stmt = select(KnowledgeSource).order_by(KnowledgeSource.name)
    if not include_removed:
        stmt = stmt.where(KnowledgeSource.removed_at.is_(None))
    if type:
        stmt = stmt.where(KnowledgeSource.type == type)
    if enabled is not None:
        stmt = stmt.where(KnowledgeSource.enabled == enabled)
    if q:
        stmt = stmt.where(KnowledgeSource.name.ilike(f"%{q}%"))
    return [source_out(db, s) for s in db.scalars(stmt)]


@router.post("", status_code=201)
def create_source(body: SourceIn, db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    coll = _collection(db, body.collection)
    if coll.visibility == Visibility.restricted and not p.can("content.restricted"):
        raise HTTPException(403, "only administrators may add sources to restricted collections")
    if body.valid_from and body.valid_until and body.valid_until < body.valid_from:
        raise HTTPException(422, "valid_until is before valid_from")
    config = _validate_config(body.type, body.config)
    s = KnowledgeSource(name=body.name, description=body.description, type=body.type, config=config,
                        collection_id=coll.id, categories=body.categories, languages=body.languages,
                        authority_level=body.authority_level, jurisdiction=body.jurisdiction,
                        confidential=body.confidential, enabled=body.enabled, approval_policy=body.approval_policy,
                        sync_interval_minutes=body.sync_interval_minutes or None, valid_from=body.valid_from,
                        valid_until=body.valid_until, created_by=p.name)
    try:
        if body.confidential:
            encrypt_bytes(b"probe")
        if body.secrets:
            s.secrets_encrypted = encrypt_json(body.secrets)
    except EncryptionUnavailable as e:
        raise HTTPException(422, str(e)) from e
    db.add(s)
    db.flush()
    audit.record(db, p.actor, "source.created", "source", s.id, name=s.name, type=s.type.value,
                 authority=s.authority_level, collection=coll.key, config=config)
    if s.enabled and s.type not in (SourceType.files,):
        enqueue(db, "sync_source", {"trigger": "created"}, source_id=s.id, requested_by=p.actor)
        s.status = SourceStatus.queued
    db.commit()
    db.refresh(s)
    return source_out(db, s)


@router.get("/{sid}")
def get_source(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    return source_out(db, _get(db, sid, p))


@router.patch("/{sid}")
def update_source(sid: int, body: SourcePatch, db: Session = Depends(get_db),
                  p: Principal = Depends(require("sources.write"))):
    s = _get(db, sid, p)
    if s.removed_at:
        raise HTTPException(409, "source was removed")
    changes = body.model_dump(exclude_unset=True)
    secrets = changes.pop("secrets", None)
    if "config" in changes:
        changes["config"] = _validate_config(s.type, changes["config"])
    if "collection" in changes:
        coll = _collection(db, changes.pop("collection"))
        s.collection_id = coll.id
        db.execute(Chunk.__table__.update().where(Chunk.source_id == s.id).values(collection_id=coll.id))
    if "approval_policy" in changes and changes["approval_policy"] not in ("significant", "all", "none"):
        raise HTTPException(422, "invalid approval_policy")
    if "languages" in changes and any(x not in LANGUAGES for x in changes["languages"]):
        raise HTTPException(422, "unsupported language")
    if "sync_interval_minutes" in changes:
        changes["sync_interval_minutes"] = changes["sync_interval_minutes"] or None
        s.next_sync_at = (datetime.now(timezone.utc) + timedelta(minutes=changes["sync_interval_minutes"])) \
            if changes["sync_interval_minutes"] else None
    before = {k: getattr(s, k) for k in changes}
    for k, v in changes.items():
        setattr(s, k, v)
    if secrets is not None:
        s.secrets_encrypted = encrypt_json(secrets) if secrets else None
    from ...content import invalidate_cache
    if {"authority_level", "valid_from", "valid_until", "collection_id"} & set(changes):
        invalidate_cache(db, source_ids=[s.id])
    if "valid_until" in changes:
        db.execute(Document.__table__.update().where(Document.source_id == s.id, Document.original_id.is_(None))
                   .values(expires_at=changes["valid_until"]))
    audit.record(db, p.actor, "source.updated", "source", s.id,
                 changes={k: [str(before[k]), str(v)] for k, v in changes.items()},
                 secrets_changed=secrets is not None)
    db.commit()
    return source_out(db, s)


@router.post("/{sid}/enable")
def enable_source(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    s = _get(db, sid, p)
    try:
        n = enable(db, s, p.actor)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"ok": True, "chunks_reactivated": n, "source": source_out(db, s)}


@router.post("/{sid}/disable")
def disable_source(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    s = _get(db, sid, p)
    res = take_offline(db, s, p.actor, remove=False)
    db.commit()
    return {"ok": True, **res, "source": source_out(db, s)}


@router.delete("/{sid}")
def remove_source(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.remove"))):
    s = _get(db, sid, p)
    if s.removed_at:
        raise HTTPException(409, "already removed")
    res = take_offline(db, s, p.actor, remove=True)
    db.commit()
    return {"ok": True, **res}


@router.post("/{sid}/sync")
def sync_now(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.sync"))):
    s = _get(db, sid, p)
    if s.removed_at or not s.enabled:
        raise HTTPException(409, "enable the source before synchronizing")
    job = enqueue(db, "sync_source", {"trigger": "manual"}, source_id=s.id, requested_by=p.actor)
    s.status = SourceStatus.queued
    audit.record(db, p.actor, "source.sync_requested", "source", s.id, job=job.id)
    db.commit()
    return {"job_id": job.id}


@router.post("/{sid}/reindex")
def reindex(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.sync"))):
    """Recompute embeddings for the source's indexed content (background job)."""
    s = _get(db, sid, p)
    if s.removed_at:
        raise HTTPException(409, "source was removed")
    job = enqueue(db, "reindex_source", {}, source_id=s.id, requested_by=p.actor)
    audit.record(db, p.actor, "source.reindex_requested", "source", s.id, job=job.id)
    db.commit()
    return {"job_id": job.id}


@router.get("/{sid}/runs")
def runs(sid: int, limit: int = 30, db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    _get(db, sid, p)
    return [{"id": r.id, "trigger": r.trigger, "status": r.status, "stats": r.stats, "started_at": r.started_at,
             "finished_at": r.finished_at}
            for r in db.scalars(select(SyncRun).where(SyncRun.source_id == sid).order_by(SyncRun.id.desc()).limit(limit))]


@router.get("/{sid}/documents")
def documents(sid: int, status: DocStatus | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(require("sources.read"))):
    _get(db, sid, p)
    stmt = select(Document).where(Document.source_id == sid).order_by(Document.title)
    if status:
        stmt = stmt.where(Document.status == status)
    return [{"id": d.id, "title": d.title, "url": d.url, "external_id": d.external_id, "language": d.language,
             "status": d.status.value, "original_id": d.original_id, "translation_stale": d.translation_stale,
             "duplicate_of_id": d.duplicate_of_id, "effective_date": d.effective_date, "expires_at": d.expires_at,
             "injection_flagged": d.injection_flagged, "updated_at": d.updated_at}
            for d in db.scalars(stmt.limit(2000))]


# ------------------------------------------------------------------------------------------------ uploads


@router.get("/{sid}/files")
def files(sid: int, db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    _get(db, sid, p)
    return [{"id": f.id, "filename": f.filename, "size": f.size, "sha256": f.sha256, "scan_status": f.scan_status,
             "scan_detail": f.scan_detail, "encrypted": f.encrypted, "uploaded_by": f.uploaded_by,
             "created_at": f.created_at}
            for f in db.scalars(select(StoredFile).where(StoredFile.source_id == sid).order_by(StoredFile.id.desc()))]


@router.post("/{sid}/files")
async def upload(sid: int, files: list[UploadFile] = File(...), language: str | None = Form(None),
                 db: Session = Depends(get_db), p: Principal = Depends(require("sources.write"))):
    s = _get(db, sid, p)
    if s.type not in (SourceType.files, SourceType.internal_documents):
        raise HTTPException(409, "uploads are only for 'files' and 'internal_documents' sources")
    if s.removed_at:
        raise HTTPException(409, "source was removed")
    if language and language not in LANGUAGES:
        raise HTTPException(422, "unsupported language")
    st = get_settings()
    out, accepted = [], []
    folder = Path(st.storage_dir) / "files" / str(s.id)
    folder.mkdir(parents=True, exist_ok=True)
    for up in files[:100]:
        name = Path(up.filename or "upload").name[:300]
        data = await up.read(st.max_upload_bytes + 1)
        if len(data) > st.max_upload_bytes:
            out.append({"filename": name, "accepted": False, "reason": "file too large"})
            continue
        sha = hashlib.sha256(data).hexdigest()
        if db.scalar(select(StoredFile.id).where(StoredFile.source_id == s.id, StoredFile.sha256 == sha)):
            out.append({"filename": name, "accepted": False, "reason": "identical file already uploaded"})
            continue
        res = malware.scan(name, data)
        if not res.accepted:
            db.add(ProcessingError(source_id=s.id, stage="security", target=name, message=f"upload rejected: {res.detail}"))
            audit.record(db, p.actor, "file.rejected", "source", s.id, filename=name, sha256=sha, scan=res.detail)
            out.append({"filename": name, "accepted": False, "reason": res.detail, "scan_status": res.status})
            continue
        path = folder / f"{sha}.bin"
        try:
            path.write_bytes(encrypt_bytes(data) if s.confidential else data)
        except EncryptionUnavailable as e:
            raise HTTPException(422, str(e)) from e
        f = StoredFile(source_id=s.id, filename=name, content_type=up.content_type or "", size=len(data), sha256=sha,
                       path=str(path), encrypted=s.confidential, scan_status=res.status, scan_detail=res.detail,
                       language_hint=language, uploaded_by=p.name)
        db.add(f)
        db.flush()
        accepted.append(f.id)
        audit.record(db, p.actor, "file.uploaded", "source", s.id, file_id=f.id, filename=name, sha256=sha,
                     size=len(data), scan=res.detail)
        out.append({"filename": name, "accepted": True, "file_id": f.id, "scan": res.detail})
    job_id = None
    if accepted and s.enabled:
        job_id = enqueue(db, "sync_source", {"trigger": "upload", "file_ids": accepted}, source_id=s.id,
                         requested_by=p.actor).id
    db.commit()
    return {"files": out, "job_id": job_id}


@router.get("/{sid}/files/{fid}/preview")
def preview_file(sid: int, fid: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    from ...pipeline import read_stored_file

    _get(db, sid, p)
    f = db.get(StoredFile, fid)
    if not f or f.source_id != sid:
        raise HTTPException(404, "file not found")
    if f.scan_status != "clean":
        raise HTTPException(409, "file did not pass the malware scan")
    try:
        ex = by_filename(f.filename, read_stored_file(f))
    except ExtractionError as e:
        return {"ok": False, "error": str(e)}
    return _preview_out(Item(external_id=f"file:{f.id}", extracted=ex))


# ------------------------------------------------------------------------------------------------ preview


class PreviewIn(BaseModel):
    type: SourceType
    config: dict
    max_items: int = Field(3, ge=1, le=10)


def _preview_out(item: Item) -> dict:
    ex = item.extracted
    text = injection.sanitize(ex.text)
    return {"ok": True, "external_id": item.external_id, "url": item.url, "title": ex.title,
            "language": lang_ai.detect(text), "languages": lang_ai.detect_mixture(text), "chars": len(text),
            "text": text[:6000], "truncated": len(text) > 6000, "tables": ex.tables[:3], "meta": ex.meta,
            "injection_findings": injection.scan(text) + ex.hidden_findings,
            "eligibility_candidates": candidate_sentences(text, 10)}


@router.post("/preview")
def preview(body: PreviewIn, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    """Dry run: fetch and extract a few items from an (unsaved) configuration. Nothing is stored."""
    if body.type in (SourceType.files,):
        raise HTTPException(422, "upload files to a source, then preview them from its file list")
    config = _validate_config(body.type, body.config)
    if body.type == SourceType.website_section:
        config["max_pages"] = min(config["max_pages"], body.max_items)
    ctx = SyncContext(source_id=0, config=config, secrets={})
    items = []
    for res in get_connector(body.type).items(ctx):
        if isinstance(res, ItemError):
            items.append({"ok": False, "target": res.target, "stage": res.stage, "error": res.message})
        else:
            items.append(_preview_out(res))
        if len(items) >= body.max_items:
            break
    return {"items": items}
