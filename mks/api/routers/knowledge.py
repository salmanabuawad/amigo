"""Documents, versions, translations, approvals, eligibility rules and conflicts."""
from __future__ import annotations

import difflib
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ... import audit
from ...content import chunk_text as read_chunk, invalidate_cache, version_text
from ...db import get_db
from ...lifecycle import decide, enqueue, make_translation, resolve_conflict, restore_version
from ...models import (
    AUTHORITY_LEVELS, LANGUAGES, ApprovalKind, ApprovalRequest, ApprovalStatus, Chunk, Conflict, ConflictStatus,
    Document, DocumentVersion, EligibilityRule, KnowledgeSource, RuleStatus, Visibility,
)
from ...security.auth import Principal, require

router = APIRouter(prefix="/api/admin", tags=["knowledge"])


def _doc(db: Session, did: int, p: Principal) -> Document:
    d = db.get(Document, did)
    if d is None:
        raise HTTPException(404, "document not found")
    if d.source.collection.visibility == Visibility.restricted and not p.can("content.restricted"):
        raise HTTPException(403, "restricted collection")
    return d


def _version_out(v: DocumentVersion, with_text: bool = False) -> dict:
    out = {"id": v.id, "version_no": v.version_no, "title": v.title, "status": v.status.value,
           "content_hash": v.content_hash, "language": v.language, "change_ratio": v.change_ratio,
           "change_summary": v.change_summary, "injection_findings": v.injection_findings, "meta": v.meta,
           "restored_from_version": v.restored_from_version, "created_by": v.created_by, "created_at": v.created_at,
           "decided_by": v.decided_by, "decided_at": v.decided_at}
    if with_text:
        out["text"] = version_text(v)
        out["structured"] = v.structured
    return out


@router.get("/documents")
def search_documents(q: str | None = None, status: str | None = None, language: str | None = None,
                     stale_translations: bool = False, limit: int = 200, db: Session = Depends(get_db),
                     p: Principal = Depends(require("sources.read"))):
    stmt = select(Document, KnowledgeSource.name).join(KnowledgeSource).order_by(Document.updated_at.desc())
    if q:
        stmt = stmt.where(Document.title.ilike(f"%{q}%") | Document.url.ilike(f"%{q}%"))
    if status:
        stmt = stmt.where(Document.status == status)
    if language:
        stmt = stmt.where(Document.language == language)
    if stale_translations:
        stmt = stmt.where(Document.translation_stale)
    return [{"id": d.id, "title": d.title, "source_id": d.source_id, "source": sname, "language": d.language,
             "status": d.status.value, "url": d.url, "original_id": d.original_id,
             "translation_stale": d.translation_stale, "updated_at": d.updated_at, "expires_at": d.expires_at}
            for d, sname in db.execute(stmt.limit(min(limit, 1000)))]


@router.get("/documents/{did}")
def get_document(did: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    d = _doc(db, did, p)
    cur = db.get(DocumentVersion, d.current_version_id) if d.current_version_id else None
    latest = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == d.id)
                       .order_by(DocumentVersion.version_no.desc()).limit(1))
    translations = [{"id": t.id, "language": t.language, "status": t.status.value, "stale": t.translation_stale,
                     "of_version": t.translation_of_version_no}
                    for t in db.scalars(select(Document).where(Document.original_id == d.id))]
    chunks = db.scalar(select(func.count()).select_from(Chunk).where(Chunk.document_id == d.id, Chunk.active))
    rules = db.scalars(select(EligibilityRule).where(EligibilityRule.document_id == d.id)
                       .order_by(EligibilityRule.id.desc())).all()
    return {"id": d.id, "title": d.title, "url": d.url, "external_id": d.external_id, "status": d.status.value,
            "language": d.language, "source": {"id": d.source.id, "name": d.source.name,
                                               "authority_level": d.source.authority_level,
                                               "authority": AUTHORITY_LEVELS[d.source.authority_level]},
            "effective_date": d.effective_date, "expires_at": d.expires_at, "category": d.category,
            "original_id": d.original_id, "translation_stale": d.translation_stale,
            "duplicate_of_id": d.duplicate_of_id, "injection_flagged": d.injection_flagged,
            "active_chunks": chunks, "current_version": _version_out(cur, True) if cur else None,
            "latest_version": _version_out(latest, True) if latest and (not cur or latest.id != cur.id) else None,
            "translations": translations,
            "rules": [_rule_out(r) for r in rules]}


class DocPatch(BaseModel):
    effective_date: date | None = None
    expires_at: date | None = None
    category: str | None = None


