"""Source enable / disable / removal, approvals, version restore, rule revalidation and translations."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from . import audit
from .config import get_settings
from .content import content_hash, invalidate_cache, set_version_text, version_text
from .models import (
    ApprovalKind, ApprovalRequest, ApprovalStatus, Chunk, Conflict, ConflictStatus, Document, DocStatus,
    DocumentVersion, EligibilityRule, Job, KnowledgeSource, RuleStatus, SourceStatus, VersionStatus,
)
from .pipeline import _make_chunks, activate_version, request_approval


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def enqueue(db: Session, kind: str, payload: dict | None = None, *, source_id: int | None = None,
            requested_by: str = "system") -> Job:
    if kind == "sync_source" and source_id:
        # a full sync already queued covers another full sync; an upload-only sync (file_ids) never does
        if not (payload or {}).get("file_ids"):
            for dup in db.scalars(select(Job).where(Job.kind == kind, Job.source_id == source_id,
                                                    Job.status == "queued")):
                if not (dup.payload or {}).get("file_ids"):
                    return dup
    job = Job(kind=kind, payload=payload or {}, source_id=source_id, requested_by=requested_by)
    db.add(job)
    db.flush()
    return job


# ------------------------------------------------------------------------------------------------ disable / remove


def _rules_depending_on(db: Session, source_id: int) -> list[EligibilityRule]:
    return list(db.scalars(select(EligibilityRule).where(
        or_(EligibilityRule.source_id == source_id, EligibilityRule.depends_on_source_ids.any(source_id)),
        EligibilityRule.status.in_([RuleStatus.active, RuleStatus.pending_approval]))))


def take_offline(db: Session, src: KnowledgeSource, actor: str, *, remove: bool) -> dict:
    """Disable (reversible) or remove a source. Everything retrieval-relevant happens in this transaction."""
    # 1. exclude from active retrieval immediately
    n_chunks = db.execute(update(Chunk).where(Chunk.source_id == src.id, Chunk.active).values(active=False)).rowcount
    src.enabled = False
    # 2. invalidate cached answers that used it
    n_cache = invalidate_cache(db, source_ids=[src.id])
    # 3. search entries: removal deletes them, disabling only deactivates (re-enable restores them)
    n_deleted = 0
    if remove:
        n_deleted = db.execute(delete(Chunk).where(Chunk.source_id == src.id)).rowcount or 0
        db.execute(update(Document).where(Document.source_id == src.id).values(status=DocStatus.archived))
        src.removed_at = utcnow()
        src.status = SourceStatus.removed
        src.next_sync_at = None
        db.execute(update(Job).where(Job.source_id == src.id, Job.status == "queued", Job.kind == "sync_source")
                   .values(status="failed", error="source removed"))
        for ar in db.scalars(select(ApprovalRequest).where(ApprovalRequest.source_id == src.id,
                                                           ApprovalRequest.status == ApprovalStatus.pending,
                                                           ApprovalRequest.kind == ApprovalKind.document_version)):
            ar.status = ApprovalStatus.cancelled
            ar.note = "source removed"
    # 4. rules that depend on the source: out of service until revalidated
    affected = _rules_depending_on(db, src.id)
    for r in affected:
        r.status = RuleStatus.needs_revalidation
        r.status_reason = f"source {'removed' if remove else 'disabled'}: {src.name}"
    # conflicts involving the source no longer matter for retrieval
    doc_ids = select(Document.id).where(Document.source_id == src.id)
    db.execute(update(Conflict).where(Conflict.status == ConflictStatus.open,
                                      or_(Conflict.document_a_id.in_(doc_ids), Conflict.document_b_id.in_(doc_ids)))
               .values(status=ConflictStatus.dismissed, resolution_note="source taken offline"))
    if affected:
        enqueue(db, "revalidate_rules", {"rule_ids": [r.id for r in affected], "reason_source_id": src.id},
                requested_by=actor)
    # 5. audit (history is preserved: documents and versions are archived, never deleted)
    result = {"chunks_deactivated": n_chunks, "chunks_deleted": n_deleted, "cache_invalidated": n_cache,
              "rules_to_revalidate": len(affected)}
    audit.record(db, actor, "source.removed" if remove else "source.disabled", "source", src.id, name=src.name,
                 **result)
    return result


def enable(db: Session, src: KnowledgeSource, actor: str) -> int:
    if src.removed_at:
        raise ValueError("a removed source cannot be re-enabled; add it again")
    src.enabled = True
    src.status = SourceStatus.idle
    current = select(Document.current_version_id).where(Document.source_id == src.id,
                                                         Document.status == DocStatus.active,
                                                         Document.duplicate_of_id.is_(None))
    n = db.execute(update(Chunk).where(Chunk.source_id == src.id, Chunk.version_id.in_(current))
                   .values(active=True)).rowcount or 0
    invalidate_cache(db, everything=True)  # new knowledge may change previously cached answers
    for r in db.scalars(select(EligibilityRule).where(EligibilityRule.source_id == src.id,
                                                      EligibilityRule.status == RuleStatus.needs_revalidation)):
        request_approval(db, ApprovalKind.rule_revalidation, r.id, source_id=src.id, document_id=r.document_id,
                         title=f"Revalidate rule: {r.benefit or r.rule_text[:80]}", reasons=["source re-enabled"])
    audit.record(db, actor, "source.enabled", "source", src.id, chunks_reactivated=n)
    return n


def revalidate_rules(db: Session, rule_ids: list[int], actor: str = "system") -> dict:
    """Look for other active evidence for each affected rule. Supported rules go back to a reviewer with the new
    evidence; unsupported rules are retired (they stay in history)."""
    out = {"supported": 0, "retired": 0}
    from .conflicts import overlap, words
    from .content import chunk_text
    for r in db.scalars(select(EligibilityRule).where(EligibilityRule.id.in_(rule_ids))):
        if r.status != RuleStatus.needs_revalidation:
            continue
        rw = words(r.rule_text)
        best, best_sim = None, 0.0
        if rw:
            tsq = func.to_tsquery("simple", " | ".join(sorted(rw, key=len, reverse=True)[:16]))
            for c in db.scalars(select(Chunk).where(Chunk.active, Chunk.source_id != r.source_id, Chunk.tsv.op("@@")(tsq))
                                .order_by(func.ts_rank(Chunk.tsv, tsq).desc()).limit(5)):
                sim = overlap(rw, words(chunk_text(c)))
                if sim > best_sim:
                    best, best_sim = c, sim
        if best is not None and best_sim >= get_settings().rule_support_similarity:
            r.depends_on_source_ids = sorted(set(r.depends_on_source_ids or []) | {best.source_id})
            r.status_reason += f"; possible support in source {best.source_id} (word overlap {best_sim:.2f})"
            request_approval(db, ApprovalKind.rule_revalidation, r.id, source_id=best.source_id,
                             document_id=best.document_id, title=f"Revalidate rule: {r.benefit or r.rule_text[:80]}",
                             reasons=["original source offline; supporting evidence found elsewhere"])
            out["supported"] += 1
        else:
            r.status = RuleStatus.retired
            r.status_reason += "; no supporting active source"
            out["retired"] += 1
        audit.record(db, actor, "rule.revalidated", "rule", r.id, status=r.status.value)
    return out


# ------------------------------------------------------------------------------------------------ approvals


def decide(db: Session, ar: ApprovalRequest, approve: bool, actor: str, note: str = "") -> None:
    if ar.status != ApprovalStatus.pending:
        raise ValueError("approval request already decided")
    now = utcnow()
    if ar.kind == ApprovalKind.document_version:
        ver = db.get(DocumentVersion, ar.ref_id)
        ver.decided_by, ver.decided_at = actor, now
        if approve:
            activate_version(db, ver, actor)
        else:
            ver.status = VersionStatus.rejected
            db.execute(delete(Chunk).where(Chunk.version_id == ver.id))
            doc = db.get(Document, ver.document_id)
            if doc.current_version_id is None:
                doc.status = DocStatus.rejected
            for r in db.scalars(select(EligibilityRule).where(EligibilityRule.version_id == ver.id,
                                                              EligibilityRule.status == RuleStatus.pending_approval)):
                r.status, r.status_reason = RuleStatus.rejected, "source version rejected"
    elif ar.kind in (ApprovalKind.eligibility_rule, ApprovalKind.rule_revalidation):
        r = db.get(EligibilityRule, ar.ref_id)
        if approve:
            ver = db.get(DocumentVersion, r.version_id)
            src = db.get(KnowledgeSource, r.source_id)
            if ar.kind == ApprovalKind.eligibility_rule and ver.status != VersionStatus.approved:
                raise ValueError("approve the document version this rule comes from first")
            if ar.kind == ApprovalKind.rule_revalidation and not src.enabled and not r.depends_on_source_ids:
                raise ValueError("the rule's source is offline and no other source supports it")
            r.status = RuleStatus.active
        else:
            r.status = RuleStatus.rejected if ar.kind == ApprovalKind.eligibility_rule else RuleStatus.retired
        r.decided_by, r.decided_at = actor, now
        r.status_reason = note or r.status_reason
    elif ar.kind == ApprovalKind.translation_update:
        t = db.get(Document, ar.ref_id)
        # the original changed: the translation is hidden until a person writes the new one (no machine translation)
        t.translation_stale = True
    ar.status = ApprovalStatus.approved if approve else ApprovalStatus.rejected
    ar.decided_by, ar.decided_at, ar.note = actor, now, note
    audit.record(db, actor, f"approval.{ar.status.value}", ar.kind.value, ar.ref_id, approval_id=ar.id, note=note)


def resolve_conflict(db: Session, c: Conflict, preferred_document_id: int | None, actor: str, note: str,
                     dismiss: bool = False) -> None:
    if not dismiss and preferred_document_id not in (c.document_a_id, c.document_b_id):
        raise ValueError("preferred document must be one of the two conflicting documents")
    c.status = ConflictStatus.dismissed if dismiss else ConflictStatus.resolved
    c.preferred_document_id = None if dismiss else preferred_document_id
    c.resolved_by, c.resolved_at, c.resolution_note = actor, utcnow(), note
    invalidate_cache(db, document_ids=[c.document_a_id, c.document_b_id])
    # versions held only because of this conflict may now be approved by the reviewer; nothing auto-activates
    audit.record(db, actor, f"conflict.{c.status.value}", "conflict", c.id, preferred=preferred_document_id, note=note)


def restore_version(db: Session, doc: Document, version_no: int, actor: str) -> DocumentVersion:
    """Restoring creates a new version with the old content (history stays linear) and activates it."""
    old = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id,
                                                  DocumentVersion.version_no == version_no))
    if old is None:
        raise ValueError("version not found")
    src = db.get(KnowledgeSource, doc.source_id)
    latest_no = db.scalar(select(DocumentVersion.version_no).where(DocumentVersion.document_id == doc.id)
                          .order_by(DocumentVersion.version_no.desc()).limit(1))
    text = version_text(old)
    new = DocumentVersion(document_id=doc.id, version_no=latest_no + 1, title=old.title, structured=old.structured,
                          meta={**old.meta, "restored_from": version_no}, content_hash=content_hash(text),
                          language=old.language, change_ratio=None, change_summary=f"restored from version {version_no}",
                          injection_findings=old.injection_findings, status=VersionStatus.pending,
                          restored_from_version=version_no, created_by=actor, decided_by=actor, decided_at=utcnow())
    set_version_text(new, text, src.confidential)
    db.add(new)
    db.flush()
    _make_chunks(db, src, doc, new, text)
    activate_version(db, new, actor)
    audit.record(db, actor, "document.version_restored", "document", doc.id, restored=version_no,
                 new_version=new.version_no)
    return new


# ------------------------------------------------------------------------------------------------ translations


def make_translation(db: Session, original_id: int, lang: str, actor: str, text: str) -> Document:
    """Store a translation written by a person. Translations always go through approval."""
    orig = db.get(Document, original_id)
    if orig is None or orig.original_id is not None:
        raise ValueError("translations are made from an original document")
    if orig.language == lang:
        raise ValueError("document is already in that language")
    src = db.get(KnowledgeSource, orig.source_id)
    cur = db.get(DocumentVersion, orig.current_version_id)
    if cur is None:
        raise ValueError("original has no approved version yet")
    if not (text or "").strip():
        raise ValueError("a translation needs its text")
    method = "human"
    ext = f"{orig.external_id}#translation:{lang}"
    t = db.scalar(select(Document).where(Document.source_id == src.id, Document.external_id == ext))
    if t is None:
        t = Document(source_id=src.id, external_id=ext, title=orig.title, url=orig.url, language=lang,
                     original_id=orig.id, status=DocStatus.pending_review, effective_date=orig.effective_date,
                     expires_at=orig.expires_at, category=orig.category)
        db.add(t)
        db.flush()
    latest_no = db.scalar(select(DocumentVersion.version_no).where(DocumentVersion.document_id == t.id)
                          .order_by(DocumentVersion.version_no.desc()).limit(1)) or 0
    ver = DocumentVersion(document_id=t.id, version_no=latest_no + 1, title=orig.title,
                          meta={"translation_of": orig.id, "original_version": cur.version_no, "method": method},
                          content_hash=content_hash(text), language=lang, change_summary=f"{method} translation",
                          status=VersionStatus.pending, created_by=actor)
    set_version_text(ver, text, src.confidential)
    db.add(ver)
    db.flush()
    _make_chunks(db, src, t, ver, text)
    t.translation_of_version_no = cur.version_no
    t.translation_stale = False
    request_approval(db, ApprovalKind.document_version, ver.id, source_id=src.id, document_id=t.id,
                     title=f"Translation ({lang}): {orig.title}", reasons=[f"{method} translation"])
    audit.record(db, actor, "document.translation_created", "document", t.id, original=orig.id, language=lang,
                 method=method)
    return t
