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


def sync(records: dict[str, RightsRecord], doc_store, embedder=None) -> SyncReport:
    """Incremental: compare each record's content hash with the stored one; embed and write only new or changed
    records; delete records that are gone."""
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
    return rep
