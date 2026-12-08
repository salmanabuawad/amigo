"""Database schema (PostgreSQL).

Lifecycle in one picture:

    KnowledgeSource ──< Document ──< DocumentVersion ──< Chunk (full-text entry, active flag)
          │               │  └── translations (Document.original_id → original)
          │               └──< EligibilityRule (never active without approval)
          ├──< SyncRun, ProcessingError, Job
    ApprovalRequest · Conflict · AnswerCache · KnowledgeGap · AuditLog (hash chained)
"""
from __future__ import annotations

import enum
from datetime import date, datetime, timezone

from sqlalchemy import (
    BigInteger, Boolean, Date, DateTime, Enum, Float, ForeignKey, Integer, LargeBinary, String, Text,
    UniqueConstraint, Index,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB, TSVECTOR
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .config import get_settings
from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x], native_enum=False, length=40)


# ---------------------------------------------------------------------------------------------- enumerations


class Role(str, enum.Enum):
    admin = "admin"          # everything, incl. users, removal and restricted knowledge
    editor = "editor"        # manage sources, upload, sync, preview
    reviewer = "reviewer"    # approve / reject knowledge, rules, conflicts, translations
    viewer = "viewer"        # read-only dashboard


class SourceType(str, enum.Enum):
    url = "url"                        # one or more specific URLs
    website_section = "website_section"  # crawl a section with configurable depth
    files = "files"                    # uploaded PDF / Word / Excel / CSV / TXT
    rest_api = "rest_api"              # REST endpoint
    open_data = "open_data"            # government open-data repository (CKAN, e.g. data.gov.il)
    manual = "manual"                  # knowledge typed in by administrators
    internal_documents = "internal_documents"  # municipal internal documents (uploads / internal server)


class SourceStatus(str, enum.Enum):
    idle = "idle"
    queued = "queued"
    syncing = "syncing"
    error = "error"
    removed = "removed"


class DocStatus(str, enum.Enum):
    pending_review = "pending_review"  # first version awaits approval
    active = "active"
    rejected = "rejected"
    expired = "expired"
    archived = "archived"              # source removed / document gone from source


class VersionStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    superseded = "superseded"


class RuleStatus(str, enum.Enum):
    pending_approval = "pending_approval"
    active = "active"
    rejected = "rejected"
    needs_revalidation = "needs_revalidation"
    retired = "retired"


class ApprovalKind(str, enum.Enum):
    document_version = "document_version"
    eligibility_rule = "eligibility_rule"
    translation_update = "translation_update"
    rule_revalidation = "rule_revalidation"


