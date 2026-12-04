"""Automatic knowledge processing.

For every item a source delivers:

 1. retrieve            (connector)
 2. extract text + structured data
 3. detect languages
 4. identify changes and duplicates
 5. extract potential eligibility rules        (always pending approval)
 6. validate: prompt-injection scan, validity dates, conflicts with other sources
 7. submit significant changes for approval    (ApprovalRequest)
 8. build the full-text search entries
 9. update the search index                    (only approved versions are active)
10. record the operation in the audit log

`activate_version` is the single place where knowledge becomes retrievable; approvals call it too.
"""
from __future__ import annotations

import difflib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from . import audit
from . import language, rule_cues as rule_ai
from .config import get_settings
from .conflicts import detect_for_version, figures
from .connectors.base import Item, ItemError, SyncContext
from .connectors.registry import get_connector
from .content import chunk_text as chunk_text_of, content_hash, invalidate_cache, set_version_text, version_text
from .extract import chunk_text, strip_boilerplate
from .models import (
    ApprovalKind, ApprovalRequest, ApprovalStatus, Chunk, Document, DocStatus, DocumentVersion, EligibilityRule,
    KnowledgeSource, ProcessingError, RuleStatus, SourceStatus, SourceType, StoredFile, SyncRun, VersionStatus,
)
from .security import injection
from .security.crypto import decrypt_bytes, decrypt_json, encrypt_text


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


# ------------------------------------------------------------------------------------------------ helpers


def read_stored_file(f: StoredFile) -> bytes:
    data = Path(f.path).read_bytes()
    return decrypt_bytes(data) if f.encrypted else data


def source_secrets(src: KnowledgeSource) -> dict:
    return decrypt_json(src.secrets_encrypted) if src.secrets_encrypted else {}


def _change_ratio(old: str, new: str) -> float:
    a, b = old[:60000], new[:60000]
    return round(1.0 - difflib.SequenceMatcher(None, a, b, autojunk=False).quick_ratio(), 4) if a != b else 0.0


def _change_summary(old: str, new: str, limit: int = 12) -> str:
    diff = difflib.unified_diff(old.splitlines(), new.splitlines(), lineterm="", n=0)
    lines = [l for l in diff if l[:1] in "+-" and not l.startswith(("+++", "---"))]
    more = f"\n… {len(lines) - limit} more changed lines" if len(lines) > limit else ""
    return "\n".join(l[:300] for l in lines[:limit]) + more


def _make_chunks(db: Session, src: KnowledgeSource, doc: Document, ver: DocumentVersion, text: str) -> list[Chunk]:
    s = get_settings()
    pieces = chunk_text(text, s.chunk_chars, s.chunk_overlap) or [text[: s.chunk_chars]]
    chunks = []
    for i, p in enumerate(pieces):
        c = Chunk(document_id=doc.id, version_id=ver.id, source_id=src.id, collection_id=src.collection_id,
                  ordinal=i, language=language.detect(p) or ver.language, active=False,
                  injection_flagged=bool(injection.scan(p)))
        if src.confidential:
            c.text_encrypted = encrypt_text(p)
        else:
            c.text = p
        db.add(c)
        chunks.append(c)
    db.flush()
    if not src.confidential:
        from .retrieval import search_text
        for c in chunks:
            db.execute(update(Chunk).where(Chunk.id == c.id)
                       .values(tsv=func.to_tsvector("simple", search_text(c.text, ver.title, src.name))))
    return chunks


def _near_duplicate_of(db: Session, doc: Document, chunks: list[Chunk]) -> int | None:
    """Another active document that has the same text (ignoring spacing and case) for ≥ 90 % of this version's
    chunks. Confidential chunks are not compared (their text is encrypted)."""
    if not chunks:
        return None
    norm = lambda col: func.md5(func.lower(func.regexp_replace(col, r"\s+", " ", "g")))  # noqa: E731
    hits: dict[int, int] = {}
    for c in chunks:
        if not c.text:
            continue
        row = db.execute(select(Chunk.document_id)
                         .where(Chunk.active, Chunk.document_id != doc.id, Chunk.text.is_not(None),
                                norm(Chunk.text) == norm(func.cast(c.text, Chunk.text.type))).limit(1)).first()
        if row:
            hits[row.document_id] = hits.get(row.document_id, 0) + 1
    if not hits:
        return None
    best, n = max(hits.items(), key=lambda kv: kv[1])
    if n / len(chunks) < 0.9:
        return None
    # same wording but different figures (amounts, dates, ages) is a potential conflict, never a duplicate
    other = db.get(Document, best)
    other_ver = db.get(DocumentVersion, other.current_version_id) if other and other.current_version_id else None
    mine = "\n".join(chunk_text_of(c) for c in chunks)
    if other_ver is None or figures(mine) != figures(version_text(other_ver)):
        return None
    return best


