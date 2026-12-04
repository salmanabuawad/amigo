"""The engine as a process-wide service: built once (index synced incrementally in the background at startup), used
by /api/public/chat/stream when MKS_ANSWER_ENGINE=layers. Until it is ready, or if Haystack is not installed, the
current engine answers."""
from __future__ import annotations

import logging
import threading
import time

from ..config import get_settings

log = logging.getLogger("mks.engine")
_engine = None
_lock = threading.Lock()
_started = False


def build(embedder=None, dsn: str | None = None):
    from ..ai.embeddings import get_embedder
    from .. import rights_engine
    from .answer import Engine, Settings
    from .index import connection_string, store, sync
    from .retrieval import HybridRetriever
    s = get_settings()
    emb = embedder or get_embedder()
    dsn = dsn or connection_string()
    records = records_now(dsn)
    ds = store(emb.dim, dsn)
    rep = sync(records, ds, emb)
    log.info("engine index: %s", rep)
    retr = HybridRetriever(ds, dsn, embedder=emb, top_k=s.rag_top_k, use_keywords=s.rag_keywords,
                           domain_filter=s.rag_domain_filter)
    return Engine(retr, records, Settings(model=s.rag_model, ollama_url=s.rag_ollama_url, top_k=s.rag_top_k,
                                          min_vector_score=s.rag_min_score))


def records_now(dsn: str | None = None) -> dict:
    """The engine's records per MKS_RAG_RECORDS: "files" (bundled records), "sources" (the admin portal's knowledge
    sources), "files+sources", or "none"."""
    from .. import rights_engine
    from .index import connection_string
    s = get_settings()
    mode = s.rag_records
    recs: dict = {}
    if "files" in mode:
        recs.update(rights_engine.load())
    if "sources" in mode:
        recs.update(rights_engine.load_from_sources(dsn or connection_string()))
    return recs


def refresh(eng, dsn: str | None = None) -> None:
    """Pick up added, re-crawled or removed source content: re-sync only what changed, then rebuild the direct-path
    vectors and drop cached answers (they may now be out of date)."""
    from .index import sync
    recs = records_now(dsn)
    ds = eng.retriever.vector_pipeline.get_component("vector").document_store
    rep = sync(recs, ds, eng.retriever.vector_pipeline.get_component("embed")._get())
    if rep.added or rep.updated or rep.removed:
        eng.records = recs
        eng.index_titles()
        eng.clear_cache()
        log.info("engine knowledge refreshed: %s", rep)


def start_background() -> None:
    """Called at API startup: build and warm the engine without blocking requests."""
    global _started
    if _started or get_settings().answer_engine != "layers":
        return
    _started = True

    def run():
        global _engine
        try:
            eng = build()
            eng.warm_up()
            with _lock:
                _engine = eng
            log.info("layered answer engine ready")
            eng.index_titles()                 # the direct path starts once the records' questions are embedded
            log.info("direct path ready (%d record questions)", len(eng.records))
            while "sources" in get_settings().rag_records:     # admin-portal sources change: follow them
                time.sleep(get_settings().rag_refresh_s)
                try:
                    refresh(eng)
                except Exception:
                    log.exception("engine knowledge refresh failed; retrying later")
        except Exception:
            log.exception("layered answer engine unavailable; the current engine answers")
    threading.Thread(target=run, name="engine-warmup", daemon=True).start()


def get():
    with _lock:
        return _engine
