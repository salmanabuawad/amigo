"""FastAPI application: REST API + the administration portal (static, no build step)."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .. import __version__
from ..config import get_settings
from .routers import avatar, consumer, knowledge, knowledge_graph, ops, public, reviewed, rights, sources, welcome

STATIC = Path(__file__).resolve().parent.parent / "admin_ui" / "static"


def create_app() -> FastAPI:
    s = get_settings()
    app = FastAPI(title="Municipal Knowledge Service", version=__version__,
                  docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
    for r in (ops.router, sources.router, knowledge.router, consumer.router, welcome.router, avatar.router, knowledge_graph.router, rights.router, reviewed.router, public.router):
        app.include_router(r)

    @app.post("/internal/embeddings", include_in_schema=False)
    async def internal_embeddings(request: Request):
        """For the worker on this PC only (nginx forwards /api/ alone; the key is derived from the JWT secret)."""
        import hmac

        from starlette.concurrency import run_in_threadpool

        from ..ai.embeddings import get_embedder, internal_key

        if not hmac.compare_digest(request.headers.get("x-internal-key", ""), internal_key()):
            return JSONResponse({"detail": "forbidden"}, status_code=403)
        body = await request.json()
        texts = [str(t) for t in (body.get("texts") or [])][:64]
        vecs = await run_in_threadpool(get_embedder().embed, texts)
        return {"vectors": vecs}

    @app.on_event("startup")
    def start_answer_engine():
        from ..engine import service   # MKS_ANSWER_ENGINE=layers only; builds and warms in the background
        service.start_background()

    @app.on_event("startup")
    def warm_up():
        """Load the embedding model in the background so the first resident question is not slow."""
        if s.is_test:
            return
        import threading

        from ..ai.embeddings import get_embedder

        def warm():
            get_embedder().embed_query("warm up")
            from .routers.public import warm_up_voice
            warm_up_voice()
            # the rights map's question matcher (bge-m3 on the GPU), after speech so Whisper gets the GPU first
            from .. import rights
            rights.load_semantic(block=True)

        threading.Thread(target=warm, daemon=True).start()

        def keep_model_warm():
            # the model server unloads an idle model after 10 minutes; reloading it made the first question after a
            # quiet spell wait several extra seconds. A one-token request every 4 minutes keeps it on the GPU.
            import time

            from ..ai.local import LLMUnavailable, get_llm

            while True:
                time.sleep(240)
                try:
                    get_llm().chat([{"role": "user", "content": "ok"}], max_tokens=1, temperature=0.0, interactive=True)
                except LLMUnavailable:
                    pass
                except Exception:  # noqa: BLE001  (never let the keep-warm thread die)
                    pass

        threading.Thread(target=keep_model_warm, daemon=True, name="keep-model-warm").start()

    @app.get("/api/health")
    def health():
        return {"ok": True, "version": __version__, "environment": s.environment}

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.setdefault("X-Content-Type-Options", "nosniff")
        resp.headers.setdefault("X-Frame-Options", "DENY")
        resp.headers.setdefault("Referrer-Policy", "same-origin")
        if not request.url.path.startswith("/api/docs"):
            resp.headers.setdefault("Content-Security-Policy",
                                    "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; style-src 'self' 'unsafe-inline'; "
                                    "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            resp.headers.setdefault("Cache-Control", "no-store")
        return resp

    @app.exception_handler(ValueError)
    async def value_error(_: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @app.get("/favicon.ico", include_in_schema=False)
    def favicon():
        logo = STATIC / "logo.png"
        return FileResponse(logo) if logo.exists() else Response(status_code=204)

    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def resident_chat():
        return FileResponse(STATIC / "chat.html", headers={"Cache-Control": "no-cache"})

    @app.get("/admin", include_in_schema=False)
    @app.get("/admin/{rest:path}", include_in_schema=False)
    def portal(rest: str = ""):
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    return app


app = create_app()
