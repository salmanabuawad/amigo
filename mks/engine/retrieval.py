"""Layer C retrieval as a Haystack pipeline: query embedding -> pgvector search, Hebrew keyword search -> reciprocal
rank fusion, optionally restricted to the rights domains the question names (with an unfiltered fallback)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from haystack import Pipeline
from haystack.components.joiners import DocumentJoiner

from ..rights_engine import domains_for
from .components import HebrewKeywordRetriever, TextEmbedder


@dataclass
class Retrieved:
    documents: list
    domains: list[int]
    filtered: bool
    best_score: float = 0.0       # best cosine similarity of the vector search (fusion replaces scores)
    timings: dict = field(default_factory=dict)


class HybridRetriever:
    def __init__(self, doc_store, dsn: str, embedder=None, top_k: int = 3, candidates: int = 20,
                 table: str = "amigo_rights", use_keywords: bool = True, domain_filter: bool = True,
                 keyword_weight: float = 0.5):
        from haystack_integrations.components.retrievers.pgvector import PgvectorEmbeddingRetriever
        self.top_k, self.domain_filter, self.use_keywords = top_k, domain_filter, use_keywords
        self.keyword = HebrewKeywordRetriever(dsn, table=table, top_k=candidates)
        p = Pipeline()
        p.add_component("embed", TextEmbedder(embedder))
        p.add_component("vector", PgvectorEmbeddingRetriever(document_store=doc_store, top_k=candidates))
        p.connect("embed.embedding", "vector.query_embedding")
        self.vector_pipeline = p
        # keyword_weight: the keyword list's share of the fusion (0.5 = plain reciprocal rank fusion)
        self.joiner = DocumentJoiner(join_mode="reciprocal_rank_fusion", top_k=candidates,
                                     weights=[1 - keyword_weight, keyword_weight])

    def _search(self, query: str, domains: list[int] | None, timings: dict) -> list:
        t = time.perf_counter()
        filters = {"field": "meta.domain", "operator": "in", "value": domains} if domains else None
        vec = self.vector_pipeline.run({"embed": {"text": query}, "vector": {"filters": filters}})["vector"]["documents"]
        timings["vector_ms"] = timings.get("vector_ms", 0) + (time.perf_counter() - t) * 1000
        timings["best_score"] = max([timings.get("best_score", 0.0)] + [d.score or 0.0 for d in vec])
        if not self.use_keywords:
            return vec
        t = time.perf_counter()
        kw = self.keyword.run(query=query, domains=domains)["documents"]
        timings["keyword_ms"] = timings.get("keyword_ms", 0) + (time.perf_counter() - t) * 1000
        return self.joiner.run(documents=[vec, kw])["documents"] if kw else vec

    def run(self, question: str, language: str, search_text: str | None = None) -> Retrieved:
        timings: dict = {}
        query = search_text or question
        doms = domains_for(question, language) if self.domain_filter else []
        docs = self._search(query, doms or None, timings)
        filtered = bool(doms)
        if filtered and len(docs) < self.top_k:        # the domain keywords can be wrong: fall back to everything
            more = [d for d in self._search(query, None, timings) if d.id not in {x.id for x in docs}]
            docs, filtered = docs + more, False
        best = timings.pop("best_score", 0.0)
        return Retrieved(documents=docs[:self.top_k], domains=doms, filtered=filtered, best_score=best, timings=timings)
