"""The layer C index: rights records in a pgvector table (`amigo_rights`) of the knowledge service's own Postgres,
updated incrementally — only records whose text or metadata changed are re-embedded, removed records are deleted."""
from __future__ import annotations

import os
from dataclasses import dataclass

from haystack.document_stores.types import DuplicatePolicy
from haystack.utils import Secret

from ..rights_engine import RightsRecord
from .components import DocumentEmbedder
from .documents import to_documents

TABLE = "amigo_rights"


def connection_string() -> str:
    """psycopg URL of the knowledge service's database (MKS_DATABASE_URL without SQLAlchemy's driver suffix)."""
    url = os.environ.get("MKS_RAG_DATABASE_URL") or os.environ.get("MKS_DATABASE_URL", "")
    return url.replace("postgresql+psycopg://", "postgresql://")


def store(dim: int, dsn: str | None = None, table: str = TABLE):
    from haystack_integrations.document_stores.pgvector import PgvectorDocumentStore
    return PgvectorDocumentStore(
        connection_string=Secret.from_token(dsn or connection_string()), table_name=table, embedding_dimension=dim,
        vector_function="cosine_similarity", search_strategy="hnsw", language="simple",
        keyword_index_name=f"{table}_keyword_index", hnsw_index_name=f"{table}_hnsw_index")


@dataclass
class SyncReport:
    added: int = 0
    updated: int = 0
    unchanged: int = 0
    removed: int = 0


VERSIONS_DDL = """CREATE TABLE IF NOT EXISTS {t}_versions (
    record_id   text        NOT NULL,
    version     integer     NOT NULL,
    change      text        NOT NULL,          -- added | updated | removed
    content_hash text,
    content     text,                          -- the record as indexed (what the engine answered from)
    meta        jsonb,
    changed_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (record_id, version))"""


def record_versions(doc_store, rows: list[tuple[str, str, object]]) -> None:
    """Version history: one row per added / updated / removed record (its content as indexed), numbered per record.
    Nothing is ever deleted from it, so every earlier wording of a right stays available to reviewers."""
    import json

    import psycopg
    t = doc_store.table_name
    dsn = doc_store.connection_string.resolve_value()
    with psycopg.connect(dsn, autocommit=True) as c, c.cursor() as cur:
        cur.execute(VERSIONS_DDL.format(t=t))
        for rid, change, doc in rows:
            cur.execute(f"INSERT INTO {t}_versions (record_id, version, change, content_hash, content, meta) "
                        f"SELECT %s, COALESCE(MAX(version), 0) + 1, %s, %s, %s, %s FROM {t}_versions WHERE record_id = %s",
                        [rid, change, doc.meta.get("content_hash") if doc else None, doc.content if doc else None,
                         json.dumps(doc.meta, ensure_ascii=False, default=str) if doc else None, rid])


def sync(records: dict[str, RightsRecord], doc_store, embedder=None) -> SyncReport:
    """Incremental: compare each record's content hash with the stored one; embed and write only new or changed
    records; delete records that are gone. Every change is kept in the version history ({table}_versions)."""
    stored = {d.id: d.meta.get("content_hash") for d in doc_store.filter_documents()}
    docs = to_documents(records)
    changed = [d for d in docs if stored.get(d.id) != d.meta["content_hash"]]
    rep = SyncReport(added=sum(d.id not in stored for d in changed), updated=sum(d.id in stored for d in changed),
                     unchanged=len(docs) - len(changed))
    if changed:
        doc_store.write_documents(DocumentEmbedder(embedder).run(changed)["documents"], policy=DuplicatePolicy.OVERWRITE)
    gone = [i for i in stored if i not in records]
    if gone:
        doc_store.delete_documents(gone)
    rep.removed = len(gone)
    rows = [(d.id, "updated" if d.id in stored else "added", d) for d in changed] + [(i, "removed", None) for i in gone]
    try:
        if rows or not _has_versions(doc_store):
            # first run on an existing index: every current record becomes version 1
            rows = rows or [(d.id, "added", d) for d in docs]
            record_versions(doc_store, rows)
    except Exception:  # noqa: BLE001 - the index is updated either way; the history is logged as missing
        import logging
        logging.getLogger("mks.engine").exception("record version history not written")
    return rep


def _has_versions(doc_store) -> bool:
    import psycopg
    t = doc_store.table_name
    with psycopg.connect(doc_store.connection_string.resolve_value()) as c, c.cursor() as cur:
        cur.execute("SELECT to_regclass(%s)", [f"public.{t}_versions"])
        if cur.fetchone()[0] is None:
            return False
        cur.execute(f"SELECT EXISTS (SELECT 1 FROM {t}_versions)")
        return bool(cur.fetchone()[0])
