"""Haystack components around AMIGO's own local pieces: the configured embedder (bge-m3 on this node) and a Hebrew
keyword search over the Haystack document table (OR of rare, prefix-stripped terms; pgvector-haystack's own keyword
retriever ANDs every word of the question, which almost never matches a whole question)."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import replace

from haystack import Document, component

from ..ai.glossary import hebrew_terms
from .documents import stem

_HE_WORD = re.compile(r"[֐-׿][֐-׿\"״']{2,}")
_STOP = set("של את על עם או גם יש מה איך אני לי זה זו כמה מי אם האם אפשר צריך לא כל אחרי לפני כדי בין אצל עד מתי "
            "איפה היא הוא הם אנחנו שלי שלו שלה לנו להם מקבל מקבלים עולה עולים חדש חדשה חדשים".split())


@component
class TextEmbedder:
    """Query embedding with the node's configured embedder (`mks.ai.embeddings.get_embedder()`)."""

    def __init__(self, embedder=None):
        self._embedder = embedder

    def _get(self):
        if self._embedder is None:
            from ..ai.embeddings import get_embedder
            self._embedder = get_embedder()
        return self._embedder

    @component.output_types(embedding=list[float])
    def run(self, text: str):
        return {"embedding": self._get().embed_query(text)}


@component
class DocumentEmbedder:
    def __init__(self, embedder=None, batch_size: int = 16):
        self._text = TextEmbedder(embedder)
        self.batch_size = batch_size

    @component.output_types(documents=list[Document])
    def run(self, documents: list[Document]):
        emb = self._text._get()
        out = []
        for i in range(0, len(documents), self.batch_size):
            batch = documents[i:i + self.batch_size]
            out += [replace(d, embedding=v) for d, v in zip(batch, emb.embed([d.content for d in batch]))]
        return {"documents": out}


def query_terms(question: str, df: Counter, n_docs: int, max_terms: int = 6) -> list[tuple[str, float]]:
    """Rare Hebrew terms of the question (and the glossary's Hebrew terms for other languages), weighted by IDF."""
    words = [stem(w.strip("\"״'")) for w in _HE_WORD.findall(question + " " + hebrew_terms(question))]
    out: dict[str, float] = {}
    for w in words:
        if len(w) < 3 or w in _STOP:
            continue
        f = df.get(w, 0)
        if f == 0 or f / max(n_docs, 1) > 0.15:      # unknown to the corpus, or too common to discriminate
            continue
        out[w] = max(out.get(w, 0.0), math.log(n_docs / f))
    return sorted(out.items(), key=lambda t: -t[1])[:max_terms]


@component
class HebrewKeywordRetriever:
    """Keyword search over the Haystack pgvector table: each rare term as a prefix query (`term:*`), ranked by
    ts_rank_cd x IDF, restricted by the same metadata filter as the vector search (domain list only)."""

    def __init__(self, connection_string: str, table: str = "amigo_rights", schema: str = "public", top_k: int = 20):
        self.dsn, self.table, self.schema, self.top_k = connection_string, table, schema, top_k
        self._conn = None
        self._df: Counter | None = None
        self._n = 0

    def _db(self):
        import psycopg
        if self._conn is None or self._conn.closed:
            self._conn = psycopg.connect(self.dsn, autocommit=True)
        return self._conn

    def refresh_df(self) -> None:
        df: Counter = Counter()
        with self._db().cursor() as cur:
            cur.execute(f'SELECT content FROM "{self.schema}"."{self.table}"')
            rows = cur.fetchall()
        for (content,) in rows:
            df.update({stem(w.strip("\"״'")) for w in _HE_WORD.findall(content or "")})
        self._df, self._n = df, len(rows)

    @component.output_types(documents=list[Document])
    def run(self, query: str, domains: list[int] | None = None, top_k: int | None = None):
        if self._df is None:
            self.refresh_df()
        terms = query_terms(query, self._df, self._n)
        if not terms:
            return {"documents": []}
        k = top_k or self.top_k
        where, params = "", []
        if domains:
            where = "AND (meta->>'domain')::int = ANY(%s)"
            params.append(domains)
        scores: dict[str, float] = {}
        docs: dict[str, Document] = {}
        sql = (f"SELECT id, content, meta, ts_rank_cd(to_tsvector('simple', content), q) AS r "
               f'FROM "{self.schema}"."{self.table}", to_tsquery(\'simple\', %s) q '
               f"WHERE to_tsvector('simple', content) @@ q {where} ORDER BY r DESC LIMIT %s")
        with self._db().cursor() as cur:
            for term, idf in terms:
                cur.execute(sql, [term.replace("'", "") + ":*", *params, k])
                for rank, (did, content, meta, _r) in enumerate(cur.fetchall()):
                    scores[did] = scores.get(did, 0.0) + idf / (60 + rank)
                    docs.setdefault(did, Document(id=did, content=content, meta=meta))
        ranked = sorted(scores, key=lambda d: -scores[d])[:k]
        return {"documents": [replace(docs[did], score=scores[did]) for did in ranked]}