class ApprovalStatus(str, enum.Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    cancelled = "cancelled"


class ConflictStatus(str, enum.Enum):
    auto_resolved = "auto_resolved"
    open = "open"          # unresolved: flagged for administrative review
    resolved = "resolved"
    dismissed = "dismissed"


class JobStatus(str, enum.Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Visibility(str, enum.Enum):
    public = "public"
    restricted = "restricted"


AUTHORITY_LEVELS = {
    1: "Official legislation and regulations",
    2: "Official government procedures",
    3: "Official government publications",
    4: "Official municipal information",
    5: "Verified professional organizations",
    6: "Other approved information sources",
}

LANGUAGES = {"he": "Hebrew", "fr": "French", "en": "English", "es": "Spanish", "am": "Amharic", "ru": "Russian"}


# ---------------------------------------------------------------------------------------------- identity


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(120), unique=True)
    display_name: Mapped[str] = mapped_column(String(200), default="")
    password_hash: Mapped[str] = mapped_column(String(300))
    role: Mapped[Role] = mapped_column(_enum(Role, "role"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ApiClient(Base):
    """A consuming application (chatbot, future municipal AI apps) using the retrieval API."""
    __tablename__ = "api_clients"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)
    key_prefix: Mapped[str] = mapped_column(String(16), index=True)
    key_hash: Mapped[str] = mapped_column(String(300))
    collections: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # collection keys it may read
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Collection(Base):
    __tablename__ = "collections"
    id: Mapped[int] = mapped_column(primary_key=True)
    key: Mapped[str] = mapped_column(String(80), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    visibility: Mapped[Visibility] = mapped_column(_enum(Visibility, "visibility"), default=Visibility.public)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------------------------------------- sources


class KnowledgeSource(Base):
    __tablename__ = "knowledge_sources"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text, default="")
    type: Mapped[SourceType] = mapped_column(_enum(SourceType, "source_type"))
    # type-specific configuration (urls, depth, endpoint, field mapping, dataset ids…); validated per type
    config: Mapped[dict] = mapped_column(JSONB, default=dict)
    # write-only secrets (API keys / headers), Fernet-encrypted
    secrets_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"))
    categories: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    languages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)  # expected; detected per document
    authority_level: Mapped[int] = mapped_column(Integer, default=6)
    jurisdiction: Mapped[str] = mapped_column(String(120), default="municipal")  # national | district | municipal:<name>
    confidential: Mapped[bool] = mapped_column(Boolean, default=False)  # encrypt content at rest
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    status: Mapped[SourceStatus] = mapped_column(_enum(SourceStatus, "source_status"), default=SourceStatus.idle)
    # approval policy: "significant" (default) | "all" | "none" (trusted feeds; injection/conflicts still held)
    approval_policy: Mapped[str] = mapped_column(String(20), default="significant")
    sync_interval_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)  # None = manual only
    last_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_sync_status: Mapped[str | None] = mapped_column(String(20), nullable=True)
    next_sync_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    valid_from: Mapped[date | None] = mapped_column(Date, nullable=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    removed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    collection: Mapped[Collection] = relationship()


class StoredFile(Base):
    """An uploaded file (scanned, optionally encrypted) waiting for / used by extraction."""
    __tablename__ = "stored_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    filename: Mapped[str] = mapped_column(String(400))
    content_type: Mapped[str] = mapped_column(String(200), default="")
    size: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    path: Mapped[str] = mapped_column(String(600))
    encrypted: Mapped[bool] = mapped_column(Boolean, default=False)
    scan_status: Mapped[str] = mapped_column(String(20))  # clean | infected | suspicious | unscanned
    scan_detail: Mapped[str] = mapped_column(Text, default="")
    language_hint: Mapped[str | None] = mapped_column(String(8), nullable=True)
    uploaded_by: Mapped[str] = mapped_column(String(120), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("source_id", "external_id", name="uq_document_source_external"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    external_id: Mapped[str] = mapped_column(String(1000))  # canonical URL, file id, record id…
    title: Mapped[str] = mapped_column(String(600), default="")
    url: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    status: Mapped[DocStatus] = mapped_column(_enum(DocStatus, "doc_status"), default=DocStatus.pending_review)
    current_version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    duplicate_of_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    # multilingual: a translation points at its authoritative original
    original_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True, index=True)
    translation_of_version_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    translation_stale: Mapped[bool] = mapped_column(Boolean, default=False)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    injection_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    source: Mapped[KnowledgeSource] = relationship()


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (UniqueConstraint("document_id", "version_no", name="uq_version_no"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    title: Mapped[str] = mapped_column(String(600), default="")
    text: Mapped[str | None] = mapped_column(Text, nullable=True)            # plain (non-confidential)
    text_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)  # confidential
    structured: Mapped[dict] = mapped_column(JSONB, default=dict)  # tables, API records
    meta: Mapped[dict] = mapped_column(JSONB, default=dict)        # extraction facts: pages, method, mime…
    content_hash: Mapped[str] = mapped_column(String(64))
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    change_ratio: Mapped[float | None] = mapped_column(Float, nullable=True)
    change_summary: Mapped[str] = mapped_column(Text, default="")
    injection_findings: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[VersionStatus] = mapped_column(_enum(VersionStatus, "version_status"))
    restored_from_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_by: Mapped[str] = mapped_column(String(120), default="system")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    decided_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_active_collection", "active", "collection_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"), index=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    collection_id: Mapped[int] = mapped_column(ForeignKey("collections.id"))
    ordinal: Mapped[int] = mapped_column(Integer)
    text: Mapped[str | None] = mapped_column(Text, nullable=True)
    text_encrypted: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    tsv = mapped_column(TSVECTOR, nullable=True)  # not stored for confidential chunks
    active: Mapped[bool] = mapped_column(Boolean, default=False)  # only active chunks are retrievable
    injection_flagged: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EligibilityRule(Base):
    __tablename__ = "eligibility_rules"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    version_id: Mapped[int] = mapped_column(ForeignKey("document_versions.id"))
    # other sources this rule also depends on (e.g. confirmed by a second source)
    depends_on_source_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    benefit: Mapped[str] = mapped_column(String(400), default="")
    rule_text: Mapped[str] = mapped_column(Text)          # evidence sentence(s) from the source
    conditions: Mapped[list] = mapped_column(JSONB, default=list)  # [{field, op, value}]
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    extraction_method: Mapped[str] = mapped_column(String(20), default="heuristic")  # heuristic (older rows: llm / card)
    status: Mapped[RuleStatus] = mapped_column(_enum(RuleStatus, "rule_status"), default=RuleStatus.pending_approval)
    status_reason: Mapped[str] = mapped_column(Text, default="")
    decided_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------------------------------------------------------------------------------------- governance


class ApprovalRequest(Base):
    __tablename__ = "approval_requests"
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[ApprovalKind] = mapped_column(_enum(ApprovalKind, "approval_kind"))
    ref_id: Mapped[int] = mapped_column(Integer, index=True)  # version / rule / document id depending on kind
    source_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_sources.id"), nullable=True, index=True)
    document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"), nullable=True)
    title: Mapped[str] = mapped_column(String(600), default="")
    reasons: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    status: Mapped[ApprovalStatus] = mapped_column(_enum(ApprovalStatus, "approval_status"),
                                                   default=ApprovalStatus.pending)
    decided_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Conflict(Base):
    __tablename__ = "conflicts"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_a_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    document_b_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    chunk_a_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    chunk_b_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    excerpt_a: Mapped[str] = mapped_column(Text, default="")
    excerpt_b: Mapped[str] = mapped_column(Text, default="")
    description: Mapped[str] = mapped_column(Text, default="")
    # evaluation: authority, effective dates, jurisdiction, applicability
    evaluation: Mapped[dict] = mapped_column(JSONB, default=dict)
    preferred_document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[ConflictStatus] = mapped_column(_enum(ConflictStatus, "conflict_status"))
    resolved_by: Mapped[str | None] = mapped_column(String(120), nullable=True)
    resolution_note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (Index("ix_jobs_queue", "status", "run_after"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    kind: Mapped[str] = mapped_column(String(40))  # sync_source | process_file | remove_source | revalidate_rules | translate
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    source_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    status: Mapped[JobStatus] = mapped_column(_enum(JobStatus, "job_status"), default=JobStatus.queued)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    run_after: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    requested_by: Mapped[str] = mapped_column(String(120), default="system")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SyncRun(Base):
    __tablename__ = "sync_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int] = mapped_column(ForeignKey("knowledge_sources.id"), index=True)
    trigger: Mapped[str] = mapped_column(String(20))  # schedule | manual | upload
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | ok | partial | failed
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ProcessingError(Base):
    __tablename__ = "processing_errors"
    id: Mapped[int] = mapped_column(primary_key=True)
    source_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_sources.id"), nullable=True, index=True)
    sync_run_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    document_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    stage: Mapped[str] = mapped_column(String(20))  # crawl | extract | index | security | rules | translate
    target: Mapped[str] = mapped_column(String(2000), default="")
    message: Mapped[str] = mapped_column(Text)
    resolved: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AnswerCache(Base):
    __tablename__ = "answer_cache"
    id: Mapped[int] = mapped_column(primary_key=True)
    cache_key: Mapped[str] = mapped_column(String(64), unique=True)
    question: Mapped[str] = mapped_column(Text)
    answer: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSONB, default=list)
    source_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    document_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer), default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class KnowledgeGap(Base):
    """A question residents asked that the knowledge base could not answer well."""
    __tablename__ = "knowledge_gaps"
    id: Mapped[int] = mapped_column(primary_key=True)
    question_key: Mapped[str] = mapped_column(String(64), unique=True)
    question: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    occurrences: Mapped[int] = mapped_column(Integer, default=1)
    best_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    reported_by: Mapped[str] = mapped_column(String(120), default="")
    status: Mapped[str] = mapped_column(String(20), default="open")  # open | addressed | dismissed
    first_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ChatLog(Base):
    """Each resident question and the answer given (owner 2026-12-08: "write each question asked by the chat and the
    system answer, so we can check later"). Kept chat_log_days (default 90), then deleted; read in the portal's
    Conversations page (audit.read). Not written for automated checks (kb-eval)."""
    __tablename__ = "chat_log"
    id: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    session: Mapped[str | None] = mapped_column(String(40), nullable=True, index=True)   # one conversation
    caller: Mapped[str] = mapped_column(String(40), default="")         # resident-web | test | api client …
    mode: Mapped[str] = mapped_column(String(10), default="chat")       # chat (typed) | voice (spoken)
    language: Mapped[str | None] = mapped_column(String(8), nullable=True)
    question: Mapped[str] = mapped_column(Text)
    previous: Mapped[str | None] = mapped_column(Text, nullable=True)   # the resident's earlier question (follow-ups)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str | None] = mapped_column(String(30), nullable=True)
    answer_path: Mapped[str | None] = mapped_column(String(30), nullable=True)
    intent: Mapped[str | None] = mapped_column(String(20), nullable=True)
    records: Mapped[list] = mapped_column(JSONB, default=list)
    node: Mapped[str | None] = mapped_column(String(40), nullable=True)
    ms: Mapped[int | None] = mapped_column(Integer, nullable=True)


class AuditLog(Base):
    """Append-only, hash-chained audit trail (each row commits to the previous one)."""
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    ts: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    actor: Mapped[str] = mapped_column(String(120))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    details: Mapped[dict] = mapped_column(JSONB, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))