def request_approval(db: Session, kind: ApprovalKind, ref_id: int, *, source_id: int | None, document_id: int | None,
                     title: str, reasons: list[str]) -> ApprovalRequest:
    existing = db.scalar(select(ApprovalRequest).where(ApprovalRequest.kind == kind, ApprovalRequest.ref_id == ref_id,
                                                       ApprovalRequest.status == ApprovalStatus.pending))
    if existing:
        existing.reasons = sorted(set(existing.reasons) | set(reasons))
        return existing
    ar = ApprovalRequest(kind=kind, ref_id=ref_id, source_id=source_id, document_id=document_id, title=title[:600],
                         reasons=reasons)
    db.add(ar)
    db.flush()
    return ar


# ------------------------------------------------------------------------------------------------ activation


def activate_version(db: Session, ver: DocumentVersion, actor: str) -> None:
    """Make an approved version the retrievable one (step 9) and propagate the change."""
    doc = db.get(Document, ver.document_id)
    src = db.get(KnowledgeSource, doc.source_id)
    previous_id = doc.current_version_id
    # supersede the previous version and its index entries
    db.execute(update(Chunk).where(Chunk.document_id == doc.id, Chunk.version_id != ver.id).values(active=False))
    db.execute(update(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.id != ver.id,
                                             DocumentVersion.status == VersionStatus.approved)
               .values(status=VersionStatus.superseded))
    ver.status = VersionStatus.approved
    ver.decided_by = ver.decided_by or actor
    ver.decided_at = ver.decided_at or utcnow()
    doc.current_version_id = ver.id
    doc.title = ver.title or doc.title
    doc.language = ver.language
    doc.content_hash = ver.content_hash
    doc.injection_flagged = bool(ver.injection_findings)
    expired = doc.expires_at is not None and doc.expires_at < date.today()
    doc.status = DocStatus.expired if expired else DocStatus.active
    live = src.enabled and src.removed_at is None and not expired and doc.duplicate_of_id is None
    db.execute(update(Chunk).where(Chunk.version_id == ver.id).values(active=live))
    invalidate_cache(db, document_ids=[doc.id])
    if previous_id and previous_id != ver.id:
        # rules extracted from the previous version must be revalidated against the new text
        for r in db.scalars(select(EligibilityRule).where(EligibilityRule.document_id == doc.id,
                                                          EligibilityRule.version_id != ver.id,
                                                          EligibilityRule.status == RuleStatus.active)):
            r.status = RuleStatus.needs_revalidation
            r.status_reason = f"source document changed (version {ver.version_no})"
            request_approval(db, ApprovalKind.rule_revalidation, r.id, source_id=src.id, document_id=doc.id,
                             title=f"Revalidate rule: {r.benefit or r.rule_text[:80]}", reasons=["document changed"])
        # translations of this original need an update
        for t in db.scalars(select(Document).where(Document.original_id == doc.id)):
            if t.translation_of_version_no != ver.version_no:
                t.translation_stale = True
                request_approval(db, ApprovalKind.translation_update, t.id, source_id=src.id, document_id=t.id,
                                 title=f"Translation ({t.language}) outdated: {doc.title}",
                                 reasons=[f"original changed to version {ver.version_no}"])
    audit.record(db, actor, "document.version_activated", "document", doc.id, version=ver.version_no,
                 source_id=src.id, live=live)


# ------------------------------------------------------------------------------------------------ one item