@router.patch("/documents/{did}")
def patch_document(did: int, body: DocPatch, db: Session = Depends(get_db),
                   p: Principal = Depends(require("sources.write"))):
    d = _doc(db, did, p)
    changes = body.model_dump(exclude_unset=True)
    for k, v in changes.items():
        setattr(d, k, v)
    invalidate_cache(db, document_ids=[d.id])
    audit.record(db, p.actor, "document.updated", "document", d.id, changes={k: str(v) for k, v in changes.items()})
    db.commit()
    return {"ok": True}


@router.get("/documents/{did}/chunks")
def document_chunks(did: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    _doc(db, did, p)
    return [{"id": c.id, "ordinal": c.ordinal, "version_id": c.version_id, "active": c.active, "language": c.language,
             "injection_flagged": c.injection_flagged, "text": read_chunk(c)}
            for c in db.scalars(select(Chunk).where(Chunk.document_id == did).order_by(Chunk.version_id.desc(),
                                                                                         Chunk.ordinal))]


@router.get("/documents/{did}/versions")
def versions(did: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    _doc(db, did, p)
    return [_version_out(v) for v in db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == did)
                                               .order_by(DocumentVersion.version_no.desc()))]


@router.get("/documents/{did}/versions/{no}")
def version(did: int, no: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    _doc(db, did, p)
    v = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == did, DocumentVersion.version_no == no))
    if v is None:
        raise HTTPException(404, "version not found")
    return _version_out(v, True)


@router.get("/documents/{did}/diff")
def diff(did: int, a: int, b: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    _doc(db, did, p)
    va, vb = (db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == did,
                                                      DocumentVersion.version_no == n)) for n in (a, b))
    if not va or not vb:
        raise HTTPException(404, "version not found")
    lines = list(difflib.unified_diff(version_text(va).splitlines(), version_text(vb).splitlines(),
                                      f"v{a}", f"v{b}", lineterm="", n=2))
    return {"diff": lines[:4000]}


@router.post("/documents/{did}/versions/{no}/restore")
def restore(did: int, no: int, db: Session = Depends(get_db), p: Principal = Depends(require("versions.restore"))):
    d = _doc(db, did, p)
    try:
        v = restore_version(db, d, no, p.actor)
    except ValueError as e:
        raise HTTPException(404, str(e)) from e
    db.commit()
    return {"ok": True, "new_version": v.version_no}


class TranslationIn(BaseModel):
    language: str
    text: str | None = None  # human translation; omitted = local machine translation (background job)


@router.post("/documents/{did}/translations")
def translation(did: int, body: TranslationIn, db: Session = Depends(get_db),
                p: Principal = Depends(require("sources.write"))):
    d = _doc(db, did, p)
    if body.language not in LANGUAGES:
        raise HTTPException(422, "unsupported language")
    if body.text:
        try:
            t = make_translation(db, d.id, body.language, p.actor, text=body.text)
        except ValueError as e:
            raise HTTPException(409, str(e)) from e
        db.commit()
        return {"translation_document_id": t.id}
    job = enqueue(db, "translate", {"original_id": d.id, "language": body.language}, source_id=d.source_id,
                  requested_by=p.actor)
    db.commit()
    return {"job_id": job.id}


# ------------------------------------------------------------------------------------------------ approvals


