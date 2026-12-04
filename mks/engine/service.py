"""The engine as a process-wide service: built once (index synced incrementally in the background at startup), used
by /api/public/chat/stream when MKS_ANSWER_ENGINE=layers. Until it is ready, or if Haystack is not installed, the
current engine answers."""
from __future__ import annotations

import logging
import threading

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
    records = rights_engine.load()
    ds = store(emb.dim, dsn)
    rep = sync(records, ds, emb)
    log.info("engine index: %s", rep)
    retr = HybridRetriever(ds, dsn, embedder=emb, top_k=s.rag_top_k, use_keywords=s.rag_keywords,
                           domain_filter=s.rag_domain_filter)
    return Engine(retr, records, Settings(model=s.rag_model, ollama_url=s.rag_ollama_url, top_k=s.rag_top_k,
                                          min_vector_score=s.rag_min_score))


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
        except Exception:
            log.exception("layered answer engine unavailable; the current engine answers")
    threading.Thread(target=run, name="engine-warmup", daemon=True).start()


def get():
    with _lock:
        return _engine