def process_item(db: Session, src: KnowledgeSource, item: Item, run: SyncRun, actor: str = "system") -> str:
    """Steps 2–10 for one retrieved item. Returns the outcome (created|updated|unchanged|duplicate|held|skipped)."""
    s = get_settings()
    ex = item.extracted
    text = strip_boilerplate(injection.sanitize(ex.text))
    if len(text.strip()) < 10:
        _error(db, src, run, "extract", item.url or item.external_id, "no usable text extracted")
        return "skipped"
    # 3. languages
    detected = language.detect(text)
    hint = item.language_hint if item.language_hint in language.SUPPORTED else None
    lang = detected or hint
    mixture = language.detect_mixture(text)
    # 4. changes and duplicates
    h = content_hash(text)
    doc = db.scalar(select(Document).where(Document.source_id == src.id, Document.external_id == item.external_id))
    current = db.get(DocumentVersion, doc.current_version_id) if doc and doc.current_version_id else None
    latest = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
                       .order_by(DocumentVersion.version_no.desc()).limit(1)) if doc else None
    if latest and latest.content_hash == h:
        latest.meta = {**(latest.meta or {}), **item.meta, "last_checked_at": utcnow().isoformat()}
        if doc.status == DocStatus.archived and current and current.content_hash == h:
            activate_version(db, current, actor)  # came back
            return "updated"
        # same text, new title (a display name, not content): applied directly, no approval needed
        new_title = (item.extracted.title or "").strip()
        if new_title and new_title != doc.title:
            audit.record(db, actor, "document.retitled", "document", doc.id, old=doc.title, new=new_title)
            doc.title = new_title
            latest.title = new_title
            if current is not None and current.id != latest.id:
                current.title = new_title
            invalidate_cache(db, document_ids=[doc.id])
            return "updated"
        return "unchanged"
    exact_dup = db.scalar(select(Document).where(Document.content_hash == h, Document.status == DocStatus.active,
                                                 Document.id != (doc.id if doc else -1)).limit(1))
    is_new = doc is None
    if is_new:
        doc = Document(source_id=src.id, external_id=item.external_id, title=(ex.title or item.external_id)[:600],
                       url=item.url, language=lang, status=DocStatus.pending_review,
                       effective_date=item.effective_date, category=item.category or (src.categories or [None])[0],
                       expires_at=src.valid_until)
        db.add(doc)
        db.flush()
    else:
        doc.url = item.url or doc.url
        doc.effective_date = item.effective_date or doc.effective_date
        doc.category = item.category or doc.category
    old_text = version_text(current) if current else ""
    ratio = 1.0 if is_new or not current else _change_ratio(old_text, text)
    # 6. validation: injection
    findings = injection.scan(text) + list(ex.hidden_findings)
    ver = DocumentVersion(document_id=doc.id, version_no=(latest.version_no + 1) if latest else 1,
                          title=(ex.title or doc.title)[:600], structured={"tables": ex.tables[:50]},
                          meta={**ex.meta, **item.meta, "languages": mixture, "chars": len(text), "last_checked_at": utcnow().isoformat()},
                          content_hash=h, language=lang, change_ratio=ratio,
                          change_summary="new document" if is_new else _change_summary(old_text, text),
                          injection_findings=findings, status=VersionStatus.pending, created_by=actor)
    set_version_text(ver, text, src.confidential)
    db.add(ver)
    db.flush()
    # 8. search entries (stored inactive until approved)
    chunks = _make_chunks(db, src, doc, ver, text)
    near_dup = None if exact_dup else _near_duplicate_of(db, doc, chunks)
    dup = exact_dup.id if exact_dup else near_dup
    # the city's own information comes first: a Netanya page is never the duplicate of another site's page; that
    # other copy becomes the duplicate instead (kept for traceability, no longer searched)
    local = get_settings().local_jurisdiction
    if dup and src.jurisdiction == local:
        other = db.get(Document, dup)
        osrc = db.get(KnowledgeSource, other.source_id) if other else None
        if other is not None and osrc is not None and osrc.jurisdiction != local:
            other.duplicate_of_id = doc.id
            db.execute(update(Chunk).where(Chunk.document_id == other.id).values(active=False))
            invalidate_cache(db, document_ids=[other.id])
            audit.record(db, actor, "document.duplicate_of_local", "document", other.id, local_document=doc.id)
            dup = None
    # 5. eligibility rules (never active without approval)
    rules_cfg = src.config.get("rules_extraction") or "heuristic"
    if rules_cfg not in ("heuristic", "off"):        # older sources: "llm" / "card" (AI) became the patterns
        rules_cfg = "heuristic"
    for r in rule_ai.extract_rules(text, ver.title, mode=rules_cfg,
                                   limit=int(src.config.get("rules_max_per_document") or 25)):
        rule = EligibilityRule(source_id=src.id, document_id=doc.id, version_id=ver.id, benefit=r["benefit"],
                               rule_text=r["rule_text"], conditions=r["conditions"], language=lang,
                               extraction_method=r["method"], status=RuleStatus.pending_approval)
        db.add(rule)
        db.flush()
        request_approval(db, ApprovalKind.eligibility_rule, rule.id, source_id=src.id, document_id=doc.id,
                         title=f"Eligibility rule: {(r['benefit'] or r['rule_text'])[:120]}",
                         reasons=[f"extracted ({r['method']}) from {doc.title}"])
    # 6. conflicts with other sources
    conflicts = detect_for_version(db, doc, src, chunks)
    open_conflicts = [c for c in conflicts if c.status.value == "open"]
    # 7. approval decision
    reasons: list[str] = []
    if src.approval_policy == "all":
        reasons.append("source policy: every change is reviewed")
    elif src.approval_policy == "significant":
        if is_new:
            reasons.append("new knowledge")
        elif ratio >= s.significant_change_ratio:
            reasons.append(f"significant change ({ratio:.0%} of the text)")
    if findings:
        reasons.append(f"possible prompt injection ({len(findings)} finding(s))")
    if open_conflicts:
        reasons.append(f"{len(open_conflicts)} unresolved conflict(s) with other sources")
    outcome: str
    if dup:
        # duplicates are kept for traceability but never indexed twice
        doc.duplicate_of_id = dup
        ver.status = VersionStatus.approved
        doc.current_version_id = ver.id
        doc.content_hash = h
        doc.status = DocStatus.archived
        db.execute(update(Chunk).where(Chunk.document_id == doc.id).values(active=False))
        invalidate_cache(db, document_ids=[doc.id])
        outcome = "duplicate"
    elif reasons:
        request_approval(db, ApprovalKind.document_version, ver.id, source_id=src.id, document_id=doc.id,
                         title=ver.title or doc.external_id, reasons=reasons)
        outcome = "held"
    else:
        activate_version(db, ver, actor)
        outcome = "created" if is_new else "updated"
    # 10. audit
    audit.record(db, actor, f"document.{outcome}", "document", doc.id, source_id=src.id, version=ver.version_no,
                 change_ratio=ratio, language=lang, injection_findings=len(findings), conflicts=len(conflicts),
                 duplicate_of=dup, sync_run=run.id)
    return outcome