@router.get("/approvals")
def approvals(status: ApprovalStatus = ApprovalStatus.pending, kind: ApprovalKind | None = None, limit: int = 200,
              db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    stmt = select(ApprovalRequest).where(ApprovalRequest.status == status).order_by(ApprovalRequest.id.desc())
    if kind:
        stmt = stmt.where(ApprovalRequest.kind == kind)
    names = dict(db.execute(select(KnowledgeSource.id, KnowledgeSource.name)).all())
    return [{"id": a.id, "kind": a.kind.value, "ref_id": a.ref_id, "title": a.title, "reasons": a.reasons,
             "source_id": a.source_id, "source": names.get(a.source_id), "document_id": a.document_id,
             "status": a.status.value, "created_at": a.created_at, "decided_by": a.decided_by,
             "decided_at": a.decided_at, "note": a.note}
            for a in db.scalars(stmt.limit(min(limit, 1000)))]


@router.get("/approvals/{aid}")
def approval_detail(aid: int, db: Session = Depends(get_db), p: Principal = Depends(require("content.preview"))):
    a = db.get(ApprovalRequest, aid)
    if a is None:
        raise HTTPException(404, "not found")
    out: dict = {"id": a.id, "kind": a.kind.value, "title": a.title, "reasons": a.reasons, "status": a.status.value,
                 "document_id": a.document_id, "source_id": a.source_id, "created_at": a.created_at}
    if a.document_id:
        _doc(db, a.document_id, p)
    if a.kind == ApprovalKind.document_version:
        v = db.get(DocumentVersion, a.ref_id)
        out["version"] = _version_out(v, True)
        d = db.get(Document, v.document_id)
        cur = db.get(DocumentVersion, d.current_version_id) if d.current_version_id else None
        if cur and cur.id != v.id:
            out["diff"] = list(difflib.unified_diff(version_text(cur).splitlines(), version_text(v).splitlines(),
                                                    f"v{cur.version_no} (active)", f"v{v.version_no} (proposed)",
                                                    lineterm="", n=2))[:3000]
        out["conflicts"] = [_conflict_out(db, c) for c in db.scalars(select(Conflict).where(
            (Conflict.document_a_id == d.id) | (Conflict.document_b_id == d.id), Conflict.status == ConflictStatus.open))]
        out["rules"] = [_rule_out(r) for r in db.scalars(select(EligibilityRule).where(EligibilityRule.version_id == v.id))]
    elif a.kind in (ApprovalKind.eligibility_rule, ApprovalKind.rule_revalidation):
        out["rule"] = _rule_out(db.get(EligibilityRule, a.ref_id))
    elif a.kind == ApprovalKind.translation_update:
        t = db.get(Document, a.ref_id)
        out["translation"] = {"id": t.id, "language": t.language, "original_id": t.original_id,
                              "of_version": t.translation_of_version_no}
    return out


class DecisionIn(BaseModel):
    approve: bool
    note: str = ""


@router.post("/approvals/{aid}/decision")
def decision(aid: int, body: DecisionIn, db: Session = Depends(get_db),
             p: Principal = Depends(require("approvals.decide"))):
    a = db.get(ApprovalRequest, aid)
    if a is None:
        raise HTTPException(404, "not found")
    if a.document_id:
        _doc(db, a.document_id, p)
    try:
        decide(db, a, body.approve, p.actor, body.note)
    except ValueError as e:
        raise HTTPException(409, str(e)) from e
    db.commit()
    return {"ok": True, "status": a.status.value}


# ------------------------------------------------------------------------------------------------ rules


def _rule_out(r: EligibilityRule) -> dict:
    return {"id": r.id, "source_id": r.source_id, "document_id": r.document_id, "version_id": r.version_id,
            "benefit": r.benefit, "rule_text": r.rule_text, "conditions": r.conditions, "language": r.language,
            "extraction_method": r.extraction_method, "status": r.status.value, "status_reason": r.status_reason,
            "depends_on_source_ids": r.depends_on_source_ids, "decided_by": r.decided_by,
            "decided_at": r.decided_at, "created_at": r.created_at}


@router.get("/rules")
def rules(status: RuleStatus | None = None, source_id: int | None = None, document_id: int | None = None,
          db: Session = Depends(get_db), p: Principal = Depends(require("sources.read"))):
    stmt = select(EligibilityRule).order_by(EligibilityRule.id.desc())
    if document_id:
        stmt = stmt.where(EligibilityRule.document_id == document_id)
    if status:
        stmt = stmt.where(EligibilityRule.status == status)
    if source_id:
        stmt = stmt.where(EligibilityRule.source_id == source_id)
    return [_rule_out(r) for r in db.scalars(stmt.limit(1000))]


# ------------------------------------------------------------------------------------------------ conflicts


def _conflict_out(db: Session, c: Conflict) -> dict:
    da, db_ = db.get(Document, c.document_a_id), db.get(Document, c.document_b_id)
    return {"id": c.id, "status": c.status.value, "description": c.description, "evaluation": c.evaluation,
            "preferred_document_id": c.preferred_document_id,
            "a": {"document_id": da.id, "title": da.title, "source_id": da.source_id, "source": da.source.name,
                  "authority_level": da.source.authority_level, "excerpt": c.excerpt_a},
            "b": {"document_id": db_.id, "title": db_.title, "source_id": db_.source_id, "source": db_.source.name,
                  "authority_level": db_.source.authority_level, "excerpt": c.excerpt_b},
            "resolved_by": c.resolved_by, "resolution_note": c.resolution_note, "created_at": c.created_at,
            "resolved_at": c.resolved_at}


@router.get("/conflicts")
def conflicts(status: ConflictStatus | None = None, db: Session = Depends(get_db),
              p: Principal = Depends(require("sources.read"))):
    stmt = select(Conflict).order_by(Conflict.id.desc())
    if status:
        stmt = stmt.where(Conflict.status == status)
    return [_conflict_out(db, c) for c in db.scalars(stmt.limit(500))]


class ResolveIn(BaseModel):
    preferred_document_id: int | None = None
    dismiss: bool = False
    note: str = ""


@router.post("/conflicts/{cid}/resolve")
def resolve(cid: int, body: ResolveIn, db: Session = Depends(get_db),
            p: Principal = Depends(require("conflicts.resolve"))):
    c = db.get(Conflict, cid)
    if c is None:
        raise HTTPException(404, "not found")
    try:
        resolve_conflict(db, c, body.preferred_document_id, p.actor, body.note, body.dismiss)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    db.commit()
    return _conflict_out(db, c)