def _error(db: Session, src: KnowledgeSource, run: SyncRun | None, stage: str, target: str, message: str) -> None:
    db.add(ProcessingError(source_id=src.id, sync_run_id=run.id if run else None, stage=stage, target=target[:2000],
                           message=message[:4000]))


# ------------------------------------------------------------------------------------------------ one source


def sync_source(db: Session, source_id: int, *, trigger: str = "manual", actor: str = "system",
                file_ids: list[int] | None = None) -> SyncRun:
    src = db.get(KnowledgeSource, source_id)
    if src is None or src.removed_at is not None:
        raise ValueError(f"source {source_id} does not exist")
    run = SyncRun(source_id=src.id, trigger=trigger, stats={})
    db.add(run)
    src.status = SourceStatus.syncing
    db.commit()
    stats = {k: 0 for k in ("created", "updated", "unchanged", "duplicate", "held", "skipped", "errors", "archived")}
    seen: set[str] = set()
    files = list(db.scalars(select(StoredFile).where(StoredFile.source_id == src.id)
                            .where(StoredFile.id.in_(file_ids) if file_ids else True)))
    ctx = SyncContext(source_id=src.id, config=src.config, secrets=source_secrets(src), files=files,
                      read_file=read_stored_file)
    fatal = None
    try:
        for res in get_connector(src.type).items(ctx):
            if isinstance(res, ItemError):
                stats["errors"] += 1
                _error(db, src, run, res.stage, res.target, res.message)
                db.commit()
                continue
            seen.add(res.external_id)
            try:
                outcome = process_item(db, src, res, run, actor)
                stats[outcome] = stats.get(outcome, 0) + 1
                db.commit()
            except Exception as e:  # noqa: BLE001 - one bad item must not stop the source
                db.rollback()
                stats["errors"] += 1
                import traceback  # noqa: PLC0415
                where = " < ".join(f"{f.filename.rsplit('/', 1)[-1]}:{f.lineno} {f.name}"
                                   for f in traceback.extract_tb(e.__traceback__)[-3:][::-1])
                _error(db, src, run, "index", res.url or res.external_id, f"{type(e).__name__}: {e} [{where}]")
                db.commit()
    except Exception as e:  # noqa: BLE001
        db.rollback()
        fatal = f"{type(e).__name__}: {e}"
        _error(db, src, run, "crawl", src.name, fatal)
    src = db.get(KnowledgeSource, source_id)
    # items that disappeared from a complete, error-free full sync are archived
    complete = not fatal and stats["errors"] == 0 and not file_ids
    if src.type == SourceType.website_section:
        complete = complete and len(seen) < int(src.config.get("max_pages", 0))  # crawl not cut off by the limit
    if complete:
        stats["archived"] = archive_missing(db, src, seen, actor)
    now = utcnow()
    run.stats = stats
    run.finished_at = now
    run.status = "failed" if fatal else ("partial" if stats["errors"] else "ok")
    src.last_sync_at = now
    src.last_sync_status = run.status
    src.status = SourceStatus.error if fatal else SourceStatus.idle
    src.next_sync_at = now + timedelta(minutes=src.sync_interval_minutes) if src.sync_interval_minutes else None
    audit.record(db, actor, "source.synced", "source", src.id, trigger=trigger, status=run.status, stats=stats,
                 error=fatal)
    db.commit()
    return run


def archive_missing(db: Session, src: KnowledgeSource, seen: set[str], actor: str) -> int:
    gone = list(db.scalars(select(Document).where(Document.source_id == src.id, Document.original_id.is_(None),
                                                  Document.status.in_([DocStatus.active, DocStatus.pending_review]),
                                                  Document.external_id.notin_(seen or {""}))))
    for d in gone:
        d.status = DocStatus.archived
        db.execute(update(Chunk).where(Chunk.document_id == d.id).values(active=False))
        audit.record(db, actor, "document.archived", "document", d.id, reason="no longer delivered by the source")
    if gone:
        invalidate_cache(db, document_ids=[d.id for d in gone])
    return len(gone)


# ------------------------------------------------------------------------------------------------ expiry


def expire_sweep(db: Session) -> int:
    today = date.today()
    docs = list(db.scalars(select(Document).join(KnowledgeSource).where(
        Document.status == DocStatus.active,
        ((Document.expires_at.is_not(None)) & (Document.expires_at < today)) |
        ((KnowledgeSource.valid_until.is_not(None)) & (KnowledgeSource.valid_until < today)))))
    for d in docs:
        d.status = DocStatus.expired
        db.execute(update(Chunk).where(Chunk.document_id == d.id).values(active=False))
        audit.record(db, "system", "document.expired", "document", d.id)
    if docs:
        invalidate_cache(db, document_ids=[d.id for d in docs])
    return len(docs)


def reindex_source(db: Session, source_id: int, actor: str = "system") -> dict:
    """Rebuild the full-text search entries of a source's chunks."""
    src = db.get(KnowledgeSource, source_id)
    if src is None or src.removed_at is not None:
        raise ValueError(f"source {source_id} does not exist")
    done = 0
    if not src.confidential:
        from .retrieval import search_text
        titles = dict(db.execute(select(DocumentVersion.id, DocumentVersion.title)
                                 .join(Chunk, Chunk.version_id == DocumentVersion.id).where(Chunk.source_id == src.id)).all())
        for c in db.scalars(select(Chunk).where(Chunk.source_id == src.id)):
            db.execute(update(Chunk).where(Chunk.id == c.id)
                       .values(tsv=func.to_tsvector("simple", search_text(c.text, titles.get(c.version_id), src.name))))
            done += 1
    invalidate_cache(db, source_ids=[src.id])
    audit.record(db, actor, "source.reindexed", "source", src.id, chunks=done)
    db.commit()
    return {"chunks": done}
